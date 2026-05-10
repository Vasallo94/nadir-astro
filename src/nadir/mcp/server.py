"""FastMCP server exposing Nadir's core astrophotography tools.

Run with:
    uv run nadir-mcp

Or register in Claude Desktop / any MCP client with:
    {
      "mcpServers": {
        "nadir": { "command": "uv", "args": ["run", "nadir-mcp"] }
      }
    }
"""

from __future__ import annotations

import json
from datetime import datetime
from textwrap import dedent
from typing import Any

from fastmcp import FastMCP
from pydantic import AwareDatetime

from nadir.core.ephemeris.positions import compute_group_position, compute_target_position
from nadir.core.framing.compose import compose_frame, compose_group_frame
from nadir.core.framing.schemas import FrameGroupDescription
from nadir.core.framing.svg import render_svg
from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.core.schemas import Equipment, Location, TargetGroup
from nadir.core.targets.catalog import (
    _target_from_opennc,
)
from nadir.core.targets.catalog import (
    resolve_target as _resolve_target_core,
)
from nadir.data.aliases import load_aliases, lookup_alias
from nadir.data.featured import featured_for_season
from nadir.feeds import places as _places
from nadir.feeds.noaa_swpc import fetch_solar_status
from nadir.planner.observability import compute_target_observability
from nadir.planner.schemas import (
    NightOverview as NightOverviewModel,
)
from nadir.planner.schemas import (
    RankedTargetsResponse,
    SessionPreferences,
    SessionRequest,
    TargetObservabilityResponse,
    TimeWindow,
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

mcp: FastMCP = FastMCP("nadir")


def _capabilities_markdown() -> str:
    return dedent(
        """
        # Nadir MCP capabilities

        Nadir is an astronomy planning and framing capability server.

        ## What Nadir can do today

        - Resolve a human place name into a structured observing site with elevation
        - Compute image scale
        - Compute field of view
        - Evaluate sampling against expected seeing
        - Fetch current solar activity from NOAA SWPC
        - Build a solar framing description and optional SVG

        ## Surface philosophy

        - Tools are the executable astronomy interface
        - Resources document schemas and workflows
        - Prompts provide user-invoked workflows for hosts

        ## Current canonical tools

        - `resolve_place(query)`
        - `image_scale(focal_mm, pixel_um)`
        - `field_of_view(focal_mm, sensor_width_mm, sensor_height_mm)`
        - `sampling_check(focal_mm, pixel_um, expected_seeing_arcsec)`
        - `sun_now()`
        - `frame(target, location, equipment, when, seeing_arcsec, include_svg)`

        ## Night-planner tools

        - `night_overview(...)`
        - `rank_targets(...)`
        - `build_session_plan(...)`
        """
    ).strip()


def _night_planning_playbook_markdown() -> str:
    return dedent(
        """
        # Night-planning playbook

        Recommended host workflow for a night-session planning conversation:

        1. Collect the observing place or trip destination
        2. Collect the observing window (night, date range, or exact start/end)
        3. Collect equipment details
        4. Collect preferences:
           - visual vs imaging
           - target classes
           - moon tolerance
           - minimum altitude
           - number of targets
        5. If the place is textual, call `resolve_place`
        6. Normalize the request using `nadir://schemas/session-request`
        7. Call:
           - `night_overview`
           - `rank_targets`
           - `build_session_plan`
           - optionally `frame` for finalists

        ## Async orchestration guidance

        A host or composed tool should:

        - run independent feed lookups concurrently
        - keep dependent calls sequential
        - prefer one composed planning tool when the same 3-4 step chain is always
          required for a good answer
        """
    ).strip()


def _equipment_profile_example() -> str:
    payload = {
        "telescope": "Newton 200/1000",
        "mount": "EQ6-R",
        "camera": "ASI533MC",
        "focal_length_mm": 1000,
        "aperture_mm": 200,
        "pixel_um": 3.76,
        "sensor_width_mm": 11.3,
        "sensor_height_mm": 11.3,
        "barlow": 1.0,
        "filters": ["dual-band"],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _session_preferences_example() -> str:
    payload = {
        "target_classes": ["emission_nebula", "galaxy"],
        "session_style": "efficient",
        "moon_tolerance": "medium",
        "min_altitude_deg": 30,
        "max_targets": 4,
        "mode": "imaging",
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _session_request_example() -> str:
    payload = {
        "location": {
            "name": "Albarracin",
            "latitude": 40.406,
            "longitude": -1.444,
            "elevation_m": 1182,
        },
        "window": {
            "start": "2026-07-14T21:30:00+02:00",
            "end": "2026-07-15T03:30:00+02:00",
        },
        "equipment": json.loads(_equipment_profile_example()),
        "preferences": json.loads(_session_preferences_example()),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


@mcp.resource(
    "nadir://docs/capabilities",
    name="Nadir capabilities",
    title="Nadir capabilities",
    description="Overview of the astronomy capabilities exposed by the Nadir MCP server.",
    mime_type="text/markdown",
    annotations={"audience": ["user", "assistant"], "priority": 1.0},
)
def capabilities_resource() -> str:
    return _capabilities_markdown()


@mcp.resource(
    "nadir://docs/night-planning-playbook",
    name="Night planning playbook",
    title="Night planning playbook",
    description="Recommended host workflow for collecting inputs and planning an observing night.",
    mime_type="text/markdown",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
def night_planning_playbook_resource() -> str:
    return _night_planning_playbook_markdown()


@mcp.resource(
    "nadir://schemas/equipment-profile",
    name="Equipment profile schema example",
    title="Equipment profile schema example",
    description="Example JSON payload for telescope, camera, and related observing equipment.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.9},
)
def equipment_profile_resource() -> str:
    return _equipment_profile_example()


@mcp.resource(
    "nadir://schemas/session-preferences",
    name="Session preferences schema example",
    title="Session preferences schema example",
    description="Example JSON payload for night-session preferences and constraints.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.9},
)
def session_preferences_resource() -> str:
    return _session_preferences_example()


@mcp.resource(
    "nadir://schemas/session-request",
    name="Session request schema example",
    title="Session request schema example",
    description="Canonical example payload for a future night-session planning request.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 1.0},
)
def session_request_resource() -> str:
    return _session_request_example()


@mcp.resource(
    "nadir://catalog/featured-targets/{season}",
    name="Featured targets by season",
    title="Featured targets by season",
    description=(
        "Returns the curated list of deep-sky targets for a given season "
        "(spring, summer, autumn, winter). Northern-hemisphere v0."
    ),
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.9},
)
async def featured_targets_resource(season: str) -> str:
    """Return featured DSO targets for *season* as a JSON string.

    Args:
        season: One of ``"spring"``, ``"summer"``, ``"autumn"``, ``"winter"``.

    Returns:
        JSON with keys ``season`` (str) and ``targets`` (list of DeepSkyTarget).

    Raises:
        KeyError: If *season* is not a valid season name.
    """
    ids = featured_for_season(season)  # type: ignore[arg-type]  # raises KeyError if invalid
    targets = [_target_from_opennc(i) for i in ids]
    return json.dumps(
        {"season": season, "targets": [t.model_dump(mode="json") for t in targets]},
        indent=2,
    )


@mcp.resource(
    "nadir://catalog/aliases",
    name="Folk-name aliases",
    title="Folk-name aliases",
    description=(
        "Full catalog of folk-name aliases (e.g. 'Leo Triplet', 'Andromeda Galaxy') "
        "mapping to their canonical OpenNGC member IDs."
    ),
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.85},
)
async def aliases_resource() -> str:
    """Return all folk-name aliases as a JSON string.

    Returns:
        JSON with key ``aliases`` (list of AliasEntry).
    """
    aliases = load_aliases()
    return json.dumps(
        {"aliases": [a.model_dump(mode="json") for a in aliases.values()]},
        indent=2,
    )


@mcp.prompt(
    name="plan_night_session",
    title="Plan night session",
    description=(
        "Guide the host through collecting context and normalizing "
        "a night-planning request for Nadir."
    ),
)
def plan_night_session(
    destination: str,
    dates: str,
    equipment_summary: str,
    session_goal: str,
) -> list[dict[str, Any]]:
    instructions = dedent(
        f"""
        Help the user plan an observing session with Nadir.

        User-provided context:
        - destination: {destination}
        - dates: {dates}
        - equipment summary: {equipment_summary}
        - session goal: {session_goal}

        Workflow:
        1. Collect any missing critical inputs:
           - exact observing window or nightly duration
           - visual vs imaging mode
           - target classes or priorities
           - constraints such as moon tolerance, minimum altitude, and max targets
        2. If the destination is textual rather than already structured, call `resolve_place`.
        3. Normalize the planning request to match the session-request schema.
        4. Use `night_overview`, `rank_targets`, and `build_session_plan` for the
           final recommendation.

        When discussing tool orchestration:
        - use async/concurrent calls only for independent lookups
        - keep dependent calls sequential
        - prefer one composed planning tool when the same multi-step chain is always required
        """
    ).strip()

    return [
        {
            "role": "user",
            "content": {
                "type": "text",
                "text": instructions,
            },
        },
        {
            "role": "user",
            "content": {
                "type": "resource",
                "resource": {
                    "uri": "nadir://docs/night-planning-playbook",
                    "mimeType": "text/markdown",
                    "text": _night_planning_playbook_markdown(),
                },
            },
        },
        {
            "role": "user",
            "content": {
                "type": "resource",
                "resource": {
                    "uri": "nadir://schemas/session-request",
                    "mimeType": "application/json",
                    "text": _session_request_example(),
                },
            },
        },
    ]


@mcp.tool
def image_scale(focal_mm: float, pixel_um: float) -> dict[str, float]:
    """Compute image scale in arcseconds per pixel.

    Args:
        focal_mm: Effective focal length in mm (include Barlow/reducer).
        pixel_um: Pixel pitch in microns.

    Returns:
        A dict with ``scale_arcsec_per_px``.
    """
    return {"scale_arcsec_per_px": compute_image_scale(focal_mm, pixel_um)}


@mcp.tool
def field_of_view(
    focal_mm: float,
    sensor_width_mm: float,
    sensor_height_mm: float,
) -> dict[str, float]:
    """Compute sensor field of view in degrees.

    Args:
        focal_mm: Effective focal length in mm.
        sensor_width_mm: Sensor width in mm.
        sensor_height_mm: Sensor height in mm.

    Returns:
        A dict with ``width_deg`` and ``height_deg``.
    """
    width_deg, height_deg = compute_fov(focal_mm, sensor_width_mm, sensor_height_mm)
    return {"width_deg": width_deg, "height_deg": height_deg}


@mcp.tool
def sampling_check(
    focal_mm: float,
    pixel_um: float,
    expected_seeing_arcsec: float,
) -> dict[str, Any]:
    """Evaluate sampling (under / well / over) for a given setup and seeing.

    Args:
        focal_mm: Effective focal length in mm.
        pixel_um: Pixel pitch in microns.
        expected_seeing_arcsec: Expected FWHM seeing at the site/epoch.

    Returns:
        A dict with ``scale_arcsec_per_px``, ``nyquist_seeing_arcsec``, and
        ``verdict`` ("undersampled" | "well-sampled" | "oversampled").
    """
    scale = compute_image_scale(focal_mm, pixel_um)
    result = check_sampling(scale, expected_seeing_arcsec)
    return {
        "scale_arcsec_per_px": result.scale_arcsec_per_px,
        "nyquist_seeing_arcsec": result.nyquist_seeing_arcsec,
        "verdict": result.verdict,
    }


@mcp.tool
async def sun_now() -> dict[str, Any]:
    """Snapshot of current solar activity from NOAA SWPC.

    Returns:
        A dict with ``captured_at`` (ISO UTC), ``active_regions`` (list
        filtered to the most recent reporting day), ``latest_xray_flux``,
        ``peak_xray_flux_6h`` (both GOES long-channel, classified A/B/C/M/X),
        and ``latest_kp`` (planetary K-index).
    """
    status = await fetch_solar_status()
    return status.model_dump(mode="json")


@mcp.tool
async def resolve_place(query: str) -> dict[str, Any]:
    """Geocode a place name to a Location with elevation.

    Combines Nominatim (name -> lat/lon) and Open-Meteo (lat/lon -> elevation_m).
    Open-Meteo failures degrade gracefully to elevation_m=0.0 with a logged
    warning; Nominatim failures propagate as-is.

    Args:
        query: Place name, e.g. "Mahón" or "Mahón, España".

    Returns:
        Dict with keys: name, latitude, longitude, elevation_m, bortle.
    """
    location = await _places.resolve_place(query)
    return location.model_dump(mode="json")


@mcp.tool
async def resolve_target(name: str) -> dict[str, Any]:
    """Resolve a target name to structured data.

    Accepts catalog IDs (``"NGC 224"``, ``"M 31"``), Messier numbers
    (``"M 31"``), folk aliases (``"Leo Triplet"``), or solar names
    (``"Sun"``).

    Returns a dict with a ``"kind"`` field discriminating ``"single"``
    (SolarTarget or DeepSkyTarget) from ``"group"`` (TargetGroup).  All
    remaining fields mirror the resolved object's model fields.

    Raises:
        TargetNotFoundError: When the name cannot be resolved via solar
            built-ins, folk-name aliases, or the OpenNGC catalog.
    """
    res = _resolve_target_core(name)
    if isinstance(res, TargetGroup):
        return {"kind": "group", **res.model_dump(mode="json")}
    return {"kind": "single", **res.model_dump(mode="json")}


@mcp.tool
async def frame(
    target: str,
    location: dict[str, Any],
    equipment: dict[str, Any],
    when: AwareDatetime,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a target framing description (FOV-on-target) with optional SVG.

    Sprint 2 v0 supports target='Sun' (case-insensitive). Other targets raise
    NotImplementedError pointing at the Sprint that adds them (2.5 for
    lunar / planetary, 3+ for deep-sky).

    Args:
        target: Target name; resolved via core.targets.catalog.resolve_target.
        location: Serialised Location dict (name, latitude, longitude,
            elevation_m, bortle).
        equipment: Serialised Equipment dict (telescope, focal_length_mm,
            aperture_mm, camera, pixel_um, sensor_width_mm, sensor_height_mm,
            barlow). Note focal_length_mm is the BASE telescope focal; the
            effective length used internally is focal_length_mm * barlow.
        when: UTC-aware ISO 8601 datetime. Naive datetimes are rejected at
            validation time — pass an offset (e.g. ``2026-08-12T17:00:00Z``).
        seeing_arcsec: Expected FWHM seeing for the sampling check.
        include_svg: When True (default), the response includes a 'svg' key
            with the rendered SVG string.

    Returns:
        Dict with FrameDescription fields plus optional 'svg'.
    """
    target_obj = _resolve_target_core(target)
    if isinstance(target_obj, TargetGroup):
        raise ValueError(
            f"{target!r} resolves to a group of {len(target_obj.members)} targets. "
            "Use frame_group instead."
        )
    loc = Location.model_validate(location)
    eq = Equipment.model_validate(equipment)
    target_pos = compute_target_position(target_obj, loc, when)
    frame_desc = compose_frame(target_pos, eq, seeing_arcsec=seeing_arcsec)
    payload = frame_desc.model_dump(mode="json")
    if include_svg:
        payload["svg"] = render_svg(frame_desc)
    return payload


@mcp.tool(output_schema=FrameGroupDescription.model_json_schema())
async def frame_group(
    group_name: str,
    location: dict[str, Any],
    equipment: dict[str, Any],
    when: AwareDatetime,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a framing description for a folk-name group of DSO targets with optional SVG.

    Use this tool when a folk name (e.g. "Leo Triplet", "Markarian's Chain") refers to
    a multi-member group of objects that you want to frame together.  For single-object
    targets use ``frame`` instead.

    Args:
        group_name: Folk name of the group, e.g. "Leo Triplet".  Case-insensitive;
            resolved via the Nadir alias catalog.
        location: Serialised Location dict (name, latitude, longitude,
            elevation_m, bortle).
        equipment: Serialised Equipment dict (telescope, focal_length_mm,
            aperture_mm, camera, pixel_um, sensor_width_mm, sensor_height_mm,
            barlow).
        when: UTC-aware ISO 8601 datetime.  Naive datetimes are rejected at
            validation time — pass an offset (e.g. ``2027-03-15T01:30:00Z``).
        seeing_arcsec: Expected FWHM seeing for the sampling check.
        include_svg: When True (default), the response includes a 'svg' key
            with the rendered SVG string.

    Returns:
        Dict with FrameGroupDescription fields plus optional 'svg'.

    Raises:
        ValueError: If the group name is unknown, or if it maps to a
            single-target alias (use ``frame`` for those).
    """
    alias = lookup_alias(group_name)
    if alias is None:
        raise ValueError(
            f"{group_name!r} not found in aliases. See nadir://catalog/aliases."
        )
    if len(alias.members) == 1:
        raise ValueError(
            f"{group_name!r} is a single-target alias. Use frame instead."
        )
    members = tuple(_target_from_opennc(oid) for oid in alias.members)
    group = TargetGroup(name=alias.display_name, members=members)
    loc = Location.model_validate(location)
    eq = Equipment.model_validate(equipment)
    gp = compute_group_position(group, loc, when)
    desc = compose_group_frame(gp, eq, seeing_arcsec=seeing_arcsec)
    payload = desc.model_dump(mode="json")
    if include_svg:
        payload["svg"] = render_svg(desc)
    return payload


@mcp.tool(output_schema=NightOverviewModel.model_json_schema())
async def night_overview(
    location: dict[str, Any],
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Summarize darkness, Moon, and weather for one observing window.

    Args:
        location: Serialized Location dict (name, latitude, longitude,
            elevation_m, optional bortle).
        start: Start of the observing window; must be timezone-aware.
        end: End of the observing window; must be later than start.

    Returns:
        Structured night overview with astronomical darkness, Moon state,
        weather summary, and an overall quality rating.
    """
    loc = Location.model_validate(location)
    window = TimeWindow(start=start, end=end)
    overview = await _planner_get_night_overview(loc, window)
    return overview.model_dump(mode="json")


@mcp.tool(output_schema=RankedTargetsResponse.model_json_schema())
async def rank_targets(
    location: dict[str, Any],
    equipment: dict[str, Any],
    start: datetime,
    end: datetime,
    preferences: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Rank curated night-sky targets for a site, window, and setup.

    Args:
        location: Serialized Location dict.
        equipment: Serialized Equipment dict.
        start: Start of the observing window; must be timezone-aware.
        end: End of the observing window; must be later than start.
        preferences: Optional SessionPreferences-like dict. When omitted,
            defaults to imaging mode, efficient pacing, medium moon tolerance,
            30° minimum altitude, and up to 4 targets.

    Returns:
        Structured response with the computed night overview and a ranked list
        of curated targets including scores, reasons, and warnings.
    """
    loc = Location.model_validate(location)
    eq = Equipment.model_validate(equipment)
    window = TimeWindow(start=start, end=end)
    prefs = SessionPreferences.model_validate(preferences or {})
    ranked = await _planner_get_ranked_targets(loc, window, eq, prefs)
    return ranked.model_dump(mode="json")


@mcp.tool(output_schema=SessionPlanModel.model_json_schema())
async def build_session_plan(
    location: dict[str, Any],
    equipment: dict[str, Any],
    start: datetime,
    end: datetime,
    preferences: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a structured observing plan for a single night window.

    Args:
        location: Serialized Location dict.
        equipment: Serialized Equipment dict.
        start: Start of the observing window; must be timezone-aware.
        end: End of the observing window; must be later than start.
        preferences: Optional SessionPreferences-like dict.

    Returns:
        Structured session plan with overview, scheduled targets, alternatives,
        and planning notes.
    """
    request = SessionRequest(
        location=Location.model_validate(location),
        window=TimeWindow(start=start, end=end),
        equipment=Equipment.model_validate(equipment),
        preferences=SessionPreferences.model_validate(preferences or {}),
    )
    plan = await _planner_build_session_plan(request)
    return plan.model_dump(mode="json")


@mcp.tool(output_schema=TargetObservabilityResponse.model_json_schema())
async def target_observability(
    target: str,
    location: dict[str, Any],
    start: datetime,
    end: datetime,
    equipment: dict[str, Any] | None = None,
    min_altitude_deg: float = 30.0,
) -> dict[str, Any]:
    """Compute a detailed observability report for a target or target group.

    Samples the target's altitude/azimuth track at 5-minute intervals across the
    given window and returns an altitude curve, culmination time, minutes above the
    minimum altitude, moon separation at culmination, derived physical metrics (for
    deep-sky targets), framing fit (when equipment is provided), and an overall
    observability rating.

    Args:
        target: Target name; resolved via the Nadir catalog.  Examples: ``"Sun"``,
            ``"M 31"``, ``"Leo Triplet"``.
        location: Serialised Location dict (name, latitude, longitude,
            elevation_m, optional bortle).
        start: Start of the observing window; must be timezone-aware.
        end: End of the observing window; must be later than start.
        equipment: Optional serialised Equipment dict.  When provided, a framing
            fit score and label are computed for single deep-sky targets.
        min_altitude_deg: Altitude threshold in degrees for counting observable
            time (default 30°).

    Returns:
        Structured observability report with altitude curve, culmination, moon
        separation, derived metrics, framing fit, and overall rating.

    Raises:
        ValueError / TargetNotFoundError: When the target name cannot be resolved.
        NotImplementedError: For lunar or planetary targets (Sprint 4).
    """
    resolved = _resolve_target_core(target)
    loc = Location.model_validate(location)
    win = TimeWindow(start=start, end=end)
    eq = Equipment.model_validate(equipment) if equipment is not None else None
    resp = compute_target_observability(resolved, loc, win, eq, min_altitude_deg)
    return resp.model_dump(mode="json")


def main() -> None:
    """Entry point for the ``nadir-mcp`` console script."""
    mcp.run()


if __name__ == "__main__":
    main()
