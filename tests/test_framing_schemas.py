"""Tests for nadir.core.framing.schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.schemas import FrameDescription
from nadir.core.imaging import SamplingResult
from nadir.core.schemas import Equipment, Location, Target


def _equipment() -> Equipment:
    return Equipment(
        telescope="HelioStar 100Ha",
        focal_length_mm=800.0,
        aperture_mm=100.0,
        camera="ASI432MM",
        pixel_um=9.0,
        sensor_width_mm=14.47,
        sensor_height_mm=9.94,
        barlow=5.0,
    )


def _location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _target_position() -> TargetPosition:
    return TargetPosition(
        target=Target(name="Sun", type="solar"),
        location=_location(),
        observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
        computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        altitude_deg=35.4,
        azimuth_deg=178.2,
        airmass=1.74,
        angular_diameter_arcmin=31.6,
        distance_au=1.012,
    )


def _sampling() -> SamplingResult:
    return SamplingResult(
        scale_arcsec_per_px=0.464,
        nyquist_seeing_arcsec=0.928,
        verdict="well-sampled",
    )


def _kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "computed_at": datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        "location": _location(),
        "equipment": _equipment(),
        "target_position": _target_position(),
        "image_scale_arcsec_per_px": 0.464,
        "fov_width_deg": 0.207,
        "fov_height_deg": 0.142,
        "target_fits_in_frame": False,
        "sampling": _sampling(),
    }
    base.update(overrides)
    return base


def _make(**overrides: Any) -> FrameDescription:
    """Construct a FrameDescription via model_validate so mypy accepts a
    dict[str, object] payload (Sprint 1 / Task 1 precedent)."""
    return FrameDescription.model_validate(_kwargs(**overrides))


class TestFrameDescription:
    def test_accepts_realistic_payload(self) -> None:
        frame = _make()
        assert frame.target_fits_in_frame is False
        assert frame.image_scale_arcsec_per_px == pytest.approx(0.464)

    def test_is_frozen(self) -> None:
        frame = _make()
        with pytest.raises(ValidationError):
            frame.target_fits_in_frame = True

    def test_rejects_non_positive_image_scale(self) -> None:
        with pytest.raises(ValidationError):
            _make(image_scale_arcsec_per_px=0.0)

    def test_rejects_non_positive_fov_width(self) -> None:
        with pytest.raises(ValidationError):
            _make(fov_width_deg=0.0)

    def test_rejects_non_positive_fov_height(self) -> None:
        with pytest.raises(ValidationError):
            _make(fov_height_deg=-1.0)

    def test_rejects_naive_computed_at(self) -> None:
        with pytest.raises(ValidationError):
            _make(computed_at=datetime(2026, 4, 26, 12, 0))
