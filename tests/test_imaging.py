"""Tests for nadir.core.imaging.

Grounded in Enrique's real setup:
    HelioStar 100Ha, native focal 800mm, aperture 100mm.
    ASI432MM, 9µm pixels, 1608x1104 (14.47 x 9.94 mm sensor).
    5x Barlow → effective 4000mm.
"""

from __future__ import annotations

import math

import pytest

from nadir.core.imaging import (
    SamplingResult,
    check_sampling,
    compute_fov,
    compute_image_scale,
    equivalent_field_stop_mm,
)

# --- compute_image_scale -----------------------------------------------------


class TestComputeImageScale:
    def test_native_heliostar_asi432(self) -> None:
        """800mm + 9µm ≈ 2.32 arcsec/px (native HelioStar 100Ha + ASI432MM)."""
        scale = compute_image_scale(focal_mm=800.0, pixel_um=9.0)
        assert scale == pytest.approx(2.3205, abs=1e-3)

    def test_heliostar_with_5x_barlow(self) -> None:
        """4000mm + 9µm ≈ 0.464 arcsec/px (5x Barlow stack)."""
        scale = compute_image_scale(focal_mm=4000.0, pixel_um=9.0)
        assert scale == pytest.approx(0.4641, abs=1e-3)

    def test_raises_on_zero_focal(self) -> None:
        with pytest.raises(ValueError, match="focal_mm"):
            compute_image_scale(0.0, 9.0)

    def test_raises_on_negative_focal(self) -> None:
        with pytest.raises(ValueError, match="focal_mm"):
            compute_image_scale(-100.0, 9.0)

    def test_raises_on_zero_pixel(self) -> None:
        with pytest.raises(ValueError, match="pixel_um"):
            compute_image_scale(800.0, 0.0)

    def test_raises_on_negative_pixel(self) -> None:
        with pytest.raises(ValueError, match="pixel_um"):
            compute_image_scale(800.0, -5.0)

    def test_monotonic_in_pixel_pitch(self) -> None:
        """Doubling pixel pitch doubles the image scale."""
        small = compute_image_scale(800.0, 3.76)
        large = compute_image_scale(800.0, 7.52)
        assert large == pytest.approx(2.0 * small, rel=1e-6)

    def test_inverse_in_focal(self) -> None:
        """Doubling focal length halves the image scale."""
        short = compute_image_scale(500.0, 3.76)
        long = compute_image_scale(1000.0, 3.76)
        assert long == pytest.approx(0.5 * short, rel=1e-6)


# --- compute_fov -------------------------------------------------------------


class TestComputeFov:
    def test_ff80apo_asi2600mc(self) -> None:
        """FF80-APO (480mm) + ASI2600MC (23.5 x 15.7mm) ≈ 2.80° x 1.87°."""
        w, h = compute_fov(480.0, 23.5, 15.7)
        assert w == pytest.approx(2.803, abs=5e-3)
        assert h == pytest.approx(1.874, abs=5e-3)

    def test_heliostar_asi432_native(self) -> None:
        """800mm + 14.47x9.94mm ≈ 1.04° x 0.71° (covers full solar disk ≈0.53°)."""
        w, h = compute_fov(800.0, 14.47, 9.94)
        assert w == pytest.approx(1.036, abs=5e-3)
        assert h == pytest.approx(0.712, abs=5e-3)

    def test_heliostar_asi432_with_5x_barlow_loses_disk(self) -> None:
        """4000mm tightens FOV to ~0.21° x 0.14°: smaller than the Sun (0.53°)."""
        w, h = compute_fov(4000.0, 14.47, 9.94)
        assert w < 0.53
        assert h < 0.53

    def test_raises_on_zero_focal(self) -> None:
        with pytest.raises(ValueError, match="focal_mm"):
            compute_fov(0.0, 10.0, 10.0)

    def test_raises_on_bad_sensor(self) -> None:
        with pytest.raises(ValueError, match="sensor"):
            compute_fov(800.0, 0.0, 10.0)
        with pytest.raises(ValueError, match="sensor"):
            compute_fov(800.0, 10.0, -5.0)

    def test_small_angle_approximation(self) -> None:
        """For narrow FOV, 2*atan(s/2f) ≈ s/f (radians)."""
        focal, sensor = 2000.0, 10.0
        w, _ = compute_fov(focal, sensor, sensor)
        approx_deg = math.degrees(sensor / focal)
        assert w == pytest.approx(approx_deg, rel=1e-3)


# --- check_sampling ----------------------------------------------------------


class TestCheckSampling:
    def test_undersampled_heliostar_native(self) -> None:
        """The seeing disk spans less than one pixel at native focal length."""
        scale = compute_image_scale(800.0, 9.0)
        result = check_sampling(scale, expected_seeing_arcsec=2.0)
        assert result.verdict == "undersampled"

    def test_wellsampled_with_5x_barlow(self) -> None:
        """4000mm + 9µm ≈ 0.46"/px → nyquist 0.93. Seeing ~0.9" falls in band."""
        scale = compute_image_scale(4000.0, 9.0)
        result = check_sampling(scale, expected_seeing_arcsec=0.9)
        assert result.verdict == "well-sampled"

    def test_oversampled_case(self) -> None:
        """A 10 arcsecond FWHM spans more than three pixels at 3 arcsec/px."""
        result = check_sampling(scale_arcsec_per_px=3.0, expected_seeing_arcsec=10.0)
        assert result.verdict == "oversampled"

    @pytest.mark.parametrize(("focal", "expected"), [
        (480, "undersampled"), (775, "well-sampled"), (5000, "oversampled"),
    ])
    def test_fixed_seeing_with_changing_focal_length(self, focal: int, expected: str) -> None:
        scale = compute_image_scale(focal, 3.76)
        assert check_sampling(scale, expected_seeing_arcsec=2).verdict == expected

    def test_boundary_well_sampled(self) -> None:
        """At nyquist itself (1.0x), we're well-sampled."""
        result = check_sampling(scale_arcsec_per_px=1.0, expected_seeing_arcsec=2.0)
        assert result.verdict == "well-sampled"

    def test_returns_sampling_result_namedtuple(self) -> None:
        result = check_sampling(1.0, 2.0)
        assert isinstance(result, SamplingResult)
        assert result.scale_arcsec_per_px == 1.0
        assert result.nyquist_seeing_arcsec == 2.0
        assert result.well_sampled_seeing_range_arcsec == (1.4, 3.0)
        for boundary in result.well_sampled_seeing_range_arcsec:
            assert check_sampling(1.0, boundary).verdict == "well-sampled"

    def test_nonfinite_values_have_no_sampling_verdict(self) -> None:
        with pytest.raises(ValueError, match="scale_arcsec_per_px"):
            check_sampling(float("inf"), 2)
        with pytest.raises(ValueError, match="expected_seeing_arcsec"):
            check_sampling(1, float("nan"))

    def test_raises_on_bad_scale(self) -> None:
        with pytest.raises(ValueError, match="scale_arcsec_per_px"):
            check_sampling(0.0, 2.0)

    def test_raises_on_bad_seeing(self) -> None:
        with pytest.raises(ValueError, match="expected_seeing_arcsec"):
            check_sampling(1.0, -1.0)


def test_equivalent_field_stop_for_one_degree() -> None:
    # 1000 mm / 20 mm = 50x. A 50-degree apparent field spans one degree.
    diameter = equivalent_field_stop_mm(1000, 20, 50)
    assert diameter == pytest.approx(17.45373558)
    assert compute_fov(1000, diameter, diameter) == pytest.approx((1, 1))


@pytest.mark.parametrize("focal", [0.0, -1.0, float("inf"), float("nan")])
def test_invalid_eyepiece_focal_length(focal: float) -> None:
    with pytest.raises(ValueError):
        equivalent_field_stop_mm(1000, focal, 50)
