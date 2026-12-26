# Changelog

All notable changes to this project will be documented in this file.

The format is intentionally simple for now: add concise entries per meaningful
work block, then tighten process and release tags as the project matures.

## Unreleased

## 0.0.2 · 2026-12-26

- Night planning and observability now answer in the UTC offset of `start` instead
  of UTC, so local plans no longer need converting by hand (issue 11).
- Added contributing and security guides, issue and PR templates, and Dependabot.
- Removed finished sprint plans, the archived usage log and unused NOAA fixtures.
- Eclipse site comparisons now put longer totality first once the Sun is at least
  20° high. Before, a slightly higher Sun could beat minutes of totality.
- Rewrote the README around what Nadir answers, split it into English
  (`README.md`) and Spanish (`README.es.md`), and moved the details to
  `docs/guia.md` and `docs/guide.md`.
- Removed the unused `agent` extra and its vulnerable dependencies; no Nadir code used it.
- Added a plugin icon, an Antigravity manifest and an MCP Registry entry.

## 0.0.1 · 2026-12-26

### Added

- Added a tag-triggered PyPI release workflow that uses trusted publishing.

- Target observability now reports the field of view, magnification and
  framing for the Sun, using its apparent diameter on the date.

- Added popular names in English and Spanish for 14 southern objects,
  including the Large Magellanic Cloud, now in the catalog. Main southern
  showpieces repeat across seasons.

- Added one shared plugin folder for Claude, Codex, Antigravity and Agent
  Plugins clients, with three skills and GitHub marketplace files. It runs
  Nadir 0.0.1 from PyPI with a committed lockfile.

- Prepared manual and version-tagged PyInstaller builds for Windows x64,
  Linux x86-64 and Intel Macs. Each job checks the extracted executable
  architecture and verifies the bundle, SHA-256 file and report.

- Added a standalone binary MCPB build and a relocated stdio check covering
  discovery, catalog lookups, solar SVG, synthetic FITS calibration and
  independent altitude and Moon separation references.

- Added an experimental local MCPB build, an unpublished registry draft,
  and a package-name stdio launcher for clients that infer the executable.

- Added `nadir mcp-config` for local stdio clients and a portable read-only
  subset over stdio or stateless Streamable HTTP at `/mcp`. The container
  requires an external OAuth issuer and HTTPS gateway. Non-loopback HTTP
  refuses to start without issuer, JWKS and public origin configuration.
- Added offline installation checks via `nadir-mcp --check`, remote JSON
  configuration, and a cross-platform wheel installation job in CI.

- Single-DSO framing and observability now report the best rotation for the
  full catalog ellipse. Imaging rankings and SVG previews use that orientation.
  An absolute sensor width PA is reported only when known.
- Added `nadir calibration-gaps` and `nadir_calibration_gaps` to compare local
  raw FITS lights with darks, flats and bias by capture settings. Each
  library has an independent per-setup target. Unknown total time stays null.

### Changed

- Imaging rankings now weigh framing up to 40 points instead of 13, so tiny
  objects overhead no longer beat well-framed ones. Targets without a catalog
  size count as a poor fit and carry a warning.

- Replaced `astroplan` with a local Moon illumination function. Every
  dependency now installs from a wheel.

- MCP clients now receive an introduction on connection: what Nadir does, solar
  filter safety, where to start and that it can remember sites and equipment. Tool summaries
  state eyepiece, camera, daytime and beginner limits. The missing-camera error
  no longer suggests an eyepiece that the tool rejects.

- Added 30 southern highlights. Imaging scores now favor continuous time
  around peak altitude and bypass the visual aperture magnitude cut.
  Visual scores account for the fraction covered by the eyepiece.

- Night overviews report dew-risk windows and 250 hPa wind with coverage.
  Use `include_hourly=true` for hourly conditions. Plans flag overlapping
  dew risk independently of cloud cover. Missing supplemental values leave
  the rest of the hourly forecast usable.
- Sampling checks show the assumed FWHM in pixels and the heuristic seeing
  range for the setup. MCP framing reports its assumed seeing explicitly.

- Night overviews report low-cloud stretches, the longest continuous interval
  and the first forecast cloud peak. Hourly values are weighted by overlap
  with astronomical darkness. Missing hours break intervals and prevent a
  full-night weather rating. Plan slots warn about cloud or missing coverage.

- Observability, rankings and session plans respect saved or inline local
  horizons. Directional azimuth/altitude pairs override a uniform obstruction.
  Observability reports hidden peaks and blocked intervals separately.
  Explicit sites take precedence over setup defaults, then profile defaults.

- Corrected reversed undersampling and oversampling labels in imaging, MCP
  and SVG output. The sampling check now explains the seeing FWHM in pixels.
- Target observability includes the exact window end even between five-minute
  samples and interpolates altitude crossings before counting whole minutes.

- Interpolate astronomical twilight and altitude crossings before counting
  usable time. Use the same calendar months for featured targets across
  hemispheres and filter by local visibility. SVG timestamps labeled UTC
  now convert offset-aware inputs to UTC.
- Inline MCP locations accept coordinates alone. Single-object observability
  reports return field dimensions, visual magnification and a nullable fit
  estimate. Reports retain sky geometry with an incomplete telescope setup
  and show the sampled peak in the input offset when unambiguous.

- Split MCP registration by domain while preserving the public server imports.
  Profile saves advertise possible overwrites and non-idempotent retries.
  The tools still require explicit overwrite flags to replace existing entries.
- Required feed calls expose recovery codes for empty place searches, rate
  limits, unavailable providers and invalid data. Invalid forecast JSON now
  falls back to astronomy-only planning. Nadir feed errors and elevation
  warnings omit location queries and coordinates.

- MCP `nadir_target_observability` returns an empty `altitude_curve` by default.
  Pass `include_curve=true` to restore five-minute samples. Both modes return
  `above_threshold_windows`, which include daylight.
- `target_fits_in_frame` is nullable when angular size is missing.
- Rankings and paginated totals exclude targets with zero observable minutes.
  Session plans still count all candidates evaluated in `targets_considered`.
  Altitude and duration rewards taper beyond 80 degrees and four hours.
  The existing Moon tolerance preference now adjusts the visible Moon penalty.
- Inline eyepieces require both `focal_mm` and `afov_deg`. Use
  `preferences.mode="visual"` for visual plans and rankings. Mismatched
  equipment modes are rejected. Saved eyepieces already include both fields.
- Planning windows are normalized to UTC before validation and sampling.
  Clients displaying local times should convert each timestamp separately.
- Deep-sky rankings and plans return no candidates when the grid has no
  astronomical darkness. Clear weather alone cannot qualify a daylight window.

- Clients with closed rating enums must accept `unknown` for
  `weather_summary.quality` and `overall_rating` when forecasts are unavailable.
  Target scores then omit the weather penalty.
- MCP tools describe inline site, equipment and preference fields. Saved slugs
  and defaults remain available. Time windows require explicit UTC offsets.
- Rank ties prefer longer observable time and then higher altitude.
  Target tracks run in batches over the same observing grid.

### Fixed

- Resolve additional English and Spanish object names, including B 33 and
  NGC 2244, using [supplemental positions](src/nadir/data/opennc/README.md).
- Estimate visual field from apparent field divided by magnification after
  telescope and optical overrides. When saved gear includes both an eyepiece
  and a camera, use the component matching the setup mode.
- Handle daylight saving transitions, including repeated wall-clock times.

- Compare topocentric Moon and target directions in the same frame.
  Suppress lunar penalties and proximity alerts when the Moon is down at
  the selected time. A set Moon no longer reduces the night rating.
- Count only intervals within the requested window. Limit recommended
  slots to the continuous visible stretch containing the best sample.

### Added

- Planning-grade local solar-eclipse circumstances in `nadir.core`, including
  C1-C4, maximum, magnitude, obscuration, central duration, and Sun position.
- `nadir eclipse` CLI command and `nadir_eclipse_circumstances` MCP tool for
  single-site details and multi-site ranking.
- Published-reference validation for the 2026-08-12 eclipse over Ponferrada.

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
