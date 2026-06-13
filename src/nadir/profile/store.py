"""Filesystem layer for the Nadir user profile.

Today this module owns:
- Cross-platform resolution of the profile directory.
- File-level ``schema_version`` guard.
- Slug generation for entity names (brand/linguistic noise filtering,
  diacritic stripping, collision resolution).
- Atomic load/save helpers with rolling ``.bak`` backups.
- ``ProfileMeta`` persistence (``load_profile`` / ``save_profile``).

Task 5 will add generic entity load/save/remove helpers reusing
``_atomic_write_toml`` and ``_load_toml``.  Tasks 6-8 add the five
concrete ``*Entry`` schemas and their per-file persistence functions.
"""

from __future__ import annotations

import os
import re
import shutil
import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomli_w
from platformdirs import user_config_dir
from pydantic import BaseModel, ValidationError

from nadir.profile.schemas import (
    CameraEntry,
    EyepieceEntry,
    FilterEntry,
    LocationEntry,
    ProfileMeta,
    SetupEntry,
    TelescopeEntry,
)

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


# ---------------------------------------------------------------------------
# Atomic write helpers
# ---------------------------------------------------------------------------


def _atomic_write_toml(path: Path, payload: dict[str, Any]) -> None:
    """Write ``payload`` to ``path`` atomically with a rolling .bak backup.

    Steps:
    1. Write ``path.tmp``.
    2. Copy current ``path`` (if any) to ``path.bak``.
    3. ``os.replace(path.tmp, path)``.

    Guarantees ``path`` is never left half-written even on crash.
    """
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(tomli_w.dumps(payload).encode("utf-8"))
    if path.exists():
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    os.replace(tmp, path)


def _load_toml(path: Path) -> dict[str, Any]:
    """Read a TOML file, returning ``{}`` if it does not exist."""
    if not path.exists():
        return {}
    with open(path, "rb") as fh:
        return tomllib.load(fh)


# ---------------------------------------------------------------------------
# ProfileMeta persistence
# ---------------------------------------------------------------------------

_PROFILE_FILE = "profile.toml"


def load_profile() -> ProfileMeta:
    """Load ``profile.toml``.  Returns defaults if the file is missing."""
    path = get_profile_dir() / _PROFILE_FILE
    raw = _load_toml(path)
    if not raw:
        return ProfileMeta()
    version = int(raw.get("schema_version", 1))
    _check_schema_version(_PROFILE_FILE, version)
    return ProfileMeta.model_validate(raw)


def save_profile(meta: ProfileMeta) -> None:
    """Persist ``meta`` to ``profile.toml`` atomically.

    ``None`` fields are omitted from the TOML file because TOML has no null
    type.  They round-trip correctly: absent keys deserialise back to ``None``
    via Pydantic defaults.
    """
    path = get_profile_dir() / _PROFILE_FILE
    _atomic_write_toml(path, meta.model_dump(mode="json", exclude_none=True))


# ---------------------------------------------------------------------------
# Generic entity persistence
# ---------------------------------------------------------------------------


class ProfileEntryNotFound(ValueError):  # noqa: N818
    """Raised when a slug is referenced but not present in its file."""


class ProfileEntryExists(ValueError):  # noqa: N818
    """Raised when ``save_*`` would overwrite without ``overwrite_existing=True``."""


def _load_entity_file[EntryT: BaseModel](
    filename: str, model: type[EntryT]
) -> dict[str, EntryT]:
    """Load and parse ``filename`` as a dict[slug, model_instance].

    Returns an empty dict when the file is missing.  Validates each sub-table
    via Pydantic.  Skips the top-level ``schema_version`` key.
    """
    path = get_profile_dir() / filename
    raw = _load_toml(path)
    if not raw:
        return {}
    version = int(raw.pop("schema_version", 1))
    _check_schema_version(filename, version)

    result: dict[str, EntryT] = {}
    for slug, sub in raw.items():
        if not isinstance(sub, dict):
            # Stray top-level scalars are ignored to be forgiving with hand
            # edits. Pydantic-level validation guarantees structured entries.
            continue
        try:
            result[slug] = model.model_validate(sub)
        except ValidationError as exc:
            raise ValueError(
                f"Invalid entry '{slug}' in {filename}: {exc}"
            ) from exc
    return result


def _serialise_dict_for_toml[EntryT: BaseModel](
    entries: dict[str, EntryT],
) -> dict[str, Any]:
    """Build a TOML-ready payload from a dict of entries."""
    payload: dict[str, Any] = {"schema_version": CURRENT_SCHEMA_VERSION}
    for slug, entry in entries.items():
        payload[slug] = entry.model_dump(mode="json", exclude_none=True)
    return payload


def _save_entity[EntryT: BaseModel](
    filename: str,
    model: type[EntryT],
    entry: EntryT,
    *,
    overwrite_existing: bool,
) -> None:
    """Insert or replace ``entry`` in ``filename`` atomically."""
    existing = _load_entity_file(filename, model)
    slug: str = entry.slug  # type: ignore[attr-defined]
    if slug in existing and not overwrite_existing:
        raise ProfileEntryExists(
            f"An entry with slug '{slug}' already exists in {filename}. "
            f"Pass overwrite_existing=True to replace it."
        )
    existing[slug] = entry
    _atomic_write_toml(
        get_profile_dir() / filename,
        _serialise_dict_for_toml(existing),
    )


def _remove_entity[EntryT: BaseModel](
    filename: str,
    model: type[EntryT],
    slug: str,
) -> EntryT:
    """Remove the entry with ``slug`` and return it."""
    existing = _load_entity_file(filename, model)
    if slug not in existing:
        raise ProfileEntryNotFound(
            f"No entry with slug '{slug}' in {filename}."
        )
    removed = existing.pop(slug)
    _atomic_write_toml(
        get_profile_dir() / filename,
        _serialise_dict_for_toml(existing),
    )
    return removed


# ---------------------------------------------------------------------------
# LocationEntry wrappers
# ---------------------------------------------------------------------------

_LOCATIONS_FILE = "locations.toml"


def load_locations() -> dict[str, LocationEntry]:
    """Return all stored locations keyed by slug."""
    return _load_entity_file(_LOCATIONS_FILE, LocationEntry)


def save_location(entry: LocationEntry, *, overwrite_existing: bool = False) -> None:
    """Persist a LocationEntry."""
    _save_entity(_LOCATIONS_FILE, LocationEntry, entry, overwrite_existing=overwrite_existing)


def remove_location(slug: str) -> LocationEntry:
    """Delete a LocationEntry by slug; returns the removed entry."""
    return _remove_entity(_LOCATIONS_FILE, LocationEntry, slug)


# ---------------------------------------------------------------------------
# TelescopeEntry wrappers
# ---------------------------------------------------------------------------

_TELESCOPES_FILE = "telescopes.toml"


def load_telescopes() -> dict[str, TelescopeEntry]:
    """Return all stored telescopes keyed by slug."""
    return _load_entity_file(_TELESCOPES_FILE, TelescopeEntry)


def save_telescope(entry: TelescopeEntry, *, overwrite_existing: bool = False) -> None:
    """Persist a TelescopeEntry."""
    _save_entity(_TELESCOPES_FILE, TelescopeEntry, entry, overwrite_existing=overwrite_existing)


def remove_telescope(slug: str) -> TelescopeEntry:
    """Delete a TelescopeEntry by slug; returns the removed entry."""
    return _remove_entity(_TELESCOPES_FILE, TelescopeEntry, slug)


# ---------------------------------------------------------------------------
# CameraEntry wrappers
# ---------------------------------------------------------------------------

_CAMERAS_FILE = "cameras.toml"


def load_cameras() -> dict[str, CameraEntry]:
    """Return all stored cameras keyed by slug."""
    return _load_entity_file(_CAMERAS_FILE, CameraEntry)


def save_camera(entry: CameraEntry, *, overwrite_existing: bool = False) -> None:
    """Persist a CameraEntry."""
    _save_entity(_CAMERAS_FILE, CameraEntry, entry, overwrite_existing=overwrite_existing)


def remove_camera(slug: str) -> CameraEntry:
    """Delete a CameraEntry by slug; returns the removed entry."""
    return _remove_entity(_CAMERAS_FILE, CameraEntry, slug)


# ---------------------------------------------------------------------------
# EyepieceEntry wrappers
# ---------------------------------------------------------------------------

_EYEPIECES_FILE = "eyepieces.toml"


def load_eyepieces() -> dict[str, EyepieceEntry]:
    """Return all stored eyepieces keyed by slug."""
    return _load_entity_file(_EYEPIECES_FILE, EyepieceEntry)


def save_eyepiece(entry: EyepieceEntry, *, overwrite_existing: bool = False) -> None:
    """Persist an EyepieceEntry."""
    _save_entity(_EYEPIECES_FILE, EyepieceEntry, entry, overwrite_existing=overwrite_existing)


def remove_eyepiece(slug: str) -> EyepieceEntry:
    """Delete an EyepieceEntry by slug; returns the removed entry."""
    return _remove_entity(_EYEPIECES_FILE, EyepieceEntry, slug)


# ---------------------------------------------------------------------------
# FilterEntry wrappers
# ---------------------------------------------------------------------------

_FILTERS_FILE = "filters.toml"


def load_filters() -> dict[str, FilterEntry]:
    """Return all stored filters keyed by slug."""
    return _load_entity_file(_FILTERS_FILE, FilterEntry)


def save_filter(entry: FilterEntry, *, overwrite_existing: bool = False) -> None:
    """Persist a FilterEntry."""
    _save_entity(_FILTERS_FILE, FilterEntry, entry, overwrite_existing=overwrite_existing)


def remove_filter(slug: str) -> FilterEntry:
    """Delete a FilterEntry by slug; returns the removed entry."""
    return _remove_entity(_FILTERS_FILE, FilterEntry, slug)


# ---------------------------------------------------------------------------
# SetupEntry wrappers + reference validation
# ---------------------------------------------------------------------------

_SETUPS_FILE = "setups.toml"


@dataclass(frozen=True)
class BrokenReference:
    """A slug referenced from a SetupEntry that does not exist in its catalog."""

    field: str   # "telescope" | "camera" | "eyepiece" | "default_location"
    slug: str    # the missing slug


class BrokenReferenceError(ValueError):
    """A SetupEntry references slugs missing from the catalog at use time."""

    def __init__(self, setup_slug: str, broken: list[BrokenReference]) -> None:
        self.setup_slug = setup_slug
        self.broken = broken
        msg_refs = ", ".join(f"{b.field}={b.slug!r}" for b in broken)
        super().__init__(
            f"Setup '{setup_slug}' references missing entries: {msg_refs}."
        )


def load_setups() -> dict[str, SetupEntry]:
    """Return all stored setups keyed by slug."""
    return _load_entity_file(_SETUPS_FILE, SetupEntry)


def save_setup(entry: SetupEntry, *, overwrite_existing: bool = False) -> None:
    """Persist a SetupEntry."""
    _save_entity(_SETUPS_FILE, SetupEntry, entry, overwrite_existing=overwrite_existing)


def remove_setup(slug: str) -> SetupEntry:
    """Delete a SetupEntry by slug; returns the removed entry."""
    return _remove_entity(_SETUPS_FILE, SetupEntry, slug)


def validate_setup_references(setup: SetupEntry) -> list[BrokenReference]:
    """Check a setup's slug refs exist in their respective catalogs.

    Returns the list of broken references (empty if all good).  Does NOT raise;
    callers decide whether to ignore broken refs (e.g. on simple listing) or
    raise ``BrokenReferenceError`` (when actually using the setup).
    """
    telescopes = load_telescopes()
    cameras = load_cameras()
    eyepieces = load_eyepieces()
    locations = load_locations()

    broken: list[BrokenReference] = []
    if setup.telescope not in telescopes:
        broken.append(BrokenReference("telescope", setup.telescope))
    if setup.camera is not None and setup.camera not in cameras:
        broken.append(BrokenReference("camera", setup.camera))
    if setup.eyepiece is not None and setup.eyepiece not in eyepieces:
        broken.append(BrokenReference("eyepiece", setup.eyepiece))
    if setup.default_location is not None and setup.default_location not in locations:
        broken.append(BrokenReference("default_location", setup.default_location))
    return broken
