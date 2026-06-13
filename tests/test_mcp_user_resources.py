"""Tests for nadir://user/* resources."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nadir.mcp.server import (
    save_camera,
    save_filter,
    save_location,
    save_setup,
    save_telescope,
    user_cameras_resource,
    user_eyepieces_resource,
    user_filters_resource,
    user_locations_resource,
    user_profile_resource,
    user_setups_resource,
    user_telescopes_resource,
)


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestEmptyProfileResources:
    async def test_profile_returns_defaults(self) -> None:
        payload = json.loads(await user_profile_resource())
        assert payload["default_location"] is None
        assert payload["schema_version"] == 1
        assert payload["is_empty"] is True
        assert payload["entity_counts"] == {
            "locations": 0,
            "telescopes": 0,
            "cameras": 0,
            "eyepieces": 0,
            "filters": 0,
            "setups": 0,
        }

    async def test_locations_returns_empty_list(self) -> None:
        payload = json.loads(await user_locations_resource())
        assert payload == {"schema_version": 1, "entries": []}

    async def test_all_entity_resources_empty(self) -> None:
        for fn in (
            user_telescopes_resource,
            user_cameras_resource,
            user_eyepieces_resource,
            user_filters_resource,
            user_setups_resource,
        ):
            payload = json.loads(await fn())
            assert payload["entries"] == []


class TestPopulatedResources:
    async def test_locations_after_save(self) -> None:
        await save_location(
            name="Teruel", latitude=40.406, longitude=-1.444, elevation_m=915,
        )
        payload = json.loads(await user_locations_resource())
        assert len(payload["entries"]) == 1
        assert payload["entries"][0]["slug"] == "teruel"

    async def test_profile_counts_after_save(self) -> None:
        await save_location(
            name="Teruel", latitude=40.406, longitude=-1.444, elevation_m=915,
        )
        payload = json.loads(await user_profile_resource())
        assert payload["is_empty"] is False
        assert payload["entity_counts"]["locations"] == 1

    async def test_profile_counts_filter_and_is_not_empty(self) -> None:
        await save_filter(
            name="Optolong L-eXtreme",
            slug="l-extreme",
            filter_type="dual-band",
            compatible_modes=["imaging"],
            compatible_sensors=["osc"],
            bands=["ha", "oiii"],
            bandwidth_nm=7.0,
        )

        payload = json.loads(await user_profile_resource())

        assert payload["is_empty"] is False
        assert payload["entity_counts"]["filters"] == 1

    async def test_setups_listing(self) -> None:
        await save_telescope(
            name="N", optical_design="newton", focal_mm=1200, aperture_mm=200,
        )
        await save_camera(
            name="C", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11, sensor_height_mm=11,
        )
        await save_setup(
            name="Combo", mode="imaging", telescope="n", camera="c",
        )
        payload = json.loads(await user_setups_resource())
        slugs = [e["slug"] for e in payload["entries"]]
        assert "combo" in slugs


class TestProfileUsageDoc:
    def test_doc_includes_required_sections(self) -> None:
        from nadir.mcp.server import profile_usage_resource
        text = profile_usage_resource()
        assert "On first session" in text
        assert "opportunistic capture" in text
        assert "register_missing" in text
        assert "Pattern: delete something used by a setup" in text
