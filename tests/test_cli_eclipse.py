"""CLI contract tests for eclipse circumstances."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from typer.testing import CliRunner

import nadir.cli.app as cli
from nadir.core.eclipse_schemas import EclipseCircumstances, EclipseContact, SiteRanking
from nadir.core.schemas import Location

runner = CliRunner()


def _ponferrada_result() -> EclipseCircumstances:
    location = Location(
        name="Ponferrada", latitude=42.546, longitude=-6.591, elevation_m=540
    )

    def contact(hour: int, minute: int, second: int, altitude: float) -> EclipseContact:
        return EclipseContact(
            when=datetime(2026, 8, 12, hour, minute, second, tzinfo=UTC),
            sun_altitude_deg=altitude,
            sun_azimuth_deg=281.0,
        )

    return EclipseCircumstances(
        location=location,
        first_contact=contact(17, 32, 43, 20.7),
        second_contact=contact(18, 28, 45, 10.5),
        maximum=contact(18, 29, 28, 10.4),
        third_contact=contact(18, 30, 11, 10.2),
        fourth_contact=contact(19, 22, 36, 1.2),
        magnitude=1.007,
        obscuration=1.0,
        is_visible=True,
        is_total=True,
        is_annular=False,
        central_duration_s=86,
        moon_sun_radius_ratio=1.034,
    )


def test_eclipse_coordinates_show_local_totality_and_horizon_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        cli, "compute_eclipse_circumstances", lambda location, when: _ponferrada_result()
    )

    result = runner.invoke(
        cli.app,
        [
            "eclipse",
            "--date",
            "2026-08-12",
            "--lat",
            "42.546",
            "--lon",
            "-6.591",
            "--elevation",
            "540",
            "--tz",
            "Europe/Madrid",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "TOTAL" in result.stdout
    assert "20:29:28" in result.stdout
    assert "unobstructed horizon" in result.stdout


def test_eclipse_site_comparison_marks_low_horizon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    circumstances = _ponferrada_result()
    other = circumstances.model_copy(
        update={
            "location": Location(
                name="Sanabria", latitude=42.0, longitude=-6.7, elevation_m=900
            )
        }
    )
    monkeypatch.setattr(cli, "resolve_location_only", lambda slug: circumstances.location)
    monkeypatch.setattr(
        cli,
        "rank_sites",
        lambda sites, when: [
            SiteRanking(rank=1, circumstances=circumstances),
            SiteRanking(rank=2, circumstances=other),
        ],
    )

    result = runner.invoke(
        cli.app,
        [
            "eclipse",
            "--date",
            "2026-08-12",
            "--location",
            "north",
            "--location",
            "south",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "[LOW HORIZON]" in result.stdout
    assert "Real horizon obstructions are not modeled" in result.stdout


def test_eclipse_rejects_datetime_instead_of_date() -> None:
    result = runner.invoke(
        cli.app, ["eclipse", "--date", "2026-08-12T00:00:00Z", "--lat", "0", "--lon", "0"]
    )

    assert result.exit_code == 2
    assert "YYYY-MM-DD" in result.output
