"""Tests for nadir.feeds.noaa_swpc.

Uses the JSON fixtures captured by ``scripts/refresh_fixtures.py`` for the
happy-path assertions; synthetic payloads cover parse and transport failures.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.core.solar.schemas import SolarStatus
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)
from nadir.feeds.noaa_swpc import fetch_solar_status

_FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "feeds" / "noaa_swpc"
_FIXTURE_DATE = "2026-04-24"

_URL_SOLAR_REGIONS = "https://services.swpc.noaa.gov/json/solar_regions.json"
_URL_XRAYS = "https://services.swpc.noaa.gov/json/goes/primary/xrays-6-hour.json"
_URL_KP = "https://services.swpc.noaa.gov/json/planetary_k_index_1m.json"


def _load_fixture(name: str) -> Any:
    path = _FIXTURE_DIR / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _mock_all_endpoints(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url=_URL_SOLAR_REGIONS, json=_load_fixture("solar_regions"))
    httpx_mock.add_response(url=_URL_XRAYS, json=_load_fixture("goes_xrays"))
    httpx_mock.add_response(url=_URL_KP, json=_load_fixture("planetary_k_index"))


# --- happy path --------------------------------------------------------------


class TestFetchSolarStatusHappyPath:
    async def test_returns_solar_status(self, httpx_mock: HTTPXMock) -> None:
        _mock_all_endpoints(httpx_mock)
        status = await fetch_solar_status()
        assert isinstance(status, SolarStatus)

    async def test_active_regions_all_share_latest_observed_date(
        self, httpx_mock: HTTPXMock
    ) -> None:
        """The 248-row payload spans multiple days; the feed filters to one."""
        _mock_all_endpoints(httpx_mock)
        status = await fetch_solar_status()
        assert len(status.active_regions) > 0
        dates = {r.observed_date for r in status.active_regions}
        assert len(dates) == 1

    async def test_captures_known_region_from_fixture(
        self, httpx_mock: HTTPXMock
    ) -> None:
        """AR 4419 appears in the 2026-04-24 snapshot."""
        _mock_all_endpoints(httpx_mock)
        status = await fetch_solar_status()
        region_numbers = {r.number for r in status.active_regions}
        assert 4419 in region_numbers

    async def test_xray_flux_is_classified(self, httpx_mock: HTTPXMock) -> None:
        _mock_all_endpoints(httpx_mock)
        status = await fetch_solar_status()
        assert status.latest_xray_flux.class_label[0] in {"A", "B", "C", "M", "X"}
        assert status.latest_xray_flux.flux_watts_per_m2 > 0

    async def test_peak_flux_is_ge_latest_flux(self, httpx_mock: HTTPXMock) -> None:
        """By construction, peak-over-6h cannot be below the latest sample."""
        _mock_all_endpoints(httpx_mock)
        status = await fetch_solar_status()
        assert (
            status.peak_xray_flux_6h.flux_watts_per_m2
            >= status.latest_xray_flux.flux_watts_per_m2
        )

    async def test_kp_index_in_valid_range(self, httpx_mock: HTTPXMock) -> None:
        _mock_all_endpoints(httpx_mock)
        status = await fetch_solar_status()
        assert 0 <= status.latest_kp.index <= 9
        assert 0 <= status.latest_kp.value <= 9


# --- parse errors ------------------------------------------------------------


class TestFetchSolarStatusParseErrors:
    async def test_non_array_solar_regions_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(url=_URL_SOLAR_REGIONS, json={"error": "down"})
        httpx_mock.add_response(url=_URL_XRAYS, json=_load_fixture("goes_xrays"))
        httpx_mock.add_response(url=_URL_KP, json=_load_fixture("planetary_k_index"))
        with pytest.raises(FeedParseError):
            await fetch_solar_status()

    async def test_missing_field_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        """A region without the expected keys cannot be built into ActiveRegion."""
        broken = [
            {"observed_date": "2026-04-24", "region": 9999}
        ]  # missing lots of required fields
        httpx_mock.add_response(url=_URL_SOLAR_REGIONS, json=broken)
        httpx_mock.add_response(url=_URL_XRAYS, json=_load_fixture("goes_xrays"))
        httpx_mock.add_response(url=_URL_KP, json=_load_fixture("planetary_k_index"))
        with pytest.raises(FeedParseError):
            await fetch_solar_status()

    async def test_xrays_without_long_channel_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        short_only = [
            {
                "time_tag": "2026-04-24T14:46:00Z",
                "satellite": 18,
                "flux": 1.0e-7,
                "energy": "0.05-0.4nm",
            }
        ]
        httpx_mock.add_response(url=_URL_SOLAR_REGIONS, json=_load_fixture("solar_regions"))
        httpx_mock.add_response(url=_URL_XRAYS, json=short_only)
        httpx_mock.add_response(url=_URL_KP, json=_load_fixture("planetary_k_index"))
        with pytest.raises(FeedParseError):
            await fetch_solar_status()

    async def test_latest_region_with_null_numeric_field_degrades_gracefully(
        self, httpx_mock: HTTPXMock
    ) -> None:
        """A single malformed latest-day region should not block the snapshot."""
        regions = _load_fixture("solar_regions")
        latest_date = max(item["observed_date"] for item in regions)
        broken = [
            dict(item, number_spots=None)
            if item["observed_date"] == latest_date
            else item
            for item in regions
        ]
        httpx_mock.add_response(url=_URL_SOLAR_REGIONS, json=broken)
        httpx_mock.add_response(url=_URL_XRAYS, json=_load_fixture("goes_xrays"))
        httpx_mock.add_response(url=_URL_KP, json=_load_fixture("planetary_k_index"))

        status = await fetch_solar_status()

        assert isinstance(status, SolarStatus)
        assert status.active_regions == []
        assert status.warnings
        assert "solar_regions" in status.warnings[0]


# --- transport errors --------------------------------------------------------


class TestFetchSolarStatusTransportErrors:
    async def test_network_error_becomes_feed_unavailable(
        self, httpx_mock: HTTPXMock
    ) -> None:
        # All three GETs are issued concurrently before the first failure
        # reaches the feed's except clause, so each URL needs its own mock.
        for url in (_URL_SOLAR_REGIONS, _URL_XRAYS, _URL_KP):
            httpx_mock.add_exception(httpx.ConnectError("boom"), url=url)
        with pytest.raises(FeedUnavailableError):
            await fetch_solar_status()

    async def test_5xx_becomes_feed_unavailable(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(url=_URL_SOLAR_REGIONS, status_code=503)
        httpx_mock.add_response(url=_URL_XRAYS, status_code=503)
        httpx_mock.add_response(url=_URL_KP, status_code=503)
        with pytest.raises(FeedUnavailableError):
            await fetch_solar_status()

    async def test_429_becomes_feed_rate_limited(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(url=_URL_SOLAR_REGIONS, status_code=429)
        httpx_mock.add_response(url=_URL_XRAYS, status_code=429)
        httpx_mock.add_response(url=_URL_KP, status_code=429)
        with pytest.raises(FeedRateLimitedError):
            await fetch_solar_status()


# --- caching -----------------------------------------------------------------


class TestFetchSolarStatusCaching:
    async def test_second_call_within_ttl_is_cache_hit(
        self, httpx_mock: HTTPXMock
    ) -> None:
        """Only the first call performs HTTP; pytest-httpx verifies by default
        that all registered responses are consumed, so this test registers
        exactly 3 — enough for one invocation but not two."""
        _mock_all_endpoints(httpx_mock)
        first = await fetch_solar_status()
        second = await fetch_solar_status()
        assert first is second  # cache returns the exact same object

    async def test_cache_miss_after_clear(self, httpx_mock: HTTPXMock) -> None:
        from nadir.feeds.cache import clear_all_caches

        _mock_all_endpoints(httpx_mock)  # first call: 3 responses
        _mock_all_endpoints(httpx_mock)  # second call after clear: 3 more
        first = await fetch_solar_status()
        clear_all_caches()
        second = await fetch_solar_status()
        # Different object identity proves the cache was cleared; httpx_mock's
        # default teardown assertion confirms both mock batches were consumed,
        # which is the actual behavioural check we care about here.
        assert first is not second
        assert second.active_regions == first.active_regions
