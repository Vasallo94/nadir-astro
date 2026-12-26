"""Nadir MCP planning."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, Field

from nadir.core.eclipse import parse_eclipse_date, rank_sites
from nadir.core.eclipse_schemas import EclipseSitesResponse, RankedEclipseSite
from nadir.core.schemas import DeepSkyTarget, Equipment, Location
from nadir.core.targets.catalog import (
    resolve_target as _resolve_target_core,
)
from nadir.feeds.calibration import calibration_gaps as _calibration_gaps
from nadir.mcp.contracts import (
    CameraInput,
    EyepieceInput,
    PaginatedRankedTargets,
    PreferencesInput,
    SiteInput,
    TelescopeInput,
)
from nadir.mcp.registry import (
    _OFFLINE_READ_ONLY,
    _ONLINE_READ_ONLY,
    mcp,
)
from nadir.planner.acquisition import recommend_acquisition as _recommend_acquisition
from nadir.planner.calibration import CalibrationPlan
from nadir.planner.observability import compute_target_observability
from nadir.planner.schemas import (
    AcquisitionRecommendation,
    RankedTargetsResponse,
    SessionPreferences,
    SessionRequest,
    TargetObservabilityResponse,
    TimeWindow,
)
from nadir.planner.schemas import (
    NightOverview as NightOverviewModel,
)
from nadir.planner.schemas import (
    SessionPlan as SessionPlanModel,
)
from nadir.planner.service import (
    build_session_plan as _planner_build_session_plan,
)
from nadir.planner.service import (
    get_night_overview as _planner_get_night_overview,
)
from nadir.planner.service import (
    get_ranked_targets as _planner_get_ranked_targets,
)

_UTC_STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)")


def in_offset_of(start: datetime, payload: dict[str, Any]) -> dict[str, Any]:
    """Rewrite every UTC timestamp, prose included, in the offset the caller used.

    The planner works in UTC. People read these times, and a trailing Z was
    repeatedly mistaken for local time.
    """
    if not start.utcoffset():
        return payload
    text = _UTC_STAMP.sub(
        lambda m: datetime.fromisoformat(m[0]).astimezone(start.tzinfo).isoformat(),
        json.dumps(payload),
    )
    result: dict[str, Any] = json.loads(text)
    return result


# ---------------------------------------------------------------------------
# Night-planning tools
# ---------------------------------------------------------------------------


@mcp.tool(
    name="nadir_get_night_overview",
    annotations=_ONLINE_READ_ONLY,
    output_schema=NightOverviewModel.model_json_schema(),
)
async def night_overview(
    start: AwareDatetime,
    end: AwareDatetime,
    location: SiteInput | None = None,
    include_hourly: bool = False,
) -> dict[str, Any]:
    """Summarize darkness, Moon, and weather for one night-time observing window.

    The ratings assume darkness, so ignore them for daytime solar observing.
    Provide a site object, saved slug, or omit to use default_location.
    Include local UTC offsets in both timestamps. Returned times use the offset
    of start. Forecasts send coordinates to Open-Meteo.
    Check weather_summary.clear_windows for dark intervals with hourly
    cloud cover below 30%. Compare longest_clear_minutes with the required
    continuous session length. cloudiest_window gives the first cloud peak.
    Missing or incomplete dark forecasts leave both ratings "unknown".
    Use include_hourly=true for weather_summary.hourly. Check
    dew_risk_windows for air temperature within 2 C of the dew point.
    Wind at 250 hPa is context only. Never convert it into seeing in arcseconds.
    """
    from nadir.profile.resolve import resolve_location_only
    loc = resolve_location_only(location)
    window = TimeWindow(start=start, end=end)
    overview = await _planner_get_night_overview(loc, window, include_hourly=include_hourly)
    return in_offset_of(start, overview.model_dump(mode="json"))


@mcp.tool(
    name="nadir_rank_targets",
    annotations=_ONLINE_READ_ONLY,
    output_schema=PaginatedRankedTargets.model_json_schema(),
)
async def rank_targets(
    start: AwareDatetime,
    end: AwareDatetime,
    location: SiteInput | None = None,
    setup: str | None = None,
    telescope: TelescopeInput | None = None,
    camera: CameraInput | None = None,
    eyepiece: EyepieceInput | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    preferences: PreferencesInput | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    """List the best night-sky targets for a site, window, and setup.

    The default "efficient" style searches the full catalog, where entries with
    unknown size or magnitude can rank high. Check those before recommending
    them. preferences.session_style="showpiece" keeps to well-known objects.
    Use preferences.mode="visual" for an eyepiece (focal_mm and afov_deg)
    or "imaging" for a camera. Visual field is estimated as AFOV / magnification.
    Returned times use the UTC offset of start, so pass local time.
    No astronomical darkness means no deep-sky candidates.
    Target windows exclude obstructions from the location's horizon_profile
    ([azimuth, altitude] pairs in degrees) or uniform horizon_obstruction_deg.
    Forecasts send unrounded coordinates and UTC dates to Open-Meteo.
    """
    if offset < 0:
        raise ValueError(f"offset must be >= 0, got {offset}.")
    prefs = SessionPreferences.model_validate(preferences or {})
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=eyepiece,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode=prefs.mode,
    )
    window = TimeWindow(start=start, end=end)
    full: RankedTargetsResponse = await _planner_get_ranked_targets(loc, window, eq, prefs)
    return in_offset_of(start, ranking_page(full, prefs, offset))


def ranking_page(
    full: RankedTargetsResponse, prefs: SessionPreferences, offset: int,
) -> dict[str, Any]:
    """Keep local and portable MCP pagination identical."""
    total = len(full.targets)
    limit = prefs.max_targets
    page = list(full.targets[offset : offset + limit])
    has_more = offset + limit < total
    next_offset = offset + limit if has_more else None
    return {
        "location": full.location.model_dump(mode="json"),
        "window": full.window.model_dump(mode="json"),
        "overview": full.overview.model_dump(mode="json"),
        "targets": [t.model_dump(mode="json") for t in page],
        "total_count": total,
        "offset": offset,
        "has_more": has_more,
        "next_offset": next_offset,
    }


@mcp.tool(
    name="nadir_build_session_plan",
    annotations=_ONLINE_READ_ONLY,
    output_schema=SessionPlanModel.model_json_schema(),
)
async def build_session_plan(
    start: AwareDatetime,
    end: AwareDatetime,
    location: SiteInput | None = None,
    setup: str | None = None,
    telescope: TelescopeInput | None = None,
    camera: CameraInput | None = None,
    eyepiece: EyepieceInput | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    preferences: PreferencesInput | None = None,
) -> dict[str, Any]:
    """Plan what to observe during one night, with a time slot for each target.

    For beginners set preferences.session_style="showpiece". The default can
    pick obscure catalog entries with unknown size or magnitude.
    Use preferences.mode="visual" with an eyepiece (focal_mm and afov_deg)
    or "imaging" with a camera. Visual plans omit acquisition settings.
    Target slots respect the site's directional or uniform horizon.
    Slots follow sky geometry. Check slot warnings and weather_summary.clear_windows
    for forecast cloud or missing hourly data before recommending a start time.
    Returned times use the UTC offset of start, so pass local time.
    Weather requests send site coordinates to Open-Meteo.
    """
    prefs = SessionPreferences.model_validate(preferences or {})
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=eyepiece,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode=prefs.mode,
    )
    request = SessionRequest(
        location=loc,
        window=TimeWindow(start=start, end=end),
        equipment=eq,
        preferences=prefs,
    )
    plan = await _planner_build_session_plan(request)
    return in_offset_of(start, plan.model_dump(mode="json"))


class ObservabilityReport(TargetObservabilityResponse):
    equipment_warning: str | None = None
    culmination_at_input_offset: AwareDatetime | None = Field(
        description="Same peak as culmination_time in the supplied offset, if unambiguous."
    )


@mcp.tool(
    name="nadir_target_observability",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=ObservabilityReport.model_json_schema(),
)
async def target_observability(
    target: str,
    start: AwareDatetime,
    end: AwareDatetime,
    location: SiteInput | None = None,
    setup: str | None = None,
    telescope: TelescopeInput | None = None,
    camera: CameraInput | None = None,
    eyepiece: EyepieceInput | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    min_altitude_deg: float = 30.0,
    include_curve: bool = False,
) -> dict[str, Any]:
    """When is a target visible, how high, and does it fit an eyepiece or camera?

    Works by day for the Sun. Remind the user that it requires a dedicated solar
    telescope or a certified solar filter over the front of any optics.
    Time is counted above min_altitude_deg (default 30). If the peak is lower,
    zero minutes and a poor rating reflect that threshold. Say so and retry with
    a lower one, for example for the winter Sun.
    Returned times use the UTC offset of start, so pass local time.
    Report both date and time from culmination_at_input_offset when available.
    This is the highest sample inside the window, including its endpoints.
    A peak at either boundary need not be a transit. above_threshold_windows
    include daylight and exclude local obstructions. Supply horizon_profile
    as [azimuth, altitude] pairs in degrees (north 0, east 90) or a uniform
    horizon_obstruction_deg in location. If peak_blocked_by_horizon is true,
    use above_threshold_windows instead of suggesting the geometric peak.
    horizon_blocked_windows lists lost time above the requested minimum.
    Keep include_curve=false
    unless the user requests the actual five-minute samples.
    Send equipment together in ONE call, or omit it for sky geometry alone.
    Visual: telescope (focal_mm, aperture_mm) and eyepiece (focal_mm, afov_deg).
    Imaging: telescope (focal_mm, aperture_mm) and camera (pixel_um,
    sensor_width_mm, sensor_height_mm). Use lens focal length for focal_mm.
    Use the returned field_of_view.width_deg and height_deg directly in degrees.
    For the Sun or a single DSO, fits_entire_target tests all orientations. For cameras,
    rotation_fit.fits tests the full catalog ellipse at the optimal angle.
    angle_to_width_deg is relative to the object, not an absolute camera PA.
    The rating measures sky geometry, independent of weather and equipment.
    A peak over 60 degrees earns a bonus only if unobstructed and there is
    usable time. Over 180 usable minutes earns a separate bonus. Without
    either bonus the rating is poor. Framing is assessed separately.
    """
    resolved = _resolve_target_core(target)
    from nadir.profile.resolve import (
        MissingDetectorError,
        resolve_location_only,
        resolve_observation_context,
    )

    equipment_warning = None
    win = TimeWindow(start=start, end=end)
    any_equipment_arg = any(x is not None for x in (
        setup, telescope, camera, eyepiece, barlow, reducer, filters,
    ))
    eq: Equipment | None = None
    if any_equipment_arg:
        # Infer mode from explicit hint (eyepiece → visual; camera → imaging).
        inferred_mode: Literal["visual", "imaging"] | None = None
        if eyepiece is not None:
            inferred_mode = "visual"
        elif camera is not None:
            inferred_mode = "imaging"
        try:
            loc, eq = resolve_observation_context(
                location=location, setup=setup,
                telescope=telescope, camera=camera, eyepiece=eyepiece,
                barlow=barlow, reducer=reducer, filters=filters,
                required_mode=inferred_mode,
            )
        except MissingDetectorError as exc:
            loc = resolve_location_only(location)
            equipment_warning = f"Sky geometry only. {exc}"
    else:
        loc = resolve_location_only(location)
    resp = compute_target_observability(resolved, loc, win, eq, min_altitude_deg)
    if not include_curve:
        resp = resp.model_copy(update={"altitude_curve": ()})
    local_peak = None
    if resp.culmination_time and (
        start.tzinfo is end.tzinfo or start.utcoffset() == end.utcoffset()
    ):
        local_peak = resp.culmination_time.astimezone(start.tzinfo)
    return in_offset_of(start, ObservabilityReport(
        **resp.model_dump(), culmination_at_input_offset=local_peak,
        equipment_warning=equipment_warning,
    ).model_dump(mode="json"))


@mcp.tool(
    name="nadir_eclipse_circumstances",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=EclipseSitesResponse.model_json_schema(),
)
async def eclipse_circumstances(
    date: str,
    sites: list[SiteInput] | None = None,
) -> dict[str, Any]:
    """Compute planning-grade local circumstances for a solar eclipse.

    ``date`` must use ``YYYY-MM-DD``. Sites accept saved location slugs or
    inline location dictionaries; omit them to use ``default_location``.
    Visible sites rank ahead of geometric overlaps below the horizon.
    Near a path edge, cross-check against authoritative Besselian elements.
    Remind the user that partial phases require a certified solar filter.
    """
    when = parse_eclipse_date(date)
    raw_sites: list[dict[str, Any] | str | None] = (
        list(sites) if sites else [None]
    )
    if len(raw_sites) > 10:
        raise ValueError("sites accepts at most 10 locations")

    from nadir.profile.resolve import resolve_location_only

    locations = [resolve_location_only(site) for site in raw_sites]
    return eclipse_report(when, locations)


def eclipse_report(when: datetime, locations: list[Location]) -> dict[str, Any]:
    """Share the same geometric report across both transports."""
    ranked = rank_sites(locations, when)
    response = EclipseSitesResponse(
        date=when.date().isoformat(),
        accuracy=(
            "Planning-grade geometry; verify path-edge calls against an "
            "authoritative Besselian-elements source and check the real horizon."
        ),
        sites=[
            RankedEclipseSite(
                rank=entry.rank,
                headline=entry.circumstances.headline,
                circumstances=entry.circumstances,
            )
            for entry in ranked
        ],
    )
    return response.model_dump(mode="json")


@mcp.tool(
    name="nadir_calibration_gaps",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=CalibrationPlan.model_json_schema(),
)
def calibration_gaps(
    lights_dir: str, darks_dir: str | None = None, darks_per_set: int | None = None,
    flats_dir: str | None = None, flats_per_set: int | None = None,
    bias_dir: str | None = None, bias_per_set: int | None = None,
) -> dict[str, Any]:
    """Plan raw darks, flats and/or bias from local FITS primary headers.

    Use separate absolute directories explicitly chosen by the user. For each
    requested type supply its directory and desired total per setup. Scan .fit,
    .fits and .fts recursively. Report needs_review and exclusions before totals.
    Sets are darks, flat_sets require FILTER, bias_sets group by sensor.
    No camera control, file changes or network calls.
    """
    def absolute(value: str) -> Path:
        # On Windows, opening a network share can send the user's credentials to it.
        if len(value) > 1 and value[0] in "/\\" and value[1] in "/\\":
            raise ValueError("Network share paths are not accepted. Use a local folder.")
        path = Path(value)
        if not path.is_absolute():
            raise ValueError("Provide absolute paths on the machine running Nadir.")
        return path

    return _calibration_gaps(
        absolute(lights_dir), absolute(darks_dir) if darks_dir is not None else None,
        darks_per_set, absolute(flats_dir) if flats_dir is not None else None,
        flats_per_set, absolute(bias_dir) if bias_dir is not None else None, bias_per_set,
    ).model_dump(mode="json")


@mcp.tool(
    name="nadir_recommend_acquisition",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=AcquisitionRecommendation.model_json_schema(),
)
async def recommend_acquisition(
    target: str,
    duration_minutes: int,
    location: SiteInput | None = None,
    setup: str | None = None,
    telescope: TelescopeInput | None = None,
    camera: CameraInput | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
) -> dict[str, Any]:
    """Recommend deterministic imaging acquisition settings for one DSO target.

    Location + equipment shorthand follows the imaging tools: pass inline
    components, a saved setup slug, or rely on the default imaging setup.
    """
    resolved = _resolve_target_core(target)
    if not isinstance(resolved, DeepSkyTarget):
        raise ValueError(
            "nadir_recommend_acquisition currently supports single deep-sky targets."
        )
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location,
        setup=setup,
        telescope=telescope,
        camera=camera,
        eyepiece=None,
        barlow=barlow,
        reducer=reducer,
        filters=filters,
        required_mode="imaging",
    )
    rec = _recommend_acquisition(
        target=resolved,
        equipment=eq,
        available_duration=timedelta(minutes=duration_minutes),
        sky_bortle=loc.bortle,
    )
    return rec.model_dump(mode="json")
