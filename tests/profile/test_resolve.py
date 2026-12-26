"""Tests for nadir.profile.resolve — shorthand → (Location, Equipment)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.imaging import compute_fov
from nadir.core.schemas import Equipment, Location
from nadir.profile import store
from nadir.profile.resolve import (
    ConflictingArgumentsError,
    NoDefaultSetupError,
    resolve_location_only,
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
        slug="teruel", name="Teruel",
        latitude=40.406, longitude=-1.444, elevation_m=915.0, bortle=2,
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
    @pytest.mark.parametrize(("explicit", "expected"), [(None, 42), ("teruel", None)])
    def test_setup_horizon_precedes_global_location(
        self, explicit: str | None, expected: int | None,
    ) -> None:
        _seed_basic_catalog()
        store.save_location(LocationEntry(
            name="Garden", slug="garden", latitude=40, longitude=0, elevation_m=20,
            horizon_obstruction_deg=42, created_at=NOW,
        ))
        store.save_setup(SetupEntry(
            name="Garden setup", slug="garden-kit", mode="visual",
            telescope="newton-1200", eyepiece="ethos-21", default_location="garden",
            created_at=NOW,
        ))
        store.save_profile(ProfileMeta(
            default_location="teruel", default_visual_setup="garden-kit",
        ))
        site, _ = resolve_observation_context(
            location=explicit, setup=None, telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None, required_mode="visual",
        )
        assert site.horizon_obstruction_deg == expected

    def test_dict_passes_through(self) -> None:
        _seed_basic_catalog()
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
            location="teruel",
            setup="img-newton-asi533",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert isinstance(loc, Location)
        assert loc.name == "Teruel"
        assert loc.bortle == 2

    def test_none_uses_default_location(self) -> None:
        _seed_basic_catalog()
        store.save_profile(ProfileMeta(default_location="teruel"))
        loc, _ = resolve_observation_context(
            location=None,
            setup="img-newton-asi533",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert loc.name == "Teruel"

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
        assert "ghost" not in msg
        assert "LOCATION_NOT_SAVED" in msg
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
            location="teruel",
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
            location="teruel",
            setup="vis-newton-ethos",
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="visual",
        )
        field, _ = compute_fov(
            eq.effective_focal_mm, eq.sensor_width_mm, eq.sensor_height_mm
        )
        assert field == pytest.approx(1.75)  # 100 degrees at 1200 / 21 magnification

    @pytest.mark.parametrize("visual", [True, False])
    def test_mixed_setup_uses_component_for_mode(self, visual: bool) -> None:
        _seed_basic_catalog()
        setup = SetupEntry(
            slug="mixed", name="Mixed equipment", mode="visual" if visual else "imaging",
            telescope="newton-1200", camera="asi533", eyepiece="ethos-21", created_at=NOW,
        )
        store.save_setup(setup)
        _, eq = resolve_observation_context(
            location="teruel", setup="mixed", telescope=None, camera=None,
            eyepiece=None, barlow=None, reducer=None, filters=None, required_mode=setup.mode,
        )
        if visual:
            assert eq.camera == "Ethos 21"
        else:
            assert eq.camera == "ASI533"
            assert eq.pixel_um == 3.76

    def test_visual_override_recomputes_field(self) -> None:
        _seed_basic_catalog()
        _, eq = resolve_observation_context(
            location="teruel", setup="vis-newton-ethos",
            telescope={"focal_mm": 800, "aperture_mm": 100}, camera=None,
            eyepiece=None, barlow=2, reducer=None, filters=None, required_mode="visual",
        )
        field, _ = compute_fov(
            eq.effective_focal_mm, eq.sensor_width_mm, eq.sensor_height_mm
        )
        assert field == pytest.approx(1.3125)


class TestResolveOverrides:
    def test_inline_barlow_overrides_setup(self) -> None:
        _seed_basic_catalog()
        _, eq = resolve_observation_context(
            location="teruel",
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
            location="teruel",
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
            location="teruel",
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
                location="teruel",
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
            default_location="teruel",
            default_imaging_setup="img-newton-asi533",
        ))
        loc, eq = resolve_observation_context(
            location=None, setup=None,
            telescope=None, camera=None, eyepiece=None,
            barlow=None, reducer=None, filters=None,
            required_mode="imaging",
        )
        assert loc.name == "Teruel"
        assert eq.focal_length_mm == 1200
        assert eq.pixel_um == 3.76

    def test_required_mode_visual_uses_default(self) -> None:
        _seed_basic_catalog()
        store.save_profile(ProfileMeta(
            default_location="teruel",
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
        store.save_profile(ProfileMeta(default_location="teruel"))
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
                location="teruel",
                setup="broken",
                telescope=None, camera=None, eyepiece=None,
                barlow=None, reducer=None, filters=None,
                required_mode="visual",
            )


class TestResolveLocationOnly:
    def test_slug_resolves(self) -> None:
        _seed_basic_catalog()
        loc = resolve_location_only("teruel")
        assert isinstance(loc, Location)
        assert loc.name == "Teruel"

    def test_dict_resolves(self) -> None:
        loc = resolve_location_only(
            {"name": "Custom", "latitude": 40.0, "longitude": -3.0, "elevation_m": 600.0}
        )
        assert isinstance(loc, Location)
        assert loc.latitude == pytest.approx(40.0)

    def test_none_with_default_resolves(self) -> None:
        _seed_basic_catalog()
        store.save_profile(ProfileMeta(default_location="teruel"))
        loc = resolve_location_only(None)
        assert loc.name == "Teruel"

    def test_none_without_default_raises(self) -> None:
        with pytest.raises(store.ProfileEntryNotFound):
            resolve_location_only(None)
