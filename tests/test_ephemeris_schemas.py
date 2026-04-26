"""Tests for nadir.core.ephemeris.schemas."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.schemas import Location, Target


def _sample_location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _sample_target() -> Target:
    return Target(name="Sun", type="solar")


def _sample_kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "target": _sample_target(),
        "location": _sample_location(),
        "observed_at": datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
        "computed_at": datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        "altitude_deg": 35.4,
        "azimuth_deg": 178.2,
        "airmass": 1.74,
        "angular_diameter_arcmin": 31.6,
        "distance_au": 1.012,
    }
    base.update(overrides)
    return base


def _make(**overrides: object) -> TargetPosition:
    """Build a TargetPosition via model_validate to satisfy mypy strict mode."""
    return TargetPosition.model_validate(_sample_kwargs(**overrides))


class TestTargetPosition:
    def test_accepts_realistic_solar_payload(self) -> None:
        pos = _make()
        assert pos.target.type == "solar"
        assert pos.altitude_deg == pytest.approx(35.4)
        assert pos.airmass == pytest.approx(1.74)

    def test_is_frozen(self) -> None:
        pos = _make()
        with pytest.raises(ValidationError):
            pos.altitude_deg = 90.0  # Pydantic frozen raises ValidationError at runtime

    def test_airmass_can_be_none_below_horizon(self) -> None:
        pos = _make(altitude_deg=-10.0, airmass=None)
        assert pos.airmass is None

    def test_distance_au_can_be_none_for_dsos(self) -> None:
        pos = _make(distance_au=None)
        assert pos.distance_au is None

    def test_rejects_altitude_above_90(self) -> None:
        with pytest.raises(ValidationError):
            _make(altitude_deg=95.0)

    def test_rejects_altitude_below_minus_90(self) -> None:
        with pytest.raises(ValidationError):
            _make(altitude_deg=-95.0)

    def test_rejects_azimuth_at_360(self) -> None:
        with pytest.raises(ValidationError):
            _make(azimuth_deg=360.0)

    def test_rejects_negative_azimuth(self) -> None:
        with pytest.raises(ValidationError):
            _make(azimuth_deg=-1.0)

    def test_rejects_non_positive_airmass(self) -> None:
        with pytest.raises(ValidationError):
            _make(airmass=0.0)

    def test_rejects_non_positive_angular_diameter(self) -> None:
        with pytest.raises(ValidationError):
            _make(angular_diameter_arcmin=0.0)

    def test_rejects_naive_observed_at(self) -> None:
        with pytest.raises(ValidationError):
            _make(observed_at=datetime(2026, 8, 12, 17, 0))

    def test_rejects_naive_computed_at(self) -> None:
        with pytest.raises(ValidationError):
            _make(computed_at=datetime(2026, 4, 26, 12, 0))
