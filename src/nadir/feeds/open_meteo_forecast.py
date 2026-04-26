"""Open-Meteo hourly weather forecast feed for night planning."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from nadir.core.weather.schemas import ForecastWindow, WeatherPoint
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

_BASE_URL = "https://api.open-meteo.com/v1/forecast"
_TIMEOUT_SECONDS = 10.0
_CACHE_SECONDS = 1800.0
_HOURLY_FIELDS = (
    "temperature_2m,relative_humidity_2m,cloud_cover,wind_speed_10m"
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
    filters the response to the requested half-open window ``[start, end]``.
    """
    start_utc = _to_utc(start)
    end_utc = _to_utc(end)
    if end_utc <= start_utc:
        raise ValueError("end must be later than start")

    owned = client is None
    c = client or httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    try:
        try:
            response = await c.get(
                _BASE_URL,
                params={
                    "latitude": latitude,
                    "longitude": longitude,
                    "hourly": _HOURLY_FIELDS,
                    "timezone": "UTC",
                    "start_date": start_utc.date().isoformat(),
                    "end_date": end_utc.date().isoformat(),
                },
            )
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Open-Meteo forecast unreachable: {exc}"
            ) from exc

        if response.status_code == 429:
            raise FeedRateLimitedError("Open-Meteo forecast rate-limited")
        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Open-Meteo forecast returned {response.status_code}"
            ) from exc
        payload = response.json()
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
    for time_raw, temp_raw, humidity_raw, cloud_raw, wind_raw in zip(
        times,
        temps,
        humidity,
        cloud_cover,
        wind,
        strict=True,
    ):
        observed_at = _parse_utc_timestamp(time_raw)
        if not (start_utc <= observed_at <= end_utc):
            continue
        try:
            points.append(
                WeatherPoint(
                    observed_at=observed_at,
                    temperature_c=float(temp_raw),
                    relative_humidity_pct=float(humidity_raw),
                    cloud_cover_pct=float(cloud_raw),
                    wind_speed_kph=float(wind_raw),
                )
            )
        except (TypeError, ValueError) as exc:
            raise FeedParseError(
                f"Open-Meteo forecast hourly point is invalid: {exc}"
            ) from exc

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
    normalized = raw if raw.endswith("+00:00") else f"{raw}+00:00"
    try:
        return datetime.fromisoformat(normalized).astimezone(UTC)
    except ValueError as exc:
        raise FeedParseError(f"Invalid forecast timestamp {raw!r}: {exc}") from exc
