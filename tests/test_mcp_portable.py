"""Protocol checks without a listener, network calls or installed desktop clients."""

import json
import re
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastmcp import Client
from typer.testing import CliRunner

from nadir.cli.app import app
from nadir.mcp.portable import portable
from nadir.mcp.server import main


@pytest.mark.parametrize("layout", ["mcpServers", "servers", "entry"])
def test_stdio_config(layout: str) -> None:
    result = CliRunner().invoke(app, ["mcp-config", "--layout", layout, "--portable"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    entry = data if layout == "entry" else data[layout]["nadir"]
    assert entry["command"] == sys.executable
    assert entry["args"] == ["-I", "-m", "nadir.mcp.server", "--portable"]
    if layout == "servers":
        assert entry["type"] == "stdio"


async def test_stateless_http(mini_opennc: None) -> None:
    server = portable.http_app(path="/mcp", stateless_http=True, json_response=True)
    async with server.router.lifespan_context(server), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server), base_url="http://127.0.0.1:8000",
        headers={"Accept": "application/json, text/event-stream"},
    ) as client:
        async def rpc(method: str, **params: Any) -> dict[str, Any]:
            response = await client.post("/mcp", json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
            })
            assert response.status_code == 200, response.text
            assert "mcp-session-id" not in response.headers
            return dict(response.json()["result"])

        hello = await rpc("initialize", protocolVersion="2025-06-18", capabilities={},
                          clientInfo={"name": "offline-test", "version": "1"})
        assert hello["serverInfo"]["name"] == "nadir"
        tools = (await rpc("tools/list"))["tools"]
        assert {t["name"] for t in tools} == {
            "nadir_compute_image_scale", "nadir_compute_fov", "nadir_check_sampling",
            "nadir_resolve_target", "nadir_get_night_overview", "nadir_rank_targets",
            "nadir_build_session_plan", "nadir_eclipse_circumstances",
        }
        assert all(t["annotations"]["readOnlyHint"] and t["outputSchema"] for t in tools)
        assert not (await rpc("resources/list"))["resources"]
        result = await rpc("tools/call", name="nadir_resolve_target", arguments={"name": "M 31"})
        assert result["structuredContent"]["canonical_id"] == "NGC 224"


async def test_portable_planner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mini_opennc: None,
) -> None:
    profile = tmp_path / "profile"
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(profile))

    def forbidden() -> None:
        pytest.fail("Portable tools must not load stored settings")

    for fn in ("load_profile", "load_filters", "load_locations", "load_setups"):
        monkeypatch.setattr("nadir.profile.store." + fn, forbidden)
    args: dict[str, Any] = {
        "location": {"latitude": -34, "longitude": 18},
        "start": "2026-12-15T20:00:00Z", "end": "2026-12-16T01:00:00Z",
        "telescope": {"focal_mm": 800, "aperture_mm": 100},
        "eyepiece": {"focal_mm": 20, "afov_deg": 60},
        "preferences": {"mode": "visual", "session_style": "showpiece"},
    }
    async with Client(portable) as client:
        ranked = await client.call_tool("nadir_rank_targets", args)
        assert ranked.structured_content and ranked.structured_content["targets"]
        assert not ranked.structured_content["overview"]["weather_summary"]["forecast_available"]
        del args["eyepiece"]
        args["preferences"]["mode"] = "imaging"
        args["camera"] = {"pixel_um": 3.8, "sensor_width_mm": 20, "sensor_height_mm": 15}
        plan = await client.call_tool("nadir_build_session_plan", args)
        assert plan.structured_content and plan.structured_content["recommended_targets"]
        for invalid in ({"location": "home"}, {"end": "2026-12-17T01:00:00Z"}):
            result = await client.call_tool("nadir_rank_targets", args | invalid,
                                            raise_on_error=False)
            assert result.is_error
    assert not profile.exists()


def test_http_entrypoint_is_always_portable(monkeypatch: pytest.MonkeyPatch) -> None:
    options: dict[str, Any] = {}
    monkeypatch.setattr(portable, "run", lambda **kwargs: options.update(kwargs))
    monkeypatch.setattr(sys, "argv", ["nadir-mcp", "--transport", "http"])
    monkeypatch.setenv("PORT", "8123")
    main()
    assert options["host"] == "127.0.0.1" and options["port"] == 8123
    assert options["stateless_http"] and options["path"] == "/mcp"
    monkeypatch.setenv("PORT", "abc")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


async def test_plan_times_use_the_caller_offset(mini_opennc: None) -> None:
    async def ask(start: str, end: str) -> str:
        async with Client(portable) as client:
            result = await client.call_tool("nadir_build_session_plan", {
                "start": start, "end": end,
                "location": {"latitude": 40.34, "longitude": -1.11},
                "telescope": {"focal_mm": 480, "aperture_mm": 80},
                "eyepiece": {"focal_mm": 25, "afov_deg": 50},
                "preferences": {"mode": "visual"},
            })
        return json.dumps(result.structured_content)

    local = await ask("2026-12-27T19:00:00+01:00", "2026-12-28T01:00:00+01:00")
    assert "2026-12-27T19:00:00+01:00" in local
    assert "First dark interval starts at 2026-12-27T19:" in local
    assert not re.search(r"T[\d:.]+(Z|\+00:00)", local)
    assert "2026-12-27T18:00:00Z" in await ask("2026-12-27T18:00:00Z", "2026-12-28T00:00:00Z")
