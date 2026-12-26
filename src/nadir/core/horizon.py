"""Circular local skyline in degrees east of north, with linear interpolation."""

from bisect import bisect_right
from collections.abc import Iterator
from itertools import pairwise
from typing import Annotated

from pydantic import AfterValidator, Field

Point = tuple[Annotated[float, Field(ge=0, lt=360)], Annotated[float, Field(ge=0, le=90)]]


def _ordered(points: tuple[Point, ...]) -> tuple[Point, ...]:
    if len({az for az, _ in points}) != len(points):
        raise ValueError("Use unique horizon azimuths, with 0 for north.")
    return tuple(sorted(points))


HorizonProfile = Annotated[
    tuple[Point, ...],
    # One vertex per degree. The cap bounds ranking cost for remote callers.
    Field(
        min_length=2, max_length=360,
        description="Pairs [azimuth east of north, altitude] in degrees.",
    ),
    AfterValidator(_ordered),
]


def horizon_at(profile: HorizonProfile, azimuth: float) -> float:
    """Interpolate a validated skyline, including its last-to-first segment."""
    az = azimuth % 360
    i = bisect_right(profile, (az, 90.0))
    left, a = profile[i - 1]
    right, b = profile[i % len(profile)]
    return a + (b - a) * ((az - left) % 360) / ((right - left) % 360)


def clear_fractions(
    profile: HorizonProfile, az0: float, az1: float, alt0: float, alt1: float,
) -> Iterator[tuple[float, float]]:
    """Clip a linear track to the skyline, splitting at every crossed vertex."""
    delta = (az1 - az0 + 180) % 360 - 180
    cuts = [0.0, 1.0]
    if delta:
        for az, _ in profile:
            fraction = ((az - az0 + 180) % 360 - 180) / delta
            if 0 < fraction < 1:
                cuts.append(fraction)
    a = alt0 - horizon_at(profile, az0)
    for left, right in pairwise(sorted(cuts)):
        b = alt0 + (alt1 - alt0) * right - horizon_at(profile, az0 + delta * right)
        if a >= 0 and b >= 0:
            yield left, right
        elif a > 0 or b > 0:
            crossing = left + (right - left) * a / (a - b)
            yield (left, crossing) if a > 0 else (crossing, right)
        a = b
