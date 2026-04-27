"""Project-wide test fixtures.

Cache isolation runs for every test (not only ``tests/feeds/``): the MCP
integration tests under ``tests/`` exercise feed-backed tools through the
public API and would otherwise see stale cached values from earlier feed
tests.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from nadir.feeds.cache import clear_all_caches


@pytest.fixture(autouse=True)
def _reset_feed_caches() -> Iterator[None]:
    """Clear every TTL cache before each test to guarantee isolation."""
    clear_all_caches()
    yield
