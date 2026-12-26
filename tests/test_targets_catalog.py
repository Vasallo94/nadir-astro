"""Tests for nadir.core.targets.catalog."""

from __future__ import annotations

import pytest

from nadir.core.schemas import DeepSkyTarget, SolarTarget, TargetGroup
from nadir.core.targets import TargetNotFoundError, resolve_target
from nadir.core.targets.catalog import _pick_display_name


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


class TestPickDisplayName:
    """Unit tests for the module-private _pick_display_name helper."""

    def test_messier_alias_wins_over_non_messier(self) -> None:
        """Messier alias should be preferred over other aliases."""
        result = _pick_display_name("NGC 224", ("Messier 31", "M 31", "Other"))
        assert result == "M 31"

    def test_shortest_messier_alias_chosen(self) -> None:
        """When multiple Messier-style aliases exist, the shortest is returned."""
        result = _pick_display_name("NGC 224", ("M 31", "M 031"))
        assert result == "M 31"

    def test_fallback_to_first_alias_when_no_messier(self) -> None:
        """When there is no Messier alias, first alias is returned."""
        result = _pick_display_name("NGC 224", ("NGC 224", "Andromeda"))
        assert result == "NGC 224"

    def test_fallback_to_canonical_id_when_no_aliases(self) -> None:
        """When aliases tuple is empty, canonical_id is returned."""
        result = _pick_display_name("NGC 224", ())
        assert result == "NGC 224"

    def test_non_messier_m_prefix_ignored(self) -> None:
        """'M ' prefix with non-digit after space is not treated as Messier."""
        result = _pick_display_name("NGC 1", ("M Nope",))
        assert result == "M Nope"  # falls through to first-alias fallback


@pytest.mark.parametrize(("name", "canonical"), [
    ("Horsehead Nebula", "B 33"), ("Cabeza de Caballo", "B 33"),
    ("B33", "B 33"), ("Barnard 33", "B 33"), ("IC434", "IC 434"),
    ("NGC2244", "NGC 2244"), ("Rosette Cluster", "NGC 2244"),
    ("Nebulosa de la Roseta", "NGC 2237"), ("Rosette Nebula", "NGC 2237"),
    ("California Nebula", "NGC 1499"), ("Flame Nebula", "NGC 2024"),
    ("Christmas Tree Cluster", "NGC 2264"), ("Pleyades", "M 45"),
    ("Nebulosa de Orión", "NGC 1976"), ("Galaxia de Andromeda", "NGC 224"),
])
def test_bundled_names(name: str, canonical: str) -> None:
    target = resolve_target(name)
    assert isinstance(target, DeepSkyTarget)
    assert target.canonical_id == canonical
