"""Tests for nadir.profile.schemas — Pydantic invariants."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from nadir.profile.schemas import LocationEntry, ProfileMeta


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
            setattr(meta, "default_location", "pedralba")  # noqa: B010

    def test_extra_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ProfileMeta.model_validate({"unknown_field": "x"})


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
        entry = LocationEntry(**self._base())  # type: ignore[arg-type]
        assert entry.slug == "pedralba"
        assert entry.bortle is None

    def test_latitude_bounds(self) -> None:
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(latitude=91))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(latitude=-91))  # type: ignore[arg-type]

    def test_longitude_bounds(self) -> None:
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(longitude=181))  # type: ignore[arg-type]

    def test_bortle_bounds(self) -> None:
        LocationEntry(**self._base(bortle=1))  # type: ignore[arg-type]
        LocationEntry(**self._base(bortle=9))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(bortle=0))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(bortle=10))  # type: ignore[arg-type]

    def test_sqm_bounds(self) -> None:
        LocationEntry(**self._base(sqm_mag_arcsec2=14.0))  # type: ignore[arg-type]
        LocationEntry(**self._base(sqm_mag_arcsec2=23.0))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            LocationEntry(**self._base(sqm_mag_arcsec2=13.9))  # type: ignore[arg-type]

    def test_frozen(self) -> None:
        entry = LocationEntry(**self._base())  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            setattr(entry, "bortle", 4)  # noqa: B010

    def test_extra_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            LocationEntry.model_validate(self._base(extra_field="x"))
