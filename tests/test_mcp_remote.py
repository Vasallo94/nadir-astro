"""Exercise protected MCP in memory with ephemeral keys and a synthetic issuer."""

import json
import time
from typing import Any

import httpx
import pytest
from fastmcp.server.auth.providers.jwt import JWTVerifier, RSAKeyPair
from joserfc import jwk
from typer.testing import CliRunner

from nadir.cli.app import app as cli
from nadir.mcp.portable import portable
from nadir.mcp.remote import ISSUER, JWKS, PUBLIC, http_server

ORIGIN = "https://nadir.example.org"
AUTHORITY = "https://login.example.org/tenant"
CONFIG = {PUBLIC: ORIGIN, ISSUER: AUTHORITY, JWKS: AUTHORITY + "/keys"}


def test_remote_configuration_omits_local_paths_and_credentials() -> None:
    for url in (ORIGIN, ORIGIN + "/mcp", ORIGIN + "/mcp/"):
        result = CliRunner().invoke(cli, ["mcp-config", "--layout", "entry", "--remote", url])
        assert result.exit_code == 0
        assert json.loads(result.output) == {"type": "http", "url": ORIGIN + "/mcp"}
    rejected = CliRunner().invoke(cli, ["mcp-config", "--remote", ORIGIN + "?token=private"])
    assert rejected.exit_code == 2 and "private" not in rejected.output


@pytest.mark.parametrize("issuer", ["https://login.example.org", "https://login.example.org/"])
async def test_exact_issuer_metadata(issuer: str) -> None:
    server = http_server("::", CONFIG | {ISSUER: issuer})
    app = server.http_app(path="/mcp", stateless_http=True, json_response=True)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
    ) as client:
        metadata = (await client.get("/.well-known/oauth-protected-resource/mcp")).json()
        assert metadata["authorization_servers"] == [issuer]


def test_only_loopback_can_start_without_auth() -> None:
    assert http_server("127.0.0.1", {}) is portable
    for host in ("0.0.0.0", "::", "192.0.2.1", "localhost"):
        with pytest.raises(ValueError, match=PUBLIC):
            http_server(host, {})
    for key in CONFIG:
        partial = CONFIG.copy()
        del partial[key]
        with pytest.raises(ValueError, match=key):
            http_server("127.0.0.1", partial)
        for value in ("http://example.org", "https://user:secret@example.org", ORIGIN + "?x=y"):
            with pytest.raises(ValueError, match=key) as error:
                http_server("0.0.0.0", CONFIG | {key: value})
            assert "secret" not in str(error.value)
    with pytest.raises(ValueError, match=PUBLIC):
        http_server("::", CONFIG | {PUBLIC: ORIGIN + "/mcp"})


async def test_protected_discovery_and_tool_access(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = RSAKeyPair.generate()

    async def key_set(verifier: JWTVerifier) -> dict[str, Any]:
        assert verifier.jwks_uri == CONFIG[JWKS]
        public = jwk.import_key(keys.public_key, "RSA").as_dict()
        return {"keys": [dict(public, kid="test")]}

    monkeypatch.setattr(JWTVerifier, "_fetch_jwks", key_set)
    server = http_server("0.0.0.0", CONFIG)
    app = server.http_app(path="/mcp", stateless_http=True, json_response=True)
    metadata_path = "/.well-known/oauth-protected-resource/mcp"
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
        headers={"Accept": "application/json, text/event-stream"},
    ) as client:
        metadata = (await client.get(metadata_path)).json()
        assert metadata["resource"] == ORIGIN + "/mcp"
        assert metadata["authorization_servers"] == [AUTHORITY]
        assert metadata["scopes_supported"] == ["nadir:read"]
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        denied = await client.post("/mcp", json=request)
        assert denied.status_code == 401
        assert ORIGIN + metadata_path in denied.headers["www-authenticate"]

        def bearer(pair: RSAKeyPair, **claims: Any) -> dict[str, str]:
            token = pair.create_token(
                issuer=AUTHORITY, audience=ORIGIN + "/mcp", scopes=["nadir:read"],
                additional_claims=claims, kid="test",
            )
            return {"Authorization": "Bearer " + token}

        for invalid in (
            bearer(RSAKeyPair.generate()), bearer(keys, iss=ORIGIN),
            bearer(keys, aud=ORIGIN), bearer(keys, scope="other"),
            bearer(keys, exp=None), bearer(keys, exp=1), bearer(keys, nbf=int(time.time()) + 600),
        ):
            rejected = await client.post("/mcp", headers=invalid, json=request)
            assert rejected.status_code in {401, 403}
        success = await client.post("/mcp", headers=bearer(keys), json=request)
        assert success.status_code == 200, success.text
        names = {tool["name"] for tool in success.json()["result"]["tools"]}
        assert names == {tool.name for tool in await portable.list_tools()}
        assert (await client.post("/mcp", json=request)).status_code == 401
