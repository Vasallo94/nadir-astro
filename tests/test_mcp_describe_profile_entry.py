"""Tests for nadir_describe_profile_entry."""

from __future__ import annotations

from typing import get_args, get_type_hints

import pytest

from nadir.mcp.server import (
    describe_profile_entry,
    profile_usage_resource,
    save_camera,
    save_telescope,
)


class TestDescribeProfileEntry:
    def test_returns_location_schema(self) -> None:
        s = describe_profile_entry(kind="location")
        assert "properties" in s
        assert "latitude" in s["properties"]
        assert "bortle" in s["properties"]

    def test_returns_telescope_schema(self) -> None:
        s = describe_profile_entry(kind="telescope")
        assert "optical_design" in s["properties"]

    def test_unknown_kind_errors(self) -> None:
        with pytest.raises(ValueError, match="kind"):
            describe_profile_entry(kind="banana")

    def test_save_tool_annotations_expose_common_literal_values(self) -> None:
        telescope_hints = get_type_hints(save_telescope)
        camera_hints = get_type_hints(save_camera)
        assert "refractor-apo" in get_args(telescope_hints["optical_design"])
        assert "osc" in get_args(camera_hints["sensor_type"])

    def test_profile_usage_mentions_schema_introspection_before_save(self) -> None:
        text = profile_usage_resource()
        assert "nadir_describe_profile_entry" in text
