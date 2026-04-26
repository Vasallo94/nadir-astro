"""Composer feed: combines Nominatim (name -> lat/lon) and Open-Meteo (lat/lon -> elevation).

Atomic from the consumer's perspective — one call returns a fully-populated
Location. If the elevation lookup fails, the Location is returned with
elevation_m=0.0 and a warning is logged; Nominatim failures propagate as-is.
"""

from __future__ import annotations

import logging

import httpx

from nadir.core.schemas import Location
from nadir.feeds import nominatim, open_meteo
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import FeedError

_logger = logging.getLogger(__name__)
_CACHE_SECONDS = 86400.0


@ttl_cached(seconds=_CACHE_SECONDS)
async def resolve_place(
    query: str, *, client: httpx.AsyncClient | None = None
) -> Location:
    """Geocode ``query`` and augment the result with real elevation.

    Args:
        query: Place name passed to Nominatim, e.g. ``"Mahón"``.
        client: Optional injected ``httpx.AsyncClient``.

    Returns:
        A :class:`Location` with elevation populated by Open-Meteo when the
        elevation lookup succeeds, otherwise ``elevation_m=0.0`` and a warning
        is logged.

    Raises:
        FeedError: Any failure of the underlying Nominatim call propagates
            (FeedParseError / FeedRateLimitedError / FeedUnavailableError).
    """
    loc = await nominatim.geocode(query, client=client)
    try:
        elevation = await open_meteo.get_elevation(
            loc.latitude, loc.longitude, client=client
        )
    except FeedError as exc:
        _logger.warning(
            "Open-Meteo elevation lookup failed for %s (lat=%.4f, lon=%.4f); "
            "falling back to elevation_m=0.0: %s",
            loc.name,
            loc.latitude,
            loc.longitude,
            exc,
        )
        return loc
    return loc.model_copy(update={"elevation_m": elevation})
