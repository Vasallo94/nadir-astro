"""Open-Meteo hourly weather forecast feed for night planning."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from nadir.core.weather.schemas import ForecastWindow, WeatherPoint
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import FeedParseError
from nadir.feeds.http import finite_number, get_json

_BASE_URL = "https://api.open-meteo.com/v1/forecast"
_TIMEOUT_SECONDS = 10.0
_CACHE_SECONDS = 1800.0
_HOURLY_FIELDS = (
    "temperature_2m,relative_humidity_2m,cloud_cover,wind_speed_10m,"
    "dew_point_2m,wind_speed_250hPa"
)


@ttl_cached(seconds=_CACHE_SECONDS)
async def get_hourly_forecast(
    latitude: float,
    longitude: float,
    *,
    start: datetime,
    end: datetime,
    client: httpx.AsyncClient | None = None,
) -> ForecastWindow:
    """Return hourly forecast points for a UTC window at a given site.

    The upstream request fetches whole UTC dates from Open-Meteo and then
    keeps hourly bins overlapping the half-open window ``[start, end)``.
    """
    start_utc = _to_utc(start)
    end_utc = _to_utc(end)
    if end_utc <= start_utc:
        raise ValueError("end must be later than start")

    owned = client is None
    c = client or httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    try:
        payload = await get_json(
            c, "Open-Meteo forecast", _BASE_URL,
            params=httpx.QueryParams(
                latitude=latitude, longitude=longitude, hourly=_HOURLY_FIELDS,
                timezone="UTC", start_date=start_utc.date().isoformat(),
                end_date=end_utc.date().isoformat(),
            ),
        )
    finally:
        if owned:
            await c.aclose()

    return _parse(payload, latitude, longitude, start_utc, end_utc)


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("datetime inputs must be timezone-aware")
    return value.astimezone(UTC)


def _parse(
    payload: Any,
    latitude: float,
    longitude: float,
    start_utc: datetime,
    end_utc: datetime,
) -> ForecastWindow:
    if not isinstance(payload, dict):
        raise FeedParseError(
            f"Open-Meteo forecast payload must be a JSON object, got "
            f"{type(payload).__name__}"
        )
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise FeedParseError("Open-Meteo forecast payload missing 'hourly' object")

    times = _expect_list(hourly, "time")
    temps = _expect_list(hourly, "temperature_2m")
    humidity = _expect_list(hourly, "relative_humidity_2m")
    cloud_cover = _expect_list(hourly, "cloud_cover")
    wind = _expect_list(hourly, "wind_speed_10m")
    lengths = {len(times), len(temps), len(humidity), len(cloud_cover), len(wind)}
    if len(lengths) != 1:
        raise FeedParseError("Open-Meteo forecast hourly arrays must have equal length")

    points: list[WeatherPoint] = []
    for i, time_raw in enumerate(times):
        observed_at = _parse_utc_timestamp(time_raw)
        if observed_at >= end_utc or observed_at + timedelta(hours=1) <= start_utc:
            continue
        if points and observed_at < points[-1].observed_at + timedelta(hours=1):
            raise FeedParseError("Open-Meteo forecast hours overlap or are out of order")
        try:
            upper_wind = _optional_value(hourly, "wind_speed_250hPa", i, len(times))
            if upper_wind is not None and upper_wind < 0:
                upper_wind = None
            points.append(
                WeatherPoint(
                    observed_at=observed_at,
                    temperature_c=finite_number(temps[i]),
                    relative_humidity_pct=finite_number(humidity[i]),
                    cloud_cover_pct=finite_number(cloud_cover[i]),
                    wind_speed_kph=finite_number(wind[i]),
                    dew_point_c=_optional_value(hourly, "dew_point_2m", i, len(times)),
                    wind_250hpa_kph=upper_wind,
                )
            )
        except (TypeError, ValueError):
            raise FeedParseError("Open-Meteo forecast hourly point is invalid") from None

    if not points:
        raise FeedParseError("Open-Meteo forecast returned no points in the requested window")

    return ForecastWindow(
        latitude=latitude,
        longitude=longitude,
        start_utc=start_utc,
        end_utc=end_utc,
        generated_at=datetime.now(UTC),
        points=points,
    )


def _optional_value(hourly: dict[str, Any], key: str, index: int, size: int) -> float | None:
    """Keep the base forecast when a supplemental series is absent or misaligned."""
    values = hourly.get(key)
    if not isinstance(values, list) or len(values) != size:
        return None
    try:
        return finite_number(values[index])
    except FeedParseError:
        return None


def _expect_list(hourly: dict[str, Any], key: str) -> list[Any]:
    value = hourly.get(key)
    if not isinstance(value, list) or not value:
        raise FeedParseError(
            f"Open-Meteo forecast payload missing non-empty hourly '{key}' array"
        )
    return value


def _parse_utc_timestamp(raw: Any) -> datetime:
    if not isinstance(raw, str):
        raise FeedParseError(f"Forecast time must be a string, got {type(raw).__name__}")
    try:
        stamp = datetime.fromisoformat(raw)
        return stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp.astimezone(UTC)
    except ValueError:
        raise FeedParseError("Invalid forecast timestamp") from None
