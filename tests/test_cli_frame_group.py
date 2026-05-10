"""CLI tests for `nadir frame-group`.

Mocks ``_places.resolve_place`` to return a fixed Mahón Location,
avoiding any network calls.
"""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock

import pytest
from typer.testing import CliRunner

import nadir.feeds.places as _places_module
from nadir.cli.app import app
from nadir.core.schemas import Location

runner = CliRunner()

_MAHON = Location(
    name="Mahón",
    latitude=39.8896,
    longitude=4.2658,
    elevation_m=16.0,
)

_COMMON_EQUIPMENT_ARGS = [
    "--focal", "1000",
    "--aperture", "200",
    "--pixel", "3.76",
    "--sensor-w", "11.3",
    "--sensor-h", "11.3",
]


@pytest.fixture()
def mock_resolve_place(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Monkeypatch resolve_place to return a fixed Mahón Location."""
    monkeypatch.setattr(
        _places_module,
        "resolve_place",
        AsyncMock(return_value=_MAHON),
    )
    yield


class TestFrameGroupCommand:
    def test_nadir_frame_group_leo_triplet(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """frame-group with Leo Triplet prints group name, members, bounding box, centroid."""
        result = runner.invoke(
            app,
            [
                "frame-group",
                "--group", "Leo Triplet",
                "--place", "Mahón",
                "--when", "2027-03-15T01:30:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code == 0, result.output
        out = result.stdout
        # Group name
        assert "Leo Triplet" in out
        # All three members
        assert "NGC 3623" in out
        assert "NGC 3627" in out
        assert "NGC 3628" in out
        # Bounding box
        assert "Bounding:" in out
        # Centroid
        assert "Centroid:" in out
        # FOV
        assert "FOV:" in out
        # Fits line
        assert "Group fits in frame:" in out

    def test_nadir_frame_group_unknown_alias_errors(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """frame-group with unknown group name exits non-zero."""
        result = runner.invoke(
            app,
            [
                "frame-group",
                "--group", "Klingon Cluster",
                "--place", "Mahón",
                "--when", "2027-03-15T01:30:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code != 0
        combined = result.output
        assert "Klingon Cluster" in combined or "not found" in combined.lower()

    def test_nadir_frame_group_single_alias_errors(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """frame-group with a single-member alias exits non-zero with pointer to 'frame'."""
        result = runner.invoke(
            app,
            [
                "frame-group",
                "--group", "Andromeda Galaxy",
                "--place", "Mahón",
                "--when", "2027-03-15T01:30:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code != 0
        combined = result.output
        assert "frame" in combined

    def test_nadir_frame_group_members_list_galaxy_subtype(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """frame-group output includes subtype for each member."""
        result = runner.invoke(
            app,
            [
                "frame-group",
                "--group", "Leo Triplet",
                "--place", "Mahón",
                "--when", "2027-03-15T01:30:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code == 0
        # Leo Triplet members are all galaxies
        assert "galaxy" in result.stdout
