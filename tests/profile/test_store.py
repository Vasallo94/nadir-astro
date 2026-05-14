"""Tests for nadir.profile.store paths and schema-version guards."""

from __future__ import annotations

from pathlib import Path

import pytest

from nadir.profile import store
from nadir.profile.schemas import ProfileMeta


class TestGetProfileDir:
    def test_uses_env_override_when_set(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """NADIR_PROFILE_DIR env var takes precedence over platformdirs."""
        override = tmp_path / "override"
        monkeypatch.setenv("NADIR_PROFILE_DIR", str(override))
        result = store.get_profile_dir()
        assert result == override
        assert result.exists() and result.is_dir()

    def test_falls_back_to_platformdirs(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without the env var, uses platformdirs.user_config_dir('nadir')."""
        monkeypatch.delenv("NADIR_PROFILE_DIR", raising=False)
        result = store.get_profile_dir()
        assert result.name == "nadir"

    def test_creates_dir_if_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """First call materialises the directory on disk."""
        target = tmp_path / "subdir"
        monkeypatch.setenv("NADIR_PROFILE_DIR", str(target))
        result = store.get_profile_dir()
        assert result.exists()
        assert result.is_dir()


class TestSchemaVersionGuard:
    def test_accepts_current_version(self) -> None:
        store._check_schema_version("locations.toml", store.CURRENT_SCHEMA_VERSION)

    def test_rejects_too_new_version(self) -> None:
        with pytest.raises(store.ProfileSchemaTooNewError) as exc:
            store._check_schema_version("locations.toml", 99)
        assert "locations.toml" in str(exc.value)
        assert "99" in str(exc.value)
        assert "1" in str(exc.value)

    def test_older_version_raises_until_migration_exists(self) -> None:
        # No migrations exist yet; older < current must raise NotImplementedError
        # with a clear message until the first migrate_v0_to_v1 lands.
        with pytest.raises(NotImplementedError, match=r"migration.*v0.*v1"):
            store._check_schema_version("locations.toml", 0)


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
        import tomllib
        with open(profile_dir / "profile.toml.bak", "rb") as fh:
            bak = tomllib.load(fh)
        assert bak["default_location"] == "first"
