"""Tests for nadir.feeds.nominatim."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.core.schemas import Location
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)
from nadir.feeds.nominatim import _USER_AGENT, geocode

_FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "feeds" / "nominatim"
_FIXTURE_DATE = "2026-04-26"
_BASE_URL = "https://nominatim.openstreetmap.org/search"


def _load_fixture(name: str) -> Any:
    path = _FIXTURE_DIR / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestGeocodeHappyPath:
    async def test_returns_location_for_known_query(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load_fixture("mahon"),
        )
        loc = await geocode("Mahón")
        assert isinstance(loc, Location)
        assert loc.latitude == pytest.approx(39.8896, abs=0.05)
        assert loc.longitude == pytest.approx(4.2658, abs=0.05)
        assert loc.elevation_m == 0.0  # nominatim never provides elevation
        assert "Mahón" in loc.name or "Maó" in loc.name

    async def test_sends_user_agent_header(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load_fixture("mahon"),
        )
        await geocode("Mahón")
        recorded = httpx_mock.get_requests()
        assert recorded[0].headers["User-Agent"] == _USER_AGENT


class TestGeocodeErrors:
    async def test_empty_array_raises_feed_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=ZZZNotARealPlaceZZZ&format=json&limit=1",
            json=[],
        )
        with pytest.raises(FeedParseError, match="no result"):
            await geocode("ZZZNotARealPlaceZZZ")

    async def test_missing_lat_raises_feed_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=[{"display_name": "Mahón", "lon": "4.2658"}],  # missing lat
        )
        with pytest.raises(FeedParseError):
            await geocode("Mahón")

    async def test_429_raises_feed_rate_limited(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            status_code=429,
        )
        with pytest.raises(FeedRateLimitedError):
            await geocode("Mahón")

    async def test_5xx_raises_feed_unavailable(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            status_code=503,
        )
        with pytest.raises(FeedUnavailableError):
            await geocode("Mahón")

    async def test_network_error_raises_feed_unavailable(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_exception(
            httpx.ConnectError("boom"),
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
        )
        with pytest.raises(FeedUnavailableError):
            await geocode("Mahón")


class TestGeocodeCaching:
    async def test_second_call_with_same_query_is_cache_hit(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load_fixture("mahon"),
        )
        first = await geocode("Mahón")
        second = await geocode("Mahón")
        assert first is second


@pytest.mark.parametrize("name", [None, " ", 123])
async def test_invalid_place_name(httpx_mock: HTTPXMock, name: object) -> None:
    httpx_mock.add_response(json=[{"display_name": name, "lat": "41", "lon": "0"}])
    with pytest.raises(FeedParseError):
        await geocode("Test")
