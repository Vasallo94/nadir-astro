"""Tests for nadir_register_missing."""

from __future__ import annotations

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
            name="Pedralba de la Pradería",
            latitude=41.99, longitude=-6.71, elevation_m=848.0,
        )
        with patch("nadir.feeds.places.resolve_place", AsyncMock(return_value=fake)):
            result = await register_missing(
                kind="location", hint="pedralba de la pradera",
            )
        assert result["latitude"] == 41.99
        assert result["longitude"] == -6.71
        assert result["elevation_m"] == 848.0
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


class TestRegisterMissingInvalidKind:
    async def test_unknown_kind_errors(self) -> None:
        with pytest.raises(ValueError, match="kind"):
            await register_missing(kind="banana", hint="x")
