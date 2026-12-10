# Changelog

All notable changes to this project will be documented in this file.

The format is intentionally simple for now: add concise entries per meaningful
work block, then tighten process and release tags as the project matures.

## Unreleased

### Added

- Planning-grade local solar-eclipse circumstances in `nadir.core`, including
  C1-C4, maximum, magnitude, obscuration, central duration, and Sun position.
- `nadir eclipse` CLI command and `nadir_eclipse_circumstances` MCP tool for
  single-site details and multi-site ranking.
- Published-reference validation for the 2026-08-12 eclipse over Ponferrada.
- Agent Plugins 1.0 packaging for the local Nadir MCP server, with portable and
  OpenAI-compatible manifests plus focused skills for session planning, eclipse
  planning, and observing-profile management.

### Safety

- Geometric eclipses below the horizon are reported as not visible and rank
  after observable sites.
- CLI and MCP output warn that real horizon obstructions are not modeled and
  path-edge decisions require an authoritative Besselian-elements source.

## Sprint 3 — 2026-05-10 (deep-sky + OpenNGC + derived scoring)

### Added

- `nadir.data` package: OpenNGC catalog (~14k entries, CC-BY-SA-4.0),
  folk-name aliases (`aliases.toml`, ~30 entries), and seasonal
  featured-target lists (`featured.toml`, ~50 IDs/season). Refresh script in
  `scripts/refresh_opennc.py`.
- `TargetGroup` schema for multi-object folk groups (Leo Triplet,
  Markarian's Chain, M81 Group). Centroid + bounding-box computation.
- `nadir.core.scoring` module: `DerivedTargetMetrics`, surface-brightness
  formula, moon sky-brightness approximation (Krisciunas-inspired).
- DSO support in `compute_target_position` and `render_svg` (oriented
  ellipses with subtype palette).
- `compute_group_position` and group SVG renderer with bounding-box +
  FOV-fit banner.
- MCP tools: `frame_group`, `target_observability`, `resolve_target`.
- MCP resources: `nadir://catalog/featured-targets/{season}`,
  `nadir://catalog/aliases`.
- CLI: `nadir frame-group`, `nadir target` (observability), `nadir resolve`
  (now resolves target names).
- ADR-0004 documenting OpenNGC bundling and derived scoring decisions.

### Changed

- **BREAKING**: `Target` refactored from a single class with optional fields
  to a discriminated union (`SolarTarget | LunarTarget | PlanetaryTarget |
  DeepSkyTarget`). Hosts must use the concrete subtype constructor or pass
  payloads with the `type` discriminator.
- **BREAKING**: `CatalogTarget` removed; `RankedTarget.target` is now
  `DeepSkyTarget`. `RankedTarget.derived_metrics` field added (additive in
  JSON output).
- **BREAKING**: `TargetClass` in `nadir.planner.schemas` is now an alias for
  `DSOSubtype` (6 → 11 values; widened acceptance).
- **BREAKING**: CLI `nadir resolve` now resolves target names (was: place
  geocoding). Place geocoding moves to `nadir place`.
- `compute_target_position` dispatches via exhaustive `match`/`assert_never`
  rather than string-tag comparison.
- `TargetPosition.angular_diameter_arcmin` is now optional; new fields
  `angular_size_minor_arcmin` and `position_angle_deg`.

### Fixed

- `iers.conf.auto_max_age = None` on astropy entry points so offline
  operation tolerates stale predictive IERS tables.

## Sprint 2.5 — 2026-04-25 (MCP capability server foundation)

### Added

- ADR-0003 documenting Nadir as an MCP capability server rather than an
  agent embedded inside the MCP layer.
- Design doc for Nadir's MCP-first night-session planning workflow, including
  tools, resources, prompts, and host interaction patterns.
- MCP resources and prompt for discoverable night-planning workflows and
  request schemas.
- Night-planner domain layer under `nadir.planner` with:
  - canonical request/response schemas,
  - curated built-in deep-sky target catalogue,
  - astronomical night overview helpers,
  - target ranking and scoring,
  - structured session-plan assembly.
- Open-Meteo hourly forecast feed for planner weather summaries.
- New MCP night-planning tools:
  - `night_overview`
  - `rank_targets`
  - `build_session_plan`
- Test coverage for the forecast feed and planner overview/ranking/plan flows.

### Changed

- Extended `Equipment` with optional `mount` and `filters` fields so night
  planning can model real observing setups more faithfully.
- Updated the MCP surface documentation/examples to use the canonical
  session-request structure for night planning.
- Kept planner astronomy offline-first by disabling Astropy IERS auto-download
  in the night-overview computation path.
