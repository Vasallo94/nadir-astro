"""Tests for nadir.profile.store.slugify."""

from __future__ import annotations

from nadir.profile.store import slugify


class TestSlugifyBasic:
    def test_lowercases_and_hyphenates(self) -> None:
        assert slugify("Newton 1200", set()) == "newton-1200"

    def test_strips_diacritics(self) -> None:
        assert slugify("Pedralba de la Pradería", set()) == "pedralba-praderia"

    def test_drops_brand_noise(self) -> None:
        assert slugify("ZWO ASI533MM Pro", set()) == "asi533mm-pro"
        assert slugify("Tele Vue Ethos 21", set()) == "ethos-21"
        assert slugify("Sky-Watcher EQ6-R", set()) == "eq6-r"
        assert slugify("Celestron C8 EdgeHD", set()) == "c8-edgehd"

    def test_collapses_repeated_hyphens(self) -> None:
        assert slugify("Newton --- 1200", set()) == "newton-1200"

    def test_trims_leading_trailing_hyphens(self) -> None:
        assert slugify("--Newton--", set()) == "newton"


class TestSlugifyFallbacks:
    def test_empty_after_filtering_falls_back(self) -> None:
        # Pure noise → "entity-1"
        result = slugify("ZWO", set(), kind="telescope")
        assert result == "telescope-1"

    def test_fallback_avoids_collision(self) -> None:
        existing = {"telescope-1", "telescope-2"}
        result = slugify("ZWO", existing, kind="telescope")
        assert result == "telescope-3"

    def test_whitespace_only_falls_back(self) -> None:
        """A name that is only whitespace falls back to {kind}-N."""
        result = slugify("   ", set(), kind="camera")
        assert result == "camera-1"


class TestSlugifyCollisions:
    def test_suffix_added_on_collision(self) -> None:
        existing = {"newton-1200"}
        assert slugify("Newton 1200", existing) == "newton-1200-2"

    def test_increments_until_free(self) -> None:
        existing = {"newton-1200", "newton-1200-2", "newton-1200-3"}
        assert slugify("Newton 1200", existing) == "newton-1200-4"
