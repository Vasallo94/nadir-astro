"""Safe recovery guidance for MCP calls that require a live feed."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastmcp.exceptions import ToolError

from nadir.feeds.errors import FeedError, FeedParseError, FeedRateLimitedError, PlaceNotFoundError


@contextmanager
def feed_errors(*, place: bool = False) -> Iterator[None]:
    """Expose stable error codes without returning provider or request details."""
    try:
        yield
    except FeedError as exc:
        if isinstance(exc, PlaceNotFoundError):
            message = "PLACE_NOT_FOUND: Specify the town and country."
        elif isinstance(exc, FeedRateLimitedError):
            message = "FEED_RATE_LIMITED: Wait before retrying."
        elif isinstance(exc, FeedParseError):
            message = "FEED_INVALID_DATA: Provider returned unusable data. Try again later."
        else:
            message = "FEED_UNAVAILABLE: Provider could not be reached. Try again later."
        if place:
            message += " Alternatively, pass name, latitude and longitude directly to the planner."
        raise ToolError(message) from None
