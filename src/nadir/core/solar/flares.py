"""Solar flare classification helpers.

Pure functions operating on GOES X-ray flux values. No I/O.
"""

from __future__ import annotations

# NOAA flare classes correspond to the lower bound of each flux band
# measured on the GOES long channel (0.1-0.8 nm) in W/m^2.
_BAND_A_MIN: float = 1e-8
_BAND_B_MIN: float = 1e-7
_BAND_C_MIN: float = 1e-6
_BAND_M_MIN: float = 1e-5
_BAND_X_MIN: float = 1e-4


def classify_flux(flux_watts_per_m2: float) -> str:
    """Convert a GOES long-channel X-ray flux reading to a NOAA flare class.

    The label is a letter (A/B/C/M/X) followed by the flux divided by the
    band's lower bound, rounded to one decimal. Class A uses 1e-8 W/m^2 as
    divisor by convention even though its "lower bound" is effectively zero.

    Args:
        flux_watts_per_m2: Instantaneous X-ray flux in W/m^2. Must be positive.

    Returns:
        A string like ``"B5.2"``, ``"C1.0"``, ``"M2.5"``, ``"X1.2"``.

    Raises:
        ValueError: If ``flux_watts_per_m2`` is not strictly positive.

    Examples:
        >>> classify_flux(5.2e-7)
        'B5.2'
        >>> classify_flux(1.0e-6)
        'C1.0'
        >>> classify_flux(2.5e-5)
        'M2.5'
        >>> classify_flux(1.2e-4)
        'X1.2'
    """
    if flux_watts_per_m2 <= 0:
        raise ValueError("flux_watts_per_m2 must be positive")

    if flux_watts_per_m2 >= _BAND_X_MIN:
        letter, divisor = "X", _BAND_X_MIN
    elif flux_watts_per_m2 >= _BAND_M_MIN:
        letter, divisor = "M", _BAND_M_MIN
    elif flux_watts_per_m2 >= _BAND_C_MIN:
        letter, divisor = "C", _BAND_C_MIN
    elif flux_watts_per_m2 >= _BAND_B_MIN:
        letter, divisor = "B", _BAND_B_MIN
    else:
        letter, divisor = "A", _BAND_A_MIN

    return f"{letter}{flux_watts_per_m2 / divisor:.1f}"
