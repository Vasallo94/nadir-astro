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

from pydantic import ValidationError

from nadir.core.imaging import equivalent_field_stop_mm
from nadir.core.schemas import Equipment, InlineLocation, Location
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


class MissingDetectorError(NoDefaultSetupError):
    """A telescope alone cannot determine a field of view."""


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
    setup_obj = _resolve_setup_arg(setup, required_mode, profile)
    if location is None and setup_obj is not None:
        location = setup_obj.default_location
    resolved_location = _resolve_location(location, profile)
    resolved_equipment = _resolve_equipment(
        setup_obj=setup_obj,
        telescope=telescope,
        camera=camera,
        eyepiece=eyepiece,
        barlow=barlow,
        reducer=reducer,
        filters=filters,
        required_mode=required_mode,
    )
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
        try:
            return InlineLocation.model_validate(arg)
        except ValidationError as exc:
            fields = ", ".join(str(error["loc"][0]) for error in exc.errors())
            if "horizon_profile" in fields:
                raise ValueError(
                    "INVALID_LOCATION: Supply horizon_profile as at least two "
                    "[azimuth, altitude] pairs. Use unique azimuths from 0 to <360 "
                    "(north is 0) and altitudes from 0 to 90 degrees."
                ) from None
            if "horizon_obstruction_deg" in fields:
                raise ValueError(
                    "INVALID_LOCATION: horizon_obstruction_deg must be between 0 and 90."
                ) from None
            raise ValueError(
                f"INVALID_LOCATION: Check {fields}. Supply latitude (-90 to 90), "
                "longitude (-180 to 180), or a saved location slug."
            ) from None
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
            "LOCATION_NOT_SAVED: Pass a saved slug or name, latitude and longitude. "
            "For public place names only, use nadir_register_missing(kind='location', hint=...)."
        )
    return _location_entry_to_core(locations[slug])


def _location_entry_to_core(entry: LocationEntry) -> Location:
    return Location(
        name=entry.name,
        latitude=entry.latitude,
        longitude=entry.longitude,
        elevation_m=entry.elevation_m,
        bortle=entry.bortle,
        horizon_obstruction_deg=entry.horizon_obstruction_deg,
        horizon_profile=entry.horizon_profile,
    )


# ---------------------------------------------------------------------------
# Equipment
# ---------------------------------------------------------------------------


def _resolve_equipment(
    *,
    setup_obj: SetupEntry | None,
    telescope: dict[str, Any] | str | None,
    camera: dict[str, Any] | str | None,
    eyepiece: dict[str, Any] | str | None,
    barlow: float | None,
    reducer: float | None,
    filters: list[str] | None,
    required_mode: Literal["visual", "imaging"] | None,
) -> Equipment:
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

    if camera is not None and eyepiece is not None:
        raise ConflictingArgumentsError("Pass either a camera or an eyepiece, not both.")
    if required_mode == "visual" and camera is not None:
        raise ConflictingArgumentsError("Pass an eyepiece for visual mode, or select imaging.")
    if required_mode == "imaging" and eyepiece is not None:
        raise ConflictingArgumentsError("Pass a camera for imaging mode, or select visual.")
    if setup_obj and required_mode and setup_obj.mode != required_mode:
        raise ConflictingArgumentsError(
            f"Setup '{setup_obj.slug}' is {setup_obj.mode}. Select a {required_mode} setup."
        )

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

    if eyepiece is None and setup_obj is not None and setup_obj.mode == "visual":
        eyepiece = setup_obj.eyepiece
    if eyepiece is not None:
        effective_focal = float(final["focal_length_mm"]) * final.get("barlow", 1.0)
        final.update(_eyepiece_overrides(eyepiece, effective_focal))
    if "camera" not in final:
        eyepiece_hint = "telescope and eyepiece (focal_mm, afov_deg)"
        camera_hint = "telescope and camera (pixel_um, sensor_width_mm, sensor_height_mm)"
        hint = {
            "visual": eyepiece_hint, "imaging": camera_hint,
            None: f"{eyepiece_hint} or {camera_hint}",
        }[required_mode]
        raise MissingDetectorError(f"Include {hint} in the same call.")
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


def _setup_to_equipment_dict(setup: SetupEntry) -> dict[str, Any]:
    """Expand a SetupEntry into an Equipment-ready dict."""
    telescopes = store.load_telescopes()
    cameras = store.load_cameras()
    out: dict[str, Any] = {}
    t: TelescopeEntry = telescopes[setup.telescope]
    out["telescope"] = t.name
    out["focal_length_mm"] = t.focal_mm
    out["aperture_mm"] = t.aperture_mm
    if setup.mode == "imaging" and setup.camera is not None:
        c: CameraEntry = cameras[setup.camera]
        out["camera"] = c.name
        out["pixel_um"] = c.pixel_um
        out["sensor_width_mm"] = c.sensor_width_mm
        out["sensor_height_mm"] = c.sensor_height_mm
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
    if "aperture_mm" not in arg or not ("focal_mm" in arg or "focal_length_mm" in arg):
        raise ValueError("INVALID_TELESCOPE: Supply aperture_mm and focal_mm or focal_length_mm.")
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
    if not {"pixel_um", "sensor_width_mm", "sensor_height_mm"} <= arg.keys():
        raise ValueError("INVALID_CAMERA: Supply pixel_um, sensor_width_mm and sensor_height_mm.")
    return {
        "camera": arg.get("name", "ad-hoc camera"),
        "pixel_um": arg["pixel_um"],
        "sensor_width_mm": arg["sensor_width_mm"],
        "sensor_height_mm": arg["sensor_height_mm"],
    }


def _eyepiece_overrides(
    arg: dict[str, Any] | str, effective_focal_mm: float
) -> dict[str, Any]:
    """Use the circular field diameter on both axes for the planner's fit check."""
    if isinstance(arg, str):
        eyepieces = store.load_eyepieces()
        if arg not in eyepieces:
            raise store.ProfileEntryNotFound(f"Eyepiece '{arg}' is not in your profile.")
        entry: EyepieceEntry = eyepieces[arg]
        name, focal_mm, afov_deg = entry.name, entry.focal_mm, entry.afov_deg
    else:
        if "focal_mm" not in arg or "afov_deg" not in arg:
            raise ValueError("An inline eyepiece requires focal_mm and afov_deg.")
        name = arg.get("name", "ad-hoc eyepiece")
        focal_mm, afov_deg = float(arg["focal_mm"]), float(arg["afov_deg"])
        if not 0 < afov_deg <= 120:
            raise ValueError("afov_deg must be greater than 0 and at most 120.")
    diameter = equivalent_field_stop_mm(effective_focal_mm, focal_mm, afov_deg)
    return {
        "camera": name,
        "eyepiece_focal_mm": focal_mm,
        "pixel_um": 1.0,  # Unused by visual planning.
        "sensor_width_mm": diameter,
        "sensor_height_mm": diameter,
    }
