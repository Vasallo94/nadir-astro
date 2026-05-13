# Sprint 4 — User profile & shorthand resolution: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a persistent user profile (locations, telescopes, cameras, eyepieces, setups) to Nadir's MCP and replace the `equipment` dict parameter of calculation tools with a unified `location | setup | components` shorthand.

**Architecture:** New `nadir.profile` package owns all user-state I/O (`core` stays pure). Profile lives in `platformdirs.user_config_dir("nadir")` across six TOML files with file-level `schema_version`. Atomic writes with `.bak` backup. MCP exposes 15 new tools + 7 new resources; calculation tools gain shorthand resolution via a shared helper.

**Tech Stack:** Python 3.12 · Pydantic v2 (frozen models) · `platformdirs` · `tomllib` (read) + `tomli_w` (write) · FastMCP · pytest with `monkeypatch` fixtures.

**Reference spec:** `docs/superpowers/plans/../specs/2026-05-11-sprint-4-user-profile-design.md`

---

## File map

### Created

| Path | Responsibility |
|---|---|
| `src/nadir/profile/__init__.py` | Package re-exports |
| `src/nadir/profile/schemas.py` | Pydantic entries: `ProfileMeta`, `LocationEntry`, `TelescopeEntry`, `CameraEntry`, `EyepieceEntry`, `SetupEntry` |
| `src/nadir/profile/store.py` | `get_profile_dir`, atomic load/save per entity, `.bak` backup, slugify, schema-version guard |
| `src/nadir/profile/resolve.py` | `resolve_observation_context(...)` — shorthand `(location, setup, components, defaults) → (Location, Equipment)` |
| `tests/profile/__init__.py` | Empty |
| `tests/profile/conftest.py` | `isolated_profile` autouse fixture |
| `tests/profile/test_schemas.py` | Pydantic-level invariants |
| `tests/profile/test_store.py` | load/save/remove roundtrip, atomic write, .bak, schema version |
| `tests/profile/test_slug.py` | slugify cases |
| `tests/profile/test_resolve.py` | shorthand precedence + error taxonomy |
| `tests/test_mcp_profile_save.py` | 5 `nadir_save_*` tools |
| `tests/test_mcp_profile_remove.py` | 5 `nadir_remove_*` tools |
| `tests/test_mcp_profile_defaults.py` | 3 `nadir_set_default_*` tools |
| `tests/test_mcp_register_missing.py` | `nadir_register_missing` (mocked Nominatim+Open-Meteo) |
| `tests/test_mcp_describe_profile_entry.py` | `nadir_describe_profile_entry` |
| `tests/test_mcp_user_resources.py` | 6 `nadir://user/*` resources |
| `tests/test_mcp_calc_tools_shorthand.py` | shorthand on calc tools |
| `docs/adr/0005-profile-layer-and-user-state.md` | New ADR |

### Modified

| Path | Changes |
|---|---|
| `pyproject.toml` | Add `platformdirs` + `tomli_w` to `dependencies` |
| `src/nadir/mcp/server.py` | Add 15 new tools, 7 new resources; BREAKING refactor of 5 calc tools to use shorthand; update capabilities markdown |
| `tests/test_mcp_frame.py` | Migrate from `equipment=` dict to `telescope=`+`camera=` |
| `tests/test_mcp_frame_group.py` | Idem |
| `tests/test_mcp_target_observability.py` | Idem |
| `CLAUDE.md` | Append Sprint 4 DONE bullets |

---

## Conventions for every task

- **TDD per step.** Test red → code green → commit.
- **Frequent commits.** One commit per task minimum; smaller is better.
- **Always run before commit:** `uv run ruff check . && uv run mypy src tests && uv run pytest`.
- **Imports use `from __future__ import annotations`** in every new module.
- **Pydantic models always carry** `model_config = ConfigDict(frozen=True, extra="forbid")`.
- **Type annotations everywhere** — `mypy --strict` is enforced.

---

## Task 1: Dependencies + scaffolding

**Files:**
- Modify: `pyproject.toml:27-35`
- Create: `src/nadir/profile/__init__.py`
- Create: `tests/profile/__init__.py`
- Create: `tests/profile/conftest.py`

- [ ] **Step 1.1: Add deps to pyproject.toml**

Modify `dependencies` block:

```toml
dependencies = [
    "astropy>=7.0",
    "astroplan>=0.10",
    "pydantic>=2.10",
    "httpx>=0.28",
    "typer>=0.15",
    "python-dotenv>=1.0",
    "fastmcp>=2.0",
    "platformdirs>=4.0",
    "tomli-w>=1.0",
]
```

Run: `uv sync --extra dev`
Expected: "Installed N packages" with platformdirs and tomli-w.

- [ ] **Step 1.2: Create profile package**

Write `src/nadir/profile/__init__.py`:

```python
"""User profile: locations, equipment, setups, and defaults.

This package owns all user-state I/O.  Nadir's ``core`` stays pure; profile
sits next to ``feeds`` and ``mcp`` as a peer.
"""

from __future__ import annotations
```

- [ ] **Step 1.3: Create tests/profile package**

Write `tests/profile/__init__.py` (empty file).

- [ ] **Step 1.4: Write isolated_profile fixture**

Write `tests/profile/conftest.py`:

```python
"""Shared fixtures for nadir.profile tests."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Route nadir.profile I/O to a per-test tmp_path via NADIR_PROFILE_DIR.

    This prevents the test suite from ever touching the developer's real
    config dir.  Applied autouse for every test under tests/profile/.
    """
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path
```

- [ ] **Step 1.5: Verify nothing is broken**

Run: `uv run pytest -q`
Expected: 393 passed (current suite), no new failures.

- [ ] **Step 1.6: Commit**

```bash
git add pyproject.toml uv.lock src/nadir/profile/__init__.py tests/profile/__init__.py tests/profile/conftest.py
git commit -m "feat(profile): scaffold nadir.profile package + test isolation fixture"
```

---

## Task 2: Paths + schema-version guard (in `store.py`)

**Files:**
- Create: `src/nadir/profile/store.py`
- Create: `tests/profile/test_store.py`

- [ ] **Step 2.1: Write the failing test for path resolution**

Write `tests/profile/test_store.py`:

```python
"""Tests for nadir.profile.store paths and schema-version guards."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from nadir.profile import store


class TestGetProfileDir:
    def test_uses_env_override_when_set(self, tmp_path: Path) -> None:
        """NADIR_PROFILE_DIR env var takes precedence over platformdirs."""
        os.environ["NADIR_PROFILE_DIR"] = str(tmp_path)
        try:
            result = store.get_profile_dir()
        finally:
            del os.environ["NADIR_PROFILE_DIR"]
        assert result == tmp_path

    def test_falls_back_to_platformdirs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without the env var, uses platformdirs.user_config_dir('nadir')."""
        monkeypatch.delenv("NADIR_PROFILE_DIR", raising=False)
        result = store.get_profile_dir()
        assert result.name == "nadir"

    def test_creates_dir_if_missing(self, tmp_path: Path) -> None:
        """First call materialises the directory on disk."""
        target = tmp_path / "subdir"
        os.environ["NADIR_PROFILE_DIR"] = str(target)
        try:
            result = store.get_profile_dir()
        finally:
            del os.environ["NADIR_PROFILE_DIR"]
        assert result.exists()
        assert result.is_dir()
```

- [ ] **Step 2.2: Run test to verify it fails**

Run: `uv run pytest tests/profile/test_store.py -v`
Expected: `ImportError: cannot import name 'store' from 'nadir.profile'` or `AttributeError`.

- [ ] **Step 2.3: Implement `get_profile_dir`**

Write `src/nadir/profile/store.py`:

```python
"""Filesystem layer for the Nadir user profile.

Owns:
- Resolving the profile directory cross-platform.
- Atomic load/save with rolling .bak backups.
- File-level schema_version guard.
- Slug generation.
"""

from __future__ import annotations

import os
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
```

- [ ] **Step 2.4: Run path tests, expect green**

Run: `uv run pytest tests/profile/test_store.py::TestGetProfileDir -v`
Expected: 3 passed.

- [ ] **Step 2.5: Add schema-version guard tests**

Append to `tests/profile/test_store.py`:

```python
class TestSchemaVersionGuard:
    def test_accepts_current_version(self) -> None:
        store._check_schema_version("locations.toml", 1)  # CURRENT == 1

    def test_rejects_too_new_version(self) -> None:
        with pytest.raises(store.ProfileSchemaTooNewError) as exc:
            store._check_schema_version("locations.toml", 99)
        assert "locations.toml" in str(exc.value)
        assert "99" in str(exc.value)
        assert "1" in str(exc.value)

    def test_older_version_runs_migration(self) -> None:
        # Hoy no hay migraciones; older < current debe lanzar NotImplementedError
        # con un mensaje claro hasta que el primer migrate exista.
        with pytest.raises(NotImplementedError, match="migration.*v0.*v1"):
            store._check_schema_version("locations.toml", 0)
```

- [ ] **Step 2.6: Implement schema-version guard**

Append to `src/nadir/profile/store.py`:

```python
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
```

- [ ] **Step 2.7: Run all of test_store, expect green**

Run: `uv run pytest tests/profile/test_store.py -v`
Expected: 6 passed.

- [ ] **Step 2.8: Quality gates**

Run: `uv run ruff check . && uv run mypy src tests`
Expected: All checks passed; no mypy errors.

- [ ] **Step 2.9: Commit**

```bash
git add src/nadir/profile/store.py tests/profile/test_store.py
git commit -m "feat(profile): get_profile_dir + schema_version guard"
```

---

## Task 3: Slugify

**Files:**
- Modify: `src/nadir/profile/store.py` (append slugify)
- Create: `tests/profile/test_slug.py`

- [ ] **Step 3.1: Write the failing slug tests**

Write `tests/profile/test_slug.py`:

```python
"""Tests for nadir.profile.store.slugify."""

from __future__ import annotations

import pytest

from nadir.profile.store import slugify


class TestSlugifyBasic:
    def test_lowercases_and_hyphenates(self) -> None:
        assert slugify("Newton 1200", set()) == "newton-1200"

    def test_strips_diacritics(self) -> None:
        assert slugify("Pedralba de la Pradería", set()) == "pedralba-pradera"

    def test_drops_brand_noise(self) -> None:
        assert slugify("ZWO ASI533MM Pro", set()) == "asi533mm-pro"
        assert slugify("Tele Vue Ethos 21", set()) == "ethos-21"
        assert slugify("Sky-Watcher EQ6-R", set()) == "eq6-r"
        assert slugify("Celestron C8 EdgeHD", set()) == "c8-edgehd"

    def test_collapses_repeated_hyphens(self) -> None:
        assert slugify("Newton --- 1200", set()) == "newton-1200"

    def test_trims_leading_trailing_hyphens(self) -> None:
        assert slugify("--Newton--", set()) == "newton"


class TestSlugifyFallbacks:
    def test_empty_after_filtering_falls_back(self) -> None:
        # Pure noise → "entity-1"
        result = slugify("ZWO", set(), kind="telescope")
        assert result == "telescope-1"

    def test_fallback_avoids_collision(self) -> None:
        existing = {"telescope-1", "telescope-2"}
        result = slugify("ZWO", existing, kind="telescope")
        assert result == "telescope-3"


class TestSlugifyCollisions:
    def test_suffix_added_on_collision(self) -> None:
        existing = {"newton-1200"}
        assert slugify("Newton 1200", existing) == "newton-1200-2"

    def test_increments_until_free(self) -> None:
        existing = {"newton-1200", "newton-1200-2", "newton-1200-3"}
        assert slugify("Newton 1200", existing) == "newton-1200-4"
```

- [ ] **Step 3.2: Run, expect failure**

Run: `uv run pytest tests/profile/test_slug.py -v`
Expected: `ImportError: cannot import name 'slugify'`.

- [ ] **Step 3.3: Implement slugify**

Append to `src/nadir/profile/store.py`:

```python
# ---------------------------------------------------------------------------
# Slug generation
# ---------------------------------------------------------------------------

import re
import unicodedata

# Brand / manufacturer noise tokens stripped during slug generation. Lowercase.
_BRAND_NOISE: frozenset[str] = frozenset({
    "zwo", "sky-watcher", "skywatcher", "sky", "watcher",
    "gso", "celestron", "tele", "televue", "vue",
    "william", "optics", "askar", "tak", "takahashi",
    "explore", "scientific", "es", "meade", "orion",
    "lacerta", "tecnosky", "tsa", "tmb", "vixen",
    "pentax", "baader", "antares", "antlia",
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
    cleaned = [t for t in raw_tokens if t and t not in _BRAND_NOISE and t not in _LINGUISTIC_NOISE]
    # Edge case: name was entirely brand noise — keep at least one token if
    # nothing survived (to avoid collapsing to empty when name is something
    # like just "ZWO").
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
```

- [ ] **Step 3.4: Run slug tests, expect green**

Run: `uv run pytest tests/profile/test_slug.py -v`
Expected: 9 passed.

- [ ] **Step 3.5: Quality gates**

Run: `uv run ruff check . && uv run mypy src tests`
Expected: clean.

- [ ] **Step 3.6: Commit**

```bash
git add src/nadir/profile/store.py tests/profile/test_slug.py
git commit -m "feat(profile): slugify with brand/linguistic noise filter"
```

---

## Task 4: ProfileMeta — load/save

**Files:**
- Create: `src/nadir/profile/schemas.py`
- Modify: `src/nadir/profile/store.py`
- Modify: `tests/profile/test_store.py`
- Create: `tests/profile/test_schemas.py`

- [ ] **Step 4.1: Failing test for ProfileMeta schema**

Write `tests/profile/test_schemas.py`:

```python
"""Tests for nadir.profile.schemas — Pydantic invariants."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from nadir.profile.schemas import ProfileMeta


class TestProfileMeta:
    def test_defaults_are_none(self) -> None:
        meta = ProfileMeta()
        assert meta.schema_version == 1
        assert meta.default_location is None
        assert meta.default_imaging_setup is None
        assert meta.default_visual_setup is None

    def test_frozen(self) -> None:
        meta = ProfileMeta()
        with pytest.raises(ValidationError):
            meta.default_location = "pedralba"  # type: ignore[misc]

    def test_extra_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ProfileMeta(unknown_field="x")  # type: ignore[call-arg]
```

- [ ] **Step 4.2: Run, expect failure**

Run: `uv run pytest tests/profile/test_schemas.py -v`
Expected: `ImportError: cannot import name 'ProfileMeta'`.

- [ ] **Step 4.3: Implement ProfileMeta**

Write `src/nadir/profile/schemas.py`:

```python
"""Pydantic schemas for user-profile entries.

All models are ``frozen=True, extra="forbid"``.  Schema versioning lives at
the file root (see ``nadir.profile.store``), not per entry.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class ProfileMeta(BaseModel):
    """Contents of ``profile.toml`` — defaults and the file's schema_version."""

    schema_version: int = 1
    default_location: str | None = None
    default_imaging_setup: str | None = None
    default_visual_setup: str | None = None

    model_config = ConfigDict(frozen=True, extra="forbid")
```

- [ ] **Step 4.4: Run schema tests, expect green**

Run: `uv run pytest tests/profile/test_schemas.py -v`
Expected: 3 passed.

- [ ] **Step 4.5: Failing test for load/save ProfileMeta**

Append to `tests/profile/test_store.py`:

```python
from nadir.profile.schemas import ProfileMeta


class TestProfileMetaPersistence:
    def test_load_returns_defaults_when_missing(self) -> None:
        meta = store.load_profile()
        assert isinstance(meta, ProfileMeta)
        assert meta.default_location is None

    def test_save_then_load_roundtrip(self) -> None:
        original = ProfileMeta(
            default_location="pedralba",
            default_imaging_setup="newton-asi533",
        )
        store.save_profile(original)
        loaded = store.load_profile()
        assert loaded == original

    def test_save_creates_bak_on_second_write(self) -> None:
        store.save_profile(ProfileMeta(default_location="first"))
        store.save_profile(ProfileMeta(default_location="second"))
        profile_dir = store.get_profile_dir()
        assert (profile_dir / "profile.toml").exists()
        assert (profile_dir / "profile.toml.bak").exists()
        # The .bak holds the prior version
        import tomllib
        with open(profile_dir / "profile.toml.bak", "rb") as fh:
            bak = tomllib.load(fh)
        assert bak["default_location"] == "first"
```

- [ ] **Step 4.6: Run, expect failure (no load_profile/save_profile yet)**

Run: `uv run pytest tests/profile/test_store.py::TestProfileMetaPersistence -v`
Expected: `AttributeError: module 'nadir.profile.store' has no attribute 'load_profile'`.

- [ ] **Step 4.7: Implement atomic write + load_profile/save_profile**

Append to `src/nadir/profile/store.py`:

```python
# ---------------------------------------------------------------------------
# Atomic write helpers
# ---------------------------------------------------------------------------

import shutil
import tomllib
from typing import Any

import tomli_w

from nadir.profile.schemas import ProfileMeta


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
    """Persist ``meta`` to ``profile.toml`` atomically."""
    path = get_profile_dir() / _PROFILE_FILE
    _atomic_write_toml(path, meta.model_dump(mode="json", exclude_none=False))
```

- [ ] **Step 4.8: Run, expect green**

Run: `uv run pytest tests/profile/test_store.py -v`
Expected: 9 passed.

- [ ] **Step 4.9: Quality gates**

Run: `uv run ruff check . && uv run mypy src tests`
Expected: clean.

- [ ] **Step 4.10: Commit**

```bash
git add src/nadir/profile/schemas.py src/nadir/profile/store.py tests/profile/test_schemas.py tests/profile/test_store.py
git commit -m "feat(profile): ProfileMeta load/save with atomic write + .bak"
```

---

## Task 5: Entity persistence helpers (generic load/save/remove)

The five entity files (`locations.toml`, `telescopes.toml`, `cameras.toml`, `eyepieces.toml`, `setups.toml`) share the **same persistence pattern**: read TOML, dict keyed by slug, validate each sub-table with a Pydantic model, write back atomic.  Implement once as generic helpers.

**Files:**
- Modify: `src/nadir/profile/store.py`
- Modify: `tests/profile/test_store.py`

- [ ] **Step 5.1: Failing test for generic entity load/save/remove (using a fake model)**

Append to `tests/profile/test_store.py`:

```python
class TestGenericEntityPersistence:
    """Validate the generic load/save/remove helpers using a real entity.

    LocationEntry is the simplest with concrete fields, used here as a probe.
    Per-entity convenience wrappers are tested in later tasks.
    """

    def test_load_missing_file_returns_empty_dict(self) -> None:
        from nadir.profile.schemas import LocationEntry
        result = store._load_entity_file(
            "locations.toml", LocationEntry
        )
        assert result == {}

    def test_save_and_load_roundtrip(self) -> None:
        from datetime import UTC, datetime
        from nadir.profile.schemas import LocationEntry
        entry = LocationEntry(
            slug="pedralba",
            name="Pedralba",
            latitude=41.99,
            longitude=-6.71,
            elevation_m=848.0,
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )
        store._save_entity(
            "locations.toml", LocationEntry, entry, overwrite_existing=False
        )
        loaded = store._load_entity_file("locations.toml", LocationEntry)
        assert "pedralba" in loaded
        assert loaded["pedralba"] == entry

    def test_save_rejects_duplicate_without_overwrite(self) -> None:
        from datetime import UTC, datetime
        from nadir.profile.schemas import LocationEntry
        entry = LocationEntry(
            slug="pedralba",
            name="Pedralba",
            latitude=41.99,
            longitude=-6.71,
            elevation_m=848.0,
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )
        store._save_entity(
            "locations.toml", LocationEntry, entry, overwrite_existing=False
        )
        with pytest.raises(store.ProfileEntryExists, match="pedralba"):
            store._save_entity(
                "locations.toml", LocationEntry, entry, overwrite_existing=False
            )

    def test_save_overwrites_when_flag_true(self) -> None:
        from datetime import UTC, datetime
        from nadir.profile.schemas import LocationEntry
        old = LocationEntry(
            slug="pedralba",
            name="Pedralba",
            latitude=41.99,
            longitude=-6.71,
            elevation_m=848.0,
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )
        store._save_entity(
            "locations.toml", LocationEntry, old, overwrite_existing=False
        )
        new = old.model_copy(update={"elevation_m": 900.0})
        store._save_entity(
            "locations.toml", LocationEntry, new, overwrite_existing=True
        )
        loaded = store._load_entity_file("locations.toml", LocationEntry)
        assert loaded["pedralba"].elevation_m == 900.0

    def test_remove_returns_entry_and_drops_it(self) -> None:
        from datetime import UTC, datetime
        from nadir.profile.schemas import LocationEntry
        entry = LocationEntry(
            slug="pedralba",
            name="Pedralba",
            latitude=41.99,
            longitude=-6.71,
            elevation_m=848.0,
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )
        store._save_entity(
            "locations.toml", LocationEntry, entry, overwrite_existing=False
        )
        removed = store._remove_entity(
            "locations.toml", LocationEntry, "pedralba"
        )
        assert removed == entry
        assert store._load_entity_file("locations.toml", LocationEntry) == {}

    def test_remove_missing_slug_errors(self) -> None:
        from nadir.profile.schemas import LocationEntry
        with pytest.raises(store.ProfileEntryNotFound, match="pedralba"):
            store._remove_entity("locations.toml", LocationEntry, "pedralba")
```

(This test depends on `LocationEntry` existing — we add it in Task 6 before running.  For now move on to implementing the helpers; the LocationEntry-dependent tests will pick up once Task 6 lands.)

- [ ] **Step 5.2: Implement entity load/save/remove + error classes**

Append to `src/nadir/profile/store.py`:

```python
# ---------------------------------------------------------------------------
# Generic entity persistence
# ---------------------------------------------------------------------------

from typing import TypeVar

from pydantic import BaseModel, ValidationError

EntryT = TypeVar("EntryT", bound=BaseModel)


class ProfileEntryNotFound(ValueError):
    """Raised when a slug is referenced but not present in its file."""


class ProfileEntryExists(ValueError):
    """Raised when ``save_*`` would overwrite without ``overwrite_existing=True``."""


def _load_entity_file(filename: str, model: type[EntryT]) -> dict[str, EntryT]:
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
            # edits.  Pydantic-level validation guarantees structured entries.
            continue
        try:
            result[slug] = model.model_validate(sub)
        except ValidationError as exc:
            raise ValueError(
                f"Invalid entry '{slug}' in {filename}: {exc}"
            ) from exc
    return result


def _serialise_dict_for_toml(
    entries: dict[str, EntryT]
) -> dict[str, Any]:
    """Build a TOML-ready payload from a dict of entries."""
    payload: dict[str, Any] = {"schema_version": CURRENT_SCHEMA_VERSION}
    for slug, entry in entries.items():
        payload[slug] = entry.model_dump(mode="json", exclude_none=False)
    return payload


def _save_entity(
    filename: str,
    model: type[EntryT],
    entry: EntryT,
    *,
    overwrite_existing: bool,
) -> None:
    """Insert or replace ``entry`` in ``filename`` atomically.

    Raises:
        ProfileEntryExists: ``entry.slug`` already exists and
            ``overwrite_existing`` is False.
    """
    existing = _load_entity_file(filename, model)
    slug = getattr(entry, "slug")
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


def _remove_entity(
    filename: str,
    model: type[EntryT],
    slug: str,
) -> EntryT:
    """Remove the entry with ``slug`` and return it.

    Raises:
        ProfileEntryNotFound: when ``slug`` is not in ``filename``.
    """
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
```

- [ ] **Step 5.3: Quality gates**

Run: `uv run ruff check . && uv run mypy src tests`
Expected: clean (`LocationEntry`-dependent tests will fail at collect-time; that's fine — Task 6 lands them).

- [ ] **Step 5.4: Commit**

```bash
git add src/nadir/profile/store.py tests/profile/test_store.py
git commit -m "feat(profile): generic load/save/remove with atomic write + error classes"
```

---

## Task 6: LocationEntry

**Files:**
- Modify: `src/nadir/profile/schemas.py`
- Modify: `src/nadir/profile/store.py`
- Modify: `tests/profile/test_schemas.py`

- [ ] **Step 6.1: Failing schema tests for LocationEntry**

Append to `tests/profile/test_schemas.py`:

```python
from datetime import UTC, datetime
from nadir.profile.schemas import LocationEntry


class TestLocationEntry:
    def _base(self, **overrides: object) -> dict[str, object]:
        return {
            "slug": "pedralba",
            "name": "Pedralba de la Pradería",
            "latitude": 41.99,
            "longitude": -6.71,
            "elevation_m": 848.0,
            "created_at": datetime(2026, 5, 11, tzinfo=UTC),
            **overrides,
        }

    def test_minimal_valid(self) -> None:
        entry = LocationEntry(**self._base())
        assert entry.slug == "pedralba"
        assert entry.bortle is None

    def test_latitude_bounds(self) -> None:
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(latitude=91))
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(latitude=-91))

    def test_longitude_bounds(self) -> None:
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(longitude=181))

    def test_bortle_bounds(self) -> None:
        LocationEntry(**self._base(bortle=1))
        LocationEntry(**self._base(bortle=9))
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(bortle=0))
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(bortle=10))

    def test_sqm_bounds(self) -> None:
        LocationEntry(**self._base(sqm_mag_arcsec2=14.0))
        LocationEntry(**self._base(sqm_mag_arcsec2=23.0))
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(sqm_mag_arcsec2=13.9))

    def test_frozen(self) -> None:
        entry = LocationEntry(**self._base())
        with pytest.raises(ValidationError):
            entry.bortle = 4  # type: ignore[misc]

    def test_extra_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(extra_field="x"))
```

- [ ] **Step 6.2: Run, expect failure**

Run: `uv run pytest tests/profile/test_schemas.py -v`
Expected: `ImportError: cannot import name 'LocationEntry'`.

- [ ] **Step 6.3: Implement LocationEntry**

Append to `src/nadir/profile/schemas.py`:

```python
class LocationEntry(BaseModel):
    """An observing site in ``locations.toml``."""

    slug: str
    name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float = Field(ge=0)
    bortle: int | None = Field(default=None, ge=1, le=9)
    sqm_mag_arcsec2: float | None = Field(default=None, ge=14, le=23)
    horizon_obstruction_deg: float | None = Field(default=None, ge=0, le=90)
    timezone: str | None = None
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")
```

- [ ] **Step 6.4: Run schema tests, expect green**

Run: `uv run pytest tests/profile/test_schemas.py -v`
Expected: 10 passed.

- [ ] **Step 6.5: Run the LocationEntry-dependent store tests**

Run: `uv run pytest tests/profile/test_store.py::TestGenericEntityPersistence -v`
Expected: 6 passed.

- [ ] **Step 6.6: Add per-entity convenience wrappers**

Append to `src/nadir/profile/store.py`:

```python
# ---------------------------------------------------------------------------
# LocationEntry wrappers
# ---------------------------------------------------------------------------

from nadir.profile.schemas import LocationEntry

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
```

- [ ] **Step 6.7: Quality gates + commit**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest tests/profile/ -q
git add src/nadir/profile/schemas.py src/nadir/profile/store.py tests/profile/test_schemas.py
git commit -m "feat(profile): LocationEntry + load_locations/save_location/remove_location"
```

---

## Task 7: TelescopeEntry, CameraEntry, EyepieceEntry

These three follow the **identical pattern** of Task 6.  Implement together in one commit because each adds the same trio of changes (schema, wrappers, schema tests).

**Files:**
- Modify: `src/nadir/profile/schemas.py`
- Modify: `src/nadir/profile/store.py`
- Modify: `tests/profile/test_schemas.py`

- [ ] **Step 7.1: Failing schema tests for the three entries**

Append to `tests/profile/test_schemas.py`:

```python
from nadir.profile.schemas import CameraEntry, EyepieceEntry, TelescopeEntry


class TestTelescopeEntry:
    def _base(self, **o: object) -> dict[str, object]:
        return {
            "slug": "newton-1200",
            "name": "GSO Newton 1200/f6",
            "optical_design": "newton",
            "focal_mm": 1200.0,
            "aperture_mm": 200.0,
            "created_at": datetime(2026, 5, 11, tzinfo=UTC),
            **o,
        }

    def test_minimal_valid(self) -> None:
        t = TelescopeEntry(**self._base())
        assert t.focal_mm == 1200.0

    def test_focal_positive(self) -> None:
        with pytest.raises(ValidationError):
            TelescopeEntry(**self._base(focal_mm=0))

    def test_aperture_positive(self) -> None:
        with pytest.raises(ValidationError):
            TelescopeEntry(**self._base(aperture_mm=-5))

    def test_optical_design_enum(self) -> None:
        with pytest.raises(ValidationError):
            TelescopeEntry(**self._base(optical_design="banana"))

    def test_all_valid_optical_designs(self) -> None:
        valid = [
            "refractor-achromat", "refractor-apo", "refractor-petzval",
            "newton", "sct", "edge-sct", "rasa", "hyperstar",
            "rc", "cdk", "mak-cass", "mak-newton",
            "solar-ha", "solar-white-light", "other",
        ]
        for design in valid:
            TelescopeEntry(**self._base(optical_design=design))


class TestCameraEntry:
    def _base(self, **o: object) -> dict[str, object]:
        return {
            "slug": "asi533mm",
            "name": "ZWO ASI533MM Pro",
            "sensor_type": "mono",
            "pixel_um": 3.76,
            "sensor_width_mm": 11.31,
            "sensor_height_mm": 11.31,
            "created_at": datetime(2026, 5, 11, tzinfo=UTC),
            **o,
        }

    def test_minimal_valid(self) -> None:
        c = CameraEntry(**self._base())
        assert c.sensor_type == "mono"

    def test_sensor_type_enum(self) -> None:
        for st in ("mono", "osc", "dslr", "other"):
            CameraEntry(**self._base(sensor_type=st))
        with pytest.raises(ValidationError):
            CameraEntry(**self._base(sensor_type="cmos"))

    def test_pixel_positive(self) -> None:
        with pytest.raises(ValidationError):
            CameraEntry(**self._base(pixel_um=0))

    def test_read_noise_non_negative(self) -> None:
        CameraEntry(**self._base(read_noise_e=0))
        CameraEntry(**self._base(read_noise_e=1.5))
        with pytest.raises(ValidationError):
            CameraEntry(**self._base(read_noise_e=-0.1))


class TestEyepieceEntry:
    def _base(self, **o: object) -> dict[str, object]:
        return {
            "slug": "ethos-21",
            "name": "Tele Vue Ethos 21",
            "focal_mm": 21.0,
            "afov_deg": 100.0,
            "created_at": datetime(2026, 5, 11, tzinfo=UTC),
            **o,
        }

    def test_minimal_valid(self) -> None:
        e = EyepieceEntry(**self._base())
        assert e.afov_deg == 100.0

    def test_afov_upper_bound(self) -> None:
        EyepieceEntry(**self._base(afov_deg=120))
        with pytest.raises(ValidationError):
            EyepieceEntry(**self._base(afov_deg=121))

    def test_barrel_enum(self) -> None:
        for b in (24.5, 31.75, 50.8, 76.2):
            EyepieceEntry(**self._base(barrel_mm=b))
        with pytest.raises(ValidationError):
            EyepieceEntry(**self._base(barrel_mm=42))

    def test_optical_design_free_string(self) -> None:
        EyepieceEntry(**self._base(optical_design="Plossl"))
        EyepieceEntry(**self._base(optical_design="some-brand-new-design-2027"))
```

- [ ] **Step 7.2: Run, expect failure**

Run: `uv run pytest tests/profile/test_schemas.py -v`
Expected: ImportError for the three new classes.

- [ ] **Step 7.3: Implement the three schemas**

Append to `src/nadir/profile/schemas.py`:

```python
from typing import Literal


class TelescopeEntry(BaseModel):
    """Telescope optical tube in ``telescopes.toml``."""

    slug: str
    name: str
    optical_design: Literal[
        "refractor-achromat",
        "refractor-apo",
        "refractor-petzval",
        "newton",
        "sct",
        "edge-sct",
        "rasa",
        "hyperstar",
        "rc",
        "cdk",
        "mak-cass",
        "mak-newton",
        "solar-ha",
        "solar-white-light",
        "other",
    ]
    focal_mm: float = Field(gt=0)
    aperture_mm: float = Field(gt=0)
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")


class CameraEntry(BaseModel):
    """Imaging sensor in ``cameras.toml``."""

    slug: str
    name: str
    sensor_type: Literal["mono", "osc", "dslr", "other"]
    pixel_um: float = Field(gt=0)
    sensor_width_mm: float = Field(gt=0)
    sensor_height_mm: float = Field(gt=0)
    resolution_x_px: int | None = Field(default=None, gt=0)
    resolution_y_px: int | None = Field(default=None, gt=0)
    cooled: bool | None = None
    read_noise_e: float | None = Field(default=None, ge=0)
    full_well_e: int | None = Field(default=None, gt=0)
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")


class EyepieceEntry(BaseModel):
    """Eyepiece in ``eyepieces.toml`` — for visual observation."""

    slug: str
    name: str
    focal_mm: float = Field(gt=0)
    afov_deg: float = Field(gt=0, le=120)
    barrel_mm: Literal[24.5, 31.75, 50.8, 76.2] | None = None
    eye_relief_mm: float | None = Field(default=None, gt=0)
    optical_design: str | None = None
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")
```

- [ ] **Step 7.4: Implement the wrappers**

Append to `src/nadir/profile/store.py`:

```python
from nadir.profile.schemas import CameraEntry, EyepieceEntry, TelescopeEntry

_TELESCOPES_FILE = "telescopes.toml"
_CAMERAS_FILE = "cameras.toml"
_EYEPIECES_FILE = "eyepieces.toml"


def load_telescopes() -> dict[str, TelescopeEntry]:
    return _load_entity_file(_TELESCOPES_FILE, TelescopeEntry)


def save_telescope(entry: TelescopeEntry, *, overwrite_existing: bool = False) -> None:
    _save_entity(_TELESCOPES_FILE, TelescopeEntry, entry, overwrite_existing=overwrite_existing)


def remove_telescope(slug: str) -> TelescopeEntry:
    return _remove_entity(_TELESCOPES_FILE, TelescopeEntry, slug)


def load_cameras() -> dict[str, CameraEntry]:
    return _load_entity_file(_CAMERAS_FILE, CameraEntry)


def save_camera(entry: CameraEntry, *, overwrite_existing: bool = False) -> None:
    _save_entity(_CAMERAS_FILE, CameraEntry, entry, overwrite_existing=overwrite_existing)


def remove_camera(slug: str) -> CameraEntry:
    return _remove_entity(_CAMERAS_FILE, CameraEntry, slug)


def load_eyepieces() -> dict[str, EyepieceEntry]:
    return _load_entity_file(_EYEPIECES_FILE, EyepieceEntry)


def save_eyepiece(entry: EyepieceEntry, *, overwrite_existing: bool = False) -> None:
    _save_entity(_EYEPIECES_FILE, EyepieceEntry, entry, overwrite_existing=overwrite_existing)


def remove_eyepiece(slug: str) -> EyepieceEntry:
    return _remove_entity(_EYEPIECES_FILE, EyepieceEntry, slug)
```

- [ ] **Step 7.5: Run all profile tests + quality gates**

```bash
uv run pytest tests/profile/ -v
uv run ruff check . && uv run mypy src tests
```
Expected: all green.

- [ ] **Step 7.6: Commit**

```bash
git add src/nadir/profile/schemas.py src/nadir/profile/store.py tests/profile/test_schemas.py
git commit -m "feat(profile): TelescopeEntry, CameraEntry, EyepieceEntry + wrappers"
```

---

## Task 8: SetupEntry + reference validation

**Files:**
- Modify: `src/nadir/profile/schemas.py`
- Modify: `src/nadir/profile/store.py`
- Modify: `tests/profile/test_schemas.py`
- Modify: `tests/profile/test_store.py`

- [ ] **Step 8.1: Failing schema tests for SetupEntry**

Append to `tests/profile/test_schemas.py`:

```python
from nadir.profile.schemas import SetupEntry


class TestSetupEntry:
    def _base(self, **o: object) -> dict[str, object]:
        return {
            "slug": "imaging-newton-asi533",
            "name": "Newton 1200 + ASI533",
            "mode": "imaging",
            "telescope": "newton-1200",
            "camera": "asi533mm",
            "created_at": datetime(2026, 5, 11, tzinfo=UTC),
            **o,
        }

    def test_imaging_requires_camera(self) -> None:
        with pytest.raises(ValidationError, match="imaging"):
            SetupEntry(**self._base(camera=None))

    def test_visual_requires_eyepiece(self) -> None:
        with pytest.raises(ValidationError, match="visual"):
            SetupEntry(**self._base(mode="visual", camera=None, eyepiece=None))

    def test_visual_with_eyepiece_valid(self) -> None:
        SetupEntry(**self._base(mode="visual", camera=None, eyepiece="ethos-21"))

    def test_barlow_and_reducer_mutually_exclusive(self) -> None:
        with pytest.raises(ValidationError, match="mutually exclusive"):
            SetupEntry(**self._base(barlow=2.0, reducer=0.8))

    def test_reducer_upper_bound(self) -> None:
        SetupEntry(**self._base(reducer=0.5))
        with pytest.raises(ValidationError):
            SetupEntry(**self._base(reducer=1.0))  # reducer must be < 1 (we use le=1 but 1 is not a reducer)
```

Note: The spec said `reducer: ... gt=0, le=1`. Adjust test for `le=1` → 1.0 is accepted; reject 1.0001:

```python
    def test_reducer_upper_bound(self) -> None:
        SetupEntry(**self._base(reducer=0.5))
        SetupEntry(**self._base(reducer=1.0))     # boundary allowed
        with pytest.raises(ValidationError):
            SetupEntry(**self._base(reducer=1.0001))
```

- [ ] **Step 8.2: Run, expect failure**

Run: `uv run pytest tests/profile/test_schemas.py::TestSetupEntry -v`
Expected: ImportError.

- [ ] **Step 8.3: Implement SetupEntry**

Append to `src/nadir/profile/schemas.py`:

```python
from pydantic import model_validator


class SetupEntry(BaseModel):
    """A reusable gear combination in ``setups.toml``."""

    slug: str
    name: str
    mode: Literal["visual", "imaging"]
    telescope: str
    camera: str | None = None
    eyepiece: str | None = None
    barlow: float = Field(default=1.0, gt=0)
    reducer: float | None = Field(default=None, gt=0, le=1)
    filters: list[str] = Field(default_factory=list)
    mount: str | None = None
    coma_corrector: bool = False
    flattener: bool = False
    default_location: str | None = None
    notes: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _validate_mode_requires_component(self) -> SetupEntry:
        if self.mode == "imaging" and self.camera is None:
            raise ValueError("setup in 'imaging' mode requires camera")
        if self.mode == "visual" and self.eyepiece is None:
            raise ValueError("setup in 'visual' mode requires eyepiece")
        if self.reducer is not None and self.barlow != 1.0:
            raise ValueError("barlow and reducer are mutually exclusive in a setup")
        return self

    model_config = ConfigDict(frozen=True, extra="forbid")
```

- [ ] **Step 8.4: Run schema tests**

Run: `uv run pytest tests/profile/test_schemas.py -v`
Expected: all green.

- [ ] **Step 8.5: Implement setup wrappers + validate_setup_references**

Append to `src/nadir/profile/store.py`:

```python
from nadir.profile.schemas import SetupEntry
from dataclasses import dataclass

_SETUPS_FILE = "setups.toml"


@dataclass(frozen=True)
class BrokenReference:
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
    return _load_entity_file(_SETUPS_FILE, SetupEntry)


def save_setup(entry: SetupEntry, *, overwrite_existing: bool = False) -> None:
    _save_entity(_SETUPS_FILE, SetupEntry, entry, overwrite_existing=overwrite_existing)


def remove_setup(slug: str) -> SetupEntry:
    return _remove_entity(_SETUPS_FILE, SetupEntry, slug)


def validate_setup_references(setup: SetupEntry) -> list[BrokenReference]:
    """Check that a setup's slug refs exist in their respective catalogs.

    Returns the list of broken references (empty if all good).  Does NOT raise;
    callers decide whether to ignore the broken refs (e.g. on simple listing)
    or to raise ``BrokenReferenceError`` (when actually using the setup).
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
```

- [ ] **Step 8.6: Test for `validate_setup_references`**

Append to `tests/profile/test_store.py`:

```python
class TestSetupReferences:
    def test_valid_setup_returns_empty(self) -> None:
        from datetime import UTC, datetime
        from nadir.profile.schemas import (
            CameraEntry, SetupEntry, TelescopeEntry,
        )
        now = datetime(2026, 5, 11, tzinfo=UTC)
        store.save_telescope(TelescopeEntry(
            slug="newton-1200", name="N", optical_design="newton",
            focal_mm=1200, aperture_mm=200, created_at=now,
        ))
        store.save_camera(CameraEntry(
            slug="asi533", name="C", sensor_type="mono",
            pixel_um=3.76, sensor_width_mm=11.31, sensor_height_mm=11.31,
            created_at=now,
        ))
        setup = SetupEntry(
            slug="s1", name="S1", mode="imaging",
            telescope="newton-1200", camera="asi533",
            created_at=now,
        )
        assert store.validate_setup_references(setup) == []

    def test_broken_telescope(self) -> None:
        from datetime import UTC, datetime
        from nadir.profile.schemas import SetupEntry
        setup = SetupEntry(
            slug="s1", name="S1", mode="imaging",
            telescope="ghost", camera=None,
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )
        # camera=None violates the imaging validator — use eyepiece-mode instead
        setup_visual = SetupEntry(
            slug="s2", name="S2", mode="visual",
            telescope="ghost", eyepiece="also-ghost",
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )
        broken = store.validate_setup_references(setup_visual)
        kinds = {b.field for b in broken}
        assert "telescope" in kinds
        assert "eyepiece" in kinds
```

- [ ] **Step 8.7: Run all + commit**

```bash
uv run pytest tests/profile/ -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/profile/schemas.py src/nadir/profile/store.py tests/profile/test_schemas.py tests/profile/test_store.py
git commit -m "feat(profile): SetupEntry + setup-reference validation"
```

---

## Task 9: Shorthand resolution (`resolve.py`)

The single most complex piece of the sprint.  Designed to fit in one module that's testable independently of MCP.

**Files:**
- Create: `src/nadir/profile/resolve.py`
- Create: `tests/profile/test_resolve.py`

- [ ] **Step 9.1: Sketch the API and write the first failing test**

Write `tests/profile/test_resolve.py`:

```python
"""Tests for nadir.profile.resolve — shorthand → (Location, Equipment)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.schemas import Equipment, Location
from nadir.profile import store
from nadir.profile.resolve import (
    ConflictingArgumentsError,
    NoDefaultSetupError,
    resolve_observation_context,
)
from nadir.profile.schemas import (
    CameraEntry,
    EyepieceEntry,
    LocationEntry,
    ProfileMeta,
    SetupEntry,
    TelescopeEntry,
)

NOW = datetime(2026, 5, 11, tzinfo=UTC)


def _seed_basic_catalog() -> None:
    store.save_location(LocationEntry(
        slug="pedralba", name="Pedralba",
        latitude=41.99, longitude=-6.71, elevation_m=848.0, bortle=2,
        created_at=NOW,
    ))
    store.save_telescope(TelescopeEntry(
        slug="newton-1200", name="Newton 1200",
        optical_design="newton", focal_mm=1200, aperture_mm=200,
        created_at=NOW,
    ))
    store.save_camera(CameraEntry(
        slug="asi533", name="ASI533",
        sensor_type="mono", pixel_um=3.76,
        sensor_width_mm=11.31, sensor_height_mm=11.31,
        created_at=NOW,
    ))
    store.save_eyepiece(EyepieceEntry(
        slug="ethos-21", name="Ethos 21",
        focal_mm=21, afov_deg=100,
        created_at=NOW,
    ))
    store.save_setup(SetupEntry(
        slug="img-newton-asi533",
        name="Imaging combo", mode="imaging",
        telescope="newton-1200", camera="asi533",
        created_at=NOW,
    ))
    store.save_setup(SetupEntry(
        slug="vis-newton-ethos",
        name="Visual combo", mode="visual",
        telescope="newton-1200", eyepiece="ethos-21",
        created_at=NOW,
    ))


class TestResolveLocation:
    def test_dict_passes_through(self) -> None:
        loc, _ = resolve_observation_context(
            location={"name": "x", "latitude": 0.0, "longitude": 0.0, "elevation_m": 0.0},
            setup="img-newton-asi533",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert loc.name == "x"

    def test_slug_resolves_to_location(self) -> None:
        _seed_basic_catalog()
        loc, _ = resolve_observation_context(
            location="pedralba",
            setup="img-newton-asi533",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert isinstance(loc, Location)
        assert loc.name == "Pedralba"
        assert loc.bortle == 2

    def test_none_uses_default_location(self) -> None:
        _seed_basic_catalog()
        store.save_profile(ProfileMeta(default_location="pedralba"))
        loc, _ = resolve_observation_context(
            location=None,
            setup="img-newton-asi533",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert loc.name == "Pedralba"

    def test_none_without_default_errors(self) -> None:
        _seed_basic_catalog()
        with pytest.raises(store.ProfileEntryNotFound, match="location"):
            resolve_observation_context(
                location=None,
                setup="img-newton-asi533",
                telescope=None, camera=None, eyepiece=None,
                barlow=None, reducer=None, filters=None,
                required_mode="imaging",
            )

    def test_unknown_slug_errors_with_suggestion(self) -> None:
        _seed_basic_catalog()
        with pytest.raises(store.ProfileEntryNotFound) as exc:
            resolve_observation_context(
                location="ghost",
                setup="img-newton-asi533",
                telescope=None, camera=None, eyepiece=None,
                barlow=None, reducer=None, filters=None,
                required_mode="imaging",
            )
        msg = str(exc.value)
        assert "ghost" in msg
        assert "register_missing" in msg

    def test_dict_missing_lat_lon_errors(self) -> None:
        _seed_basic_catalog()
        with pytest.raises(ValueError, match="latitude"):
            resolve_observation_context(
                location={"name": "x"},
                setup="img-newton-asi533",
                telescope=None, camera=None, eyepiece=None,
                barlow=None, reducer=None, filters=None,
                required_mode="imaging",
            )


class TestResolveEquipmentFromSetup:
    def test_imaging_setup_expands(self) -> None:
        _seed_basic_catalog()
        _, eq = resolve_observation_context(
            location="pedralba",
            setup="img-newton-asi533",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert isinstance(eq, Equipment)
        assert eq.focal_length_mm == 1200
        assert eq.aperture_mm == 200
        assert eq.pixel_um == 3.76
        assert eq.sensor_width_mm == 11.31

    def test_visual_setup_expands(self) -> None:
        _seed_basic_catalog()
        _, eq = resolve_observation_context(
            location="pedralba",
            setup="vis-newton-ethos",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="visual",
        )
        # In visual mode the sensor fields are derived from the eyepiece:
        # we expose AFOV via Equipment.sensor_width/height_mm computed against focal.
        # Implementation detail covered in Step 9.3 — assert the obvious eq.focal:
        assert eq.focal_length_mm == 1200


class TestResolveOverrides:
    def test_inline_barlow_overrides_setup(self) -> None:
        _seed_basic_catalog()
        _, eq = resolve_observation_context(
            location="pedralba",
            setup="img-newton-asi533",
            telescope=None, camera=None, eyepiece=None,
            barlow=2.0, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert eq.barlow == 2.0

    def test_inline_camera_overrides_setup_camera(self) -> None:
        _seed_basic_catalog()
        # Use ad-hoc camera dict (not from catalog)
        ad_hoc_camera = {
            "type": "osc",
            "pixel_um": 4.78,
            "sensor_width_mm": 23.5,
            "sensor_height_mm": 15.7,
        }
        _, eq = resolve_observation_context(
            location="pedralba",
            setup="img-newton-asi533",
            telescope=None,
            camera=ad_hoc_camera,
            eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert eq.pixel_um == 4.78
        assert eq.sensor_width_mm == 23.5

    def test_components_only_no_setup(self) -> None:
        _seed_basic_catalog()
        _, eq = resolve_observation_context(
            location="pedralba",
            setup=None,
            telescope="newton-1200",
            camera="asi533",
            eyepiece=None,
            barlow=1.0, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert eq.focal_length_mm == 1200
        assert eq.pixel_um == 3.76

    def test_conflicting_visual_setup_plus_camera(self) -> None:
        _seed_basic_catalog()
        ad_hoc_camera = {
            "type": "osc", "pixel_um": 4.78,
            "sensor_width_mm": 23.5, "sensor_height_mm": 15.7,
        }
        with pytest.raises(ConflictingArgumentsError, match="visual"):
            resolve_observation_context(
                location="pedralba",
                setup="vis-newton-ethos",
                telescope=None,
                camera=ad_hoc_camera,
                eyepiece=None,
                barlow=None, reducer=None, filters=None,
                required_mode="visual",
            )


class TestResolveDefaults:
    def test_required_mode_imaging_uses_default(self) -> None:
        _seed_basic_catalog()
        store.save_profile(ProfileMeta(
            default_location="pedralba",
            default_imaging_setup="img-newton-asi533",
        ))
        loc, eq = resolve_observation_context(
            location=None, setup=None,
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert loc.name == "Pedralba"
        assert eq.focal_length_mm == 1200
        assert eq.pixel_um == 3.76

    def test_required_mode_visual_uses_default(self) -> None:
        _seed_basic_catalog()
        store.save_profile(ProfileMeta(
            default_location="pedralba",
            default_visual_setup="vis-newton-ethos",
        ))
        _, eq = resolve_observation_context(
            location=None, setup=None,
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="visual",
        )
        assert eq.focal_length_mm == 1200

    def test_no_default_for_mode_errors(self) -> None:
        _seed_basic_catalog()
        store.save_profile(ProfileMeta(default_location="pedralba"))
        with pytest.raises(NoDefaultSetupError, match="imaging"):
            resolve_observation_context(
                location=None, setup=None,
                telescope=None, camera=None, eyepiece=None,
                barlow=None, reducer=None, filters=None,
                required_mode="imaging",
            )


class TestResolveBrokenReferences:
    def test_using_broken_setup_raises(self) -> None:
        _seed_basic_catalog()
        # Manually save a setup with a broken telescope ref
        store.save_setup(SetupEntry(
            slug="broken", name="B", mode="visual",
            telescope="missing-scope", eyepiece="ethos-21",
            created_at=NOW,
        ))
        with pytest.raises(store.BrokenReferenceError, match="missing-scope"):
            resolve_observation_context(
                location="pedralba",
                setup="broken",
                telescope=None, camera=None, eyepiece=None,
                barlow=None, reducer=None, filters=None,
                required_mode="visual",
            )
```

- [ ] **Step 9.2: Run, expect failure**

Run: `uv run pytest tests/profile/test_resolve.py -v`
Expected: `ImportError: cannot import name 'resolve_observation_context'`.

- [ ] **Step 9.3: Implement resolve.py**

Write `src/nadir/profile/resolve.py`:

```python
"""Shorthand resolution for calculation tools.

Converts user-friendly shorthand (slugs, partial dicts, omitted args) into
fully-formed ``Location`` and ``Equipment`` objects from
``nadir.core.schemas``.

Resolution precedence for equipment (highest first):
    1. Inline component arguments (telescope, camera, eyepiece, barlow, ...).
    2. Expansion of ``setup`` slug.
    3. Mode-appropriate default setup from ``ProfileMeta``.

For location:
    1. ``location`` argument (dict or slug).
    2. The expanded setup's ``default_location`` if present.
    3. ``ProfileMeta.default_location``.
"""

from __future__ import annotations

from typing import Any, Literal

from nadir.core.schemas import Equipment, Location
from nadir.profile import store
from nadir.profile.schemas import (
    CameraEntry,
    EyepieceEntry,
    LocationEntry,
    SetupEntry,
    TelescopeEntry,
)


class NoDefaultSetupError(ValueError):
    """Tool needs equipment, nothing passed, no default configured for mode."""


class ConflictingArgumentsError(ValueError):
    """Inline components conflict with the expanded setup (e.g. camera on a visual setup)."""


def resolve_observation_context(
    *,
    location: dict[str, Any] | str | None,
    setup: str | None,
    telescope: dict[str, Any] | str | None,
    camera: dict[str, Any] | str | None,
    eyepiece: dict[str, Any] | str | None,
    barlow: float | None,
    reducer: float | None,
    filters: list[str] | None,
    required_mode: Literal["visual", "imaging"] | None,
) -> tuple[Location, Equipment]:
    """Apply precedence rules and return validated Location + Equipment.

    Raises:
        ProfileEntryNotFound: a slug was referenced but is missing.
        NoDefaultSetupError: no equipment provided and no default for ``required_mode``.
        ConflictingArgumentsError: e.g. visual setup + camera override.
        BrokenReferenceError: the resolved setup references missing entries.
    """
    profile = store.load_profile()
    resolved_location = _resolve_location(location, profile)
    resolved_equipment = _resolve_equipment(
        setup=setup,
        telescope=telescope,
        camera=camera,
        eyepiece=eyepiece,
        barlow=barlow,
        reducer=reducer,
        filters=filters,
        required_mode=required_mode,
        profile=profile,
    )
    # Allow the setup's own default_location to override the global default
    # when caller didn't pass anything explicit.
    if location is None and resolved_location is None:
        setup_obj = _peek_setup(setup, required_mode, profile)
        if setup_obj is not None and setup_obj.default_location is not None:
            resolved_location = _location_from_slug(setup_obj.default_location)

    if resolved_location is None:
        raise store.ProfileEntryNotFound(
            "No location resolved. Pass location=<slug> or location=<dict>, "
            "set ProfileMeta.default_location, or call nadir_register_missing("
            "kind='location', hint=...) to register one."
        )
    if resolved_equipment is None:
        # _resolve_equipment already raised — defensive
        raise RuntimeError("internal: equipment resolution returned None")
    return resolved_location, resolved_equipment


# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------


def _resolve_location(
    arg: dict[str, Any] | str | None,
    profile: object,
) -> Location | None:
    if isinstance(arg, dict):
        if "latitude" not in arg or "longitude" not in arg:
            raise ValueError(
                "Location dict requires at least 'latitude' and 'longitude'. "
                "To reference a saved location, pass its slug as a string."
            )
        return Location.model_validate(arg)
    if isinstance(arg, str):
        return _location_from_slug(arg)
    # arg is None — check ProfileMeta.default_location
    default = getattr(profile, "default_location", None)
    if isinstance(default, str):
        return _location_from_slug(default)
    return None


def _location_from_slug(slug: str) -> Location:
    locations = store.load_locations()
    if slug not in locations:
        raise store.ProfileEntryNotFound(
            f"Location '{slug}' is not in your profile. "
            f"Register it via nadir_save_location, or call "
            f"nadir_register_missing(kind='location', hint='{slug}') for an "
            f"auto-filled draft."
        )
    return _location_entry_to_core(locations[slug])


def _location_entry_to_core(entry: LocationEntry) -> Location:
    return Location(
        name=entry.name,
        latitude=entry.latitude,
        longitude=entry.longitude,
        elevation_m=entry.elevation_m,
        bortle=entry.bortle,
    )


# ---------------------------------------------------------------------------
# Equipment
# ---------------------------------------------------------------------------


def _resolve_equipment(
    *,
    setup: str | None,
    telescope: dict[str, Any] | str | None,
    camera: dict[str, Any] | str | None,
    eyepiece: dict[str, Any] | str | None,
    barlow: float | None,
    reducer: float | None,
    filters: list[str] | None,
    required_mode: Literal["visual", "imaging"] | None,
    profile: object,
) -> Equipment:
    # 1. Decide source: explicit setup, explicit components, or default.
    setup_obj = _resolve_setup_arg(setup, required_mode, profile)

    # If neither setup nor any component is provided, error.
    no_components = telescope is None and camera is None and eyepiece is None
    if setup_obj is None and no_components:
        raise NoDefaultSetupError(
            f"No equipment provided and no default_{required_mode}_setup is "
            f"configured. Pass setup=<slug> or components, or call "
            f"nadir_set_default_{required_mode}_setup."
        )

    # Validate setup is usable.
    if setup_obj is not None:
        broken = store.validate_setup_references(setup_obj)
        if broken:
            raise store.BrokenReferenceError(setup_obj.slug, broken)

    # Detect conflicts between a saved setup's mode and the inline override.
    if setup_obj is not None:
        if setup_obj.mode == "visual" and camera is not None:
            raise ConflictingArgumentsError(
                f"Setup '{setup_obj.slug}' is visual but a camera was passed "
                f"as override. Pick a setup whose mode matches your intent, "
                f"or pass components instead of setup."
            )
        if setup_obj.mode == "imaging" and eyepiece is not None:
            raise ConflictingArgumentsError(
                f"Setup '{setup_obj.slug}' is imaging but an eyepiece was "
                f"passed as override."
            )

    # Build the final dict by layering: setup (low) → components (high).
    final = _setup_to_equipment_dict(setup_obj) if setup_obj else {}
    if telescope is not None:
        final.update(_telescope_overrides(telescope))
    if camera is not None:
        final.update(_camera_overrides(camera))
    if eyepiece is not None:
        final.update(_eyepiece_overrides(eyepiece))
    if barlow is not None:
        final["barlow"] = barlow
    if reducer is not None:
        # Reducer is multiplicative on focal length downstream — we keep it
        # as a separate field on Equipment if present, otherwise we apply it
        # by reducing focal_length_mm in-place.  For now, mirror barlow's pattern:
        final["barlow"] = final.get("barlow", 1.0) * reducer
    if filters is not None:
        final["filters"] = filters

    # Sanity: telescope info is mandatory for any Equipment.
    if "focal_length_mm" not in final or "aperture_mm" not in final:
        raise NoDefaultSetupError(
            "Equipment lacks telescope information. Pass telescope=<slug|dict> "
            "or setup=<slug>."
        )

    return Equipment.model_validate(final)


def _resolve_setup_arg(
    setup_slug: str | None,
    required_mode: Literal["visual", "imaging"] | None,
    profile: object,
) -> SetupEntry | None:
    if setup_slug is not None:
        setups = store.load_setups()
        if setup_slug not in setups:
            raise store.ProfileEntryNotFound(
                f"Setup '{setup_slug}' is not in your profile. "
                f"Available: {sorted(setups.keys())}"
            )
        return setups[setup_slug]
    # No explicit setup — pick the default for the required_mode if any.
    if required_mode == "imaging":
        default = getattr(profile, "default_imaging_setup", None)
    elif required_mode == "visual":
        default = getattr(profile, "default_visual_setup", None)
    else:
        default = None
    if isinstance(default, str):
        setups = store.load_setups()
        if default in setups:
            return setups[default]
    return None


def _peek_setup(
    setup_slug: str | None,
    required_mode: Literal["visual", "imaging"] | None,
    profile: object,
) -> SetupEntry | None:
    """Like _resolve_setup_arg but never raises — used for location lookup."""
    try:
        return _resolve_setup_arg(setup_slug, required_mode, profile)
    except store.ProfileEntryNotFound:
        return None


def _setup_to_equipment_dict(setup: SetupEntry) -> dict[str, Any]:
    """Expand a SetupEntry into an Equipment-ready dict."""
    telescopes = store.load_telescopes()
    cameras = store.load_cameras()
    eyepieces = store.load_eyepieces()
    out: dict[str, Any] = {}
    t = telescopes[setup.telescope]
    out["telescope"] = t.name
    out["focal_length_mm"] = t.focal_mm
    out["aperture_mm"] = t.aperture_mm
    if setup.camera is not None:
        c = cameras[setup.camera]
        out["camera"] = c.name
        out["pixel_um"] = c.pixel_um
        out["sensor_width_mm"] = c.sensor_width_mm
        out["sensor_height_mm"] = c.sensor_height_mm
    elif setup.eyepiece is not None:
        e = eyepieces[setup.eyepiece]
        # Visual: derive a "sensor" pretend-area from eyepiece AFOV for
        # framing math.  pixel_um is a placeholder (sampling_check is irrelevant
        # in visual).  Downstream tools that need pixel_um for imaging will
        # not be called with a visual setup.
        out["camera"] = e.name
        out["pixel_um"] = 1.0
        # AFOV (deg) × focal_mm / 57.2958 → "sensor diagonal" in mm.
        # Split equally to width/height for a square virtual sensor.
        diagonal = e.afov_deg * t.focal_mm / 57.2958
        side = diagonal / (2 ** 0.5)
        out["sensor_width_mm"] = side
        out["sensor_height_mm"] = side
    out["barlow"] = setup.barlow
    if setup.reducer is not None:
        out["barlow"] = out["barlow"] * setup.reducer
    out["filters"] = list(setup.filters)
    return out


def _telescope_overrides(arg: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(arg, str):
        telescopes = store.load_telescopes()
        if arg not in telescopes:
            raise store.ProfileEntryNotFound(
                f"Telescope '{arg}' is not in your profile."
            )
        t = telescopes[arg]
        return {
            "telescope": t.name,
            "focal_length_mm": t.focal_mm,
            "aperture_mm": t.aperture_mm,
        }
    # Inline dict
    return {
        "telescope": arg.get("name", "ad-hoc telescope"),
        "focal_length_mm": arg["focal_mm"] if "focal_mm" in arg else arg["focal_length_mm"],
        "aperture_mm": arg["aperture_mm"],
    }


def _camera_overrides(arg: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(arg, str):
        cameras = store.load_cameras()
        if arg not in cameras:
            raise store.ProfileEntryNotFound(
                f"Camera '{arg}' is not in your profile."
            )
        c = cameras[arg]
        return {
            "camera": c.name,
            "pixel_um": c.pixel_um,
            "sensor_width_mm": c.sensor_width_mm,
            "sensor_height_mm": c.sensor_height_mm,
        }
    return {
        "camera": arg.get("name", "ad-hoc camera"),
        "pixel_um": arg["pixel_um"],
        "sensor_width_mm": arg["sensor_width_mm"],
        "sensor_height_mm": arg["sensor_height_mm"],
    }


def _eyepiece_overrides(arg: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(arg, str):
        eyepieces = store.load_eyepieces()
        if arg not in eyepieces:
            raise store.ProfileEntryNotFound(
                f"Eyepiece '{arg}' is not in your profile."
            )
        e = eyepieces[arg]
        return {"_eyepiece_focal_mm": e.focal_mm, "_eyepiece_afov_deg": e.afov_deg}
    return {"_eyepiece_focal_mm": arg["focal_mm"], "_eyepiece_afov_deg": arg["afov_deg"]}
```

- [ ] **Step 9.4: Run resolve tests, expect green**

Run: `uv run pytest tests/profile/test_resolve.py -v`
Expected: all green.  If `Equipment.model_validate` rejects fields, adjust `_setup_to_equipment_dict` accordingly — read `nadir.core.schemas.Equipment` first to confirm its field list.

- [ ] **Step 9.5: Quality gates**

Run: `uv run ruff check . && uv run mypy src tests`
Expected: clean.

- [ ] **Step 9.6: Commit**

```bash
git add src/nadir/profile/resolve.py tests/profile/test_resolve.py
git commit -m "feat(profile): shorthand resolution (location|setup|components → Location+Equipment)"
```

---

## Task 10: MCP — 5 save tools

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Create: `tests/test_mcp_profile_save.py`

- [ ] **Step 10.1: Failing test for `nadir_save_location`**

Write `tests/test_mcp_profile_save.py`:

```python
"""Tests for the nadir_save_<entity> MCP tools."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.mcp.server import (
    save_camera,
    save_eyepiece,
    save_location,
    save_setup,
    save_telescope,
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestSaveLocation:
    async def test_returns_entry_with_slug(self) -> None:
        result = await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        assert result["slug"] == "pedralba"
        assert result["name"] == "Pedralba"

    async def test_persists(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        loaded = store.load_locations()
        assert "pedralba" in loaded

    async def test_explicit_slug_wins(self) -> None:
        result = await save_location(
            slug="custom", name="Pedralba",
            latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        assert result["slug"] == "custom"

    async def test_collision_appends_suffix(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        result = await save_location(
            name="Pedralba", latitude=42.0, longitude=-6.7, elevation_m=850,
        )
        assert result["slug"] == "pedralba-2"

    async def test_overwrite_existing_required_for_same_slug(self) -> None:
        await save_location(
            slug="pedralba", name="Pedralba",
            latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        with pytest.raises(store.ProfileEntryExists):
            await save_location(
                slug="pedralba", name="Pedralba",
                latitude=42.0, longitude=-6.7, elevation_m=850,
                overwrite_existing=False,
            )

    async def test_overwrite_true_replaces(self) -> None:
        await save_location(
            slug="pedralba", name="Pedralba",
            latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        result = await save_location(
            slug="pedralba", name="Pedralba",
            latitude=42.0, longitude=-6.7, elevation_m=850,
            overwrite_existing=True,
        )
        assert result["elevation_m"] == 850
```

(Similar test classes follow for telescope/camera/eyepiece/setup — see Steps 10.5+.)

- [ ] **Step 10.2: Run, expect failure**

Run: `uv run pytest tests/test_mcp_profile_save.py::TestSaveLocation -v`
Expected: `ImportError: cannot import name 'save_location' from 'nadir.mcp.server'`.

- [ ] **Step 10.3: Add the `save_*` tools to `server.py`**

Open `src/nadir/mcp/server.py`. Add imports near the top:

```python
from datetime import UTC

from nadir.profile import store
from nadir.profile.schemas import (
    CameraEntry,
    EyepieceEntry,
    LocationEntry,
    SetupEntry,
    TelescopeEntry,
)
```

Add a write-tool annotation preset near the existing presets:

```python
_OFFLINE_WRITE_ADDITIVE: dict[str, bool] = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_OFFLINE_WRITE_DESTRUCTIVE: dict[str, bool] = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": False,
    "openWorldHint": False,
}
```

Add the five `save_*` tools. Append before the `def main():` at the bottom of `server.py`:

```python
# ---------------------------------------------------------------------------
# Profile — save_* tools
# ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


@mcp.tool(
    name="nadir_save_location",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=LocationEntry.model_json_schema(),
)
async def save_location(
    name: str,
    latitude: float,
    longitude: float,
    elevation_m: float,
    slug: str | None = None,
    bortle: int | None = None,
    sqm_mag_arcsec2: float | None = None,
    horizon_obstruction_deg: float | None = None,
    timezone: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Location in the user profile.

    When to use:
        After ``nadir_register_missing(kind="location", hint=...)`` returned a
        payload and the user confirmed the data.

    Slug behaviour:
        - If ``slug`` is omitted, it is auto-generated from ``name`` (brand /
          linguistic noise stripped; collisions resolved by ``-2``, ``-3`` …).
        - If ``slug`` is provided, it is used verbatim.

    Existing entries:
        - With ``overwrite_existing=False`` (default), a duplicate slug raises
          ``ProfileEntryExists`` so the agent can surface the conflict.
        - With ``overwrite_existing=True``, the existing entry is replaced
          atomically (a ``.bak`` of the previous file is kept).

    Returns:
        The saved entry as a dict including the resolved ``slug``.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_locations().keys()), kind="location")
    entry = LocationEntry(
        slug=slug, name=name,
        latitude=latitude, longitude=longitude, elevation_m=elevation_m,
        bortle=bortle, sqm_mag_arcsec2=sqm_mag_arcsec2,
        horizon_obstruction_deg=horizon_obstruction_deg,
        timezone=timezone, notes=notes,
        created_at=_now(),
    )
    store.save_location(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_telescope",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=TelescopeEntry.model_json_schema(),
)
async def save_telescope(
    name: str,
    optical_design: str,
    focal_mm: float,
    aperture_mm: float,
    slug: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Telescope in the user profile.

    Use after gathering specs via WebSearch + user confirmation following a
    ``nadir_register_missing(kind="telescope", ...)``.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_telescopes().keys()), kind="telescope")
    entry = TelescopeEntry(
        slug=slug, name=name,
        optical_design=optical_design,  # type: ignore[arg-type]
        focal_mm=focal_mm, aperture_mm=aperture_mm,
        notes=notes, created_at=_now(),
    )
    store.save_telescope(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_camera",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=CameraEntry.model_json_schema(),
)
async def save_camera(
    name: str,
    sensor_type: str,
    pixel_um: float,
    sensor_width_mm: float,
    sensor_height_mm: float,
    slug: str | None = None,
    resolution_x_px: int | None = None,
    resolution_y_px: int | None = None,
    cooled: bool | None = None,
    read_noise_e: float | None = None,
    full_well_e: int | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Camera in the user profile."""
    if slug is None:
        slug = store.slugify(name, set(store.load_cameras().keys()), kind="camera")
    entry = CameraEntry(
        slug=slug, name=name,
        sensor_type=sensor_type,  # type: ignore[arg-type]
        pixel_um=pixel_um,
        sensor_width_mm=sensor_width_mm, sensor_height_mm=sensor_height_mm,
        resolution_x_px=resolution_x_px, resolution_y_px=resolution_y_px,
        cooled=cooled, read_noise_e=read_noise_e, full_well_e=full_well_e,
        notes=notes, created_at=_now(),
    )
    store.save_camera(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_eyepiece",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=EyepieceEntry.model_json_schema(),
)
async def save_eyepiece(
    name: str,
    focal_mm: float,
    afov_deg: float,
    slug: str | None = None,
    barrel_mm: float | None = None,
    eye_relief_mm: float | None = None,
    optical_design: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) an Eyepiece in the user profile."""
    if slug is None:
        slug = store.slugify(name, set(store.load_eyepieces().keys()), kind="eyepiece")
    entry = EyepieceEntry(
        slug=slug, name=name,
        focal_mm=focal_mm, afov_deg=afov_deg,
        barrel_mm=barrel_mm,  # type: ignore[arg-type]
        eye_relief_mm=eye_relief_mm,
        optical_design=optical_design,
        notes=notes, created_at=_now(),
    )
    store.save_eyepiece(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")


@mcp.tool(
    name="nadir_save_setup",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=SetupEntry.model_json_schema(),
)
async def save_setup(
    name: str,
    mode: str,
    telescope: str,
    slug: str | None = None,
    camera: str | None = None,
    eyepiece: str | None = None,
    barlow: float = 1.0,
    reducer: float | None = None,
    filters: list[str] | None = None,
    mount: str | None = None,
    coma_corrector: bool = False,
    flattener: bool = False,
    default_location: str | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) a Setup in the user profile.

    The setup references telescope, camera/eyepiece, default_location by slug.
    Those refs must already exist in the catalog at save time.
    """
    if slug is None:
        slug = store.slugify(name, set(store.load_setups().keys()), kind="setup")
    entry = SetupEntry(
        slug=slug, name=name,
        mode=mode,  # type: ignore[arg-type]
        telescope=telescope, camera=camera, eyepiece=eyepiece,
        barlow=barlow, reducer=reducer,
        filters=filters or [],
        mount=mount,
        coma_corrector=coma_corrector, flattener=flattener,
        default_location=default_location,
        notes=notes, created_at=_now(),
    )
    store.save_setup(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")
```

- [ ] **Step 10.4: Run save tests, expect green**

Run: `uv run pytest tests/test_mcp_profile_save.py::TestSaveLocation -v`
Expected: 6 passed.

- [ ] **Step 10.5: Add abbreviated tests for the other four save tools**

Append to `tests/test_mcp_profile_save.py`:

```python
class TestSaveTelescope:
    async def test_minimal_save(self) -> None:
        r = await save_telescope(
            name="Newton 1200", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        assert r["slug"] == "newton-1200"
        assert r["focal_mm"] == 1200


class TestSaveCamera:
    async def test_minimal_save(self) -> None:
        r = await save_camera(
            name="ASI533MM", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11.31, sensor_height_mm=11.31,
        )
        assert r["sensor_type"] == "mono"
        assert r["slug"] == "asi533mm"


class TestSaveEyepiece:
    async def test_minimal_save(self) -> None:
        r = await save_eyepiece(name="Ethos 21", focal_mm=21, afov_deg=100)
        assert r["focal_mm"] == 21
        assert r["slug"] == "ethos-21"


class TestSaveSetup:
    async def test_imaging_setup(self) -> None:
        # Save deps first
        await save_telescope(
            name="Newton 1200", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        await save_camera(
            name="ASI533MM", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11.31, sensor_height_mm=11.31,
        )
        r = await save_setup(
            name="Imaging combo", mode="imaging",
            telescope="newton-1200", camera="asi533mm",
        )
        assert r["mode"] == "imaging"
        assert r["camera"] == "asi533mm"

    async def test_imaging_setup_missing_camera_fails(self) -> None:
        await save_telescope(
            name="Newton 1200", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        with pytest.raises(Exception, match="imaging"):
            await save_setup(
                name="Bad combo", mode="imaging",
                telescope="newton-1200",
            )
```

- [ ] **Step 10.6: Run, expect green**

Run: `uv run pytest tests/test_mcp_profile_save.py -v`
Expected: all passed.

- [ ] **Step 10.7: Quality gates + commit**

```bash
uv run ruff check . && uv run mypy src tests
git add src/nadir/mcp/server.py tests/test_mcp_profile_save.py
git commit -m "feat(mcp): nadir_save_<entity> tools (location/telescope/camera/eyepiece/setup)"
```

---

## Task 11: MCP — 5 remove tools with dependency listing

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Create: `tests/test_mcp_profile_remove.py`

- [ ] **Step 11.1: Failing tests**

Write `tests/test_mcp_profile_remove.py`:

```python
"""Tests for the nadir_remove_<entity> MCP tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from nadir.mcp.server import (
    remove_camera, remove_eyepiece, remove_location, remove_setup, remove_telescope,
    save_camera, save_eyepiece, save_location, save_setup, save_telescope,
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestRemoveSimple:
    async def test_remove_returns_entry(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        removed = await remove_location(slug="pedralba")
        assert removed["slug"] == "pedralba"
        assert "pedralba" not in store.load_locations()

    async def test_remove_missing_errors(self) -> None:
        with pytest.raises(store.ProfileEntryNotFound):
            await remove_location(slug="ghost")


class TestRemoveWithDependents:
    async def _seed(self) -> None:
        await save_telescope(
            name="Newton", optical_design="newton",
            focal_mm=1200, aperture_mm=200,
        )
        await save_camera(
            name="Cam", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11, sensor_height_mm=11,
        )
        await save_setup(
            name="Combo", mode="imaging",
            telescope="newton", camera="cam",
        )

    async def test_remove_telescope_with_dependents_fails_with_list(self) -> None:
        await self._seed()
        with pytest.raises(ValueError) as exc:
            await remove_telescope(slug="newton")
        msg = str(exc.value)
        assert "combo" in msg.lower()
        assert "setup" in msg.lower()

    async def test_remove_camera_with_dependents_fails(self) -> None:
        await self._seed()
        with pytest.raises(ValueError, match="combo"):
            await remove_camera(slug="cam")

    async def test_remove_setup_works_independently(self) -> None:
        await self._seed()
        removed = await remove_setup(slug="combo")
        assert removed["slug"] == "combo"
```

- [ ] **Step 11.2: Implement remove tools**

Append to `src/nadir/mcp/server.py`:

```python
# ---------------------------------------------------------------------------
# Profile — remove_* tools
# ---------------------------------------------------------------------------


def _setups_referencing(field: str, slug: str) -> list[str]:
    """Return list of setup slugs whose ``field`` equals ``slug``."""
    return [
        s.slug for s in store.load_setups().values()
        if getattr(s, field, None) == slug
    ]


@mcp.tool(
    name="nadir_remove_location",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_location(slug: str) -> dict[str, Any]:
    """Remove a Location from the user profile.

    Fails listing dependent setups if any reference this location as their
    ``default_location``. The agent should ask the user how to proceed: edit
    the dependent setups, or remove them too.
    """
    dependents = _setups_referencing("default_location", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove location '{slug}': referenced as default_location "
            f"by setups: {', '.join(dependents)}. Edit those setups or remove "
            f"them first."
        )
    removed = store.remove_location(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_telescope",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_telescope(slug: str) -> dict[str, Any]:
    """Remove a Telescope. Fails if any setup references it."""
    dependents = _setups_referencing("telescope", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove telescope '{slug}': used by setups: "
            f"{', '.join(dependents)}. Edit or remove those setups first."
        )
    removed = store.remove_telescope(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_camera",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_camera(slug: str) -> dict[str, Any]:
    """Remove a Camera. Fails if any setup references it."""
    dependents = _setups_referencing("camera", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove camera '{slug}': used by setups: "
            f"{', '.join(dependents)}. Edit or remove those setups first."
        )
    removed = store.remove_camera(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_eyepiece",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_eyepiece(slug: str) -> dict[str, Any]:
    """Remove an Eyepiece. Fails if any setup references it."""
    dependents = _setups_referencing("eyepiece", slug)
    if dependents:
        raise ValueError(
            f"Cannot remove eyepiece '{slug}': used by setups: "
            f"{', '.join(dependents)}. Edit or remove those setups first."
        )
    removed = store.remove_eyepiece(slug)
    return removed.model_dump(mode="json")


@mcp.tool(
    name="nadir_remove_setup",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
)
async def remove_setup(slug: str) -> dict[str, Any]:
    """Remove a Setup. No cascading effects."""
    removed = store.remove_setup(slug)
    return removed.model_dump(mode="json")
```

- [ ] **Step 11.3: Run + commit**

```bash
uv run pytest tests/test_mcp_profile_remove.py -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/mcp/server.py tests/test_mcp_profile_remove.py
git commit -m "feat(mcp): nadir_remove_<entity> tools with dependency listing"
```

---

## Task 12: MCP — 3 set_default tools

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Create: `tests/test_mcp_profile_defaults.py`

- [ ] **Step 12.1: Failing tests**

Write `tests/test_mcp_profile_defaults.py`:

```python
"""Tests for nadir_set_default_* tools."""

from __future__ import annotations

from pathlib import Path

import pytest

from nadir.mcp.server import (
    save_camera, save_location, save_setup, save_telescope,
    set_default_imaging_setup, set_default_location, set_default_visual_setup,
    save_eyepiece,
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestSetDefaultLocation:
    async def test_sets_existing_slug(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        result = await set_default_location(slug="pedralba")
        assert result["default_location"] == "pedralba"

    async def test_clears_with_none(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        await set_default_location(slug="pedralba")
        result = await set_default_location(slug=None)
        assert result["default_location"] is None

    async def test_missing_slug_errors(self) -> None:
        with pytest.raises(store.ProfileEntryNotFound):
            await set_default_location(slug="ghost")


class TestSetDefaultImagingSetup:
    async def _seed(self) -> None:
        await save_telescope(
            name="N", optical_design="newton", focal_mm=1200, aperture_mm=200,
        )
        await save_camera(
            name="C", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11, sensor_height_mm=11,
        )
        await save_setup(
            name="Combo", mode="imaging", telescope="n", camera="c",
        )

    async def test_sets_setup(self) -> None:
        await self._seed()
        result = await set_default_imaging_setup(slug="combo")
        assert result["default_imaging_setup"] == "combo"

    async def test_visual_setup_rejected_for_imaging_default(self) -> None:
        await save_telescope(
            name="N", optical_design="newton", focal_mm=1200, aperture_mm=200,
        )
        await save_eyepiece(name="E", focal_mm=21, afov_deg=100)
        await save_setup(
            name="VisCombo", mode="visual", telescope="n", eyepiece="e",
        )
        with pytest.raises(ValueError, match="mode='visual'"):
            await set_default_imaging_setup(slug="viscombo")
```

- [ ] **Step 12.2: Implement set_default_* tools**

Append to `src/nadir/mcp/server.py`:

```python
# ---------------------------------------------------------------------------
# Profile — set_default_* tools
# ---------------------------------------------------------------------------


@mcp.tool(
    name="nadir_set_default_location",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=__import__("nadir.profile.schemas", fromlist=["ProfileMeta"]).ProfileMeta.model_json_schema(),
)
async def set_default_location(slug: str | None) -> dict[str, Any]:
    """Set or clear the user's default observing location.

    Passing ``slug=None`` clears the default.
    """
    if slug is not None:
        locations = store.load_locations()
        if slug not in locations:
            raise store.ProfileEntryNotFound(
                f"Location '{slug}' not in profile. Available: {sorted(locations)}"
            )
    meta = store.load_profile()
    updated = meta.model_copy(update={"default_location": slug})
    store.save_profile(updated)
    return updated.model_dump(mode="json")


@mcp.tool(
    name="nadir_set_default_imaging_setup",
    annotations=_OFFLINE_WRITE_ADDITIVE,
)
async def set_default_imaging_setup(slug: str | None) -> dict[str, Any]:
    """Set or clear the default imaging setup.  ``slug=None`` clears."""
    if slug is not None:
        setups = store.load_setups()
        if slug not in setups:
            raise store.ProfileEntryNotFound(
                f"Setup '{slug}' not in profile. Available: {sorted(setups)}"
            )
        if setups[slug].mode != "imaging":
            raise ValueError(
                f"Setup '{slug}' has mode='{setups[slug].mode}', cannot be "
                f"used as default_imaging_setup."
            )
    meta = store.load_profile()
    updated = meta.model_copy(update={"default_imaging_setup": slug})
    store.save_profile(updated)
    return updated.model_dump(mode="json")


@mcp.tool(
    name="nadir_set_default_visual_setup",
    annotations=_OFFLINE_WRITE_ADDITIVE,
)
async def set_default_visual_setup(slug: str | None) -> dict[str, Any]:
    """Set or clear the default visual setup.  ``slug=None`` clears."""
    if slug is not None:
        setups = store.load_setups()
        if slug not in setups:
            raise store.ProfileEntryNotFound(
                f"Setup '{slug}' not in profile. Available: {sorted(setups)}"
            )
        if setups[slug].mode != "visual":
            raise ValueError(
                f"Setup '{slug}' has mode='{setups[slug].mode}', cannot be "
                f"used as default_visual_setup."
            )
    meta = store.load_profile()
    updated = meta.model_copy(update={"default_visual_setup": slug})
    store.save_profile(updated)
    return updated.model_dump(mode="json")
```

- [ ] **Step 12.3: Run + commit**

```bash
uv run pytest tests/test_mcp_profile_defaults.py -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/mcp/server.py tests/test_mcp_profile_defaults.py
git commit -m "feat(mcp): nadir_set_default_<kind> tools (location/imaging_setup/visual_setup)"
```

---

## Task 13: MCP — `register_missing` + `describe_profile_entry`

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Create: `tests/test_mcp_register_missing.py`
- Create: `tests/test_mcp_describe_profile_entry.py`

- [ ] **Step 13.1: Failing tests for register_missing**

Write `tests/test_mcp_register_missing.py`:

```python
"""Tests for nadir_register_missing."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from nadir.core.schemas import Location
from nadir.mcp.server import register_missing


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestRegisterMissingLocation:
    async def test_auto_resolves_via_places(self) -> None:
        fake = Location(
            name="Pedralba de la Pradería",
            latitude=41.99, longitude=-6.71, elevation_m=848.0,
        )
        with patch("nadir.feeds.places.resolve_place", AsyncMock(return_value=fake)):
            result = await register_missing(
                kind="location", hint="pedralba de la pradera",
            )
        assert result["latitude"] == 41.99
        assert result["longitude"] == -6.71
        assert result["elevation_m"] == 848.0
        assert result["_needs_confirmation"] is True
        assert "slug" in result


class TestRegisterMissingTelescope:
    async def test_returns_skeleton(self) -> None:
        result = await register_missing(
            kind="telescope", hint="GSO Newton 1200/f6",
        )
        assert result["name"] == "GSO Newton 1200/f6"
        assert result["focal_mm"] is None
        assert result["aperture_mm"] is None
        assert result["_needs_confirmation"] is True
        assert "_schema" in result  # JSON Schema metadata


class TestRegisterMissingInvalidKind:
    async def test_unknown_kind_errors(self) -> None:
        with pytest.raises(ValueError, match="kind"):
            await register_missing(kind="banana", hint="x")
```

- [ ] **Step 13.2: Failing test for describe_profile_entry**

Write `tests/test_mcp_describe_profile_entry.py`:

```python
"""Tests for nadir_describe_profile_entry."""

from __future__ import annotations

import pytest

from nadir.mcp.server import describe_profile_entry


class TestDescribeProfileEntry:
    def test_returns_location_schema(self) -> None:
        s = describe_profile_entry(kind="location")
        assert "properties" in s
        assert "latitude" in s["properties"]
        assert "bortle" in s["properties"]

    def test_returns_telescope_schema(self) -> None:
        s = describe_profile_entry(kind="telescope")
        assert "optical_design" in s["properties"]

    def test_unknown_kind_errors(self) -> None:
        with pytest.raises(ValueError, match="kind"):
            describe_profile_entry(kind="banana")
```

- [ ] **Step 13.3: Implement both tools**

Append to `src/nadir/mcp/server.py`:

```python
# ---------------------------------------------------------------------------
# Profile — assistance tools
# ---------------------------------------------------------------------------

from nadir.profile.schemas import ProfileMeta

_PROFILE_SCHEMAS: dict[str, type[BaseModel]] = {
    "location": LocationEntry,
    "telescope": TelescopeEntry,
    "camera": CameraEntry,
    "eyepiece": EyepieceEntry,
    "setup": SetupEntry,
}


@mcp.tool(
    name="nadir_register_missing",
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,  # conservative: location hits the network
    },
)
async def register_missing(kind: str, hint: str) -> dict[str, Any]:
    """Produce a pre-filled or skeleton payload for a profile entry the agent
    is about to create.

    When to use this:
        Whenever the user mentions a location/telescope/camera/eyepiece/setup
        that does not appear in ``nadir://user/<entity>``. Always before
        ``nadir_save_*``, never after.

    What you get back:
        - kind="location": a geocoded payload (latitude, longitude, elevation_m,
          name) ready to confirm with the user and pass to nadir_save_location.
        - other kinds: a skeleton with name=hint and JSON Schema metadata under
          ``_schema`` so the host knows what to ask the user.

    The ``_needs_confirmation: true`` field signals that the agent should ask
    the user to confirm before calling nadir_save_*.
    """
    if kind == "location":
        location = await _places.resolve_place(hint)
        slug_proposal = store.slugify(
            location.name, set(store.load_locations().keys()), kind="location",
        )
        return {
            "slug": slug_proposal,
            "name": location.name,
            "latitude": location.latitude,
            "longitude": location.longitude,
            "elevation_m": location.elevation_m,
            "bortle": location.bortle,
            "_needs_confirmation": True,
        }
    if kind not in _PROFILE_SCHEMAS:
        raise ValueError(
            f"Unknown kind {kind!r}. Valid: location, telescope, camera, "
            f"eyepiece, setup."
        )
    model = _PROFILE_SCHEMAS[kind]
    skeleton: dict[str, Any] = {"name": hint, "_needs_confirmation": True}
    for field_name, field in model.model_fields.items():
        if field_name in skeleton or field_name in ("slug", "created_at"):
            continue
        skeleton[field_name] = field.default if field.default is not None else None
    skeleton["_schema"] = model.model_json_schema()
    return skeleton


@mcp.tool(
    name="nadir_describe_profile_entry",
    annotations=_OFFLINE_READ_ONLY,
)
def describe_profile_entry(kind: str) -> dict[str, Any]:
    """Return the JSON Schema of a profile entry kind.

    Use this to introspect required fields, types, and constraints before
    walking the user through a complex save (e.g. camera with read_noise_e,
    full_well_e, etc.).
    """
    if kind not in _PROFILE_SCHEMAS:
        raise ValueError(
            f"Unknown kind {kind!r}. Valid: location, telescope, camera, "
            f"eyepiece, setup."
        )
    return _PROFILE_SCHEMAS[kind].model_json_schema()
```

- [ ] **Step 13.4: Run + commit**

```bash
uv run pytest tests/test_mcp_register_missing.py tests/test_mcp_describe_profile_entry.py -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/mcp/server.py tests/test_mcp_register_missing.py tests/test_mcp_describe_profile_entry.py
git commit -m "feat(mcp): nadir_register_missing + nadir_describe_profile_entry"
```

---

## Task 14: MCP — 6 `nadir://user/*` resources

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Create: `tests/test_mcp_user_resources.py`

- [ ] **Step 14.1: Failing tests**

Write `tests/test_mcp_user_resources.py`:

```python
"""Tests for nadir://user/* resources."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nadir.mcp.server import (
    save_camera, save_eyepiece, save_location, save_setup, save_telescope,
    user_cameras_resource, user_eyepieces_resource, user_locations_resource,
    user_profile_resource, user_setups_resource, user_telescopes_resource,
)


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestEmptyProfileResources:
    async def test_profile_returns_defaults(self) -> None:
        payload = json.loads(await user_profile_resource())
        assert payload["default_location"] is None
        assert payload["schema_version"] == 1

    async def test_locations_returns_empty_list(self) -> None:
        payload = json.loads(await user_locations_resource())
        assert payload == {"schema_version": 1, "entries": []}

    async def test_all_entity_resources_empty(self) -> None:
        for fn in (
            user_telescopes_resource,
            user_cameras_resource,
            user_eyepieces_resource,
            user_setups_resource,
        ):
            payload = json.loads(await fn())
            assert payload["entries"] == []


class TestPopulatedResources:
    async def test_locations_after_save(self) -> None:
        await save_location(
            name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        )
        payload = json.loads(await user_locations_resource())
        assert len(payload["entries"]) == 1
        assert payload["entries"][0]["slug"] == "pedralba"

    async def test_setups_listing(self) -> None:
        await save_telescope(
            name="N", optical_design="newton", focal_mm=1200, aperture_mm=200,
        )
        await save_camera(
            name="C", sensor_type="mono", pixel_um=3.76,
            sensor_width_mm=11, sensor_height_mm=11,
        )
        await save_setup(
            name="Combo", mode="imaging", telescope="n", camera="c",
        )
        payload = json.loads(await user_setups_resource())
        slugs = [e["slug"] for e in payload["entries"]]
        assert "combo" in slugs
```

- [ ] **Step 14.2: Implement the resources**

Append to `src/nadir/mcp/server.py`:

```python
# ---------------------------------------------------------------------------
# Profile — user/* resources
# ---------------------------------------------------------------------------


def _entries_payload(entries: dict[str, BaseModel]) -> str:
    """Build the JSON payload for a user/<entity> resource."""
    return json.dumps(
        {
            "schema_version": store.CURRENT_SCHEMA_VERSION,
            "entries": [e.model_dump(mode="json") for e in entries.values()],
        },
        indent=2,
    )


@mcp.resource(
    "nadir://user/profile",
    name="User profile defaults",
    title="User profile defaults",
    description="The user's profile metadata (schema_version + default location/setups).",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_profile_resource() -> str:
    return json.dumps(store.load_profile().model_dump(mode="json"), indent=2)


@mcp.resource(
    "nadir://user/locations",
    name="User observing locations",
    title="User observing locations",
    description="List of the user's saved observing sites.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_locations_resource() -> str:
    return _entries_payload(store.load_locations())


@mcp.resource(
    "nadir://user/telescopes",
    name="User telescopes",
    title="User telescopes",
    description="List of the user's saved telescopes.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_telescopes_resource() -> str:
    return _entries_payload(store.load_telescopes())


@mcp.resource(
    "nadir://user/cameras",
    name="User cameras",
    title="User cameras",
    description="List of the user's saved cameras.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_cameras_resource() -> str:
    return _entries_payload(store.load_cameras())


@mcp.resource(
    "nadir://user/eyepieces",
    name="User eyepieces",
    title="User eyepieces",
    description="List of the user's saved eyepieces.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_eyepieces_resource() -> str:
    return _entries_payload(store.load_eyepieces())


@mcp.resource(
    "nadir://user/setups",
    name="User setups",
    title="User setups",
    description="List of the user's saved gear combinations.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_setups_resource() -> str:
    return _entries_payload(store.load_setups())
```

- [ ] **Step 14.3: Run + commit**

```bash
uv run pytest tests/test_mcp_user_resources.py -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/mcp/server.py tests/test_mcp_user_resources.py
git commit -m "feat(mcp): nadir://user/* resources for assistant-side context loading"
```

---

## Task 15: MCP — `nadir://docs/profile-usage` resource

**Files:**
- Modify: `src/nadir/mcp/server.py`

- [ ] **Step 15.1: Add the doc resource**

Append to `src/nadir/mcp/server.py`:

```python
def _profile_usage_markdown() -> str:
    return dedent(
        """
        # How to use the Nadir user profile

        This document is for the AI assistant orchestrating Nadir. Read it once
        per session. Examples below are written in English; translate them to
        whatever language the user is using when speaking with them.

        ## On first session: detecting an empty profile

        Read `nadir://user/profile` at session start. If `default_location` is
        null AND `nadir://user/locations` is empty → the user is new.

        Offer onboarding proactively in your first turn, but make it skippable:

        > "It looks like this is your first session with Nadir. Want me to
        >  register your usual observing site and gear now? Otherwise we can
        >  pick it up as we go — I'll ask whenever something comes up."

        ### If the user accepts → guided onboarding
        1. Ask where they usually observe → `nadir_register_missing(kind="location", hint=<reply>)`
           → confirm payload → `nadir_save_location`.
        2. Ask "astrophotography, visual, or both?".
        3. For each active mode: telescope → camera/eyepiece → setup.
        4. Set defaults with `nadir_set_default_*`.
        5. Summarise what was saved.

        ### If the user declines → opportunistic capture
        Answer their current question. Then, whenever profile-worthy facts
        appear in conversation, offer a single targeted follow-up. Rules of
        opportunistic capture:
        - One follow-up at a time. Never bundle.
        - After answering the user's actual request, not before.
        - Skip if the user already declined for this entity this session.
        - After two declines in a session, stop asking until next session.

        | User says… | Offer |
        |---|---|
        | "tonight from Pedralba" | "Save Pedralba as one of your sites?" |
        | "with my Newton 200/1000" | "Add this telescope to your profile?" |
        | "using the ASI533MM" | "Register this camera in your profile?" |
        | "I'd use the 21mm Ethos" | (same, eyepiece) |
        | "as I always do" (combo) | "Save this combination as a setup?" |

        ## Pattern: user mentions a known slug → just use it
        Resolve via the resource. Don't call `register_missing`.

        ## Pattern: user mentions an entity you don't recognise
        1. Don't invent slugs.
        2. Call `nadir_register_missing(kind=..., hint=<what the user said>)`.
        3. For `location`, the response is auto-filled via geocoding; for the
           others it's a skeleton — use WebSearch if needed to gather specs.
        4. Show the filled payload in natural language. Ask "save it like this?".
        5. On confirm, call `nadir_save_<kind>(...)`. Use the returned slug onwards.

        ## Pattern: "like my setup but with X different"
        Don't create a new setup. Pass the saved setup as base + inline override:

            nadir_compose_frame(target=..., setup="newton-asi533", barlow=2.0, ...)

        If the user later wants to keep the combo, call `nadir_save_setup`
        explicitly.

        ## Pattern: user asks something without specifying location/setup
        - If `default_location` / `default_<mode>_setup` exists → use silently.
        - Otherwise ask once and offer to set as default with `nadir_set_default_*`.

        ## Pattern: delete something used by a setup
        The remove will fail listing dependent setups. Show the list to the
        user and ask whether to delete those setups too or modify them first.
        Orchestrate explicitly. Never cascade silently.
        """
    ).strip()


@mcp.resource(
    "nadir://docs/profile-usage",
    name="Profile usage guide",
    title="Profile usage guide",
    description="Assistant-facing guide for using the Nadir user profile.",
    mime_type="text/markdown",
    annotations={"audience": ["assistant"], "priority": 1.0},
)
def profile_usage_resource() -> str:
    return _profile_usage_markdown()
```

- [ ] **Step 15.2: Smoke test the doc resource exists**

Append to `tests/test_mcp_user_resources.py`:

```python
class TestProfileUsageDoc:
    def test_doc_includes_required_sections(self) -> None:
        from nadir.mcp.server import profile_usage_resource
        text = profile_usage_resource()
        assert "On first session" in text
        assert "opportunistic capture" in text
        assert "register_missing" in text
        assert "Pattern: delete something used by a setup" in text
```

- [ ] **Step 15.3: Run + commit**

```bash
uv run pytest tests/test_mcp_user_resources.py::TestProfileUsageDoc -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/mcp/server.py tests/test_mcp_user_resources.py
git commit -m "feat(mcp): nadir://docs/profile-usage assistant-facing guide"
```

---

## Task 16: BREAKING refactor — shorthand on `compose_frame` + `compose_frame_group`

This and the next two tasks change the public MCP signature of the calculation tools. Each refactor lands with its tests updated.

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Modify: `tests/test_mcp_frame.py`
- Modify: `tests/test_mcp_frame_group.py`
- Create: `tests/test_mcp_calc_tools_shorthand.py`

- [ ] **Step 16.1: Read existing tests to know the migration scope**

Run: `uv run pytest tests/test_mcp_frame.py tests/test_mcp_frame_group.py --collect-only -q`
Read both files. Note every call site that passes `equipment={...}`.

- [ ] **Step 16.2: Write the new shorthand tests**

Write `tests/test_mcp_calc_tools_shorthand.py`:

```python
"""Tests for the shorthand contract of calculation tools."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.mcp.server import (
    compose_frame, compose_frame_group,
    save_camera, save_location, save_setup, save_telescope,
    set_default_imaging_setup, set_default_location,
)
from nadir.profile import store


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


async def _seed_imaging_profile() -> None:
    await save_location(
        name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848,
        bortle=2,
    )
    await save_telescope(
        name="Newton 1200", optical_design="newton",
        focal_mm=1200, aperture_mm=200,
    )
    await save_camera(
        name="ASI533MM", sensor_type="mono",
        pixel_um=3.76, sensor_width_mm=11.31, sensor_height_mm=11.31,
    )
    await save_setup(
        name="Imaging combo", mode="imaging",
        telescope="newton-1200", camera="asi533mm",
    )


WHEN_OCT = datetime(2026, 10, 15, 22, 0, tzinfo=UTC).isoformat()


class TestComposeFrameShorthand:
    async def test_setup_slug_only(self) -> None:
        await _seed_imaging_profile()
        result = await compose_frame(
            target="Sun",
            location="pedralba",
            setup="imaging-combo",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        assert result["target_position"]["target"]["type"] == "solar"
        assert "image_scale_arcsec_per_px" in result

    async def test_components_only_no_setup(self) -> None:
        await _seed_imaging_profile()
        result = await compose_frame(
            target="Sun",
            location="pedralba",
            telescope="newton-1200",
            camera="asi533mm",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        assert "image_scale_arcsec_per_px" in result

    async def test_inline_barlow_overrides_setup(self) -> None:
        await _seed_imaging_profile()
        r1 = await compose_frame(
            target="Sun",
            location="pedralba",
            setup="imaging-combo",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        r2 = await compose_frame(
            target="Sun",
            location="pedralba",
            setup="imaging-combo",
            barlow=2.0,
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        # 2x barlow doubles effective focal → halves FOV
        assert r2["fov_width_deg"] < r1["fov_width_deg"]

    async def test_uses_defaults_when_unspecified(self) -> None:
        await _seed_imaging_profile()
        await set_default_location(slug="pedralba")
        await set_default_imaging_setup(slug="imaging-combo")
        result = await compose_frame(
            target="Sun",
            when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
            include_svg=False,
        )
        assert result["location"]["name"] == "Pedralba"

    async def test_unknown_setup_slug_errors(self) -> None:
        await _seed_imaging_profile()
        with pytest.raises(store.ProfileEntryNotFound):
            await compose_frame(
                target="Sun",
                location="pedralba",
                setup="ghost",
                when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
                include_svg=False,
            )
```

- [ ] **Step 16.3: Refactor `compose_frame` signature in server.py**

Replace the existing `frame` tool definition with the new signature. Search for `@mcp.tool(...)` decorator on `frame` and replace the whole function with:

```python
@mcp.tool(
    name="nadir_compose_frame",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=FrameWithSvg.model_json_schema(),
)
async def compose_frame(
    target: str,
    when: AwareDatetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a target framing description (FOV-on-target) with optional SVG.

    Supports the Sun and deep-sky objects. For folk-name groups (e.g. "Leo
    Triplet") use ``nadir_compose_frame_group``.

    Equipment shorthand:
        - ``setup=<slug>`` expands a saved combination from your profile.
        - ``telescope`` / ``camera`` / ``barlow`` / ``reducer`` / ``filters``
          override individual components inline.
        - Omitting both falls back to ``default_imaging_setup``.

    Location shorthand:
        - ``location`` may be a dict, a slug, or omitted (uses ``default_location``).

    Returns:
        FrameDescription fields plus optional 'svg' overlay.
    """
    target_obj = _resolve_target_core(target)
    if isinstance(target_obj, TargetGroup):
        raise ValueError(
            f"{target!r} resolves to a group of {len(target_obj.members)} "
            f"targets. Use nadir_compose_frame_group instead."
        )
    if not isinstance(target_obj, SolarTarget | DeepSkyTarget):
        raise NotImplementedError(
            f"{target!r} resolved to {type(target_obj).__name__}, which is "
            f"not yet supported by nadir_compose_frame (Sprint 4)."
        )
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=None,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode="imaging",
    )
    target_pos = compute_target_position(target_obj, loc, when)
    frame_desc = compose_frame_compose(target_pos, eq, seeing_arcsec=seeing_arcsec)
    payload = frame_desc.model_dump(mode="json")
    if include_svg:
        payload["svg"] = render_svg(frame_desc)
    return payload
```

(Note: `compose_frame_compose` is an alias to the existing imported `compose_frame` from `nadir.core.framing.compose`. Adjust the import at the top of server.py to keep the function name from clashing with the MCP-exposed binding `compose_frame`.)

In the import block, change:

```python
from nadir.core.framing.compose import compose_frame, compose_group_frame
```

to:

```python
from nadir.core.framing.compose import compose_frame as compose_frame_compose
from nadir.core.framing.compose import compose_group_frame
```

- [ ] **Step 16.4: Refactor `compose_frame_group` similarly**

Replace the `frame_group` tool function with:

```python
@mcp.tool(
    name="nadir_compose_frame_group",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=FrameGroupWithSvg.model_json_schema(),
)
async def compose_frame_group(
    group_name: str,
    when: AwareDatetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a group framing description (multi-object folk groups).

    Equipment + location shorthand identical to ``nadir_compose_frame``.
    Always assumes mode='imaging' (no eyepiece can frame a multi-object group).
    """
    alias = lookup_alias(group_name)
    if alias is None:
        raise ValueError(
            f"{group_name!r} not found in aliases. See nadir://catalog/aliases."
        )
    if len(alias.members) == 1:
        raise ValueError(
            f"{group_name!r} is a single-target alias. Use "
            f"nadir_compose_frame instead."
        )
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=None,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode="imaging",
    )
    members = tuple(target_from_opennc(oid) for oid in alias.members)
    group = TargetGroup(name=alias.display_name, members=members)
    gp = compute_group_position(group, loc, when)
    desc = compose_group_frame(gp, eq, seeing_arcsec=seeing_arcsec)
    payload = desc.model_dump(mode="json")
    if include_svg:
        payload["svg"] = render_svg(desc)
    return payload
```

- [ ] **Step 16.5: Update tests/test_mcp_frame.py**

Open `tests/test_mcp_frame.py`. For every call that passes `equipment={...}`, replace with explicit `telescope={...}` + `camera={...}` ad-hoc dicts. Concretely, for each invocation:

```python
result = await frame(
    target="Sun",
    location={"name": "Mahón", "latitude": 39.89, "longitude": 4.27, "elevation_m": 14},
    equipment={
        "telescope": "HelioStar 100",
        "focal_length_mm": 714,
        "aperture_mm": 100,
        "camera": "ASI432MM",
        "pixel_um": 9.0,
        "sensor_width_mm": 11.06,
        "sensor_height_mm": 11.06,
        "barlow": 5.0,
    },
    when=...,
)
```

becomes:

```python
result = await compose_frame(
    target="Sun",
    location={"name": "Mahón", "latitude": 39.89, "longitude": 4.27, "elevation_m": 14},
    telescope={"focal_mm": 714, "aperture_mm": 100, "name": "HelioStar 100"},
    camera={"pixel_um": 9.0, "sensor_width_mm": 11.06, "sensor_height_mm": 11.06, "name": "ASI432MM"},
    barlow=5.0,
    when=...,
)
```

Also update the import: `from nadir.mcp.server import frame, resolve_place` becomes `from nadir.mcp.server import compose_frame, resolve_place`.

- [ ] **Step 16.6: Update tests/test_mcp_frame_group.py the same way**

For every call passing `equipment={...}`, replace with telescope + camera ad-hoc dicts. Change `from nadir.mcp.server import frame_group` to `from nadir.mcp.server import compose_frame_group`. Adjust all call sites.

- [ ] **Step 16.7: Run + commit**

```bash
uv run pytest tests/test_mcp_frame.py tests/test_mcp_frame_group.py tests/test_mcp_calc_tools_shorthand.py -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/mcp/server.py tests/test_mcp_frame.py tests/test_mcp_frame_group.py tests/test_mcp_calc_tools_shorthand.py
git commit -m "feat(mcp)!: shorthand contract for nadir_compose_frame{,_group}

BREAKING: equipment dict parameter removed; pass setup=<slug> or
telescope/camera/etc shorthand instead."
```

---

## Task 17: BREAKING refactor — shorthand on planner tools

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Modify: `tests/test_mcp_target_observability.py`
- Modify: `tests/test_mcp_calc_tools_shorthand.py`

- [ ] **Step 17.1: Refactor `night_overview` signature**

Replace the existing `night_overview` tool function with:

```python
@mcp.tool(
    name="nadir_get_night_overview",
    annotations=_ONLINE_READ_ONLY,
    output_schema=NightOverviewModel.model_json_schema(),
)
async def night_overview(
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
) -> dict[str, Any]:
    """Summarize darkness, Moon, and weather for one observing window.

    Location shorthand: dict, slug, or omitted (uses default_location).
    """
    from nadir.profile.resolve import resolve_observation_context
    loc, _ = resolve_observation_context(
        location=location, setup=None,
        telescope={"focal_mm": 1.0, "aperture_mm": 1.0},  # placeholder, eq unused
        camera={"pixel_um": 1.0, "sensor_width_mm": 1.0, "sensor_height_mm": 1.0},
        eyepiece=None, barlow=None, reducer=None, filters=None,
        required_mode=None,
    )
    # Re-validate Location alone (we don't need Equipment for night overview).
    window = TimeWindow(start=start, end=end)
    overview = await _planner_get_night_overview(loc, window)
    return overview.model_dump(mode="json")
```

NOTE: This placeholder hack for equipment is ugly. The cleaner approach is to add a `resolve_location_only(...)` helper in `nadir.profile.resolve` and use that. Let's do that instead.

- [ ] **Step 17.2: Add `resolve_location_only` helper**

Append to `src/nadir/profile/resolve.py`:

```python
def resolve_location_only(
    location: dict[str, Any] | str | None,
) -> Location:
    """Resolve just a location (slug | dict | default).  No Equipment.

    Use this in tools that take only a location (e.g. night_overview).
    """
    profile = store.load_profile()
    resolved = _resolve_location(location, profile)
    if resolved is None:
        raise store.ProfileEntryNotFound(
            "No location resolved. Pass location=<slug|dict> or set "
            "ProfileMeta.default_location via nadir_set_default_location."
        )
    return resolved
```

- [ ] **Step 17.3: Use it in `night_overview`**

Replace the body of the refactored `night_overview` with:

```python
async def night_overview(
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
) -> dict[str, Any]:
    """..."""
    from nadir.profile.resolve import resolve_location_only
    loc = resolve_location_only(location)
    window = TimeWindow(start=start, end=end)
    overview = await _planner_get_night_overview(loc, window)
    return overview.model_dump(mode="json")
```

- [ ] **Step 17.4: Refactor `rank_targets`**

```python
@mcp.tool(
    name="nadir_rank_targets",
    annotations=_ONLINE_READ_ONLY,
    output_schema=PaginatedRankedTargets.model_json_schema(),
)
async def rank_targets(
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    eyepiece: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    preferences: dict[str, Any] | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    """Rank curated night-sky targets for a site, window, and setup.

    Location + equipment shorthand identical to ``nadir_compose_frame``.
    """
    if offset < 0:
        raise ValueError(f"offset must be >= 0, got {offset}.")
    prefs = SessionPreferences.model_validate(preferences or {})
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=eyepiece,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode=prefs.mode,
    )
    window = TimeWindow(start=start, end=end)
    full: RankedTargetsResponse = await _planner_get_ranked_targets(loc, window, eq, prefs)
    total = len(full.targets)
    limit = prefs.max_targets
    page = list(full.targets[offset : offset + limit])
    has_more = offset + limit < total
    next_offset = offset + limit if has_more else None
    return {
        "location": full.location.model_dump(mode="json"),
        "window": full.window.model_dump(mode="json"),
        "overview": full.overview.model_dump(mode="json"),
        "targets": [t.model_dump(mode="json") for t in page],
        "total_count": total,
        "offset": offset,
        "has_more": has_more,
        "next_offset": next_offset,
    }
```

- [ ] **Step 17.5: Refactor `build_session_plan`**

```python
@mcp.tool(
    name="nadir_build_session_plan",
    annotations=_ONLINE_READ_ONLY,
    output_schema=SessionPlanModel.model_json_schema(),
)
async def build_session_plan(
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    eyepiece: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    preferences: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a structured observing plan for a single night window.

    Location + equipment shorthand. See ``nadir_compose_frame`` for details.
    """
    prefs = SessionPreferences.model_validate(preferences or {})
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location, setup=setup,
        telescope=telescope, camera=camera, eyepiece=eyepiece,
        barlow=barlow, reducer=reducer, filters=filters,
        required_mode=prefs.mode,
    )
    request = SessionRequest(
        location=loc,
        window=TimeWindow(start=start, end=end),
        equipment=eq,
        preferences=prefs,
    )
    plan = await _planner_build_session_plan(request)
    return plan.model_dump(mode="json")
```

- [ ] **Step 17.6: Refactor `target_observability`**

`target_observability` is special: equipment is optional. If any equipment arg is passed, resolve it; otherwise pass `None`.

```python
@mcp.tool(
    name="nadir_target_observability",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=TargetObservabilityResponse.model_json_schema(),
)
async def target_observability(
    target: str,
    start: datetime,
    end: datetime,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    eyepiece: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
    min_altitude_deg: float = 30.0,
) -> dict[str, Any]:
    """Compute a detailed observability report for a target or target group.

    Equipment is optional — when provided, framing-fit metrics are added.
    Location shorthand identical to other tools.
    """
    resolved = _resolve_target_core(target)
    from nadir.profile.resolve import resolve_location_only, resolve_observation_context
    loc = resolve_location_only(location)
    win = TimeWindow(start=start, end=end)
    any_equipment_arg = any(x is not None for x in (
        setup, telescope, camera, eyepiece, barlow, reducer, filters,
    ))
    eq = None
    if any_equipment_arg:
        # Infer mode from explicit hint (eyepiece → visual; camera → imaging).
        inferred_mode: Literal["visual", "imaging"] | None = None
        if eyepiece is not None:
            inferred_mode = "visual"
        elif camera is not None:
            inferred_mode = "imaging"
        _, eq = resolve_observation_context(
            location=location, setup=setup,
            telescope=telescope, camera=camera, eyepiece=eyepiece,
            barlow=barlow, reducer=reducer, filters=filters,
            required_mode=inferred_mode,
        )
    resp = compute_target_observability(resolved, loc, win, eq, min_altitude_deg)
    return resp.model_dump(mode="json")
```

(Also at top of server.py, add `from typing import Literal` if not already present.)

- [ ] **Step 17.7: Update test_mcp_target_observability.py**

Replace any `equipment={...}` with `telescope={...}` + `camera={...}` ad-hoc dicts. Change the import from `target_observability` to remain as `target_observability` (Python binding name unchanged).

- [ ] **Step 17.8: Add shorthand tests for the planner tools**

Append to `tests/test_mcp_calc_tools_shorthand.py`:

```python
class TestBuildSessionPlanShorthand:
    async def test_uses_default_setup(self) -> None:
        await _seed_imaging_profile()
        await set_default_location(slug="pedralba")
        await set_default_imaging_setup(slug="imaging-combo")
        from nadir.mcp.server import build_session_plan
        result = await build_session_plan(
            start=datetime(2026, 5, 11, 21, 0, tzinfo=UTC),
            end=datetime(2026, 5, 12, 4, 0, tzinfo=UTC),
            preferences={"mode": "imaging", "max_targets": 2},
        )
        assert "recommended_targets" in result

    async def test_setup_overridden_by_components(self) -> None:
        await _seed_imaging_profile()
        from nadir.mcp.server import rank_targets
        result = await rank_targets(
            start=datetime(2026, 5, 11, 21, 0, tzinfo=UTC),
            end=datetime(2026, 5, 12, 4, 0, tzinfo=UTC),
            location="pedralba",
            setup="imaging-combo",
            barlow=2.0,
            preferences={"mode": "imaging", "max_targets": 2},
        )
        assert "targets" in result
        assert "total_count" in result
```

- [ ] **Step 17.9: Run + commit**

```bash
uv run pytest tests/test_mcp_target_observability.py tests/test_mcp_calc_tools_shorthand.py -v
uv run ruff check . && uv run mypy src tests
git add src/nadir/profile/resolve.py src/nadir/mcp/server.py tests/test_mcp_target_observability.py tests/test_mcp_calc_tools_shorthand.py
git commit -m "feat(mcp)!: shorthand contract for planner tools

BREAKING: equipment dict parameter removed from nadir_get_night_overview,
nadir_rank_targets, nadir_build_session_plan, nadir_target_observability.
Pass setup=<slug> or components instead."
```

---

## Task 18: Update `capabilities` resource

**Files:**
- Modify: `src/nadir/mcp/server.py`

- [ ] **Step 18.1: Replace the `_capabilities_markdown` body**

Locate `def _capabilities_markdown() -> str:` in `server.py` and replace its body with a version that lists the profile family. Below is the full replacement string — substitute it directly:

```python
def _capabilities_markdown() -> str:
    return dedent(
        """
        # Nadir MCP capabilities

        Nadir is an astronomy planning and framing capability server.  All
        calculation tools are read-only and idempotent; ``openWorldHint`` is
        true only for tools that hit live feeds (Nominatim, Open-Meteo, NOAA
        SWPC).  Profile tools write the user's local config but never reach
        the network.

        ## What Nadir can do

        - Resolve human place names into structured observing sites with elevation
        - Resolve target names (catalog IDs, Messier, folk-name aliases, "Sun")
          to discriminated single | group payloads
        - Compute image scale, field of view, and sampling verdicts
        - Snapshot current solar activity from NOAA SWPC
        - Compose framing descriptions (FOV-on-target) for the Sun and deep-sky
          objects, with optional SVG previews
        - Compose group framing for folk-name multi-object groups (e.g. "Leo
          Triplet") with bounding box and per-member positions
        - Build full night-session plans: night overview, ranked targets,
          observability curves, and fallbacks
        - Maintain a persistent **user profile** (locations, telescopes,
          cameras, eyepieces, setups) with defaults; all calc tools accept
          shorthand (slug | dict | omitted-uses-default)

        ## Tools (all prefixed ``nadir_``)

        Imaging math (offline, deterministic):

        - ``nadir_compute_image_scale(focal_mm, pixel_um)``
        - ``nadir_compute_fov(focal_mm, sensor_width_mm, sensor_height_mm)``
        - ``nadir_check_sampling(focal_mm, pixel_um, expected_seeing_arcsec)``

        Resolution & live feeds:

        - ``nadir_resolve_place(query)`` — geocode + elevation
        - ``nadir_resolve_target(name)`` — discriminated single | group
        - ``nadir_get_sun_now()`` — NOAA SWPC snapshot

        Framing (accept shorthand):

        - ``nadir_compose_frame(target, when, [location], [setup], [components])``
        - ``nadir_compose_frame_group(group_name, when, [location], [setup], [components])``

        Night planning (accept shorthand):

        - ``nadir_get_night_overview(start, end, [location])``
        - ``nadir_rank_targets(start, end, [location], [setup|components], [offset], [preferences])``
        - ``nadir_build_session_plan(start, end, [location], [setup|components], [preferences])``
        - ``nadir_target_observability(target, start, end, [location], [setup|components])``

        User profile — CRUD:

        - ``nadir_save_location / telescope / camera / eyepiece / setup``
        - ``nadir_remove_location / telescope / camera / eyepiece / setup``

        User profile — defaults:

        - ``nadir_set_default_location(slug | None)``
        - ``nadir_set_default_imaging_setup(slug | None)``
        - ``nadir_set_default_visual_setup(slug | None)``

        User profile — assistance:

        - ``nadir_register_missing(kind, hint)`` — pre-filled payload (location
          auto-geocoded) or skeleton for the host to fill from WebSearch + user
        - ``nadir_describe_profile_entry(kind)`` — JSON Schema introspection

        ## Resources

        - ``nadir://docs/capabilities`` — this document
        - ``nadir://docs/profile-usage`` — assistant guide for profile workflows
        - ``nadir://docs/night-planning-playbook`` — host workflow guide
        - ``nadir://schemas/equipment-profile`` — Equipment example
        - ``nadir://schemas/session-preferences`` — SessionPreferences example
        - ``nadir://schemas/session-request`` — SessionRequest example
        - ``nadir://catalog/featured-targets/{season}`` — curated DSO list per season
        - ``nadir://catalog/aliases`` — folk-name alias catalog
        - ``nadir://user/profile`` — defaults + schema_version
        - ``nadir://user/locations`` — saved observing sites
        - ``nadir://user/telescopes``, ``nadir://user/cameras``, ``nadir://user/eyepieces``
        - ``nadir://user/setups`` — saved gear combinations
        """
    ).strip()
```

- [ ] **Step 18.2: Quick smoke test**

Run: `uv run pytest tests/test_mcp_user_resources.py tests/test_mcp_calc_tools_shorthand.py -v -q`
Expected: all green.

- [ ] **Step 18.3: Commit**

```bash
git add src/nadir/mcp/server.py
git commit -m "docs(mcp): refresh capabilities markdown with profile + shorthand"
```

---

## Task 19: ADR-0005

**Files:**
- Create: `docs/adr/0005-profile-layer-and-user-state.md`

- [ ] **Step 19.1: Write the ADR**

Write `docs/adr/0005-profile-layer-and-user-state.md`:

```markdown
# ADR 0005 — `nadir.profile` is the home of user state; `core` stays pure

- **Status:** Accepted
- **Date:** 2026-05-11
- **Supersedes:** —
- **Related:** ADR-0001 (feeds layer), ADR-0003 (Nadir MCP as capability server)

## Context

Sprint 4 introduces a persistent user profile (locations, telescopes, cameras,
eyepieces, setups) consulted by every calculation tool. The profile is
filesystem state — it must be read and written, validated, versioned, and
migrated over time.

`nadir.core` is contractually pure (no I/O, no network, no global state — see
AGENTS.md). `nadir.feeds` is the home of *external* I/O (remote services). The
profile is neither of those: it is *local* I/O, owned by the user, not by
external systems.

## Decision

A new top-level package `nadir.profile` owns all profile-related I/O:

- File-system paths (`platformdirs.user_config_dir("nadir")` with internal
  `NADIR_PROFILE_DIR` override for tests).
- Pydantic schemas of every entity (ProfileMeta + 5 *Entry).
- Atomic load/save with `.bak` backups.
- File-level `schema_version` and migration template.
- Slug generation.
- Shorthand resolution helper `resolve_observation_context(...)` that turns
  agent-friendly inputs into validated `(Location, Equipment)` from
  `nadir.core.schemas`.

### Allowed dependencies

- `nadir.profile` MAY import `nadir.core.schemas` (entries are serialisable
  supersets of `Location` / `Equipment`).
- `nadir.profile` MAY import `nadir.feeds.places` (used by
  `nadir_register_missing(kind="location")`).
- `nadir.core` MUST NOT import `nadir.profile` (core stays pure).
- `nadir.mcp.server` imports `nadir.profile` to expose CRUD tools and
  shorthand resolution.

### MCP surface for the profile

- 15 new tools (CRUD + defaults + assistance).
- 7 new resources (6 `nadir://user/*` + 1 `nadir://docs/profile-usage`).
- **No new prompts.** Onboarding lives in the `profile-usage` resource;
  the assistant offers it proactively when it detects an empty profile.
  Prompts have a known discoverability problem (users don't know they
  exist); proactive agent behaviour is preferred.

### BREAKING — calculation tools lose `equipment` dict

`nadir_compose_frame`, `nadir_compose_frame_group`, `nadir_get_night_overview`,
`nadir_rank_targets`, `nadir_build_session_plan`, and
`nadir_target_observability` no longer accept `equipment: dict`. Instead they
accept a unified shorthand: `setup: str` (slug from profile) or component
overrides (`telescope`, `camera`, `eyepiece`, `barlow`, `reducer`, `filters`)
as dict (ad-hoc) or str (slug).

This is BREAKING but Nadir has no external users yet (local-only MCP for
Enrique), so the disruption is bounded to the internal test suite.

## Consequences

### Positive

- Clear ownership of user state outside `core`.
- Profile schema can evolve independently with file-level migrations.
- The host (Claude Desktop) can load `nadir://user/*` as context once per
  session and shorthand becomes natural language for users.
- Errors are structured (`ProfileEntryNotFound`, `NoDefaultSetupError`,
  `ConflictingArgumentsError`, `BrokenReferenceError`) with inline next-step
  hints — consistent with the existing pattern from `frame_group`.

### Negative

- New top-level package to maintain; more code.
- `resolve_observation_context` has multi-source precedence and tests need to
  cover every combination. Mitigated by isolated `test_resolve.py`.
- `core.schemas.Equipment` is now constructed from profile data in addition
  to raw dicts; field names must stay aligned between the two surfaces.

### Migration

There is no data migration in Sprint 4 — this is the first sprint with
persistent profile. The framework for future migrations
(`store.CURRENT_SCHEMA_VERSION`, `store._check_schema_version`, the empty
`migrations.py` placeholder) is in place from day one.
```

- [ ] **Step 19.2: Commit**

```bash
git add docs/adr/0005-profile-layer-and-user-state.md
git commit -m "docs(adr): ADR-0005 profile layer and user state"
```

---

## Task 20: Update CLAUDE.md with Sprint 4 DONE bullets

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 20.1: Read current CLAUDE.md**

Run: `cat CLAUDE.md | head -100`

- [ ] **Step 20.2: Replace the "Next (Sprint 4 candidates)" block with a DONE Sprint 4 section**

Open `CLAUDE.md`. Locate the section starting with `## Next (Sprint 4 candidates)`. Replace it with:

```markdown
## Sprint 4 — DONE (user profile + shorthand resolution)

Per [ADR-0005](./docs/adr/0005-profile-layer-and-user-state.md)
and the [spec](./docs/superpowers/specs/2026-05-11-sprint-4-user-profile-design.md).

- [x] New `nadir.profile` package: `schemas.py` (6 Pydantic models with
      `frozen=True, extra="forbid"`), `store.py` (paths via `platformdirs`,
      atomic write + `.bak`, schema_version guard, slugify), `resolve.py`
      (`resolve_observation_context` + `resolve_location_only` with full
      precedence + structured error taxonomy).
- [x] File layout `${user_config_dir("nadir")}/{profile,locations,
      telescopes,cameras,eyepieces,setups}.toml` with file-level
      `schema_version` (currently 1).
- [x] **BREAKING:** `equipment` dict parameter removed from
      `nadir_compose_frame`, `nadir_compose_frame_group`,
      `nadir_get_night_overview`, `nadir_rank_targets`,
      `nadir_build_session_plan`, `nadir_target_observability`. All accept
      `location: dict|str|None` and `setup|components` shorthand.
- [x] 15 new MCP tools: 5 `nadir_save_*`, 5 `nadir_remove_*`, 3
      `nadir_set_default_*`, `nadir_register_missing`,
      `nadir_describe_profile_entry`.
- [x] 7 new MCP resources: 6 `nadir://user/*` + 1
      `nadir://docs/profile-usage` (assistant-facing guide with
      onboarding + opportunistic-capture patterns).
- [x] No new prompts; onboarding is proactive via the doc resource.
- [x] Two defaults split by mode: `default_imaging_setup`,
      `default_visual_setup`, plus `default_location`.
- [x] Test isolation via `NADIR_PROFILE_DIR` env override + autouse
      fixture; ~40 new tests; mypy --strict + ruff clean.

## Next (Sprint 5 candidates)

- Lunar + planetary targets in `compute_target_position` and SVG renderer.
- Mount-derived calculations (exposure max no-guiding, FWHM ⊕ guiding RMS,
  alt-az field rotation) → promote `mounts.toml` to first-class entity.
- Filters as entity (`filters.toml`) with bandpass-aware scoring.
- `nadir_estimate_sky_brightness(lat, lon)` via Falchi 2016 atlas or VIIRS DNB.
- `nadir_import_sky_brightness_survey(...)` for ingesting user SQM CSVs.
- `nadir_rename_<entity>(old_slug, new_slug)` with reference propagation.
- Pre-commit hooks + GitHub Actions CI.
```

- [ ] **Step 20.3: Commit**

```bash
git add CLAUDE.md
git commit -m "docs(claude.md): mark Sprint 4 DONE and update Sprint 5 candidates"
```

---

## Task 21: Final verification — full test suite, mypy, ruff

- [ ] **Step 21.1: Run the full test suite**

Run: `uv run pytest`
Expected: ~430+ tests passing, 1 skipped (the existing skip from Sprint 3), under ~15 seconds.

If any failure: trace it back to the offending task and fix before proceeding. Do not commit "skip flaky test" markers — fix the root cause.

- [ ] **Step 21.2: Strict typecheck**

Run: `uv run mypy src tests`
Expected: `Success: no issues found in NN source files`.

- [ ] **Step 21.3: Lint**

Run: `uv run ruff check .`
Expected: `All checks passed!`

- [ ] **Step 21.4: Smoke test end-to-end with the CLI / MCP entry point**

Run: `uv run nadir-mcp` in one terminal (it will start the MCP on stdio; press Ctrl-C immediately — we just want to verify the server starts without ImportError or schema error).

Run: `uv run python -c "from nadir.mcp.server import mcp; print(sorted(t.name for t in mcp._tool_manager._tools.values()))"`
Expected: a sorted list including `nadir_compose_frame`, `nadir_save_location`, `nadir_register_missing`, etc. (~27 tool names).

If FastMCP internals differ in this version, fall back to:

```python
uv run python -c "from nadir.mcp.server import mcp; print([s for s in dir(mcp) if not s.startswith('_')])"
```

…and inspect manually.

- [ ] **Step 21.5: Verify the capabilities resource is current**

Run: `uv run python -c "from nadir.mcp.server import capabilities_resource; print(capabilities_resource())" | head -40`
Expected: includes "User profile — CRUD:" section and the new tool names.

- [ ] **Step 21.6: Verify a real end-to-end roundtrip with an isolated profile**

Run (one shell block):

```bash
export NADIR_PROFILE_DIR=$(mktemp -d)
uv run python <<'EOF'
import asyncio
from datetime import UTC, datetime
from nadir.mcp.server import (
    save_location, save_telescope, save_camera, save_setup,
    set_default_location, set_default_imaging_setup,
    compose_frame,
)

async def main():
    await save_location(
        name="Pedralba", latitude=41.99, longitude=-6.71, elevation_m=848, bortle=2,
    )
    await save_telescope(
        name="Newton 1200", optical_design="newton", focal_mm=1200, aperture_mm=200,
    )
    await save_camera(
        name="ASI533MM", sensor_type="mono", pixel_um=3.76,
        sensor_width_mm=11.31, sensor_height_mm=11.31,
    )
    await save_setup(
        name="Imaging combo", mode="imaging",
        telescope="newton-1200", camera="asi533mm",
    )
    await set_default_location(slug="pedralba")
    await set_default_imaging_setup(slug="imaging-combo")
    r = await compose_frame(
        target="Sun",
        when=datetime(2026, 5, 11, 12, 0, tzinfo=UTC),
        include_svg=False,
    )
    print("OK — Sun framing with defaults works.")
    print(f"  FOV: {r['fov_width_deg']:.3f} x {r['fov_height_deg']:.3f} deg")
    print(f"  Scale: {r['image_scale_arcsec_per_px']:.3f} arcsec/px")

asyncio.run(main())
EOF
rm -rf "$NADIR_PROFILE_DIR"
unset NADIR_PROFILE_DIR
```

Expected output: `OK — Sun framing with defaults works.` plus FOV and scale numbers.

If this fails: read the traceback and fix. The most likely culprits are mismatches between `_setup_to_equipment_dict` output and `Equipment.model_validate` required fields.

- [ ] **Step 21.7: Final commit + push hook check**

If anything was tweaked in 21.6, commit those fixes.

Run: `git log --oneline -25`
Expected to see the ~20+ commits from this sprint.

---

## Task 22: Plan self-review

Before declaring the sprint complete, run the self-review checklist on this plan:

- [ ] **Step 22.1: Spec coverage scan**

For each section of the spec (`docs/superpowers/specs/2026-05-11-sprint-4-user-profile-design.md`), confirm a task in this plan implements it:

| Spec section | Tasks |
|---|---|
| §3 Design summary | All tasks |
| §4.1 Layering | Task 1, 4 (imports), Task 19 (ADR) |
| §4.2 Module layout | Tasks 1, 2-4, 5-8, 9 |
| §4.3 Cross-platform paths | Task 2 |
| §5 Schemas | Tasks 4, 6, 7, 8 |
| §6 Storage | Tasks 2, 3, 5, 6, 7, 8 |
| §6.4 Slug generation | Task 3 |
| §6.5 Concurrency | (noted, no implementation) |
| §7 Shorthand resolution | Task 9 |
| §7.4 Error taxonomy | Tasks 5, 8, 9 |
| §7.5 Inline overrides | Task 9 (TestResolveOverrides) |
| §8.1.1 CRUD tools | Tasks 10, 11 |
| §8.1.2 Defaults tools | Task 12 |
| §8.1.3 Assistance tools | Task 13 |
| §8.2 Resources | Tasks 14, 15 |
| §8.3 No new prompts | (decided in design; no implementation needed) |
| §9 Documentation | Task 15, Task 18 |
| §10 BREAKING changes | Tasks 16, 17 |
| §11 Testing strategy | Task 1 (conftest), Tasks 2-17 (per-feature tests), Task 21 (final verification) |
| §12 Rollout | Tasks 19, 20 |
| §13 Future / out of scope | Task 20 (Sprint 5 candidates section) |

All sections covered.

- [ ] **Step 22.2: Placeholder scan**

Search the plan for forbidden patterns: `TBD`, `TODO`, `fill in details`, `implement later`, `similar to`, `appropriate error handling`. If any appear inside step bodies (not inside test names or docstrings), replace them with concrete content.

- [ ] **Step 22.3: Type consistency scan**

Cross-check:
- `LocationEntry.bortle: int | None` — referenced in Task 6 schema test ✓, in `_location_entry_to_core` Task 9 ✓.
- `Equipment` fields used in `_setup_to_equipment_dict` — verify against the actual `nadir.core.schemas.Equipment` model before Task 9 implementation. If the existing `Equipment` has `focal_length_mm`/`aperture_mm` (it does, per [server.py current code](src/nadir/mcp/server.py)), then the keys are correct.
- `compose_frame` Python binding rename from `frame` to `compose_frame`: every call site updated (Tasks 16, 17 tests).
- Tool names with `nadir_` prefix and verb-first: consistent throughout.

- [ ] **Step 22.4: Mark all checkboxes as DONE in this plan file**

Once every task is checked off, this file becomes a historical record of the sprint. The next sprint's plan supersedes it as the working plan.

---

## Acceptance checklist — the sprint is done when all of these are true

- [ ] `uv run pytest` passes with ~430+ tests and < 15s wall time.
- [ ] `uv run mypy src tests` reports `Success: no issues found`.
- [ ] `uv run ruff check .` reports `All checks passed!`.
- [ ] `uv run nadir-mcp` starts without errors.
- [ ] `nadir://docs/capabilities` lists every new tool and resource.
- [ ] `nadir://docs/profile-usage` exists and contains the onboarding + opportunistic-capture sections.
- [ ] End-to-end smoke test of Task 21.6 prints `OK — Sun framing with defaults works.`.
- [ ] `CLAUDE.md` shows Sprint 4 marked DONE.
- [ ] `docs/adr/0005-profile-layer-and-user-state.md` exists.
- [ ] Every checkbox in this plan is ticked.

---

*End of plan.  Next step: hand off to `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` for inline batch execution.*
