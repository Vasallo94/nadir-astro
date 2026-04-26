"""Tests for planner ranking over the curated target catalogue."""

from __future__ import annotations

from datetime import UTC, datetime

from nadir.core.schemas import Equipment, Location
from nadir.planner.overview import build_observation_grid, compute_night_overview
from nadir.planner.schemas import SessionPreferences, TimeWindow
from nadir.planner.scoring import rank_targets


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


class TestRankTargets:
    def test_emission_nebula_filter_applies_and_scores_descend(self) -> None:
        prefs = SessionPreferences(
            target_classes=["emission_nebula"],
            mode="imaging",
            max_targets=4,
        )
        window = _window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)
        ranked = rank_targets(_mahon(), window, _equipment(), prefs, overview, grid)
        assert ranked.targets
        assert all(item.target.target_class == "emission_nebula" for item in ranked.targets)
        assert ranked.targets[0].score >= ranked.targets[-1].score
        assert ranked.targets[0].reasons

    def test_visual_double_star_preferences_surface_albireo(self) -> None:
        prefs = SessionPreferences(target_classes=["double_star"], mode="visual")
        window = _window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)
        ranked = rank_targets(_mahon(), window, _equipment(), prefs, overview, grid)
        assert len(ranked.targets) == 1
        assert ranked.targets[0].target.key == "albireo"
