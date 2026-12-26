"""Folk-name aliases for the Nadir DSO catalog.

Loads ``aliases.toml`` (bundled with the package) on first call and caches the
result for the process lifetime.  Provides a case-insensitive lookup over both
the TOML section key (e.g. ``"leo_triplet"``) and the human-readable
``display_name`` (e.g. ``"Leo Triplet"``).

Normalisation rules for :func:`lookup_alias`:
* lower-case
* strip leading/trailing whitespace
* collapse runs of whitespace to a single space
* replace underscores with spaces (so ``"leo_triplet"`` == ``"leo triplet"``)

Both the section key *and* the display_name are indexed after applying those
rules, so all of the following resolve identically::

    "leo_triplet"  →  leo triplet
    "Leo Triplet"  →  leo triplet
    "LEO TRIPLET"  →  leo triplet
    "  LEO   TRIPLET  "  →  leo triplet
"""

from __future__ import annotations

import re
import tomllib
import unicodedata
from functools import lru_cache
from importlib.resources import files

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------


class AliasEntry(BaseModel):
    """One alias entry from ``aliases.toml``."""

    key: str
    """TOML section name (e.g. ``"leo_triplet"``)."""

    display_name: str
    """Human-readable name (e.g. ``"Leo Triplet"``)."""

    synonyms: tuple[str, ...] = ()
    members: tuple[str, ...] = Field(min_length=1)
    """Canonical OpenNGC IDs (e.g. ``("NGC 3623", "NGC 3627", "NGC 3628")``)."""

    model_config = ConfigDict(frozen=True)


# ---------------------------------------------------------------------------
# Module-level path — tests can monkeypatch this before calling load_aliases()
# ---------------------------------------------------------------------------

_ALIASES_PATH = files("nadir.data") / "aliases.toml"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalise_query(query: str) -> str:
    """Normalise a lookup query to a canonical lowercase-space form.

    Steps:
    1. Lower-case.
    2. Replace underscores with spaces.
    3. Strip leading/trailing whitespace.
    4. Collapse runs of whitespace to a single space.
    """
    decomposed = unicodedata.normalize("NFD", query.casefold())
    q = "".join(c for c in decomposed if not unicodedata.combining(c)).replace("_", " ")
    q = re.sub(r"\s+", " ", q).strip()
    return q


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def load_aliases() -> dict[str, AliasEntry]:
    """Parse the bundled ``aliases.toml`` and return a lookup dict.

    The dict is keyed by TOML section name (``"leo_triplet"``, ``"andromeda"``,
    etc.) — original casing preserved.  For case-insensitive lookup use
    :func:`lookup_alias`.

    Returns:
        Mapping from section key → :class:`AliasEntry`.

    Raises:
        ValueError: If the TOML is malformed or a required field is missing.
    """
    path = str(_ALIASES_PATH)
    with open(path, "rb") as fh:
        raw: dict[str, object] = tomllib.load(fh)

    result: dict[str, AliasEntry] = {}
    for key, value in raw.items():
        if not isinstance(value, dict):
            continue  # skip non-table top-level values (e.g. comments)
        entry = AliasEntry(
            key=key,
            display_name=str(value["display_name"]),
            synonyms=tuple(value.get("synonyms", ())),
            members=tuple(str(m) for m in value["members"]),
        )
        result[key] = entry

    return result


@lru_cache(maxsize=1)
def _build_lookup_index() -> dict[str, AliasEntry]:
    """Build a normalised lowercase index for case-insensitive lookups.

    Indexes both the section key and the display_name under the same
    normalisation rules so that ``"leo_triplet"``, ``"Leo Triplet"``, and
    ``"LEO TRIPLET"`` all map to the same entry.

    Built once from :func:`load_aliases` and cached independently.
    """
    index: dict[str, AliasEntry] = {}
    for key, entry in load_aliases().items():
        for name in (key, entry.display_name, *entry.synonyms):
            if index.setdefault(_normalise_query(name), entry) != entry:
                raise ValueError(f"Ambiguous catalog alias: {name!r}")
    return index


def lookup_alias(query: str) -> AliasEntry | None:
    """Case-insensitive lookup over alias keys and display names.

    Args:
        query: The alias to search for.  Can be the TOML section key
            (``"leo_triplet"``), the display name (``"Leo Triplet"``), or any
            spacing/casing variant.

    Returns:
        The matching :class:`AliasEntry`, or ``None`` if not found.
    """
    index = _build_lookup_index()
    return index.get(_normalise_query(query))
