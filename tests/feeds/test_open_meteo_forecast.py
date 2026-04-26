"""Tests for nadir.feeds.open_meteo_forecast."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.feeds.errors import FeedParseError, FeedUnavailableError
from nadir.feeds.open_meteo_forecast import get_hourly_forecast

_FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "feeds" / "open_meteo"
_FIXTURE_DATE = "2026-04-26"
_URL = "https://api.open-meteo.com/v1/forecast"
_QUERY = (
    "latitude=39.8896&longitude=4.2658&"
    "hourly=temperature_2m%2Crelative_humidity_2m%2Ccloud_cover%2Cwind_speed_10m&"
    "timezone=UTC&start_date=2026-04-26&end_date=2026-04-27"
)


def _load_fixture(name: str) -> Any:
    path = _FIXTURE_DIR / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestGetHourlyForecastHappyPath:
    async def test_returns_points_filtered_to_requested_window(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?{_QUERY}",
            json=_load_fixture("forecast_mahon"),
        )
        forecast = await get_hourly_forecast(
            39.8896,
            4.2658,
            start=datetime(2026, 4, 26, 21, 30, tzinfo=UTC),
            end=datetime(2026, 4, 27, 0, 30, tzinfo=UTC),
        )
        assert len(forecast.points) == 3
        assert forecast.points[0].observed_at == datetime(2026, 4, 26, 22, 0, tzinfo=UTC)
        assert forecast.points[-1].observed_at == datetime(2026, 4, 27, 0, 0, tzinfo=UTC)


class TestGetHourlyForecastErrors:
    async def test_missing_hourly_object_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(url=f"{_URL}?{_QUERY}", json={"foo": "bar"})
        with pytest.raises(FeedParseError):
            await get_hourly_forecast(
                39.8896,
                4.2658,
                start=datetime(2026, 4, 26, 21, 30, tzinfo=UTC),
                end=datetime(2026, 4, 27, 0, 30, tzinfo=UTC),
            )

    async def test_network_error_raises_feed_unavailable(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_exception(httpx.ConnectError("boom"), url=f"{_URL}?{_QUERY}")
        with pytest.raises(FeedUnavailableError):
            await get_hourly_forecast(
                39.8896,
                4.2658,
                start=datetime(2026, 4, 26, 21, 30, tzinfo=UTC),
                end=datetime(2026, 4, 27, 0, 30, tzinfo=UTC),
            )


class TestGetHourlyForecastCaching:
    async def test_second_call_with_same_window_is_cache_hit(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?{_QUERY}",
            json=_load_fixture("forecast_mahon"),
        )
        first = await get_hourly_forecast(
            39.8896,
            4.2658,
            start=datetime(2026, 4, 26, 21, 30, tzinfo=UTC),
            end=datetime(2026, 4, 27, 0, 30, tzinfo=UTC),
        )
        second = await get_hourly_forecast(
            39.8896,
            4.2658,
            start=datetime(2026, 4, 26, 21, 30, tzinfo=UTC),
            end=datetime(2026, 4, 27, 0, 30, tzinfo=UTC),
        )
        assert first == second
