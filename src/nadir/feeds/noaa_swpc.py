"""Feed for NOAA SWPC real-time solar activity.

Pulls three JSON endpoints in parallel, normalises them into a
:class:`~nadir.core.solar.schemas.SolarStatus` snapshot, and caches the
result for 5 minutes. The raw NOAA field names are translated here — core
schemas remain oblivious to NOAA's conventions.

Endpoints:

- ``/json/solar_regions.json`` — multi-day history of sunspot groups; we
  filter to the most recent reporting day.
- ``/json/goes/primary/xrays-6-hour.json`` — 6-hour X-ray flux time series
  with two energy channels; we use only the long channel (0.1-0.8 nm).
- ``/json/planetary_k_index_1m.json`` — 1-minute planetary K-index series;
  we take the most recent sample.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from typing import Any

import httpx

from nadir.core.solar.flares import classify_flux
from nadir.core.solar.schemas import (
    ActiveRegion,
    KpIndex,
    SolarStatus,
    XrayFlux,
)
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

_BASE_URL = "https://services.swpc.noaa.gov"
_TIMEOUT_SECONDS = 10.0
_CACHE_SECONDS = 300.0

_PATH_SOLAR_REGIONS = "/json/solar_regions.json"
_PATH_XRAYS = "/json/goes/primary/xrays-6-hour.json"
_PATH_KP = "/json/planetary_k_index_1m.json"

_XRAY_LONG_BAND = "0.1-0.8nm"
_ACTIVE_REGION_REQUIRED_FIELDS: tuple[str, ...] = (
    "region",
    "observed_date",
    "location",
    "latitude",
    "longitude",
    "area",
    "spot_class",
    "number_spots",
    "c_flare_probability",
    "m_flare_probability",
    "x_flare_probability",
)


@ttl_cached(seconds=_CACHE_SECONDS)
async def fetch_solar_status(
    *, client: httpx.AsyncClient | None = None,
) -> SolarStatus:
    """Fetch a point-in-time snapshot of solar activity from NOAA SWPC.

    Args:
        client: Optional injected httpx client (tests, connection reuse).
            When ``None``, a temporary client is created and closed.

    Returns:
        A fully populated :class:`SolarStatus`.

    Raises:
        FeedUnavailableError: Any transport failure or 5xx response.
        FeedRateLimitedError: A 429 response from NOAA SWPC.
        FeedParseError: NOAA returned data that does not fit the schema.
    """
    owned = client is None
    c = client or httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    try:
        try:
            regions_raw, xrays_raw, kp_raw = await asyncio.gather(
                _get_json(c, _PATH_SOLAR_REGIONS),
                _get_json(c, _PATH_XRAYS),
                _get_json(c, _PATH_KP),
            )
        except FeedRateLimitedError:
            raise
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(f"NOAA SWPC unreachable: {exc}") from exc
    finally:
        if owned:
            await c.aclose()

    try:
        active_regions, warnings = _parse_active_regions(regions_raw)
        latest_flux, peak_flux = _parse_xrays(xrays_raw)
        latest_kp = _parse_kp(kp_raw)
    except (KeyError, AttributeError, ValueError, TypeError) as exc:
        raise FeedParseError(f"NOAA SWPC payload malformed: {exc}") from exc

    return SolarStatus(
        captured_at=datetime.now(UTC),
        active_regions=active_regions,
        latest_xray_flux=latest_flux,
        peak_xray_flux_6h=peak_flux,
        latest_kp=latest_kp,
        warnings=warnings,
    )


async def _get_json(client: httpx.AsyncClient, path: str) -> Any:
    url = f"{_BASE_URL}{path}"
    response = await client.get(url)
    if response.status_code == 429:
        raise FeedRateLimitedError(f"NOAA SWPC rate-limited at {url}")
    response.raise_for_status()
    return response.json()


def _parse_active_regions(payload: Any) -> tuple[list[ActiveRegion], list[str]]:
    if not isinstance(payload, list):
        raise TypeError(
            f"solar_regions expected a JSON array, got {type(payload).__name__}"
        )
    if not payload:
        return [], []

    latest: date = max(
        date.fromisoformat(item["observed_date"]) for item in payload
    )
    active_regions: list[ActiveRegion] = []
    skipped_null_rows = 0
    for item in payload:
        if date.fromisoformat(item["observed_date"]) != latest:
            continue
        if any(item[field] is None for field in _ACTIVE_REGION_REQUIRED_FIELDS):
            skipped_null_rows += 1
            continue
        active_regions.append(
            ActiveRegion(
                number=int(item["region"]),
                observed_date=latest,
                location=str(item["location"]),
                latitude=int(item["latitude"]),
                longitude=int(item["longitude"]),
                area=int(item["area"]),
                spot_class=str(item["spot_class"]),
                magnetic_class=item.get("mag_class"),
                number_spots=int(item["number_spots"]),
                flare_probability_c=int(item["c_flare_probability"]),
                flare_probability_m=int(item["m_flare_probability"]),
                flare_probability_x=int(item["x_flare_probability"]),
            )
        )

    warnings: list[str] = []
    if skipped_null_rows:
        warnings.append(
            "solar_regions: skipped "
            f"{skipped_null_rows} latest-day row(s) with null required fields"
        )
    return active_regions, warnings


def _parse_xrays(payload: Any) -> tuple[XrayFlux, XrayFlux]:
    if not isinstance(payload, list):
        raise TypeError(
            f"xrays expected a JSON array, got {type(payload).__name__}"
        )
    long_channel = [
        s for s in payload if isinstance(s, dict) and s.get("energy") == _XRAY_LONG_BAND
    ]
    if not long_channel:
        raise ValueError(f"no samples with energy {_XRAY_LONG_BAND!r} in payload")

    positive = [s for s in long_channel if float(s["flux"]) > 0]
    if not positive:
        raise ValueError("no positive long-channel flux samples")

    latest_sample = max(positive, key=lambda s: _parse_time_tag(s["time_tag"]))
    peak_sample = max(positive, key=lambda s: float(s["flux"]))
    return _build_flux(latest_sample), _build_flux(peak_sample)


def _build_flux(sample: dict[str, Any]) -> XrayFlux:
    flux = float(sample["flux"])
    return XrayFlux(
        time_tag=_parse_time_tag(sample["time_tag"]),
        flux_watts_per_m2=flux,
        class_label=classify_flux(flux),
    )


def _parse_kp(payload: Any) -> KpIndex:
    if not isinstance(payload, list):
        raise TypeError(
            f"kp expected a JSON array, got {type(payload).__name__}"
        )
    if not payload:
        raise ValueError("empty planetary_k_index payload")

    latest = max(payload, key=lambda s: _parse_time_tag(s["time_tag"]))
    return KpIndex(
        time_tag=_parse_time_tag(latest["time_tag"]),
        value=float(latest["estimated_kp"]),
        value_label=str(latest["kp"]),
        index=int(latest["kp_index"]),
    )


def _parse_time_tag(raw: str) -> datetime:
    # xrays payload uses trailing 'Z'; kp payload has no timezone marker.
    # Normalise both to UTC-aware datetimes.
    s = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt
