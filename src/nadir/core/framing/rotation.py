"""Fit a centered catalog ellipse in a rectangular angular field."""

from math import asin, degrees, hypot, isclose, isfinite, sqrt

from pydantic import BaseModel, ConfigDict, Field


class RotationFit(BaseModel):
    """Best relative orientation of the full catalog ellipse, without padding."""

    major_arcmin: float
    minor_arcmin: float
    angle_to_width_deg: float | None = Field(
        description="Acute angle from the sensor width to the major axis. Null for circles."
    )
    sensor_width_pa_deg: float | None = Field(
        description="One optimal width-axis PA east of north, modulo 180. Requires catalog PA."
    )
    projected_width_deg: float
    projected_height_deg: float
    field_fraction: float = Field(description="Largest fraction of either sensor side used.")
    fits: bool
    model_config = ConfigDict(frozen=True)


def optimal_rotation(
    width_deg: float,
    height_deg: float,
    major_arcmin: float | None,
    minor_arcmin: float | None,
    pa_deg: float | None,
) -> RotationFit | None:
    """Minimize the larger of the two projected diameter-to-field ratios."""
    if not all(isfinite(x) and x > 0 for x in (width_deg, height_deg)):
        raise ValueError("Field dimensions must be finite and positive")
    if major_arcmin is None or minor_arcmin is None:
        return None
    if not 0 < minor_arcmin <= major_arcmin or not isfinite(major_arcmin):
        return None
    a, b = major_arcmin / 60, minor_arcmin / 60
    # For angle t, x² = a² - (a²-b²)sin²(t), y² = a²+b²-x².
    # Equalize x/W and y/H, clamping to the reachable projection range.
    scale = hypot(a, b) / hypot(width_deg, height_deg)
    x = min(a, max(b, scale * width_deg))
    y = min(a, max(b, scale * height_deg))
    angle = width_pa = None
    if a > b:
        angle = degrees(asin(sqrt((a * a - x * x) / (a * a - b * b))))
        if pa_deg is not None:
            width_pa = (pa_deg - angle) % 180
    fraction = max(x / width_deg, y / height_deg)
    return RotationFit(
        major_arcmin=major_arcmin, minor_arcmin=minor_arcmin,
        angle_to_width_deg=angle, sensor_width_pa_deg=width_pa,
        projected_width_deg=x, projected_height_deg=y, field_fraction=fraction,
        fits=fraction <= 1 or isclose(fraction, 1, rel_tol=1e-12),
    )
