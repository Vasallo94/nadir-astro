"""Project-wide test fixtures.

Cache isolation runs for every test (not only ``tests/feeds/``): the MCP
integration tests under ``tests/`` exercise feed-backed tools through the
public API and would otherwise see stale cached values from earlier feed
tests.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

import nadir.data.opennc.loader as _loader_module
from nadir.data.opennc.loader import _load_opennc_lowercase, load_opennc
from nadir.feeds.cache import clear_all_caches

_MINI_CSV = Path(__file__).parent / "fixtures" / "opennc" / "opennc_mini.csv"


@pytest.fixture(autouse=True)
def _reset_feed_caches() -> Iterator[None]:
    """Clear every TTL cache before each test to guarantee isolation."""
    clear_all_caches()
    yield


@pytest.fixture()
def mini_opennc(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Redirect the OpenNGC loader to the 30-row mini fixture and clear the LRU caches."""
    load_opennc.cache_clear()
    _load_opennc_lowercase.cache_clear()
    monkeypatch.setattr(_loader_module, "_OPENNC_PATH", _MINI_CSV)
    yield
    load_opennc.cache_clear()
    _load_opennc_lowercase.cache_clear()
