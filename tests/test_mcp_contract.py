"""Use the client-visible MCP contract with an empty, temporary profile."""

import re
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client
from pydantic import ValidationError

from nadir.core.schemas import Location
from nadir.mcp.portable import portable
from nadir.mcp.server import mcp


async def test_tools_only_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))

    async def offline(*args: object, **kwargs: object) -> None:
        return None

    monkeypatch.setattr("nadir.planner.service._safe_get_forecast", offline)
    async with Client(mcp) as client:
        tools = {t.name: t.model_dump(by_alias=True) for t in await client.list_tools()}
        assert all(t["outputSchema"] for t in tools.values())
        for name in ("nadir_rank_targets", "nadir_build_session_plan"):
            props = tools[name]["inputSchema"]["properties"]
            assert "mode" in props["preferences"]["anyOf"][0]["properties"]
            assert "pixel_um" in props["camera"]["anyOf"][0]["required"]
            assert {"afov_deg", "focal_mm"} <= set(props["eyepiece"]["anyOf"][0]["required"])
        overview = "nadir_get_night_overview"
        site = tools[overview]["inputSchema"]["properties"]["location"]["anyOf"][0]
        assert set(site["required"]) == {"latitude", "longitude"}
        response = await client.call_tool(overview, {
            "location": {"name": "Test", "latitude": -34, "longitude": 18},
            "start": "2026-07-12T22:00:00+02:00",
            "end": "2026-07-12T22:17:00+02:00",
        })
        result = response.structured_content
        assert result is not None
        assert result["dark_minutes"] == 17
        assert result["weather_summary"]["quality"] == result["overall_rating"] == "unknown"


async def test_visual_and_imaging_without_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mini_opennc: None
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async def offline(*args: object, **kwargs: object) -> None:
        return None

    monkeypatch.setattr("nadir.planner.service._safe_get_forecast", offline)
    args: dict[str, Any] = {
        "location": {"name": "Test", "latitude": 40, "longitude": 0},
        "start": "2026-11-30T00:00:00Z", "end": "2026-11-30T01:00:00Z",
        "target": "M 31", "telescope": {"focal_mm": 1000, "aperture_mm": 200},
        "eyepiece": {"focal_mm": 10, "afov_deg": 50},
    }
    async with Client(mcp) as client:
        tool = "nadir_target_observability"
        result = await client.call_tool(tool, args)
        assert result.structured_content is not None
        assert result.structured_content["framing_label"] == "too_tight"
        plan_args = {key: value for key, value in args.items() if key != "target"}
        plan_args["preferences"] = {"mode": "visual"}
        visual = await client.call_tool("nadir_build_session_plan", plan_args)
        assert visual.structured_content is not None
        targets = visual.structured_content["recommended_targets"]
        assert targets and all(item.get("acquisition") is None for item in targets)
        assert any("magnification" in note for note in visual.structured_content["notes"])
        args["eyepiece"] = {"afov_deg": 50}
        error = await client.call_tool(tool, args, raise_on_error=False)
        assert "focal_mm" in str(error.content)
        del args["eyepiece"]
        args["telescope"] = {"focal_mm": 250, "aperture_mm": 50}
        args["camera"] = {"sensor_width_mm": 36, "sensor_height_mm": 24, "pixel_um": 4}
        photo = await client.call_tool(tool, args)
        assert photo.structured_content is not None
        assert photo.structured_content["framing_label"] == "excellent"


async def test_discovery_and_tool_effects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        tools = {t.name: t.model_dump(by_alias=True)["annotations"]
                 for t in await client.list_tools()}
        assert len(tools) == 32
        assert tools["nadir_calibration_gaps"]["readOnlyHint"]
        assert {k for k, hints in tools.items() if hints["openWorldHint"]} == {
            "nadir_get_sun_now", "nadir_resolve_place", "nadir_register_missing",
            "nadir_get_night_overview", "nadir_rank_targets", "nadir_build_session_plan",
        }
        for kind in ("location", "telescope", "camera", "eyepiece", "filter", "setup"):
            for action in ("save", "remove"):
                hints = tools[f"nadir_{action}_{kind}"]
                assert not hints["readOnlyHint"]
                assert not hints["idempotentHint"]
                assert hints["destructiveHint"]
        assert len(await client.list_resources()) == 14
        assert len(await client.list_resource_templates()) == 1
        assert {p.name for p in await client.list_prompts()} == {"plan_night_session"}


async def test_equipment_and_input_offset_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        visual = await client.call_tool("nadir_target_observability", {
            "location": {"latitude": -33.925, "longitude": 18.424},
            "target": "Nebulosa de Orión",
            "start": "2026-12-15T21:00:00+02:00", "end": "2026-12-16T02:00:00+02:00",
            "telescope": {"focal_mm": 1200, "aperture_mm": 200},
            "eyepiece": {"focal_mm": 25, "afov_deg": 60},
        })
        data = visual.structured_content
        assert data is not None
        assert data["culmination_at_input_offset"] == "2026-12-16T00:45:00+02:00"
        field = data["field_of_view"]
        assert field["magnification"] == 48
        assert field["width_deg"] == pytest.approx(1.25)
        assert field["fits_entire_target"] is False
        photo = await client.call_tool("nadir_target_observability", {
            "location": {"latitude": -0.18, "longitude": -78.47, "elevation_m": 2850},
            "target": "Pleiades",
            "start": "2026-12-15T19:00:00-05:00", "end": "2026-12-15T23:00:00-05:00",
            "telescope": {"focal_mm": 135, "aperture_mm": 48.2},
            "camera": {"pixel_um": 3.9, "sensor_width_mm": 23.5, "sensor_height_mm": 15.6},
        })
        data = photo.structured_content
        assert data is not None
        assert data["culmination_at_input_offset"] == "2026-12-15T22:25:00-05:00"
        field = data["field_of_view"]
        assert field["width_deg"] == pytest.approx(9.95, abs=0.01)
        assert field["height_deg"] == pytest.approx(6.61, abs=0.01)
        assert field["fits_entire_target"] is True


@pytest.mark.parametrize(
    ("eyepiece_mm", "fits", "label"), [(20, True, "good"), (4, False, "too_tight")]
)
async def test_sun_reports_the_eyepiece_field(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    eyepiece_mm: float, fits: bool, label: str,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        response = await client.call_tool("nadir_target_observability", {
            "location": {"latitude": 41.76, "longitude": -2.47}, "target": "Sun",
            "start": "2026-12-26T10:00+01:00", "end": "2026-12-26T16:00+01:00",
            "telescope": {"focal_mm": 400, "aperture_mm": 40},
            "eyepiece": {"focal_mm": eyepiece_mm, "afov_deg": 50}, "min_altitude_deg": 10,
        })
    data = response.structured_content
    assert data is not None
    field = data["field_of_view"]
    assert field["magnification"] == 400 / eyepiece_mm
    assert field["width_deg"] == pytest.approx(50 * eyepiece_mm / 400)
    # Near perihelion the disk is about 32.5 arcmin across.
    assert field["catalog_major_deg"] * 60 == pytest.approx(32.53, abs=0.02)
    assert field["fits_entire_target"] is fits
    assert data["framing_label"] == label


async def test_incomplete_equipment_keeps_sky_geometry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        response = await client.call_tool("nadir_target_observability", {
            "location": {"latitude": 40, "longitude": -3},
            "target": "M 31", "telescope": {"focal_mm": 800, "aperture_mm": 80},
            "start": "2026-10-25T01:00+02:00", "end": "2026-10-25T04:00+01:00",
        })
        data = response.structured_content
        assert data is not None
        assert data["field_of_view"] is None
        assert "eyepiece" in data["equipment_warning"] and "camera" in data["equipment_warning"]
        assert data["culmination_time"]
        assert data["culmination_at_input_offset"] is None


async def test_fractional_offsets_and_partial_final_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        visual = await client.call_tool("nadir_target_observability", {
            "location": {"latitude": 27.7172, "longitude": 85.324, "elevation_m": 1400},
            "target": "M42",
            "start": "2026-12-15T19:00+05:45", "end": "2026-12-15T23:03+05:45",
            "telescope": {"aperture_mm": 80, "focal_mm": 480},
            "eyepiece": {"focal_mm": 20, "afov_deg": 68},
        })
        data = visual.structured_content
        assert data is not None
        assert data["culmination_at_input_offset"] == "2026-12-15T23:03:00+05:45"
        assert data["minutes_above_min_altitude"] == 147
        assert data["field_of_view"]["magnification"] == 24
        assert data["field_of_view"]["fits_entire_target"] is True

        args = {
            "target": "M42", "location": {"latitude": -43.95, "longitude": -176.55},
            "telescope": {"focal_mm": 600, "aperture_mm": 100}, "reducer": 0.8,
            "camera": {"pixel_um": 3.76, "sensor_width_mm": 23.5, "sensor_height_mm": 15.6},
        }
        end = "2026-12-16T01:13:00+13:45"
        photo = await client.call_tool("nadir_target_observability", {
            **args, "start": "2026-12-15T22:00+13:45", "end": end, "include_curve": True,
        })
        data = photo.structured_content
        assert data is not None
        assert data["culmination_at_input_offset"] == end
        assert data["altitude_curve"][-1]["when"] == data["culmination_time"]
        assert data["field_of_view"]["effective_focal_mm"] == 480
        frame = await client.call_tool("nadir_compose_frame", {
            **args, "when": end, "include_svg": False,
        })
        result = frame.structured_content
        assert result is not None
        assert result["target_position"]["altitude_deg"] == pytest.approx(data["max_altitude_deg"])
        assert result["fov_width_deg"] == pytest.approx(data["field_of_view"]["width_deg"])
        assert result["assumed_seeing_arcsec"] == 2
        check = await client.call_tool("nadir_check_sampling", {
            "focal_mm": 480, "pixel_um": 3.76, "expected_seeing_arcsec": 2,
        })
        assert check.structured_content is not None
        assert check.structured_content["verdict"] == "undersampled"
        assert check.structured_content["expected_seeing_arcsec"] == 2
        assert check.structured_content["seeing_fwhm_px"] == pytest.approx(1.238, abs=0.001)
        assert check.structured_content["well_sampled_seeing_range_arcsec"] == pytest.approx(
            [2.26204, 4.84723], abs=0.00001
        )
        assert "1.24 px" in check.structured_content["assumption"]


async def test_first_contact_introduces_nadir() -> None:
    async with Client(mcp) as local, Client(portable) as remote:
        for client in (local, remote):
            text = client.instructions
            assert text is not None
            assert len(text) < 2000  # Some hosts truncate longer server instructions.
            assert "certified solar filter" in text
            assert "Planets, comets and the Moon are not available" in text
            names = {t.name for t in await client.list_tools()}
            assert set(re.findall(r"nadir_\w+", text)) <= names
        assert "remember observing sites, telescopes" in (local.instructions or "")
        tools = {t.name: t.description or "" for t in await local.list_tools()}
        headline = {name: text.splitlines()[0] for name, text in tools.items()}
        assert "eyepiece" in headline["nadir_target_observability"]
        assert "camera" in headline["nadir_compose_frame"]
        for name in (
            "nadir_target_observability", "nadir_compose_frame", "nadir_get_sun_now",
            "nadir_eclipse_circumstances",
        ):
            assert "solar filter" in tools[name]


async def test_missing_camera_error_does_not_suggest_a_rejected_eyepiece(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    async with Client(mcp) as client:
        result = await client.call_tool("nadir_compose_frame", {
            "target": "Sun", "when": "2026-12-27T13:10:00+01:00",
            "location": {"latitude": 41.76, "longitude": -2.46},
            "telescope": {"focal_mm": 400, "aperture_mm": 40},
        }, raise_on_error=False)
    assert result.is_error
    message = str(result.content)
    assert "telescope and camera" in message
    assert "telescope and eyepiece" not in message


@pytest.mark.parametrize("path", [
    r"\\host\share", "//host/share", r"\\?\UNC\host\share", r"/\host\x",
])
async def test_calibration_rejects_network_shares(path: str) -> None:
    async with Client(mcp) as client:
        result = await client.call_tool("nadir_calibration_gaps", {
            "lights_dir": path, "darks_dir": "/tmp", "darks_per_set": 1,
        }, raise_on_error=False)
    assert result.is_error
    assert "Network share paths" in str(result.content)


def test_horizon_profile_size_is_bounded() -> None:
    points = tuple((i / 2, 10.0) for i in range(361))
    with pytest.raises(ValidationError):
        Location(name="Test", latitude=0, longitude=0, horizon_profile=points)
    Location(name="Test", latitude=0, longitude=0, horizon_profile=points[:360])
