"""Tests for nadir.data.aliases (folk-name alias loader)."""

from __future__ import annotations

import collections.abc

import pytest

from nadir.data.aliases import AliasEntry, _build_lookup_index, load_aliases, lookup_alias
from nadir.data.opennc.loader import load_opennc

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=False)
def _clear_alias_cache() -> collections.abc.Generator[None, None, None]:
    """Clear the alias LRU caches before and after each test."""
    load_aliases.cache_clear()
    _build_lookup_index.cache_clear()
    yield
    load_aliases.cache_clear()
    _build_lookup_index.cache_clear()


# ---------------------------------------------------------------------------
# Schema tests (no fixture needed)
# ---------------------------------------------------------------------------


def test_alias_entry_is_frozen() -> None:
    from pydantic import ValidationError

    entry = AliasEntry(
        key="andromeda",
        display_name="Andromeda Galaxy",
        members=("NGC 224",),
    )
    with pytest.raises(ValidationError):
        # Pydantic v2 frozen models raise ValidationError on attribute assignment
        entry.key = "changed"


def test_alias_entry_members_must_have_at_least_one() -> None:
    """members tuple must contain at least one element."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        AliasEntry(key="empty", display_name="Empty", members=())


# ---------------------------------------------------------------------------
# Singular alias lookup
# ---------------------------------------------------------------------------


def test_lookup_singular_alias(_clear_alias_cache: None) -> None:
    """Andromeda resolves to exactly one member: NGC 224."""
    entry = lookup_alias("andromeda")
    assert entry is not None
    assert entry.key == "andromeda"
    assert entry.members == ("NGC 224",)
    assert len(entry.members) == 1


# ---------------------------------------------------------------------------
# Group alias lookup
# ---------------------------------------------------------------------------


def test_lookup_group_alias(_clear_alias_cache: None) -> None:
    """Leo Triplet resolves to exactly three members."""
    entry = lookup_alias("leo_triplet")
    assert entry is not None
    assert entry.key == "leo_triplet"
    assert len(entry.members) == 3
    assert "NGC 3623" in entry.members
    assert "NGC 3627" in entry.members
    assert "NGC 3628" in entry.members


def test_lookup_markarian_chain_has_six_members(_clear_alias_cache: None) -> None:
    """Markarian's Chain resolves to six members."""
    entry = lookup_alias("markarian_chain")
    assert entry is not None
    assert len(entry.members) == 6


# ---------------------------------------------------------------------------
# Case-insensitive lookup (key AND display_name)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    [
        "Leo Triplet",
        "leo triplet",
        "LEO TRIPLET",
        "  LEO   TRIPLET  ",
        "leo_triplet",
        "LEO_TRIPLET",
        "Leo_Triplet",
    ],
)
def test_lookup_by_display_name_case_insensitive(
    _clear_alias_cache: None, query: str
) -> None:
    """All case/spacing variants of 'Leo Triplet' resolve to the same entry."""
    entry = lookup_alias(query)
    assert entry is not None, f"lookup_alias({query!r}) returned None"
    assert entry.key == "leo_triplet"


@pytest.mark.parametrize(
    "query",
    [
        "andromeda",
        "Andromeda",
        "ANDROMEDA",
        "Andromeda Galaxy",
        "andromeda galaxy",
        "ANDROMEDA GALAXY",
    ],
)
def test_lookup_andromeda_variants(_clear_alias_cache: None, query: str) -> None:
    """Both the key and the display name resolve for Andromeda."""
    entry = lookup_alias(query)
    assert entry is not None, f"lookup_alias({query!r}) returned None"
    assert entry.key == "andromeda"


# ---------------------------------------------------------------------------
# Unknown alias returns None
# ---------------------------------------------------------------------------


def test_lookup_returns_none_when_unknown(_clear_alias_cache: None) -> None:
    assert lookup_alias("unknown nebula") is None
    assert lookup_alias("") is None
    assert lookup_alias("xyz_unknown") is None


# ---------------------------------------------------------------------------
# All member IDs resolve in the shipped catalog
# ---------------------------------------------------------------------------


def test_all_member_ids_resolve_in_opennc(_clear_alias_cache: None) -> None:
    """Every member ID referenced in aliases.toml must exist in the OpenNGC catalog."""
    aliases = load_aliases()
    catalog = load_opennc()

    missing: list[tuple[str, str]] = []
    for key, entry in aliases.items():
        for member_id in entry.members:
            if member_id not in catalog:
                missing.append((key, member_id))

    assert missing == [], (
        f"The following alias member IDs are not in the OpenNGC catalog: {missing}"
    )


# ---------------------------------------------------------------------------
# load_aliases structure
# ---------------------------------------------------------------------------


def test_load_aliases_returns_all_entries(_clear_alias_cache: None) -> None:
    """Every indexed synonym resolves back to the same entry."""
    aliases = load_aliases()
    for entry in aliases.values():
        for synonym in entry.synonyms:
            assert lookup_alias(synonym) == entry


def test_load_aliases_keyed_by_section_name(_clear_alias_cache: None) -> None:
    """Keys in the returned dict match the TOML section names."""
    aliases = load_aliases()
    expected_keys = {
        "horsehead", "rosette_cluster", "rosette", "california", "flame",
        "christmas_tree", "pleiades", "orion_nebula",
        "andromeda",
        "pinwheel",
        "sombrero",
        "whirlpool",
        "ring_nebula",
        "eagle_nebula",
        "leo_triplet",
        "markarian_chain",
        "m81_group",
        "carina", "tarantula", "large_magellanic_cloud", "small_magellanic_cloud",
        "omega_centauri", "47_tucanae", "centaurus_a", "jewel_box", "southern_pleiades",
        "wishing_well", "southern_ring", "sculptor_galaxy", "pencil_nebula",
        "running_chicken",
    }
    assert set(aliases.keys()) == expected_keys


@pytest.mark.parametrize(
    ("name", "canonical_id"),
    [
        ("Carina Nebula", "NGC 3372"),
        ("Nebulosa de la Tarántula", "NGC 2070"),
        ("LMC", "ESO 056-115"),
        ("Pequeña Nube de Magallanes", "NGC 292"),
        ("Omega Centauri", "NGC 5139"),
        ("47 Tuc", "NGC 104"),
        ("Pléyades del Sur", "IC 2602"),
        ("Pléyades", "M 45"),
    ],
)
def test_popular_names_resolve(name: str, canonical_id: str) -> None:
    entry = lookup_alias(name)
    assert entry is not None
    assert entry.members == (canonical_id,)


def test_large_magellanic_cloud_position() -> None:
    cloud = load_opennc()["ESO 056-115"]
    # OpenNGC addendum: 05h23m34.5s, -69d45m22s.
    assert cloud.ra_deg == pytest.approx(80.89375)
    assert cloud.dec_deg == pytest.approx(-69.75611)
    assert cloud.angular_size_major_arcmin == 646.0
