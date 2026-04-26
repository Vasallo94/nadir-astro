"""Compute apparent positions of celestial targets from an observer.

Astropy is configured at module import to forbid network access:
``iers.conf.auto_download = False`` keeps the IERS-B table bundled with the
installed astropy version (precision < 1 arcsec, sufficient for framing).
``iers.conf.iers_degraded_accuracy = "ignore"`` lets the library serve dates
near the IERS-B edge without raising.
"""

from __future__ import annotations

import math

from astropy.utils import iers

iers.conf.auto_download = False
iers.conf.iers_degraded_accuracy = "ignore"


def _kasten_young_airmass(altitude_deg: float) -> float:
    """Kasten & Young (1989) airmass for an altitude above the horizon.

    Precondition: ``altitude_deg`` must be > 0. Below-horizon callers must
    short-circuit and pass ``None`` upstream.
    """
    h = altitude_deg
    # float() wraps because mypy strict infers ** with a negative exponent
    # as Any in some configurations.
    return float(
        1.0
        / (math.sin(math.radians(h)) + 0.50572 * (h + 6.07995) ** -1.6364)
    )
