"""Pure domain types and functions for solar activity."""

from __future__ import annotations

from nadir.core.solar.flares import classify_flux
from nadir.core.solar.schemas import (
    ActiveRegion,
    KpIndex,
    SolarStatus,
    XrayFlux,
)

__all__ = [
    "ActiveRegion",
    "KpIndex",
    "SolarStatus",
    "XrayFlux",
    "classify_flux",
]
