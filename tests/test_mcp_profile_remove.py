"""Tests for the nadir_remove_<entity> MCP tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from nadir.mcp.server import (
    remove_camera,
    remove_eyepiece,  # noqa: F401
    remove_location,
    remove_setup,
    remove_telescope,
    save_camera,
    save_location,
    save_setup,
    save_telescope,
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestRemoveSimple:
    async def test_remove_returns_entry(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        removed = await remove_location(slug="pedralba")
        assert removed["slug"] == "pedralba"
        assert "pedralba" not in store.load_locations()

    async def test_remove_missing_errors(self) -> None:
        with pytest.raises(store.ProfileEntryNotFound):
            await remove_location(slug="ghost")


class TestRemoveWithDependents:
    async def _seed(self) -> None:
        await save_telescope(
            name="Newton", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        await save_camera(
            name="Cam", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11, sensor_height_mm=11,
        )
        await save_setup(
            name="Combo", mode="imaging",
            telescope="newton", camera="cam",
        )

    async def test_remove_telescope_with_dependents_fails_with_list(self) -> None:
        await self._seed()
        with pytest.raises(ValueError) as exc:
            await remove_telescope(slug="newton")
        msg = str(exc.value)
        assert "combo" in msg.lower()
        assert "setup" in msg.lower()

    async def test_remove_camera_with_dependents_fails(self) -> None:
        await self._seed()
        with pytest.raises(ValueError, match="combo"):
            await remove_camera(slug="cam")

    async def test_remove_setup_works_independently(self) -> None:
        await self._seed()
        removed = await remove_setup(slug="combo")
        assert removed["slug"] == "combo"
