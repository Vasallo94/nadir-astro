"""Pure astronomy and summary helpers for night-session planning."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import batched, pairwise
from typing import Any, Literal

import numpy as np
from astropy import units as u
from astropy.coordinates import AltAz, EarthLocation, SkyCoord, get_body, get_sun
from astropy.time import Time
from astropy.utils import iers

from nadir.core.framing.rotation import optimal_rotation
from nadir.core.horizon import clear_fractions
from nadir.core.imaging import compute_fov
from nadir.core.schemas import DeepSkyTarget, Equipment, Location
from nadir.core.weather.schemas import ForecastWindow
from nadir.planner.schemas import (
    FramingLabel,
    HourlyConditions,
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


def _moon_illumination(when: datetime) -> float:
    """Illuminated fraction of the Moon's disk, 0 to 1, seen from Earth's centre."""
    time = Time(when)
    sun = get_sun(time)
    moon = get_body("moon", time)
    elongation = sun.separation(moon)
    phase_angle = np.arctan2(
        sun.distance * np.sin(elongation),
        moon.distance - sun.distance * np.cos(elongation),
    )
    return float((1 + np.cos(phase_angle)) / 2)


@dataclass(frozen=True)
class ObservationGrid:
    """Precomputed alt/az context for one place and window."""

    location: Location
    times: tuple[datetime, ...]
    step_minutes: int
    earth_location: EarthLocation
    altaz_frame: Any
    sun_altitudes_deg: tuple[float, ...]
    moon_altaz: Any
    moon_altitudes_deg: tuple[float, ...]
    dark_spans: dict[int, tuple[datetime, datetime]]


def _dark_spans(
    times: tuple[datetime, ...], altitudes: tuple[float, ...]
) -> dict[int, tuple[datetime, datetime]]:
    """Clip each sampling segment independently at the interpolated twilight."""
    return _nonnegative_spans(times, tuple(_ASTRONOMICAL_TWILIGHT_DEG - a for a in altitudes))


def _nonnegative_spans(
    times: tuple[datetime, ...], margins: tuple[float, ...]
) -> dict[int, tuple[datetime, datetime]]:
    """Clip each segment where a linearly interpolated margin is nonnegative."""
    spans: dict[int, tuple[datetime, datetime]] = {}
    for i, (start, end) in enumerate(pairwise(times)):
        a, b = margins[i], margins[i + 1]
        if a < 0 and b < 0:
            continue
        if a < 0:
            start += (end - start) * (a / (a - b))
        elif b < 0:
            end = start + (end - start) * (a / (a - b))
        if end > start:
            spans[i] = (start, end)
    return spans


def build_observation_grid(
    location: Location,
    window: TimeWindow,
    *,
    step_minutes: int = _DEFAULT_STEP_MINUTES,
) -> ObservationGrid:
    """Precompute sun/moon tracks for a location and observing window."""
    if step_minutes <= 0:
        raise ValueError("step_minutes must be positive")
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
    moon_altaz = get_body("moon", astropy_time, earth_location).transform_to(altaz_frame)
    moon_altitudes = tuple(
        float(value.deg) for value in moon_altaz.alt
    )
    return ObservationGrid(
        location=location,
        times=times,
        step_minutes=step_minutes,
        earth_location=earth_location,
        altaz_frame=altaz_frame,
        sun_altitudes_deg=sun_altitudes,
        moon_altaz=moon_altaz,
        moon_altitudes_deg=moon_altitudes,
        dark_spans=_dark_spans(times, sun_altitudes),
    )


def compute_night_overview(
    location: Location,
    window: TimeWindow,
    grid: ObservationGrid,
    forecast: ForecastWindow | None,
    *,
    include_hourly: bool = False,
) -> NightOverview:
    """Summarize darkness, Moon, and weather for one observing window."""
    dark_indices = list(grid.dark_spans)
    dark_start = grid.dark_spans[dark_indices[0]][0] if dark_indices else None
    dark_end = grid.dark_spans[dark_indices[-1]][1] if dark_indices else None
    dark_minutes = _sample_minutes(grid, dark_indices)
    midpoint = window.start + (window.end - window.start) / 2
    moon_fraction = _moon_illumination(midpoint)
    moon_peak_altitude = max(grid.moon_altitudes_deg)
    weather_summary = summarize_weather(
        forecast, list(grid.dark_spans.values()), include_hourly=include_hourly
    )
    overall_rating = _rate_night(
        dark_minutes=dark_minutes,
        moon_fraction=moon_fraction,
        moon_peak_altitude_deg=moon_peak_altitude,
        weather_quality=weather_summary.quality,
    )

    highlights = [f"{dark_minutes} min of astronomical darkness within the window."]
    if location.horizon_profile:
        highlights.append("Target windows use the directional horizon, interpolated by azimuth.")
    elif location.horizon_obstruction_deg is not None:
        highlights.append(f"Uniform local horizon at {location.horizon_obstruction_deg}°.")
    if dark_start is not None and dark_end is not None:
        highlights.append(
            f"First dark interval starts at {dark_start.isoformat()}, "
            f"last ends at {dark_end.isoformat()}."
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


def _merge_dark_spans(
    spans: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    """Combine adjacent grid steps without bridging daylight."""
    merged: list[tuple[datetime, datetime]] = []
    for start, end in spans:
        if merged and start == merged[-1][1]:
            start = merged.pop()[0]
        merged.append((start, end))
    return merged


def _append_window(windows: list[TimeWindow], start: datetime, end: datetime) -> None:
    if windows and windows[-1].end == start:
        start = windows.pop().start
    windows.append(TimeWindow(start=start, end=end))


def summarize_weather(
    forecast: ForecastWindow | None,
    dark_spans: list[tuple[datetime, datetime]],
    *,
    include_hourly: bool = False,
) -> WeatherSummary:
    """Clip each hourly forecast to darkness, preserving gaps and partial hours."""
    missing = WeatherSummary(
        forecast_available=False,
        quality="unknown",
        note="Weather forecast unavailable; astronomy-only planning applied.",
    )
    if forecast is None:
        return missing

    dark = _merge_dark_spans(dark_spans)
    # With no darkness, keep a weather summary for the requested window only.
    periods = dark or [(forecast.start_utc, forecast.end_utc)]
    hourly: list[HourlyConditions] = []
    clear: list[TimeWindow] = []
    dew: list[TimeWindow] = []
    covered = timedelta()
    for left, right in periods:
        for point in forecast.points:
            hour = point.observed_at.astimezone(UTC)
            start = max(left, hour, forecast.start_utc)
            end = min(right, hour + timedelta(hours=1), forecast.end_utc)
            if end <= start:
                continue
            covered += end - start
            hourly.append(HourlyConditions(
                start=start, end=end, temperature_c=point.temperature_c,
                relative_humidity_pct=point.relative_humidity_pct,
                cloud_cover_pct=point.cloud_cover_pct, wind_speed_kph=point.wind_speed_kph,
                dew_point_c=point.dew_point_c, dew_spread_c=point.dew_spread_c,
                dew_risk=point.dew_risk, wind_250hpa_kph=point.wind_250hpa_kph,
            ))
            if point.dew_risk:
                _append_window(dew, start, end)
            if dark and point.cloud_cover_pct < 30:
                _append_window(clear, start, end)
    if not hourly:
        return missing

    peak = max(hourly, key=lambda row: row.cloud_cover_pct)
    max_cloud = peak.cloud_cover_pct
    winds = [row for row in hourly if row.wind_250hpa_kph is not None]
    upper = max(winds, key=lambda row: row.wind_250hpa_kph or 0, default=None)
    spreads = [row.dew_spread_c for row in hourly if row.dew_spread_c is not None]
    rows = [(row, (row.end - row.start) // timedelta(microseconds=1)) for row in hourly]
    weight = sum(us for _, us in rows)
    mean_cloud = sum(p.cloud_cover_pct * us for p, us in rows) / weight
    mean_wind = sum(p.wind_speed_kph * us for p, us in rows) / weight
    mean_humidity = sum(p.relative_humidity_pct * us for p, us in rows) / weight
    lengths = [w.end - w.start for w in clear]
    clear_duration = sum(lengths, timedelta())
    minute = timedelta(minutes=1)
    longest = max(lengths, default=timedelta()) // minute
    complete = covered == sum((b - a for a, b in periods), timedelta())
    dew_complete = complete and len(spreads) == len(hourly)
    wind_complete = complete and len(winds) == len(hourly)
    score = 100.0 - mean_cloud * 0.7
    score -= max(0.0, mean_wind - 15.0) * 1.5
    score -= max(0.0, mean_humidity - 85.0) * 0.6
    note = f"Mean cloud {mean_cloud:.0f}%, max cloud {max_cloud:.0f}%, wind {mean_wind:.1f} km/h."
    if dark:
        note += (
            f" Forecast below 30% cloud for {clear_duration // minute} dark min,"
            f" longest stretch {longest} min."
        )
        if complete and clear_duration * 2 < covered:
            score = min(score, 59.0)
            note += " Less than half the dark time meets the cloud threshold."
    else:
        note += " No astronomical darkness. Statistics use available hours in the window."
    if not complete:
        note += " Partial forecast. Uncovered time is unknown."
    if dew:
        note += f" Dew risk from {dew[0].start.isoformat()}. Check the optics."
    if not dew_complete:
        note += " Dew risk is unknown for some or all hours."

    return WeatherSummary(
        forecast_available=True,
        mean_cloud_cover_pct=mean_cloud,
        max_cloud_cover_pct=max_cloud,
        hourly=tuple(hourly) if include_hourly else (),
        cloudiest_window=TimeWindow(start=peak.start, end=peak.end),
        dew_risk=True if dew else (False if dew_complete else None),
        min_dew_spread_c=min(spreads, default=None),
        dew_risk_windows=tuple(dew),
        wind_250hpa_coverage=(
            "complete" if wind_complete else ("partial" if winds else "unavailable")
        ),
        peak_wind_250hpa_kph=upper.wind_250hpa_kph if upper else None,
        peak_wind_250hpa_window=TimeWindow(start=upper.start, end=upper.end) if upper else None,
        forecast_dark_minutes=covered // minute if dark else 0,
        clear_dark_minutes=clear_duration // minute,
        longest_clear_minutes=longest,
        clear_windows=tuple(clear),
        mean_wind_speed_kph=mean_wind,
        mean_relative_humidity_pct=mean_humidity,
        min_temperature_c=min(p.temperature_c for p, _ in rows),
        max_temperature_c=max(p.temperature_c for p, _ in rows),
        quality=_rating_from_score(score) if complete else "unknown",
        note=note,
    )


def _sample_minutes(grid: ObservationGrid, indices: list[int]) -> int:
    """Accumulate the clipped intervals without rounding individual samples."""
    return int(sum(
        (grid.dark_spans[i][1] - grid.dark_spans[i][0]).total_seconds() for i in indices
    ) / 60)


def compute_target_visibility(
    target: DeepSkyTarget,
    location: Location,
    window: TimeWindow,
    equipment: Equipment,
    preferences: SessionPreferences,
    grid: ObservationGrid,
) -> TargetVisibility:
    """Calculate one target using the grid prepared for the location and window."""
    return next(iter_target_visibilities([target], equipment, preferences, grid))


def iter_target_visibilities(
    targets: Iterable[DeepSkyTarget],
    equipment: Equipment,
    preferences: SessionPreferences,
    grid: ObservationGrid,
) -> Iterator[TargetVisibility]:
    """Broadcast fixed targets over a shared time grid in bounded batches."""
    for batch in batched(targets, 128):
        coordinates = SkyCoord(
            [target.ra_deg for target in batch],
            [target.dec_deg for target in batch],
            unit="deg",
        )
        tracks = coordinates[:, None].transform_to(grid.altaz_frame)
        separations = tracks.separation(grid.moon_altaz).deg
        azimuths = tracks.az.deg.tolist() if grid.location.horizon_profile else [None] * len(batch)
        for target, altitudes, angles, az in zip(
            batch, tracks.alt.deg.tolist(), separations.tolist(), azimuths, strict=True
        ):
            yield _visibility(target, equipment, preferences, grid, altitudes, angles, az)


def _clear_segments(
    location: Location,
    times: tuple[datetime, ...],
    spans: dict[int, tuple[datetime, datetime]],
    altitudes: list[float],
    azimuths: list[float] | None,
    minimum: float = -90,
) -> Iterator[tuple[int, datetime, datetime]]:
    """Intersect pre-clipped segments with altitude and local horizon constraints."""
    profile = location.horizon_profile
    floor = ceiling = minimum
    if profile:
        floor = max(minimum, min(h for _, h in profile))
        ceiling = max(minimum, max(h for _, h in profile))
    elif location.horizon_obstruction_deg is not None:
        floor = ceiling = max(minimum, location.horizon_obstruction_deg)
    for i, (start, end) in spans.items():
        a, b = altitudes[i], altitudes[i + 1]
        if max(a, b) < floor:
            continue
        left, right = times[i], times[i + 1]
        if min(a, b) < floor:
            crossing = left + (right - left) * ((floor - a) / (b - a))
            if a < floor:
                start = max(start, crossing)
            else:
                end = min(end, crossing)
        if end <= start:
            continue
        if profile is None or min(a, b) >= ceiling:
            yield i, start, end
        else:
            assert azimuths is not None
            for f, g in clear_fractions(profile, azimuths[i], azimuths[i + 1], a, b):
                begin = max(start, left + (right - left) * f)
                finish = min(end, left + (right - left) * g)
                if begin < finish:
                    yield i, begin, finish


def _visibility(
    target: DeepSkyTarget,
    equipment: Equipment,
    preferences: SessionPreferences,
    grid: ObservationGrid,
    altitudes: list[float],
    separations: list[float],
    azimuths: list[float] | None = None,
) -> TargetVisibility:
    seconds = 0.0
    best_alt = -float("inf")
    best_index = 0
    best_fraction = 0.0
    best_time = grid.times[0]
    recommended_start = recommended_end = None
    run_start = previous_end = None
    for i, start, end in _clear_segments(
        grid.location, grid.times, grid.dark_spans, altitudes, azimuths,
        preferences.min_altitude_deg,
    ):
        a, b = altitudes[i], altitudes[i + 1]
        left, right = grid.times[i], grid.times[i + 1]
        if start != previous_end:
            run_start = start
        previous_end = end
        seconds += (end - start).total_seconds()
        peak = end if b > a else start
        fraction = (peak - left) / (right - left)
        altitude = a + fraction * (b - a)
        if altitude > best_alt:
            best_alt, best_time = altitude, peak
            best_index, best_fraction = i, fraction
            recommended_start = run_start
        if run_start == recommended_start:
            recommended_end = end

    if not seconds:
        best_index = max(range(len(altitudes)), key=altitudes.__getitem__)
        best_alt, best_time = altitudes[best_index], grid.times[best_index]

    def at_peak(values: list[float] | tuple[float, ...]) -> float:
        value = values[best_index]
        if best_fraction:
            value += best_fraction * (values[best_index + 1] - value)
        return value

    framing_score, framing_label = _framing_fit(
        equipment, target.angular_size_major_arcmin, target.angular_size_minor_arcmin,
        target.position_angle_deg,
    )
    return TargetVisibility(
        target=target,
        best_time=best_time,
        recommended_start=recommended_start,
        recommended_end=recommended_end,
        max_altitude_deg=best_alt,
        observable_minutes=int(seconds / 60),
        moon_altitude_at_best_deg=at_peak(grid.moon_altitudes_deg),
        moon_separation_deg=at_peak(separations),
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


def _framing_fit(
    equipment: Equipment,
    major_arcmin: float | None,
    minor_arcmin: float | None,
    position_angle_deg: float | None,
) -> tuple[float, FramingLabel]:
    if major_arcmin is None:
        return 0.5, "unknown"
    fov_width_deg, fov_height_deg = compute_fov(
        equipment.effective_focal_mm,
        equipment.sensor_width_mm,
        equipment.sensor_height_mm,
    )
    min_fov_arcmin = min(fov_width_deg, fov_height_deg) * 60.0
    ratio = major_arcmin / min_fov_arcmin
    if equipment.eyepiece_focal_mm is not None:
        if ratio > 1:
            return 1.0 / ratio, "too_tight"
        return 1.0, "tight" if ratio > 0.95 else "good"
    rotation = optimal_rotation(
        fov_width_deg, fov_height_deg, major_arcmin, minor_arcmin, position_angle_deg,
    )
    if rotation is not None:
        ratio = rotation.field_fraction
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
    weather_quality: NightRating | Literal["unknown"],
) -> NightRating | Literal["unknown"]:
    if dark_minutes == 0:
        return "poor"
    if weather_quality == "unknown":
        return "unknown"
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
    elif moon_peak_altitude_deg > 0:
        score -= moon_fraction * 5.0
    if weather_quality in ("fair", "poor"):
        score = min(score, 59.0)
    return _rating_from_score(score)


def _rating_from_score(score: float) -> NightRating:
    if score >= 80.0:
        return "excellent"
    if score >= 60.0:
        return "good"
    if score >= 40.0:
        return "fair"
    return "poor"
