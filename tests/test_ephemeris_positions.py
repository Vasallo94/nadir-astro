"""Tests for nadir.core.ephemeris.positions.compute_target_position.

Reference values come from astropy itself — they are *consistency* tests
(does the wrapper return what astropy computes for the input?) rather than
external truth tests. That keeps the suite deterministic and fast.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.schemas import Location, LunarTarget, PlanetaryTarget, SolarTarget, Target


def _mahon() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _sun_target() -> SolarTarget:
    return SolarTarget()


class TestComputeTargetPositionSolar:
    def test_sun_above_horizon_at_local_noon(self) -> None:
        """Eclipse-day local noon over Mahón: Sun should be high in the sky."""
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert isinstance(pos, TargetPosition)
        assert pos.altitude_deg > 50.0  # mid-summer noon at 40 deg N
        assert pos.airmass is not None and pos.airmass < 2.0
        assert pos.angular_diameter_arcmin is not None and 30.0 < pos.angular_diameter_arcmin < 33.0
        assert pos.distance_au is not None and 0.95 < pos.distance_au < 1.05

    def test_sun_below_horizon_at_local_midnight(self) -> None:
        when = datetime(2026, 8, 12, 0, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.altitude_deg < 0.0
        assert pos.airmass is None

    def test_azimuth_in_valid_range(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert 0.0 <= pos.azimuth_deg < 360.0

    def test_target_field_populated(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.target.name == "Sun"
        assert pos.target.type == "solar"

    def test_location_field_preserved(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.location.name == "Mahón"

    def test_observed_at_field_preserved(self) -> None:
        when = datetime(2026, 8, 12, 17, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.observed_at == when

    def test_computed_at_is_utc_aware(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.computed_at.tzinfo is not None


class TestSolarBranchAngularDiameter:
    def test_solar_branch_still_populates_angular_diameter(self) -> None:
        """Solar position should keep computing a real angular diameter even though
        the field is now optional.
        """
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.angular_diameter_arcmin is not None
        # ~31-32' typical for Sun from Earth; allow a small margin
        assert 25.0 < pos.angular_diameter_arcmin < 35.0


class TestComputeTargetPositionDispatcher:
    def test_lunar_target_raises_with_sprint_hint(self) -> None:
        target: Target = LunarTarget()
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        with pytest.raises(NotImplementedError, match="Sprint"):
            compute_target_position(target, _mahon(), when)

    def test_planetary_target_raises_with_sprint_hint(self) -> None:
        target: Target = PlanetaryTarget(body_name="mars", name="Mars")
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        with pytest.raises(NotImplementedError, match="Sprint"):
            compute_target_position(target, _mahon(), when)
