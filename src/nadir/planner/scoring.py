"""Scoring and ranking logic for curated night-planning targets."""

from __future__ import annotations

from nadir.core.schemas import Equipment, Location
from nadir.planner.catalog import catalog_targets_for_preferences
from nadir.planner.overview import ObservationGrid, compute_target_visibility
from nadir.planner.schemas import (
    CatalogTarget,
    NightOverview,
    RankedTarget,
    RankedTargetsResponse,
    SessionPreferences,
    TargetVisibility,
    TimeWindow,
)


def rank_targets(
    location: Location,
    window: TimeWindow,
    equipment: Equipment,
    preferences: SessionPreferences,
    overview: NightOverview,
    grid: ObservationGrid,
) -> RankedTargetsResponse:
    """Rank curated targets for a specific night, place, and setup."""
    ranked: list[RankedTarget] = []
    for target in catalog_targets_for_preferences(preferences):
        visibility = compute_target_visibility(
            target,
            location,
            window,
            equipment,
            preferences,
            grid,
        )
        score = _score_target(target, visibility, equipment, preferences, overview)
        reasons = _build_reasons(target, visibility, preferences)
        warnings = _build_warnings(target, visibility, equipment, preferences, overview)
        ranked.append(
            RankedTarget(
                target=target,
                score=round(score, 1),
                best_time=visibility.best_time,
                recommended_start=visibility.recommended_start,
                recommended_end=visibility.recommended_end,
                max_altitude_deg=visibility.max_altitude_deg,
                observable_minutes=visibility.observable_minutes,
                moon_separation_deg=visibility.moon_separation_deg,
                framing_fit_score=visibility.framing_fit_score,
                framing_label=visibility.framing_label,
                reasons=reasons,
                warnings=warnings,
            )
        )

    ranked.sort(key=lambda item: (-item.score, item.best_time))
    return RankedTargetsResponse(
        location=location,
        window=window,
        overview=overview,
        targets=ranked,
    )


def _score_target(
    target: CatalogTarget,
    visibility: TargetVisibility,
    equipment: Equipment,
    preferences: SessionPreferences,
    overview: NightOverview,
) -> float:
    altitude_score = _scale(
        visibility.max_altitude_deg,
        low=preferences.min_altitude_deg,
        high=80.0,
        points=35.0,
    )
    duration_score = _scale(
        float(visibility.observable_minutes),
        low=0.0,
        high=min(240.0, overview.dark_minutes or 1.0),
        points=25.0,
    )
    moon_penalty = target.moonlight_sensitivity * _moon_penalty(
        visibility.moon_separation_deg,
        overview.moon_illumination_fraction,
        overview.moon_peak_altitude_deg,
    )
    mode_bonus = 8.0 if preferences.mode in target.best_for_modes else -12.0
    aperture_bonus = 0.0
    if preferences.mode == "visual" and equipment.aperture_mm < target.recommended_min_aperture_mm:
        aperture_bonus = -10.0
    fit_bonus = 0.0
    if preferences.mode == "imaging":
        fit_bonus = visibility.framing_fit_score * 15.0 - 5.0
    filter_bonus = _filter_bonus(target, equipment, preferences.mode)
    weather_multiplier = {
        "excellent": 1.0,
        "good": 0.92,
        "fair": 0.8,
        "poor": 0.6,
    }[overview.weather_summary.quality]

    raw_score = (
        altitude_score
        + duration_score
        + mode_bonus
        + aperture_bonus
        + fit_bonus
        + filter_bonus
        - moon_penalty
    )
    return max(0.0, min(100.0, raw_score * weather_multiplier))


def _filter_bonus(
    target: CatalogTarget, equipment: Equipment, mode: str
) -> float:
    if mode != "imaging":
        return 0.0
    filters = [value.lower() for value in equipment.filters]
    has_narrow = any(
        token in item
        for item in filters
        for token in ("narrow", "dual", "ha", "oiii", "sii")
    )
    if has_narrow and target.target_class == "emission_nebula":
        return 6.0
    if has_narrow and target.target_class == "galaxy":
        return -2.0
    return 0.0


def _moon_penalty(
    separation_deg: float,
    moon_fraction: float,
    moon_peak_altitude_deg: float,
) -> float:
    if moon_peak_altitude_deg <= 0:
        return 0.0
    if separation_deg >= 120.0:
        return moon_fraction * 2.0
    if separation_deg >= 75.0:
        return moon_fraction * 8.0
    if separation_deg >= 45.0:
        return moon_fraction * 16.0
    return moon_fraction * 24.0


def _scale(value: float, *, low: float, high: float, points: float) -> float:
    if high <= low:
        return 0.0
    normalized = (value - low) / (high - low)
    return max(0.0, min(points, normalized * points))


def _build_reasons(
    target: CatalogTarget,
    visibility: TargetVisibility,
    preferences: SessionPreferences,
) -> list[str]:
    reasons = [
        f"Culminates around {visibility.best_time.isoformat()} at "
        f"{visibility.max_altitude_deg:.1f}°.",
    ]
    if visibility.observable_minutes > 0:
        reasons.append(
            f"Offers about {visibility.observable_minutes} dark-sky minutes above "
            f"{preferences.min_altitude_deg:.0f}°."
        )
    if preferences.mode == "imaging":
        reasons.append(
            f"Framing fit is {visibility.framing_label.replace('_', ' ')} for the current setup."
        )
    reasons.append(
        f"Moon separation near peak altitude is {visibility.moon_separation_deg:.0f}°."
    )
    return reasons


def _build_warnings(
    target: CatalogTarget,
    visibility: TargetVisibility,
    equipment: Equipment,
    preferences: SessionPreferences,
    overview: NightOverview,
) -> list[str]:
    warnings: list[str] = []
    if visibility.observable_minutes == 0:
        warnings.append("Never clears the altitude and darkness thresholds in this window.")
    if preferences.mode == "imaging" and visibility.framing_label in {"too_wide", "too_tight"}:
        warnings.append("Current focal length is a weak framing match for this target.")
    if overview.moon_illumination_fraction > 0.65 and visibility.moon_separation_deg < 60.0:
        warnings.append("Bright Moon nearby may wash out contrast.")
    if (
        preferences.mode == "visual"
        and equipment.aperture_mm < target.recommended_min_aperture_mm
    ):
        warnings.append("Visual aperture may be on the small side for this target.")
    return warnings
