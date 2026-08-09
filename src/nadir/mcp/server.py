"""FastMCP server exposing Nadir's astronomy capabilities.

Run with:
    uv run nadir-mcp

Or register in Claude Desktop / any MCP client with:
    {
      "mcpServers": {
        "nadir": { "command": "uv", "args": ["run", "nadir-mcp"] }
      }
    }

Tool naming
-----------
All MCP tools are exposed under the ``nadir_*`` prefix to avoid collisions when
hosted alongside other MCP servers.  The Python bindings keep their short names
(``frame``, ``resolve_target`` …) for ergonomic in-process imports.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from textwrap import dedent
from typing import Any, Literal

from fastmcp import FastMCP
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from nadir.core.eclipse import parse_eclipse_date, rank_sites
from nadir.core.eclipse_schemas import EclipseSitesResponse, RankedEclipseSite
from nadir.core.ephemeris.positions import compute_group_position, compute_target_position
from nadir.core.framing.compose import compose_frame as compose_frame_compose
from nadir.core.framing.compose import compose_group_frame
from nadir.core.framing.schemas import FrameDescription, FrameGroupDescription
from nadir.core.framing.svg import render_svg
from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.core.schemas import DeepSkyTarget, Equipment, Location, SolarTarget, TargetGroup
from nadir.core.solar.schemas import SolarStatus
from nadir.core.targets.catalog import (
    resolve_target as _resolve_target_core,
)
from nadir.core.targets.catalog import (
    target_from_opennc,
)
from nadir.data.aliases import load_aliases, lookup_alias
from nadir.data.featured import SeasonName, featured_for_season
from nadir.feeds import places as _places
from nadir.feeds.noaa_swpc import fetch_solar_status
from nadir.planner.acquisition import recommend_acquisition as _recommend_acquisition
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
from nadir.profile import store
from nadir.profile.schemas import (
    CameraEntry,
    CameraSensorType,
    EyepieceEntry,
    FilterBand,
    FilterCompatibleMode,
    FilterCompatibleSensor,
    FilterEntry,
    FilterType,
    LocationEntry,
    ProfileMeta,
    SetupEntry,
    TelescopeEntry,
    TelescopeOpticalDesign,
)

mcp: FastMCP = FastMCP("nadir")

SamplingRegime = Literal["long-exposure", "lucky-imaging"]

# ---------------------------------------------------------------------------
# Tool annotation presets
# ---------------------------------------------------------------------------
# Per MCP best practices §"Tool Annotations".  Every Nadir tool is read-only
# and idempotent; the only axis that varies is whether it touches external
# services (openWorldHint).

_OFFLINE_READ_ONLY: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_ONLINE_READ_ONLY: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}
_OFFLINE_WRITE_ADDITIVE: dict[str, bool] = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_OFFLINE_WRITE_DESTRUCTIVE: dict[str, bool] = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": False,
    "openWorldHint": False,
}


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
    verdict: str = Field(description='"undersampled" | "well-sampled" | "oversampled"')
    regime: str = Field(description='"long-exposure" | "lucky-imaging"')
    assumption: str
    model_config = ConfigDict(frozen=True)


class FrameWithSvg(FrameDescription):
    """Single-target framing description plus optional SVG overlay."""

    svg: str | None = None


class FrameGroupWithSvg(FrameGroupDescription):
    """Group framing description plus optional SVG overlay."""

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


# ---------------------------------------------------------------------------
# Capability + workflow markdown blobs
# ---------------------------------------------------------------------------


def _capabilities_markdown() -> str:
    return dedent(
        """
        # Nadir MCP capabilities

        Nadir is an astronomy planning and framing capability server.  All
        calculation tools are read-only and idempotent; ``openWorldHint`` is
        true only for tools that hit live feeds (Nominatim, Open-Meteo, NOAA
        SWPC).  Profile tools write the user's local config but never reach
        the network.

        ## What Nadir can do

        - Resolve human place names into structured observing sites with elevation
        - Resolve target names (catalog IDs, Messier, folk-name aliases, "Sun")
          to discriminated single | group payloads
        - Compute image scale, field of view, and sampling verdicts
        - Snapshot current solar activity from NOAA SWPC
        - Compute planning-grade local solar-eclipse circumstances and rank sites
        - Compose framing descriptions (FOV-on-target) for the Sun and deep-sky
          objects, with optional SVG previews
        - Compose group framing for folk-name multi-object groups (e.g. "Leo
          Triplet") with bounding box and per-member positions
        - Build full night-session plans: night overview, ranked targets,
          observability curves, and fallbacks
        - Maintain a persistent **user profile** (locations, telescopes,
          cameras, eyepieces, filters, setups) with defaults; all calc tools accept
          shorthand (slug | dict | omitted-uses-default)

        ## Tools (all prefixed ``nadir_``)

        Imaging math (offline, deterministic):

        - ``nadir_compute_image_scale(focal_mm, pixel_um)``
        - ``nadir_compute_fov(focal_mm, sensor_width_mm, sensor_height_mm)``
        - ``nadir_check_sampling(focal_mm, pixel_um, expected_seeing_arcsec)``

        Resolution & live feeds:

        - ``nadir_resolve_place(query)`` — geocode + elevation
        - ``nadir_resolve_target(name)`` — discriminated single | group
        - ``nadir_get_sun_now()`` — NOAA SWPC snapshot

        Framing (accept shorthand):

        - ``nadir_compose_frame(target, when, [location], [setup], [components])``
        - ``nadir_compose_frame_group(group_name, when, [location], [setup], [components])``

        Eclipses:

        - ``nadir_eclipse_circumstances(date, [sites])`` — geometric contacts,
          observability at maximum, and candidate-site ranking. Verify path-edge
          calls against an authoritative Besselian-elements source and check the
          real horizon manually.

        Night planning (accept shorthand):

        - ``nadir_get_night_overview(start, end, [location])``
        - ``nadir_rank_targets(start, end, [location], [setup|components], [offset], [prefs])``
        - ``nadir_build_session_plan(start, end, [location], [setup|components], [preferences])``
        - ``nadir_target_observability(target, start, end, [location], [setup|components])``

        User profile — CRUD:

        - ``nadir_save_location / telescope / camera / eyepiece / filter / setup``
        - ``nadir_remove_location / telescope / camera / eyepiece / filter / setup``

        User profile — defaults:

        - ``nadir_set_default_location(slug | None)``
        - ``nadir_set_default_imaging_setup(slug | None)``
        - ``nadir_set_default_visual_setup(slug | None)``

        User profile — assistance:

        - ``nadir_register_missing(kind, hint)`` — pre-filled payload (location
          auto-geocoded) or skeleton for the host to fill from WebSearch + user
        - ``nadir_describe_profile_entry(kind)`` — JSON Schema introspection

        ## Resources

        - ``nadir://docs/capabilities`` — this document
        - ``nadir://docs/profile-usage`` — assistant guide for profile workflows
        - ``nadir://docs/night-planning-playbook`` — host workflow guide
        - ``nadir://schemas/equipment-profile`` — Equipment example
        - ``nadir://schemas/session-preferences`` — SessionPreferences example
        - ``nadir://schemas/session-request`` — SessionRequest example
        - ``nadir://catalog/featured-targets/{season}`` — curated DSO list per season
        - ``nadir://catalog/aliases`` — folk-name alias catalog
        - ``nadir://user/profile`` — defaults + schema_version
        - ``nadir://user/locations`` — saved observing sites
        - ``nadir://user/telescopes``, ``nadir://user/cameras``, ``nadir://user/eyepieces``
        - ``nadir://user/filters`` — saved optical filters
        - ``nadir://user/setups`` — saved gear combinations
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
        5. If the place is textual, call ``nadir_resolve_place``
        6. Normalize the request using ``nadir://schemas/session-request``
        7. Call:
           - ``nadir_get_night_overview``
           - ``nadir_rank_targets`` (paginate with ``offset`` if needed)
           - ``nadir_build_session_plan``
           - optionally ``nadir_compose_frame`` / ``nadir_compose_frame_group``
             for finalists

        ## Async orchestration guidance

        A host or composed tool should:

        - run independent feed lookups concurrently
        - keep dependent calls sequential
        - prefer one composed planning tool when the same 3-4 step chain is
          always required for a good answer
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


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------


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
        ValueError: If *season* is not a valid season name.  The message lists
            the accepted values.
    """
    valid: tuple[SeasonName, ...] = ("spring", "summer", "autumn", "winter")
    if season not in valid:
        raise ValueError(
            f"Unknown season {season!r}. Valid values: {', '.join(valid)}."
        )
    ids = featured_for_season(season)
    targets = [target_from_opennc(i) for i in ids]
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


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------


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
        2. If the destination is textual rather than already structured, call
           ``nadir_resolve_place``.
        3. Normalize the planning request to match the session-request schema.
        4. Use ``nadir_get_night_overview``, ``nadir_rank_targets``, and
           ``nadir_build_session_plan`` for the final recommendation.

        When discussing tool orchestration:
        - use async/concurrent calls only for independent lookups
        - keep dependent calls sequential
        - prefer one composed planning tool when the same multi-step chain is
          always required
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


# ---------------------------------------------------------------------------
# Imaging math tools (offline, pure)
# ---------------------------------------------------------------------------


@mcp.tool(
    name="nadir_compute_image_scale",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=ImageScaleResult.model_json_schema(),
)
def image_scale(focal_mm: float, pixel_um: float) -> dict[str, float]:
    """Compute image scale in arcseconds per pixel.

    Args:
        focal_mm: Effective focal length in mm (include Barlow/reducer).
        pixel_um: Pixel pitch in microns.

    Returns:
        A dict with ``scale_arcsec_per_px``.
    """
    return {"scale_arcsec_per_px": compute_image_scale(focal_mm, pixel_um)}


@mcp.tool(
    name="nadir_compute_fov",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=FieldOfViewResult.model_json_schema(),
)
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


@mcp.tool(
    name="nadir_check_sampling",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=SamplingCheckResult.model_json_schema(),
)
def sampling_check(
    focal_mm: float,
    pixel_um: float,
    expected_seeing_arcsec: float,
    regime: SamplingRegime = "long-exposure",
) -> dict[str, Any]:
    """Evaluate sampling (under / well / over) for a given setup and seeing.

    Args:
        focal_mm: Effective focal length in mm.
        pixel_um: Pixel pitch in microns.
        expected_seeing_arcsec: Expected FWHM seeing at the site/epoch.
        regime: Sampling heuristic context. ``long-exposure`` is the default
            seeing-limited Nyquist check; ``lucky-imaging`` keeps the same
            numeric verdict but labels it as a conservative seeing proxy for
            high-frame-rate solar/planetary work.

    Returns:
        A dict with ``scale_arcsec_per_px``, ``nyquist_seeing_arcsec``, and
        ``verdict`` ("undersampled" | "well-sampled" | "oversampled"), plus
        the ``regime`` and an ``assumption`` string explaining the heuristic.
    """
    scale = compute_image_scale(focal_mm, pixel_um)
    result = check_sampling(scale, expected_seeing_arcsec)
    assumption = (
        "lucky-imaging mode: verdict uses seeing as a conservative proxy; "
        "high-frame-rate solar/planetary capture can tolerate more sampling "
        "than long-exposure deep-sky imaging."
        if regime == "lucky-imaging"
        else "Long-exposure mode: verdict assumes seeing-limited Nyquist sampling."
    )
    return {
        "scale_arcsec_per_px": result.scale_arcsec_per_px,
        "nyquist_seeing_arcsec": result.nyquist_seeing_arcsec,
        "verdict": result.verdict,
        "regime": regime,
        "assumption": assumption,
    }


# ---------------------------------------------------------------------------
# Live-feed tools
# ---------------------------------------------------------------------------


@mcp.tool(
    name="nadir_get_sun_now",
    annotations=_ONLINE_READ_ONLY,
    output_schema=SolarStatus.model_json_schema(),
)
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


@mcp.tool(
    name="nadir_resolve_place",
    annotations=_ONLINE_READ_ONLY,
    output_schema=Location.model_json_schema(),
)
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


# ---------------------------------------------------------------------------
# Resolution & framing tools
# ---------------------------------------------------------------------------


@mcp.tool(
    name="nadir_resolve_target",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=ResolvedTarget.model_json_schema(),
)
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


@mcp.tool(
    name="nadir_compose_frame",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=FrameWithSvg.model_json_schema(),
)
async def compose_frame(
    target: str,
    when: AwareDatetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a target framing description (FOV-on-target) with optional SVG.

    Supports the Sun and deep-sky objects. For folk-name groups (e.g. "Leo
    Triplet") use ``nadir_compose_frame_group``.

    Equipment shorthand:
        - ``setup=<slug>`` expands a saved combination from your profile.
        - ``telescope`` / ``camera`` / ``barlow`` / ``reducer`` / ``filters``
          override individual components inline.
        - Omitting both falls back to ``default_imaging_setup``.

    Location shorthand:
        - ``location`` may be a dict, a slug, or omitted (uses ``default_location``).

    Returns:
        FrameDescription fields plus optional 'svg' overlay.
    """
    target_obj = _resolve_target_core(target)
    if isinstance(target_obj, TargetGroup):
        raise ValueError(
            f"{target!r} resolves to a group of {len(target_obj.members)} "
            f"targets. Use nadir_compose_frame_group instead."
        )
    if not isinstance(target_obj, SolarTarget | DeepSkyTarget):
        raise NotImplementedError(
            f"{target!r} resolved to {type(target_obj).__name__}, which is "
            f"not yet supported by nadir_compose_frame (Sprint 4)."
        )
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=None,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode="imaging",
    )
    target_pos = compute_target_position(target_obj, loc, when)
    frame_desc = compose_frame_compose(target_pos, eq, seeing_arcsec=seeing_arcsec)
    payload = frame_desc.model_dump(mode="json")
    if include_svg:
        payload["svg"] = render_svg(frame_desc)
    return payload


@mcp.tool(
    name="nadir_compose_frame_group",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=FrameGroupWithSvg.model_json_schema(),
)
async def compose_frame_group(
    group_name: str,
    when: AwareDatetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a group framing description (multi-object folk groups).

    Equipment + location shorthand identical to ``nadir_compose_frame``.
    Always assumes mode='imaging' (no eyepiece can frame a multi-object group).

    Raises:
        ValueError: If the group name is unknown, or if it maps to a
            single-target alias (use ``nadir_compose_frame`` for those).
    """
    alias = lookup_alias(group_name)
    if alias is None:
        raise ValueError(
            f"{group_name!r} not found in aliases. See nadir://catalog/aliases."
        )
    if len(alias.members) == 1:
        raise ValueError(
            f"{group_name!r} is a single-target alias. Use "
            f"nadir_compose_frame instead."
        )
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=None,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode="imaging",
    )
    members = tuple(target_from_opennc(oid) for oid in alias.members)
    group = TargetGroup(name=alias.display_name, members=members)
    gp = compute_group_position(group, loc, when)
    desc = compose_group_frame(gp, eq, seeing_arcsec=seeing_arcsec)
    payload = desc.model_dump(mode="json")
    if include_svg:
        payload["svg"] = render_svg(desc)
    return payload


# ---------------------------------------------------------------------------
# Night-planning tools
# ---------------------------------------------------------------------------


@mcp.tool(
    name="nadir_get_night_overview",
    annotations=_ONLINE_READ_ONLY,
    output_schema=NightOverviewModel.model_json_schema(),
)
async def night_overview(
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
) -> dict[str, Any]:
    """Summarize darkness, Moon, and weather for one observing window.

    Location shorthand: dict, slug, or omitted (uses default_location).
    """
    from nadir.profile.resolve import resolve_location_only
    loc = resolve_location_only(location)
    window = TimeWindow(start=start, end=end)
    overview = await _planner_get_night_overview(loc, window)
    return overview.model_dump(mode="json")


@mcp.tool(
    name="nadir_rank_targets",
    annotations=_ONLINE_READ_ONLY,
    output_schema=PaginatedRankedTargets.model_json_schema(),
)
async def rank_targets(
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    eyepiece: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    preferences: dict[str, Any] | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    """Rank curated night-sky targets for a site, window, and setup.

    Location + equipment shorthand identical to ``nadir_compose_frame``.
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
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    eyepiece: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    preferences: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a structured observing plan for a single night window.

    Location + equipment shorthand. See ``nadir_compose_frame`` for details.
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
    return plan.model_dump(mode="json")


@mcp.tool(
    name="nadir_target_observability",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=TargetObservabilityResponse.model_json_schema(),
)
async def target_observability(
    target: str,
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    eyepiece: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    min_altitude_deg: float = 30.0,
) -> dict[str, Any]:
    """Compute a detailed observability report for a target or target group.

    Equipment is optional — when provided, framing-fit metrics are added.
    Location shorthand identical to other tools.
    """
    resolved = _resolve_target_core(target)
    from nadir.profile.resolve import resolve_location_only, resolve_observation_context
    loc = resolve_location_only(location)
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
        _, eq = resolve_observation_context(
            location=location, setup=setup,
            telescope=telescope, camera=camera, eyepiece=eyepiece,
            barlow=barlow, reducer=reducer, filters=filters,
            required_mode=inferred_mode,
        )
    resp = compute_target_observability(resolved, loc, win, eq, min_altitude_deg)
    return resp.model_dump(mode="json")


@mcp.tool(
    name="nadir_eclipse_circumstances",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=EclipseSitesResponse.model_json_schema(),
)
async def eclipse_circumstances(
    date: str,
    sites: list[dict[str, Any] | str] | None = None,
) -> dict[str, Any]:
    """Compute planning-grade local circumstances for a solar eclipse.

    ``date`` must use ``YYYY-MM-DD``. Sites accept saved location slugs or
    inline location dictionaries; omit them to use ``default_location``.
    Visible sites rank ahead of geometric overlaps below the horizon.
    Near a path edge, cross-check against authoritative Besselian elements.
    """
    when = parse_eclipse_date(date)
    raw_sites: list[dict[str, Any] | str | None] = (
        list(sites) if sites else [None]
    )
    if len(raw_sites) > 10:
        raise ValueError("sites accepts at most 10 locations")

    from nadir.profile.resolve import resolve_location_only

    locations = [resolve_location_only(site) for site in raw_sites]
    ranked = rank_sites(locations, when)
    response = EclipseSitesResponse(
        date=date,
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
    name="nadir_recommend_acquisition",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=AcquisitionRecommendation.model_json_schema(),
)
async def recommend_acquisition(
    target: str,
    duration_minutes: int,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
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


# ---------------------------------------------------------------------------
# Profile — save_* tools
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


@mcp.tool(
    name="nadir_save_location",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=LocationEntry.model_json_schema(),
)
async def save_location(
    name: str,
    latitude: float,
    longitude: float,
    elevation_m: float,
    slug: str | None = None,
    bortle: int | None = None,
    sqm_mag_arcsec2: float | None = None,
    horizon_obstruction_deg: float | None = None,
    timezone: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Location in the user profile.

    When to use:
        After ``nadir_register_missing(kind="location", hint=...)`` returned a
        payload and the user confirmed the data.

    Slug behaviour:
        - If ``slug`` is omitted, it is auto-generated from ``name`` (brand /
          linguistic noise stripped; collisions resolved by ``-2``, ``-3`` …).
        - If ``slug`` is provided, it is used verbatim.

    Existing entries:
        - With ``overwrite_existing=False`` (default), a duplicate slug raises
          ``ProfileEntryExists`` so the agent can surface the conflict.
        - With ``overwrite_existing=True``, the existing entry is replaced
          atomically (a ``.bak`` of the previous file is kept).

    Returns:
        The saved entry as a dict including the resolved ``slug``.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_locations().keys()), kind="location")
    entry = LocationEntry(
        slug=slug, name=name,
        latitude=latitude, longitude=longitude, elevation_m=elevation_m,
        bortle=bortle, sqm_mag_arcsec2=sqm_mag_arcsec2,
        horizon_obstruction_deg=horizon_obstruction_deg,
        timezone=timezone, notes=notes,
        created_at=_now(),
    )
    store.save_location(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_telescope",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=TelescopeEntry.model_json_schema(),
)
async def save_telescope(
    name: str,
    optical_design: TelescopeOpticalDesign,
    focal_mm: float,
    aperture_mm: float,
    slug: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Telescope in the user profile.

    Use after gathering specs via WebSearch + user confirmation following a
    ``nadir_register_missing(kind="telescope", ...)``.

    Args:
        optical_design: One of refractor-achromat, refractor-apo,
            refractor-petzval, newton, sct, edge-sct, rasa, hyperstar, rc,
            cdk, mak-cass, mak-newton, solar-ha, solar-white-light, other.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_telescopes().keys()), kind="telescope")
    entry = TelescopeEntry(
        slug=slug, name=name,
        optical_design=optical_design,
        focal_mm=focal_mm, aperture_mm=aperture_mm,
        notes=notes, created_at=_now(),
    )
    store.save_telescope(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_camera",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=CameraEntry.model_json_schema(),
)
async def save_camera(
    name: str,
    sensor_type: CameraSensorType,
    pixel_um: float,
    sensor_width_mm: float,
    sensor_height_mm: float,
    slug: str | None = None,
    resolution_x_px: int | None = None,
    resolution_y_px: int | None = None,
    cooled: bool | None = None,
    read_noise_e: float | None = None,
    full_well_e: int | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Camera in the user profile.

    Args:
        sensor_type: One of mono, osc, dslr, other. Use ``osc`` for one-shot
            colour astronomy cameras.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_cameras().keys()), kind="camera")
    entry = CameraEntry(
        slug=slug, name=name,
        sensor_type=sensor_type,
        pixel_um=pixel_um,
        sensor_width_mm=sensor_width_mm, sensor_height_mm=sensor_height_mm,
        resolution_x_px=resolution_x_px, resolution_y_px=resolution_y_px,
        cooled=cooled, read_noise_e=read_noise_e, full_well_e=full_well_e,
        notes=notes, created_at=_now(),
    )
    store.save_camera(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_eyepiece",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=EyepieceEntry.model_json_schema(),
)
async def save_eyepiece(
    name: str,
    focal_mm: float,
    afov_deg: float,
    slug: str | None = None,
    focal_min_mm: float | None = None,
    focal_max_mm: float | None = None,
    afov_min_deg: float | None = None,
    afov_max_deg: float | None = None,
    barrel_mm: float | None = None,
    eye_relief_mm: float | None = None,
    optical_design: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) an Eyepiece in the user profile.

    For zoom eyepieces, keep ``focal_mm`` and ``afov_deg`` as representative
    values and include the first-class range fields.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_eyepieces().keys()), kind="eyepiece")
    entry = EyepieceEntry(
        slug=slug, name=name,
        focal_mm=focal_mm, afov_deg=afov_deg,
        focal_min_mm=focal_min_mm,
        focal_max_mm=focal_max_mm,
        afov_min_deg=afov_min_deg,
        afov_max_deg=afov_max_deg,
        barrel_mm=barrel_mm,
        eye_relief_mm=eye_relief_mm,
        optical_design=optical_design,
        notes=notes, created_at=_now(),
    )
    store.save_eyepiece(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_filter",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=FilterEntry.model_json_schema(),
)
async def save_filter(
    name: str,
    filter_type: FilterType,
    slug: str | None = None,
    compatible_modes: list[FilterCompatibleMode] | None = None,
    compatible_sensors: list[FilterCompatibleSensor] | None = None,
    bands: list[FilterBand] | None = None,
    bandwidth_nm: float | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) an optical Filter in the user profile."""
    if slug is None:
        slug = store.slugify(name, set(store.load_filters().keys()), kind="filter")
    entry = FilterEntry(
        slug=slug,
        name=name,
        filter_type=filter_type,
        compatible_modes=(
            compatible_modes
            if compatible_modes is not None
            else FilterEntry.model_fields["compatible_modes"].get_default(
                call_default_factory=True,
            )
        ),
        compatible_sensors=compatible_sensors or [],
        bands=bands or [],
        bandwidth_nm=bandwidth_nm,
        notes=notes,
        created_at=_now(),
    )
    store.save_filter(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_setup",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=SetupEntry.model_json_schema(),
)
async def save_setup(
    name: str,
    mode: str,
    telescope: str,
    slug: str | None = None,
    camera: str | None = None,
    eyepiece: str | None = None,
    barlow: float = 1.0,
    reducer: float | None = None,
    filters: list[str] | None = None,
    mount: str | None = None,
    coma_corrector: bool = False,
    flattener: bool = False,
    default_location: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Setup in the user profile.

    The setup references telescope, camera/eyepiece, default_location by slug.
    Those refs must already exist in the catalog at save time.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_setups().keys()), kind="setup")
    entry = SetupEntry(
        slug=slug, name=name,
        mode=mode,  # type: ignore[arg-type]
        telescope=telescope, camera=camera, eyepiece=eyepiece,
        barlow=barlow, reducer=reducer,
        filters=filters or [],
        mount=mount,
        coma_corrector=coma_corrector, flattener=flattener,
        default_location=default_location,
        notes=notes, created_at=_now(),
    )
    store.save_setup(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Profile — remove_* tools
# ---------------------------------------------------------------------------


def _setups_referencing(field: str, slug: str) -> list[str]:
    """Return list of setup slugs whose ``field`` equals ``slug``."""
    return [
        s.slug for s in store.load_setups().values()
        if getattr(s, field, None) == slug
    ]


@mcp.tool(
    name="nadir_remove_location",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_location(slug: str) -> dict[str, Any]:
    """Remove a Location from the user profile.

    Fails listing dependent setups if any reference this location as their
    ``default_location``. The agent should ask the user how to proceed: edit
    the dependent setups, or remove them too.
    """
    dependents = _setups_referencing("default_location", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove location '{slug}': referenced as default_location "
            f"by setups: {', '.join(dependents)}. Edit those setups or remove "
            f"them first."
        )
    removed = store.remove_location(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_telescope",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_telescope(slug: str) -> dict[str, Any]:
    """Remove a Telescope. Fails if any setup references it."""
    dependents = _setups_referencing("telescope", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove telescope '{slug}': used by setups: "
            f"{', '.join(dependents)}. Edit or remove those setups first."
        )
    removed = store.remove_telescope(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_camera",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_camera(slug: str) -> dict[str, Any]:
    """Remove a Camera. Fails if any setup references it."""
    dependents = _setups_referencing("camera", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove camera '{slug}': used by setups: "
            f"{', '.join(dependents)}. Edit or remove those setups first."
        )
    removed = store.remove_camera(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_eyepiece",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_eyepiece(slug: str) -> dict[str, Any]:
    """Remove an Eyepiece. Fails if any setup references it."""
    dependents = _setups_referencing("eyepiece", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove eyepiece '{slug}': used by setups: "
            f"{', '.join(dependents)}. Edit or remove those setups first."
        )
    removed = store.remove_eyepiece(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_filter",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_filter(slug: str) -> dict[str, Any]:
    """Remove an optical Filter. No cascading effects."""
    removed = store.remove_filter(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_setup",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_setup(slug: str) -> dict[str, Any]:
    """Remove a Setup. No cascading effects."""
    removed = store.remove_setup(slug)
    return removed.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Profile — set_default_* tools
# ---------------------------------------------------------------------------


@mcp.tool(
    name="nadir_set_default_location",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=ProfileMeta.model_json_schema(),
)
async def set_default_location(slug: str | None) -> dict[str, Any]:
    """Set or clear the user's default observing location.

    Passing ``slug=None`` clears the default.
    """
    if slug is not None:
        locations = store.load_locations()
        if slug not in locations:
            raise store.ProfileEntryNotFound(
                f"Location '{slug}' not in profile. Available: {sorted(locations)}"
            )
    meta = store.load_profile()
    updated = meta.model_copy(update={"default_location": slug})
    store.save_profile(updated)
    return updated.model_dump(mode="json")


@mcp.tool(
    name="nadir_set_default_imaging_setup",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=ProfileMeta.model_json_schema(),
)
async def set_default_imaging_setup(slug: str | None) -> dict[str, Any]:
    """Set or clear the default imaging setup.  ``slug=None`` clears."""
    if slug is not None:
        setups = store.load_setups()
        if slug not in setups:
            raise store.ProfileEntryNotFound(
                f"Setup '{slug}' not in profile. Available: {sorted(setups)}"
            )
        if setups[slug].mode != "imaging":
            raise ValueError(
                f"Setup '{slug}' has mode='{setups[slug].mode}', cannot be "
                f"used as default_imaging_setup."
            )
    meta = store.load_profile()
    updated = meta.model_copy(update={"default_imaging_setup": slug})
    store.save_profile(updated)
    return updated.model_dump(mode="json")


@mcp.tool(
    name="nadir_set_default_visual_setup",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=ProfileMeta.model_json_schema(),
)
async def set_default_visual_setup(slug: str | None) -> dict[str, Any]:
    """Set or clear the default visual setup.  ``slug=None`` clears."""
    if slug is not None:
        setups = store.load_setups()
        if slug not in setups:
            raise store.ProfileEntryNotFound(
                f"Setup '{slug}' not in profile. Available: {sorted(setups)}"
            )
        if setups[slug].mode != "visual":
            raise ValueError(
                f"Setup '{slug}' has mode='{setups[slug].mode}', cannot be "
                f"used as default_visual_setup."
            )
    meta = store.load_profile()
    updated = meta.model_copy(update={"default_visual_setup": slug})
    store.save_profile(updated)
    return updated.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Profile — assistance tools
# ---------------------------------------------------------------------------

_PROFILE_SCHEMAS: dict[str, type[BaseModel]] = {
    "location": LocationEntry,
    "telescope": TelescopeEntry,
    "camera": CameraEntry,
    "eyepiece": EyepieceEntry,
    "filter": FilterEntry,
    "setup": SetupEntry,
}


@mcp.tool(
    name="nadir_register_missing",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,  # conservative: location hits the network
    },
)
async def register_missing(kind: str, hint: str) -> dict[str, Any]:
    """Produce a pre-filled or skeleton payload for a profile entry the agent
    is about to create.

    When to use this:
        Whenever the user mentions a location/telescope/camera/eyepiece/filter/setup
        that does not appear in ``nadir://user/<entity>``. Always before
        ``nadir_save_*``, never after.

    What you get back:
        - kind="location": a geocoded payload (latitude, longitude, elevation_m,
          name) ready to confirm with the user and pass to nadir_save_location.
        - other kinds: a skeleton with name=hint and JSON Schema metadata under
          ``_schema`` so the host knows what to ask the user.

    The ``_needs_confirmation: true`` field signals that the agent should ask
    the user to confirm before calling nadir_save_*.
    """
    if kind == "location":
        location = await _places.resolve_place(hint)
        slug_proposal = store.slugify(
            location.name, set(store.load_locations().keys()), kind="location",
        )
        return {
            "slug": slug_proposal,
            "name": location.name,
            "latitude": location.latitude,
            "longitude": location.longitude,
            "elevation_m": location.elevation_m,
            "bortle": location.bortle,
            "_needs_confirmation": True,
        }
    if kind not in _PROFILE_SCHEMAS:
        raise ValueError(
            f"Unknown kind {kind!r}. Valid: location, telescope, camera, "
            f"eyepiece, filter, setup."
        )
    model = _PROFILE_SCHEMAS[kind]
    skeleton: dict[str, Any] = {"name": hint, "_needs_confirmation": True}
    for field_name, field in model.model_fields.items():
        if field_name in skeleton or field_name in ("slug", "created_at"):
            continue
        skeleton[field_name] = (
            None
            if field.is_required()
            else field.get_default(call_default_factory=True)
        )
    skeleton["_schema"] = model.model_json_schema()
    return skeleton


@mcp.tool(
    name="nadir_describe_profile_entry",
    annotations=_OFFLINE_READ_ONLY,
)
def describe_profile_entry(kind: str) -> dict[str, Any]:
    """Return the JSON Schema of a profile entry kind.

    Use this to introspect required fields, types, and constraints before
    walking the user through a complex save (e.g. camera with read_noise_e,
    full_well_e, etc.).
    """
    if kind not in _PROFILE_SCHEMAS:
        raise ValueError(
            f"Unknown kind {kind!r}. Valid: location, telescope, camera, "
            f"eyepiece, filter, setup."
        )
    return _PROFILE_SCHEMAS[kind].model_json_schema()


# ---------------------------------------------------------------------------
# Profile — user/* resources
# ---------------------------------------------------------------------------


def _entries_payload(entries: Mapping[str, BaseModel]) -> str:
    """Build the JSON payload for a user/<entity> resource."""
    return json.dumps(
        {
            "schema_version": store.CURRENT_SCHEMA_VERSION,
            "entries": [e.model_dump(mode="json") for e in entries.values()],
        },
        indent=2,
    )


def _profile_payload() -> dict[str, Any]:
    profile = store.load_profile().model_dump(mode="json")
    entity_counts = {
        "locations": len(store.load_locations()),
        "telescopes": len(store.load_telescopes()),
        "cameras": len(store.load_cameras()),
        "eyepieces": len(store.load_eyepieces()),
        "filters": len(store.load_filters()),
        "setups": len(store.load_setups()),
    }
    defaults = (
        profile["default_location"],
        profile["default_imaging_setup"],
        profile["default_visual_setup"],
    )
    return {
        **profile,
        "is_empty": all(v is None for v in defaults)
        and all(count == 0 for count in entity_counts.values()),
        "entity_counts": entity_counts,
    }


@mcp.resource(
    "nadir://user/profile",
    name="User profile defaults",
    title="User profile defaults",
    description="The user's profile metadata (schema_version + default location/setups).",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_profile_resource() -> str:
    return json.dumps(_profile_payload(), indent=2)


@mcp.resource(
    "nadir://user/locations",
    name="User observing locations",
    title="User observing locations",
    description="List of the user's saved observing sites.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_locations_resource() -> str:
    return _entries_payload(store.load_locations())


@mcp.resource(
    "nadir://user/telescopes",
    name="User telescopes",
    title="User telescopes",
    description="List of the user's saved telescopes.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_telescopes_resource() -> str:
    return _entries_payload(store.load_telescopes())


@mcp.resource(
    "nadir://user/cameras",
    name="User cameras",
    title="User cameras",
    description="List of the user's saved cameras.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_cameras_resource() -> str:
    return _entries_payload(store.load_cameras())


@mcp.resource(
    "nadir://user/eyepieces",
    name="User eyepieces",
    title="User eyepieces",
    description="List of the user's saved eyepieces.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_eyepieces_resource() -> str:
    return _entries_payload(store.load_eyepieces())


@mcp.resource(
    "nadir://user/filters",
    name="User filters",
    title="User filters",
    description="List of the user's saved optical filters.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_filters_resource() -> str:
    return _entries_payload(store.load_filters())


@mcp.resource(
    "nadir://user/setups",
    name="User setups",
    title="User setups",
    description="List of the user's saved gear combinations.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_setups_resource() -> str:
    return _entries_payload(store.load_setups())


def _profile_usage_markdown() -> str:
    return dedent(
        """
        # How to use the Nadir user profile

        This document is for the AI assistant orchestrating Nadir. Read it once
        per session. Examples below are written in English; translate them to
        whatever language the user is using when speaking with them.

        ## On first session: detecting an empty profile

        Read `nadir://user/profile` at session start. If `is_empty` is true,
        the user is new. Use `entity_counts` when you only need to know
        whether a category already has entries; read the detailed
        `nadir://user/<entity>` resources only when you need the entries.

        Offer onboarding proactively in your first turn, but make it skippable:

        > "It looks like this is your first session with Nadir. Want me to
        >  register your usual observing site and gear now? Otherwise we can
        >  pick it up as we go — I'll ask whenever something comes up."

        ### If the user accepts → guided onboarding
        1. Ask where they usually observe → `nadir_register_missing(kind="location", hint=<reply>)`
           → confirm payload → `nadir_save_location`.
        2. Ask "astrophotography, visual, or both?".
        3. For each active mode: telescope → camera/eyepiece → setup.
        4. Set defaults with `nadir_set_default_*`.
        5. Summarise what was saved.

        ### If the user declines → opportunistic capture
        Answer their current question. Then, whenever profile-worthy facts
        appear in conversation, offer a single targeted follow-up. Rules of
        opportunistic capture:
        - One follow-up at a time. Never bundle.
        - After answering the user's actual request, not before.
        - Skip if the user already declined for this entity this session.
        - After two declines in a session, stop asking until next session.

        | User says… | Offer |
        |---|---|
        | "tonight from Teruel" | "Save Teruel as one of your sites?" |
        | "with my Newton 200/1000" | "Add this telescope to your profile?" |
        | "using the ASI533MM" | "Register this camera in your profile?" |
        | "I'd use the 21mm Ethos" | (same, eyepiece) |
        | "through my L-eXtreme" | "Save that filter to your profile?" |
        | "as I always do" (combo) | "Save this combination as a setup?" |

        ## Pattern: user mentions a known slug → just use it
        Resolve via the resource. Don't call `register_missing`.

        ## Pattern: user mentions an entity you don't recognise
        1. Don't invent slugs.
        2. Call `nadir_register_missing(kind=..., hint=<what the user said>)`.
        3. For `location`, the response is auto-filled via geocoding; for the
           others it's a skeleton — use WebSearch if needed to gather specs.
        4. If unsure about constraints or enum values, call
           `nadir_describe_profile_entry(kind=...)` before asking the user to
           confirm. Common values: telescope `optical_design` includes
           `refractor-apo`, `solar-ha`, `newton`; camera `sensor_type` uses
           `mono`, `osc`, `dslr`, `other`; filter `filter_type` includes
           `broadband`, `dual-band`, `narrowband`, `solar`, `other`.
        5. Show the filled payload in natural language. Ask "save it like this?".
        6. On confirm, call `nadir_save_<kind>(...)`. Use the returned slug onwards.

        ## Pattern: "like my setup but with X different"
        Don't create a new setup. Pass the saved setup as base + inline override:

            nadir_compose_frame(target=..., setup="newton-asi533", barlow=2.0, ...)

        If the user later wants to keep the combo, call `nadir_save_setup`
        explicitly.

        ## Pattern: user asks something without specifying location/setup
        - If `default_location` / `default_<mode>_setup` exists → use silently.
        - Otherwise ask once and offer to set as default with `nadir_set_default_*`.

        ## Pattern: delete something used by a setup
        The remove will fail listing dependent setups. Show the list to the
        user and ask whether to delete those setups too or modify them first.
        Orchestrate explicitly. Never cascade silently.
        """
    ).strip()


@mcp.resource(
    "nadir://docs/profile-usage",
    name="Profile usage guide",
    title="Profile usage guide",
    description="Assistant-facing guide for using the Nadir user profile.",
    mime_type="text/markdown",
    annotations={"audience": ["assistant"], "priority": 1.0},
)
def profile_usage_resource() -> str:
    return _profile_usage_markdown()


def main() -> None:
    """Entry point for the ``nadir-mcp`` console script."""
    mcp.run()


if __name__ == "__main__":
    main()


# Re-export to satisfy linters about apparently unused imports.
__all__ = [
    "FieldOfViewResult",
    "FrameGroupWithSvg",
    "FrameWithSvg",
    "ImageScaleResult",
    "PaginatedRankedTargets",
    "ResolvedTarget",
    "SamplingCheckResult",
    "SeasonName",
    "aliases_resource",
    "build_session_plan",
    "capabilities_resource",
    "compose_frame",
    "compose_frame_group",
    "describe_profile_entry",
    "eclipse_circumstances",
    "equipment_profile_resource",
    "featured_targets_resource",
    "field_of_view",
    "image_scale",
    "main",
    "mcp",
    "night_overview",
    "night_planning_playbook_resource",
    "plan_night_session",
    "profile_usage_resource",
    "rank_targets",
    "recommend_acquisition",
    "register_missing",
    "remove_camera",
    "remove_eyepiece",
    "remove_filter",
    "remove_location",
    "remove_setup",
    "remove_telescope",
    "resolve_place",
    "resolve_target",
    "sampling_check",
    "save_camera",
    "save_eyepiece",
    "save_filter",
    "save_location",
    "save_setup",
    "save_telescope",
    "session_preferences_resource",
    "session_request_resource",
    "set_default_imaging_setup",
    "set_default_location",
    "set_default_visual_setup",
    "sun_now",
    "target_observability",
    "user_cameras_resource",
    "user_eyepieces_resource",
    "user_filters_resource",
    "user_locations_resource",
    "user_profile_resource",
    "user_setups_resource",
    "user_telescopes_resource",
]
