"""Tests for nadir.feeds.places.resolve_place (composer)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.core.schemas import Location
from nadir.feeds.errors import FeedParseError, FeedRateLimitedError
from nadir.feeds.places import resolve_place

_FIXTURE_DATE = "2026-04-26"
_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_OPEN_METEO_URL = "https://api.open-meteo.com/v1/elevation"


def _load(group: str, name: str) -> Any:
    path = (
        Path(__file__).parent.parent
        / "fixtures" / "feeds" / group / f"{name}_{_FIXTURE_DATE}.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))


class TestResolvePlaceHappyPath:
    async def test_combines_geocode_and_elevation(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load("nominatim", "mahon"),
        )
        # Real lat/lon from the fixture; the composer reuses them in the
        # second call. Use the fixture itself to discover the expected lat/lon.
        nominatim_payload = _load("nominatim", "mahon")
        lat = float(nominatim_payload[0]["lat"])
        lon = float(nominatim_payload[0]["lon"])
        httpx_mock.add_response(
            url=f"{_OPEN_METEO_URL}?latitude={lat}&longitude={lon}",
            json=_load("open_meteo", "elevation_mahon"),
        )
        loc = await resolve_place("Mahón")
        assert isinstance(loc, Location)
        assert loc.latitude == pytest.approx(lat)
        assert loc.longitude == pytest.approx(lon)
        assert loc.elevation_m > 0.0


class TestResolvePlaceFallbacks:
    async def test_open_meteo_failure_falls_back_to_zero_elevation(
        self, httpx_mock: HTTPXMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load("nominatim", "mahon"),
        )
        nominatim_payload = _load("nominatim", "mahon")
        lat = float(nominatim_payload[0]["lat"])
        lon = float(nominatim_payload[0]["lon"])
        httpx_mock.add_exception(
            httpx.ConnectError("boom"),
            url=f"{_OPEN_METEO_URL}?latitude={lat}&longitude={lon}",
        )
        with caplog.at_level(logging.WARNING, logger="nadir.feeds.places"):
            loc = await resolve_place("Mahón")
        assert loc.elevation_m == 0.0
        assert any("elevation" in rec.message for rec in caplog.records)
        assert loc.name not in caplog.text
        assert f"{lat:.4f}" not in caplog.text
        assert f"{lon:.4f}" not in caplog.text

    async def test_nominatim_failure_propagates(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=ZZZ&format=json&limit=1",
            json=[],
        )
        with pytest.raises(FeedParseError):
            await resolve_place("ZZZ")

    async def test_nominatim_rate_limit_propagates(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            status_code=429,
        )
        with pytest.raises(FeedRateLimitedError):
            await resolve_place("Mahón")


class TestResolvePlaceCaching:
    async def test_second_call_with_same_query_is_cache_hit(
        self, httpx_mock: HTTPXMock
    ) -> None:
        """The composer is itself @ttl_cached: a second call returns the same
        Location without hitting either upstream."""
        nominatim_payload = _load("nominatim", "mahon")
        lat = float(nominatim_payload[0]["lat"])
        lon = float(nominatim_payload[0]["lon"])
        # Only one mock per upstream — if the composer cache works, the
        # second call uses neither and httpx_mock teardown stays happy.
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=nominatim_payload,
        )
        httpx_mock.add_response(
            url=f"{_OPEN_METEO_URL}?latitude={lat}&longitude={lon}",
            json=_load("open_meteo", "elevation_mahon"),
        )
        first = await resolve_place("Mahón")
        second = await resolve_place("Mahón")
        assert first is second
