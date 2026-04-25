"""Refresh NOAA SWPC JSON fixtures used by the feeds test suite.

Calls the live NOAA Space Weather Prediction Center endpoints once and writes
the raw JSON payloads to ``tests/fixtures/feeds/noaa_swpc/<name>_<date>.json``,
where ``<date>`` is today's UTC date.

Usage::

    uv run python scripts/refresh_fixtures.py

Idempotent: re-running on the same UTC day overwrites the existing fixtures.
Fails atomically — if any endpoint errors out, no fixtures are written, so the
test suite only ever sees snapshots that reflect a fully healthy NOAA response.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import NamedTuple

import httpx

_BASE_URL = "https://services.swpc.noaa.gov"
_TIMEOUT_SECONDS = 10.0
_FIXTURES_DIR = (
    Path(__file__).resolve().parent.parent
    / "tests" / "fixtures" / "feeds" / "noaa_swpc"
)


class _Endpoint(NamedTuple):
    name: str
    path: str


_ENDPOINTS: tuple[_Endpoint, ...] = (
    _Endpoint("solar_regions", "/json/solar_regions.json"),
    _Endpoint("goes_xrays", "/json/goes/primary/xrays-6-hour.json"),
    _Endpoint("planetary_k_index", "/json/planetary_k_index_1m.json"),
)


async def _fetch(
    client: httpx.AsyncClient, endpoint: _Endpoint
) -> tuple[_Endpoint, object]:
    response = await client.get(endpoint.path)
    response.raise_for_status()
    return endpoint, response.json()


async def _fetch_all() -> list[tuple[_Endpoint, object]]:
    async with httpx.AsyncClient(
        base_url=_BASE_URL, timeout=_TIMEOUT_SECONDS
    ) as client:
        results: list[tuple[_Endpoint, object]] = await asyncio.gather(
            *(_fetch(client, endpoint) for endpoint in _ENDPOINTS)
        )
        return results


def _write_fixture(
    endpoint: _Endpoint, payload: object, snapshot_date: date
) -> Path:
    _FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{endpoint.name}_{snapshot_date.isoformat()}.json"
    path = _FIXTURES_DIR / filename
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def main() -> int:
    snapshot_date = datetime.now(UTC).date()
    print(f"Fetching NOAA SWPC fixtures for {snapshot_date.isoformat()} (UTC)...")

    try:
        results = asyncio.run(_fetch_all())
    except httpx.HTTPError as exc:
        print(f"[error] NOAA SWPC request failed: {exc}", file=sys.stderr)
        print(
            "No fixtures were written. Re-run when NOAA is healthy.",
            file=sys.stderr,
        )
        return 1

    cwd = Path.cwd()
    for endpoint, payload in results:
        path = _write_fixture(endpoint, payload, snapshot_date)
        size_kb = path.stat().st_size / 1024
        try:
            rel = path.relative_to(cwd)
        except ValueError:
            rel = path
        print(f"  [ok] {endpoint.name:<20s} -> {rel} ({size_kb:.1f} KB)")

    try:
        rel_dir = _FIXTURES_DIR.relative_to(cwd)
    except ValueError:
        rel_dir = _FIXTURES_DIR
    print(f"Wrote {len(results)} fixtures to {rel_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
