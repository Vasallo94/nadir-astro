"""Deterministic acquisition recommendations for imaging targets."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from nadir.core.schemas import DeepSkyTarget, Equipment
from nadir.planner.filters import ResolvedFilter, resolve_filter_specs
from nadir.planner.schemas import AcquisitionRecommendation
from nadir.profile.schemas import FilterBand

_EMISSION_BANDS: frozenset[FilterBand] = frozenset({"ha", "hb", "oiii", "sii"})
_EMISSION_FILTER_TYPES = frozenset({"dual-band", "narrowband"})
_CLUSTER_SUBTYPES = frozenset({"globular_cluster", "open_cluster"})
_EMISSION_TARGET_SUBTYPES = frozenset(
    {"emission_nebula", "planetary_nebula", "supernova_remnant"}
)


def recommend_acquisition(
    *,
    target: DeepSkyTarget,
    equipment: Equipment,
    available_duration: timedelta,
    sky_bortle: int | None,
) -> AcquisitionRecommendation:
    """Recommend deterministic imaging settings for a target and setup."""
    filter_specs = resolve_filter_specs(equipment.filters)
    has_emission_filter = _has_emission_filter(filter_specs)
    exposure_seconds = _recommend_exposure_seconds(
        target=target,
        has_emission_filter=has_emission_filter,
        sky_bortle=sky_bortle,
    )
    available_seconds = available_duration.total_seconds()
    if available_seconds <= 0:
        raise ValueError("available_duration must be longer than zero seconds.")
    if available_seconds < exposure_seconds:
        raise ValueError(
            "available_duration must be at least as long as the recommended exposure."
        )
    frame_count = max(1, int(available_duration.total_seconds() // exposure_seconds))
    total_integration_minutes = round(frame_count * exposure_seconds / 60.0, 1)

    return AcquisitionRecommendation(
        exposure_seconds=exposure_seconds,
        frame_count=frame_count,
        total_integration_minutes=total_integration_minutes,
        dither_every_frames=3 if exposure_seconds <= 180 else 2,
        gain="Use camera unity gain or the lowest-noise preset.",
        offset="Use the camera/profile default offset.",
        cooling="Cool consistently, typically -10C to -15C when conditions allow.",
        filter_recommendation=_recommend_filter(target, has_emission_filter),
        autofocus="Autofocus at session start, after filter changes, and every 60-90 minutes.",
        notes=_recommend_notes(target, has_emission_filter),
        warnings=_recommend_warnings(target, has_emission_filter),
    )


def _has_emission_filter(filter_specs: Sequence[ResolvedFilter]) -> bool:
    return any(
        spec.filter_type in _EMISSION_FILTER_TYPES
        and bool(_EMISSION_BANDS.intersection(spec.bands))
        for spec in filter_specs
    )


def _recommend_exposure_seconds(
    *,
    target: DeepSkyTarget,
    has_emission_filter: bool,
    sky_bortle: int | None,
) -> int:
    if target.subtype in _CLUSTER_SUBTYPES:
        return 60
    if target.subtype == "planetary_nebula":
        return 180 if has_emission_filter else 120
    if target.subtype == "emission_nebula":
        return 300 if has_emission_filter else 180
    if target.subtype == "galaxy":
        return 90 if sky_bortle is not None and sky_bortle >= 6 else 120
    return 120


def _recommend_filter(target: DeepSkyTarget, has_emission_filter: bool) -> str:
    if target.subtype == "galaxy":
        return "Prefer broadband luminance or UV/IR cut; avoid emission-only filters."
    if target.subtype in _CLUSTER_SUBTYPES:
        return "Prefer broadband or UV/IR cut to preserve natural stellar color."
    if target.subtype in _EMISSION_TARGET_SUBTYPES and has_emission_filter:
        return "Use selected dual-band/narrowband filter."
    if target.subtype in _EMISSION_TARGET_SUBTYPES:
        return "A dual-band or narrowband emission filter can improve contrast."
    return "Use broadband or UV/IR cut unless the target benefits from a specialty filter."


def _recommend_notes(target: DeepSkyTarget, has_emission_filter: bool) -> list[str]:
    notes: list[str] = []
    if target.subtype == "galaxy":
        notes.append("Prioritize dark sky and total integration for broadband galaxy detail.")
    if target.subtype == "emission_nebula" and has_emission_filter:
        notes.append("Longer subs are useful when guiding and mount performance support them.")
    return notes


def _recommend_warnings(target: DeepSkyTarget, has_emission_filter: bool) -> list[str]:
    warnings: list[str] = []
    if target.magnitude_v is not None and target.magnitude_v < 6.5:
        warnings.append("Bright target: check histogram and star cores for saturation.")
    if target.subtype == "galaxy" and has_emission_filter:
        warnings.append(
            "Emission filters are not recommended for broadband galaxy continuum."
        )
    if target.subtype in _CLUSTER_SUBTYPES and has_emission_filter:
        warnings.append(
            "Emission filters reduce natural star color in clusters; prefer broadband."
        )
    return warnings
