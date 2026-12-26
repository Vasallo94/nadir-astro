"""Pydantic schema for a composed framing description.

A ``FrameDescription`` is the output of ``compose_frame``: an immutable bundle
of the target snapshot, the equipment used, and the derived FOV / sampling
quantities. ``render_svg`` consumes it.

``FrameGroupDescription`` is the group-framing analogue produced by
``compose_group_frame``.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from nadir.core.ephemeris.schemas import GroupPosition, TargetPosition
from nadir.core.framing.rotation import RotationFit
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
    target_fits_in_frame: bool | None = Field(
        description="Diameter below 90% of the short side. Null if the diameter is unknown."
    )
    rotation_fit: RotationFit | None = None
    sampling: SamplingResult

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)


class FrameGroupDescription(BaseModel):
    """Composition of a folk-name group position with equipment FOV and sampling check.

    ``group_fits_in_frame`` is ``True`` when the catalog bounding box of the
    group fits entirely within the FOV.  ``members_outside_frame`` lists the
    ``canonical_id`` of every group member whose RA/Dec offset from the group
    centroid exceeds half the FOV in either axis.

    .. note::
        RA offsets are treated as plain degree differences rather than
        great-circle distances.  This is valid for the small folk-name groups
        this schema targets (<5° at mid-to-low declinations) but would
        over-report members as inside the frame for high-declination groups.
    """

    group_position: GroupPosition
    location: Location
    equipment: Equipment
    fov_width_deg: float = Field(gt=0)
    fov_height_deg: float = Field(gt=0)
    image_scale_arcsec_per_px: float = Field(gt=0)
    sampling: SamplingResult
    group_fits_in_frame: bool
    members_outside_frame: tuple[str, ...] = ()

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)
