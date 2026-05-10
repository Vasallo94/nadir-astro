# Nadir — Agents Conventions

Conventions for AI agents (Claude Code, Cursor, etc.) contributing to this repo.

## Language

- **Code**: English (identifiers, docstrings, comments, log messages, errors).
- **Design docs** (`docs/design/*.md`): Spanish is fine.
- **Commit messages**: English.
- **User-facing README**: bilingual (Spanish first, English second).

## Quality gates

Before finishing any change:

```bash
uv run ruff check .
uv run mypy src tests
uv run pytest
```

All three must pass. `mypy` is `strict = true`.

## Architecture principles

- `nadir.core` is **pure** — no I/O, no network, no global state. Only math and types. Must be deterministic and fast.
- `nadir.feeds` owns external I/O (NOAA, SDO, meteo, etc.). Use `httpx` async where natural.
- `nadir.mcp` and `nadir.cli` are **thin wrappers**. No business logic — they call into `core`/`feeds` and format output.
- `nadir.agent` uses `deepagents` to orchestrate. Follow the Solvay pattern (orchestrator + specialized sub-agents sharing a virtual lab notebook).
- Each sub-agent is **single-purpose**. Delegation via shared state, not direct calls.

## Testing

- Unit tests in `tests/test_*.py` mirror the module tree.
- Pure functions in `core/` must have tests with known-good numeric values.
- Network-dependent code uses `pytest-httpx` for mocking. No real HTTP in tests.
- Tests must run in <15 seconds total as the project grows. (Relaxed in Sprint 3: suite grew from 164 to 393 tests with DSO ephemeris and astropy-heavy paths; current is ~13.7s. See project memory.)

## Philosophy

Nadir is **solar-first** on purpose: the 12 August 2026 total eclipse is the north star deadline. Deep-sky features are welcome but solar and eclipse paths are priority. Every feature proposal should answer: *does this help observe the Sun better, prepare for the eclipse, or reduce friction for a real astrophotographer's session?*

## Sibling project

See [Solvay](https://github.com/enriquevasallo/Solvay) for the physics-problem-solver project that shaped Nadir's architecture and deepagents pattern.
