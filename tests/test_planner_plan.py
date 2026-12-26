"""Tests for async planner orchestration and session-plan assembly."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.schemas import Equipment, Location
from nadir.planner import service as planner_service
from nadir.planner.schemas import SessionPreferences, SessionRequest, TimeWindow


def _mahon() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _window() -> TimeWindow:
    return TimeWindow(
        start=datetime(2026, 8, 12, 20, 0, tzinfo=UTC),
        end=datetime(2026, 8, 13, 4, 0, tzinfo=UTC),
    )


def _equipment() -> Equipment:
    return Equipment(
        telescope="Newton 200/1000",
        mount="EQ6-R",
        focal_length_mm=1000.0,
        aperture_mm=200.0,
        camera="ASI533MC",
        pixel_um=3.76,
        sensor_width_mm=11.3,
        sensor_height_mm=11.3,
        filters=["dual-band"],
    )


class TestBuildSessionPlan:
    async def test_plan_respects_max_targets_and_adds_alternatives(
        self, monkeypatch: pytest.MonkeyPatch, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        async def _no_forecast(*args: object, **kwargs: object) -> None:
            return None

        monkeypatch.setattr(planner_service, "_safe_get_forecast", _no_forecast)
        request = SessionRequest(
            location=_mahon(),
            window=_window(),
            equipment=_equipment(),
            preferences=SessionPreferences(
                target_classes=["emission_nebula", "planetary_nebula"],
                mode="imaging",
                max_targets=3,
            ),
        )
        plan = await planner_service.build_session_plan(request)
        assert len(plan.recommended_targets) <= 3
        assert plan.alternatives
        assert plan.notes

    async def test_plan_degrades_gracefully_without_forecast(
        self, monkeypatch: pytest.MonkeyPatch, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        async def _no_forecast(*args: object, **kwargs: object) -> None:
            return None

        monkeypatch.setattr(planner_service, "_safe_get_forecast", _no_forecast)
        request = SessionRequest(
            location=_mahon(),
            window=_window(),
            equipment=_equipment(),
            preferences=SessionPreferences(mode="imaging"),
        )
        plan = await planner_service.build_session_plan(request)
        ranked = await planner_service.get_ranked_targets(
            request.location, request.window, request.equipment, request.preferences,
        )
        assert ranked.excluded_unobservable > 0
        assert plan.targets_considered == len(ranked.targets) + ranked.excluded_unobservable
        assert plan.overview.weather_summary.forecast_available is False
        assert any("astronomy-only" in note for note in plan.notes)

    async def test_imaging_session_plan_includes_acquisition_recommendations(
        self, monkeypatch: pytest.MonkeyPatch, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        async def _no_forecast(*args: object, **kwargs: object) -> None:
            return None

        monkeypatch.setattr(planner_service, "_safe_get_forecast", _no_forecast)
        request = SessionRequest(
            location=_mahon(),
            window=_window(),
            equipment=_equipment().model_copy(update={"filters": ["dual-band"]}),
            preferences=SessionPreferences(
                mode="imaging",
                session_style="relaxed",
                max_targets=2,
            ),
        )

        plan = await planner_service.build_session_plan(request)

        assert plan.recommended_targets
        acquisition = plan.recommended_targets[0].acquisition
        assert acquisition is not None
        assert acquisition.frame_count >= 1
