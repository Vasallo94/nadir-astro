"""Scoring and ranking logic for OpenNGC-sourced night-planning targets."""

from __future__ import annotations

from nadir.core.schemas import DeepSkyTarget, Equipment, Location
from nadir.core.scoring.physical import derive_metrics
from nadir.core.scoring.schemas import DerivedTargetMetrics
from nadir.planner.catalog import _candidates_for_session_style
from nadir.planner.filters import (
    ResolvedFilter,
    filter_score_adjustment_for_specs,
    resolve_filter_specs,
)
from nadir.planner.overview import ObservationGrid, iter_target_visibilities
from nadir.planner.schemas import (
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
    """Rank OpenNGC targets for a specific night, place, and setup."""
    if overview.dark_minutes == 0:
        return RankedTargetsResponse(
            location=location, window=window, overview=overview, targets=[]
        )
    ranked: list[RankedTarget] = []
    excluded = 0
    filter_specs = (
        resolve_filter_specs(equipment.filters) if preferences.mode == "imaging" else ()
    )
    candidates = _candidates_for_session_style(preferences, location, equipment, window)
    for visibility in iter_target_visibilities(candidates, equipment, preferences, grid):
        if visibility.observable_minutes == 0:
            excluded += 1
            continue
        target = visibility.target
        metrics = derive_metrics(target)
        score = _score_target(
            target, metrics, visibility, equipment, preferences, overview, filter_specs
        )
        reasons = _build_reasons(
            target, metrics, visibility, preferences, filter_specs,
        )
        warnings = _build_warnings(
            target,
            metrics,
            visibility,
            equipment,
            preferences,
            overview,
            filter_specs,
        )
        ranked.append(
            RankedTarget(
                target=target,
                derived_metrics=metrics,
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

    ranked.sort(key=lambda item: (
        -item.score, -item.observable_minutes, -item.max_altitude_deg, item.best_time,
        item.target.name,
    ))
    return RankedTargetsResponse(
        location=location,
        window=window,
        overview=overview,
        targets=ranked,
        excluded_unobservable=excluded,
    )


def _peak_minutes(visibility: TargetVisibility) -> int:
    """Whole minutes in the actual recommended interval around the usable peak."""
    if visibility.recommended_start is None or visibility.recommended_end is None:
        return visibility.observable_minutes
    span = visibility.recommended_end - visibility.recommended_start
    return min(visibility.observable_minutes, max(0, int(span.total_seconds() / 60)))


def _score_target(
    target: DeepSkyTarget,
    metrics: DerivedTargetMetrics,
    visibility: TargetVisibility,
    equipment: Equipment,
    preferences: SessionPreferences,
    overview: NightOverview,
    filter_specs: tuple[ResolvedFilter, ...],
) -> float:
    # After 80 degrees or four hours, reward further gains at one fifth the rate.
    altitude_score = _diminishing_score(
        visibility.max_altitude_deg, preferences.min_altitude_deg, 80.0, 90.0, 35.0
    )
    duration_score = _diminishing_score(
        visibility.observable_minutes, 0.0, 240.0, overview.dark_minutes, 25.0
    )
    if preferences.mode == "imaging":
        # A long uninterrupted block can accommodate more consecutive exposures.
        continuous = _diminishing_score(
            _peak_minutes(visibility), 0.0, 240.0, overview.dark_minutes, 25.0
        )
        duration_score = 0.4 * duration_score + 0.6 * continuous
    # Preference weights are a ranking heuristic, not a sky brightness model.
    tolerance = {"low": 1.5, "medium": 1.0, "high": 0.5}[preferences.moon_tolerance]
    moon_penalty = tolerance * metrics.moonlight_sensitivity * _moon_penalty(
        visibility.moon_separation_deg,
        overview.moon_illumination_fraction,
        visibility.moon_altitude_at_best_deg,
    )
    mode_bonus = 8.0 if preferences.mode in metrics.best_for_modes else -12.0
    aperture_bonus = 0.0
    if preferences.mode == "visual" and equipment.aperture_mm < metrics.recommended_min_aperture_mm:
        aperture_bonus = -10.0
    fit_bonus = 0.0
    if preferences.mode == "imaging":
        # A poor fit must outweigh altitude: a tiny object overhead is still tiny.
        # Without a catalog size nothing supports the framing, so assume a poor fit.
        fit = 0.25 if visibility.framing_label == "unknown" else visibility.framing_fit_score
        fit_bonus = fit * 45.0 - 35.0
    elif equipment.eyepiece_focal_mm is not None and visibility.framing_label == "too_tight":
        fit_bonus = -10.0 * (1.0 - visibility.framing_fit_score)
    filter_adjustment = 0.0
    if preferences.mode == "imaging":
        filter_adjustment = filter_score_adjustment_for_specs(target, filter_specs)[0]
    weather_multiplier = {
        "unknown": 1.0,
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
        + filter_adjustment
        - moon_penalty
    )
    return max(0.0, min(100.0, raw_score * weather_multiplier))


def _moon_penalty(
    separation_deg: float,
    moon_fraction: float,
    moon_altitude_deg: float,
) -> float:
    if moon_altitude_deg <= 0:
        return 0.0
    if separation_deg >= 120.0:
        return moon_fraction * 2.0
    if separation_deg >= 75.0:
        return moon_fraction * 8.0
    if separation_deg >= 45.0:
        return moon_fraction * 16.0
    return moon_fraction * 24.0


def _diminishing_score(
    value: float, low: float, knee: float, high: float, points: float
) -> float:
    """Normalize a two-slope reward over the attainable range."""
    if high <= low:
        return 0.0
    pivot = max(low, min(knee, high))

    def weight(x: float) -> float:
        return min(x, pivot) - low + 0.2 * max(0.0, x - pivot)

    return points * weight(max(low, min(value, high))) / weight(high)


def _build_reasons(
    target: DeepSkyTarget,
    metrics: DerivedTargetMetrics,
    visibility: TargetVisibility,
    preferences: SessionPreferences,
    filter_specs: tuple[ResolvedFilter, ...],
) -> list[str]:
    reasons = [
        f"Highest usable point around {visibility.best_time.isoformat()} at "
        f"{visibility.max_altitude_deg:.1f}°.",
    ]
    if visibility.observable_minutes > 0:
        reasons.append(
            f"Offers about {visibility.observable_minutes} total dark-sky minutes above "
            f"{preferences.min_altitude_deg:.0f}°."
        )
        if _peak_minutes(visibility) < visibility.observable_minutes:
            reasons.append(
                f"The recommended continuous interval covers {_peak_minutes(visibility)} "
                "whole minutes around peak altitude."
            )
    if preferences.mode == "imaging":
        reasons.append(
            f"Framing fit is {visibility.framing_label.replace('_', ' ')} for the current setup."
        )
        reasons.extend(filter_score_adjustment_for_specs(target, filter_specs)[1])
    if visibility.moon_altitude_at_best_deg > 0:
        reasons.append(
            f"Moon separation near peak altitude is {visibility.moon_separation_deg:.0f}° "
            f"({preferences.moon_tolerance} moonlight tolerance)."
        )
    if metrics.surface_brightness_mag_arcsec2 is not None:
        sb = metrics.surface_brightness_mag_arcsec2
        if sb < 21.0:
            sb_note = "high surface brightness"
        elif sb < 22.5:
            sb_note = "moderate surface brightness"
        else:
            sb_note = "low surface brightness"
        reasons.append(
            f"Surface brightness {sb:.1f} mag/arcsec² ({sb_note}); "
            f"moonlight sensitivity {metrics.moonlight_sensitivity:.2f}."
        )
    return reasons


def _build_warnings(
    target: DeepSkyTarget,
    metrics: DerivedTargetMetrics,
    visibility: TargetVisibility,
    equipment: Equipment,
    preferences: SessionPreferences,
    overview: NightOverview,
    filter_specs: tuple[ResolvedFilter, ...],
) -> list[str]:
    warnings: list[str] = []
    if (
        preferences.mode == "visual" and equipment.eyepiece_focal_mm is not None
        and visibility.framing_label == "too_tight"
    ):
        warnings.append("Catalog extent exceeds the estimated eyepiece field. Try a wider field.")
    if preferences.mode == "imaging" and visibility.framing_label in {"too_wide", "too_tight"}:
        warnings.append("Current focal length is a weak framing match for this target.")
    if preferences.mode == "imaging" and visibility.framing_label == "unknown":
        warnings.append("Catalog size is missing, so framing with this setup is unverified.")
    if preferences.mode == "imaging":
        warnings.extend(filter_score_adjustment_for_specs(target, filter_specs)[2])
    if (
        visibility.moon_altitude_at_best_deg > 0
        and overview.moon_illumination_fraction > 0.65
        and visibility.moon_separation_deg < 60.0
    ):
        warnings.append("Bright Moon nearby may wash out contrast.")
    if (
        preferences.mode == "visual"
        and equipment.aperture_mm < metrics.recommended_min_aperture_mm
    ):
        warnings.append("Visual aperture may be on the small side for this target.")
    if (
        metrics.surface_brightness_mag_arcsec2 is not None
        and metrics.surface_brightness_mag_arcsec2 > 22.5
        and visibility.moon_altitude_at_best_deg > 0
        and overview.moon_illumination_fraction > 0.4
    ):
        warnings.append(
            f"Low surface brightness {metrics.surface_brightness_mag_arcsec2:.1f} "
            "mag/arcsec² — moderately moon-sensitive; best under dark skies."
        )
    return warnings
