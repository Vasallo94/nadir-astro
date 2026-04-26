"""Refresh JSON fixtures used by the feeds test suite.

Calls the live upstream endpoints once and writes the raw JSON payloads to
``tests/fixtures/feeds/<feed>/<name>_<date>.json``, where ``<date>`` is
today's UTC date.

Endpoints captured:
- NOAA SWPC: solar regions, GOES X-ray flux, planetary K-index
- Nominatim: geocoding for Mahón (used as canonical place fixture)
- Open-Meteo: elevation for Mahón

Usage::

    uv run python scripts/refresh_fixtures.py

Fails atomically per group: if any endpoint in a group errors, that group's
fixtures are not written. Other groups proceed independently.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, date, datetime
from importlib.metadata import version
from pathlib import Path
from typing import NamedTuple

import httpx

_TIMEOUT_SECONDS = 10.0
_FIXTURES_ROOT = (
    Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "feeds"
)

_NOAA_BASE = "https://services.swpc.noaa.gov"
_NOAA_DIR = _FIXTURES_ROOT / "noaa_swpc"
_NOMINATIM_DIR = _FIXTURES_ROOT / "nominatim"
_OPEN_METEO_DIR = _FIXTURES_ROOT / "open_meteo"

try:
    _PKG_VERSION = version("nadir-astro")
except Exception:  # pragma: no cover - source checkout without metadata
    _PKG_VERSION = "0.0.0"

_NOMINATIM_USER_AGENT = (
    f"nadir-astro/{_PKG_VERSION} (+https://github.com/nadir-astro)"
)


class _Endpoint(NamedTuple):
    name: str
    url: str
    headers: dict[str, str] | None = None


_NOAA_ENDPOINTS: tuple[_Endpoint, ...] = (
    _Endpoint("solar_regions", f"{_NOAA_BASE}/json/solar_regions.json"),
    _Endpoint("goes_xrays", f"{_NOAA_BASE}/json/goes/primary/xrays-6-hour.json"),
    _Endpoint("planetary_k_index", f"{_NOAA_BASE}/json/planetary_k_index_1m.json"),
)

_NOMINATIM_ENDPOINTS: tuple[_Endpoint, ...] = (
    _Endpoint(
        "mahon",
        "https://nominatim.openstreetmap.org/search?q=Mahón&format=json&limit=1",
        headers={"User-Agent": _NOMINATIM_USER_AGENT},
    ),
)

_OPEN_METEO_ENDPOINTS: tuple[_Endpoint, ...] = (
    _Endpoint(
        "elevation_mahon",
        "https://api.open-meteo.com/v1/elevation?latitude=39.8896&longitude=4.2658",
    ),
)


async def _fetch(
    client: httpx.AsyncClient, endpoint: _Endpoint
) -> tuple[_Endpoint, object]:
    response = await client.get(endpoint.url, headers=endpoint.headers or {})
    response.raise_for_status()
    return endpoint, response.json()


async def _fetch_group(
    endpoints: tuple[_Endpoint, ...],
) -> list[tuple[_Endpoint, object]]:
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        results: list[tuple[_Endpoint, object]] = await asyncio.gather(
            *(_fetch(client, endpoint) for endpoint in endpoints)
        )
        return results


def _write(
    out_dir: Path, endpoint: _Endpoint, payload: object, snapshot_date: date
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{endpoint.name}_{snapshot_date.isoformat()}.json"
    path = out_dir / filename
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def _run_group(
    label: str,
    endpoints: tuple[_Endpoint, ...],
    out_dir: Path,
    snapshot_date: date,
) -> int:
    print(f"Fetching {label} fixtures for {snapshot_date.isoformat()} (UTC)...")
    try:
        results = asyncio.run(_fetch_group(endpoints))
    except httpx.HTTPError as exc:
        print(f"  [error] {label} request failed: {exc}", file=sys.stderr)
        print(
            f"  No {label} fixtures were written. Re-run when the upstream is healthy.",
            file=sys.stderr,
        )
        return 1

    cwd = Path.cwd()
    for endpoint, payload in results:
        path = _write(out_dir, endpoint, payload, snapshot_date)
        size_kb = path.stat().st_size / 1024
        try:
            rel = path.relative_to(cwd)
        except ValueError:
            rel = path
        print(f"  [ok] {endpoint.name:<24s} -> {rel} ({size_kb:.1f} KB)")
    return 0


def main() -> int:
    snapshot_date = datetime.now(UTC).date()
    rc = 0
    rc |= _run_group("NOAA SWPC", _NOAA_ENDPOINTS, _NOAA_DIR, snapshot_date)
    rc |= _run_group("Nominatim", _NOMINATIM_ENDPOINTS, _NOMINATIM_DIR, snapshot_date)
    rc |= _run_group(
        "Open-Meteo", _OPEN_METEO_ENDPOINTS, _OPEN_METEO_DIR, snapshot_date
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
