"""Unit tests for nadir.planner.observability.compute_target_observability."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.schemas import DeepSkyTarget, Equipment, Location, SolarTarget, TargetGroup
from nadir.core.targets.catalog import resolve_target
from nadir.planner.observability import compute_target_observability
from nadir.planner.schemas import TimeWindow

# ---------------------------------------------------------------------------
# Shared constants
# ---------------------------------------------------------------------------

MAHON = Location(
    name="Mahón",
    latitude=39.8896,
    longitude=4.2658,
    elevation_m=16.0,
)

# Autumn night window: M 31 transits high from Mahón on 15 Oct 2026.
M31_WIN = TimeWindow(
    start=datetime(2026, 10, 15, 19, 0, tzinfo=UTC),
    end=datetime(2026, 10, 16, 6, 0, tzinfo=UTC),
)

# Spring window: Leo Triplet culminates during this stretch.
LEO_WIN = TimeWindow(
    start=datetime(2026, 4, 1, 19, 0, tzinfo=UTC),
    end=datetime(2026, 4, 2, 6, 0, tzinfo=UTC),
)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestObservabilityCurveM31:
    """M 31 on an autumn night should produce a coherent observability report."""

    def test_culmination_within_window(self, mini_opennc: None) -> None:
        target = resolve_target("M 31")
        resp = compute_target_observability(
            target, MAHON, M31_WIN, equipment=None, min_altitude_deg=30.0
        )
        assert resp.culmination_time is not None
        assert M31_WIN.start <= resp.culmination_time <= M31_WIN.end

    def test_max_altitude_plausible(self, mini_opennc: None) -> None:
        target = resolve_target("M 31")
        resp = compute_target_observability(
            target, MAHON, M31_WIN, equipment=None, min_altitude_deg=30.0
        )
        # M 31 (dec ≈ +41°) from Mahón (lat ≈ 40°N) transits near zenith: ~88° on 15 Oct 2026.
        assert 55.0 < resp.max_altitude_deg <= 90.0

    def test_minutes_above_threshold(self, mini_opennc: None) -> None:
        target = resolve_target("M 31")
        resp = compute_target_observability(
            target, MAHON, M31_WIN, equipment=None, min_altitude_deg=30.0
        )
        assert resp.minutes_above_min_altitude > 200

    def test_derived_metrics_present_for_dso(self, mini_opennc: None) -> None:
        target = resolve_target("M 31")
        resp = compute_target_observability(
            target, MAHON, M31_WIN, equipment=None, min_altitude_deg=30.0
        )
        assert resp.derived_metrics is not None

    def test_curve_has_many_samples(self, mini_opennc: None) -> None:
        target = resolve_target("M 31")
        resp = compute_target_observability(
            target, MAHON, M31_WIN, equipment=None, min_altitude_deg=30.0
        )
        # 11h window / 5min step => at least 100 samples
        assert len(resp.altitude_curve) >= 100

    def test_moon_separation_present(self, mini_opennc: None) -> None:
        target = resolve_target("M 31")
        resp = compute_target_observability(
            target, MAHON, M31_WIN, equipment=None, min_altitude_deg=30.0
        )
        assert resp.moon_separation_at_culmination_deg is not None
        assert 0.0 <= resp.moon_separation_at_culmination_deg <= 180.0


class TestObservabilityGroup:
    """A TargetGroup should produce a valid report with no derived metrics."""

    def test_group_has_no_derived_metrics(self, mini_opennc: None) -> None:
        group = resolve_target("Leo Triplet")
        assert isinstance(group, TargetGroup)
        resp = compute_target_observability(
            group, MAHON, LEO_WIN, equipment=None, min_altitude_deg=30.0
        )
        assert resp.derived_metrics is None
        assert isinstance(resp.target, TargetGroup)

    def test_group_culmination_within_window(self, mini_opennc: None) -> None:
        group = resolve_target("Leo Triplet")
        resp = compute_target_observability(
            group, MAHON, LEO_WIN, equipment=None, min_altitude_deg=30.0
        )
        assert resp.culmination_time is not None
        assert LEO_WIN.start <= resp.culmination_time <= LEO_WIN.end

    def test_group_moon_separation_present(self, mini_opennc: None) -> None:
        group = resolve_target("Leo Triplet")
        resp = compute_target_observability(
            group, MAHON, LEO_WIN, equipment=None, min_altitude_deg=30.0
        )
        # Group centroid moon-sep is computed for groups too.
        assert resp.moon_separation_at_culmination_deg is not None
        assert 0.0 <= resp.moon_separation_at_culmination_deg <= 180.0


class TestRatingHeuristic:
    """Rating heuristic edge-cases (constructed directly without catalog)."""

    def _make_dso(self, ra_deg: float, dec_deg: float) -> DeepSkyTarget:
        return DeepSkyTarget(
            name="Test DSO",
            canonical_id="NGC 9999",
            subtype="galaxy",
            ra_deg=ra_deg,
            dec_deg=dec_deg,
            magnitude_v=9.0,
            angular_size_major_arcmin=5.0,
        )

    def test_excellent_when_high_long_no_moon(self) -> None:
        """A target that transits high around new moon should rate 'excellent'."""
        # M 31 (dec=+41°) from Mahón on 2026-10-15 — new moon phase on ~2 Oct 2026,
        # so ~14 days old; separation should be comfortable.
        # Use a window around M 31's transit for maximum altitude.
        target = self._make_dso(ra_deg=10.68, dec_deg=41.27)  # M 31 coords
        window = TimeWindow(
            start=datetime(2026, 10, 2, 19, 0, tzinfo=UTC),   # near new moon
            end=datetime(2026, 10, 3, 6, 0, tzinfo=UTC),
        )
        resp = compute_target_observability(
            target, MAHON, window, equipment=None, min_altitude_deg=30.0
        )
        # High altitude + long window + (likely) good moon separation = excellent or good.
        assert resp.rating in ("excellent", "good")

    def test_poor_when_target_always_below_horizon(self) -> None:
        """A target at dec=-80° is never above threshold from Mahón (lat ~40°N)."""
        # From 40°N, maximum altitude for dec=-80° = 90 - (40 + 80) = -30°; never rises.
        target = self._make_dso(ra_deg=180.0, dec_deg=-80.0)
        window = TimeWindow(
            start=datetime(2026, 6, 15, 20, 0, tzinfo=UTC),
            end=datetime(2026, 6, 16, 4, 0, tzinfo=UTC),
        )
        resp = compute_target_observability(
            target, MAHON, window, equipment=None, min_altitude_deg=30.0
        )
        assert resp.minutes_above_min_altitude == 0
        assert resp.rating == "poor"


class TestSolarTarget:
    """SolarTarget should produce a valid report without derived metrics."""

    def test_solar_target_no_derived_metrics(self) -> None:
        target = SolarTarget()
        window = TimeWindow(
            start=datetime(2026, 8, 12, 8, 0, tzinfo=UTC),
            end=datetime(2026, 8, 12, 16, 0, tzinfo=UTC),
        )
        resp = compute_target_observability(
            target, MAHON, window, equipment=None, min_altitude_deg=10.0
        )
        assert isinstance(resp.target, SolarTarget)
        assert resp.derived_metrics is None
        # Moon separation is None for solar targets.
        assert resp.moon_separation_at_culmination_deg is None
        assert resp.culmination_time is not None
        assert resp.max_altitude_deg > 0.0


@pytest.mark.parametrize("threshold", [float("nan"), float("inf"), -91, 91])
def test_invalid_altitude_threshold(threshold: float) -> None:
    with pytest.raises(ValueError, match="min_altitude_deg"):
        compute_target_observability(SolarTarget(), MAHON, M31_WIN, None, threshold)


def test_apparent_lunar_separation(mini_opennc: None) -> None:
    # Independent reference from M31 transformed into the Moon's topocentric GCRS frame.
    window = TimeWindow(
        start=datetime(2026, 11, 30, 0, 0, tzinfo=UTC),
        end=datetime(2026, 11, 30, 0, 3, tzinfo=UTC),
    )
    response = compute_target_observability(resolve_target("M 31"), MAHON, window, None, 0)
    assert response.moon_separation_at_culmination_deg == pytest.approx(110.2643, abs=0.01)
    assert response.minutes_above_min_altitude == 3


def test_major_axis_alone_cannot_decide_fit(newton_200_f5_asi533: Equipment) -> None:
    target = resolve_target("M 42")
    assert isinstance(target, DeepSkyTarget)
    for height, expected in [(14, False), (20, None), (30, True)]:
        camera = newton_200_f5_asi533.model_copy(update={
            "sensor_width_mm": 32, "sensor_height_mm": height,
        })
        result = compute_target_observability(target, MAHON, M31_WIN, camera, 30)
        assert result.field_of_view is not None
        assert result.field_of_view.fits_entire_target is expected
