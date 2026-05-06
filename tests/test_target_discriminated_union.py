"""Tests for the discriminated-union Target type in nadir.core.schemas."""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from nadir.core.schemas import (
    DeepSkyTarget,
    LunarTarget,
    PlanetaryTarget,
    SolarTarget,
    Target,
)


def test_solar_target_minimal() -> None:
    t = SolarTarget()
    assert t.type == "solar"
    assert t.name == "Sun"


def test_lunar_target_minimal() -> None:
    t = LunarTarget()
    assert t.type == "lunar"
    assert t.name == "Moon"


def test_solar_target_is_frozen() -> None:
    t = SolarTarget()
    with pytest.raises(ValidationError):
        t.name = "NotSun"


def test_lunar_target_is_frozen() -> None:
    t = LunarTarget()
    with pytest.raises(ValidationError):
        t.name = "NotMoon"


def test_planetary_target_valid() -> None:
    t = PlanetaryTarget(body_name="mars", name="Mars")
    assert t.type == "planetary"
    assert t.body_name == "mars"
    assert t.name == "Mars"


def test_planetary_target_validates_body_name() -> None:
    with pytest.raises(ValidationError):
        PlanetaryTarget(body_name="pluto", name="Pluto")  # type: ignore[arg-type]


def test_planetary_target_is_frozen() -> None:
    t = PlanetaryTarget(body_name="jupiter", name="Jupiter")
    with pytest.raises(ValidationError):
        t.name = "NotJupiter"


def test_deep_sky_target_requires_canonical_id_and_coords() -> None:
    with pytest.raises(ValidationError):
        DeepSkyTarget(name="x", subtype="galaxy")  # type: ignore[call-arg]


def test_deep_sky_target_valid() -> None:
    t = DeepSkyTarget(
        name="M 31",
        canonical_id="NGC 224",
        subtype="galaxy",
        ra_deg=10.68,
        dec_deg=41.27,
    )
    assert t.type == "deep_sky"
    assert t.canonical_id == "NGC 224"
    assert t.subtype == "galaxy"
    assert t.magnitude_v is None


def test_deep_sky_target_with_optional_fields() -> None:
    t = DeepSkyTarget(
        name="M 31",
        canonical_id="NGC 224",
        subtype="galaxy",
        ra_deg=10.68,
        dec_deg=41.27,
        magnitude_v=3.44,
        angular_size_major_arcmin=190.0,
        angular_size_minor_arcmin=60.0,
        position_angle_deg=35.0,
        constellation="Andromeda",
    )
    assert t.magnitude_v == pytest.approx(3.44)
    assert t.constellation == "Andromeda"


def test_deep_sky_target_is_frozen() -> None:
    t = DeepSkyTarget(
        name="M 31",
        canonical_id="NGC 224",
        subtype="galaxy",
        ra_deg=10.68,
        dec_deg=41.27,
    )
    with pytest.raises(ValidationError):
        t.name = "M 32"


def test_target_union_dispatches_solar() -> None:
    adapter: TypeAdapter[Target] = TypeAdapter(Target)
    parsed = adapter.validate_python({"type": "solar"})
    assert isinstance(parsed, SolarTarget)


def test_target_union_dispatches_lunar() -> None:
    adapter: TypeAdapter[Target] = TypeAdapter(Target)
    parsed = adapter.validate_python({"type": "lunar"})
    assert isinstance(parsed, LunarTarget)


def test_target_union_dispatches_by_type() -> None:
    adapter: TypeAdapter[Target] = TypeAdapter(Target)
    payload = {
        "type": "deep_sky",
        "name": "M 31",
        "canonical_id": "NGC 224",
        "subtype": "galaxy",
        "ra_deg": 10.68,
        "dec_deg": 41.27,
    }
    parsed = adapter.validate_python(payload)
    assert isinstance(parsed, DeepSkyTarget)
    assert parsed.canonical_id == "NGC 224"


def test_target_union_dispatches_planetary() -> None:
    adapter: TypeAdapter[Target] = TypeAdapter(Target)
    parsed = adapter.validate_python(
        {"type": "planetary", "body_name": "saturn", "name": "Saturn"}
    )
    assert isinstance(parsed, PlanetaryTarget)
    assert parsed.body_name == "saturn"


def test_target_union_rejects_unknown_type() -> None:
    adapter: TypeAdapter[Target] = TypeAdapter(Target)
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "comet", "name": "Halley"})


def test_solar_target_rejects_extra_fields() -> None:
    """A misclassified payload (type=solar but body_name set) should raise, not silently drop."""
    adapter: TypeAdapter[Target] = TypeAdapter(Target)
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "solar", "body_name": "mars", "name": "x"})
