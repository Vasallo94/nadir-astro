"""Tests for the Kasten-Young airmass helper in nadir.core.ephemeris.positions."""

from __future__ import annotations

import pytest

from nadir.core.ephemeris.positions import _kasten_young_airmass


class TestKastenYoungAirmass:
    def test_zenith_returns_unity(self) -> None:
        assert _kasten_young_airmass(90.0) == pytest.approx(1.0, abs=1e-3)

    def test_thirty_degrees_about_two(self) -> None:
        # Kasten-Young at 30 deg is ~1.995
        assert _kasten_young_airmass(30.0) == pytest.approx(2.0, abs=0.05)

    def test_five_degrees_around_ten(self) -> None:
        # Around 10.3 in Kasten-Young
        result = _kasten_young_airmass(5.0)
        assert 9.5 < result < 11.5

    def test_one_degree_finite_and_above_twenty(self) -> None:
        result = _kasten_young_airmass(1.0)
        assert 20 < result < 50  # ~26.96 in Kasten-Young

    def test_monotonic_decreasing_with_altitude(self) -> None:
        values = [_kasten_young_airmass(h) for h in (5.0, 15.0, 30.0, 60.0, 90.0)]
        assert all(values[i] > values[i + 1] for i in range(len(values) - 1))
