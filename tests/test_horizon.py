"""Local skyline geometry and offline MCP planning with isolated site data."""

from datetime import datetime
from pathlib import Path

import pytest
from fastmcp import Client

from nadir.core.horizon import clear_fractions, horizon_at
from nadir.mcp.server import mcp
from nadir.profile.resolve import resolve_location_only

SKYLINE = ((0.0, 45.0), (90.0, 22.0), (180.0, 38.0), (270.0, 45.0))
SITE = {"latitude": 39.8896, "longitude": 4.2658, "elevation_m": 16}
WINDOW = {"start": "2026-12-15T18:00Z", "end": "2026-12-16T06:00Z"}


def test_north_crossing_and_obstruction_between_samples() -> None:
    profile = ((10.0, 30.0), (350.0, 10.0))
    assert horizon_at(profile, 0) == 20
    assert horizon_at(profile, 355) == 15
    ridge = ((0.0, 60.0), (5.0, 20.0), (355.0, 20.0))
    for start, end in [(355, 5), (5, 355)]:
        assert list(clear_fractions(ridge, start, end, 40, 40)) == [(0, 0.25), (0.75, 1)]
    assert list(clear_fractions(ridge, 0, 0, 50, 70)) == [(0.5, 1)]


@pytest.mark.parametrize("pairs", [
    [[0, 10]], [[0, 10], [0, 45]], [[0, 10], [360, 10]], [[0, 10], [90, 91]],
])
def test_invalid_horizon(
    pairs: list[list[int]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="unique azimuths"):
        resolve_location_only({**SITE, "horizon_profile": pairs})


async def test_saved_directional_horizon_overrides_uniform(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        saved = await client.call_tool("nadir_save_location", {
            **SITE, "name": "Garden", "slug": "garden", "horizon_obstruction_deg": 35,
            "horizon_profile": list(reversed(SKYLINE)),
        })
        assert saved.structured_content is not None
        assert resolve_location_only("garden").horizon_profile == SKYLINE
        result = await client.call_tool("nadir_target_observability", {
            **WINDOW, "location": "garden", "target": "M42", "min_altitude_deg": 20,
        })
        data = result.structured_content
        assert data is not None
        assert data["peak_blocked_by_horizon"] is False
        assert data["minutes_above_min_altitude"] == 269
        visible, = data["above_threshold_windows"]
        before, after = data["horizon_blocked_windows"]
        assert before["end"] == visible["start"]
        assert after["start"] == visible["end"]
        # Skyfield 1.55, DE421, apparent M42 and periodic numpy.interp skyline.
        for key, reference in (("start", "2026-12-15T20:39:54Z"), ("end", "2026-12-16T01:09:51Z")):
            error = datetime.fromisoformat(visible[key]) - datetime.fromisoformat(reference)
            assert abs(error.total_seconds()) < 5


async def test_obstructed_sun_keeps_geometric_peak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        result = await client.call_tool("nadir_target_observability", {
            "location": {"latitude": 40.4168, "longitude": -3.7038, "horizon_obstruction_deg": 35},
            "start": "2026-12-15T07:00Z", "end": "2026-12-15T17:00Z",
            "target": "Sun", "min_altitude_deg": 10,
        })
        data = result.structured_content
        assert data is not None
        assert data["peak_blocked_by_horizon"] is True
        assert 25 < data["max_altitude_deg"] < 28
        assert data["above_threshold_windows"] == []
        assert len(data["horizon_blocked_windows"]) == 1
        assert data["rating"] == "poor"


async def test_plan_and_ranking_respect_split_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mini_opennc: None,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))

    async def offline(*args: object, **kwargs: object) -> None:
        return None

    monkeypatch.setattr("nadir.planner.service._safe_get_forecast", offline)
    site = {**SITE, "horizon_profile": [[165, 20], [180, 65], [195, 20]]}
    args = {
        **WINDOW, "location": site,
        "telescope": {"focal_mm": 480, "aperture_mm": 80},
        "camera": {"pixel_um": 3.76, "sensor_width_mm": 23.5, "sensor_height_mm": 15.6},
    }
    async with Client(mcp) as client:
        obs = await client.call_tool("nadir_target_observability", {**args, "target": "M42"})
        data = obs.structured_content
        assert data is not None and data["peak_blocked_by_horizon"]
        assert len(data["above_threshold_windows"]) == 2
        gap, = data["horizon_blocked_windows"]
        args["preferences"] = {"target_classes": ["emission_nebula"], "max_targets": 10}
        for tool, field, prefix in [
            ("nadir_rank_targets", "targets", "recommended_"),
            ("nadir_build_session_plan", "recommended_targets", ""),
        ]:
            result = await client.call_tool(tool, args)
            assert result.structured_content is not None
            items = result.structured_content[field]
            item = next(t for t in items if t["target"]["name"] == "M 42")
            start = datetime.fromisoformat(item[prefix + "start"])
            end = datetime.fromisoformat(item[prefix + "end"])
            # The planner uses ten-minute samples and observability uses five.
            assert (end - datetime.fromisoformat(gap["start"])).total_seconds() < 30 or (
                datetime.fromisoformat(gap["end"]) - start
            ).total_seconds() < 30
