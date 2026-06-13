"""Tests for deterministic planner acquisition recommendations."""

from __future__ import annotations

from datetime import timedelta

from nadir.core.schemas import DeepSkyTarget, DSOSubtype, Equipment
from nadir.planner.acquisition import recommend_acquisition


def _target(
    subtype: DSOSubtype,
    *,
    magnitude_v: float | None = None,
) -> DeepSkyTarget:
    return DeepSkyTarget(
        name=subtype.replace("_", " ").title(),
        canonical_id=f"TEST {subtype}",
        subtype=subtype,
        ra_deg=10.0,
        dec_deg=20.0,
        magnitude_v=magnitude_v,
    )


def _equipment(*, filters: list[str] | None = None) -> Equipment:
    return Equipment(
        telescope="Test refractor",
        mount="Test EQ mount",
        focal_length_mm=500.0,
        aperture_mm=80.0,
        camera="Test OSC",
        pixel_um=3.76,
        sensor_width_mm=23.5,
        sensor_height_mm=15.7,
        filters=filters or [],
    )


def test_galaxy_without_filter_uses_broadband_subs_under_dark_sky() -> None:
    recommendation = recommend_acquisition(
        target=_target("galaxy"),
        equipment=_equipment(),
        available_duration=timedelta(minutes=90),
        sky_bortle=4,
    )

    assert recommendation.exposure_seconds == 120
    assert recommendation.frame_count == 45
    assert recommendation.total_integration_minutes == 90.0
    assert (
        "broadband" in recommendation.filter_recommendation.lower()
        or "uv/ir" in recommendation.filter_recommendation.lower()
    )


def test_emission_nebula_with_dual_band_uses_long_narrowband_subs() -> None:
    recommendation = recommend_acquisition(
        target=_target("emission_nebula"),
        equipment=_equipment(filters=["dual-band"]),
        available_duration=timedelta(minutes=120),
        sky_bortle=5,
    )

    assert recommendation.exposure_seconds == 300
    assert recommendation.frame_count == 24
    assert recommendation.filter_recommendation == "Use selected dual-band/narrowband filter."


def test_galaxy_with_dual_band_recommends_broadband_and_warns() -> None:
    recommendation = recommend_acquisition(
        target=_target("galaxy"),
        equipment=_equipment(filters=["dual-band"]),
        available_duration=timedelta(minutes=90),
        sky_bortle=4,
    )

    assert "selected dual-band" not in recommendation.filter_recommendation.lower()
    assert (
        "broadband" in recommendation.filter_recommendation.lower()
        or "uv/ir" in recommendation.filter_recommendation.lower()
    )
    assert any(
        "not recommended" in warning.lower() and "emission" in warning.lower()
        for warning in recommendation.warnings
    )


def test_bright_globular_cluster_uses_short_subs_and_warns_saturation() -> None:
    recommendation = recommend_acquisition(
        target=_target("globular_cluster", magnitude_v=5.8),
        equipment=_equipment(),
        available_duration=timedelta(minutes=60),
        sky_bortle=4,
    )

    assert recommendation.exposure_seconds == 60
    assert any("saturation" in warning.lower() for warning in recommendation.warnings)


def test_globular_cluster_with_dual_band_recommends_broadband_and_warns_color() -> None:
    recommendation = recommend_acquisition(
        target=_target("globular_cluster"),
        equipment=_equipment(filters=["dual-band"]),
        available_duration=timedelta(minutes=60),
        sky_bortle=4,
    )

    assert "selected dual-band" not in recommendation.filter_recommendation.lower()
    assert (
        "broadband" in recommendation.filter_recommendation.lower()
        or "uv/ir" in recommendation.filter_recommendation.lower()
    )
    assert any(
        ("star colour" in warning.lower() or "star color" in warning.lower())
        for warning in recommendation.warnings
    )


def test_open_cluster_with_dual_band_recommends_broadband_and_warns_color() -> None:
    recommendation = recommend_acquisition(
        target=_target("open_cluster"),
        equipment=_equipment(filters=["dual-band"]),
        available_duration=timedelta(minutes=60),
        sky_bortle=4,
    )

    assert "selected dual-band" not in recommendation.filter_recommendation.lower()
    assert (
        "broadband" in recommendation.filter_recommendation.lower()
        or "uv/ir" in recommendation.filter_recommendation.lower()
    )
    assert any(
        ("star colour" in warning.lower() or "star color" in warning.lower())
        for warning in recommendation.warnings
    )


def test_duration_shorter_than_recommended_exposure_raises_value_error() -> None:
    try:
        recommend_acquisition(
            target=_target("emission_nebula"),
            equipment=_equipment(filters=["dual-band"]),
            available_duration=timedelta(minutes=4),
            sky_bortle=5,
        )
    except ValueError as exc:
        assert "available_duration" in str(exc)
        assert "recommended exposure" in str(exc)
    else:
        raise AssertionError("Expected ValueError for duration shorter than exposure")


def test_high_bortle_galaxy_uses_90_second_subs() -> None:
    recommendation = recommend_acquisition(
        target=_target("galaxy"),
        equipment=_equipment(),
        available_duration=timedelta(minutes=45),
        sky_bortle=7,
    )

    assert recommendation.exposure_seconds == 90
