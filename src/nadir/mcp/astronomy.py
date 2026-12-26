"""Nadir MCP astronomy."""

from __future__ import annotations

from typing import Any

from pydantic import AwareDatetime

from nadir.core.ephemeris.positions import compute_group_position, compute_target_position
from nadir.core.framing.compose import compose_frame as compose_frame_compose
from nadir.core.framing.compose import compose_group_frame
from nadir.core.framing.svg import render_svg
from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.core.schemas import DeepSkyTarget, Location, SolarTarget, TargetGroup
from nadir.core.solar.schemas import SolarStatus
from nadir.core.targets.catalog import (
    resolve_target as _resolve_target_core,
)
from nadir.core.targets.catalog import (
    target_from_opennc,
)
from nadir.data.aliases import lookup_alias
from nadir.feeds import places as _places
from nadir.feeds.noaa_swpc import fetch_solar_status
from nadir.mcp.contracts import (
    CameraInput,
    FieldOfViewResult,
    FrameGroupWithSvg,
    FrameWithSvg,
    ImageScaleResult,
    ResolvedTarget,
    SamplingCheckResult,
    SamplingRegime,
    SiteInput,
    TelescopeInput,
)
from nadir.mcp.feed_errors import feed_errors
from nadir.mcp.registry import (
    _OFFLINE_READ_ONLY,
    _ONLINE_READ_ONLY,
    mcp,
)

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
        expected_seeing_arcsec: Assumed atmospheric FWHM in arcseconds.
            Do not substitute wind speed or a raw stellar FWHM in pixels.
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
        "expected_seeing_arcsec": expected_seeing_arcsec,
        "seeing_fwhm_px": expected_seeing_arcsec / scale,
        "well_sampled_seeing_range_arcsec": list(result.well_sampled_seeing_range_arcsec),
        "verdict": result.verdict,
        "regime": regime,
        "assumption": f"{assumption} Seeing FWHM spans {expected_seeing_arcsec / scale:.2f} px.",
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
    """Current solar activity from NOAA SWPC: sunspot regions, flares and Kp.

    Tells whether there are sunspots worth looking for today. It is not a
    weather forecast. Observing the Sun requires a certified solar filter.

    Returns:
        A dict with ``captured_at`` (ISO UTC), ``active_regions`` (list
        filtered to the most recent reporting day), ``latest_xray_flux``,
        ``peak_xray_flux_6h`` (both GOES long-channel, classified A/B/C/M/X),
        and ``latest_kp`` (planetary K-index).
    """
    with feed_errors():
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
    warning. For PLACE_NOT_FOUND, try a public town and country.
    Use known coordinates directly instead of geocoding private aliases.

    Args:
        query: Place name, e.g. "Mahón" or "Mahón, España".

    Returns:
        Dict with keys: name, latitude, longitude, elevation_m, bortle.
    """
    with feed_errors(place=True):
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
    location: SiteInput | None = None,
    setup: str | None = None,
    telescope: TelescopeInput | None = None,
    camera: CameraInput | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Show how the Sun or a deep-sky object fits in a camera's frame, with optional SVG.

    Needs a camera. For an eyepiece use ``nadir_target_observability``. For
    folk-name groups (e.g. "Leo Triplet") use ``nadir_compose_frame_group``.
    For the Sun, remind the user to use a dedicated solar telescope or a
    certified solar filter over the front.
    The default seeing of 2 arcsec is an assumption. No forecast is requested.

    Equipment shorthand:
        - ``setup=<slug>`` expands a saved combination from your profile.
        - ``telescope`` / ``camera`` / ``barlow`` / ``reducer`` / ``filters``
          override individual components inline.
        - Omitting both falls back to ``default_imaging_setup``.

    Location shorthand:
        - ``location`` may be a dict, a slug, or omitted (uses ``default_location``).

    Returns:
        FrameDescription fields plus optional 'svg' overlay. equipment.barlow
        is the combined focal multiplier, including reducers. target_fits_in_frame
        requires the diameter to occupy less than 90% of the shorter side.
        For a centered DSO use rotation_fit.fits for the full catalog ellipse
        at the best angle without margin. angle_to_width_deg is relative to
        the major axis. Only quote a sky PA if sensor_width_pa_deg is known.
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
    payload["assumed_seeing_arcsec"] = seeing_arcsec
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
    location: SiteInput | None = None,
    setup: str | None = None,
    telescope: TelescopeInput | None = None,
    camera: CameraInput | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a group framing description (multi-object folk groups).

    Equipment + location shorthand identical to ``nadir_compose_frame``.
    The default seeing of 2 arcsec is an assumption. No forecast is requested.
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
    payload["assumed_seeing_arcsec"] = seeing_arcsec
    if include_svg:
        payload["svg"] = render_svg(desc)
    return payload
