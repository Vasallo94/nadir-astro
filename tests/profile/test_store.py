"""Tests for nadir.profile.store paths and schema-version guards."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.profile import store
from nadir.profile.schemas import LocationEntry, ProfileMeta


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


class TestGenericEntityPersistence:
    """Validate the generic load/save/remove helpers using a real entity.

    LocationEntry is the simplest with concrete fields, used here as a probe.
    Per-entity convenience wrappers are tested in later tasks.
    """

    def _make_entry(self) -> LocationEntry:
        return LocationEntry(
            slug="pedralba",
            name="Pedralba",
            latitude=41.99,
            longitude=-6.71,
            elevation_m=848.0,
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )

    def test_load_missing_file_returns_empty_dict(self) -> None:
        result = store._load_entity_file("locations.toml", LocationEntry)
        assert result == {}

    def test_save_and_load_roundtrip(self) -> None:
        entry = self._make_entry()
        store._save_entity(
            "locations.toml", LocationEntry, entry, overwrite_existing=False
        )
        loaded = store._load_entity_file("locations.toml", LocationEntry)
        assert "pedralba" in loaded
        assert loaded["pedralba"] == entry

    def test_save_rejects_duplicate_without_overwrite(self) -> None:
        entry = self._make_entry()
        store._save_entity(
            "locations.toml", LocationEntry, entry, overwrite_existing=False
        )
        with pytest.raises(store.ProfileEntryExists, match="pedralba"):
            store._save_entity(
                "locations.toml", LocationEntry, entry, overwrite_existing=False
            )

    def test_save_overwrites_when_flag_true(self) -> None:
        old = self._make_entry()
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
        entry = self._make_entry()
        store._save_entity(
            "locations.toml", LocationEntry, entry, overwrite_existing=False
        )
        removed = store._remove_entity("locations.toml", LocationEntry, "pedralba")
        assert removed == entry
        assert store._load_entity_file("locations.toml", LocationEntry) == {}

    def test_remove_missing_slug_errors(self) -> None:
        with pytest.raises(store.ProfileEntryNotFound, match="pedralba"):
            store._remove_entity("locations.toml", LocationEntry, "pedralba")


class TestSetupReferences:
    def test_valid_setup_returns_empty(self) -> None:
        from datetime import UTC, datetime

        from nadir.profile.schemas import (
            CameraEntry,
            SetupEntry,
            TelescopeEntry,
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

    def test_broken_telescope_and_eyepiece(self) -> None:
        from datetime import UTC, datetime

        from nadir.profile.schemas import SetupEntry
        setup_visual = SetupEntry(
            slug="s2", name="S2", mode="visual",
            telescope="ghost", eyepiece="also-ghost",
            created_at=datetime(2026, 5, 11, tzinfo=UTC),
        )
        broken = store.validate_setup_references(setup_visual)
        kinds = {b.field for b in broken}
        assert "telescope" in kinds
        assert "eyepiece" in kinds
