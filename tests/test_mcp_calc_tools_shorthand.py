"""Tests for the shorthand contract of calculation tools."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.mcp.server import (
    compose_frame,
    sampling_check,
    save_camera,
    save_location,
    save_setup,
    save_telescope,
    set_default_imaging_setup,
    set_default_location,
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


async def _seed_imaging_profile() -> None:
    await save_location(
        name="Teruel", latitude=40.406, longitude=-1.444, elevation_m=915,
        bortle=2,
    )
    await save_telescope(
        name="Newton 1200", optical_design="newton",
        focal_mm=1200, aperture_mm=200,
    )
    await save_camera(
        name="ASI533MM", sensor_type="mono",
        pixel_um=3.76, sensor_width_mm=11.31, sensor_height_mm=11.31,
    )
    await save_setup(
        name="Imaging combo", mode="imaging",
        telescope="newton-1200", camera="asi533mm",
    )


WHEN_OCT = datetime(2026, 10, 15, 22, 0, tzinfo=UTC).isoformat()


class TestComposeFrameShorthand:
    async def test_setup_slug_only(self) -> None:
        await _seed_imaging_profile()
        result = await compose_frame(
            target="Sun",
            location="teruel",
            setup="imaging-combo",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        assert result["target_position"]["target"]["type"] == "solar"
        assert "image_scale_arcsec_per_px" in result

    async def test_components_only_no_setup(self) -> None:
        await _seed_imaging_profile()
        result = await compose_frame(
            target="Sun",
            location="teruel",
            telescope="newton-1200",
            camera="asi533mm",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        assert "image_scale_arcsec_per_px" in result

    async def test_inline_barlow_overrides_setup(self) -> None:
        await _seed_imaging_profile()
        r1 = await compose_frame(
            target="Sun",
            location="teruel",
            setup="imaging-combo",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        r2 = await compose_frame(
            target="Sun",
            location="teruel",
            setup="imaging-combo",
            barlow=2.0,
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        # 2x barlow doubles effective focal → halves FOV
        assert r2["fov_width_deg"] < r1["fov_width_deg"]

    async def test_uses_defaults_when_unspecified(self) -> None:
        await _seed_imaging_profile()
        await set_default_location(slug="teruel")
        await set_default_imaging_setup(slug="imaging-combo")
        result = await compose_frame(
            target="Sun",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        assert result["location"]["name"] == "Teruel"

    async def test_unknown_setup_slug_errors(self) -> None:
        await _seed_imaging_profile()
        with pytest.raises(store.ProfileEntryNotFound):
            await compose_frame(
                target="Sun",
                location="teruel",
                setup="ghost",
                when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
                include_svg=False,
            )


class TestSamplingCheckContract:
    def test_sampling_check_reports_regime_and_assumption(self) -> None:
        result = sampling_check(
            focal_mm=800,
            pixel_um=9,
            expected_seeing_arcsec=3,
            regime="lucky-imaging",
        )

        assert result["regime"] == "lucky-imaging"
        assert "lucky" in result["assumption"]


@pytest.mark.usefixtures("mini_opennc")
class TestBuildSessionPlanShorthand:
    @pytest.fixture(autouse=True)
    def offline(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def no_forecast(*args: object, **kwargs: object) -> None:
            return None

        monkeypatch.setattr("nadir.planner.service._safe_get_forecast", no_forecast)

    async def test_uses_default_setup(self) -> None:
        await _seed_imaging_profile()
        await set_default_location(slug="teruel")
        await set_default_imaging_setup(slug="imaging-combo")
        from nadir.mcp.server import build_session_plan
        result = await build_session_plan(
            start=datetime(2026, 5, 11, 21, 0, tzinfo=UTC),
            end=datetime(2026, 5, 12, 4, 0, tzinfo=UTC),
            preferences={"mode": "imaging", "max_targets": 2},
        )
        assert "recommended_targets" in result

    async def test_setup_overridden_by_components(self) -> None:
        await _seed_imaging_profile()
        from nadir.mcp.server import rank_targets
        result = await rank_targets(
            start=datetime(2026, 5, 11, 21, 0, tzinfo=UTC),
            end=datetime(2026, 5, 12, 4, 0, tzinfo=UTC),
            location="teruel",
            setup="imaging-combo",
            barlow=2.0,
            preferences={"mode": "imaging", "max_targets": 2},
        )
        assert "targets" in result
        assert "total_count" in result
