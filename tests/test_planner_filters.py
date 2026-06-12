"""Tests for planner filter resolution and target compatibility semantics."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import pytest

from nadir.core.schemas import DeepSkyTarget
from nadir.planner.filters import (
    filter_score_adjustment,
    filter_score_adjustment_for_specs,
    resolve_filter_specs,
)
from nadir.profile import store
from nadir.profile.schemas import FilterEntry


@pytest.fixture()
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Route profile I/O to a per-test temp directory."""
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


def _target(subtype: Literal[
    "galaxy",
    "open_cluster",
    "globular_cluster",
    "emission_nebula",
    "planetary_nebula",
    "reflection_nebula",
    "dark_nebula",
    "double_star",
    "asterism",
    "supernova_remnant",
    "other",
]) -> DeepSkyTarget:
    return DeepSkyTarget(
        name=subtype.replace("_", " ").title(),
        canonical_id=f"TEST {subtype}",
        subtype=subtype,
        ra_deg=10.0,
        dec_deg=20.0,
    )


def test_resolve_filter_specs_returns_builtin_dual_band() -> None:
    specs = resolve_filter_specs(["dual-band"])

    assert len(specs) == 1
    assert specs[0].slug == "dual-band"
    assert specs[0].filter_type == "dual-band"
    assert specs[0].bands == ("ha", "oiii")


def test_resolve_filter_specs_builtin_tri_band_includes_h_beta() -> None:
    specs = resolve_filter_specs(["tri-band"])

    assert len(specs) == 1
    assert "hb" in specs[0].bands


def test_resolve_filter_specs_canonicalizes_legacy_aliases() -> None:
    specs = resolve_filter_specs(["duoband", "h-alpha"])

    assert [spec.slug for spec in specs] == ["dual-band", "ha"]


def test_resolve_filter_specs_prefers_saved_filter_over_builtin(
    isolated_profile: Path,
) -> None:
    del isolated_profile
    store.save_filter(
        FilterEntry(
            slug="my-ha",
            name="My Ha",
            filter_type="narrowband",
            compatible_modes=["imaging"],
            compatible_sensors=["mono"],
            bands=["ha"],
            bandwidth_nm=3.0,
            created_at=datetime(2026, 6, 12, 8, 0, tzinfo=UTC),
        )
    )

    specs = resolve_filter_specs(["my-ha"])

    assert len(specs) == 1
    assert specs[0].slug == "my-ha"
    assert specs[0].name == "My Ha"
    assert specs[0].bandwidth_nm == 3.0
    assert specs[0].bands == ("ha",)


def test_filter_score_adjustment_boosts_emission_nebula_with_saved_h_beta(
    isolated_profile: Path,
) -> None:
    del isolated_profile
    store.save_filter(
        FilterEntry(
            slug="my-hb",
            name="My H-beta",
            filter_type="narrowband",
            compatible_modes=["imaging"],
            compatible_sensors=["mono"],
            bands=["hb"],
            bandwidth_nm=5.0,
            created_at=datetime(2026, 6, 12, 8, 0, tzinfo=UTC),
        )
    )

    adjustment, reasons, warnings = filter_score_adjustment(
        _target("emission_nebula"),
        ["my-hb"],
    )

    assert adjustment > 0.0
    assert any("my-hb" in reason and "HB" in reason for reason in reasons)
    assert warnings == []


def test_filter_score_adjustment_boosts_emission_nebula_with_dual_band() -> None:
    adjustment, reasons, warnings = filter_score_adjustment(
        _target("emission_nebula"),
        ["dual-band"],
    )

    assert adjustment > 0.0
    assert any("dual-band" in reason and "filter" in reason for reason in reasons)
    assert warnings == []


def test_filter_score_adjustment_for_specs_uses_preresolved_filters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    specs = resolve_filter_specs(["dual-band"])
    monkeypatch.setattr(
        store,
        "load_filters",
        pytest.fail,
    )

    adjustment, reasons, warnings = filter_score_adjustment_for_specs(
        _target("emission_nebula"),
        specs,
    )

    assert adjustment > 0.0
    assert any("dual-band" in reason and "filter" in reason for reason in reasons)
    assert warnings == []


def test_filter_score_adjustment_penalizes_galaxy_with_dual_band() -> None:
    adjustment, reasons, warnings = filter_score_adjustment(
        _target("galaxy"),
        ["dual-band"],
    )

    assert adjustment < 0.0
    assert reasons == []
    assert any("galaxies" in warning for warning in warnings)


def test_filter_score_adjustment_keeps_broadband_neutral_for_galaxies() -> None:
    adjustment, reasons, warnings = filter_score_adjustment(
        _target("galaxy"),
        ["uv-ir-cut"],
    )

    assert adjustment == 0.0
    assert reasons == []
    assert warnings == []
