"""MCP contract tests for eclipse circumstances."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

import nadir.mcp.planning as planning
import nadir.mcp.server as server
from nadir.core.eclipse_schemas import EclipseCircumstances, EclipseContact, SiteRanking
from nadir.core.schemas import Location


def _ranking(name: str, rank: int) -> SiteRanking:
    location = Location(name=name, latitude=42.546, longitude=-6.591, elevation_m=540)
    maximum = EclipseContact(
        when=datetime(2026, 8, 12, 18, 29, 28, tzinfo=UTC),
        sun_altitude_deg=10.4,
        sun_azimuth_deg=281.0,
    )
    return SiteRanking(
        rank=rank,
        circumstances=EclipseCircumstances(
            location=location,
            first_contact=None,
            second_contact=None,
            maximum=maximum,
            third_contact=None,
            fourth_contact=None,
            magnitude=0.99,
            obscuration=0.98,
            is_visible=True,
            is_total=False,
            is_annular=False,
            central_duration_s=None,
            moon_sun_radius_ratio=1.03,
        ),
    )


async def test_eclipse_tool_resolves_and_ranks_multiple_sites(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolved: list[object] = []

    def resolve(site: object) -> Location:
        resolved.append(site)
        return Location(name=str(site), latitude=42.0, longitude=-6.0, elevation_m=0)

    monkeypatch.setattr("nadir.profile.resolve.resolve_location_only", resolve)
    monkeypatch.setattr(
        planning,
        "rank_sites",
        lambda locations, when: [_ranking("north", 1), _ranking("south", 2)],
    )

    result = await server.eclipse_circumstances(
        date="2026-08-12", sites=["north", "south"]
    )

    assert resolved == ["north", "south"]
    assert [site["rank"] for site in result["sites"]] == [1, 2]
    assert "Besselian" in result["accuracy"]


async def test_eclipse_tool_uses_default_location(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolved: list[object] = []

    def resolve(site: object) -> Location:
        resolved.append(site)
        return Location(name="default", latitude=42.0, longitude=-6.0, elevation_m=0)

    monkeypatch.setattr("nadir.profile.resolve.resolve_location_only", resolve)
    monkeypatch.setattr(planning, "rank_sites", lambda locations, when: [_ranking("default", 1)])

    result = await server.eclipse_circumstances(date="2026-08-12")

    assert resolved == [None]
    assert result["sites"][0]["circumstances"]["is_visible"] is True


async def test_eclipse_tool_rejects_datetime_string() -> None:
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        await server.eclipse_circumstances(date="2026-08-12T00:00:00Z")
