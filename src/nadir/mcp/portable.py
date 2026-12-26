"""Stateless MCP allowlist for hosts without access to the user's computer."""

from datetime import timedelta
from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import AwareDatetime, Field

from nadir.core.eclipse import parse_eclipse_date
from nadir.core.eclipse_schemas import EclipseSitesResponse
from nadir.core.schemas import Equipment, InlineLocation
from nadir.mcp.astronomy import field_of_view, image_scale, resolve_target, sampling_check
from nadir.mcp.contracts import (
    FieldOfViewResult,
    ImageScaleResult,
    InlineCamera,
    InlineEyepiece,
    InlineTelescope,
    PaginatedRankedTargets,
    ResolvedTarget,
    SamplingCheckResult,
)
from nadir.mcp.planning import eclipse_report, in_offset_of, ranking_page
from nadir.mcp.registry import _OFFLINE_READ_ONLY, INTRODUCTION
from nadir.planner.overview import build_observation_grid, compute_night_overview
from nadir.planner.plan import build_session_plan
from nadir.planner.schemas import (
    NightOverview,
    RankedTargetsResponse,
    SessionPlan,
    SessionPreferences,
    TimeWindow,
)
from nadir.planner.scoring import rank_targets
from nadir.profile.resolve import _resolve_equipment

portable: FastMCP = FastMCP(
    "nadir",
    instructions=INTRODUCTION + """
Use explicit coordinates, UTC offsets and equipment. No profiles or forecasts.
For suggestions use nadir_build_session_plan or nadir_rank_targets. For beginners
set preferences.session_style="showpiece" to stay with well-known objects.
""",
)
portable.tool(image_scale, name="nadir_compute_image_scale", annotations=_OFFLINE_READ_ONLY,
              output_schema=ImageScaleResult.model_json_schema())
portable.tool(field_of_view, name="nadir_compute_fov", annotations=_OFFLINE_READ_ONLY,
              output_schema=FieldOfViewResult.model_json_schema())
portable.tool(sampling_check, name="nadir_check_sampling", annotations=_OFFLINE_READ_ONLY,
              output_schema=SamplingCheckResult.model_json_schema())
portable.tool(resolve_target, name="nadir_resolve_target", annotations=_OFFLINE_READ_ONLY,
              output_schema=ResolvedTarget.model_json_schema())


@portable.tool(
    name="nadir_eclipse_circumstances", annotations=_OFFLINE_READ_ONLY,
    output_schema=EclipseSitesResponse.model_json_schema(),
)
def eclipse(
    date: str, sites: Annotated[list[InlineLocation], Field(min_length=1, max_length=10)],
) -> dict[str, Any]:
    """Compare solar eclipse geometry for YYYY-MM-DD across up to ten explicit sites."""
    return eclipse_report(parse_eclipse_date(date), list(sites))


def _window(start: AwareDatetime, end: AwareDatetime) -> TimeWindow:
    window = TimeWindow(start=start, end=end)
    if window.end - window.start > timedelta(hours=24):
        raise ValueError("Choose a single observing window of at most 24 hours.")
    return window


@portable.tool(
    name="nadir_get_night_overview", annotations=_OFFLINE_READ_ONLY,
    output_schema=NightOverview.model_json_schema(),
)
def overview(start: AwareDatetime, end: AwareDatetime, location: InlineLocation) -> dict[str, Any]:
    """Summarize darkness and Moon geometry for up to 24 hours, without weather.

    Returned times use the UTC offset of start, so pass local time.
    """
    window = _window(start, end)
    grid = build_observation_grid(location, window)
    night = compute_night_overview(location, window, grid, forecast=None)
    return in_offset_of(start, night.model_dump(mode="json"))


def _rank(
    window: TimeWindow, location: InlineLocation, telescope: InlineTelescope,
    camera: InlineCamera | None, eyepiece: InlineEyepiece | None, prefs: SessionPreferences,
) -> tuple[Equipment, RankedTargetsResponse]:
    equipment = _resolve_equipment(
        setup_obj=None, telescope=telescope.model_dump(),
        camera=camera.model_dump() if camera else None,
        eyepiece=eyepiece.model_dump() if eyepiece else None,
        barlow=None, reducer=None, filters=None, required_mode=prefs.mode,
    )
    grid = build_observation_grid(location, window)
    night = compute_night_overview(location, window, grid, forecast=None)
    return equipment, rank_targets(location, window, equipment, prefs, night, grid)


@portable.tool(
    name="nadir_rank_targets", annotations=_OFFLINE_READ_ONLY,
    output_schema=PaginatedRankedTargets.model_json_schema(),
)
def rank(
    start: AwareDatetime, end: AwareDatetime, location: InlineLocation,
    telescope: InlineTelescope, camera: InlineCamera | None = None,
    eyepiece: InlineEyepiece | None = None, preferences: SessionPreferences | None = None,
    offset: Annotated[int, Field(ge=0)] = 0,
) -> dict[str, Any]:
    """Rank targets within 24 hours. Use visual mode with eyepiece or imaging with camera.

    Returned times use the UTC offset of start, so pass local time.
    Supply effective focal_mm. Results exclude weather. Use next_offset for more targets.
    """
    prefs = preferences or SessionPreferences()
    _, ranked = _rank(_window(start, end), location, telescope, camera, eyepiece, prefs)
    return in_offset_of(start, ranking_page(ranked, prefs, offset))


@portable.tool(
    name="nadir_build_session_plan", annotations=_OFFLINE_READ_ONLY,
    output_schema=SessionPlan.model_json_schema(),
)
def plan(
    start: AwareDatetime, end: AwareDatetime, location: InlineLocation,
    telescope: InlineTelescope, camera: InlineCamera | None = None,
    eyepiece: InlineEyepiece | None = None, preferences: SessionPreferences | None = None,
) -> dict[str, Any]:
    """Plan up to 24 hours without weather. Pass effective focal_mm and a camera for imaging
    or an eyepiece with preferences.mode set to visual. Returned times use the
    UTC offset of start, so pass local time.
    """
    prefs = preferences or SessionPreferences()
    equipment, ranked = _rank(_window(start, end), location, telescope, camera, eyepiece, prefs)
    result = build_session_plan(
        ranked.targets, ranked.overview, equipment, prefs,
        excluded_unobservable=ranked.excluded_unobservable,
    )
    return in_offset_of(start, result.model_dump(mode="json"))
