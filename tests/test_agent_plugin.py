"""The plugin's per-client files must agree with each other and with the server."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

from nadir import __version__
from nadir.mcp.server import mcp

ROOT = Path(__file__).parents[1]
PLUGIN = ROOT / "plugins" / "nadir-astro"


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_plugin_versions_agree() -> None:
    # The plugin can trail the package: its lock needs files already on PyPI.
    version = _json(PLUGIN / "plugin.json")["version"]
    project = tomllib.loads((PLUGIN / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    for client in (".claude-plugin", ".antigravity-plugin"):
        assert _json(PLUGIN / client / "plugin.json")["version"] == version
    assert project["version"] == version
    assert project["dependencies"] == [f"nadir-astro=={version}"]


def test_plugin_lock_pins_the_tested_versions() -> None:
    def versions(path: Path) -> dict[str, str]:
        packages = tomllib.loads(path.read_text(encoding="utf-8"))["package"]
        return {package["name"]: package["version"] for package in packages}

    plugin = versions(PLUGIN / "uv.lock")
    own = {plugin.pop("nadir-astro"), plugin.pop("nadir-astro-plugin")}
    assert own == {_json(PLUGIN / "plugin.json")["version"]}
    assert plugin.items() <= versions(ROOT / "uv.lock").items()


def test_registry_entry_matches_the_release() -> None:
    entry = _json(ROOT / "server.json")
    assert entry["version"] == entry["packages"][0]["version"] == __version__
    assert f"mcp-name: {entry['name']} -->" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_every_client_starts_the_same_server() -> None:
    commands = set()
    for name in ("mcp.json", ".mcp.json", "mcp_config.json"):
        server = _json(PLUGIN / name)["mcpServers"]["nadir"]
        command = " ".join([server["command"], *server["args"]])
        commands.add(command.replace("${CLAUDE_PLUGIN_ROOT}", "${PLUGIN_ROOT}"))
    assert len(commands) == 1
    assert "--frozen" in commands.pop()


def test_marketplaces_point_at_the_plugin() -> None:
    [claude] = _json(ROOT / ".claude-plugin" / "marketplace.json")["plugins"]
    [codex] = _json(ROOT / ".agents" / "plugins" / "marketplace.json")["plugins"]
    assert claude["name"] == codex["name"] == "nadir-astro"
    assert (ROOT / claude["source"]).resolve() == PLUGIN
    assert (ROOT / codex["source"]["path"]).resolve() == PLUGIN


async def test_skills_only_name_real_tools() -> None:
    tools = {tool.name for tool in await mcp.list_tools()}
    skills = list(PLUGIN.glob("skills/*/SKILL.md"))
    assert len(skills) == 3
    for skill in skills:
        text = skill.read_text(encoding="utf-8")
        named = set(re.findall(r"`(nadir_[a-z_]+[a-z])`", text))
        assert named <= tools, skill
