"""CLI tests for `nadir target` (observability summary)."""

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
    name="Mahon",
    latitude=39.89,
    longitude=4.27,
    elevation_m=9.0,
)


@pytest.fixture()
def mock_resolve_place(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Bypass network for resolve_place — return Mahon regardless of input."""
    monkeypatch.setattr(
        _places_module,
        "resolve_place",
        AsyncMock(return_value=_MAHON),
    )
    yield


class TestNadirTarget:
    def test_m31_observability(self, mini_opennc: None, mock_resolve_place: None) -> None:
        result = runner.invoke(
            app,
            [
                "target",
                "--name", "M 31",
                "--place", "Mahon",
                "--start", "2026-10-15T19:00:00Z",
                "--end", "2026-10-16T06:00:00Z",
            ],
        )
        assert result.exit_code == 0, result.stdout + (result.output or "")
        out = result.stdout
        assert "M 31" in out
        assert "NGC 224" in out
        assert "Above 30 deg:" in out
        assert "Culmination:" in out
        assert "Moon sep:" in out
        assert "Rating:" in out

    def test_leo_triplet_observability(self, mini_opennc: None, mock_resolve_place: None) -> None:
        result = runner.invoke(
            app,
            [
                "target",
                "--name", "Leo Triplet",
                "--place", "Mahon",
                "--start", "2027-03-14T20:00:00Z",
                "--end", "2027-03-15T05:00:00Z",
            ],
        )
        assert result.exit_code == 0, result.stdout + (result.output or "")
        assert "Leo Triplet" in result.stdout
        assert "(group, 3 members)" in result.stdout

    def test_unknown_target_errors(self, mini_opennc: None, mock_resolve_place: None) -> None:
        result = runner.invoke(
            app,
            [
                "target",
                "--name", "Klingon",
                "--place", "Mahon",
                "--start", "2026-10-15T19:00:00Z",
                "--end", "2026-10-16T06:00:00Z",
            ],
        )
        assert result.exit_code != 0
