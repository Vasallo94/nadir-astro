"""Open-Meteo elevation feed.

Maps (latitude, longitude) -> elevation in metres above sea level.
Open-Meteo is free, requires no API key, and has generous rate limits;
we still cache 24h since elevations are effectively immutable.
"""

from __future__ import annotations

from typing import Any

import httpx

from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

_BASE_URL = "https://api.open-meteo.com/v1/elevation"
_TIMEOUT_SECONDS = 10.0
_CACHE_SECONDS = 86400.0


@ttl_cached(seconds=_CACHE_SECONDS)
async def get_elevation(
    latitude: float,
    longitude: float,
    *,
    client: httpx.AsyncClient | None = None,
) -> float:
    """Return the elevation in metres above sea level at (lat, lon).

    Raises:
        FeedParseError: Response missing the ``elevation`` array or it is empty.
        FeedRateLimitedError: 429 from Open-Meteo.
        FeedUnavailableError: Any other transport failure.
    """
    owned = client is None
    c = client or httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    try:
        try:
            response = await c.get(
                _BASE_URL,
                params={"latitude": latitude, "longitude": longitude},
            )
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Open-Meteo unreachable: {exc}"
            ) from exc

        if response.status_code == 429:
            raise FeedRateLimitedError("Open-Meteo rate-limited")
        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Open-Meteo returned {response.status_code}"
            ) from exc

        payload = response.json()
    finally:
        if owned:
            await c.aclose()

    return _parse(payload)


def _parse(payload: Any) -> float:
    if not isinstance(payload, dict):
        raise FeedParseError(
            f"Open-Meteo payload must be a JSON object, got {type(payload).__name__}"
        )
    elevation = payload.get("elevation")
    if not isinstance(elevation, list) or not elevation:
        raise FeedParseError(
            "Open-Meteo payload missing non-empty 'elevation' array"
        )
    try:
        return float(elevation[0])
    except (ValueError, TypeError) as exc:
        raise FeedParseError(
            f"Open-Meteo elevation[0] is not a float: {exc}"
        ) from exc
