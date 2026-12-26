"""Airless apparent coordinates against frozen Skyfield/JPL DE421 positions."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.schemas import DeepSkyTarget, Location, SolarTarget
from nadir.core.targets import resolve_target
from nadir.planner.observability import compute_target_observability
from nadir.planner.overview import build_observation_grid, compute_night_overview
from nadir.planner.schemas import TimeWindow

CASES = json.loads((Path(__file__).parent / "fixtures/skyfield_de421.json").read_text())


@pytest.mark.parametrize("row", CASES, ids=[r["site"]["name"] for r in CASES])
def test_skyfield_reference(row: dict[str, Any]) -> None:
    site = Location.model_validate(row["site"])
    start = datetime.fromisoformat(row["start"])
    midnight = start + timedelta(hours=12)
    target = resolve_target(row["target"])
    assert isinstance(target, DeepSkyTarget)
    for body, instant, key in (
        (SolarTarget(), start, "sun_altaz"), (target, midnight, "target_altaz")
    ):
        position = compute_target_position(body, site, instant)
        assert position.altitude_deg == pytest.approx(row[key][0], abs=0.01)
        assert position.azimuth_deg == pytest.approx(row[key][1], abs=0.01)

    # Keep both endpoints at the reference instant to within one microsecond.
    sample = TimeWindow(start=midnight, end=midnight + timedelta(microseconds=1))
    result = compute_target_observability(target, site, sample, None, 0)
    assert result.moon_separation_at_culmination_deg == pytest.approx(
        row["moon_separation"], abs=0.01
    )
    window = TimeWindow(start=start, end=start + timedelta(days=1))
    grid = build_observation_grid(site, window)
    night = compute_night_overview(site, window, grid, None)
    for actual, expected in (
        (night.astronomical_darkness_start, row["dusk"]),
        (night.astronomical_darkness_end, row["dawn"]),
    ):
        assert actual is not None
        assert abs((actual - datetime.fromisoformat(expected)).total_seconds()) < 60

    solar = compute_target_observability(SolarTarget(), site, window, None, 10)
    evening, morning = solar.above_threshold_windows
    assert evening.start == window.start
    assert morning.end == window.end
    for actual, key in ((evening.end, "sun_below_10"), (morning.start, "sun_above_10")):
        assert abs((actual - datetime.fromisoformat(row[key])).total_seconds()) < 15
