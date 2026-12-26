"""Typed errors for the feeds layer.

Every feed function must translate raw transport or parsing failures into one
of these classes. ``httpx`` exceptions should never escape the feeds boundary.
"""

from __future__ import annotations


class FeedError(Exception):
    """Base class for all feeds-layer errors."""


class FeedUnavailableError(FeedError):
    """The upstream service is unreachable, timed out, or returned 5xx."""


class FeedParseError(FeedError):
    """The upstream returned data we could not parse into the declared schema."""


class PlaceNotFoundError(FeedParseError):
    """A valid geocoding response contained no matches."""


class FeedRateLimitedError(FeedError):
    """The upstream signalled rate-limiting (HTTP 429 or documented equivalent)."""
