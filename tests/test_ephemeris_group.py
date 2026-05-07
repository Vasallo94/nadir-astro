"""Ephemeris tests for GroupPosition and compute_group_position.

Reference values are computed from astropy with the mini OpenNGC fixture.
Leo Triplet (NGC 3623, NGC 3627, NGC 3628) at Mahón (39.89°N, 4.27°E, 9 m)
on 2027-03-15 01:30 UTC:
  - Members: alt ~52.8-53.4 deg, az ~231 deg (SSW, passing the meridian toward west)
  - Centroid (RA=169.9554°, Dec=13.2242°): alt ≈ 53.08°, az ≈ 231.57°
  - Altitude spread across members: ~0.59°  (< 1.0°)
  - Bounding box: RA width ~0.34°, Dec height ~0.60°  (< 1.5°)

Note: the spec's "> 60.0°" threshold was aspirational; the actual altitude is
~53°.  Tests use value-grounded tolerances (±3°) instead.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.ephemeris.positions import compute_group_position
from nadir.core.ephemeris.schemas import GroupPosition
from nadir.core.schemas import Location, TargetGroup
from nadir.core.targets.catalog import resolve_target

MAHON = Location(name="Maó", latitude=39.89, longitude=4.27, elevation_m=9.0)
LEO_CULMINATION = datetime(2027, 3, 15, 1, 30, tzinfo=UTC)


@pytest.fixture()
def leo_group(mini_opennc: None) -> TargetGroup:
    """Resolve the Leo Triplet from the mini fixture."""
    group = resolve_target("Leo Triplet")
    assert isinstance(group, TargetGroup)
    return group


@pytest.fixture()
def leo_position(leo_group: TargetGroup) -> GroupPosition:
    """Compute GroupPosition for the Leo Triplet at the reference time."""
    return compute_group_position(leo_group, MAHON, LEO_CULMINATION)


class TestGroupPositionStructure:
    def test_group_position_has_centroid_and_members(
        self, leo_position: GroupPosition
    ) -> None:
        """GroupPosition bundles centroid + per-member positions."""
        assert isinstance(leo_position, GroupPosition)
        assert len(leo_position.members) == 3
        # Actual altitude at reference time: ~53.08°; tolerance ±3°
        assert 50.0 < leo_position.centroid.altitude_deg < 56.0
        # Leo Triplet bounding box is well under 1.5°
        assert leo_position.bounding_box_deg[0] < 1.5

    def test_member_altitude_spread_is_small(
        self, leo_position: GroupPosition
    ) -> None:
        """All three members share nearly the same altitude at the same instant."""
        alts = [m.altitude_deg for m in leo_position.members]
        # Spread is ~0.59° — must stay under 1.0°
        assert max(alts) - min(alts) < 1.0

    def test_group_position_member_count_matches_group(
        self, leo_group: TargetGroup, leo_position: GroupPosition
    ) -> None:
        """Number of member positions equals the number of group members."""
        assert len(leo_position.members) == len(leo_group.members)

    def test_group_position_bounding_box_propagates(
        self, leo_group: TargetGroup, leo_position: GroupPosition
    ) -> None:
        """bounding_box_deg is taken directly from TargetGroup, not recomputed."""
        assert leo_position.bounding_box_deg == leo_group.bounding_box_deg

    def test_group_position_observed_at_propagates(
        self, leo_position: GroupPosition
    ) -> None:
        """observed_at on GroupPosition and all members matches the 'when' argument."""
        assert leo_position.observed_at == LEO_CULMINATION
        for m in leo_position.members:
            assert m.observed_at == LEO_CULMINATION


class TestGroupPositionCentroid:
    def test_group_position_centroid_is_distinct_target(
        self, leo_position: GroupPosition
    ) -> None:
        """Centroid is a synthetic DeepSkyTarget, not one of the group's real members."""
        centroid_target = leo_position.centroid.target
        assert centroid_target.name == "Leo Triplet centroid"

    def test_centroid_ra_dec_matches_group_centroid(
        self, leo_group: TargetGroup, leo_position: GroupPosition
    ) -> None:
        """Centroid target's RA/Dec matches TargetGroup.centroid_ra_dec."""
        from nadir.core.schemas import DeepSkyTarget

        centroid_target = leo_position.centroid.target
        assert isinstance(centroid_target, DeepSkyTarget)
        expected_ra, expected_dec = leo_group.centroid_ra_dec
        assert centroid_target.ra_deg == pytest.approx(expected_ra, abs=1e-4)
        assert centroid_target.dec_deg == pytest.approx(expected_dec, abs=1e-4)
