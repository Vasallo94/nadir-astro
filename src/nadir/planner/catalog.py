"""Curated built-in target catalogue for the night-session planner."""

from __future__ import annotations

from nadir.planner.schemas import CatalogTarget, SessionPreferences


def _hms_to_deg(hours: int, minutes: int, seconds: float) -> float:
    return 15.0 * (hours + minutes / 60.0 + seconds / 3600.0)


def _dms_to_deg(sign: int, degrees: int, minutes: int, seconds: float) -> float:
    value = degrees + minutes / 60.0 + seconds / 3600.0
    return value if sign >= 0 else -value


_CATALOG: tuple[CatalogTarget, ...] = (
    CatalogTarget(
        key="m31",
        name="M31 Andromeda Galaxy",
        target_class="galaxy",
        ra_deg=_hms_to_deg(0, 42, 44.3),
        dec_deg=_dms_to_deg(+1, 41, 16, 9.0),
        magnitude=3.4,
        angular_size_arcmin=190.0,
        moonlight_sensitivity=0.95,
        notes="Huge field; often needs short focal lengths for imaging.",
    ),
    CatalogTarget(
        key="m33",
        name="M33 Triangulum Galaxy",
        target_class="galaxy",
        ra_deg=_hms_to_deg(1, 33, 50.9),
        dec_deg=_dms_to_deg(+1, 30, 39, 37.0),
        magnitude=5.7,
        angular_size_arcmin=70.0,
        recommended_min_aperture_mm=120.0,
        moonlight_sensitivity=1.0,
        notes="Low surface brightness; rewards dark transparent skies.",
    ),
    CatalogTarget(
        key="m42",
        name="M42 Orion Nebula",
        target_class="emission_nebula",
        ra_deg=_hms_to_deg(5, 35, 17.3),
        dec_deg=_dms_to_deg(-1, 5, 23, 28.0),
        magnitude=4.0,
        angular_size_arcmin=65.0,
        moonlight_sensitivity=0.35,
    ),
    CatalogTarget(
        key="m45",
        name="M45 Pleiades",
        target_class="open_cluster",
        ra_deg=_hms_to_deg(3, 47, 24.0),
        dec_deg=_dms_to_deg(+1, 24, 7, 0.0),
        magnitude=1.6,
        angular_size_arcmin=110.0,
        moonlight_sensitivity=0.25,
    ),
    CatalogTarget(
        key="m13",
        name="M13 Hercules Globular Cluster",
        target_class="globular_cluster",
        ra_deg=_hms_to_deg(16, 41, 41.2),
        dec_deg=_dms_to_deg(+1, 36, 27, 35.0),
        magnitude=5.8,
        angular_size_arcmin=20.0,
        moonlight_sensitivity=0.2,
    ),
    CatalogTarget(
        key="m27",
        name="M27 Dumbbell Nebula",
        target_class="planetary_nebula",
        ra_deg=_hms_to_deg(19, 59, 36.3),
        dec_deg=_dms_to_deg(+1, 22, 43, 16.0),
        magnitude=7.5,
        angular_size_arcmin=8.0,
        moonlight_sensitivity=0.2,
    ),
    CatalogTarget(
        key="m57",
        name="M57 Ring Nebula",
        target_class="planetary_nebula",
        ra_deg=_hms_to_deg(18, 53, 35.1),
        dec_deg=_dms_to_deg(+1, 33, 1, 45.0),
        magnitude=8.8,
        angular_size_arcmin=1.4,
        recommended_min_aperture_mm=80.0,
        moonlight_sensitivity=0.15,
        notes="Tiny but resilient; good compact fallback under mediocre skies.",
    ),
    CatalogTarget(
        key="ngc7000",
        name="NGC 7000 North America Nebula",
        target_class="emission_nebula",
        ra_deg=_hms_to_deg(20, 58, 48.0),
        dec_deg=_dms_to_deg(+1, 44, 20, 0.0),
        magnitude=4.0,
        angular_size_arcmin=120.0,
        best_for_modes=("imaging",),
        moonlight_sensitivity=0.3,
        notes="Best with short focal lengths and often with narrowband or dual-band.",
    ),
    CatalogTarget(
        key="veil",
        name="Veil Nebula",
        target_class="emission_nebula",
        ra_deg=_hms_to_deg(20, 45, 38.0),
        dec_deg=_dms_to_deg(+1, 30, 43, 0.0),
        magnitude=7.0,
        angular_size_arcmin=180.0,
        best_for_modes=("imaging",),
        moonlight_sensitivity=0.35,
    ),
    CatalogTarget(
        key="rosette",
        name="Rosette Nebula",
        target_class="emission_nebula",
        ra_deg=_hms_to_deg(6, 33, 45.0),
        dec_deg=_dms_to_deg(+1, 4, 59, 0.0),
        magnitude=9.0,
        angular_size_arcmin=80.0,
        best_for_modes=("imaging",),
        moonlight_sensitivity=0.35,
    ),
    CatalogTarget(
        key="m8",
        name="M8 Lagoon Nebula",
        target_class="emission_nebula",
        ra_deg=_hms_to_deg(18, 3, 37.0),
        dec_deg=_dms_to_deg(-1, 24, 23, 12.0),
        magnitude=6.0,
        angular_size_arcmin=90.0,
        moonlight_sensitivity=0.35,
    ),
    CatalogTarget(
        key="m16",
        name="M16 Eagle Nebula",
        target_class="emission_nebula",
        ra_deg=_hms_to_deg(18, 18, 48.0),
        dec_deg=_dms_to_deg(-1, 13, 49, 0.0),
        magnitude=6.4,
        angular_size_arcmin=35.0,
        moonlight_sensitivity=0.35,
    ),
    CatalogTarget(
        key="m51",
        name="M51 Whirlpool Galaxy",
        target_class="galaxy",
        ra_deg=_hms_to_deg(13, 29, 52.7),
        dec_deg=_dms_to_deg(+1, 47, 11, 43.0),
        magnitude=8.4,
        angular_size_arcmin=11.0,
        recommended_min_aperture_mm=120.0,
        moonlight_sensitivity=0.9,
    ),
    CatalogTarget(
        key="m81",
        name="M81 Bode Galaxy",
        target_class="galaxy",
        ra_deg=_hms_to_deg(9, 55, 33.2),
        dec_deg=_dms_to_deg(+1, 69, 3, 55.0),
        magnitude=6.9,
        angular_size_arcmin=26.0,
        moonlight_sensitivity=0.85,
    ),
    CatalogTarget(
        key="m82",
        name="M82 Cigar Galaxy",
        target_class="galaxy",
        ra_deg=_hms_to_deg(9, 55, 52.2),
        dec_deg=_dms_to_deg(+1, 69, 40, 47.0),
        magnitude=8.4,
        angular_size_arcmin=11.0,
        moonlight_sensitivity=0.75,
    ),
    CatalogTarget(
        key="double_cluster",
        name="Double Cluster",
        target_class="open_cluster",
        ra_deg=_hms_to_deg(2, 20, 0.0),
        dec_deg=_dms_to_deg(+1, 57, 8, 0.0),
        magnitude=3.7,
        angular_size_arcmin=60.0,
        moonlight_sensitivity=0.2,
    ),
    CatalogTarget(
        key="albireo",
        name="Albireo",
        target_class="double_star",
        ra_deg=_hms_to_deg(19, 30, 43.3),
        dec_deg=_dms_to_deg(+1, 27, 57, 35.0),
        magnitude=3.1,
        angular_size_arcmin=0.1,
        best_for_modes=("visual",),
        moonlight_sensitivity=0.05,
        notes="Classic visual showpiece and a reliable fallback under bright skies.",
    ),
)


def list_catalog_targets() -> tuple[CatalogTarget, ...]:
    """Return the immutable built-in planner catalogue."""
    return _CATALOG


def catalog_targets_for_preferences(
    preferences: SessionPreferences,
) -> list[CatalogTarget]:
    """Filter the built-in catalogue by user-selected target classes."""
    if not preferences.target_classes:
        return list(_CATALOG)
    allowed = set(preferences.target_classes)
    return [target for target in _CATALOG if target.target_class in allowed]


def resolve_catalog_target(name_or_key: str) -> CatalogTarget:
    """Resolve a curated target by key or case-insensitive name."""
    key = name_or_key.strip().lower()
    for target in _CATALOG:
        if key == target.key or key == target.name.lower():
            return target
    raise ValueError(f"Planner target {name_or_key!r} not found in the curated catalogue.")
