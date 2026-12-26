"""Nadir MCP profile tools."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from nadir.core.horizon import HorizonProfile
from nadir.feeds import places as _places
from nadir.mcp.feed_errors import feed_errors
from nadir.mcp.registry import (
    _OFFLINE_READ_ONLY,
    _OFFLINE_WRITE_ADDITIVE,
    _OFFLINE_WRITE_DESTRUCTIVE,
    mcp,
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

# ---------------------------------------------------------------------------
# Profile — save_* tools
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


@mcp.tool(
    name="nadir_save_location",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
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
    horizon_profile: HorizonProfile | None = None,
) -> dict[str, Any]:
    """Save (or update) a Location in the user profile.

    When to use:
        Save confirmed coordinates locally. Geocoding is optional.
        Optional horizon_profile pairs [azimuth, altitude] in degrees are
        interpolated around the compass (north 0, east 90). They override
        horizon_obstruction_deg, the uniform fallback for all directions.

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
        horizon_profile=horizon_profile,
        timezone=timezone, notes=notes,
        created_at=_now(),
    )
    store.save_location(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_telescope",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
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
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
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
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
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
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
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
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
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
    """Draft an optional profile entry for the user to confirm before saving.

    When to use this:
        For public place names, location hints go to Nominatim and the returned
        coordinates go to Open-Meteo. Never send private nicknames for geocoding.
        If coordinates are already known, use them directly. Other kinds stay local.

    What you get back:
        - kind="location": a geocoded payload (latitude, longitude, elevation_m,
          name) ready to confirm with the user and pass to nadir_save_location.
        - other kinds: a skeleton with name=hint and JSON Schema metadata under
          ``_schema`` so the host knows what to ask the user.

    The ``_needs_confirmation: true`` field signals that the agent should ask
    the user to confirm before calling nadir_save_*.
    """
    if kind == "location":
        with feed_errors(place=True):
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
