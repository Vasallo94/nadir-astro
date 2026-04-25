"""FastMCP server exposing Nadir's core astrophotography tools.

Run with:
    uv run nadir-mcp

Or register in Claude Desktop / any MCP client with:
    {
      "mcpServers": {
        "nadir": { "command": "uv", "args": ["run", "nadir-mcp"] }
      }
    }
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.feeds.noaa_swpc import fetch_solar_status

mcp: FastMCP = FastMCP("nadir")


@mcp.tool
def image_scale(focal_mm: float, pixel_um: float) -> dict[str, float]:
    """Compute image scale in arcseconds per pixel.

    Args:
        focal_mm: Effective focal length in mm (include Barlow/reducer).
        pixel_um: Pixel pitch in microns.

    Returns:
        A dict with ``scale_arcsec_per_px``.
    """
    return {"scale_arcsec_per_px": compute_image_scale(focal_mm, pixel_um)}


@mcp.tool
def field_of_view(
    focal_mm: float,
    sensor_width_mm: float,
    sensor_height_mm: float,
) -> dict[str, float]:
    """Compute sensor field of view in degrees.

    Args:
        focal_mm: Effective focal length in mm.
        sensor_width_mm: Sensor width in mm.
        sensor_height_mm: Sensor height in mm.

    Returns:
        A dict with ``width_deg`` and ``height_deg``.
    """
    width_deg, height_deg = compute_fov(focal_mm, sensor_width_mm, sensor_height_mm)
    return {"width_deg": width_deg, "height_deg": height_deg}


@mcp.tool
def sampling_check(
    focal_mm: float,
    pixel_um: float,
    expected_seeing_arcsec: float,
) -> dict[str, Any]:
    """Evaluate sampling (under / well / over) for a given setup and seeing.

    Args:
        focal_mm: Effective focal length in mm.
        pixel_um: Pixel pitch in microns.
        expected_seeing_arcsec: Expected FWHM seeing at the site/epoch.

    Returns:
        A dict with ``scale_arcsec_per_px``, ``nyquist_seeing_arcsec``, and
        ``verdict`` ("undersampled" | "well-sampled" | "oversampled").
    """
    scale = compute_image_scale(focal_mm, pixel_um)
    result = check_sampling(scale, expected_seeing_arcsec)
    return {
        "scale_arcsec_per_px": result.scale_arcsec_per_px,
        "nyquist_seeing_arcsec": result.nyquist_seeing_arcsec,
        "verdict": result.verdict,
    }


@mcp.tool
async def sun_now() -> dict[str, Any]:
    """Snapshot of current solar activity from NOAA SWPC.

    Returns:
        A dict with ``captured_at`` (ISO UTC), ``active_regions`` (list
        filtered to the most recent reporting day), ``latest_xray_flux``,
        ``peak_xray_flux_6h`` (both GOES long-channel, classified A/B/C/M/X),
        and ``latest_kp`` (planetary K-index).
    """
    status = await fetch_solar_status()
    return status.model_dump(mode="json")


def main() -> None:
    """Entry point for the ``nadir-mcp`` console script."""
    mcp.run()


if __name__ == "__main__":
    main()
