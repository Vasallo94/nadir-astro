"""Pure astronomy and summary helpers for night-session planning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from statistics import fmean
from typing import Any

from astroplan import moon_illumination
from astropy import units as u
from astropy.coordinates import AltAz, EarthLocation, SkyCoord, get_body, get_sun
from astropy.time import Time
from astropy.utils import iers

from nadir.core.imaging import compute_fov
from nadir.core.schemas import DeepSkyTarget, Equipment, Location
from nadir.core.weather.schemas import ForecastWindow
from nadir.planner.schemas import (
    FramingLabel,
    NightOverview,
    NightRating,
    SessionPreferences,
    TargetVisibility,
    TimeWindow,
    WeatherSummary,
)

_ASTRONOMICAL_TWILIGHT_DEG = -18.0
_DEFAULT_STEP_MINUTES = 10

iers.conf.auto_download = False
iers.conf.iers_degraded_accuracy = "ignore"
iers.conf.auto_max_age = None  # tolerate stale predictive IERS-A when offline


@dataclass(frozen=True)
class ObservationGrid:
    """Precomputed alt/az context for one place and window."""

    times: tuple[datetime, ...]
    step_minutes: int
    earth_location: EarthLocation
    altaz_frame: Any
    sun_altitudes_deg: tuple[float, ...]
    moon_coords: Any
    moon_altitudes_deg: tuple[float, ...]


def build_observation_grid(
    location: Location,
    window: TimeWindow,
    *,
    step_minutes: int = _DEFAULT_STEP_MINUTES,
) -> ObservationGrid:
    """Precompute sun/moon tracks for a location and observing window."""
    times = _build_time_sequence(window.start, window.end, step_minutes)
    earth_location = EarthLocation(
        lat=location.latitude * u.deg,
        lon=location.longitude * u.deg,
        height=location.elevation_m * u.m,
    )
    astropy_time = Time(list(times))
    altaz_frame = AltAz(obstime=astropy_time, location=earth_location)
    sun_altitudes = tuple(
        float(value.deg) for value in get_sun(astropy_time).transform_to(altaz_frame).alt
    )
    moon_coords = get_body("moon", astropy_time)
    moon_altitudes = tuple(
        float(value.deg) for value in moon_coords.transform_to(altaz_frame).alt
    )
    return ObservationGrid(
        times=times,
        step_minutes=step_minutes,
        earth_location=earth_location,
        altaz_frame=altaz_frame,
        sun_altitudes_deg=sun_altitudes,
        moon_coords=moon_coords,
        moon_altitudes_deg=moon_altitudes,
    )


def compute_night_overview(
    location: Location,
    window: TimeWindow,
    grid: ObservationGrid,
    forecast: ForecastWindow | None,
) -> NightOverview:
    """Summarize darkness, Moon, and weather for one observing window."""
    dark_indices = [
        idx
        for idx, altitude_deg in enumerate(grid.sun_altitudes_deg)
        if altitude_deg <= _ASTRONOMICAL_TWILIGHT_DEG
    ]
    dark_start = grid.times[dark_indices[0]] if dark_indices else None
    dark_end = grid.times[dark_indices[-1]] if dark_indices else None
    dark_minutes = len(dark_indices) * grid.step_minutes
    midpoint = window.start + (window.end - window.start) / 2
    moon_fraction = float(moon_illumination(Time(midpoint)))
    moon_peak_altitude = max(grid.moon_altitudes_deg)
    weather_summary = summarize_weather(forecast)
    overall_rating = _rate_night(
        dark_minutes=dark_minutes,
        moon_fraction=moon_fraction,
        moon_peak_altitude_deg=moon_peak_altitude,
        weather_quality=weather_summary.quality,
    )

    highlights = [f"{dark_minutes} min of astronomical darkness within the window."]
    if dark_start is not None and dark_end is not None:
        highlights.append(
            f"Darkest stretch runs roughly {dark_start.isoformat()} to {dark_end.isoformat()}."
        )
    highlights.append(f"Moon illumination is {moon_fraction:.0%}.")
    highlights.append(weather_summary.note)

    return NightOverview(
        location=location,
        window=window,
        computed_at=datetime.now(UTC),
        astronomical_darkness_start=dark_start,
        astronomical_darkness_end=dark_end,
        dark_minutes=dark_minutes,
        moon_illumination_fraction=moon_fraction,
        moon_peak_altitude_deg=moon_peak_altitude,
        weather_summary=weather_summary,
        overall_rating=overall_rating,
        highlights=highlights,
    )


def summarize_weather(forecast: ForecastWindow | None) -> WeatherSummary:
    """Aggregate weather forecast points into a planning-friendly summary."""
    if forecast is None:
        return WeatherSummary(
            forecast_available=False,
            quality="fair",
            note="Weather forecast unavailable; astronomy-only planning applied.",
        )

    points = forecast.points
    mean_cloud = fmean(point.cloud_cover_pct for point in points)
    max_cloud = max(point.cloud_cover_pct for point in points)
    mean_wind = fmean(point.wind_speed_kph for point in points)
    mean_humidity = fmean(point.relative_humidity_pct for point in points)
    min_temp = min(point.temperature_c for point in points)
    max_temp = max(point.temperature_c for point in points)

    score = 100.0
    score -= mean_cloud * 0.7
    score -= max(0.0, mean_wind - 15.0) * 1.5
    score -= max(0.0, mean_humidity - 85.0) * 0.6
    quality = _rating_from_score(score)
    note = (
        f"Mean cloud {mean_cloud:.0f}%, max cloud {max_cloud:.0f}%, "
        f"mean wind {mean_wind:.1f} km/h."
    )

    return WeatherSummary(
        forecast_available=True,
        mean_cloud_cover_pct=mean_cloud,
        max_cloud_cover_pct=max_cloud,
        mean_wind_speed_kph=mean_wind,
        mean_relative_humidity_pct=mean_humidity,
        min_temperature_c=min_temp,
        max_temperature_c=max_temp,
        quality=quality,
        note=note,
    )


def compute_target_visibility(
    target: DeepSkyTarget,
    location: Location,
    window: TimeWindow,
    equipment: Equipment,
    preferences: SessionPreferences,
    grid: ObservationGrid,
) -> TargetVisibility:
    """Compute observability and rough framing fitness for one deep-sky target."""
    coord = SkyCoord(ra=target.ra_deg * u.deg, dec=target.dec_deg * u.deg)
    altitudes = tuple(float(value.deg) for value in coord.transform_to(grid.altaz_frame).alt)

    observable_indices = [
        idx
        for idx, altitude_deg in enumerate(altitudes)
        if altitude_deg >= preferences.min_altitude_deg
        and grid.sun_altitudes_deg[idx] <= _ASTRONOMICAL_TWILIGHT_DEG
    ]
    best_index = max(range(len(altitudes)), key=altitudes.__getitem__)
    if observable_indices:
        best_index = max(observable_indices, key=altitudes.__getitem__)
        observable_minutes = len(observable_indices) * grid.step_minutes
        recommended_start = grid.times[observable_indices[0]]
        recommended_end = grid.times[observable_indices[-1]]
    else:
        observable_minutes = 0
        recommended_start = None
        recommended_end = None

    moon_coord = grid.moon_coords[best_index].transform_to(coord.frame)
    moon_separation = float(coord.separation(moon_coord).deg)
    framing_score, framing_label = _framing_fit(target, equipment)
    return TargetVisibility(
        target=target,
        best_time=grid.times[best_index],
        recommended_start=recommended_start,
        recommended_end=recommended_end,
        max_altitude_deg=max(altitudes),
        observable_minutes=observable_minutes,
        moon_separation_deg=moon_separation,
        framing_fit_score=framing_score,
        framing_label=framing_label,
    )


def _build_time_sequence(
    start: datetime, end: datetime, step_minutes: int
) -> tuple[datetime, ...]:
    times: list[datetime] = []
    current = start
    step = timedelta(minutes=step_minutes)
    while current < end:
        times.append(current)
        current += step
    if not times or times[-1] != end:
        times.append(end)
    return tuple(times)


def _framing_fit(target: DeepSkyTarget, equipment: Equipment) -> tuple[float, FramingLabel]:
    if target.angular_size_major_arcmin is None:
        return 0.5, "unknown"
    fov_width_deg, fov_height_deg = compute_fov(
        equipment.effective_focal_mm,
        equipment.sensor_width_mm,
        equipment.sensor_height_mm,
    )
    min_fov_arcmin = min(fov_width_deg, fov_height_deg) * 60.0
    ratio = target.angular_size_major_arcmin / min_fov_arcmin
    if 0.15 <= ratio <= 0.75:
        return 1.0, "excellent"
    if 0.08 <= ratio < 0.15 or 0.75 < ratio <= 0.95:
        return 0.8, "good"
    if 0.95 < ratio <= 1.2:
        return 0.55, "tight"
    if ratio < 0.08:
        score = max(0.25, min(0.55, ratio / 0.08 * 0.55))
        return score, "too_wide"
    score = max(0.1, min(0.45, 1.2 / ratio * 0.45))
    return score, "too_tight"


def _rate_night(
    *,
    dark_minutes: int,
    moon_fraction: float,
    moon_peak_altitude_deg: float,
    weather_quality: str,
) -> NightRating:
    score = 0.0
    if dark_minutes >= 240:
        score += 40.0
    elif dark_minutes >= 120:
        score += 30.0
    elif dark_minutes > 0:
        score += 15.0

    score += {"excellent": 40.0, "good": 30.0, "fair": 20.0, "poor": 5.0}[weather_quality]
    if moon_peak_altitude_deg > 20.0:
        score -= moon_fraction * 25.0
    else:
        score -= moon_fraction * 5.0
    return _rating_from_score(score)


def _rating_from_score(score: float) -> NightRating:
    if score >= 80.0:
        return "excellent"
    if score >= 60.0:
        return "good"
    if score >= 40.0:
        return "fair"
    return "poor"
