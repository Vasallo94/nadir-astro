"""Tests for MCP acquisition recommendation tool."""

from __future__ import annotations

from typing import Any

from nadir.mcp.server import recommend_acquisition


async def test_recommend_acquisition_for_m51(mini_opennc: None) -> None:
    result: dict[str, Any] = await recommend_acquisition(
        target="M 51",
        duration_minutes=90,
        location={
            "name": "Test",
            "latitude": 41.5,
            "longitude": -4.6,
            "elevation_m": 700,
            "bortle": 5,
        },
        telescope={"name": "FF80", "focal_mm": 600, "aperture_mm": 80},
        camera={
            "name": "ASI2600MC",
            "pixel_um": 3.76,
            "sensor_width_mm": 23.5,
            "sensor_height_mm": 15.7,
        },
    )

    assert result["exposure_seconds"] == 120
    assert result["frame_count"] == 45
    assert (
        "broadband" in result["filter_recommendation"].lower()
        or "uv/ir" in result["filter_recommendation"].lower()
    )
