"""Time changes and high-latitude planning without external services."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from nadir.core.schemas import Equipment, Location
from nadir.core.weather.schemas import ForecastWindow, WeatherPoint
from nadir.planner.overview import build_observation_grid, compute_night_overview
from nadir.planner.plan import build_session_plan
from nadir.planner.schemas import SessionPreferences, TimeWindow
from nadir.planner.scoring import rank_targets


@pytest.mark.parametrize(("month", "day", "hours"), [(3, 29, 2), (10, 25, 4)])
def test_elapsed_time_across_clock_change(month: int, day: int, hours: int) -> None:
    zone = ZoneInfo("Europe/Madrid")
    window = TimeWindow(
        start=datetime(2026, month, day, 1, tzinfo=zone),
        end=datetime(2026, month, day, 4, tzinfo=zone),
    )
    assert window.end - window.start == timedelta(hours=hours)
    site = Location(name="Test", latitude=40, longitude=-3)
    grid = build_observation_grid(site, window)
    assert len(grid.times) == hours * 6 + 1
    assert all(t.tzinfo == UTC for t in grid.times)


def test_repeated_hour_is_a_valid_window() -> None:
    zone = ZoneInfo("Europe/Madrid")
    first = datetime(2026, 10, 25, 2, 30, tzinfo=zone)
    window = TimeWindow(start=first, end=first.replace(fold=1))
    assert window.end - window.start == timedelta(hours=1)


def test_midnight_sun_has_no_deep_sky_suggestions(
    mini_opennc: None, newton_200_f5_asi533: Equipment
) -> None:
    site = Location(name="Tromsø", latitude=69.65, longitude=18.96)
    window = TimeWindow(
        start=datetime.fromisoformat("2026-06-21T22:00:00+02:00"),
        end=datetime.fromisoformat("2026-06-22T04:00:00+02:00"),
    )
    grid = build_observation_grid(site, window)
    forecast = ForecastWindow(
        latitude=site.latitude, longitude=site.longitude, generated_at=window.start,
        start_utc=window.start, end_utc=window.end,
        points=[WeatherPoint(
            observed_at=window.start, temperature_c=12, relative_humidity_pct=40,
            cloud_cover_pct=0, wind_speed_kph=1,
        )],
    )
    overview = compute_night_overview(site, window, grid, forecast)
    assert overview.weather_summary.quality == "unknown"
    assert "Partial forecast" in overview.weather_summary.note
    assert overview.overall_rating == "poor"
    assert overview.dark_minutes == 0
    prefs = SessionPreferences()
    ranked = rank_targets(site, window, newton_200_f5_asi533, prefs, overview, grid)
    assert not ranked.targets
    plan = build_session_plan(ranked.targets, overview, newton_200_f5_asi533, prefs)
    assert not plan.recommended_targets
    assert not plan.alternatives
    assert any("no astronomical darkness" in note.lower() for note in plan.notes)


@pytest.mark.parametrize(("lat", "lon", "target"), [
    (-33.925, 18.424, "M 42"), (-0.18, -78.47, "M 45"),
])
def test_december_showpieces_south_of_equator(
    lat: float, lon: float, target: str, mini_opennc: None, newton_200_f5_asi533: Equipment
) -> None:
    site = Location(name="Test", latitude=lat, longitude=lon)
    start = datetime(2026, 12, 15, 16, tzinfo=UTC)
    window = TimeWindow(start=start, end=start + timedelta(hours=20))
    grid = build_observation_grid(site, window)
    overview = compute_night_overview(site, window, grid, None)
    ranked = rank_targets(
        site, window, newton_200_f5_asi533,
        SessionPreferences(session_style="showpiece"), overview, grid,
    )
    assert target in {t.target.name for t in ranked.targets}
    for item in ranked.targets:
        assert item.recommended_start and item.recommended_end
        assert overview.astronomical_darkness_start and overview.astronomical_darkness_end
        assert item.recommended_start >= overview.astronomical_darkness_start
        assert item.recommended_end <= overview.astronomical_darkness_end
