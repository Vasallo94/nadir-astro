"""Tests for the nadir_save_<entity> MCP tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from nadir.mcp.server import (
    save_camera,
    save_eyepiece,
    save_location,
    save_setup,
    save_telescope,
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestSaveLocation:
    async def test_returns_entry_with_slug(self) -> None:
        result = await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        assert result["slug"] == "pedralba"
        assert result["name"] == "Pedralba"

    async def test_persists(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        loaded = store.load_locations()
        assert "pedralba" in loaded

    async def test_explicit_slug_wins(self) -> None:
        result = await save_location(
            slug="custom", name="Pedralba",
            latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        assert result["slug"] == "custom"

    async def test_collision_appends_suffix(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        result = await save_location(
            name="Pedralba", latitude=42.0, longitude=-6.7, elevation_m=850,
        )
        assert result["slug"] == "pedralba-2"

    async def test_overwrite_existing_required_for_same_slug(self) -> None:
        await save_location(
            slug="pedralba", name="Pedralba",
            latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        with pytest.raises(store.ProfileEntryExists):
            await save_location(
                slug="pedralba", name="Pedralba",
                latitude=42.0, longitude=-6.7, elevation_m=850,
                overwrite_existing=False,
            )

    async def test_overwrite_true_replaces(self) -> None:
        await save_location(
            slug="pedralba", name="Pedralba",
            latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        result = await save_location(
            slug="pedralba", name="Pedralba",
            latitude=42.0, longitude=-6.7, elevation_m=850,
            overwrite_existing=True,
        )
        assert result["elevation_m"] == 850


class TestSaveTelescope:
    async def test_minimal_save(self) -> None:
        r = await save_telescope(
            name="Newton 1200", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        assert r["slug"] == "newton-1200"
        assert r["focal_mm"] == 1200


class TestSaveCamera:
    async def test_minimal_save(self) -> None:
        r = await save_camera(
            name="ASI533MM", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11.31, sensor_height_mm=11.31,
        )
        assert r["sensor_type"] == "mono"
        assert r["slug"] == "asi533mm"


class TestSaveEyepiece:
    async def test_minimal_save(self) -> None:
        r = await save_eyepiece(name="Ethos 21", focal_mm=21, afov_deg=100)
        assert r["focal_mm"] == 21
        assert r["slug"] == "ethos-21"

    async def test_zoom_eyepiece_persists_focal_and_afov_ranges(self) -> None:
        r = await save_eyepiece(
            name="Baader Hyperion Zoom Mark IV",
            focal_mm=16,
            afov_deg=60,
            focal_min_mm=8,
            focal_max_mm=24,
            afov_min_deg=50,
            afov_max_deg=68,
        )

        assert r["focal_min_mm"] == 8
        assert r["focal_max_mm"] == 24
        assert r["afov_min_deg"] == 50
        assert r["afov_max_deg"] == 68


class TestSaveSetup:
    async def test_imaging_setup(self) -> None:
        # Save deps first
        await save_telescope(
            name="Newton 1200", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        await save_camera(
            name="ASI533MM", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11.31, sensor_height_mm=11.31,
        )
        r = await save_setup(
            name="Imaging combo", mode="imaging",
            telescope="newton-1200", camera="asi533mm",
        )
        assert r["mode"] == "imaging"
        assert r["camera"] == "asi533mm"

    async def test_imaging_setup_missing_camera_fails(self) -> None:
        await save_telescope(
            name="Newton 1200", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        with pytest.raises(Exception, match="imaging"):
            await save_setup(
                name="Bad combo", mode="imaging",
                telescope="newton-1200",
            )
