"""Nadir MCP resources."""

from __future__ import annotations

import json
from textwrap import dedent
from typing import Any

from nadir.core.targets.catalog import (
    target_from_opennc,
)
from nadir.data.aliases import load_aliases
from nadir.data.featured import SeasonName, featured_for_season
from nadir.mcp.registry import (
    mcp,
)

# ---------------------------------------------------------------------------
# Capability + workflow markdown blobs
# ---------------------------------------------------------------------------


def _capabilities_markdown() -> str:
    return dedent(
        """
        # Nadir MCP capabilities

        Nadir provides local astronomy calculations and optional live feeds.
        Check openWorldHint before using a tool with private site information.

        ## Data sent to providers

        - nadir_resolve_place and nadir_register_missing(kind="location") send the
          place text to Nominatim and returned coordinates to Open-Meteo for elevation.
          Keep private aliases local. Supply a site object directly when known.
        - nadir_get_night_overview, nadir_rank_targets and nadir_build_session_plan
          send unrounded latitude, longitude and UTC dates to Open-Meteo.
        - nadir_get_sun_now queries NOAA SWPC without site data.
        - Profile saves and removals are local. nadir_target_observability,
          framing and eclipse calculations work offline with a site or saved slug.
        - nadir_calibration_gaps reads local FITS headers in user-selected
          directories. The client receives capture settings and aggregate counts.

        ## Recovery

        - PLACE_NOT_FOUND means the public place query returned no matches.
          Try the town and country, or supply name, latitude and longitude.
        - FEED_RATE_LIMITED, FEED_UNAVAILABLE and FEED_INVALID_DATA indicate a
          provider issue. Avoid immediate retries. Missing forecasts still allow
          astronomy-only plans with unknown weather quality.
        - If a save response is lost, check the profile before retrying.
          Auto-generated slugs can create duplicates. Confirm before overwriting.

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

        For single DSOs, rotation_fit tests the full centered catalog ellipse
        without padding. A relative angle is not a sky PA. Quote the sensor
        width PA only when the catalog provides an orientation.

        Calibration (local, read-only):

        - ``nadir_calibration_gaps`` takes lights_dir and one or more pairs
          (darks_dir, darks_per_set), (flats_dir, flats_per_set), (bias_dir,
          bias_per_set). Use separate absolute paths selected by the user.
          Report exclusions and needs_review before missing counts per setup.
          Flats require FILTER and manual verification of the optical train.
          Bias is shared across filters and light exposures. Never infer a
          total duration from dark_capture_seconds when capture_seconds is null.

        Eclipses:

        - ``nadir_eclipse_circumstances(date, [sites])`` — geometric contacts,
          observability at maximum, and candidate-site ranking. Verify path-edge
          calls against an authoritative Besselian-elements source and check the
          real horizon manually.

        Night planning (accept shorthand):

        - ``nadir_get_night_overview(start, end, [location], [include_hourly])``
        - ``nadir_rank_targets(start, end, [location], [setup|components], [offset], [prefs])``
        - ``nadir_build_session_plan(start, end, [location], [setup|components], [preferences])``
        - ``nadir_target_observability(target, start, end, [location], [include_curve])``

        For setup decisions, use weather_summary.clear_windows in the overview.
        These are UTC stretches of astronomical darkness with forecast cloud
        cover below 30%. Compare longest_clear_minutes with the exposure plan.
        Missing hours break a stretch and leave the night unrated. A low cloud
        forecast does not predict seeing, transparency or dew.

        Check dew_risk_windows for a temperature minus dew point of 2 C
        or less. Missing dew point data leave the risk unresolved unless a
        known interval already triggers a warning. Use include_hourly=true
        for clipped hourly conditions. Check wind_250hpa_coverage before
        quoting the upper wind peak. Never pass wind speed as seeing.
        nadir_check_sampling requires a separate seeing assumption in arcseconds.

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
        "(spring, summer, autumn, winter). Seasons are northern: "
        "south of the equator use the opposite one."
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
