"""Dark forecast intervals used when deciding whether to set up."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastmcp import Client

from nadir.core.weather.schemas import ForecastWindow, WeatherPoint
from nadir.mcp.server import mcp
from nadir.planner.overview import summarize_weather
from nadir.planner.schemas import TimeWindow

START = datetime(2026, 12, 10, 20, tzinfo=UTC)


def _at(minutes: int) -> datetime:
    return START + timedelta(minutes=minutes)


def _forecast(clouds: Sequence[int | None]) -> ForecastWindow:
    return ForecastWindow(
        latitude=42, longitude=0, start_utc=START, end_utc=_at(60 * len(clouds)),
        generated_at=START,
        points=[
            WeatherPoint(
                observed_at=_at(i * 60), cloud_cover_pct=cloud, relative_humidity_pct=84,
                temperature_c=4, wind_speed_kph=5,
            )
            for i, cloud in enumerate(clouds) if cloud is not None
        ],
    )


def test_gaps_and_twilight_do_not_join_clear_hours() -> None:
    forecast = _forecast([100, 10, None, 10, 30, 0, 100])
    summary = summarize_weather(forecast, [(_at(75), _at(345))])
    assert summary.clear_windows == (
        TimeWindow(start=_at(75), end=_at(120)),
        TimeWindow(start=_at(180), end=_at(240)),
        TimeWindow(start=_at(300), end=_at(345)),
    )
    assert summary.clear_dark_minutes == 150
    assert summary.forecast_dark_minutes == 210
    assert summary.longest_clear_minutes == 60
    assert summary.max_cloud_cover_pct == 30
    assert summary.mean_cloud_cover_pct == pytest.approx((105 * 10 + 60 * 30) / 210)
    assert summary.quality == "unknown"
    assert summary.dew_risk is None
    assert summary.peak_wind_250hpa_window is None
    assert summary.wind_250hpa_coverage == "unavailable"


def test_disjoint_darkness_and_no_overlap() -> None:
    forecast = _forecast([5, 5])
    summary = summarize_weather(forecast, [(_at(0), _at(35)), (_at(40), _at(100))])
    assert summary.clear_dark_minutes == 95
    assert summary.longest_clear_minutes == 60
    assert len(summary.clear_windows) == 2
    missing = summarize_weather(forecast, [(_at(120), _at(180))])
    assert missing.quality == "unknown"
    assert missing.clear_dark_minutes is None


def test_identical_means_different_continuous_time() -> None:
    spans = [(START, _at(480))]
    long = summarize_weather(_forecast([5] * 4 + [75] * 4), spans)
    split = summarize_weather(_forecast([5, 75] * 4), spans)
    assert long.mean_cloud_cover_pct == split.mean_cloud_cover_pct == 40
    assert long.clear_dark_minutes == split.clear_dark_minutes == 240
    assert long.longest_clear_minutes == 240
    assert split.longest_clear_minutes == 60


def test_dew_windows_are_clipped_and_unknown_hours_break_runs() -> None:
    forecast = _forecast([5, 5, 5, 5, 5, 5])
    for i, dew in enumerate([2.0, 3.0, None, 2.5, 1.9, 0.0]):
        forecast.points[i] = forecast.points[i].model_copy(update={
            "dew_point_c": dew, "wind_250hpa_kph": [20, 85, 110, 75, None, 155][i],
        })
    summary = summarize_weather(forecast, [(_at(15), _at(290))], include_hourly=True)
    assert summary.dew_risk_windows == (
        TimeWindow(start=_at(15), end=_at(120)),
        TimeWindow(start=_at(180), end=_at(240)),
    )
    assert summary.dew_risk is True
    assert summary.min_dew_spread_c == 1
    assert summary.peak_wind_250hpa_kph == 110
    assert summary.wind_250hpa_coverage == "partial"
    assert summary.peak_wind_250hpa_window == TimeWindow(start=_at(120), end=_at(180))
    assert summary.hourly[0].start == _at(15)
    assert summary.hourly[-1].end == _at(290)
    assert [row.dew_risk for row in summary.hourly] == [True, True, None, True, False]
    assert summary.clear_dark_minutes == 275
    assert summary.quality == "excellent"
    assert summarize_weather(forecast, [(_at(120), _at(290))]).hourly == ()
    assert summarize_weather(forecast, [(_at(240), _at(300))]).dew_risk is False
    assert summarize_weather(forecast, [(_at(120), _at(180))]).dew_risk is None


@pytest.mark.parametrize("cloud", [5, 85])
async def test_plan_warns_for_cloudy_slots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mini_opennc: None, cloud: int,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))

    async def fake_forecast(*args: object, **kwargs: object) -> ForecastWindow:
        forecast = _forecast([cloud] * 6)
        # A clear night can have dew risk and a cloudy one can have a large spread.
        return forecast.model_copy(update={"points": [
            p.model_copy(update={"dew_point_c": 3 if cloud == 5 else -1})
            for p in forecast.points
        ]})

    monkeypatch.setattr("nadir.planner.service._safe_get_forecast", fake_forecast)
    async with Client(mcp) as client:
        result = await client.call_tool("nadir_build_session_plan", {
            "location": {"latitude": 42, "longitude": 0},
            "start": START.isoformat(), "end": _at(360).isoformat(),
            "telescope": {"focal_mm": 480, "aperture_mm": 80},
            "eyepiece": {"focal_mm": 20, "afov_deg": 68},
            "preferences": {"mode": "visual"},
        })
    data = result.structured_content
    assert data is not None and data["recommended_targets"]
    for item in data["recommended_targets"]:
        assert any("clear_windows" in note for note in item["warnings"]) == (cloud == 85)
        assert any("Dew risk" in note for note in item["warnings"]) == (cloud == 5)


async def test_hourly_conditions_across_midnight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))

    async def fake_forecast(*args: object, **kwargs: object) -> ForecastWindow:
        forecast = _forecast([5] * 6)
        return forecast.model_copy(update={"points": [
            p.model_copy(update={
                "temperature_c": 2.6, "relative_humidity_pct": 93,
                "dew_point_c": 1.6 if i >= 4 else 0.1, "wind_250hpa_kph": 40 + i * 10,
            }) for i, p in enumerate(forecast.points)
        ]})

    monkeypatch.setattr("nadir.planner.service._safe_get_forecast", fake_forecast)
    args = {
        "location": {"latitude": 42, "longitude": 0},
        "start": "2026-12-10T21:15+01:00", "end": "2026-12-11T02:45+01:00",
    }
    async with Client(mcp) as client:
        tool = "nadir_get_night_overview"
        compact = (await client.call_tool(tool, args)).structured_content
        full = (await client.call_tool(tool, {**args, "include_hourly": True})).structured_content
    assert compact and full
    weather = full["weather_summary"]
    assert compact["weather_summary"] == {**weather, "hourly": []}
    assert weather["dew_risk_windows"] == [
        {"start": "2026-12-11T01:00:00+01:00", "end": "2026-12-11T02:45:00+01:00"}
    ]
    assert weather["hourly"][0]["start"] == "2026-12-10T21:15:00+01:00"
    assert weather["hourly"][-1]["dew_spread_c"] == pytest.approx(1.0)
    assert weather["peak_wind_250hpa_kph"] == 90
    assert weather["wind_250hpa_coverage"] == "complete"
    assert "unavailable" in weather["seeing_note"]


async def test_trip_cloud_peak_and_fragmentation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))

    async def fake_forecast(*args: object, **kwargs: object) -> ForecastWindow:
        # Synthetic ordering with the trip's mean and maximum, not archived weather.
        return _forecast([10, 40, 85, 10, 55, 40])

    monkeypatch.setattr("nadir.planner.service._safe_get_forecast", fake_forecast)
    async with Client(mcp) as client:
        result = await client.call_tool("nadir_get_night_overview", {
            "location": {"latitude": 42, "longitude": 0},
            "start": "2026-12-10T21:00+01:00", "end": "2026-12-11T03:00+01:00",
        })
    data = result.structured_content
    assert data is not None
    weather = data["weather_summary"]
    assert weather["mean_cloud_cover_pct"] == 40
    assert weather["max_cloud_cover_pct"] == 85
    assert weather["cloudiest_window"]["start"] == "2026-12-10T23:00:00+01:00"
    assert weather["clear_dark_minutes"] == 120
    assert weather["longest_clear_minutes"] == 60
    assert weather["quality"] == data["overall_rating"] == "fair"
