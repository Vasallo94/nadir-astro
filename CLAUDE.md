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

## Sprint 2 — DONE (target framing + ephemeris)

Per [ADR-0002](./docs/adr/0002-target-abstraction-and-ephemeris-boundary.md)
and the [spec](./docs/superpowers/specs/2026-04-25-sprint-2-framing-design.md).

- [x] `nadir.core.ephemeris`: `TargetPosition`, `compute_target_position` (Sun-only, dispatcher ready for Moon / planets / DSOs)
- [x] `_kasten_young_airmass` (Kasten & Young 1989) honest below 30° altitude
- [x] `nadir.core.framing`: `FrameDescription`, `compose_frame`, `render_svg` (hand-rolled SVG, byte-stable snapshot tests, XML-escapes user names)
- [x] `nadir.core.targets.catalog.resolve_target` (v0 solar; lunar / planetary / DSO raise `NotImplementedError` with Sprint pointers)
- [x] `nadir.feeds.nominatim.geocode` + `nadir.feeds.open_meteo.get_elevation`
- [x] `nadir.feeds.places.resolve_place` (composer with graceful elevation fallback)
- [x] CLI: `nadir frame`, `nadir resolve`
- [x] MCP tools: `frame`, `resolve_place`
- [x] Fixtures + SVG snapshots; 161 total tests passing, ruff clean, mypy --strict clean
- [x] astropy with `iers.conf.auto_download = False` (offline core)
- [x] Smoke verified end-to-end: `nadir frame --place Mahón --when 2026-08-12T17:00:00 --focal 800 --barlow 5.0 ...` produces correct ephemeris (alt 18.54°, airmass 3.12), 12.4' × 8.5' FOV, Sun does not fit, SVG written

## Sprint 2.5 — Foundation landed alongside Sprint 2

Per [ADR-0003](./docs/adr/0003-nadir-mcp-capability-server.md): Nadir is an MCP **capability server**, not an embedded agent.

- [x] `nadir.planner`: scoring + ranking + session plan construction (separate layer)
- [x] MCP resources (`nadir://docs/capabilities`, playbook, schema examples)
- [x] MCP prompts (`plan_night_session`)
- [x] MCP planner tools: `night_overview`, `rank_targets`, `build_session_plan`
- [x] `nadir.feeds.open_meteo_forecast` for weather + seeing input

## Next

- Lunar + planetary targets in `compute_target_position` and `render_svg` (the `NotImplementedError` branches; uses `astropy.coordinates.get_body`, all offline)
- Equipment presets (`~/.nadir/equipment.toml`) for CLI ergonomics
- Pre-commit hooks + GitHub Actions CI
- Deep-sky catalog + name resolution (Sprint 3 territory per ADR-0003)

## Sibling project

This repo intentionally mirrors the layout and conventions of [Solvay](https://github.com/enriquevasallo/Solvay).
