# Contributing

Bug reports, corrections and small pull requests are welcome, in English or
Spanish. For a new feature, open an issue first.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
uv sync --locked --extra dev
```

## Before opening a pull request

```bash
uv run ruff check .
uv run mypy src tests
uv run pytest
```

- Branch from `main`. Changes reach it through a pull request with green checks.
- Add a test for behaviour changes and a line under "Unreleased" in `CHANGELOG.md`.
- Tests never use the network or your real Nadir profile.
- Remove your coordinates from examples and logs.

[AGENTS.md](AGENTS.md) has the code conventions, for people and coding agents.

## Releasing (maintainers)

1. Set the version in `pyproject.toml` and `server.json`, and date the changelog.
2. Merge, then push a `v*` tag. GitHub publishes it to PyPI.
3. In a second pull request, move the plugin to the version now on PyPI.
4. Run the "Publish to MCP Registry" workflow on `main`.
