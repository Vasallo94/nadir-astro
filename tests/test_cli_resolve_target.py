"""CLI tests for `nadir resolve` (target name resolution)."""

from __future__ import annotations

from typer.testing import CliRunner

from nadir.cli.app import app

runner = CliRunner()


class TestNadirResolve:
    def test_resolve_messier(self, mini_opennc: None) -> None:
        result = runner.invoke(app, ["resolve", "M 31"])
        assert result.exit_code == 0, result.output
        out = result.stdout
        assert "Single:" in out
        assert "NGC 224" in out
        assert "Andromeda" in out
        assert "galaxy" in out

    def test_resolve_group(self, mini_opennc: None) -> None:
        result = runner.invoke(app, ["resolve", "Leo Triplet"])
        assert result.exit_code == 0, result.output
        out = result.stdout
        assert "Group:" in out
        assert "3 members" in out

    def test_resolve_unknown_errors(self, mini_opennc: None) -> None:
        result = runner.invoke(app, ["resolve", "Klingon"])
        assert result.exit_code != 0

    def test_resolve_solar(self, mini_opennc: None) -> None:
        result = runner.invoke(app, ["resolve", "Sun"])
        assert result.exit_code == 0, result.output
        out = result.stdout
        assert "Single:" in out
        assert "Sun" in out

    def test_resolve_ngc_canonical(self, mini_opennc: None) -> None:
        result = runner.invoke(app, ["resolve", "NGC 598"])
        assert result.exit_code == 0, result.output
        out = result.stdout
        assert "Single:" in out
        assert "NGC 598" in out
        assert "galaxy" in out
        assert "Triangulum" in out

    def test_resolve_group_members_listed(self, mini_opennc: None) -> None:
        result = runner.invoke(app, ["resolve", "Leo Triplet"])
        assert result.exit_code == 0, result.output
        out = result.stdout
        # All three Leo Triplet members should appear
        assert "NGC 3623" in out
        assert "NGC 3627" in out
        assert "NGC 3628" in out
