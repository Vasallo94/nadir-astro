# CLAUDE.md

Full conventions in [AGENTS.md](./AGENTS.md). Quick reference below.

## Commands

```bash
uv sync --extra dev                          # install
uv run pytest                                # tests
uv run ruff check .                          # lint
uv run mypy src tests                        # type-check (strict)
uv run nadir --help                          # CLI
uv run nadir-mcp                             # MCP server
uv run python scripts/refresh_fixtures.py    # recapture NOAA SWPC fixtures
```

## Sprint 0 — DONE

- [x] `nadir.core.imaging.compute_image_scale` (arcsec/px)
- [x] `nadir.core.imaging.compute_fov` (degrees)
- [x] `nadir.core.imaging.check_sampling` (under / well / over)
- [x] Exposed via CLI as `nadir sampling` and `nadir fov`
- [x] Exposed via MCP server
- [x] Tested with Enrique's real setup (HelioStar 100Ha + ASI432MM + 5x Barlow)

## Sprint 1 — DONE (NOAA SWPC solar activity)

Per [ADR-0001](./docs/adr/0001-feeds-layer-contract.md).

- [x] `nadir.core.solar.schemas`: `SolarStatus`, `ActiveRegion`, `XrayFlux`, `KpIndex`
- [x] `nadir.core.solar.flares.classify_flux` (A/B/C/M/X from W/m^2)
- [x] `nadir.feeds` infra: `Feed` protocol, `ttl_cached` decorator, typed errors
- [x] `nadir.feeds.noaa_swpc.fetch_solar_status` (async, 5-min TTL cache)
- [x] Fixtures checked into `tests/fixtures/feeds/noaa_swpc/`
- [x] `scripts/refresh_fixtures.py` to re-capture
- [x] Tests: happy path, parse errors, transport errors, caching (70 passing)
- [x] CLI `nadir sun`
- [x] MCP tool `sun_now`

## Next — Sprint 2 (framing)

- `nadir.core.ephemeris` — astropy / astroplan wrappers: altitude, airmass, solar time.
- `nadir.core.framing` — given Target + Equipment + Location + time, compute FOV drawn over the target.
- MCP tool `frame(target, equipment, when)` → description + optional SVG.

## Sibling project

This repo intentionally mirrors the layout and conventions of [Solvay](https://github.com/enriquevasallo/Solvay).
