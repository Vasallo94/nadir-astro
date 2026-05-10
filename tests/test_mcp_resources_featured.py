"""Tests for the MCP resources: featured-targets and aliases."""

from __future__ import annotations

import json

import pytest

from nadir.mcp.server import aliases_resource, featured_targets_resource


class TestMcpResourceFeaturedTargets:
    async def test_featured_targets_spring_returns_resolved_targets(self) -> None:
        """Spring resource returns >= 10 deep-sky targets with correct season key."""
        payload = await featured_targets_resource(season="spring")
        data = json.loads(payload)
        assert data["season"] == "spring"
        assert len(data["targets"]) >= 10
        assert all(t["type"] == "deep_sky" for t in data["targets"])

    async def test_featured_targets_summer_returns_resolved_targets(self) -> None:
        """Summer resource returns >= 10 deep-sky targets with correct season key."""
        payload = await featured_targets_resource(season="summer")
        data = json.loads(payload)
        assert data["season"] == "summer"
        assert len(data["targets"]) >= 10
        assert all(t["type"] == "deep_sky" for t in data["targets"])

    async def test_featured_targets_invalid_season_raises(self) -> None:
        """An invalid season name raises ValueError listing valid values."""
        with pytest.raises(ValueError, match="Unknown season 'foo'") as exc:
            await featured_targets_resource(season="foo")
        for valid in ("spring", "summer", "autumn", "winter"):
            assert valid in str(exc.value)

    async def test_featured_targets_each_target_has_required_fields(self) -> None:
        """Each target in the response has canonical_id, name, and subtype fields."""
        payload = await featured_targets_resource(season="autumn")
        data = json.loads(payload)
        for target in data["targets"]:
            assert "canonical_id" in target
            assert "name" in target
            assert "subtype" in target
            assert target["type"] == "deep_sky"


class TestMcpResourceAliases:
    async def test_aliases_returns_full_catalog(self) -> None:
        """The aliases resource includes the 'leo_triplet' folk-name entry."""
        payload = await aliases_resource()
        data = json.loads(payload)
        keys = {a["key"] for a in data["aliases"]}
        assert "leo_triplet" in keys

    async def test_aliases_all_entries_have_required_fields(self) -> None:
        """Every alias entry has key, display_name, and members fields."""
        payload = await aliases_resource()
        data = json.loads(payload)
        assert len(data["aliases"]) > 0
        for alias in data["aliases"]:
            assert "key" in alias
            assert "display_name" in alias
            assert "members" in alias
            assert len(alias["members"]) >= 1

    async def test_aliases_returns_json_string(self) -> None:
        """The aliases resource returns a valid JSON string (not bytes or dict)."""
        payload = await aliases_resource()
        assert isinstance(payload, str)
        data = json.loads(payload)
        assert "aliases" in data
