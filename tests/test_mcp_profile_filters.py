"""Tests for first-class filter MCP profile tools and resources."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nadir.mcp.server import (
    describe_profile_entry,
    remove_filter,
    save_filter,
    user_filters_resource,
)


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    return tmp_path


async def test_save_filter_persists_to_user_filters_resource() -> None:
    result = await save_filter(
        name="Optolong L-eXtreme",
        slug="l-extreme",
        filter_type="dual-band",
        compatible_modes=["imaging"],
        compatible_sensors=["osc"],
        bands=["ha", "oiii"],
        bandwidth_nm=7.0,
    )

    assert result["slug"] == "l-extreme"

    payload = json.loads(await user_filters_resource())
    slugs = [entry["slug"] for entry in payload["entries"]]
    assert "l-extreme" in slugs


async def test_remove_filter_removes_saved_filter() -> None:
    await save_filter(
        name="UV/IR Cut",
        slug="uv-ir-cut",
        filter_type="broadband",
        compatible_modes=["imaging"],
        compatible_sensors=["osc", "mono"],
        bands=[],
    )

    removed = await remove_filter("uv-ir-cut")

    assert removed["slug"] == "uv-ir-cut"
    payload = json.loads(await user_filters_resource())
    slugs = [entry["slug"] for entry in payload["entries"]]
    assert "uv-ir-cut" not in slugs


def test_describe_profile_entry_includes_filter_schema() -> None:
    schema = describe_profile_entry("filter")

    assert "filter_type" in schema["properties"]
