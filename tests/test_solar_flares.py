"""Tests for nadir.core.solar.flares."""

from __future__ import annotations

import pytest

from nadir.core.solar.flares import classify_flux

# --- classify_flux -----------------------------------------------------------


class TestClassifyFlux:
    @pytest.mark.parametrize(
        ("flux", "expected"),
        [
            (5.0e-9, "A0.5"),       # below B threshold, A-band by convention
            (1.0e-8, "A1.0"),       # exactly at A divisor
            (1.0e-7, "B1.0"),       # B lower bound
            (5.2e-7, "B5.2"),       # typical quiet Sun
            (1.0e-6, "C1.0"),       # C lower bound
            (3.4e-6, "C3.4"),
            (1.0e-5, "M1.0"),       # M lower bound — moderate flare
            (2.5e-5, "M2.5"),
            (1.0e-4, "X1.0"),       # X lower bound
            (1.2e-4, "X1.2"),
            (2.8e-3, "X28.0"),      # 2003 Halloween-class; X can exceed 10
        ],
    )
    def test_classifies_known_bands(self, flux: float, expected: str) -> None:
        assert classify_flux(flux) == expected

    def test_rejects_zero_flux(self) -> None:
        with pytest.raises(ValueError, match="flux_watts_per_m2"):
            classify_flux(0.0)

    def test_rejects_negative_flux(self) -> None:
        with pytest.raises(ValueError, match="flux_watts_per_m2"):
            classify_flux(-1.0e-7)

    def test_monotonic_within_band(self) -> None:
        """Larger flux within the same band yields a larger numeric suffix."""
        low = classify_flux(2.0e-6)
        high = classify_flux(8.0e-6)
        assert low.startswith("C") and high.startswith("C")
        assert float(low[1:]) < float(high[1:])
