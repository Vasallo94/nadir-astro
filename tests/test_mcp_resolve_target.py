"""Tests for the MCP 'resolve_target' public tool."""

from __future__ import annotations

import pytest

from nadir.core.targets.catalog import TargetNotFoundError
from nadir.mcp.server import resolve_target


class TestMcpResolveTarget:
    async def test_resolve_single_dso_by_messier(self, mini_opennc: None) -> None:
        """M 31 resolves to a single DeepSkyTarget with the expected canonical ID."""
        r = await resolve_target(name="M 31")
        assert r["kind"] == "single"
        assert r["canonical_id"] == "NGC 224"
        assert r["subtype"] == "galaxy"

    async def test_resolve_single_dso_by_canonical_id(self, mini_opennc: None) -> None:
        """NGC 224 resolves directly to the same object as M 31."""
        r = await resolve_target(name="NGC 224")
        assert r["kind"] == "single"
        assert r["canonical_id"] == "NGC 224"
        assert r["subtype"] == "galaxy"

    async def test_resolve_single_dso_by_folk_alias(self, mini_opennc: None) -> None:
        """A single-member folk alias ('Andromeda Galaxy') resolves to a single target."""
        r = await resolve_target(name="Andromeda Galaxy")
        assert r["kind"] == "single"
        assert r["canonical_id"] == "NGC 224"

    async def test_resolve_solar(self, mini_opennc: None) -> None:
        """'Sun' resolves to a single SolarTarget."""
        r = await resolve_target(name="Sun")
        assert r["kind"] == "single"
        assert r["type"] == "solar"
        assert r["name"] == "Sun"

    async def test_resolve_group(self, mini_opennc: None) -> None:
        """'Leo Triplet' resolves to a group with 3 members."""
        r = await resolve_target(name="Leo Triplet")
        assert r["kind"] == "group"
        assert len(r["members"]) == 3
        assert r["name"] == "Leo Triplet"

    async def test_resolve_unknown_raises(self, mini_opennc: None) -> None:
        """An unresolvable name raises TargetNotFoundError."""
        with pytest.raises(TargetNotFoundError):
            await resolve_target(name="Klingon Nebula")
