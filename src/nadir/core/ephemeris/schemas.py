"""Pydantic schemas for celestial-target positions.

A ``TargetPosition`` is an immutable snapshot of where a celestial target
appears from a specific observer at a specific instant. The feed/computation
layer fills in every field; consumers (CLI, MCP, agent) treat instances as
read-only.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from nadir.core.schemas import Location, Target


class TargetPosition(BaseModel):
    """Snapshot of a celestial target's apparent position from an observer."""

    target: Target
    location: Location
    observed_at: datetime = Field(
        description="UTC timestamp of the instant queried (the 'when')."
    )
    computed_at: datetime = Field(
        description="UTC timestamp of when this snapshot was produced."
    )
    altitude_deg: float = Field(
        ge=-90, le=90, description="Negative when target is below horizon."
    )
    azimuth_deg: float = Field(
        ge=0, lt=360, description="From north, clockwise."
    )
    airmass: float | None = Field(
        default=None,
        gt=0,
        description="Kasten-Young airmass; None when target is below horizon.",
    )
    angular_diameter_arcmin: float = Field(
        gt=0, description="Apparent angular diameter at observed_at."
    )
    distance_au: float | None = Field(
        default=None,
        gt=0,
        description="Earth-target distance in AU; None for fixed-position DSOs.",
    )

    model_config = ConfigDict(frozen=True)
