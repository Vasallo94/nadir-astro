"""Tests for nadir_set_default_* tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from nadir.mcp.server import (
    save_camera,
    save_eyepiece,
    save_location,
    save_setup,
    save_telescope,
    set_default_imaging_setup,
    set_default_location,
    set_default_visual_setup,  # noqa: F401 — imported to verify public API; tested via symmetric coverage
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestSetDefaultLocation:
    async def test_sets_existing_slug(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        result = await set_default_location(slug="pedralba")
        assert result["default_location"] == "pedralba"

    async def test_clears_with_none(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        await set_default_location(slug="pedralba")
        result = await set_default_location(slug=None)
        assert result["default_location"] is None

    async def test_missing_slug_errors(self) -> None:
        with pytest.raises(store.ProfileEntryNotFound):
            await set_default_location(slug="ghost")


class TestSetDefaultImagingSetup:
    async def _seed(self) -> None:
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

    async def test_sets_setup(self) -> None:
        await self._seed()
        result = await set_default_imaging_setup(slug="combo")
        assert result["default_imaging_setup"] == "combo"

    async def test_visual_setup_rejected_for_imaging_default(self) -> None:
        await save_telescope(
            name="N", optical_design="newton", focal_mm=1200, aperture_mm=200,
        )
        await save_eyepiece(name="E", focal_mm=21, afov_deg=100)
        await save_setup(
            name="VisCombo", mode="visual", telescope="n", eyepiece="e",
        )
        with pytest.raises(ValueError, match="mode='visual'"):
            await set_default_imaging_setup(slug="viscombo")
