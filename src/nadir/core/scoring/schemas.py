"""Schemas for derived target metrics in nadir.core.scoring."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from nadir.planner.schemas import ObservingMode

__all__ = ["DerivedTargetMetrics"]


class DerivedTargetMetrics(BaseModel):
    """Physical metrics derived from catalog data for a deep-sky target."""

    surface_brightness_mag_arcsec2: float | None
    moonlight_sensitivity: float = Field(ge=0, le=1)
    recommended_min_aperture_mm: float = Field(gt=0)
    best_for_modes: frozenset[ObservingMode]

    model_config = ConfigDict(frozen=True)
