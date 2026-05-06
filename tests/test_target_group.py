"""Tests for TargetGroup schema (Task 8, Sprint 3)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from nadir.core.schemas import DeepSkyTarget, TargetGroup

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _make_dso(canonical_id: str, *, ra: float = 0.0, dec: float = 0.0) -> DeepSkyTarget:
    return DeepSkyTarget(
        name=canonical_id,
        canonical_id=canonical_id,
        subtype="galaxy",
        ra_deg=ra,
        dec_deg=dec,
    )


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def test_target_group_requires_two_members() -> None:
    with pytest.raises(ValidationError):
        TargetGroup(name="x", members=(_make_dso("M 65"),))


def test_target_group_two_members_is_valid() -> None:
    grp = TargetGroup(
        name="pair",
        members=(
            _make_dso("M 65", ra=169.733, dec=13.092),
            _make_dso("M 66", ra=170.062, dec=12.991),
        ),
    )
    assert len(grp.members) == 2


def test_target_group_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        TargetGroup(  # type: ignore[call-arg]
            name="Leo Triplet",
            members=(
                _make_dso("M 65", ra=169.733, dec=13.092),
                _make_dso("M 66", ra=170.062, dec=12.991),
            ),
            unknown_field="bad",
        )


def test_target_group_is_frozen() -> None:
    grp = TargetGroup(
        name="Leo Triplet",
        members=(
            _make_dso("M 65", ra=169.733, dec=13.092),
            _make_dso("M 66", ra=170.062, dec=12.991),
        ),
    )
    with pytest.raises((TypeError, ValidationError)):
        grp.name = "other"


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------


def _leo_triplet() -> TargetGroup:
    return TargetGroup(
        name="Leo Triplet",
        members=(
            _make_dso("M 65", ra=169.733, dec=13.092),
            _make_dso("M 66", ra=170.062, dec=12.991),
            _make_dso("NGC 3628", ra=170.071, dec=13.589),
        ),
    )


def test_target_group_primary_is_first_member() -> None:
    grp = _leo_triplet()
    assert grp.primary.canonical_id == "M 65"


def test_centroid_is_arithmetic_mean() -> None:
    grp = _leo_triplet()
    ra, dec = grp.centroid_ra_dec
    assert abs(ra - 169.955) < 0.01
    assert abs(dec - 13.224) < 0.01


def test_bounding_box_is_max_minus_min() -> None:
    grp = _leo_triplet()
    w, h = grp.bounding_box_deg
    assert abs(w - 0.338) < 0.001
    assert abs(h - 0.598) < 0.001
