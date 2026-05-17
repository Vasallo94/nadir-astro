"""Tests for nadir_describe_profile_entry."""

from __future__ import annotations

import pytest

from nadir.mcp.server import describe_profile_entry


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
