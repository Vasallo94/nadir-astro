# Changelog

All notable changes to this project will be documented in this file.

The format is intentionally simple for now: add concise entries per meaningful
work block, then tighten process and release tags as the project matures.

## Unreleased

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
