"""Solar eclipse circumstances for one observing site.

Geometry, not Besselian elements: the apparent separation between the
topocentric Sun and Moon is compared against their apparent radii.  A contact
happens when that separation crosses ``r_moon + r_sun`` (partial phases) or
``|r_moon - r_sun|`` (total / annular phases).

Accuracy
--------
Planning-grade only.  It agrees with published local circumstances to roughly
15 seconds near the centre line, but degrades exactly where the margin is
thinnest.  Near a path edge, verify ``is_total`` against an authoritative
Besselian-elements source before committing to a site.

Sampling: a coarse pass over the whole day brackets each event, then each
bracket is re-sampled at 1 s.  Sampling the whole window at 1 s would cost
~2.6 s of ephemeris time per site; this costs ~0.3 s.
"""

from __future__ import annotations

import math
import re
from datetime import UTC, date, datetime, timedelta

import numpy as np
from astropy import units as u
from astropy.coordinates import AltAz, EarthLocation, get_body, get_sun
from astropy.time import Time
from astropy.utils import iers
from numpy.typing import NDArray

from nadir.core.eclipse_schemas import (
    EclipseCircumstances,
    EclipseContact,
    SiteRanking,
)
from nadir.core.schemas import Location

# IAU nominal radii.
_R_SUN_KM: float = 695700.0
_R_MOON_KM: float = 1737.4

_COARSE_STEP_MIN: float = 2.0
_REFINE_HALF_WINDOW_S: int = 150
# The longest possible totality is ~7m32s and annularity ~12m30s, so ±400 s
# around maximum always contains the whole central phase.
_MAXIMUM_HALF_WINDOW_S: int = 400
iers.conf.auto_download = False
iers.conf.iers_degraded_accuracy = "ignore"
iers.conf.auto_max_age = None

_MIN_PARTIAL_MAGNITUDE: float = 1e-4
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


class _Samples:
    """Vectorised Sun/Moon geometry over a time grid, seen from one site."""

    def __init__(self, site: EarthLocation, times: Time) -> None:
        sun = get_sun(times)
        moon = get_body("moon", times, location=site)
        frame = AltAz(obstime=times, location=site)
        sun_aa = sun.transform_to(frame)

        self.times = times
        self.separation_deg: NDArray[np.float64] = (
            sun_aa.separation(moon.transform_to(frame)).deg
        )
        self.r_sun_deg: NDArray[np.float64] = np.degrees(
            np.arcsin((_R_SUN_KM * u.km / sun.distance).decompose().value)
        )
        self.r_moon_deg: NDArray[np.float64] = np.degrees(
            np.arcsin((_R_MOON_KM * u.km / moon.distance).decompose().value)
        )
        self.altitude_deg: NDArray[np.float64] = sun_aa.alt.deg
        self.azimuth_deg: NDArray[np.float64] = sun_aa.az.deg % 360.0

    def outer(self) -> NDArray[np.float64]:
        """``sep - (r_moon + r_sun)``; negative while the disks overlap."""
        return self.separation_deg - (self.r_moon_deg + self.r_sun_deg)

    def inner(self) -> NDArray[np.float64]:
        """``sep - |r_moon - r_sun|``; negative during totality / annularity."""
        return self.separation_deg - np.abs(self.r_moon_deg - self.r_sun_deg)

    def contact_at(self, index: int) -> EclipseContact:
        return EclipseContact(
            when=_to_datetime(self.times[index]),
            sun_altitude_deg=float(self.altitude_deg[index]),
            sun_azimuth_deg=float(self.azimuth_deg[index]),
        )


def compute_eclipse_circumstances(
    location: Location, date: datetime
) -> EclipseCircumstances:
    """Compute local circumstances of any solar eclipse on ``date``.

    Args:
        location: Observer's site.
        date: Any instant on the UTC day to examine; only the date is used.

    Returns:
        An :class:`EclipseCircumstances`.  When no eclipse touches the site,
        ``maximum`` is still populated (closest approach) and ``magnitude`` is
        ``0.0`` with every contact ``None``.
    """
    if date.tzinfo is None or date.utcoffset() is None:
        raise ValueError("date must be timezone-aware")

    site = EarthLocation(
        lat=location.latitude * u.deg,
        lon=location.longitude * u.deg,
        height=location.elevation_m * u.m,
    )
    day = date.astimezone(UTC).date()
    start = Time(datetime(day.year, day.month, day.day, tzinfo=UTC))

    steps = int(24 * 60 / _COARSE_STEP_MIN) + 1
    coarse = _Samples(site, start + np.arange(steps) * _COARSE_STEP_MIN * u.min)

    fine, peak_index = _refine_maximum(site, coarse)
    peak = _Peak(fine, peak_index)
    magnitude = _magnitude(peak)
    if magnitude <= _MIN_PARTIAL_MAGNITUDE:
        return _no_eclipse(location, peak)

    c1, c4 = _refine_partial_contacts(site, coarse, fine)
    # The central phase is always centred on maximum and lasts at most ~7.7 min,
    # so it is bracketed by the same fine window — never by the coarse grid,
    # whose 2-minute step steps clean over a short totality.
    c2, c3 = _central_contacts(fine)

    central_s: float | None = None
    if c2 is not None and c3 is not None:
        central_s = (c3.when - c2.when).total_seconds()

    return EclipseCircumstances(
        location=location,
        first_contact=c1,
        second_contact=c2,
        maximum=peak.contact,
        third_contact=c3,
        fourth_contact=c4,
        magnitude=magnitude,
        obscuration=_obscuration(peak),
        is_visible=peak.contact.sun_altitude_deg > 0,
        is_total=central_s is not None and peak.r_moon >= peak.r_sun,
        is_annular=central_s is not None and peak.r_moon < peak.r_sun,
        central_duration_s=central_s,
        moon_sun_radius_ratio=peak.r_moon / peak.r_sun,
    )


class _Peak:
    """Geometry at the instant of maximum eclipse."""

    def __init__(self, samples: _Samples, index: int) -> None:
        self.contact = samples.contact_at(index)
        self.separation = float(samples.separation_deg[index])
        self.r_sun = float(samples.r_sun_deg[index])
        self.r_moon = float(samples.r_moon_deg[index])


def _refine_maximum(site: EarthLocation, coarse: _Samples) -> tuple[_Samples, int]:
    """Locate closest approach, then re-sample around it at 1 s."""
    approx = int(np.argmin(coarse.separation_deg))
    fine = _Samples(site, _window_around(coarse.times[approx], _MAXIMUM_HALF_WINDOW_S))
    return fine, int(np.argmin(fine.separation_deg))


def _central_contacts(
    fine: _Samples,
) -> tuple[EclipseContact | None, EclipseContact | None]:
    """C2/C3 from the 1 s samples around maximum, or ``(None, None)``."""
    below = np.where(fine.inner() < 0)[0]
    if not below.size:
        return None, None
    return fine.contact_at(int(below[0])), fine.contact_at(int(below[-1]))


def _refine_partial_contacts(
    site: EarthLocation, coarse: _Samples, fine: _Samples
) -> tuple[EclipseContact | None, EclipseContact | None]:
    """C1/C4, bracketed on the coarse grid and refined to 1 s.

    A grazing partial phase can fit between coarse samples, so the fine window
    around maximum is the fallback when the coarse grid sees no overlap.
    """
    below = np.where(coarse.outer() < 0)[0]
    if below.size:
        return (
            _refine_one(site, coarse.times[below[0]], entering=True),
            _refine_one(site, coarse.times[below[-1]], entering=False),
        )
    fine_below = np.where(fine.outer() < 0)[0]
    if not fine_below.size:
        return None, None
    return fine.contact_at(int(fine_below[0])), fine.contact_at(int(fine_below[-1]))


def _refine_one(
    site: EarthLocation, near: Time, *, entering: bool
) -> EclipseContact | None:
    """Re-sample around ``near`` at 1 s and take the first/last overlapping sample."""
    fine = _Samples(site, _window_around(near, _REFINE_HALF_WINDOW_S))
    below = np.where(fine.outer() < 0)[0]
    if not below.size:
        return None
    return fine.contact_at(int(below[0] if entering else below[-1]))


def _window_around(centre: Time, half_width_s: int) -> Time:
    offsets = np.arange(-half_width_s, half_width_s + 1)
    return centre + offsets * u.s


def _magnitude(peak: _Peak) -> float:
    """Fraction of the solar *diameter* covered at maximum (0 when no contact)."""
    covered = peak.r_sun + peak.r_moon - peak.separation
    return max(0.0, covered / (2.0 * peak.r_sun))


def _obscuration(peak: _Peak) -> float:
    """Fraction of the solar *area* covered at maximum.

    Standard circle-circle lens area, normalised by the solar disk.
    """
    d, r_s, r_m = peak.separation, peak.r_sun, peak.r_moon
    if d >= r_s + r_m:
        return 0.0
    if d <= abs(r_m - r_s):
        # One disk sits entirely inside the other.
        return min(1.0, (r_m / r_s) ** 2)
    # Clamp guards against float drift pushing acos out of [-1, 1].
    a_s = math.acos(min(1.0, max(-1.0, (d * d + r_s * r_s - r_m * r_m) / (2 * d * r_s))))
    a_m = math.acos(min(1.0, max(-1.0, (d * d + r_m * r_m - r_s * r_s) / (2 * d * r_m))))
    lens = (
        r_s * r_s * (a_s - math.sin(2 * a_s) / 2)
        + r_m * r_m * (a_m - math.sin(2 * a_m) / 2)
    )
    return min(1.0, lens / (math.pi * r_s * r_s))


def _no_eclipse(location: Location, peak: _Peak) -> EclipseCircumstances:
    return EclipseCircumstances(
        location=location,
        first_contact=None,
        second_contact=None,
        maximum=peak.contact,
        third_contact=None,
        fourth_contact=None,
        magnitude=0.0,
        obscuration=0.0,
        is_visible=False,
        is_total=False,
        is_annular=False,
        central_duration_s=None,
        moon_sun_radius_ratio=peak.r_moon / peak.r_sun,
    )


# Heuristic: above this, buildings and haze rarely decide between sites.
_COMFORTABLE_SUN_ALTITUDE_DEG = 20.0


def rank_sites(sites: list[Location], date: datetime) -> list[SiteRanking]:
    """Score candidate sites for one eclipse, best first.

    Visible sites always outrank geometric eclipses below the horizon. Central
    phases outrank partial eclipses. A Sun below ``_COMFORTABLE_SUN_ALTITUDE_DEG``
    at maximum counts against a site; above it, duration and then coverage decide.
    """
    computed = [compute_eclipse_circumstances(site, date) for site in sites]
    computed.sort(
        key=lambda c: (
            c.is_visible,
            c.is_total or c.is_annular,
            min(c.maximum.sun_altitude_deg, _COMFORTABLE_SUN_ALTITUDE_DEG)
            if c.is_visible
            else -90.0,
            c.central_duration_s or 0.0,
            c.obscuration if c.is_visible else 0.0,
        ),
        reverse=True,
    )
    return [SiteRanking(circumstances=c, rank=i) for i, c in enumerate(computed, start=1)]


def parse_eclipse_date(value: str) -> datetime:
    """Parse the public ``YYYY-MM-DD`` contract as midnight UTC."""
    if _DATE_PATTERN.fullmatch(value) is None:
        raise ValueError("date must use YYYY-MM-DD format")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"invalid eclipse date: {value!r}") from exc
    return datetime(parsed.year, parsed.month, parsed.day, tzinfo=UTC)


def _to_datetime(t: Time) -> datetime:
    stamp: datetime = t.utc.datetime
    return stamp.replace(tzinfo=UTC, microsecond=0) + timedelta(
        seconds=round(stamp.microsecond / 1e6)
    )


def _demo() -> None:
    """Self-check against the 2026-08-12 eclipse over northern Spain.

    Run with ``uv run python -m nadir.core.eclipse``.
    """
    when = datetime(2026, 8, 12, tzinfo=UTC)
    sites = [
        Location(name="30 km S", latitude=41.75, longitude=-6.70, elevation_m=800),
        Location(name="30 km N", latitude=42.30, longitude=-6.70, elevation_m=1000),
    ]
    ranked = rank_sites(sites, when)
    north = ranked[0].circumstances
    south = ranked[1].circumstances

    assert north.location.name == "30 km N", "totality must outrank a partial site"
    assert north.is_total, north.headline
    assert north.central_duration_s is not None and north.central_duration_s > 30
    assert not south.is_total and south.obscuration > 0.99, south.headline
    assert north.maximum.sun_altitude_deg > 0, "eclipse happens above the horizon"
    assert north.second_contact is not None and north.third_contact is not None
    assert north.first_contact is not None and north.fourth_contact is not None
    assert north.first_contact.when < north.second_contact.when < north.maximum.when
    assert north.maximum.when < north.third_contact.when < north.fourth_contact.when

    # A day with no eclipse anywhere: every contact is None, magnitude 0.
    quiet = compute_eclipse_circumstances(sites[0], datetime(2026, 8, 20, tzinfo=UTC))
    assert quiet.magnitude == 0.0 and quiet.first_contact is None, quiet.headline

    print(f"N: {north.headline}\nS: {south.headline}\nquiet day: {quiet.headline}\nOK")


if __name__ == "__main__":
    _demo()
