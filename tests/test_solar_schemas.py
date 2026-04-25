"""Tests for nadir.core.solar.schemas.

Validation-focused: construct each model with realistic NOAA-shaped data,
check field constraints, and exercise composition into SolarStatus.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from nadir.core.solar.schemas import (
    ActiveRegion,
    KpIndex,
    SolarStatus,
    XrayFlux,
)


def _sample_region(**overrides: object) -> ActiveRegion:
    """Build an ActiveRegion mirroring a real NOAA entry, for test ergonomics."""
    defaults: dict[str, object] = {
        "number": 4419,
        "observed_date": date(2026, 4, 24),
        "location": "N15W79",
        "latitude": 15,
        "longitude": -79,
        "area": 230,
        "spot_class": "Eso",
        "magnetic_class": "BGD",
        "number_spots": 7,
        "flare_probability_c": 75,
        "flare_probability_m": 40,
        "flare_probability_x": 15,
    }
    defaults.update(overrides)
    return ActiveRegion.model_validate(defaults)


def _sample_flux(**overrides: object) -> XrayFlux:
    defaults: dict[str, object] = {
        "time_tag": datetime(2026, 4, 24, 20, 43, tzinfo=UTC),
        "flux_watts_per_m2": 2.46e-6,
        "class_label": "C2.5",
    }
    defaults.update(overrides)
    return XrayFlux.model_validate(defaults)


def _sample_kp(**overrides: object) -> KpIndex:
    defaults: dict[str, object] = {
        "time_tag": datetime(2026, 4, 24, 20, 41, tzinfo=UTC),
        "value": 1.67,
        "value_label": "2M",
        "index": 2,
    }
    defaults.update(overrides)
    return KpIndex.model_validate(defaults)


# --- ActiveRegion ------------------------------------------------------------


class TestActiveRegion:
    def test_accepts_realistic_noaa_payload(self) -> None:
        region = _sample_region()
        assert region.number == 4419
        assert region.observed_date == date(2026, 4, 24)
        assert region.magnetic_class == "BGD"

    def test_magnetic_class_may_be_null(self) -> None:
        """NOAA returns null for regions with no clear Mount Wilson class."""
        region = _sample_region(magnetic_class=None)
        assert region.magnetic_class is None

    def test_rejects_non_positive_region_number(self) -> None:
        with pytest.raises(ValidationError):
            _sample_region(number=0)

    def test_rejects_out_of_range_probability(self) -> None:
        with pytest.raises(ValidationError):
            _sample_region(flare_probability_x=150)

    def test_rejects_out_of_range_latitude(self) -> None:
        with pytest.raises(ValidationError):
            _sample_region(latitude=95)


# --- XrayFlux ----------------------------------------------------------------


class TestXrayFlux:
    def test_accepts_realistic_sample(self) -> None:
        flux = _sample_flux()
        assert flux.flux_watts_per_m2 == pytest.approx(2.46e-6)
        assert flux.class_label == "C2.5"

    def test_rejects_non_positive_flux(self) -> None:
        with pytest.raises(ValidationError):
            _sample_flux(flux_watts_per_m2=0.0)


# --- KpIndex -----------------------------------------------------------------


class TestKpIndex:
    def test_accepts_realistic_sample(self) -> None:
        kp = _sample_kp()
        assert kp.value == pytest.approx(1.67)
        assert kp.index == 2

    def test_rejects_out_of_range_value(self) -> None:
        with pytest.raises(ValidationError):
            _sample_kp(value=12.5)

    def test_rejects_out_of_range_index(self) -> None:
        with pytest.raises(ValidationError):
            _sample_kp(index=10)


# --- SolarStatus -------------------------------------------------------------


class TestSolarStatus:
    def test_composes_full_snapshot(self) -> None:
        status = SolarStatus(
            captured_at=datetime(2026, 4, 24, 20, 45, tzinfo=UTC),
            active_regions=[_sample_region(), _sample_region(number=4420)],
            latest_xray_flux=_sample_flux(),
            peak_xray_flux_6h=_sample_flux(
                flux_watts_per_m2=8.1e-6, class_label="C8.1"
            ),
            latest_kp=_sample_kp(),
        )
        assert len(status.active_regions) == 2
        assert status.peak_xray_flux_6h.class_label == "C8.1"

    def test_active_regions_may_be_empty(self) -> None:
        """A quiet Sun with no reported regions is a valid snapshot."""
        status = SolarStatus(
            captured_at=datetime(2026, 4, 24, 20, 45, tzinfo=UTC),
            active_regions=[],
            latest_xray_flux=_sample_flux(),
            peak_xray_flux_6h=_sample_flux(),
            latest_kp=_sample_kp(),
        )
        assert status.active_regions == []

    def test_requires_peak_flux(self) -> None:
        """peak_xray_flux_6h is required — no implicit fallback to latest."""
        with pytest.raises(ValidationError):
            SolarStatus.model_validate(
                {
                    "captured_at": datetime(2026, 4, 24, 20, 45, tzinfo=UTC),
                    "active_regions": [],
                    "latest_xray_flux": _sample_flux().model_dump(),
                    "latest_kp": _sample_kp().model_dump(),
                }
            )
