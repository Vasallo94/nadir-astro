"""Verify catalog ellipse projections independently of the optimizer."""

from math import cos, hypot, radians, sin
from pathlib import Path

import pytest
from fastmcp import Client

from nadir.core.framing.rotation import optimal_rotation
from nadir.mcp.server import mcp


@pytest.mark.parametrize(("width", "height"), [(2.24, 1.5), (1.55, 2.3), (2, 2), (5, 1), (1, 5)])
def test_optimum_against_angle_sweep(width: float, height: float) -> None:
    fit = optimal_rotation(width, height, 160, 40, 15)
    assert fit and fit.angle_to_width_deg is not None
    assert fit.sensor_width_pa_deg == pytest.approx((15 - fit.angle_to_width_deg) % 180)

    def fraction(deg: float) -> float:
        c, s = cos(radians(deg)), sin(radians(deg))
        return max(hypot(160 * c, 40 * s) / (60 * width), hypot(160 * s, 40 * c) / (60 * height))

    assert fraction(fit.angle_to_width_deg) == pytest.approx(fit.field_fraction)
    assert fit.field_fraction <= min(fraction(i / 100) for i in range(9001)) + 1e-12


def test_diagonal_alone_is_insufficient() -> None:
    assert hypot(2.24, 1.5) * 60 > 160
    fit = optimal_rotation(2.24, 1.50, 160, 40, None)
    assert fit and not fit.fits and fit.sensor_width_pa_deg is None
    assert fit.angle_to_width_deg == pytest.approx(32.21579)
    assert fit.field_fraction == pytest.approx(1.01961847)
    wider = optimal_rotation(2.30, 1.55, 160, 40, None)
    assert wider and wider.fits


def test_circular_and_unknown_extents() -> None:
    circle = optimal_rotation(1, 2, 60, 60, None)
    assert circle and circle.fits and circle.angle_to_width_deg is None
    assert optimal_rotation(1, 2, 60, None, None) is None
    assert optimal_rotation(1, 2, None, None, None) is None


async def test_mcp_views_agree_on_california(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    args = {
        "target": "NGC 1499", "location": {"latitude": 42, "longitude": 0},
        "telescope": {"focal_mm": 600, "aperture_mm": 80},
        "camera": {"pixel_um": 3.76, "sensor_width_mm": 23.5, "sensor_height_mm": 15.7},
    }
    when = "2026-12-10T21:00Z"
    async with Client(mcp) as client:
        frame = await client.call_tool("nadir_compose_frame", {**args, "when": when})
        obs = await client.call_tool("nadir_target_observability", {
            **args, "start": when, "end": "2026-12-11T03:00Z",
        })
    data = frame.structured_content
    assert data and obs.structured_content
    field = obs.structured_content["field_of_view"]
    assert data["rotation_fit"] == field["rotation_fit"]
    assert data["rotation_fit"]["fits"] is field["fits_entire_target"] is False
    assert "Sensor width PA unknown" in data["svg"]
