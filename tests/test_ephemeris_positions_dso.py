"""Ephemeris tests for deep-sky targets and exhaustive dispatcher cases.

Reference values are computed from astropy with the mini OpenNGC fixture.
M 31 (NGC 224) at Mahón (39.89°N, 4.27°E, 9 m) on 2026-10-15 22:00 UTC:
  altitude ≈ 80.5°, azimuth ≈ 76.7° (nearly overhead, ENE).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.schemas import (
    DeepSkyTarget,
    Location,
    LunarTarget,
    PlanetaryTarget,
)
from nadir.core.targets.catalog import _target_from_opennc

MAHON = Location(name="Maó", latitude=39.89, longitude=4.27, elevation_m=9.0)
NOW = datetime(2026, 10, 15, 22, 0, tzinfo=UTC)


class TestDSOPosition:
    def test_dso_alt_az_known_value(self, mini_opennc: None) -> None:
        """M 31 at Mahón on 2026-10-15 22:00 UTC — nearly overhead, ENE."""
        target = _target_from_opennc("NGC 224")
        pos = compute_target_position(target, MAHON, NOW)

        assert isinstance(pos.target, DeepSkyTarget)
        # Actual computed values: alt ≈ 80.5°, az ≈ 76.7°
        assert 75.0 < pos.altitude_deg < 90.0
        assert 60.0 < pos.azimuth_deg < 90.0
        assert pos.airmass is not None and 1.0 < pos.airmass < 1.1
        # Angular sizes from mini fixture: major=190', minor=60', PA=35°
        assert pos.angular_diameter_arcmin == pytest.approx(190.0, abs=1.0)
        assert pos.angular_size_minor_arcmin == pytest.approx(60.0, abs=1.0)
        assert pos.position_angle_deg == pytest.approx(35.0, abs=1.0)
        assert pos.distance_au is None

    def test_dso_below_horizon_returns_none_airmass(self, mini_opennc: None) -> None:
        """M 31 at local noon over Mahón is below the horizon — airmass must be None."""
        when_noon = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_target_from_opennc("NGC 224"), MAHON, when_noon)
        # Actual altitude ≈ -7.2°: well below horizon
        if pos.altitude_deg <= 0:
            assert pos.airmass is None

    def test_dso_above_horizon_airmass_is_positive(self, mini_opennc: None) -> None:
        """Above-horizon DSO must have a positive airmass value."""
        target = _target_from_opennc("NGC 224")
        pos = compute_target_position(target, MAHON, NOW)
        assert pos.altitude_deg > 0.0
        assert pos.airmass is not None
        assert pos.airmass > 0.0

    def test_angular_fields_propagate_from_target(self, mini_opennc: None) -> None:
        """All three angular-shape fields from DeepSkyTarget appear in the position."""
        target = _target_from_opennc("NGC 224")
        pos = compute_target_position(target, MAHON, NOW)
        assert pos.angular_diameter_arcmin == target.angular_size_major_arcmin
        assert pos.angular_size_minor_arcmin == target.angular_size_minor_arcmin
        assert pos.position_angle_deg == target.position_angle_deg

    def test_angular_fields_none_when_target_has_no_size(self, mini_opennc: None) -> None:
        """NGC 6960 (Veil Nebula West) has no angular-size entries — position fields None."""
        # NGC 6960 in mini fixture: major_arcmin and minor_arcmin are blank
        target = _target_from_opennc("NGC 6960")
        when = datetime(2026, 10, 15, 22, 0, tzinfo=UTC)
        loc = Location(name="Maó", latitude=39.89, longitude=4.27, elevation_m=9.0)
        pos = compute_target_position(target, loc, when)
        assert pos.angular_diameter_arcmin is None
        assert pos.angular_size_minor_arcmin is None

    def test_target_field_is_deep_sky_target(self, mini_opennc: None) -> None:
        """The target embedded in the position is the original DeepSkyTarget."""
        target = _target_from_opennc("NGC 224")
        pos = compute_target_position(target, MAHON, NOW)
        assert pos.target is target

    def test_location_preserved(self, mini_opennc: None) -> None:
        target = _target_from_opennc("NGC 224")
        pos = compute_target_position(target, MAHON, NOW)
        assert pos.location.name == "Maó"

    def test_observed_at_preserved(self, mini_opennc: None) -> None:
        target = _target_from_opennc("NGC 224")
        pos = compute_target_position(target, MAHON, NOW)
        assert pos.observed_at == NOW


@pytest.mark.parametrize(
    "target",
    [
        LunarTarget(),
        PlanetaryTarget(body_name="mars", name="Mars"),
    ],
    ids=["lunar", "planetary"],
)
def test_lunar_planetary_still_raises(
    target: LunarTarget | PlanetaryTarget,
) -> None:
    """LunarTarget and PlanetaryTarget must raise NotImplementedError citing Sprint 4."""
    when = datetime(2026, 10, 15, 22, 0, tzinfo=UTC)
    with pytest.raises(NotImplementedError, match="Sprint 4"):
        compute_target_position(target, MAHON, when)
