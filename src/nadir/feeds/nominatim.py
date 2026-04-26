"""Nominatim (OpenStreetMap) geocoding feed.

Resolves a place name to a Location. Elevation is left at the schema default
(0.0); the composer in feeds/places.py augments with Open-Meteo. Per
Nominatim's TOS we send a descriptive User-Agent and cache aggressively
(24h) to stay well below the 1 req/s rate limit.
"""

from __future__ import annotations

from importlib.metadata import version
from typing import Any

import httpx

from nadir.core.schemas import Location
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

try:
    _PKG_VERSION = version("nadir-astro")
except Exception:  # pragma: no cover - editable installs without metadata
    _PKG_VERSION = "0.0.0"

_BASE_URL = "https://nominatim.openstreetmap.org/search"
_TIMEOUT_SECONDS = 10.0
_CACHE_SECONDS = 86400.0
_USER_AGENT = f"nadir-astro/{_PKG_VERSION} (+https://github.com/nadir-astro)"


@ttl_cached(seconds=_CACHE_SECONDS)
async def geocode(
    query: str, *, client: httpx.AsyncClient | None = None
) -> Location:
    """Resolve a place name to a Location (without elevation).

    Args:
        query: Name of the place, e.g. ``"Mahón"`` or ``"Mahón, España"``.
        client: Optional injected ``httpx.AsyncClient`` (tests, connection reuse).

    Returns:
        A :class:`Location` with ``elevation_m=0.0``. The composer in
        ``feeds.places.resolve_place`` augments elevation via Open-Meteo.

    Raises:
        FeedParseError: Empty result or response missing ``display_name`` /
            ``lat`` / ``lon`` fields.
        FeedRateLimitedError: 429 from Nominatim.
        FeedUnavailableError: Any other transport failure.
    """
    owned = client is None
    c = client or httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    try:
        try:
            response = await c.get(
                _BASE_URL,
                params={"q": query, "format": "json", "limit": 1},
                headers={"User-Agent": _USER_AGENT},
            )
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Nominatim unreachable: {exc}"
            ) from exc

        if response.status_code == 429:
            raise FeedRateLimitedError(f"Nominatim rate-limited for query={query!r}")
        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Nominatim returned {response.status_code}"
            ) from exc

        payload = response.json()
    finally:
        if owned:
            await c.aclose()

    return _parse(query, payload)


def _parse(query: str, payload: Any) -> Location:
    if not isinstance(payload, list):
        raise FeedParseError(
            f"Nominatim payload must be a JSON array, got {type(payload).__name__}"
        )
    if not payload:
        raise FeedParseError(f"Nominatim returned no result for query={query!r}")
    first = payload[0]
    if not isinstance(first, dict):
        raise FeedParseError(
            f"Nominatim entry must be a dict, got {type(first).__name__}"
        )
    try:
        return Location(
            name=str(first["display_name"]),
            latitude=float(first["lat"]),
            longitude=float(first["lon"]),
            elevation_m=0.0,
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise FeedParseError(
            f"Nominatim payload missing or malformed: {exc}"
        ) from exc
