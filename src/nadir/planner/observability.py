"""Compute detailed observability data for a target or target group.

Given a location, a time window, and optional equipment, this module
samples the target's alt/az track at 5-minute intervals and derives:

- altitude curve (all samples)
- culmination time (maximum altitude sample)
- minutes above a minimum altitude threshold
- moon separation at culmination (DSO/solar targets; None for groups)
- derived physical metrics (DSO only; None for groups)
- framing fit score and label (when equipment is provided)
- an overall observability rating (poor / fair / good / excellent)
"""

from __future__ import annotations

from datetime import timedelta

from astropy import units as u
from astropy.coordinates import SkyCoord, get_body
from astropy.time import Time

from nadir.core.ephemeris.positions import compute_group_position, compute_target_position
from nadir.core.schemas import DeepSkyTarget, Equipment, Location, SolarTarget, TargetGroup
from nadir.core.scoring.physical import derive_metrics
from nadir.core.scoring.schemas import DerivedTargetMetrics
from nadir.planner.overview import _framing_fit
from nadir.planner.schemas import (
    AltAzSample,
    FramingLabel,
    NightRating,
    TargetObservabilityResponse,
    TimeWindow,
)

_SAMPLE_MINUTES = 5


def compute_target_observability(
    target: TargetGroup | SolarTarget | DeepSkyTarget,
    location: Location,
    window: TimeWindow,
    equipment: Equipment | None,
    min_altitude_deg: float,
) -> TargetObservabilityResponse:
    """Compute a full observability report for a target or target group.

    Args:
        target: A single target (``SolarTarget``, ``DeepSkyTarget``) or a
            ``TargetGroup``.  ``LunarTarget`` and ``PlanetaryTarget`` raise
            ``NotImplementedError`` because ``compute_target_position`` does
            not yet support them (Sprint 4).
        location: Observer's position on Earth.
        window: UTC-aware start/end time window to analyse.
        equipment: Optional telescope+camera setup.  When provided, a framing
            fit score and label are computed at culmination.
        min_altitude_deg: Altitude threshold (degrees) for counting observable
            time.

    Returns:
        A frozen :class:`~nadir.planner.schemas.TargetObservabilityResponse`.
    """
    samples: list[AltAzSample] = []
    t = window.start
    while t <= window.end:
        if isinstance(target, TargetGroup):
            gp = compute_group_position(target, location, t)
            alt = gp.centroid.altitude_deg
            az = gp.centroid.azimuth_deg
        else:
            pos = compute_target_position(target, location, t)
            alt = pos.altitude_deg
            az = pos.azimuth_deg
        samples.append(AltAzSample(when=t, altitude_deg=alt, azimuth_deg=az))
        t += timedelta(minutes=_SAMPLE_MINUTES)

    if not samples:
        # Degenerate window — should be impossible given TimeWindow validation,
        # but guard defensively.
        return TargetObservabilityResponse(
            target=target,
            location=location,
            window=window,
            altitude_curve=(),
            culmination_time=None,
            max_altitude_deg=-90.0,
            minutes_above_min_altitude=0,
            moon_separation_at_culmination_deg=None,
            derived_metrics=None,
            framing_fit_score=None,
            framing_label=None,
            rating="poor",
        )

    culmination_idx = max(range(len(samples)), key=lambda i: samples[i].altitude_deg)
    culmination = samples[culmination_idx]
    max_alt = culmination.altitude_deg
    minutes_above = sum(_SAMPLE_MINUTES for s in samples if s.altitude_deg >= min_altitude_deg)

    # Moon separation at culmination — meaningful only for DSO / solar targets.
    moon_sep_deg: float | None = None
    if isinstance(target, DeepSkyTarget):
        target_sky: SkyCoord | None = SkyCoord(
            ra=target.ra_deg * u.deg,
            dec=target.dec_deg * u.deg,
            frame="icrs",
        )
    elif isinstance(target, SolarTarget):
        # Skip moon-separation for the Sun itself.
        target_sky = None
    elif isinstance(target, TargetGroup):
        ra, dec = target.centroid_ra_dec
        target_sky = SkyCoord(ra=ra * u.deg, dec=dec * u.deg, frame="icrs")
    else:
        target_sky = None

    if target_sky is not None:
        t_culm = Time(culmination.when)
        moon = get_body("moon", t_culm)
        moon_icrs = moon.icrs
        moon_sky = SkyCoord(
            ra=float(moon_icrs.ra.deg) * u.deg,
            dec=float(moon_icrs.dec.deg) * u.deg,
            frame="icrs",
        )
        moon_sep_deg = float(moon_sky.separation(target_sky).deg)

    # Derived physical metrics — only for a single DeepSkyTarget.
    metrics: DerivedTargetMetrics | None = None
    if isinstance(target, DeepSkyTarget):
        metrics = derive_metrics(target)

    # Framing fit — only when equipment provided AND single target (not a group).
    fit_score: float | None = None
    fit_label: FramingLabel | None = None
    if equipment is not None and isinstance(target, DeepSkyTarget):
        fit_score, fit_label = _framing_fit(target, equipment)

    rating: NightRating = _rate(max_alt, minutes_above, moon_sep_deg)

    return TargetObservabilityResponse(
        target=target,
        location=location,
        window=window,
        altitude_curve=tuple(samples),
        culmination_time=culmination.when,
        max_altitude_deg=max_alt,
        minutes_above_min_altitude=minutes_above,
        moon_separation_at_culmination_deg=moon_sep_deg,
        derived_metrics=metrics,
        framing_fit_score=fit_score,
        framing_label=fit_label,
        rating=rating,
    )


def _rate(max_alt: float, minutes_above: int, moon_sep: float | None) -> NightRating:
    """Derive a simple observability rating.

    Excellent: max_alt > 60° AND minutes_above > 180 AND moon_sep > 60° (or no moon).
    Good:      max_alt > 60° AND minutes_above > 180.
    Fair:      max_alt > 60° OR  minutes_above > 180.
    Poor:      neither condition met.
    """
    high_and_long = max_alt > 60.0 and minutes_above > 180
    good_moon = moon_sep is None or moon_sep > 60.0
    if high_and_long and good_moon:
        return "excellent"
    if high_and_long:
        return "good"
    if max_alt > 60.0 or minutes_above > 180:
        return "fair"
    return "poor"
