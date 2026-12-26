"""Configuration for a portable MCP resource server with an external OAuth issuer."""

import time
from collections.abc import Mapping
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, RemoteAuthProvider
from fastmcp.server.auth.providers.jwt import JWTVerifier
from pydantic import AnyHttpUrl, TypeAdapter, UrlConstraints, ValidationError

from nadir.mcp.portable import portable

PUBLIC = "NADIR_PUBLIC_URL"
ISSUER = "NADIR_OAUTH_ISSUER"
JWKS = "NADIR_OAUTH_JWKS_URL"
SCOPE = "nadir:read"
MCP_PATH = "/mcp"
_IssuerUrl = Annotated[AnyHttpUrl, UrlConstraints(preserve_empty_path=True)]
_ISSUER_URL: TypeAdapter[AnyHttpUrl] = TypeAdapter(_IssuerUrl)


def _https(env: Mapping[str, str], key: str) -> str:
    value = env.get(key, "")
    try:
        url = AnyHttpUrl(value)
    except ValidationError:
        raise ValueError(f"Set {key} to an HTTPS URL.") from None
    if (
        url.scheme != "https" or url.username is not None or url.password is not None
        or url.query is not None or url.fragment is not None or value.strip() != value
        or "\\" in value
    ):
        raise ValueError(f"{key} must use HTTPS without credentials, query or fragment.")
    if key == PUBLIC:
        if url.path != "/":
            raise ValueError(f"Set {PUBLIC} to the public origin without /mcp.")
        return str(url).rstrip("/")
    return value


class _AccessVerifier(JWTVerifier):
    """Require a bounded lifetime in addition to signature, issuer, audience and scope."""

    async def verify_token(self, token: str) -> AccessToken | None:
        verified = await super().verify_token(token)
        if verified is None:
            return None
        now = time.time()
        exp = verified.claims.get("exp")
        nbf = verified.claims.get("nbf", 0)
        if type(exp) is not int or type(nbf) is not int or not nbf <= now < exp:
            return None
        return verified


def remote_endpoint(value: str) -> str:
    """Accept the public origin or the complete MCP endpoint, never a token."""
    origin = value.removesuffix("/").removesuffix(MCP_PATH)
    return _https({PUBLIC: origin}, PUBLIC) + MCP_PATH


def http_server(host: str, env: Mapping[str, str]) -> FastMCP:
    """Only explicit loopback binds may run without OAuth configuration."""
    if host in {"127.0.0.1", "::1"} and not any(k in env for k in (PUBLIC, ISSUER, JWKS)):
        return portable
    origin = _https(env, PUBLIC)
    issuer = _https(env, ISSUER)
    verifier = _AccessVerifier(
        jwks_uri=_https(env, JWKS), issuer=issuer, audience=origin + MCP_PATH,
        algorithm="RS256", required_scopes=[SCOPE], ssrf_safe=True,
    )
    issuer_url = _ISSUER_URL.validate_python(issuer)
    if str(issuer_url) != issuer:
        raise ValueError(f"Use a canonical HTTPS URL for {ISSUER}.")
    auth = RemoteAuthProvider(
        token_verifier=verifier, authorization_servers=[issuer_url],
        base_url=origin, resource_name="Nadir", scopes_supported=[SCOPE],
    )
    return FastMCP(
        "nadir", instructions=portable.instructions, providers=[portable.local_provider],
        auth=auth, mask_error_details=True,
    )
