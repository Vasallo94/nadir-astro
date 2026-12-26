"""Async orchestration layer for the night-session planner."""

from __future__ import annotations

import asyncio

from nadir.core.schemas import Equipment, Location
from nadir.core.weather.schemas import ForecastWindow
from nadir.feeds.errors import FeedError
from nadir.feeds.open_meteo_forecast import get_hourly_forecast
from nadir.planner.overview import build_observation_grid, compute_night_overview
from nadir.planner.plan import build_session_plan as _build_session_plan
from nadir.planner.schemas import (
    NightOverview,
    RankedTargetsResponse,
    SessionPlan,
    SessionPreferences,
    SessionRequest,
    TimeWindow,
)
from nadir.planner.scoring import rank_targets as _rank_targets


async def get_night_overview(
    location: Location, window: TimeWindow, *, include_hourly: bool = False,
) -> NightOverview:
    """Fetch forecast data and summarize an observing window."""
    forecast_task = asyncio.create_task(_safe_get_forecast(location, window))
    grid = build_observation_grid(location, window)
    forecast = await forecast_task
    return compute_night_overview(location, window, grid, forecast, include_hourly=include_hourly)


async def get_ranked_targets(
    location: Location,
    window: TimeWindow,
    equipment: Equipment,
    preferences: SessionPreferences,
) -> RankedTargetsResponse:
    """Return ranked curated targets for a given observing setup and window."""
    forecast_task = asyncio.create_task(_safe_get_forecast(location, window))
    grid = build_observation_grid(location, window)
    forecast = await forecast_task
    overview = compute_night_overview(location, window, grid, forecast)
    return _rank_targets(location, window, equipment, preferences, overview, grid)


async def build_session_plan(request: SessionRequest) -> SessionPlan:
    """Build a structured night-session plan from one canonical request."""
    ranked = await get_ranked_targets(
        request.location,
        request.window,
        request.equipment,
        request.preferences,
    )
    return _build_session_plan(
        ranked.targets,
        ranked.overview,
        request.equipment,
        request.preferences,
        excluded_unobservable=ranked.excluded_unobservable,
    )


async def _safe_get_forecast(
    location: Location, window: TimeWindow
) -> ForecastWindow | None:
    try:
        return await get_hourly_forecast(
            location.latitude,
            location.longitude,
            start=window.start,
            end=window.end,
        )
    except FeedError:
        return None
