"""Tests for nadir.data.featured (seasonal featured target lists)."""

from __future__ import annotations

import collections.abc

import pytest

from nadir.data.featured import SeasonName, featured_for_season, load_featured
from nadir.data.opennc.loader import load_opennc

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=False)
def _clear_featured_cache() -> collections.abc.Generator[None, None, None]:
    """Clear the featured LRU cache before and after each test."""
    load_featured.cache_clear()
    yield
    load_featured.cache_clear()


# ---------------------------------------------------------------------------
# Structural tests
# ---------------------------------------------------------------------------


def test_all_seasons_present(_clear_featured_cache: None) -> None:
    """load_featured() must return all four season keys."""
    data = load_featured()
    assert set(data.keys()) == {"spring", "summer", "autumn", "winter"}


def test_each_season_has_at_least_10_targets(_clear_featured_cache: None) -> None:
    """Each season must contain at least 10 featured targets."""
    data = load_featured()
    for season, ids in data.items():
        assert len(ids) >= 10, (
            f"Season {season!r} has only {len(ids)} targets (minimum 10 required)"
        )


def test_each_season_ids_are_strings(_clear_featured_cache: None) -> None:
    """All IDs in every season must be non-empty strings."""
    data = load_featured()
    for season, ids in data.items():
        for id_ in ids:
            assert isinstance(id_, str) and id_, (
                f"Season {season!r} contains a non-string or empty ID: {id_!r}"
            )


def test_no_duplicate_ids_within_season(_clear_featured_cache: None) -> None:
    """Each season must not contain duplicate IDs."""
    data = load_featured()
    for season, ids in data.items():
        seen: set[str] = set()
        for id_ in ids:
            assert id_ not in seen, (
                f"Season {season!r} has duplicate ID: {id_!r}"
            )
            seen.add(id_)


def test_only_far_southern_ids_repeat_across_seasons(_clear_featured_cache: None) -> None:
    """Objects south of -40 degrees stay up for months in the south. Others may not repeat."""
    from collections import Counter

    counts = Counter(id_ for ids in load_featured().values() for id_ in ids)
    catalog = load_opennc()
    repeated = {id_ for id_, count in counts.items() if count > 1}
    assert "NGC 3372" in repeated
    assert {id_ for id_ in repeated if catalog[id_].dec_deg > -40} == set()


# ---------------------------------------------------------------------------
# Real-catalog roundtrip (uses the real bundled CSV, not the mini fixture)
# ---------------------------------------------------------------------------


def test_all_ids_resolve_in_opennc(_clear_featured_cache: None) -> None:
    """Every ID in featured.toml must be resolvable in the shipped OpenNGC catalog.

    This test loads the real production catalog (not the mini fixture) to ensure
    that featured.toml does not drift from the bundled opennc.csv.
    """
    data = load_featured()
    catalog = load_opennc()

    missing: list[tuple[str, str]] = []
    for season, ids in data.items():
        for id_ in ids:
            if id_ not in catalog:
                missing.append((season, id_))

    assert missing == [], (
        f"The following featured IDs are not in the OpenNGC catalog: {missing}"
    )


# ---------------------------------------------------------------------------
# featured_for_season API
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("season", ["spring", "summer", "autumn", "winter"])
def test_featured_for_season_returns_tuple(
    _clear_featured_cache: None, season: SeasonName
) -> None:
    """featured_for_season() returns a tuple for each valid season."""
    ids = featured_for_season(season)
    assert isinstance(ids, tuple)
    assert len(ids) > 0


def test_featured_for_season_invalid_raises(_clear_featured_cache: None) -> None:
    """featured_for_season() must raise KeyError for an invalid season name."""
    with pytest.raises(KeyError):
        featured_for_season("monsoon")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "invalid",
    ["SPRING", "Spring", "spr", "", "  spring  ", "fall"],
)
def test_featured_for_season_invalid_variants_raise(
    _clear_featured_cache: None, invalid: str
) -> None:
    """Non-canonical season names must raise KeyError."""
    with pytest.raises(KeyError):
        featured_for_season(invalid)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# load_featured is cached (idempotent)
# ---------------------------------------------------------------------------


def test_load_featured_returns_same_object(_clear_featured_cache: None) -> None:
    """Calling load_featured() twice must return the same object (lru_cache)."""
    result1 = load_featured()
    result2 = load_featured()
    assert result1 is result2
