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

## Sprint 3 — DONE (deep-sky + OpenNGC + scoring derivado)

Per [ADR-0004](./docs/adr/0004-opennc-and-derived-scoring.md)
and the [spec](./docs/superpowers/specs/2026-05-02-sprint-3-dso-design.md).

- [x] `nadir.data` package: OpenNGC (~14k entries, CC-BY-SA-4.0), `aliases.toml` (~30 folk names), `featured.toml` (~50 IDs/season). Refresh script in `scripts/refresh_opennc.py`.
- [x] `Target` refactored to discriminated union: `SolarTarget | LunarTarget | PlanetaryTarget | DeepSkyTarget` (BREAKING). All four `frozen=True, extra="forbid"`.
- [x] `TargetGroup` schema for folk-name multi-object groups (Leo Triplet, Markarian's Chain). Centroid + bounding-box.
- [x] `compute_target_position` now dispatches via exhaustive `match` to solar / DSO; lunar/planetary still raise `NotImplementedError` pointing to Sprint 4.
- [x] `compute_group_position` returns `GroupPosition` with member positions + centroid + bounding box.
- [x] `nadir.core.scoring`: `surface_brightness`, `derive_moonlight_sensitivity`, `derive_min_aperture_visual_mm`, `derive_best_modes`, `derive_metrics(target) → DerivedTargetMetrics`. Krisciunas-inspired moon brightness.
- [x] Planner rewritten over OpenNGC: `_CATALOG` and `CatalogTarget` removed; `RankedTarget.target: DeepSkyTarget` + `derived_metrics: DerivedTargetMetrics`. Showpiece mode iterates `featured.toml` per season.
- [x] SVG renderer: DSO single (oriented ellipse + subtype palette) and group (members + dashed bbox + FOV-fit banner).
- [x] MCP tools: `frame` (now constrained to single + actionable error for groups), `frame_group`, `target_observability`, `resolve_target` (public).
- [x] MCP resources: `nadir://catalog/featured-targets/{season}`, `nadir://catalog/aliases`.
- [x] CLI: `frame` extended for DSO, new `frame-group`, new `target` (observability), `resolve` (targets), renamed `resolve` → `place` (BREAKING).
- [x] 393 tests passing + 1 skipped, 13.67s. ruff + mypy --strict clean.
- [x] astropy `iers.conf.auto_max_age = None` to tolerate stale predictive table when offline.

## Sprint 4 — DONE (user profile + shorthand resolution)

Per [ADR-0005](./docs/adr/0005-profile-layer-and-user-state.md)
and the [spec](./docs/superpowers/specs/2026-05-11-sprint-4-user-profile-design.md).

- [x] New `nadir.profile` package: `schemas.py` (6 Pydantic models with
      `frozen=True, extra="forbid"`), `store.py` (paths via `platformdirs`,
      atomic write + `.bak`, schema_version guard, slugify), `resolve.py`
      (`resolve_observation_context` + `resolve_location_only` with full
      precedence + structured error taxonomy).
- [x] File layout `${user_config_dir("nadir")}/{profile,locations,
      telescopes,cameras,eyepieces,setups}.toml` with file-level
      `schema_version` (currently 1).
- [x] **BREAKING:** `equipment` dict parameter removed from
      `nadir_compose_frame`, `nadir_compose_frame_group`,
      `nadir_get_night_overview`, `nadir_rank_targets`,
      `nadir_build_session_plan`, `nadir_target_observability`. All accept
      `location: dict|str|None` and `setup|components` shorthand.
- [x] 15 new MCP tools: 5 `nadir_save_*`, 5 `nadir_remove_*`, 3
      `nadir_set_default_*`, `nadir_register_missing`,
      `nadir_describe_profile_entry`.
- [x] 7 new MCP resources: 6 `nadir://user/*` + 1
      `nadir://docs/profile-usage` (assistant-facing guide with
      onboarding + opportunistic-capture patterns).
- [x] No new prompts; onboarding is proactive via the doc resource.
- [x] Two defaults split by mode: `default_imaging_setup`,
      `default_visual_setup`, plus `default_location`.
- [x] Test isolation via `NADIR_PROFILE_DIR` env override + autouse
      fixture; 508 tests pass + 1 skipped; mypy --strict + ruff clean.

## Next (Sprint 5 candidates)

- Lunar + planetary targets in `compute_target_position` and SVG renderer.
- Mount-derived calculations (exposure max no-guiding, FWHM ⊕ guiding RMS,
  alt-az field rotation) → promote `mounts.toml` to first-class entity.
- Filters as entity (`filters.toml`) with bandpass-aware scoring.
- `nadir_estimate_sky_brightness(lat, lon)` via Falchi 2016 atlas or VIIRS DNB.
- `nadir_import_sky_brightness_survey(...)` for ingesting user SQM CSVs.
- `nadir_rename_<entity>(old_slug, new_slug)` with reference propagation.
- Pre-commit hooks + GitHub Actions CI.

## Sibling project

This repo intentionally mirrors the layout and conventions of [Solvay](https://github.com/enriquevasallo/Solvay).
