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
