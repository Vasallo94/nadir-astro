"""Compute apparent positions of celestial targets from an observer.

Astropy is configured at module import to forbid network access:
``iers.conf.auto_download = False`` keeps the IERS-B table bundled with the
installed astropy version (precision < 1 arcsec, sufficient for framing).
``iers.conf.iers_degraded_accuracy = "ignore"`` lets the library serve dates
near the IERS-B edge without raising.

Sprint 2: solar targets.
Sprint 3 Task 11: deep-sky targets via :class:`astropy.coordinates.SkyCoord`.
Sprint 4: lunar and planetary targets via ``astropy.coordinates.get_body``.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import assert_never

from astropy import units as u
from astropy.coordinates import AltAz, EarthLocation, SkyCoord, get_sun
from astropy.time import Time
from astropy.utils import iers

from nadir.core.ephemeris.schemas import GroupPosition, TargetPosition
from nadir.core.schemas import (
    DeepSkyTarget,
    Location,
    LunarTarget,
    PlanetaryTarget,
    SolarTarget,
    Target,
    TargetGroup,
)

iers.conf.auto_download = False
iers.conf.iers_degraded_accuracy = "ignore"
iers.conf.auto_max_age = None  # tolerate stale predictive IERS-A when offline

# Mean apparent angular diameter of the Sun at 1 AU (arcminutes).
# Source: IAU nominal solar values, derived from R_sun / 1 AU.
_SUN_MEAN_ANGULAR_DIAMETER_ARCMIN: float = 31.989


def compute_target_position(
    target: Target, location: Location, when: datetime
) -> TargetPosition:
    """Compute the apparent position of a celestial target from an observer.

    Args:
        target: The celestial target. Supported types: ``SolarTarget``,
            ``DeepSkyTarget``.  ``LunarTarget`` and ``PlanetaryTarget`` raise
            :exc:`NotImplementedError` until Sprint 4.
        location: Observer's position on Earth.
        when: UTC instant of observation. Must be timezone-aware.

    Returns:
        A frozen :class:`TargetPosition` snapshot.

    Raises:
        NotImplementedError: For lunar or planetary targets (Sprint 4).
    """
    match target:
        case SolarTarget():
            return _compute_solar_position(target, location, when)
        case DeepSkyTarget():
            return _compute_dso_position(target, location, when)
        case LunarTarget() | PlanetaryTarget():
            raise NotImplementedError(
                f"{target.type} targets land in Sprint 4 via astropy.coordinates.get_body"
            )
        case _:
            assert_never(target)


def _compute_solar_position(
    target: SolarTarget, location: Location, when: datetime
) -> TargetPosition:
    earth_loc = EarthLocation(
        lat=location.latitude * u.deg,
        lon=location.longitude * u.deg,
        height=location.elevation_m * u.m,
    )
    t = Time(when)
    sun_icrs = get_sun(t)
    altaz = sun_icrs.transform_to(AltAz(obstime=t, location=earth_loc))

    altitude_deg = float(altaz.alt.deg)
    azimuth_deg = float(altaz.az.deg) % 360.0
    distance_au = float(sun_icrs.distance.to(u.au).value)
    angular_diameter_arcmin = _SUN_MEAN_ANGULAR_DIAMETER_ARCMIN / distance_au
    airmass = (
        _kasten_young_airmass(altitude_deg) if altitude_deg > 0 else None
    )

    return TargetPosition(
        target=target,
        location=location,
        observed_at=when,
        computed_at=datetime.now(UTC),
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
        airmass=airmass,
        angular_diameter_arcmin=angular_diameter_arcmin,
        distance_au=distance_au,
    )


def _compute_dso_position(
    target: DeepSkyTarget, location: Location, when: datetime
) -> TargetPosition:
    """Compute alt/az for a deep-sky target via SkyCoord/AltAz transform.

    DSO distances are extragalactic/galactic and not represented in AU;
    ``distance_au`` is left as ``None``.
    """
    earth_loc = EarthLocation(
        lat=location.latitude * u.deg,
        lon=location.longitude * u.deg,
        height=location.elevation_m * u.m,
    )
    t = Time(when)
    sky = SkyCoord(ra=target.ra_deg * u.deg, dec=target.dec_deg * u.deg, frame="icrs")
    altaz = sky.transform_to(AltAz(obstime=t, location=earth_loc))

    altitude_deg = float(altaz.alt.deg)
    azimuth_deg = float(altaz.az.deg) % 360.0
    airmass = _kasten_young_airmass(altitude_deg) if altitude_deg > 0 else None

    return TargetPosition(
        target=target,
        location=location,
        observed_at=when,
        computed_at=datetime.now(UTC),
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
        airmass=airmass,
        angular_diameter_arcmin=target.angular_size_major_arcmin,
        angular_size_minor_arcmin=target.angular_size_minor_arcmin,
        position_angle_deg=target.position_angle_deg,
        distance_au=None,
    )


def compute_group_position(
    group: TargetGroup, location: Location, when: datetime
) -> GroupPosition:
    """Compute the apparent position of a folk-name group from an observer.

    Each member's position is computed individually via
    :func:`compute_target_position`.  A synthetic centroid target is
    constructed from the group's arithmetic mean RA/Dec and its position
    computed the same way.

    Args:
        group: The multi-member group (e.g. Leo Triplet).
        location: Observer's position on Earth.
        when: UTC instant of observation. Must be timezone-aware.

    Returns:
        A frozen :class:`GroupPosition` snapshot.
    """
    members = tuple(compute_target_position(m, location, when) for m in group.members)
    centroid_ra, centroid_dec = group.centroid_ra_dec
    centroid_target = DeepSkyTarget(
        name=f"{group.name} centroid",
        canonical_id=group.primary.canonical_id,
        subtype=group.primary.subtype,
        ra_deg=centroid_ra,
        dec_deg=centroid_dec,
    )
    centroid = compute_target_position(centroid_target, location, when)
    return GroupPosition(
        group=group,
        location=location,
        observed_at=when,
        computed_at=datetime.now(UTC),
        centroid=centroid,
        members=members,
        bounding_box_deg=group.bounding_box_deg,
    )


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
