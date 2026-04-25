"""Shared fixtures for feeds tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from nadir.feeds.cache import clear_all_caches


@pytest.fixture(autouse=True)
def _reset_feed_caches() -> Iterator[None]:
    """Clear every TTL cache before each feeds test to guarantee isolation."""
    clear_all_caches()
    yield
