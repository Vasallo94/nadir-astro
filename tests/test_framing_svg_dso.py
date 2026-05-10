"""Snapshot tests for render_svg with deep-sky targets.

Reference time: 2026-10-15 22:00 UTC from Mahón (39.89°N, 4.27°E, 16 m).
All four parametrized targets are above the horizon at that instant:
  - NGC 224  (M31) alt ≈  80.5°  (nearly overhead)
  - NGC 6205 (M13) alt ≈  10.9°  (setting west)
  - NGC 7000       alt ≈  57.7°  (high south-west)
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.svg import render_svg
from nadir.core.schemas import Equipment, Location
from nadir.core.targets.catalog import _target_from_opennc

_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "svg"

MAHON = Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)
REFERENCE_UTC = datetime(2026, 10, 15, 22, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "target_id,equipment_fixture,fixture_name",
    [
        ("NGC 224", "newton_200_f5_asi533", "m31_long_focal.svg"),
        ("NGC 224", "redcat_400mm_asi2600", "m31_wide_field.svg"),
        ("NGC 6205", "newton_200_f5_asi533", "m13_globular.svg"),
        ("NGC 7000", "redcat_400mm_asi2600", "ngc7000_emission_nebula.svg"),
    ],
)
def test_dso_svg_byte_stable(
    target_id: str,
    equipment_fixture: str,
    fixture_name: str,
    mini_opennc: None,
    request: pytest.FixtureRequest,
) -> None:
    eq: Equipment = request.getfixturevalue(equipment_fixture)
    target = _target_from_opennc(target_id)
    pos = compute_target_position(target, MAHON, REFERENCE_UTC)
    desc = compose_frame(pos, eq, seeing_arcsec=2.0)
    actual = render_svg(desc)
    expected = (_FIXTURE_DIR / fixture_name).read_text(encoding="utf-8")
    assert actual == expected
