"""Compute detailed observability data for a target or target group.

Given a location, a time window, and optional equipment, this module
samples the target's alt/az track at 5-minute intervals and derives:

- altitude curve (all samples)
- culmination time (maximum altitude sample)
- minutes above a minimum altitude threshold
- moon separation at culmination (DSOs and groups)
- derived physical metrics (DSO only; None for groups)
- framing fit score and label (when equipment is provided)
- an overall observability rating (poor / fair / good / excellent)
"""

from __future__ import annotations

from math import hypot

from astropy.coordinates import AltAz, EarthLocation, SkyCoord, get_body, get_sun
from astropy.time import Time

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.framing.rotation import optimal_rotation
from nadir.core.horizon import horizon_at
from nadir.core.imaging import compute_fov
from nadir.core.schemas import DeepSkyTarget, Equipment, Location, SolarTarget, TargetGroup
from nadir.core.scoring.physical import derive_metrics
from nadir.core.scoring.schemas import DerivedTargetMetrics
from nadir.planner.overview import (
    _build_time_sequence,
    _clear_segments,
    _framing_fit,
    _nonnegative_spans,
)
from nadir.planner.schemas import (
    AltAzSample,
    FramingLabel,
    NightRating,
    ObservingField,
    TargetObservabilityResponse,
    TimeWindow,
)

_SAMPLE_MINUTES = 5


def _observing_field(
    equipment: Equipment,
    major: float | None,
    minor: float | None,
    position_angle_deg: float | None,
) -> ObservingField:
    focal = equipment.effective_focal_mm
    width, height = compute_fov(focal, equipment.sensor_width_mm, equipment.sensor_height_mm)
    ocular = equipment.eyepiece_focal_mm
    diameter = major / 60 if major is not None else None
    rotation = None if ocular else optimal_rotation(
        width, height, major, minor, position_angle_deg
    )
    fits = None
    if diameter is not None:
        if ocular is not None or diameter <= min(width, height):
            fits = diameter <= min(width, height)
        elif diameter > hypot(width, height) or (rotation is not None and not rotation.fits):
            fits = False
    return ObservingField(
        mode="visual" if ocular else "imaging", effective_focal_mm=focal,
        aperture_mm=equipment.aperture_mm, width_deg=width, height_deg=height,
        magnification=focal / ocular if ocular else None,
        catalog_major_deg=diameter, fits_entire_target=fits,
        rotation_fit=rotation,
    )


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
            ``TargetGroup``.
        location: Observer's position on Earth.
        window: UTC-aware start/end time window to analyse.
        equipment: Optional telescope+camera setup.  When provided, a framing
            fit score and label are computed at culmination.
        min_altitude_deg: Altitude threshold (degrees) for counting observable
            time.

    Returns:
        A frozen :class:`~nadir.planner.schemas.TargetObservabilityResponse`.
    """
    if not -90 <= min_altitude_deg <= 90:
        raise ValueError("min_altitude_deg must be between -90 and 90 degrees")
    times = _build_time_sequence(window.start, window.end, _SAMPLE_MINUTES)

    site = EarthLocation.from_geodetic(location.longitude, location.latitude, location.elevation_m)
    frame = AltAz(obstime=Time(list(times)), location=site)
    if isinstance(target, SolarTarget):
        track = get_sun(frame.obstime).transform_to(frame)
    else:
        ra, dec = (
            target.centroid_ra_dec if isinstance(target, TargetGroup)
            else (target.ra_deg, target.dec_deg)
        )
        track = SkyCoord(ra, dec, unit="deg").transform_to(frame)
    samples = [
        AltAzSample(when=when, altitude_deg=alt, azimuth_deg=az)
        for when, alt, az in zip(times, track.alt.deg, track.az.deg, strict=True)
    ]

    culmination_idx = max(range(len(samples)), key=lambda i: samples[i].altitude_deg)
    culmination = samples[culmination_idx]
    max_alt = culmination.altitude_deg
    intervals: list[TimeWindow] = []
    blocked: list[TimeWindow] = []
    margins = tuple(s.altitude_deg - min_altitude_deg for s in samples)
    spans = _nonnegative_spans(times, margins)
    remaining = dict(spans)
    altitudes = [s.altitude_deg for s in samples]
    azimuths = [s.azimuth_deg for s in samples]
    for i, start, end in _clear_segments(location, times, spans, altitudes, azimuths):
        cursor, limit = remaining[i]
        if cursor < start:
            blocked.append(TimeWindow(start=cursor, end=start))
        remaining[i] = end, limit
        if intervals and intervals[-1].end == start:
            start = intervals.pop().start
        intervals.append(TimeWindow(start=start, end=end))
    blocked.extend(TimeWindow(start=a, end=b) for a, b in remaining.values() if a < b)
    merged: list[TimeWindow] = []
    for gap in sorted(blocked, key=lambda gap: gap.start):
        if merged and merged[-1].end == gap.start:
            gap = TimeWindow(start=merged.pop().start, end=gap.end)
        merged.append(gap)
    horizon = location.horizon_obstruction_deg
    if location.horizon_profile:
        horizon = horizon_at(location.horizon_profile, culmination.azimuth_deg)
    peak_blocked = max_alt < horizon if horizon is not None else None
    minutes_above = int(sum((w.end - w.start).total_seconds() for w in intervals) / 60)

    # Compare apparent directions at the observing site, preserving lunar parallax.
    moon_sep_deg: float | None = None
    moon_visible = False
    if not isinstance(target, SolarTarget):
        peak_frame = frame[culmination_idx]
        moon = get_body("moon", peak_frame.obstime, site).transform_to(peak_frame)
        moon_visible = moon.alt.deg > 0
        moon_sep_deg = float(track[culmination_idx].separation(moon).deg)

    # Derived physical metrics — only for a single DeepSkyTarget.
    metrics: DerivedTargetMetrics | None = None
    if isinstance(target, DeepSkyTarget):
        metrics = derive_metrics(target)

    # Framing fit — only when equipment provided AND single target (not a group).
    field = None
    fit_score: float | None = None
    fit_label: FramingLabel | None = None
    if equipment is not None and not isinstance(target, TargetGroup):
        extent: tuple[float | None, float | None, float | None]
        if isinstance(target, SolarTarget):
            disk = compute_target_position(
                target, location, culmination.when
            ).angular_diameter_arcmin
            extent = disk, disk, None
        else:
            extent = (
                target.angular_size_major_arcmin, target.angular_size_minor_arcmin,
                target.position_angle_deg,
            )
        field = _observing_field(equipment, *extent)
        fit_score, fit_label = _framing_fit(equipment, *extent)

    rating: NightRating = _rate(max_alt, minutes_above, moon_sep_deg if moon_visible else None)
    if not intervals or peak_blocked:
        rating = "poor" if minutes_above <= 180 else "fair"

    return TargetObservabilityResponse(
        target=target,
        location=location,
        window=window,
        above_threshold_windows=tuple(intervals),
        horizon_blocked_windows=tuple(merged),
        peak_blocked_by_horizon=peak_blocked,
        altitude_curve=tuple(samples),
        field_of_view=field,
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
