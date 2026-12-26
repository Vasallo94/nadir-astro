"""End-to-end test for the MCP 'frame' tool with mocked feeds."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pytest_httpx import HTTPXMock

from nadir.mcp.server import compose_frame, resolve_place

_FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "feeds"
_FIXTURE_DATE = "2026-04-26"
_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_OPEN_METEO_URL = "https://api.open-meteo.com/v1/elevation"


def _load(group: str, name: str) -> Any:
    path = _FIXTURE_ROOT / group / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestMcpResolvePlace:
    async def test_returns_full_location_dict(self, httpx_mock: HTTPXMock) -> None:
        nominatim_payload = _load("nominatim", "mahon")
        lat = float(nominatim_payload[0]["lat"])
        lon = float(nominatim_payload[0]["lon"])
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=nominatim_payload,
        )
        httpx_mock.add_response(
            url=f"{_OPEN_METEO_URL}?latitude={lat}&longitude={lon}",
            json=_load("open_meteo", "elevation_mahon"),
        )
        result = await resolve_place("Mahón")
        assert {"name", "latitude", "longitude", "elevation_m", "bortle"} <= result.keys()
        assert result["elevation_m"] > 0


class TestMcpFrame:
    async def test_full_pipeline_solar(self) -> None:
        location_dict = {
            "name": "Mahón",
            "latitude": 39.8896,
            "longitude": 4.2658,
            "elevation_m": 16.0,
        }
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        result = await compose_frame(
            target="Sun",
            location=location_dict,
            telescope={"focal_mm": 800.0, "aperture_mm": 100.0, "name": "HelioStar 100Ha"},
            camera={
                "pixel_um": 9.0, "sensor_width_mm": 14.47,
                "sensor_height_mm": 9.94, "name": "ASI432MM",
            },
            barlow=5.0,
            when=when,
        )
        assert "target_position" in result
        assert "image_scale_arcsec_per_px" in result
        assert "fov_width_deg" in result
        assert "target_fits_in_frame" in result
        assert result["target_fits_in_frame"] is False  # 5x Barlow
        assert "svg" in result
        assert result["svg"].startswith("<svg")

    async def test_include_svg_false_omits_svg_key(self) -> None:
        location_dict = {
            "name": "Mahón", "latitude": 39.8896, "longitude": 4.2658, "elevation_m": 16.0,
        }
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        result = await compose_frame(
            target="Sun",
            location=location_dict,
            telescope={"focal_mm": 800.0, "aperture_mm": 100.0, "name": "HelioStar"},
            camera={
                "pixel_um": 9.0, "sensor_width_mm": 14.47,
                "sensor_height_mm": 9.94, "name": "ASI432MM",
            },
            barlow=1.0,
            when=when,
            include_svg=False,
        )
        assert "svg" not in result

    async def test_frame_rejects_group_with_actionable_error(
        self, mini_opennc: None
    ) -> None:
        """compose_frame() raises ValueError with 'frame_group' and member count."""
        location_dict = {
            "name": "Maó", "latitude": 39.89, "longitude": 4.27, "elevation_m": 9.0,
        }
        when = datetime(2027, 3, 15, 1, 30, tzinfo=UTC)
        with pytest.raises(ValueError) as exc:
            await compose_frame(
                target="Leo Triplet",
                location=location_dict,
                telescope={
                    "focal_mm": 1000.0, "aperture_mm": 200.0, "name": "Newton 200/1000",
                },
                camera={
                    "pixel_um": 3.76, "sensor_width_mm": 11.3,
                    "sensor_height_mm": 11.3, "name": "ASI533MC",
                },
                when=when,
            )
        msg = str(exc.value)
        assert "Leo Triplet" in msg
        assert "frame_group" in msg
        assert "3" in msg  # number of members


async def test_unknown_angular_size_has_no_fit_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    result = await compose_frame(
        target="Horsehead Nebula", when=datetime(2026, 12, 1, tzinfo=UTC),
        location={"name": "Test", "latitude": 40, "longitude": 0},
        telescope={"focal_mm": 800, "aperture_mm": 100},
        camera={"pixel_um": 4, "sensor_width_mm": 24, "sensor_height_mm": 16},
    )
    assert result["target_fits_in_frame"] is None
    assert "size unknown" in result["svg"]


async def test_quito_local_time_has_correct_utc_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    result = await compose_frame(
        target="Pleiades", when=datetime.fromisoformat("2026-12-15T22:00:00-05:00"),
        location={"name": "Quito", "latitude": -0.18, "longitude": -78.47},
        telescope={"focal_mm": 135, "aperture_mm": 48.2},
        camera={"pixel_um": 3.9, "sensor_width_mm": 23.5, "sensor_height_mm": 15.6},
    )
    assert "2026-12-16 03:00 UTC" in result["svg"]
