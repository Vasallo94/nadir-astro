"""Sky-brightness contribution from the Moon.

Provides a closed-form approximation for the increase in sky surface brightness
(mag/arcsec²) near a target caused by moonlight scatter.

Inspiration
-----------
The formula is *inspired by* Krisciunas & Schaefer (1991), PASP 103, 1033, which
models lunar sky brightness via scattering functions and atmospheric extinction.
This implementation is a compact analytic approximation — not a literal
reproduction of that paper — intended for planning-level estimates where a few
tenths of a magnitude error is acceptable.  For observatory-quality sky-
brightness modelling use the full K&S model or SkyCalc.
"""

from __future__ import annotations

import math

__all__ = ["sky_brightness_increment_from_moon"]


def sky_brightness_increment_from_moon(
    moon_illumination: float,
    moon_altitude_deg: float,
    target_altitude_deg: float,
    moon_target_separation_deg: float,
) -> float:
    """Return the sky-brightness increment (mag/arcsec²) near a target due to the Moon.

    Returns 0.0 when the Moon or the target is below the horizon, and also when
    the Moon is new (``moon_illumination == 0``).

    The result is always non-negative.  Larger values mean a brighter (worse)
    sky background near the target — i.e. more moonlight contamination.

    Formula
    -------
    Three independent factors are multiplied and scaled::

        phase_factor    = moon_illumination ** 0.7
        altitude_factor = sin(moon_altitude_deg)
        sep_factor      = exp(-moon_target_separation_deg / 40.0)
        result          = 5.0 * phase_factor * altitude_factor * sep_factor

    *phase_factor*: sub-linear in illumination because scattered light scales
    roughly with the illuminated fraction but with a slight compression for
    partial phases (empirical exponent 0.7).

    *altitude_factor*: the Moon contributes more sky glow when it is high; a
    Moon near the horizon scatters through a thicker column and illuminates less
    of the sky hemisphere above the observer.

    *sep_factor*: exponential decay with an e-folding scale of 40°.  For
    separation = 0° the factor is 1 (worst case); at 40° it is e⁻¹ ≈ 0.37;
    at 180° (Moon opposite) it is e⁻⁴·⁵ ≈ 0.011 (negligible).

    Parameters
    ----------
    moon_illumination:
        Fraction of the Moon's disc that is illuminated, in [0, 1].
        0 = new moon (no contamination), 1 = full moon (maximum contamination).
    moon_altitude_deg:
        Altitude of the Moon above the horizon in degrees.  Values ≤ 0 mean
        the Moon has set; the function returns 0.0 in that case.
    target_altitude_deg:
        Altitude of the observing target above the horizon in degrees.  Values
        ≤ 0 mean the target is not observable; the function returns 0.0.
    moon_target_separation_deg:
        Angular separation between the Moon and the target in degrees [0, 180].

    Returns
    -------
    float
        Estimated sky-brightness increment in mag/arcsec², ≥ 0.0.
    """
    if moon_altitude_deg <= 0 or target_altitude_deg <= 0:
        return 0.0
    if moon_illumination == 0.0:
        return 0.0
    phase_factor: float = moon_illumination**0.7
    altitude_factor: float = math.sin(math.radians(moon_altitude_deg))
    sep_factor: float = math.exp(-moon_target_separation_deg / 40.0)
    return 5.0 * phase_factor * altitude_factor * sep_factor
