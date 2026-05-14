"""Filesystem layer for the Nadir user profile.

Today this module owns:
- Cross-platform resolution of the profile directory.
- File-level ``schema_version`` guard.
- Slug generation for entity names (brand/linguistic noise filtering,
  diacritic stripping, collision resolution).

Upcoming tasks will add atomic load/save with rolling ``.bak`` backups
(Task 5).
"""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

from platformdirs import user_config_dir

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def get_profile_dir() -> Path:
    """Return the directory holding the user's Nadir profile.

    Resolution order:
    1. ``NADIR_PROFILE_DIR`` environment variable (used by tests).
    2. ``platformdirs.user_config_dir("nadir")``.

    The directory is created on disk if it does not exist.
    """
    override = os.environ.get("NADIR_PROFILE_DIR")
    base = Path(override) if override else Path(user_config_dir("nadir"))
    base.mkdir(parents=True, exist_ok=True)
    return base


# ---------------------------------------------------------------------------
# Schema version
# ---------------------------------------------------------------------------

CURRENT_SCHEMA_VERSION = 1


class ProfileSchemaTooNewError(ValueError):
    """Raised when a profile file has a schema_version newer than this build."""


def _check_schema_version(filename: str, version: int) -> None:
    """Validate a file's schema_version against the build's supported range.

    Raises:
        ProfileSchemaTooNewError: ``version`` is newer than what this build
            understands.
        NotImplementedError: ``version`` is older — the first migration
            template will land in a future sprint.
    """
    if version > CURRENT_SCHEMA_VERSION:
        raise ProfileSchemaTooNewError(
            f"Profile file '{filename}' has schema_version={version}, "
            f"but this Nadir build only understands up to "
            f"{CURRENT_SCHEMA_VERSION}. Please update Nadir."
        )
    if version < CURRENT_SCHEMA_VERSION:
        raise NotImplementedError(
            f"Profile migration v{version} → v{CURRENT_SCHEMA_VERSION} "
            f"is not yet implemented (file: {filename})."
        )


# ---------------------------------------------------------------------------
# Slug generation
# ---------------------------------------------------------------------------

# Brand / manufacturer noise tokens stripped during slug generation. Lowercase.
_BRAND_NOISE: frozenset[str] = frozenset({
    "zwo", "sky-watcher", "skywatcher", "sky", "watcher",
    "gso", "celestron", "tele", "televue", "vue",
    "william", "optics", "askar", "tak", "takahashi",
    "explore", "scientific", "meade", "orion",
    "lacerta", "tecnosky", "tsa", "tmb", "vixen",
    "pentax", "baader", "antares", "antlia",
    "ioptron", "qhy", "qhyccd", "player",
    "svbony", "bresser", "omegon",
})

# Linguistic noise tokens stripped during slug generation.
_LINGUISTIC_NOISE: frozenset[str] = frozenset({
    "de", "la", "el", "los", "las",
    "the", "of", "with", "and",
    "a", "an",
})


def slugify(name: str, existing: set[str], *, kind: str = "entry") -> str:
    """Generate a stable, collision-free slug from ``name``.

    Rules:
    1. Unicode NFKD normalize, drop combining characters (accents).
    2. Lowercase.
    3. Tokenise on whitespace and hyphens.
    4. Drop tokens that are pure brand-noise (e.g. 'zwo', 'celestron') or
       linguistic-noise (e.g. 'de', 'the').
    5. Re-join with '-'.  Collapse repeats.  Trim.
    6. If the result is empty, fall back to ``f"{kind}-N"`` where N is the
       next free integer.
    7. If the result collides with ``existing``, append ``-2``, ``-3``, …

    Args:
        name: The human-readable name.
        existing: Slugs already taken in this entity's catalog.
        kind: Used for the empty-fallback (e.g. ``"telescope"``).

    Returns:
        A new slug that is not in ``existing``.
    """
    # 1-2. Normalize + lowercase.
    normalised = unicodedata.normalize("NFKD", name)
    ascii_only = "".join(c for c in normalised if not unicodedata.combining(c))
    lowered = ascii_only.lower()

    # 3. Tokenise.
    raw_tokens = re.split(r"[\s\-_/]+", lowered)
    # 4. Filter noise (compare against both noise sets).
    cleaned = [
        t for t in raw_tokens
        if t and t not in _BRAND_NOISE and t not in _LINGUISTIC_NOISE
    ]
    # Edge case: name was entirely brand noise — fall back.
    if not cleaned:
        return _fallback_slug(kind, existing)

    # 5. Re-join + sanitise.
    base = "-".join(re.sub(r"[^a-z0-9]+", "-", t).strip("-") for t in cleaned)
    base = re.sub(r"-+", "-", base).strip("-")

    if not base:
        return _fallback_slug(kind, existing)

    # 7. Resolve collision.
    if base not in existing:
        return base
    n = 2
    while f"{base}-{n}" in existing:
        n += 1
    return f"{base}-{n}"


def _fallback_slug(kind: str, existing: set[str]) -> str:
    """Return ``{kind}-N`` for the next free N."""
    n = 1
    while f"{kind}-{n}" in existing:
        n += 1
    return f"{kind}-{n}"
