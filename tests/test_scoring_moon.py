"""Tests for nadir.core.scoring.moon — Krisciunas-inspired sky-brightness."""

from __future__ import annotations

import math

from nadir.core.scoring.moon import sky_brightness_increment_from_moon

# ---------------------------------------------------------------------------
# Spec tests (verbatim from Task 14 plan)
# ---------------------------------------------------------------------------


def test_moon_below_horizon_returns_zero() -> None:
    assert sky_brightness_increment_from_moon(0.5, -10.0, 60.0, 90.0) == 0.0


def test_target_below_horizon_returns_zero() -> None:
    assert sky_brightness_increment_from_moon(0.5, 30.0, -5.0, 90.0) == 0.0


def test_new_moon_returns_zero() -> None:
    assert sky_brightness_increment_from_moon(0.0, 60.0, 60.0, 90.0) == 0.0


def test_full_moon_close_target_max_impact() -> None:
    # Hand-check: 5.0 * 1.0**0.7 * sin(80°) * exp(-5/40)
    # = 5.0 * 1.0 * 0.9848 * exp(-0.125)
    # = 5.0 * 0.9848 * 0.8825 ≈ 4.34  → inside (3, 5)
    a = sky_brightness_increment_from_moon(1.0, 80.0, 60.0, 5.0)
    assert 3.0 < a < 5.0


def test_separation_decay_monotonic() -> None:
    base = (1.0, 60.0, 60.0)
    a_close = sky_brightness_increment_from_moon(*base, 10.0)
    a_far = sky_brightness_increment_from_moon(*base, 120.0)
    assert a_close > a_far


def test_phase_factor_monotonic() -> None:
    base = (60.0, 60.0, 30.0)
    low = sky_brightness_increment_from_moon(0.3, *base)
    high = sky_brightness_increment_from_moon(0.9, *base)
    assert low < high


# ---------------------------------------------------------------------------
# Extra edge-case tests
# ---------------------------------------------------------------------------


def test_returns_zero_for_new_moon_regardless_of_altitude() -> None:
    """illumination=0 with various altitudes should always give 0.0."""
    assert sky_brightness_increment_from_moon(0.0, 10.0, 45.0, 30.0) == 0.0
    assert sky_brightness_increment_from_moon(0.0, 89.0, 89.0, 1.0) == 0.0
    assert sky_brightness_increment_from_moon(0.0, 45.0, 5.0, 90.0) == 0.0


def test_separation_180_deg_is_finite_and_small() -> None:
    """Target opposite the moon: exp(-180/40) ≈ 0.011 → result should be < 0.1."""
    result = sky_brightness_increment_from_moon(1.0, 80.0, 60.0, 180.0)
    assert math.isfinite(result)
    assert result < 0.1


def test_returns_float_not_negative() -> None:
    """Result must be a non-negative float for any physically valid inputs."""
    cases = [
        (0.1, 10.0, 10.0, 45.0),
        (0.5, 45.0, 45.0, 90.0),
        (1.0, 89.0, 89.0, 1.0),
        (1.0, 89.0, 1.0, 180.0),
    ]
    for args in cases:
        result = sky_brightness_increment_from_moon(*args)
        assert isinstance(result, float)
        assert result >= 0.0
