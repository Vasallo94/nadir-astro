"""Snapshot tests for render_svg with deep-sky targets.

Reference time: 2026-10-15 22:00 UTC from Mahón (39.89°N, 4.27°E, 16 m).
All four parametrized targets are above the horizon at that instant:
  - NGC 224  (M31) alt ≈  80.5°  (nearly overhead)
  - NGC 6205 (M13) alt ≈  10.9°  (setting west)
  - NGC 7000       alt ≈  57.7°  (high south-west)

Group tests use Leo Triplet at culmination (2027-03-15 01:30 UTC from Maó).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.core.ephemeris.positions import compute_group_position, compute_target_position
from nadir.core.framing.compose import compose_frame, compose_group_frame
from nadir.core.framing.svg import render_svg
from nadir.core.schemas import Equipment, Location, TargetGroup
from nadir.core.targets.catalog import _target_from_opennc, resolve_target

_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "svg"

MAHON = Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)
REFERENCE_UTC = datetime(2026, 10, 15, 22, 0, tzinfo=UTC)

# Group tests use Maó (same coordinates, official spelling used in compose tests).
MAO = Location(name="Maó", latitude=39.89, longitude=4.27, elevation_m=9.0)
LEO_CULMINATION_UTC = datetime(2027, 3, 15, 1, 30, tzinfo=UTC)


@pytest.fixture()
def newton_200_f5_asi533_barlow_2x(newton_200_f5_asi533: Equipment) -> Equipment:
    """Newton 200/1000 with ASI533MC and Barlow 2x — effective focal 2000mm, FOV ~0.324°."""
    return newton_200_f5_asi533.model_copy(update={"barlow": 2.0})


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


# ---------------------------------------------------------------------------
# Group SVG snapshot tests (Task 18)
# ---------------------------------------------------------------------------


def test_leo_triplet_too_tight_svg_byte_stable(
    mini_opennc: None,
    newton_200_f5_asi533_barlow_2x: Equipment,
) -> None:
    """Leo Triplet at f=2000mm (Barlow 2x): bbox exceeds FOV → yellow banner present."""
    group = resolve_target("Leo Triplet")
    assert isinstance(group, TargetGroup)
    gp = compute_group_position(group, MAO, LEO_CULMINATION_UTC)
    desc = compose_group_frame(gp, newton_200_f5_asi533_barlow_2x, seeing_arcsec=2.0)
    assert not desc.group_fits_in_frame, "Pre-condition: group must not fit at f=2000mm"
    actual = render_svg(desc)
    fixture_path = _FIXTURE_DIR / "leo_triplet_too_tight.svg"
    expected = fixture_path.read_text(encoding="utf-8")
    assert actual == expected
    # Smoke: yellow banner is present.
    assert "Group exceeds FOV" in actual


def test_leo_triplet_fits_svg_byte_stable(
    mini_opennc: None,
    redcat_400mm_asi2600: Equipment,
) -> None:
    """Leo Triplet at f=400mm (RedCat): group fits → no yellow banner."""
    group = resolve_target("Leo Triplet")
    assert isinstance(group, TargetGroup)
    gp = compute_group_position(group, MAO, LEO_CULMINATION_UTC)
    desc = compose_group_frame(gp, redcat_400mm_asi2600, seeing_arcsec=2.0)
    assert desc.group_fits_in_frame, "Pre-condition: group must fit at f=400mm"
    actual = render_svg(desc)
    fixture_path = _FIXTURE_DIR / "leo_triplet_fits.svg"
    expected = fixture_path.read_text(encoding="utf-8")
    assert actual == expected
    # Smoke: no yellow banner.
    assert "Group exceeds FOV" not in actual
