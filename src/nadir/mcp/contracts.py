"""Nadir MCP contracts."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

from nadir.core.framing.schemas import FrameDescription, FrameGroupDescription
from nadir.core.schemas import InlineLocation, Location
from nadir.planner.schemas import (
    NightOverview as NightOverviewModel,
)
from nadir.planner.schemas import (
    SessionPreferences,
    TimeWindow,
)


class InlineTelescope(BaseModel):
    name: str = "ad-hoc telescope"
    aperture_mm: float = Field(gt=0, description="Clear aperture diameter, in mm.")
    focal_mm: float = Field(gt=0, description="Telescope or camera lens focal length, in mm.")


class InlineLongFormTelescope(BaseModel):
    name: str = "ad-hoc telescope"
    aperture_mm: float = Field(gt=0, description="Clear aperture diameter, in mm.")
    focal_length_mm: float = Field(gt=0, description="Telescope or lens focal length, in mm.")


class InlineCamera(BaseModel):
    name: str = "ad-hoc camera"
    pixel_um: float = Field(gt=0)
    sensor_width_mm: float = Field(gt=0)
    sensor_height_mm: float = Field(gt=0)


class InlineEyepiece(BaseModel):
    name: str = "ad-hoc eyepiece"
    focal_mm: float = Field(gt=0)
    afov_deg: float = Field(gt=0, le=120)


# Keep dictionary inputs for the profile resolver while publishing concrete MCP schemas.
TelescopeInput = Annotated[
    dict[str, Any],
    WithJsonSchema({"anyOf": [
        InlineTelescope.model_json_schema(), InlineLongFormTelescope.model_json_schema(),
    ]}),
] | str
CameraInput = Annotated[dict[str, Any], WithJsonSchema(InlineCamera.model_json_schema())] | str
EyepieceInput = Annotated[dict[str, Any], WithJsonSchema(InlineEyepiece.model_json_schema())] | str
SiteInput = Annotated[dict[str, Any], WithJsonSchema(InlineLocation.model_json_schema())] | str
PreferencesInput = Annotated[
    dict[str, Any], WithJsonSchema(SessionPreferences.model_json_schema())
]
SamplingRegime = Literal["long-exposure", "lucky-imaging"]

# ---------------------------------------------------------------------------
# Output models for compact tools (so MCP clients can introspect schemas)
# ---------------------------------------------------------------------------


class ImageScaleResult(BaseModel):
    """Result of ``nadir_compute_image_scale``."""

    scale_arcsec_per_px: float = Field(gt=0)
    model_config = ConfigDict(frozen=True)


class FieldOfViewResult(BaseModel):
    """Result of ``nadir_compute_fov``."""

    width_deg: float = Field(gt=0)
    height_deg: float = Field(gt=0)
    model_config = ConfigDict(frozen=True)


class SamplingCheckResult(BaseModel):
    """Result of ``nadir_check_sampling``."""

    scale_arcsec_per_px: float = Field(gt=0)
    nyquist_seeing_arcsec: float = Field(gt=0)
    expected_seeing_arcsec: float = Field(gt=0)
    seeing_fwhm_px: float = Field(gt=0)
    well_sampled_seeing_range_arcsec: tuple[float, float] = Field(
        description="Inclusive heuristic FWHM range for this image scale, not a forecast."
    )
    verdict: str = Field(description='"undersampled" | "well-sampled" | "oversampled"')
    regime: str = Field(description='"long-exposure" | "lucky-imaging"')
    assumption: str
    model_config = ConfigDict(frozen=True)


class FrameWithSvg(FrameDescription):
    """Single-target framing description plus optional SVG overlay."""

    assumed_seeing_arcsec: float = Field(gt=0)
    svg: str | None = None


class FrameGroupWithSvg(FrameGroupDescription):
    """Group framing description plus optional SVG overlay."""

    assumed_seeing_arcsec: float = Field(gt=0)
    svg: str | None = None


class ResolvedTarget(BaseModel):
    """Discriminated payload returned by ``nadir_resolve_target``.

    ``kind`` is ``"single"`` for :class:`SolarTarget` or :class:`DeepSkyTarget`,
    and ``"group"`` for :class:`TargetGroup`.  The remaining fields mirror the
    resolved object's model fields.
    """

    kind: str = Field(description='"single" | "group"')
    model_config = ConfigDict(extra="allow", frozen=True)


class PaginatedRankedTargets(BaseModel):
    """Paginated wrapper around :class:`RankedTargetsResponse`."""

    location: Location
    window: TimeWindow
    overview: NightOverviewModel
    targets: list[Any] = Field(description="Page of RankedTarget items.")
    total_count: int = Field(ge=0, description="Total ranked targets before paging.")
    offset: int = Field(ge=0, description="Offset of this page within the ranked list.")
    has_more: bool
    next_offset: int | None = None
    model_config = ConfigDict(frozen=True)
