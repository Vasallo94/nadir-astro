"""Pydantic schema for a composed framing description.

A ``FrameDescription`` is the output of ``compose_frame``: an immutable bundle
of the target snapshot, the equipment used, and the derived FOV / sampling
quantities. ``render_svg`` consumes it.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.imaging import SamplingResult
from nadir.core.schemas import Equipment, Location


class FrameDescription(BaseModel):
    """Composition of a target position with equipment FOV and sampling check."""

    computed_at: AwareDatetime
    location: Location
    equipment: Equipment
    target_position: TargetPosition
    image_scale_arcsec_per_px: float = Field(gt=0)
    fov_width_deg: float = Field(gt=0)
    fov_height_deg: float = Field(gt=0)
    target_fits_in_frame: bool
    sampling: SamplingResult

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)
