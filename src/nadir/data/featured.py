"""Seasonal featured target lists for Nadir.

Loads ``featured.toml`` (bundled with the package) on first call and caches
the result for the process lifetime.  Exposes helpers to retrieve the list of
canonical IDs for a given season.

Season definitions (northern hemisphere, v0)
--------------------------------------------
* **spring** -- March / April / May, RA ~10h-14h.
  Ursa Major galaxies, Virgo cluster, Leo, Coma, Canes Venatici.
* **summer** -- June / July / August, RA ~16h-20h.
  Sagittarius/Scorpius star-forming core, Hercules, Lyra, Vulpecula.
* **autumn** -- September / October / November, RA ~22h-03h.
  Andromeda, Triangulum, Perseus, Cassiopeia, Pegasus, Cygnus.
* **winter** -- December / January / February, RA ~04h-08h.
  Orion, Taurus, Auriga, Gemini, Monoceros, Canis Major.

Note: southern-hemisphere observers should swap spring↔autumn and
summer↔winter.  A hemisphere-aware variant is deferred to a later sprint.

Usage
-----
::

    from nadir.data.featured import featured_for_season, load_featured

    ids = featured_for_season("spring")   # tuple[str, ...] of canonical IDs
    all_ = load_featured()                # dict[SeasonName, tuple[str, ...]]
"""

from __future__ import annotations

import tomllib
from functools import lru_cache
from importlib.resources import files
from typing import Literal

# ---------------------------------------------------------------------------
# Type alias
# ---------------------------------------------------------------------------

SeasonName = Literal["spring", "summer", "autumn", "winter"]

# ---------------------------------------------------------------------------
# Module-level path — tests can monkeypatch this before calling load_featured()
# ---------------------------------------------------------------------------

_FEATURED_PATH = files("nadir.data") / "featured.toml"

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def load_featured() -> dict[SeasonName, tuple[str, ...]]:
    """Parse the bundled ``featured.toml`` and return a mapping by season.

    The returned dict contains exactly four keys — ``"spring"``, ``"summer"``,
    ``"autumn"``, ``"winter"`` — each mapping to a tuple of canonical OpenNGC
    IDs (e.g. ``"NGC 5194"``, ``"M 45"``).

    Returns:
        ``dict[SeasonName, tuple[str, ...]]`` with one entry per season.

    Raises:
        ValueError: If the TOML is missing a required season section.
    """
    path = str(_FEATURED_PATH)
    with open(path, "rb") as fh:
        raw: dict[str, object] = tomllib.load(fh)

    seasons: tuple[SeasonName, ...] = ("spring", "summer", "autumn", "winter")
    result: dict[SeasonName, tuple[str, ...]] = {}
    for season in seasons:
        if season not in raw:
            raise ValueError(
                f"featured.toml is missing the [{season}] section"
            )
        section = raw[season]
        if not isinstance(section, dict) or "ids" not in section:
            raise ValueError(
                f"featured.toml [{season}] section must have an 'ids' key"
            )
        ids_raw = section["ids"]
        if not isinstance(ids_raw, list):
            raise ValueError(
                f"featured.toml [{season}].ids must be a list, got {type(ids_raw)}"
            )
        result[season] = tuple(str(id_) for id_ in ids_raw)

    return result


def featured_for_season(season: SeasonName) -> tuple[str, ...]:
    """Return the featured target IDs for *season*.

    Args:
        season: One of ``"spring"``, ``"summer"``, ``"autumn"``, ``"winter"``.

    Returns:
        Tuple of canonical OpenNGC IDs (non-empty).

    Raises:
        KeyError: If *season* is not a valid season name.
    """
    data = load_featured()
    # Intentional KeyError for invalid season (per spec).
    return data[season]
