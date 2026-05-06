"""Tests for nadir.core.targets.catalog."""

from __future__ import annotations

import pytest

from nadir.core.schemas import SolarTarget
from nadir.core.targets.catalog import resolve_target


class TestResolveTarget:
    @pytest.mark.parametrize("name", ["Sun", "sun", "SUN", "Sol", "sol", "  Sun  "])
    def test_resolves_solar_names_case_insensitively(self, name: str) -> None:
        target = resolve_target(name)
        assert isinstance(target, SolarTarget)
        assert target.type == "solar"
        assert target.name == "Sun"

    def test_rejects_empty_name(self) -> None:
        with pytest.raises(ValueError, match="not recognised"):
            resolve_target("")

    def test_rejects_whitespace_only(self) -> None:
        with pytest.raises(ValueError, match="not recognised"):
            resolve_target("   ")

    def test_rejects_dso_name_with_sprint_hint(self) -> None:
        with pytest.raises(ValueError, match="Sprint"):
            resolve_target("M31")

    def test_rejects_planetary_name_with_sprint_hint(self) -> None:
        with pytest.raises(ValueError, match="Sprint"):
            resolve_target("Jupiter")

    def test_rejects_lunar_name_with_sprint_hint(self) -> None:
        with pytest.raises(ValueError, match="Sprint"):
            resolve_target("Moon")
