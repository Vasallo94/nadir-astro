"""Tests for first-class filter profile entries."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.profile import store
from nadir.profile.schemas import FilterEntry


def _now() -> datetime:
    return datetime(2026, 6, 11, 12, 0, tzinfo=UTC)


def test_filter_entry_accepts_dual_band_osc_filter() -> None:
    entry = FilterEntry(
        slug="optolong-l-extreme",
        name="Optolong L-eXtreme",
        filter_type="dual-band",
        compatible_modes=["imaging"],
        compatible_sensors=["osc"],
        bands=["ha", "oiii"],
        bandwidth_nm=7.0,
        notes="Good for emission nebulae with OSC cameras.",
        created_at=_now(),
    )

    assert entry.filter_type == "dual-band"
    assert entry.bands == ["ha", "oiii"]


def test_filter_entry_rejects_empty_bands_for_dual_band() -> None:
    with pytest.raises(ValueError, match="requires at least one band"):
        FilterEntry(
            slug="bad-dual",
            name="Bad Dual",
            filter_type="dual-band",
            compatible_modes=["imaging"],
            compatible_sensors=["osc"],
            bands=[],
            created_at=_now(),
        )


def test_save_load_remove_filter_roundtrip(isolated_profile: Path) -> None:
    entry = FilterEntry(
        slug="uv-ir-cut",
        name="UV/IR Cut",
        filter_type="broadband",
        compatible_modes=["imaging"],
        compatible_sensors=["osc", "mono"],
        bands=[],
        created_at=_now(),
    )

    store.save_filter(entry)
    assert store.load_filters()["uv-ir-cut"] == entry

    removed = store.remove_filter("uv-ir-cut")
    assert removed == entry
    assert store.load_filters() == {}
