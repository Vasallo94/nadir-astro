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
from nadir.core.schemas import Equipment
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


@pytest.fixture()
def newton_200_f5_asi533() -> Equipment:
    """Newton 200/1000 with ASI533MC — pixel scale ~0.78 arcsec/px, FOV ~14.8'x14.8'."""
    return Equipment(
        telescope="Newton 200/1000",
        focal_length_mm=1000.0,
        aperture_mm=200.0,
        camera="ASI533MC",
        pixel_um=3.76,
        sensor_width_mm=11.3,
        sensor_height_mm=11.3,
    )


@pytest.fixture()
def redcat_400mm_asi2600() -> Equipment:
    """RedCat 51 at 400 mm with ASI2600MC — pixel scale ~1.94 arcsec/px, FOV ~60.3'x40.3'."""
    return Equipment(
        telescope="RedCat 51",
        focal_length_mm=400.0,
        aperture_mm=51.0,
        camera="ASI2600MC",
        pixel_um=3.76,
        sensor_width_mm=23.5,
        sensor_height_mm=15.7,
    )
