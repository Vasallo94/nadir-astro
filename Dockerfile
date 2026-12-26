FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE THIRD_PARTY_LICENSES.md ./
COPY src/nadir ./src/nadir
RUN uv sync --locked --no-dev --no-editable --no-cache \
    && useradd --create-home --uid 10001 nadir
USER nadir
ENV HOME=/home/nadir PORT=8000
EXPOSE 8000
ENTRYPOINT ["/app/.venv/bin/nadir-mcp", "--transport", "http", "--host", "0.0.0.0"]
