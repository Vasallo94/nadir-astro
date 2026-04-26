"""Pure ephemeris calculations for celestial targets. No I/O at runtime."""

from __future__ import annotations

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.ephemeris.schemas import TargetPosition

__all__ = ["TargetPosition", "compute_target_position"]
