"""Shorthand resolution for calculation tools.

Converts user-friendly shorthand (slugs, partial dicts, omitted args) into
fully-formed ``Location`` and ``Equipment`` objects from
``nadir.core.schemas``.

Resolution precedence for equipment (highest first):
    1. Inline component arguments (telescope, camera, eyepiece, barlow, ...).
    2. Expansion of ``setup`` slug.
    3. Mode-appropriate default setup from ``ProfileMeta``.

For location:
    1. ``location`` argument (dict or slug).
    2. The expanded setup's ``default_location`` if present.
    3. ``ProfileMeta.default_location``.
"""

from __future__ import annotations

from typing import Any, Literal

from nadir.core.schemas import Equipment, Location
from nadir.profile import store
from nadir.profile.schemas import (
    CameraEntry,
    EyepieceEntry,
    LocationEntry,
    SetupEntry,
    TelescopeEntry,
)


class NoDefaultSetupError(ValueError):
    """Tool needs equipment, nothing passed, no default configured for mode."""


class ConflictingArgumentsError(ValueError):
    """Inline components conflict with the expanded setup (e.g. camera on a visual setup)."""


def resolve_location_only(
    location: dict[str, Any] | str | None,
) -> Location:
    """Resolve just a location (slug | dict | default).  No Equipment.

    Use this in tools that take only a location (e.g. night_overview).
    """
    profile = store.load_profile()
    resolved = _resolve_location(location, profile)
    if resolved is None:
        raise store.ProfileEntryNotFound(
            "No location resolved. Pass location=<slug|dict> or set "
            "ProfileMeta.default_location via nadir_set_default_location."
        )
    return resolved


def resolve_observation_context(
    *,
    location: dict[str, Any] | str | None,
    setup: str | None,
    telescope: dict[str, Any] | str | None,
    camera: dict[str, Any] | str | None,
    eyepiece: dict[str, Any] | str | None,
    barlow: float | None,
    reducer: float | None,
    filters: list[str] | None,
    required_mode: Literal["visual", "imaging"] | None,
) -> tuple[Location, Equipment]:
    """Apply precedence rules and return validated Location + Equipment.

    Raises:
        ProfileEntryNotFound: a slug was referenced but is missing.
        NoDefaultSetupError: no equipment provided and no default for ``required_mode``.
        ConflictingArgumentsError: e.g. visual setup + camera override.
        BrokenReferenceError: the resolved setup references missing entries.
    """
    profile = store.load_profile()
    resolved_location = _resolve_location(location, profile)
    resolved_equipment = _resolve_equipment(
        setup=setup,
        telescope=telescope,
        camera=camera,
        eyepiece=eyepiece,
        barlow=barlow,
        reducer=reducer,
        filters=filters,
        required_mode=required_mode,
        profile=profile,
    )
    # Allow the setup's own default_location to override the global default
    # when caller didn't pass anything explicit.
    if location is None and resolved_location is None:
        setup_obj = _peek_setup(setup, required_mode, profile)
        if setup_obj is not None and setup_obj.default_location is not None:
            resolved_location = _location_from_slug(setup_obj.default_location)

    if resolved_location is None:
        raise store.ProfileEntryNotFound(
            "No location resolved. Pass location=<slug> or location=<dict>, "
            "set ProfileMeta.default_location, or call nadir_register_missing("
            "kind='location', hint=...) to register one."
        )
    return resolved_location, resolved_equipment


# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------


def _resolve_location(
    arg: dict[str, Any] | str | None,
    profile: object,
) -> Location | None:
    if isinstance(arg, dict):
        if "latitude" not in arg or "longitude" not in arg:
            raise ValueError(
                "Location dict requires at least 'latitude' and 'longitude'. "
                "To reference a saved location, pass its slug as a string."
            )
        return Location.model_validate(arg)
    if isinstance(arg, str):
        return _location_from_slug(arg)
    # arg is None — check ProfileMeta.default_location
    default = getattr(profile, "default_location", None)
    if isinstance(default, str):
        return _location_from_slug(default)
    return None


def _location_from_slug(slug: str) -> Location:
    locations = store.load_locations()
    if slug not in locations:
        raise store.ProfileEntryNotFound(
            f"Location '{slug}' is not in your profile. "
            f"Register it via nadir_save_location, or call "
            f"nadir_register_missing(kind='location', hint='{slug}') for an "
            f"auto-filled draft."
        )
    return _location_entry_to_core(locations[slug])


def _location_entry_to_core(entry: LocationEntry) -> Location:
    return Location(
        name=entry.name,
        latitude=entry.latitude,
        longitude=entry.longitude,
        elevation_m=entry.elevation_m,
        bortle=entry.bortle,
    )


# ---------------------------------------------------------------------------
# Equipment
# ---------------------------------------------------------------------------


def _resolve_equipment(
    *,
    setup: str | None,
    telescope: dict[str, Any] | str | None,
    camera: dict[str, Any] | str | None,
    eyepiece: dict[str, Any] | str | None,
    barlow: float | None,
    reducer: float | None,
    filters: list[str] | None,
    required_mode: Literal["visual", "imaging"] | None,
    profile: object,
) -> Equipment:
    # 1. Decide source: explicit setup, explicit components, or default.
    setup_obj = _resolve_setup_arg(setup, required_mode, profile)

    # If neither setup nor any component is provided, error.
    no_components = telescope is None and camera is None and eyepiece is None
    if setup_obj is None and no_components:
        raise NoDefaultSetupError(
            f"No equipment provided and no default_{required_mode}_setup is "
            f"configured. Pass setup=<slug> or components, or call "
            f"nadir_set_default_{required_mode}_setup."
        )

    # Validate setup is usable.
    if setup_obj is not None:
        broken = store.validate_setup_references(setup_obj)
        if broken:
            raise store.BrokenReferenceError(setup_obj.slug, broken)

    # Detect conflicts between a saved setup's mode and the inline override.
    if setup_obj is not None:
        if setup_obj.mode == "visual" and camera is not None:
            raise ConflictingArgumentsError(
                f"Setup '{setup_obj.slug}' is visual but a camera was passed "
                f"as override. Pick a setup whose mode matches your intent, "
                f"or pass components instead of setup."
            )
        if setup_obj.mode == "imaging" and eyepiece is not None:
            raise ConflictingArgumentsError(
                f"Setup '{setup_obj.slug}' is imaging but an eyepiece was "
                f"passed as override."
            )

    # Build the final dict by layering: setup (low) → components (high).
    final: dict[str, Any] = _setup_to_equipment_dict(setup_obj) if setup_obj else {}
    if telescope is not None:
        final.update(_telescope_overrides(telescope))
    if camera is not None:
        final.update(_camera_overrides(camera))
    if eyepiece is not None:
        final.update(_eyepiece_overrides(eyepiece, focal_length_mm=final.get("focal_length_mm")))
    if barlow is not None:
        final["barlow"] = barlow
    if reducer is not None:
        # Reducer is multiplicative on focal length downstream — mirror barlow's pattern.
        final["barlow"] = final.get("barlow", 1.0) * reducer
    if filters is not None:
        final["filters"] = filters

    # Sanity: telescope info is mandatory for any Equipment.
    if "focal_length_mm" not in final or "aperture_mm" not in final:
        raise NoDefaultSetupError(
            "Equipment lacks telescope information. Pass telescope=<slug|dict> "
            "or setup=<slug>."
        )

    return Equipment.model_validate(final)


def _resolve_setup_arg(
    setup_slug: str | None,
    required_mode: Literal["visual", "imaging"] | None,
    profile: object,
) -> SetupEntry | None:
    if setup_slug is not None:
        setups = store.load_setups()
        if setup_slug not in setups:
            raise store.ProfileEntryNotFound(
                f"Setup '{setup_slug}' is not in your profile. "
                f"Available: {sorted(setups.keys())}"
            )
        return setups[setup_slug]
    # No explicit setup — pick the default for the required_mode if any.
    if required_mode == "imaging":
        default = getattr(profile, "default_imaging_setup", None)
    elif required_mode == "visual":
        default = getattr(profile, "default_visual_setup", None)
    else:
        default = None
    if isinstance(default, str):
        setups = store.load_setups()
        if default in setups:
            return setups[default]
    return None


def _peek_setup(
    setup_slug: str | None,
    required_mode: Literal["visual", "imaging"] | None,
    profile: object,
) -> SetupEntry | None:
    """Like _resolve_setup_arg but never raises — used for location lookup."""
    try:
        return _resolve_setup_arg(setup_slug, required_mode, profile)
    except store.ProfileEntryNotFound:
        return None


def _setup_to_equipment_dict(setup: SetupEntry) -> dict[str, Any]:
    """Expand a SetupEntry into an Equipment-ready dict."""
    telescopes = store.load_telescopes()
    cameras = store.load_cameras()
    eyepieces = store.load_eyepieces()
    out: dict[str, Any] = {}
    t: TelescopeEntry = telescopes[setup.telescope]
    out["telescope"] = t.name
    out["focal_length_mm"] = t.focal_mm
    out["aperture_mm"] = t.aperture_mm
    if setup.camera is not None:
        c: CameraEntry = cameras[setup.camera]
        out["camera"] = c.name
        out["pixel_um"] = c.pixel_um
        out["sensor_width_mm"] = c.sensor_width_mm
        out["sensor_height_mm"] = c.sensor_height_mm
    elif setup.eyepiece is not None:
        e: EyepieceEntry = eyepieces[setup.eyepiece]
        # Visual: derive a "sensor" pretend-area from eyepiece AFOV for
        # framing math.  pixel_um is a placeholder (sampling_check is irrelevant
        # in visual).  Downstream tools that need pixel_um for imaging will
        # not be called with a visual setup.
        out["camera"] = e.name
        out["pixel_um"] = 1.0
        # AFOV (deg) * focal_mm / 57.2958 -> "sensor diagonal" in mm.
        # Split equally to width/height for a square virtual sensor.
        diagonal = e.afov_deg * t.focal_mm / 57.2958
        side = diagonal / (2 ** 0.5)
        out["sensor_width_mm"] = side
        out["sensor_height_mm"] = side
    out["barlow"] = setup.barlow
    if setup.reducer is not None:
        out["barlow"] = out["barlow"] * setup.reducer
    out["filters"] = list(setup.filters)
    return out


def _telescope_overrides(arg: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(arg, str):
        telescopes = store.load_telescopes()
        if arg not in telescopes:
            raise store.ProfileEntryNotFound(
                f"Telescope '{arg}' is not in your profile."
            )
        t: TelescopeEntry = telescopes[arg]
        return {
            "telescope": t.name,
            "focal_length_mm": t.focal_mm,
            "aperture_mm": t.aperture_mm,
        }
    # Inline dict
    return {
        "telescope": arg.get("name", "ad-hoc telescope"),
        "focal_length_mm": arg["focal_mm"] if "focal_mm" in arg else arg["focal_length_mm"],
        "aperture_mm": arg["aperture_mm"],
    }


def _camera_overrides(arg: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(arg, str):
        cameras = store.load_cameras()
        if arg not in cameras:
            raise store.ProfileEntryNotFound(
                f"Camera '{arg}' is not in your profile."
            )
        c: CameraEntry = cameras[arg]
        return {
            "camera": c.name,
            "pixel_um": c.pixel_um,
            "sensor_width_mm": c.sensor_width_mm,
            "sensor_height_mm": c.sensor_height_mm,
        }
    return {
        "camera": arg.get("name", "ad-hoc camera"),
        "pixel_um": arg["pixel_um"],
        "sensor_width_mm": arg["sensor_width_mm"],
        "sensor_height_mm": arg["sensor_height_mm"],
    }


def _eyepiece_overrides(
    arg: dict[str, Any] | str,
    focal_length_mm: float | None,
) -> dict[str, Any]:
    """Convert an eyepiece to virtual-sensor Equipment fields.

    When overriding a setup's eyepiece inline (rare), we need the telescope's
    focal length to derive sensor dimensions from AFOV.  If ``focal_length_mm``
    is not yet known (e.g. no telescope in the chain), we store placeholder
    values — downstream will fail loudly if pixel-level accuracy is needed.
    """
    if isinstance(arg, str):
        eyepieces = store.load_eyepieces()
        if arg not in eyepieces:
            raise store.ProfileEntryNotFound(
                f"Eyepiece '{arg}' is not in your profile."
            )
        e: EyepieceEntry = eyepieces[arg]
        afov_deg = e.afov_deg
        name = e.name
    else:
        afov_deg = float(arg["afov_deg"])
        name = arg.get("name", "ad-hoc eyepiece")

    focal = focal_length_mm if focal_length_mm is not None else 0.0
    diagonal = afov_deg * focal / 57.2958
    side = diagonal / (2 ** 0.5) if diagonal > 0 else 1.0
    return {
        "camera": name,
        "pixel_um": 1.0,
        "sensor_width_mm": side,
        "sensor_height_mm": side,
    }
