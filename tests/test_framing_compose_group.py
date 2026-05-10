"""Tests for nadir.core.framing.compose.compose_group_frame.

Reference geometry (from mini OpenNGC fixture):
  Leo Triplet (NGC 3623, NGC 3627, NGC 3628)
  Bounding box: ~0.338 deg RA x ~0.598 deg Dec
  Centroid: RA~169.955 deg, Dec~13.224 deg

Equipment used:
  NEWTON_2x_BARLOW: f=2000mm (1000mm + Barlow 2.0), ASI533 11.3x11.3mm
    -> FOV ~0.324 deg x 0.324 deg  -- group does NOT fit (bbox height 0.598 > 0.324)
  NEWTON_200_F5_ASI533: f=1000mm, ASI533 11.3x11.3mm
    -> FOV ~0.647 deg x 0.647 deg  -- group fits (0.338 x 0.598 both < 0.647)
  REDCAT_400MM_ASI2600: f=400mm, ASI2600MC 23.5x15.7mm
    -> FOV ~3.37 deg x 2.25 deg    -- group fits comfortably
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.ephemeris.positions import compute_group_position
from nadir.core.ephemeris.schemas import GroupPosition
from nadir.core.framing import FrameGroupDescription, compose_group_frame
from nadir.core.schemas import Equipment, Location, TargetGroup
from nadir.core.targets.catalog import resolve_target

# ---------------------------------------------------------------------------
# Shared constants
# ---------------------------------------------------------------------------

MAHON = Location(name="Maó", latitude=39.89, longitude=4.27, elevation_m=9.0)
LEO_CULMINATION_UTC = datetime(2027, 3, 15, 1, 30, tzinfo=UTC)

# Newton 200/1000mm at native focal → group fits
NEWTON_200_F5_ASI533 = Equipment(
    telescope="Newton 200/1000",
    mount="EQ6-R",
    focal_length_mm=1000.0,
    aperture_mm=200.0,
    camera="ASI533MC",
    pixel_um=3.76,
    sensor_width_mm=11.3,
    sensor_height_mm=11.3,
)

# Same scope with Barlow x2 -> effective focal 2000mm, FOV halved -> group does NOT fit
NEWTON_200_F5_BARLOW2 = Equipment(
    telescope="Newton 200/1000",
    mount="EQ6-R",
    focal_length_mm=1000.0,
    aperture_mm=200.0,
    camera="ASI533MC",
    pixel_um=3.76,
    sensor_width_mm=11.3,
    sensor_height_mm=11.3,
    barlow=2.0,
)

# Wide-field setup → group fits comfortably
REDCAT_400MM_ASI2600 = Equipment(
    telescope="RedCat 51",
    focal_length_mm=400.0,
    aperture_mm=51.0,
    camera="ASI2600MC",
    pixel_um=3.76,
    sensor_width_mm=23.5,
    sensor_height_mm=15.7,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def leo_group(mini_opennc: None) -> TargetGroup:
    """Leo Triplet resolved from mini fixture."""
    group = resolve_target("Leo Triplet")
    assert isinstance(group, TargetGroup)
    return group


@pytest.fixture()
def leo_position(leo_group: TargetGroup) -> GroupPosition:
    """GroupPosition for Leo Triplet at culmination."""
    return compute_group_position(leo_group, MAHON, LEO_CULMINATION_UTC)


# ---------------------------------------------------------------------------
# Spec tests
# ---------------------------------------------------------------------------


class TestComposeGroupFrameFits:
    def test_leo_triplet_long_focal_does_not_fit(
        self, leo_position: GroupPosition
    ) -> None:
        """At f=2000mm, FOV ≈ 0.324°; bbox height 0.598° > 0.324° → does not fit."""
        desc = compose_group_frame(leo_position, NEWTON_200_F5_BARLOW2, seeing_arcsec=2.0)
        assert isinstance(desc, FrameGroupDescription)
        assert desc.group_fits_in_frame is False
        assert len(desc.members_outside_frame) >= 1

    def test_leo_triplet_native_focal_fits_bbox(self, leo_position: GroupPosition) -> None:
        """At f=1000mm, FOV ~0.647 deg; bbox 0.338 x 0.598 deg fits within the FOV.

        Note: the Leo Triplet's arithmetic centroid is NOT at the centre of its
        bounding box (NGC 3628 is 0.365 deg above the centroid vs. 0.233 deg below
        for NGC 3627).  So group_fits_in_frame is True (the bbox fits) but NGC 3628
        may still be flagged by the stricter per-member half-FOV check.
        """
        desc = compose_group_frame(
            leo_position, NEWTON_200_F5_ASI533, seeing_arcsec=2.0
        )
        assert isinstance(desc, FrameGroupDescription)
        assert desc.group_fits_in_frame is True

    def test_leo_triplet_short_focal_all_members_inside(
        self, leo_position: GroupPosition
    ) -> None:
        """At f=400mm, FOV ~3.37 x 2.25 deg; all members comfortably inside."""
        desc = compose_group_frame(
            leo_position, REDCAT_400MM_ASI2600, seeing_arcsec=2.0
        )
        assert desc.group_fits_in_frame is True
        assert desc.members_outside_frame == ()


# ---------------------------------------------------------------------------
# Structural / propagation tests
# ---------------------------------------------------------------------------


class TestComposeGroupFrameStructure:
    def test_propagates_group_position(self, leo_position: GroupPosition) -> None:
        """desc.group_position is the same object passed in."""
        desc = compose_group_frame(leo_position, NEWTON_200_F5_ASI533)
        assert desc.group_position is leo_position

    def test_propagates_equipment(self, leo_position: GroupPosition) -> None:
        """desc.equipment is the same object passed in."""
        desc = compose_group_frame(leo_position, NEWTON_200_F5_ASI533)
        assert desc.equipment is NEWTON_200_F5_ASI533

    def test_propagates_location(self, leo_position: GroupPosition) -> None:
        """desc.location matches gp.location."""
        desc = compose_group_frame(leo_position, NEWTON_200_F5_ASI533)
        assert desc.location == leo_position.location

    def test_image_scale_matches_focal_length(
        self, leo_position: GroupPosition
    ) -> None:
        """Image scale at f=1000mm, pixel 3.76µm: 206.265 * 3.76 / 1000 ≈ 0.7756 "/px."""
        desc = compose_group_frame(leo_position, NEWTON_200_F5_ASI533)
        expected_scale = 206.265 * 3.76 / 1000.0
        assert desc.image_scale_arcsec_per_px == pytest.approx(expected_scale, rel=1e-4)

    def test_fov_width_matches_sensor_and_focal(
        self, leo_position: GroupPosition
    ) -> None:
        """FOV width at f=1000mm, 11.3mm sensor ≈ 0.647°."""
        desc = compose_group_frame(leo_position, NEWTON_200_F5_ASI533)
        assert desc.fov_width_deg == pytest.approx(0.647, abs=1e-2)

    def test_sampling_verdict_is_valid(self, leo_position: GroupPosition) -> None:
        """sampling.verdict is one of the three valid Verdict literals."""
        desc = compose_group_frame(
            leo_position, NEWTON_200_F5_ASI533, seeing_arcsec=2.0
        )
        assert desc.sampling.verdict in {"undersampled", "well-sampled", "oversampled"}

    def test_members_outside_lists_canonical_ids(
        self, leo_group: TargetGroup, leo_position: GroupPosition
    ) -> None:
        """When group doesn't fit, listed IDs are canonical_ids of group members."""
        desc = compose_group_frame(leo_position, NEWTON_200_F5_BARLOW2, seeing_arcsec=2.0)
        assert desc.group_fits_in_frame is False
        valid_ids = {m.canonical_id for m in leo_group.members}
        for cid in desc.members_outside_frame:
            assert cid in valid_ids, f"{cid!r} is not a group member canonical_id"

    def test_result_is_frozen(self, leo_position: GroupPosition) -> None:
        """FrameGroupDescription is immutable: attribute assignment raises at runtime."""
        from pydantic import ValidationError

        desc = compose_group_frame(leo_position, NEWTON_200_F5_ASI533)
        new_val = not desc.group_fits_in_frame
        with pytest.raises(ValidationError):
            desc.group_fits_in_frame = new_val  # noqa: E501
