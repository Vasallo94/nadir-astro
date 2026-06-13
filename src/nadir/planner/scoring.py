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
from nadir.planner.overview import ObservationGrid, compute_target_visibility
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
    ranked: list[RankedTarget] = []
    filter_specs = (
        resolve_filter_specs(equipment.filters) if preferences.mode == "imaging" else ()
    )
    for target in _candidates_for_session_style(preferences, location, equipment, window):
        metrics = derive_metrics(target)
        visibility = compute_target_visibility(
            target,
            location,
            window,
            equipment,
            preferences,
            grid,
        )
        score = _score_target(
            target, metrics, visibility, equipment, preferences, overview, filter_specs
        )
        reasons = _build_reasons(target, metrics, visibility, preferences, filter_specs)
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

    ranked.sort(key=lambda item: (-item.score, item.best_time))
    return RankedTargetsResponse(
        location=location,
        window=window,
        overview=overview,
        targets=ranked,
    )


def _score_target(
    target: DeepSkyTarget,
    metrics: DerivedTargetMetrics,
    visibility: TargetVisibility,
    equipment: Equipment,
    preferences: SessionPreferences,
    overview: NightOverview,
    filter_specs: tuple[ResolvedFilter, ...],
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
    moon_penalty = metrics.moonlight_sensitivity * _moon_penalty(
        visibility.moon_separation_deg,
        overview.moon_illumination_fraction,
        overview.moon_peak_altitude_deg,
    )
    mode_bonus = 8.0 if preferences.mode in metrics.best_for_modes else -12.0
    aperture_bonus = 0.0
    if preferences.mode == "visual" and equipment.aperture_mm < metrics.recommended_min_aperture_mm:
        aperture_bonus = -10.0
    fit_bonus = 0.0
    if preferences.mode == "imaging":
        fit_bonus = visibility.framing_fit_score * 15.0 - 5.0
    filter_adjustment = 0.0
    if preferences.mode == "imaging":
        filter_adjustment = filter_score_adjustment_for_specs(target, filter_specs)[0]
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
        + filter_adjustment
        - moon_penalty
    )
    return max(0.0, min(100.0, raw_score * weather_multiplier))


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
    target: DeepSkyTarget,
    metrics: DerivedTargetMetrics,
    visibility: TargetVisibility,
    preferences: SessionPreferences,
    filter_specs: tuple[ResolvedFilter, ...],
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
        reasons.extend(filter_score_adjustment_for_specs(target, filter_specs)[1])
    reasons.append(
        f"Moon separation near peak altitude is {visibility.moon_separation_deg:.0f}°."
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
    if visibility.observable_minutes == 0:
        warnings.append("Never clears the altitude and darkness thresholds in this window.")
    if preferences.mode == "imaging" and visibility.framing_label in {"too_wide", "too_tight"}:
        warnings.append("Current focal length is a weak framing match for this target.")
    if preferences.mode == "imaging":
        warnings.extend(filter_score_adjustment_for_specs(target, filter_specs)[2])
    if overview.moon_illumination_fraction > 0.65 and visibility.moon_separation_deg < 60.0:
        warnings.append("Bright Moon nearby may wash out contrast.")
    if (
        preferences.mode == "visual"
        and equipment.aperture_mm < metrics.recommended_min_aperture_mm
    ):
        warnings.append("Visual aperture may be on the small side for this target.")
    if (
        metrics.surface_brightness_mag_arcsec2 is not None
        and metrics.surface_brightness_mag_arcsec2 > 22.5
        and overview.moon_illumination_fraction > 0.4
    ):
        warnings.append(
            f"Low surface brightness {metrics.surface_brightness_mag_arcsec2:.1f} "
            "mag/arcsec² — moderately moon-sensitive; best under dark skies."
        )
    return warnings
