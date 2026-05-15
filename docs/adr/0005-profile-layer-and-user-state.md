# ADR 0005 — `nadir.profile` is the home of user state; `core` stays pure

- **Status:** Accepted
- **Date:** 2026-05-15
- **Supersedes:** —
- **Related:** ADR-0001 (feeds layer), ADR-0003 (Nadir MCP as capability server)

## Context

Sprint 4 introduces a persistent user profile (locations, telescopes, cameras,
eyepieces, setups) consulted by every calculation tool. The profile is
filesystem state — it must be read and written, validated, versioned, and
migrated over time.

`nadir.core` is contractually pure (no I/O, no network, no global state — see
AGENTS.md). `nadir.feeds` is the home of *external* I/O (remote services). The
profile is neither of those: it is *local* I/O, owned by the user, not by
external systems.

## Decision

A new top-level package `nadir.profile` owns all profile-related I/O:

- File-system paths (`platformdirs.user_config_dir("nadir")` with internal
  `NADIR_PROFILE_DIR` override for tests).
- Pydantic schemas of every entity (ProfileMeta + 5 *Entry).
- Atomic load/save with `.bak` backups.
- File-level `schema_version` and migration template.
- Slug generation.
- Shorthand resolution helper `resolve_observation_context(...)` that turns
  agent-friendly inputs into validated `(Location, Equipment)` from
  `nadir.core.schemas`.

### Allowed dependencies

- `nadir.profile` MAY import `nadir.core.schemas` (entries are serialisable
  supersets of `Location` / `Equipment`).
- `nadir.profile` MAY import `nadir.feeds.places` (used by
  `nadir_register_missing(kind="location")`).
- `nadir.core` MUST NOT import `nadir.profile` (core stays pure).
- `nadir.mcp.server` imports `nadir.profile` to expose CRUD tools and
  shorthand resolution.

### MCP surface for the profile

- 15 new tools (CRUD + defaults + assistance).
- 7 new resources (6 `nadir://user/*` + 1 `nadir://docs/profile-usage`).
- **No new prompts.** Onboarding lives in the `profile-usage` resource;
  the assistant offers it proactively when it detects an empty profile.
  Prompts have a known discoverability problem (users don't know they
  exist); proactive agent behaviour is preferred.

### BREAKING — calculation tools lose `equipment` dict

`nadir_compose_frame`, `nadir_compose_frame_group`, `nadir_get_night_overview`,
`nadir_rank_targets`, `nadir_build_session_plan`, and
`nadir_target_observability` no longer accept `equipment: dict`. Instead they
accept a unified shorthand: `setup: str` (slug from profile) or component
overrides (`telescope`, `camera`, `eyepiece`, `barlow`, `reducer`, `filters`)
as dict (ad-hoc) or str (slug).

This is BREAKING but Nadir has no external users yet (local-only MCP for
Enrique), so the disruption is bounded to the internal test suite.

## Consequences

### Positive

- Clear ownership of user state outside `core`.
- Profile schema can evolve independently with file-level migrations.
- The host (Claude Desktop) can load `nadir://user/*` as context once per
  session and shorthand becomes natural language for users.
- Errors are structured (`ProfileEntryNotFound`, `NoDefaultSetupError`,
  `ConflictingArgumentsError`, `BrokenReferenceError`) with inline next-step
  hints — consistent with the existing pattern from `frame_group`.

### Negative

- New top-level package to maintain; more code.
- `resolve_observation_context` has multi-source precedence and tests need to
  cover every combination. Mitigated by isolated `test_resolve.py`.
- `core.schemas.Equipment` is now constructed from profile data in addition
  to raw dicts; field names must stay aligned between the two surfaces.

### Migration

There is no data migration in Sprint 4 — this is the first sprint with
persistent profile. The framework for future migrations
(`store.CURRENT_SCHEMA_VERSION`, `store._check_schema_version`, the empty
`migrations.py` placeholder) is in place from day one.
