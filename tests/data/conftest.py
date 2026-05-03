"""Fixtures scoped to tests/data/."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

import nadir.data.opennc.loader as _loader_module
from nadir.data.opennc.loader import load_opennc

_MINI_CSV = (
    Path(__file__).parent.parent / "fixtures" / "opennc" / "opennc_mini.csv"
)


@pytest.fixture()
def mini_opennc(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Redirect the loader to the 30-row mini fixture and clear the LRU cache."""
    load_opennc.cache_clear()
    monkeypatch.setattr(_loader_module, "_OPENNC_PATH", _MINI_CSV)
    yield
    load_opennc.cache_clear()
