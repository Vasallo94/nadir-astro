"""Tests for planner ranking over the OpenNGC catalog."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from nadir.core.schemas import DeepSkyTarget, Equipment, Location
from nadir.core.targets.catalog import resolve_target
from nadir.planner.catalog import _candidate_targets
from nadir.planner.overview import (
    _dark_spans,
    _visibility,
    build_observation_grid,
    compute_night_overview,
    compute_target_visibility,
)
from nadir.planner.schemas import RankedTarget, SessionPreferences, SessionStyle, TimeWindow
from nadir.planner.scoring import _diminishing_score, _score_target, rank_targets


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


def test_moon_below_horizon_at_best_time(mini_opennc: None) -> None:
    window = _window()
    grid = build_observation_grid(_mahon(), window)
    overview = compute_night_overview(_mahon(), window, grid, forecast=None)
    # Simulate the Moon below the horizon at every candidate peak.
    grid = replace(grid, moon_altitudes_deg=tuple(-15.0 for _ in grid.times))
    overview = overview.model_copy(update={
        "moon_peak_altitude_deg": 25.0, "moon_illumination_fraction": 1.0,
    })
    prefs = SessionPreferences()
    ranked = rank_targets(_mahon(), window, _equipment(), prefs, overview, grid)
    assert ranked.targets
    for item in ranked.targets:
        assert not any("Moon separation" in reason for reason in item.reasons)
        assert not any("Bright Moon" in warning for warning in item.warnings)


def test_partial_window_has_consistent_end(mini_opennc: None) -> None:
    target = resolve_target("M 31")
    assert isinstance(target, DeepSkyTarget)
    window = TimeWindow(
        start=datetime(2026, 11, 30, 0, 0, tzinfo=UTC),
        end=datetime(2026, 11, 30, 0, 13, tzinfo=UTC),
    )
    grid = build_observation_grid(_mahon(), window)
    visibility = compute_target_visibility(
        target, _mahon(), window, _equipment(), SessionPreferences(min_altitude_deg=43), grid,
    )
    assert visibility.recommended_start == window.start
    # Skyfield 1.55, DE421, airless setting of the mini-catalog M31 at 43 degrees.
    reference = datetime(2026, 11, 30, 0, 5, 11, tzinfo=UTC)
    assert visibility.recommended_end is not None
    assert abs((visibility.recommended_end - reference).total_seconds()) < 5
    assert visibility.observable_minutes == 5
    assert visibility.moon_separation_deg == pytest.approx(110.2643, abs=0.01)


def test_rank_only_observable_targets(mini_opennc: None) -> None:
    window = _window()
    grid = build_observation_grid(_mahon(), window)
    overview = compute_night_overview(_mahon(), window, grid, forecast=None)
    ranked = rank_targets(_mahon(), window, _equipment(), SessionPreferences(), overview, grid)
    assert ranked.targets
    assert all(t.observable_minutes > 0 for t in ranked.targets)
    assert ranked.excluded_unobservable > 0


def test_tolerance_changes_only_visible_moon_penalty(mini_opennc: None) -> None:
    window = _window()
    grid = build_observation_grid(_mahon(), window)
    overview = compute_night_overview(_mahon(), window, grid, forecast=None)
    overview = overview.model_copy(update={"moon_illumination_fraction": 0.9})

    def scores(alt: float, prefs: SessionPreferences) -> dict[str, float]:
        sky = replace(grid, moon_altitudes_deg=tuple(alt for _ in grid.times))
        ranked = rank_targets(_mahon(), window, _equipment(), prefs, overview, sky)
        return {item.target.canonical_id: item.score for item in ranked.targets}

    strict = SessionPreferences(moon_tolerance="low")
    relaxed = SessionPreferences(moon_tolerance="high")
    assert scores(-10, strict) == scores(-10, relaxed)
    low, high = scores(20, strict), scores(20, relaxed)
    assert low.keys() == high.keys()
    assert all(low[key] <= high[key] for key in low)
    assert any(low[key] < high[key] for key in low)


def test_long_high_tracks_keep_distinct_scores(mini_opennc: None) -> None:
    window = _window()
    grid = build_observation_grid(_mahon(), window)
    overview = compute_night_overview(_mahon(), window, grid, forecast=None)
    overview = overview.model_copy(update={"dark_minutes": 480})
    prefs = SessionPreferences()
    equipment = _equipment()
    item = rank_targets(_mahon(), window, equipment, prefs, overview, grid).targets[0]
    visibility = compute_target_visibility(item.target, _mahon(), window, equipment, prefs, grid)

    def score(alt: float, minutes: int) -> float:
        track = visibility.model_copy(update={
            "max_altitude_deg": alt, "observable_minutes": minutes,
            "moon_altitude_at_best_deg": -1,
        })
        return _score_target(
            item.target, item.derived_metrics, track, equipment, prefs, overview, (),
        )

    assert score(89, 480) > score(81, 480) > score(81, 300) > score(81, 240)


def test_altitude_threshold_near_knee_is_continuous() -> None:
    assert _diminishing_score(81, 80, 80, 90, 35) == pytest.approx(3.5)
    assert _diminishing_score(81, 79.99, 80, 90, 35) == pytest.approx(3.5, abs=0.2)
    assert _diminishing_score(90, 90, 80, 90, 35) == 0


def test_twilight_and_altitude_crossings_are_intersected(mini_opennc: None) -> None:
    target = resolve_target("M 31")
    assert isinstance(target, DeepSkyTarget)
    start = _window().start
    window = TimeWindow(start=start, end=start + timedelta(minutes=20))
    grid = build_observation_grid(_mahon(), window)
    sun = (-17.0, -19.0, -21.0)
    grid = replace(grid, sun_altitudes_deg=sun, dark_spans=_dark_spans(grid.times, sun))
    result = _visibility(
        target, _equipment(), SessionPreferences(min_altitude_deg=30), grid,
        [28, 30, 32], [90, 90, 90],
    )
    assert result.observable_minutes == 10
    assert result.recommended_start == start + timedelta(minutes=10)
    assert result.recommended_end == window.end
    assert result.best_time == window.end


def test_imaging_rewards_continuity_at_equal_total_time(mini_opennc: None) -> None:
    window = _window()
    grid = build_observation_grid(_mahon(), window)
    overview = compute_night_overview(_mahon(), window, grid, None)
    overview = overview.model_copy(update={"dark_minutes": 120})
    camera = _equipment()
    prefs = SessionPreferences()
    item = rank_targets(_mahon(), window, camera, prefs, overview, grid).targets[0]
    base = compute_target_visibility(item.target, _mahon(), window, camera, prefs, grid)
    continuous = base.model_copy(update={
        "recommended_start": window.start, "recommended_end": window.start + timedelta(hours=2),
        "observable_minutes": 120, "moon_altitude_at_best_deg": -1, "max_altitude_deg": 65,
    })
    split = continuous.model_copy(update={"recommended_end": window.start + timedelta(hours=1)})
    visual = SessionPreferences(mode="visual")
    assert _score_target(
        item.target, item.derived_metrics, continuous, camera, prefs, overview, (),
    ) - _score_target(
        item.target, item.derived_metrics, split, camera, prefs, overview, (),
    ) == pytest.approx(7.5)
    assert _score_target(
        item.target, item.derived_metrics, continuous, camera, visual, overview, (),
    ) == _score_target(item.target, item.derived_metrics, split, camera, visual, overview, ())


def test_visual_field_changes_ranking_for_extended_targets(mini_opennc: None) -> None:
    window = _window()
    grid = build_observation_grid(_mahon(), window)
    overview = compute_night_overview(_mahon(), window, grid, None)

    def m31(field_stop: float) -> tuple[float, list[str]]:
        visual = _equipment().model_copy(update={
            "eyepiece_focal_mm": 20, "sensor_width_mm": field_stop, "sensor_height_mm": field_stop,
            "focal_length_mm": 500, "filters": [],
        })
        result = rank_targets(
            _mahon(), window, visual, SessionPreferences(mode="visual"), overview, grid,
        )
        target = next(t for t in result.targets if t.target.canonical_id == "NGC 224")
        return target.score, target.warnings

    narrow, warnings = m31(10)
    wide, _ = m31(40)
    assert wide > narrow
    assert any("eyepiece field" in text for text in warnings)


def test_showpieces_in_both_hemispheres(mini_opennc: None) -> None:
    window = TimeWindow(
        start=datetime(2026, 4, 15, 19, tzinfo=UTC), end=datetime(2026, 4, 16, 5, tzinfo=UTC),
    )
    equipment = _equipment().model_copy(update={"filters": []})

    def candidates(latitude: float) -> set[str]:
        site = Location(name="Test", latitude=latitude, longitude=0)
        grid = build_observation_grid(site, window)
        overview = compute_night_overview(site, window, grid, None)
        ranked = rank_targets(
            site, window, equipment, SessionPreferences(session_style="showpiece"), overview, grid,
        )
        return {t.target.canonical_id for t in ranked.targets}

    south, north = candidates(-35), candidates(35)
    assert {"NGC 3372", "NGC 5139"} <= south - north
    assert {"NGC 5194", "NGC 5457"} <= north - south


def test_camera_does_not_inherit_visual_magnitude_cut(mini_opennc: None) -> None:
    lens = _equipment().model_copy(update={"aperture_mm": 6})
    imaging = _candidate_targets(SessionPreferences(mode="imaging"), _mahon(), lens)
    visual = _candidate_targets(SessionPreferences(mode="visual"), _mahon(), lens)
    assert "NGC 3623" in {t.canonical_id for t in imaging}
    assert "NGC 3623" not in {t.canonical_id for t in visual}


_WELLINGTON = Location(name="Wellington", latitude=-41.3, longitude=174.8, elevation_m=50.0)
_MADRID = Location(name="Madrid", latitude=40.4, longitude=-3.7, elevation_m=650.0)


def _rank_135mm(site: Location, start: datetime, style: SessionStyle) -> list[RankedTarget]:
    """Full catalogue, 135 mm lens on an APS-C camera, dark January night."""
    window = TimeWindow(start=start, end=start + timedelta(hours=11))
    lens = Equipment(
        telescope="135 mm lens", camera="APS-C", focal_length_mm=135, aperture_mm=48,
        pixel_um=3.7, sensor_width_mm=22.3, sensor_height_mm=14.9,
    )
    grid = build_observation_grid(site, window)
    overview = compute_night_overview(site, window, grid, forecast=None)
    preferences = SessionPreferences(mode="imaging", session_style=style)
    return rank_targets(site, window, lens, preferences, overview, grid).targets


@pytest.mark.parametrize(
    ("site", "start"),
    [
        (_WELLINGTON, datetime(2027, 1, 8, 8, tzinfo=UTC)),
        (_MADRID, datetime(2027, 1, 8, 18, tzinfo=UTC)),
    ],
)
def test_well_framed_orion_beats_higher_but_tiny_objects(site: Location, start: datetime) -> None:
    ranked = _rank_135mm(site, start, "showpiece")
    orion = next(t for t in ranked if t.target.canonical_id == "NGC 1976")
    tiny = [t for t in ranked if t.framing_label == "too_wide"]
    assert orion.framing_label == "excellent"
    assert max(t.max_altitude_deg for t in tiny) > orion.max_altitude_deg + 30
    assert all(orion.score > t.score for t in tiny)


def test_unknown_size_never_beats_a_comparable_known_fit() -> None:
    ranked = _rank_135mm(_WELLINGTON, datetime(2027, 1, 8, 8, tzinfo=UTC), "efficient")
    assert all(t.framing_label in {"excellent", "good"} for t in ranked[:4])
    unknown = next(t for t in ranked if t.framing_label == "unknown")
    assert any("size is missing" in warning for warning in unknown.warnings)


def test_carina_is_a_january_showpiece_in_the_south() -> None:
    ranked = _rank_135mm(_WELLINGTON, datetime(2027, 1, 8, 8, tzinfo=UTC), "showpiece")
    assert ranked[0].target.canonical_id == "NGC 3372"
