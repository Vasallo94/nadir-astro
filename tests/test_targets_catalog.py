"""Tests for nadir.core.targets.catalog."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

import nadir.data.opennc.loader as _loader_module
from nadir.core.schemas import DeepSkyTarget, SolarTarget, TargetGroup
from nadir.core.targets import TargetNotFoundError, resolve_target
from nadir.data.opennc.loader import _load_opennc_lowercase, load_opennc

_MINI_CSV = Path(__file__).parent / "fixtures" / "opennc" / "opennc_mini.csv"


@pytest.fixture()
def mini_opennc(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Redirect the OpenNGC loader to the 30-row mini fixture and clear caches."""
    load_opennc.cache_clear()
    _load_opennc_lowercase.cache_clear()
    monkeypatch.setattr(_loader_module, "_OPENNC_PATH", _MINI_CSV)
    yield
    load_opennc.cache_clear()
    _load_opennc_lowercase.cache_clear()


class TestResolveTarget:
    # ------------------------------------------------------------------
    # Solar names (unchanged from Sprint 2)
    # ------------------------------------------------------------------

    @pytest.mark.parametrize("name", ["Sun", "sun", "SUN", "Sol", "sol", "  Sun  "])
    def test_resolves_solar_names_case_insensitively(self, name: str) -> None:
        target = resolve_target(name)
        assert isinstance(target, SolarTarget)
        assert target.type == "solar"
        assert target.name == "Sun"

    # Spec-required: explicit solar test
    def test_resolve_solar_returns_solar_target(self) -> None:
        assert isinstance(resolve_target("sun"), SolarTarget)
        assert isinstance(resolve_target("Sol"), SolarTarget)

    # ------------------------------------------------------------------
    # DSO via folk-name alias (singular → DeepSkyTarget)
    # ------------------------------------------------------------------

    def test_resolve_singular_alias_returns_dso(self, mini_opennc: None) -> None:
        t = resolve_target("Andromeda")
        assert isinstance(t, DeepSkyTarget)
        assert t.canonical_id == "NGC 224"

    def test_resolve_singular_alias_case_insensitive(self, mini_opennc: None) -> None:
        t = resolve_target("andromeda")
        assert isinstance(t, DeepSkyTarget)
        assert t.canonical_id == "NGC 224"

    # ------------------------------------------------------------------
    # DSO via folk-name alias (multi → TargetGroup)
    # ------------------------------------------------------------------

    def test_resolve_group_alias_returns_target_group(self, mini_opennc: None) -> None:
        g = resolve_target("Leo Triplet")
        assert isinstance(g, TargetGroup)
        assert len(g.members) == 3
        assert g.members[0].canonical_id == "NGC 3623"

    def test_resolve_group_alias_underscore_form(self, mini_opennc: None) -> None:
        g = resolve_target("leo_triplet")
        assert isinstance(g, TargetGroup)
        assert len(g.members) == 3

    # ------------------------------------------------------------------
    # DSO via direct OpenNGC lookup (Messier / NGC / IC IDs)
    # ------------------------------------------------------------------

    def test_resolve_opennc_id_directly(self, mini_opennc: None) -> None:
        t = resolve_target("M 31")
        assert isinstance(t, DeepSkyTarget)
        assert t.canonical_id == "NGC 224"

    def test_resolve_opennc_id_without_space(self, mini_opennc: None) -> None:
        """'M31' should normalise to 'M 31' inside lookup_opennc."""
        t = resolve_target("M31")
        assert isinstance(t, DeepSkyTarget)
        assert t.canonical_id == "NGC 224"

    def test_resolve_opennc_canonical_id(self, mini_opennc: None) -> None:
        t = resolve_target("NGC 224")
        assert isinstance(t, DeepSkyTarget)
        assert t.canonical_id == "NGC 224"

    # ------------------------------------------------------------------
    # Unknown / unsupported names → TargetNotFoundError
    # ------------------------------------------------------------------

    def test_resolve_unknown_raises_target_not_found(self) -> None:
        with pytest.raises(TargetNotFoundError) as exc:
            resolve_target("Klingon Nebula")
        assert "Klingon Nebula" in str(exc.value)

    def test_rejects_empty_name(self) -> None:
        with pytest.raises(TargetNotFoundError):
            resolve_target("")

    def test_rejects_whitespace_only(self) -> None:
        with pytest.raises(TargetNotFoundError):
            resolve_target("   ")

    def test_rejects_planetary_target(self) -> None:
        """Planets are not in OpenNGC; TargetNotFoundError is raised."""
        with pytest.raises(TargetNotFoundError):
            resolve_target("Jupiter")

    def test_rejects_lunar_target(self) -> None:
        """Moon is not in OpenNGC; TargetNotFoundError is raised."""
        with pytest.raises(TargetNotFoundError):
            resolve_target("Moon")

    # ------------------------------------------------------------------
    # TargetNotFoundError attributes
    # ------------------------------------------------------------------

    def test_target_not_found_error_is_lookup_error(self) -> None:
        with pytest.raises(LookupError):
            resolve_target("Klingon Nebula")

    def test_target_not_found_error_name_attribute(self) -> None:
        try:
            resolve_target("Klingon Nebula")
        except TargetNotFoundError as exc:
            assert exc.name == "Klingon Nebula"
        else:
            pytest.fail("Expected TargetNotFoundError")
