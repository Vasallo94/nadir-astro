"""Tests for nadir.core.framing.compose.compose_frame."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.schemas import FrameDescription
from nadir.core.schemas import Equipment, Location, Target


def _location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _heliostar_native() -> Equipment:
    return Equipment(
        telescope="HelioStar 100Ha",
        focal_length_mm=800.0,
        aperture_mm=100.0,
        camera="ASI432MM",
        pixel_um=9.0,
        sensor_width_mm=14.47,
        sensor_height_mm=9.94,
        barlow=1.0,
    )


def _heliostar_5x() -> Equipment:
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


def _sun_position() -> TargetPosition:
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


class TestComposeFrame:
    def test_native_heliostar_fits_sun_in_frame(self) -> None:
        """800mm + ASI432 (14.47x9.94mm) -> FOV ~ 1.04 x 0.71 deg vs Sun ~ 0.53 deg."""
        frame = compose_frame(_sun_position(), _heliostar_native())
        assert isinstance(frame, FrameDescription)
        assert frame.target_fits_in_frame is True
        assert frame.fov_width_deg > 1.0
        assert frame.image_scale_arcsec_per_px == pytest.approx(2.32, abs=1e-2)

    def test_5x_barlow_does_not_fit_sun(self) -> None:
        """4000mm tightens FOV to ~0.21 x 0.14 deg, smaller than Sun ~0.53 deg."""
        frame = compose_frame(_sun_position(), _heliostar_5x())
        assert frame.target_fits_in_frame is False
        assert frame.fov_width_deg < 0.5
        assert frame.image_scale_arcsec_per_px == pytest.approx(0.464, abs=1e-2)

    def test_sampling_verdict_propagated(self) -> None:
        frame = compose_frame(_sun_position(), _heliostar_5x(), seeing_arcsec=0.9)
        assert frame.sampling.verdict in {"undersampled", "well-sampled", "oversampled"}

    def test_seeing_default_is_2_arcsec(self) -> None:
        # With seeing=2 and scale=2.32 (native), nyquist=4.64; seeing < 0.7*4.64 -> oversampled
        frame = compose_frame(_sun_position(), _heliostar_native())
        assert frame.sampling.verdict == "oversampled"

    def test_target_position_preserved(self) -> None:
        pos = _sun_position()
        frame = compose_frame(pos, _heliostar_5x())
        assert frame.target_position is pos

    def test_equipment_preserved(self) -> None:
        eq = _heliostar_5x()
        frame = compose_frame(_sun_position(), eq)
        assert frame.equipment is eq
