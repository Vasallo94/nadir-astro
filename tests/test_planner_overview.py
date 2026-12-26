"""Tests for night overview helpers."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from nadir.core.schemas import Location
from nadir.core.weather.schemas import ForecastWindow, WeatherPoint
from nadir.planner.overview import (
    _moon_illumination,
    build_observation_grid,
    compute_night_overview,
)
from nadir.planner.schemas import TimeWindow


def _mahon() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _summer_window() -> TimeWindow:
    return TimeWindow(
        start=datetime(2026, 8, 12, 20, 0, tzinfo=UTC),
        end=datetime(2026, 8, 13, 4, 0, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("day", "expected"),
    # Reference values from astroplan 0.10.1.
    [
        (datetime(2026, 12, 24, tzinfo=UTC), 0.9987625),
        (datetime(2027, 1, 1, tzinfo=UTC), 0.3782069),
        (datetime(2027, 1, 7, tzinfo=UTC), 0.0074108),
    ],
)
def test_moon_illumination_matches_reference(day: datetime, expected: float) -> None:
    assert _moon_illumination(day) == pytest.approx(expected, abs=1e-6)


class TestNightOverview:
    def test_overview_reports_dark_minutes_and_moon(self) -> None:
        window = _summer_window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)
        assert overview.dark_minutes > 0
        assert 0.0 <= overview.moon_illumination_fraction <= 1.0
        assert overview.overall_rating == "unknown"
        assert overview.highlights

    def test_missing_forecast_degrades_gracefully(self) -> None:
        window = _summer_window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)
        assert overview.weather_summary.forecast_available is False
        assert overview.weather_summary.quality == "unknown"
        assert "astronomy-only" in overview.weather_summary.note

    def test_available_forecast_keeps_weather_rating(self) -> None:
        window = _summer_window()
        site = _mahon()
        grid = build_observation_grid(site, window)
        forecast = ForecastWindow(
            latitude=site.latitude, longitude=site.longitude,
            start_utc=window.start, end_utc=window.end, generated_at=window.start,
            points=[WeatherPoint(
                observed_at=window.start + timedelta(hours=h),
                temperature_c=15, relative_humidity_pct=40,
                cloud_cover_pct=0, wind_speed_kph=5,
            ) for h in range(8)],
        )
        overview = compute_night_overview(site, window, grid, forecast)
        assert overview.weather_summary.quality == "excellent"
        assert overview.overall_rating != "unknown"
        assert overview.weather_summary.clear_dark_minutes == overview.dark_minutes
