"""External-data fetchers for Nadir (I/O lives here; core stays pure)."""

from __future__ import annotations

from nadir.feeds import nominatim, open_meteo, places
from nadir.feeds.base import Feed
from nadir.feeds.cache import clear_all_caches, ttl_cached
from nadir.feeds.errors import (
    FeedError,
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

__all__ = [
    "Feed",
    "FeedError",
    "FeedParseError",
    "FeedRateLimitedError",
    "FeedUnavailableError",
    "clear_all_caches",
    "nominatim",
    "open_meteo",
    "places",
    "ttl_cached",
]
