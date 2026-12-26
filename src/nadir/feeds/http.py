"""Translate HTTP and JSON failures without copying request data into errors."""

import math
from typing import Any

import httpx

from nadir.feeds.errors import FeedParseError, FeedRateLimitedError, FeedUnavailableError


async def get_json(
    client: httpx.AsyncClient,
    provider: str,
    url: str,
    *,
    params: httpx.QueryParams | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    """Keep query strings, response bodies and transport details private."""
    try:
        response = await client.get(url, params=params, headers=headers)
    except httpx.HTTPError:
        raise FeedUnavailableError(f"{provider} unreachable") from None
    if response.status_code == 429:
        raise FeedRateLimitedError(f"{provider} rate-limited")
    if not response.is_success:
        raise FeedUnavailableError(f"{provider} returned HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError:
        raise FeedParseError(f"{provider} returned invalid JSON") from None


def finite_number(raw: object) -> float:
    """Parse provider JSON numbers or numeric strings without echoing the payload."""
    if isinstance(raw, bool) or not isinstance(raw, int | float | str):
        raise FeedParseError("Expected a numeric feed value")
    try:
        value = float(raw)
    except (ValueError, OverflowError):
        raise FeedParseError("Invalid numeric feed value") from None
    if not math.isfinite(value):
        raise FeedParseError("Expected a finite feed value")
    return value
