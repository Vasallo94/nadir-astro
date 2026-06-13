"""Tests for nadir_register_missing."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from nadir.core.schemas import Location
from nadir.mcp.server import register_missing


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


class TestRegisterMissingLocation:
    async def test_auto_resolves_via_places(self) -> None:
        fake = Location(
            name="Teruel",
            latitude=40.406, longitude=-1.444, elevation_m=915.0,
        )
        with patch("nadir.feeds.places.resolve_place", AsyncMock(return_value=fake)):
            result = await register_missing(
                kind="location", hint="teruel",
            )
        assert result["latitude"] == 40.406
        assert result["longitude"] == -1.444
        assert result["elevation_m"] == 915.0
        assert result["_needs_confirmation"] is True
        assert "slug" in result


class TestRegisterMissingTelescope:
    async def test_returns_skeleton(self) -> None:
        result = await register_missing(
            kind="telescope", hint="GSO Newton 1200/f6",
        )
        assert result["name"] == "GSO Newton 1200/f6"
        assert result["focal_mm"] is None
        assert result["aperture_mm"] is None
        assert result["_needs_confirmation"] is True
        assert "_schema" in result  # JSON Schema metadata


class TestRegisterMissingFilter:
    async def test_skeleton_uses_json_serializable_default_factories(self) -> None:
        result = await register_missing(kind="filter", hint="L-eXtreme")

        assert result["compatible_modes"] == ["imaging"]
        assert result["compatible_sensors"] == []
        assert result["bands"] == []
        json.dumps(result)


class TestRegisterMissingInvalidKind:
    async def test_unknown_kind_errors(self) -> None:
        with pytest.raises(ValueError, match="kind"):
            await register_missing(kind="banana", hint="x")
