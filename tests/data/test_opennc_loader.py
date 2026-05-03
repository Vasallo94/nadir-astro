"""Tests for nadir.data.opennc.loader."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from nadir.data.opennc.loader import (
    DSOSubtype,
    OpenNGCEntry,
    load_opennc,
    lookup_opennc,
)

# ---------------------------------------------------------------------------
# Schema tests (no fixture needed — standalone instantiation)
# ---------------------------------------------------------------------------


def test_opennc_entry_is_frozen() -> None:
    entry = OpenNGCEntry(
        id="NGC 224",
        canonical_id="NGC 224",
        aliases_in_catalog=("M 31",),
        object_type="galaxy",
        ra_deg=10.6847,
        dec_deg=41.2687,
        magnitude_v=3.4,
        angular_size_major_arcmin=190.0,
        angular_size_minor_arcmin=60.0,
        position_angle_deg=35.0,
        constellation="Andromeda",
    )
    with pytest.raises(ValidationError):
        entry.ra_deg = 0.0  # pydantic raises ValidationError at runtime; no mypy error


def test_opennc_entry_optional_fields_accept_none() -> None:
    entry = OpenNGCEntry(
        id="NGC 6960",
        canonical_id="NGC 6960",
        aliases_in_catalog=(),
        object_type="supernova_remnant",
        ra_deg=312.9667,
        dec_deg=30.7167,
        magnitude_v=None,
        angular_size_major_arcmin=None,
        angular_size_minor_arcmin=None,
        position_angle_deg=None,
        constellation=None,
    )
    assert entry.magnitude_v is None
    assert entry.constellation is None


# ---------------------------------------------------------------------------
# Loader + lookup tests (require mini_opennc fixture)
# ---------------------------------------------------------------------------


def test_load_opennc_dict_keyed_by_canonical(mini_opennc: None) -> None:
    """Dict keys preserve original casing; canonical_id is accessible directly."""
    catalog = load_opennc()
    assert len(catalog) > 0
    # Case-preserving: canonical_id is a key as-is
    assert "NGC 224" in catalog
    assert catalog["NGC 224"].canonical_id == "NGC 224"
    # Every key is either the canonical_id or one of the aliases (case-preserved)
    for key, entry in catalog.items():
        assert key == entry.canonical_id or key in entry.aliases_in_catalog


def test_lookup_canonical_id(mini_opennc: None) -> None:
    entry = lookup_opennc("NGC 224")
    assert entry is not None
    assert entry.canonical_id == "NGC 224"
    assert entry.object_type == "galaxy"


def test_lookup_messier_alias(mini_opennc: None) -> None:
    """M 31 should resolve to the same entry as NGC 224."""
    by_ngc = lookup_opennc("NGC 224")
    by_m = lookup_opennc("M 31")
    assert by_ngc is not None
    assert by_m is not None
    assert by_m is by_ngc


@pytest.mark.parametrize(
    "query,expected_canonical",
    [
        ("M31", "NGC 224"),
        ("M 31", "NGC 224"),
        ("Messier 31", "NGC 224"),
        ("messier  31", "NGC 224"),
        ("m31", "NGC 224"),
        ("  M 31  ", "NGC 224"),
        # NGC prefix spacing normalisation
        ("NGC224", "NGC 224"),
        # IC prefix spacing normalisation
        ("IC1396", "IC 1396"),
    ],
)
def test_lookup_normalizes_spacing(
    mini_opennc: None, query: str, expected_canonical: str
) -> None:
    """All spacing / casing variants resolve to the expected entry."""
    entry = lookup_opennc(query)
    assert entry is not None, f"lookup returned None for query {query!r}"
    assert entry.canonical_id == expected_canonical


def test_lookup_returns_none_when_unknown(mini_opennc: None) -> None:
    assert lookup_opennc("NGC 9999") is None
    assert lookup_opennc("") is None
    assert lookup_opennc("Unicorn Nebula") is None


def test_subtype_enum_values(mini_opennc: None) -> None:
    """All object_type values in the mini fixture are valid DSOSubtype literals."""
    valid: set[DSOSubtype] = {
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
    }
    catalog = load_opennc()
    seen_types: set[DSOSubtype] = {entry.object_type for entry in catalog.values()}
    for subtype in seen_types:
        assert subtype in valid, f"unexpected object_type: {subtype!r}"


def test_m31_magnitude_and_size(mini_opennc: None) -> None:
    """Andromeda magnitude and major axis must pass Task 4 range checks."""
    entry = lookup_opennc("M 31")
    assert entry is not None
    assert entry.magnitude_v is not None
    assert 3.0 <= entry.magnitude_v <= 4.0
    assert entry.angular_size_major_arcmin is not None
    assert entry.angular_size_major_arcmin > 100.0


# ---------------------------------------------------------------------------
# Real-CSV tests (no monkeypatch — loads the bundled opennc.csv directly)
# ---------------------------------------------------------------------------


def test_load_real_opennc_has_known_messier() -> None:
    """The bundled CSV must contain Andromeda with correct attributes.

    This test loads the real catalog without any monkeypatching, verifying
    that Task 4 has populated the CSV and that M31 round-trips correctly.
    """
    # Use a fresh cache call to avoid picking up the mini fixture from
    # earlier tests.  The lru_cache may already hold the real catalog if
    # prior tests have cleared the mini fixture; either way we need the
    # real-catalog entry.
    from importlib.resources import files as _res_files

    import nadir.data.opennc.loader as _loader_module
    from nadir.data.opennc.loader import _load_opennc_lowercase, load_opennc

    # Temporarily point to the real bundled CSV (bypasses any lingering
    # monkeypatch from the mini_opennc fixture in other test classes).
    real_path = _res_files("nadir.data.opennc") / "opennc.csv"
    original_path = _loader_module._OPENNC_PATH
    try:
        _loader_module._OPENNC_PATH = real_path
        load_opennc.cache_clear()
        _load_opennc_lowercase.cache_clear()
        entries = load_opennc()
    finally:
        _loader_module._OPENNC_PATH = original_path
        load_opennc.cache_clear()
        _load_opennc_lowercase.cache_clear()

    m31 = entries.get("NGC 224")
    assert m31 is not None
    assert "M 31" in m31.aliases_in_catalog
    assert m31.object_type == "galaxy"
    assert m31.magnitude_v is not None
    assert 3.0 <= m31.magnitude_v <= 4.0
    assert m31.angular_size_major_arcmin is not None
    assert m31.angular_size_major_arcmin > 100.0
