"""Tests for MCP acquisition recommendation tool."""

from __future__ import annotations

from typing import Any

import pytest

from nadir.mcp.server import recommend_acquisition


def _inline_context(bortle: int = 5) -> dict[str, Any]:
    return {
        "location": {
            "name": "Test",
            "latitude": 41.5,
            "longitude": -4.6,
            "elevation_m": 700,
            "bortle": bortle,
        },
        "telescope": {"name": "FF80", "focal_mm": 600, "aperture_mm": 80},
        "camera": {
            "name": "ASI2600MC",
            "pixel_um": 3.76,
            "sensor_width_mm": 23.5,
            "sensor_height_mm": 15.7,
        },
    }


async def test_recommend_acquisition_for_m51(mini_opennc: None) -> None:
    result: dict[str, Any] = await recommend_acquisition(
        target="M 51",
        duration_minutes=90,
        **_inline_context(),
    )

    assert result["exposure_seconds"] == 120
    assert result["frame_count"] == 45
    assert (
        "broadband" in result["filter_recommendation"].lower()
        or "uv/ir" in result["filter_recommendation"].lower()
    )


@pytest.mark.parametrize("target", ["Sun", "Leo Triplet"])
async def test_recommend_acquisition_rejects_non_single_dso_targets(
    mini_opennc: None, target: str
) -> None:
    with pytest.raises(ValueError, match="single deep-sky targets"):
        await recommend_acquisition(
            target=target,
            duration_minutes=90,
            **_inline_context(),
        )


@pytest.mark.parametrize(
    ("duration_minutes", "message"),
    [
        (0, "available_duration must be longer than zero seconds"),
        (1, "available_duration must be at least as long as the recommended exposure"),
    ],
)
async def test_recommend_acquisition_propagates_duration_validation(
    mini_opennc: None, duration_minutes: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        await recommend_acquisition(
            target="M 51",
            duration_minutes=duration_minutes,
            **_inline_context(),
        )


async def test_recommend_acquisition_uses_location_bortle(
    mini_opennc: None,
) -> None:
    result: dict[str, Any] = await recommend_acquisition(
        target="M 51",
        duration_minutes=90,
        **_inline_context(bortle=7),
    )

    assert result["exposure_seconds"] == 90
    assert result["frame_count"] == 60
