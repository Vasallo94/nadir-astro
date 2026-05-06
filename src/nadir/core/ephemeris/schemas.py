"""Pydantic schemas for celestial-target positions.

A ``TargetPosition`` is an immutable snapshot of where a celestial target
appears from a specific observer at a specific instant. The feed/computation
layer fills in every field; consumers (CLI, MCP, agent) treat instances as
read-only.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from nadir.core.schemas import Location, Target


class TargetPosition(BaseModel):
    """Snapshot of a celestial target's apparent position from an observer."""

    target: Target
    location: Location
    observed_at: AwareDatetime = Field(
        description="UTC timestamp of the instant queried (the 'when')."
    )
    computed_at: AwareDatetime = Field(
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
    angular_diameter_arcmin: float | None = Field(
        default=None,
        gt=0,
        description=(
            "Apparent angular diameter at observed_at (arcminutes). "
            "None for DSOs with no catalogued size. "
            "For elongated DSOs, represents the major axis."
        ),
    )
    angular_size_minor_arcmin: float | None = Field(
        default=None,
        gt=0,
        description=(
            "Minor axis of the target's apparent ellipse (arcminutes). "
            "None for circular targets (e.g. Sun) or when unknown."
        ),
    )
    position_angle_deg: float | None = Field(
        default=None,
        ge=0,
        lt=360,
        description=(
            "Orientation of the major axis, measured from North toward East "
            "(degrees, range [0, 360)). None for circular targets or when unknown."
        ),
    )
    distance_au: float | None = Field(
        default=None,
        gt=0,
        description="Earth-target distance in AU; None for fixed-position DSOs.",
    )

    model_config = ConfigDict(frozen=True)
