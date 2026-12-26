"""Exercise failures through the public tool interface with no live services."""

from pathlib import Path

import httpx
import pytest
from fastmcp import Client
from pytest_httpx import HTTPXMock

from nadir.mcp.server import mcp


@pytest.fixture(autouse=True)
def isolate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))


@pytest.mark.parametrize("failure", ["empty", "rate", "transport", "json"])
async def test_lookup_recovery(failure: str, httpx_mock: HTTPXMock) -> None:
    secret = "PRIVATE-TEST-SITE"
    if failure == "empty":
        httpx_mock.add_response(json=[])
        expected = "PLACE_NOT_FOUND"
    elif failure == "rate":
        httpx_mock.add_response(status_code=429)
        expected = "FEED_RATE_LIMITED"
    elif failure == "transport":
        httpx_mock.add_exception(httpx.ConnectError(secret))
        expected = "FEED_UNAVAILABLE"
    else:
        httpx_mock.add_response(text=secret)
        expected = "FEED_INVALID_DATA"
    async with Client(mcp) as client:
        response = await client.call_tool(
            "nadir_resolve_place", {"query": secret}, raise_on_error=False
        )
        message = str(response.content)
        assert secret not in message
        assert expected in message
        assert "latitude" in message and "longitude" in message


async def test_bad_weather_json_preserves_astronomy(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(text="<html>temporary outage</html>")
    async with Client(mcp) as client:
        response = await client.call_tool("nadir_get_night_overview", {
            "location": {"name": "Test", "latitude": 40, "longitude": 0},
            "start": "2026-11-30T00:00Z", "end": "2026-11-30T02:00Z",
        })
        data = response.structured_content
        assert data is not None
        assert data["dark_minutes"] == 120
        assert data["weather_summary"]["quality"] == "unknown"


async def test_inline_site_error_omits_coordinates_and_suggests_fix() -> None:
    async with Client(mcp) as client:
        result = await client.call_tool("nadir_get_night_overview", {
            "location": {"latitude": 141.123456, "longitude": 1.234567},
            "start": "2026-11-30T00:00Z", "end": "2026-11-30T02:00Z",
        }, raise_on_error=False)
        message = str(result.content)
        assert "41.123456" not in message and "1.234567" not in message
        assert "latitude" in message and "INVALID_LOCATION" in message


async def test_register_missing_location_has_same_recovery(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(json=[])
    async with Client(mcp) as client:
        result = await client.call_tool("nadir_register_missing", {
            "kind": "location", "hint": "PRIVATE-TEST-SITE",
        }, raise_on_error=False)
        assert "PRIVATE-TEST-SITE" not in str(result.content)
        assert "PLACE_NOT_FOUND" in str(result.content)
