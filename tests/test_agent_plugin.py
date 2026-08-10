"""Static contract tests for the Agent Plugins package."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parents[1]
PLUGIN_VERSION = "0.1.0"
SKILLS = {
    "manage-observing-profile",
    "plan-observing-session",
    "plan-solar-eclipse",
}


def _json(path: str) -> dict[str, Any]:
    value: object = json.loads((ROOT / path).read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    _, header, body = text.split("---", maxsplit=2)
    assert body.strip()
    fields: dict[str, str] = {}
    for line in header.strip().splitlines():
        key, separator, value = line.partition(":")
        assert separator
        fields[key] = value.strip()
    return fields


def test_portable_agent_plugin_manifest() -> None:
    manifest = _json("plugin.json")

    assert manifest["$schema"] == (
        "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    )
    assert manifest["name"] == "nadir-astro"
    assert manifest["version"] == PLUGIN_VERSION
    assert manifest["license"] == "MIT"


def test_portable_mcp_configuration() -> None:
    config = _json("mcp.json")
    server = config["mcpServers"]["nadir"]

    assert config["$schema"] == (
        "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
    )
    assert server["type"] == "stdio"
    assert server["command"] == "uv"
    assert server["cwd"] == "${PLUGIN_ROOT}"
    assert server["args"] == [
        "run",
        "--project",
        "${PLUGIN_ROOT}",
        "--no-dev",
        "nadir-mcp",
    ]
    assert server["env"] == {
        "UV_PROJECT_ENVIRONMENT": "${PLUGIN_DATA}/venv"
    }


def test_openai_plugin_manifest_points_to_shared_components() -> None:
    manifest = _json(".codex-plugin/plugin.json")

    assert manifest["name"] == "nadir-astro"
    assert manifest["version"] == PLUGIN_VERSION
    assert manifest["skills"] == "./skills/"
    assert manifest["mcpServers"] == "./.mcp.json"
    assert (ROOT / manifest["skills"]).is_dir()
    assert (ROOT / manifest["mcpServers"]).is_file()


def test_openai_mcp_configuration_matches_portable_server() -> None:
    portable = _json("mcp.json")["mcpServers"]["nadir"]
    openai = _json(".mcp.json")["nadir"]

    assert openai == {
        key: value for key, value in portable.items() if key != "type"
    }


def test_skills_follow_agent_skills_contract() -> None:
    skill_dirs = {path.name for path in (ROOT / "skills").iterdir() if path.is_dir()}
    assert skill_dirs == SKILLS

    for name in SKILLS:
        frontmatter = _frontmatter(ROOT / "skills" / name / "SKILL.md")
        assert frontmatter["name"] == name
        assert 1 <= len(frontmatter["description"]) <= 1024
        assert frontmatter["license"] == "MIT"
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)


def test_repo_marketplace_exposes_the_local_plugin() -> None:
    marketplace = _json(".agents/plugins/marketplace.json")
    [entry] = marketplace["plugins"]

    assert entry["name"] == "nadir-astro"
    assert entry["source"] == {"source": "local", "path": "./"}
    assert entry["policy"]["installation"] == "AVAILABLE"
