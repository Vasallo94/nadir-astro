# Nadir — Agents Conventions

Canonical conventions for all coding agents contributing to this repo. `CLAUDE.md` imports this file; architecture decisions live under `docs/adr/`, and historical delivery notes belong in `CHANGELOG.md` rather than duplicated agent instructions.

## Language

- **Code**: English (identifiers, docstrings, comments, log messages, errors).
- **Design docs** (`docs/design/*.md`): Spanish is fine.
- **Commit messages**: English.
- **User-facing README**: `README.md` in English, `README.es.md` in Spanish. Update both together.

## Quality gates

For code changes, run the applicable quality gates below; all three must pass for a full code-validation claim. For documentation-only changes, check references and the diff rather than implying that the whole runtime was tested.

```bash
uv run ruff check .
uv run mypy src tests
uv run pytest
```

`mypy` is `strict = true`. Report checks not run and distinguish pre-existing failures. Install development dependencies with `uv sync --extra dev` when needed for an authorized task. `uv run nadir --help` describes the CLI; `uv run nadir-mcp` starts the MCP server, not a validation-only command.

## Architecture principles

- `nadir.core` is **pure** — no I/O, no network, no global state. Only math and types. Must be deterministic and fast.
- `nadir.feeds` owns external I/O (NOAA, SDO, meteo, etc.). Use `httpx` async where natural.
- `nadir.mcp` and `nadir.cli` are **thin wrappers**. No business logic — they call into `core`/`feeds` and format output.
- Nadir is an MCP **capability server**, not an embedded autonomous agent. `nadir.planner` owns deterministic scoring/ranking/planning; the host assistant owns conversation and orchestration. See [ADR-0003](docs/adr/0003-nadir-mcp-capability-server.md).
- `nadir.agent` is an optional future standalone surface, not an implemented orchestration layer or permission to add hidden subagents to MCP tools.

## Testing

- Unit tests in `tests/test_*.py` mirror the module tree.
- Pure functions in `core/` must have tests with known-good numeric values.
- Network-dependent code uses `pytest-httpx` for mocking. No real HTTP in tests.
- The full test suite must run in <15 seconds. Measure and report its duration; if the target is exceeded, report the failure and seek explicit approval before changing the budget. Keep dated measurements and test counts out of these instructions.
- Isolate profile-writing tests with `NADIR_PROFILE_DIR` pointing to a temporary test directory, following the existing fixtures. Never use the real user profile as a test fixture.

## Philosophy

Nadir is **solar-first** on purpose. The 12 August 2026 eclipse was the original milestone, not a future deadline. Preserve solar-first priorities unless the user approves a new direction; do not infer a post-eclipse roadmap from the date alone. Every feature proposal should help solar observing or reduce friction in a real astrophotographer's session.

## Execution boundaries

Local implementation/tests stay within the request. Ask before commits, pushes, publication, deployments, global configuration changes, or operations on live services/real user profile data. Preserve unrelated work and the current branch; stage explicit task-owned paths only for authorized commits. Use plans and fresh independent review for complex or cross-cutting work; keep deterministic numeric tests and offline core/feed boundaries regardless of task size.

## Sibling project

See [Solvay](https://github.com/enriquevasallo/Solvay) for the physics-problem-solver project that shaped Nadir's architecture and deepagents pattern.
