"""Tests for nadir.feeds.open_meteo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)
from nadir.feeds.open_meteo import get_elevation

_FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "feeds" / "open_meteo"
_FIXTURE_DATE = "2026-04-26"
_URL = "https://api.open-meteo.com/v1/elevation"


def _load_fixture(name: str) -> Any:
    path = _FIXTURE_DIR / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestGetElevationHappyPath:
    async def test_returns_elevation_meters(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json=_load_fixture("elevation_mahon"),
        )
        elevation = await get_elevation(39.8896, 4.2658)
        assert isinstance(elevation, float)
        assert 0.0 < elevation < 200.0  # Mahón is coastal


class TestGetElevationErrors:
    async def test_missing_elevation_key_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json={"foo": "bar"},
        )
        with pytest.raises(FeedParseError):
            await get_elevation(39.8896, 4.2658)

    async def test_empty_elevation_array_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json={"elevation": []},
        )
        with pytest.raises(FeedParseError):
            await get_elevation(39.8896, 4.2658)

    async def test_5xx_raises_feed_unavailable(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            status_code=503,
        )
        with pytest.raises(FeedUnavailableError):
            await get_elevation(39.8896, 4.2658)

    async def test_429_raises_feed_rate_limited(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            status_code=429,
        )
        with pytest.raises(FeedRateLimitedError):
            await get_elevation(39.8896, 4.2658)

    async def test_network_error_raises_feed_unavailable(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_exception(
            httpx.ConnectError("boom"),
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
        )
        with pytest.raises(FeedUnavailableError):
            await get_elevation(39.8896, 4.2658)


class TestGetElevationCaching:
    async def test_second_call_with_same_coords_is_cache_hit(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json=_load_fixture("elevation_mahon"),
        )
        first = await get_elevation(39.8896, 4.2658)
        second = await get_elevation(39.8896, 4.2658)
        assert first == second


@pytest.mark.parametrize("bad", ["NaN", "inf", 10**400, True])
async def test_invalid_elevation(httpx_mock: HTTPXMock, bad: object) -> None:
    httpx_mock.add_response(json={"elevation": [bad]})
    with pytest.raises(FeedParseError):
        await get_elevation(40, 0)
