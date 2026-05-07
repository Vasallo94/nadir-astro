"""Public surface for nadir.core.scoring.

Exports derived metric schemas and all physical computation helpers.
"""

from __future__ import annotations

from nadir.core.scoring.moon import sky_brightness_increment_from_moon
from nadir.core.scoring.physical import (
    derive_best_modes,
    derive_metrics,
    derive_min_aperture_visual_mm,
    derive_moonlight_sensitivity,
    surface_brightness,
)
from nadir.core.scoring.schemas import DerivedTargetMetrics

__all__ = [
    "DerivedTargetMetrics",
    "derive_best_modes",
    "derive_metrics",
    "derive_min_aperture_visual_mm",
    "derive_moonlight_sensitivity",
    "sky_brightness_increment_from_moon",
    "surface_brightness",
]
