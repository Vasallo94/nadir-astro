"""Session-plan assembly from ranked night targets."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from nadir.core.schemas import Equipment
from nadir.planner.acquisition import recommend_acquisition
from nadir.planner.schemas import (
    NightOverview,
    RankedTarget,
    SessionAlternative,
    SessionPlan,
    SessionPlanItem,
    SessionPreferences,
    TimeWindow,
)


def build_session_plan(
    ranked_targets: list[RankedTarget],
    overview: NightOverview,
    equipment: Equipment,
    preferences: SessionPreferences,
) -> SessionPlan:
    """Turn ranked targets into an ordered session plan with fallbacks."""
    selected = [
        target
        for target in ranked_targets
        if target.score >= 20.0 and target.observable_minutes > 0
    ][: preferences.max_targets]
    scheduled = _schedule_targets(selected, overview.window, equipment, preferences)
    alternatives = _build_alternatives(ranked_targets)
    notes = [
        "Targets are ordered by practical timing, not just by score.",
        "Use `frame` on finalists when framing precision matters.",
    ]
    if not overview.weather_summary.forecast_available:
        notes.append("Weather forecast was unavailable; plan is astronomy-only.")

    return SessionPlan(
        location=overview.location,
        window=overview.window,
        computed_at=datetime.now(UTC),
        overview=overview,
        targets_considered=len(ranked_targets),
        recommended_targets=scheduled,
        alternatives=alternatives,
        notes=notes,
    )


def _schedule_targets(
    ranked_targets: list[RankedTarget],
    window: TimeWindow,
    equipment: Equipment,
    preferences: SessionPreferences,
) -> list[SessionPlanItem]:
    if not ranked_targets:
        return []
    ordered = sorted(ranked_targets, key=lambda item: item.best_time)
    slot_minutes = {
        "efficient": 45,
        "relaxed": 70,
        "showpiece": 90,
    }[preferences.session_style]
    current_start = window.start
    scheduled: list[SessionPlanItem] = []

    for ranked in ordered:
        visible_start = ranked.recommended_start or current_start
        visible_end = ranked.recommended_end or window.end
        if visible_end <= current_start:
            continue
        duration = min(slot_minutes, max(30, ranked.observable_minutes))
        start = max(current_start, visible_start)
        end = start + timedelta(minutes=duration)
        if end > visible_end:
            shifted_start = visible_end - timedelta(minutes=duration)
            start = max(current_start, visible_start, shifted_start)
            end = min(visible_end, start + timedelta(minutes=duration))
        if end <= start:
            continue
        # Clamp the recommended observation moment to the slot — the slot may
        # have shifted away from the astronomical optimum because of pacing or
        # earlier slots eating into the window.  ``astronomical_optimum_time``
        # preserves the original (unconstrained) optimum for downstream UI.
        slot_best_time = max(start, min(end, ranked.best_time))
        acquisition = None
        if preferences.mode == "imaging":
            try:
                acquisition = recommend_acquisition(
                    target=ranked.target,
                    equipment=equipment,
                    available_duration=end - start,
                    sky_bortle=None,
                )
            except ValueError:
                acquisition = None
        scheduled.append(
            SessionPlanItem(
                target=ranked.target,
                start=start,
                end=end,
                best_time=slot_best_time,
                astronomical_optimum_time=ranked.best_time,
                score=ranked.score,
                reasons=ranked.reasons,
                warnings=ranked.warnings,
                acquisition=acquisition,
            )
        )
        current_start = end
        if current_start >= window.end:
            break

    return scheduled


def _build_alternatives(ranked_targets: list[RankedTarget]) -> list[SessionAlternative]:
    if not ranked_targets:
        return []
    short_list = [target.target.name for target in ranked_targets[:2]]
    moon_resilient = [
        item.target.name
        for item in sorted(
            ranked_targets,
            key=lambda item: (
                item.derived_metrics.moonlight_sensitivity,
                -item.score,
            ),
        )[:3]
    ]
    return [
        SessionAlternative(
            title="Short-session fallback",
            note="If the session shrinks, keep only the highest-value early targets.",
            target_names=short_list,
        ),
        SessionAlternative(
            title="Moonlight / transparency fallback",
            note="If contrast is worse than expected, switch to compact or resilient targets.",
            target_names=moon_resilient,
        ),
    ]
