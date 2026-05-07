"""Tests for nadir.core.scoring — surface brightness and derived metrics.

Surface brightness uses semi-axes (standard astronomy convention): the
major/minor inputs are full angular extents in arcmin, and the effective
ellipse area uses (extent/2) for each axis.  This is why the expected ranges
below differ from the spec table by ~1.5 mag; see physical.py docstring for
full rationale.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from nadir.core.scoring import (
    derive_best_modes,
    derive_metrics,
    derive_min_aperture_visual_mm,
    derive_moonlight_sensitivity,
    surface_brightness,
)
from nadir.core.targets.catalog import _target_from_opennc

# ---------------------------------------------------------------------------
# surface_brightness parametrized
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name,mag,major,minor,mu_min,mu_max",
    [
        ("M 42",     4.0,  65,  60, 21.5, 22.5),
        ("M 31",     3.4, 190,  60, 21.7, 22.7),
        ("M 33",     5.7,  70,  40, 22.8, 23.2),
        ("NGC 7000", 4.0, 120, 100, 22.6, 23.1),
        ("M 13",     5.8,  20,  20, 20.7, 21.2),
    ],
)
def test_surface_brightness(
    name: str,
    mag: float,
    major: float,
    minor: float,
    mu_min: float,
    mu_max: float,
) -> None:
    mu = surface_brightness(mag, major, minor)
    assert mu is not None, f"{name}: expected a value, got None"
    assert mu_min <= mu <= mu_max, (
        f"{name}: expected μ in [{mu_min}, {mu_max}], got {mu:.3f}"
    )


def test_surface_brightness_returns_none_when_missing() -> None:
    assert surface_brightness(None, 10, 10) is None
    assert surface_brightness(5.0, None, None) is None


def test_surface_brightness_minor_defaults_to_major() -> None:
    """When minor is None, the source is treated as circular (minor == major)."""
    mu_circle = surface_brightness(5.0, 10.0, None)
    mu_explicit = surface_brightness(5.0, 10.0, 10.0)
    assert mu_circle == mu_explicit


# ---------------------------------------------------------------------------
# derive_moonlight_sensitivity
# ---------------------------------------------------------------------------


def test_derive_moonlight_sensitivity_clamps() -> None:
    assert derive_moonlight_sensitivity(None) == 0.6
    assert derive_moonlight_sensitivity(19.0) == 0.1    # clamp inferior
    assert derive_moonlight_sensitivity(25.0) == 1.0    # clamp superior
    assert 0.4 < derive_moonlight_sensitivity(21.6) < 0.5  # mid


def test_derive_moonlight_sensitivity_range() -> None:
    """All outputs must be in [0.1, 1.0], which is inside the schema's [0, 1]."""
    for mu in [18.0, 20.0, 21.0, 22.0, 24.0, 26.0]:
        v = derive_moonlight_sensitivity(mu)
        assert 0.0 <= v <= 1.0, f"out of bounds for mu={mu}: {v}"


# ---------------------------------------------------------------------------
# derive_min_aperture_visual_mm
# ---------------------------------------------------------------------------


def test_derive_min_aperture_visual_for_bright_point() -> None:
    # Vega-mag 0: 10**(0/5) = 1; max(60, 1) = 60
    assert derive_min_aperture_visual_mm(0.0, None) == 60.0


def test_derive_min_aperture_for_faint_extended() -> None:
    # High surface brightness (>22.5) pushes aperture up
    a = derive_min_aperture_visual_mm(8.0, 23.5)
    assert a > 100.0


def test_derive_min_aperture_no_mag_returns_floor() -> None:
    assert derive_min_aperture_visual_mm(None, None) == 60.0
    assert derive_min_aperture_visual_mm(None, 24.0) == 60.0


# ---------------------------------------------------------------------------
# derive_best_modes
# ---------------------------------------------------------------------------


def test_derive_best_modes_imaging_for_extended() -> None:
    modes = derive_best_modes(
        mag_v=10.0,
        angular_size_major_arcmin=30.0,
        surface_brightness_val=23.5,
    )
    assert "imaging" in modes
    assert "visual" not in modes  # mag and SB don't qualify


def test_derive_best_modes_visual_for_bright_point() -> None:
    modes = derive_best_modes(
        mag_v=3.4,
        angular_size_major_arcmin=0.1,
        surface_brightness_val=None,
    )
    assert "visual" in modes


def test_best_modes_falls_back_to_imaging_when_neither_visual_nor_imaging_qualify() -> None:
    """Faint point source, unknown size and SB → fallback to imaging."""
    modes = derive_best_modes(
        mag_v=12.0,
        angular_size_major_arcmin=None,
        surface_brightness_val=None,
    )
    assert modes == frozenset({"imaging"})


def test_derive_best_modes_both_visual_and_imaging() -> None:
    """Bright AND extended → both modes."""
    modes = derive_best_modes(
        mag_v=4.0,
        angular_size_major_arcmin=60.0,
        surface_brightness_val=22.0,
    )
    assert "visual" in modes
    assert "imaging" in modes


# ---------------------------------------------------------------------------
# derive_metrics integration
# ---------------------------------------------------------------------------


def test_derive_metrics_integration(mini_opennc: Iterator[None]) -> None:
    m31 = _target_from_opennc("NGC 224")
    metrics = derive_metrics(m31)
    assert 21.7 <= metrics.surface_brightness_mag_arcsec2 <= 22.7  # type: ignore[operator]
    assert 0.4 <= metrics.moonlight_sensitivity <= 0.7
    assert "imaging" in metrics.best_for_modes


def test_derive_metrics_returns_frozen_model(mini_opennc: Iterator[None]) -> None:
    """DerivedTargetMetrics is immutable (frozen=True in the schema)."""
    m31 = _target_from_opennc("NGC 224")
    metrics = derive_metrics(m31)
    with pytest.raises(ValidationError):
        metrics.moonlight_sensitivity = 0.0


def test_derive_metrics_none_magnitude(mini_opennc: Iterator[None]) -> None:
    """Targets without a magnitude yield None SB and floor aperture."""
    # Find an entry without magnitude_v — look for one in the mini catalog
    from nadir.data.opennc.loader import load_opennc

    entries = load_opennc()
    no_mag = next(
        (
            e
            for e in entries.values()
            if e.magnitude_v is None and e.angular_size_major_arcmin is not None
        ),
        None,
    )
    if no_mag is None:
        pytest.skip("No entry without magnitude_v in mini catalog")

    target = _target_from_opennc(no_mag.canonical_id)
    metrics = derive_metrics(target)
    assert metrics.surface_brightness_mag_arcsec2 is None
    assert metrics.moonlight_sensitivity == 0.6
    assert metrics.recommended_min_aperture_mm == 60.0
