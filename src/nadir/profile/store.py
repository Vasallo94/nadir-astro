"""Filesystem layer for the Nadir user profile.

Today this module owns:
- Cross-platform resolution of the profile directory.
- File-level ``schema_version`` guard.

Upcoming tasks will add atomic load/save with rolling ``.bak`` backups
(Task 5) and slug generation (Task 3).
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
