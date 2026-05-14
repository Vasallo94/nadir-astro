"""Tests for nadir.profile.schemas — Pydantic invariants."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from nadir.profile.schemas import (
    CameraEntry,
    EyepieceEntry,
    LocationEntry,
    ProfileMeta,
    SetupEntry,
    TelescopeEntry,
)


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
        t = TelescopeEntry(**self._base())  # type: ignore[arg-type]
        assert t.focal_mm == 1200.0

    def test_focal_positive(self) -> None:
        with pytest.raises(ValidationError):
            TelescopeEntry(**self._base(focal_mm=0))  # type: ignore[arg-type]

    def test_aperture_positive(self) -> None:
        with pytest.raises(ValidationError):
            TelescopeEntry(**self._base(aperture_mm=-5))  # type: ignore[arg-type]

    def test_optical_design_enum(self) -> None:
        with pytest.raises(ValidationError):
            TelescopeEntry(**self._base(optical_design="banana"))  # type: ignore[arg-type]

    def test_all_valid_optical_designs(self) -> None:
        valid = [
            "refractor-achromat", "refractor-apo", "refractor-petzval",
            "newton", "sct", "edge-sct", "rasa", "hyperstar",
            "rc", "cdk", "mak-cass", "mak-newton",
            "solar-ha", "solar-white-light", "other",
        ]
        for design in valid:
            TelescopeEntry(**self._base(optical_design=design))  # type: ignore[arg-type]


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
        c = CameraEntry(**self._base())  # type: ignore[arg-type]
        assert c.sensor_type == "mono"

    def test_sensor_type_enum(self) -> None:
        for st in ("mono", "osc", "dslr", "other"):
            CameraEntry(**self._base(sensor_type=st))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            CameraEntry(**self._base(sensor_type="cmos"))  # type: ignore[arg-type]

    def test_pixel_positive(self) -> None:
        with pytest.raises(ValidationError):
            CameraEntry(**self._base(pixel_um=0))  # type: ignore[arg-type]

    def test_read_noise_non_negative(self) -> None:
        CameraEntry(**self._base(read_noise_e=0))  # type: ignore[arg-type]
        CameraEntry(**self._base(read_noise_e=1.5))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            CameraEntry(**self._base(read_noise_e=-0.1))  # type: ignore[arg-type]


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
        e = EyepieceEntry(**self._base())  # type: ignore[arg-type]
        assert e.afov_deg == 100.0

    def test_afov_upper_bound(self) -> None:
        EyepieceEntry(**self._base(afov_deg=120))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            EyepieceEntry(**self._base(afov_deg=121))  # type: ignore[arg-type]

    def test_barrel_enum(self) -> None:
        for b in (24.5, 31.75, 50.8, 76.2):
            EyepieceEntry(**self._base(barrel_mm=b))  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            EyepieceEntry(**self._base(barrel_mm=42))  # type: ignore[arg-type]

    def test_optical_design_free_string(self) -> None:
        EyepieceEntry(**self._base(optical_design="Plossl"))  # type: ignore[arg-type]
        EyepieceEntry(**self._base(optical_design="some-brand-new-design-2027"))  # type: ignore[arg-type]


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
            SetupEntry(**self._base(camera=None))  # type: ignore[arg-type]

    def test_visual_requires_eyepiece(self) -> None:
        with pytest.raises(ValidationError, match="visual"):
            SetupEntry(**self._base(mode="visual", camera=None, eyepiece=None))  # type: ignore[arg-type]

    def test_visual_with_eyepiece_valid(self) -> None:
        SetupEntry(**self._base(mode="visual", camera=None, eyepiece="ethos-21"))  # type: ignore[arg-type]

    def test_barlow_and_reducer_mutually_exclusive(self) -> None:
        with pytest.raises(ValidationError, match="mutually exclusive"):
            SetupEntry(**self._base(barlow=2.0, reducer=0.8))  # type: ignore[arg-type]

    def test_reducer_upper_bound(self) -> None:
        SetupEntry(**self._base(reducer=0.5))  # type: ignore[arg-type]
        SetupEntry(**self._base(reducer=1.0))  # type: ignore[arg-type]  # boundary allowed
        with pytest.raises(ValidationError):
            SetupEntry(**self._base(reducer=1.0001))  # type: ignore[arg-type]
