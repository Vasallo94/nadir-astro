"""Imaging calculations for astrophotography.

Pure functions for sampling, field of view, and related equipment math.
All inputs use SI-ish practical units (mm for focal/sensor, µm for pixel pitch,
arcsec for angular measures). No astropy dependency here — kept intentionally
lightweight so this module is trivially testable and importable.
"""

from __future__ import annotations

import math
from typing import Literal, NamedTuple

# 1 radian in arcseconds (= 180 * 3600 / pi). The rounded "206.265"/µm factor
# is the standard astrophotography shortcut used below.
_ARCSEC_PER_RADIAN: float = 206_264.806_247_096_37


Verdict = Literal["undersampled", "well-sampled", "oversampled"]


class SamplingResult(NamedTuple):
    """Result of a sampling vs. seeing check."""

    scale_arcsec_per_px: float
    nyquist_seeing_arcsec: float
    verdict: Verdict


def compute_image_scale(focal_mm: float, pixel_um: float) -> float:
    """Compute image scale in arcsec/pixel.

    Formula:
        scale ["/px] = 206.265 * pixel_um / focal_mm

    Args:
        focal_mm: Effective focal length in mm (include Barlow/reducer).
        pixel_um: Pixel pitch in microns.

    Returns:
        Arcseconds per pixel.

    Raises:
        ValueError: If either argument is non-positive.

    Examples:
        >>> round(compute_image_scale(800, 9.0), 4)
        2.3204
        >>> round(compute_image_scale(4000, 9.0), 4)  # 800mm with 5x Barlow
        0.4641
    """
    if focal_mm <= 0:
        raise ValueError("focal_mm must be positive")
    if pixel_um <= 0:
        raise ValueError("pixel_um must be positive")
    return (206.265 * pixel_um) / focal_mm


def compute_fov(
    focal_mm: float,
    sensor_width_mm: float,
    sensor_height_mm: float,
) -> tuple[float, float]:
    """Compute field of view in degrees.

    Args:
        focal_mm: Effective focal length in mm.
        sensor_width_mm: Sensor width in mm.
        sensor_height_mm: Sensor height in mm.

    Returns:
        (width_deg, height_deg).

    Raises:
        ValueError: If any argument is non-positive.

    Examples:
        >>> w, h = compute_fov(480, 23.5, 15.7)  # FF80-APO + ASI2600MC
        >>> round(w, 3), round(h, 3)
        (2.803, 1.874)
    """
    if focal_mm <= 0:
        raise ValueError("focal_mm must be positive")
    if sensor_width_mm <= 0 or sensor_height_mm <= 0:
        raise ValueError("sensor dimensions must be positive")

    width = math.degrees(2.0 * math.atan(sensor_width_mm / (2.0 * focal_mm)))
    height = math.degrees(2.0 * math.atan(sensor_height_mm / (2.0 * focal_mm)))
    return (width, height)


def check_sampling(
    scale_arcsec_per_px: float,
    expected_seeing_arcsec: float,
) -> SamplingResult:
    """Evaluate whether the image scale matches expected seeing.

    Nyquist criterion: to resolve a feature of angular size θ, image scale
    should be ≤ θ / 2. So the *minimum seeing* that justifies a given image
    scale is ``2 * scale``.

    Tolerance bands:
        - Expected seeing > 1.5 * Nyquist -> undersampled (losing detail)
        - Expected seeing < 0.7 * Nyquist -> oversampled (wasting photons)
        - Otherwise -> well-sampled

    Args:
        scale_arcsec_per_px: Output of ``compute_image_scale``.
        expected_seeing_arcsec: Expected FWHM seeing at the site/epoch.

    Returns:
        SamplingResult with Nyquist-limited seeing and verdict.

    Raises:
        ValueError: If arguments are non-positive.
    """
    if scale_arcsec_per_px <= 0:
        raise ValueError("scale_arcsec_per_px must be positive")
    if expected_seeing_arcsec <= 0:
        raise ValueError("expected_seeing_arcsec must be positive")

    nyquist = scale_arcsec_per_px * 2.0
    verdict: Verdict
    if expected_seeing_arcsec > nyquist * 1.5:
        verdict = "undersampled"
    elif expected_seeing_arcsec < nyquist * 0.7:
        verdict = "oversampled"
    else:
        verdict = "well-sampled"

    return SamplingResult(
        scale_arcsec_per_px=scale_arcsec_per_px,
        nyquist_seeing_arcsec=nyquist,
        verdict=verdict,
    )
