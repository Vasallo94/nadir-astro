"""Tests for planner ranking over the OpenNGC catalog."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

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
    def test_emission_nebula_filter_applies_and_scores_descend(
        self, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        """All returned targets have subtype emission_nebula; scores descend."""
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
        assert all(item.target.subtype == "emission_nebula" for item in ranked.targets)
        assert ranked.targets[0].score >= ranked.targets[-1].score
        assert ranked.targets[0].reasons

    def test_derived_metrics_included_in_ranked_targets(
        self, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        """RankedTarget exposes derived_metrics for every result."""
        prefs = SessionPreferences(
            target_classes=["galaxy"],
            mode="imaging",
        )
        window = _window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)
        ranked = rank_targets(_mahon(), window, _equipment(), prefs, overview, grid)
        assert ranked.targets
        for item in ranked.targets:
            assert 0.0 <= item.derived_metrics.moonlight_sensitivity <= 1.0
            assert item.derived_metrics.recommended_min_aperture_mm > 0

    def test_double_star_subtype_filter_returns_only_double_stars(
        self, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        """Subtype filter for double_star returns only double-star targets."""
        prefs = SessionPreferences(target_classes=["double_star"], mode="visual")
        window = _window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)
        ranked = rank_targets(_mahon(), window, _equipment(), prefs, overview, grid)
        # Mini fixture has no double stars — result may be empty; just assert types
        assert all(item.target.subtype == "double_star" for item in ranked.targets)

    def test_showpiece_session_uses_featured_targets(
        self, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        """showpiece session style iterates featured list (autumn for window in August)."""
        prefs = SessionPreferences(mode="imaging", session_style="showpiece")
        window = _window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)
        # August → summer season (northern hemisphere → summer featured)
        ranked = rank_targets(_mahon(), window, _equipment(), prefs, overview, grid)
        # Some summer featured IDs are in mini fixture (e.g. NGC 6523, NGC 6720)
        canonical_ids = {item.target.canonical_id for item in ranked.targets}
        # At least one summer-season featured object should survive the filter
        summer_in_mini = {"NGC 6523", "NGC 6720", "NGC 6853", "NGC 6205", "NGC 6656"}
        assert canonical_ids & summer_in_mini

    def test_dual_band_ranking_adds_filter_reasons_and_warnings(
        self, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        """Semantic dual-band compatibility appears in ranked reasons and warnings."""
        prefs = SessionPreferences(
            mode="imaging",
            session_style="showpiece",
            target_classes=["emission_nebula", "galaxy"],
            max_targets=8,
        )
        equipment = _equipment().model_copy(update={"filters": ["dual-band"]})
        window = TimeWindow(
            start=datetime(2026, 10, 12, 20, 0, tzinfo=UTC),
            end=datetime(2026, 10, 13, 4, 0, tzinfo=UTC),
        )
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)

        ranked = rank_targets(_mahon(), window, equipment, prefs, overview, grid)

        emission_items = [
            item for item in ranked.targets if item.target.subtype == "emission_nebula"
        ]
        galaxy_items = [item for item in ranked.targets if item.target.subtype == "galaxy"]
        assert emission_items
        assert galaxy_items
        assert all(
            any(
                token in reason.lower()
                for reason in item.reasons
                for token in ("filter", "dual-band", "narrowband")
            )
            for item in emission_items
        )
        assert all(
            any(
                token in warning.lower()
                for warning in item.warnings
                for token in ("filter", "galaxies")
            )
            for item in galaxy_items
        )
