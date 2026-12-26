"""CLI tests for `nadir frame` with DSO targets.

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


class TestFrameWithDSO:
    def test_nadir_frame_m31_outputs_dso_fields(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """frame on M 31 emits DSO-specific fields (canonical ID, subtype, mag, size)."""
        result = runner.invoke(
            app,
            [
                "frame",
                "--target", "M 31",
                "--place", "Mahón",
                "--when", "2026-10-15T22:00:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code == 0, result.output
        out = result.stdout
        # Target name and canonical ID
        assert "M 31" in out
        assert "NGC 224" in out
        # Subtype
        assert "galaxy" in out
        # Position
        assert "Alt:" in out
        assert "Az:" in out
        # FOV and sampling
        assert "FOV:" in out
        assert "Sampling:" in out
        # Magnitude
        assert "Mag:" in out or "mag" in out.lower()
        # Size
        assert "Size:" in out or "size" in out.lower()

    def test_nadir_frame_m31_canonical_id_label(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """frame output includes 'Canonical ID:' label for DSO targets."""
        result = runner.invoke(
            app,
            [
                "frame",
                "--target", "NGC 224",
                "--place", "Mahón",
                "--when", "2026-10-15T22:00:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code == 0, result.output
        assert "Canonical ID:" in result.stdout
        assert "NGC 224" in result.stdout

    def test_nadir_frame_m31_subtype_galaxy(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """The subtype field shows 'galaxy' for M 31."""
        result = runner.invoke(
            app,
            [
                "frame",
                "--target", "M 31",
                "--place", "Mahón",
                "--when", "2026-10-15T22:00:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code == 0
        assert "galaxy" in result.stdout

    def test_nadir_frame_with_group_name_errors_with_frame_group_pointer(
        self, mini_opennc: None, mock_resolve_place: None
    ) -> None:
        """frame with a group name exits non-zero and mentions 'frame-group'."""
        result = runner.invoke(
            app,
            [
                "frame",
                "--target", "Leo Triplet",
                "--place", "Mahón",
                "--when", "2026-10-15T22:00:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code != 0
        combined = result.output
        assert "frame-group" in combined

    def test_nadir_frame_solar_still_works(
        self, mock_resolve_place: None
    ) -> None:
        """frame on Sun still works without DSO-specific fields."""
        result = runner.invoke(
            app,
            [
                "frame",
                "--target", "Sun",
                "--place", "Mahón",
                "--when", "2026-08-12T12:00:00",
                *_COMMON_EQUIPMENT_ARGS,
            ],
        )
        assert result.exit_code == 0, result.output
        out = result.stdout
        assert "Target:" in out
        assert "Sun" in out
        assert "FOV:" in out
        assert "Sampling:" in out
        # Solar output should NOT have DSO-specific lines
        assert "Canonical ID:" not in out
        assert "Subtype:" not in out


def test_unknown_diameter_is_not_a_negative_fit(mock_resolve_place: None) -> None:
    result = runner.invoke(app, [
        "frame", "--target", "NGC2244", "--place", "Mahón",
        "--when", "2026-10-15T22:00:00", *_COMMON_EQUIPMENT_ARGS,
    ])
    assert result.exit_code == 0, result.output
    assert "unknown (missing angular size)" in result.stdout
