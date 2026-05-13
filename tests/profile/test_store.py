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
        with pytest.raises(NotImplementedError, match=r"migration.*v0.*v1"):
            store._check_schema_version("locations.toml", 0)
