"""Tests for nadir.core.eclipse against the 2026-08-12 total solar eclipse.

Reference facts used as known-good anchors, all independent of this code:

* Published Ponferrada circumstances from timeanddate.com provide contact times,
  totality duration, and solar altitude with stated few-second timing accuracy.
* Madrid sits just outside the path and sees a very deep partial (>99%).
* A geometric overlap below the horizon is not observable.

Each site costs ~0.6 s of ephemeris, so the circumstances are computed once
per site in module-scoped fixtures and asserted many times.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.eclipse import compute_eclipse_circumstances, rank_sites
from nadir.core.eclipse_schemas import EclipseCircumstances, SiteRanking
from nadir.core.schemas import Location

_ECLIPSE_DAY = datetime(2026, 8, 12, tzinfo=UTC)

_PONFERRADA = Location(name="Ponferrada", latitude=42.546, longitude=-6.591, elevation_m=540)
_PEDRALBA = Location(
    name="Pedralba de la Pradería", latitude=42.0244, longitude=-6.6921, elevation_m=950
)
_MADRID = Location(name="Madrid", latitude=40.4168, longitude=-3.7038, elevation_m=650)
_MALLORCA = Location(name="Mallorca", latitude=39.57, longitude=2.65, elevation_m=0)
_SYDNEY = Location(name="Sydney", latitude=-33.87, longitude=151.21, elevation_m=20)
_NIGHT_SITE = Location(name="Night site", latitude=40.0, longitude=30.0, elevation_m=0)

# https://www.timeanddate.com/eclipse/in/spain/ponferrada?iso=20260812
# The source states that C1/C4/MAX are accurate within a few seconds.  Nadir's
# simpler non-Besselian model gets a wider 15 s planning tolerance.
_PONFERRADA_REFERENCE = {
    "first_contact": datetime(2026, 8, 12, 17, 32, 43, tzinfo=UTC),
    "second_contact": datetime(2026, 8, 12, 18, 28, 45, tzinfo=UTC),
    "maximum": datetime(2026, 8, 12, 18, 29, 28, tzinfo=UTC),
    "third_contact": datetime(2026, 8, 12, 18, 30, 11, tzinfo=UTC),
    "fourth_contact": datetime(2026, 8, 12, 19, 22, 36, tzinfo=UTC),
}


@pytest.fixture(scope="module")
def ranked() -> list[SiteRanking]:
    """Rank the three Iberian sites once; every test below reads from this.

    One shared pass keeps the whole module near 3 s of ephemeris instead of
    recomputing per test.
    """
    return rank_sites([_MADRID, _MALLORCA, _PEDRALBA, _PONFERRADA], _ECLIPSE_DAY)


@pytest.fixture(scope="module")
def by_name(ranked: list[SiteRanking]) -> dict[str, EclipseCircumstances]:
    return {r.circumstances.location.name: r.circumstances for r in ranked}


@pytest.fixture(scope="module")
def ponferrada(by_name: dict[str, EclipseCircumstances]) -> EclipseCircumstances:
    return by_name["Ponferrada"]


@pytest.fixture(scope="module")
def pedralba(by_name: dict[str, EclipseCircumstances]) -> EclipseCircumstances:
    return by_name["Pedralba de la Pradería"]


@pytest.fixture(scope="module")
def madrid(by_name: dict[str, EclipseCircumstances]) -> EclipseCircumstances:
    return by_name["Madrid"]


@pytest.fixture(scope="module")
def sydney() -> EclipseCircumstances:
    return compute_eclipse_circumstances(_SYDNEY, _ECLIPSE_DAY)


class TestTotalSite:
    def test_is_total_inside_the_path(self, ponferrada: EclipseCircumstances) -> None:
        assert ponferrada.is_total
        assert not ponferrada.is_annular

    def test_totality_lasts_between_one_and_two_minutes(
        self, ponferrada: EclipseCircumstances
    ) -> None:
        """Northern Spain gets a short totality; the path maximum is ~2m18s."""
        assert ponferrada.central_duration_s is not None
        assert 30 < ponferrada.central_duration_s < 140

    def test_moon_is_larger_than_the_sun(self, ponferrada: EclipseCircumstances) -> None:
        assert ponferrada.moon_sun_radius_ratio > 1.0

    def test_disk_fully_covered_at_maximum(
        self, ponferrada: EclipseCircumstances
    ) -> None:
        assert ponferrada.obscuration == pytest.approx(1.0)
        assert ponferrada.magnitude > 1.0

    def test_contacts_are_ordered(self, ponferrada: EclipseCircumstances) -> None:
        c = ponferrada
        assert c.first_contact and c.second_contact and c.third_contact and c.fourth_contact
        assert (
            c.first_contact.when
            < c.second_contact.when
            <= c.maximum.when
            <= c.third_contact.when
            < c.fourth_contact.when
        )

    def test_partial_phase_lasts_about_two_hours(
        self, ponferrada: EclipseCircumstances
    ) -> None:
        assert ponferrada.partial_duration_s is not None
        assert 90 * 60 < ponferrada.partial_duration_s < 150 * 60

    def test_sun_is_low_in_the_west(self, ponferrada: EclipseCircumstances) -> None:
        """Totality happens near sunset here — the reason horizon matters."""
        assert 0 < ponferrada.maximum.sun_altitude_deg < 20
        assert 250 < ponferrada.maximum.sun_azimuth_deg < 300

    def test_headline_mentions_totality(self, ponferrada: EclipseCircumstances) -> None:
        assert ponferrada.is_visible
        assert "TOTAL" in ponferrada.headline

    def test_matches_published_ponferrada_circumstances(
        self, ponferrada: EclipseCircumstances
    ) -> None:
        for field, expected in _PONFERRADA_REFERENCE.items():
            contact = getattr(ponferrada, field)
            assert contact is not None
            assert abs((contact.when - expected).total_seconds()) <= 15
        assert ponferrada.central_duration_s == pytest.approx(86, abs=5)
        assert ponferrada.maximum.sun_altitude_deg == pytest.approx(10.4, abs=0.5)


class TestPartialSite:
    def test_madrid_is_outside_the_path(self, madrid: EclipseCircumstances) -> None:
        """Madrid famously misses totality by a hair."""
        assert not madrid.is_total
        assert madrid.second_contact is None
        assert madrid.third_contact is None
        assert madrid.central_duration_s is None

    def test_madrid_still_sees_a_deep_partial(self, madrid: EclipseCircumstances) -> None:
        assert 0.98 < madrid.magnitude < 1.0
        assert madrid.obscuration > 0.98

    def test_partial_contacts_exist(self, madrid: EclipseCircumstances) -> None:
        assert madrid.first_contact is not None
        assert madrid.fourth_contact is not None

    def test_headline_never_rounds_up_to_a_full_disk(
        self, madrid: EclipseCircumstances
    ) -> None:
        """A 99.97% partial must not print as '100.0%'."""
        assert "100.0%" not in madrid.headline
        assert "partial" in madrid.headline


class TestNoEclipse:
    def test_sydney_sees_nothing(self, sydney: EclipseCircumstances) -> None:
        assert sydney.magnitude == 0.0
        assert sydney.obscuration == 0.0
        assert not sydney.is_total
        assert sydney.first_contact is None
        assert sydney.fourth_contact is None

    def test_maximum_is_still_reported(self, sydney: EclipseCircumstances) -> None:
        """Closest approach is always populated, so the caller can see how far off."""
        assert sydney.maximum.when.date() == _ECLIPSE_DAY.date()

    def test_headline_says_so(self, sydney: EclipseCircumstances) -> None:
        assert "no eclipse" in sydney.headline


class TestBelowHorizon:
    def test_geometric_overlap_is_reported_as_not_visible(self) -> None:
        circumstances = compute_eclipse_circumstances(_NIGHT_SITE, _ECLIPSE_DAY)
        assert circumstances.magnitude > 0
        assert circumstances.maximum.sun_altitude_deg < 0
        assert not circumstances.is_visible
        assert "not visible" in circumstances.headline

    def test_visible_partial_outranks_nighttime_overlap(self) -> None:
        ranked = rank_sites([_NIGHT_SITE, _MADRID], _ECLIPSE_DAY)
        assert ranked[0].circumstances.location.name == "Madrid"
        assert ranked[0].circumstances.is_visible


class TestRanking:
    def test_longer_totality_ranks_first(
        self, ponferrada: EclipseCircumstances, pedralba: EclipseCircumstances
    ) -> None:
        """Pedralba is nearer the southern edge, so it must rank below."""
        assert pedralba.central_duration_s is not None
        assert ponferrada.central_duration_s is not None
        assert pedralba.central_duration_s < ponferrada.central_duration_s

    def test_rank_sites_orders_and_numbers(self, ranked: list[SiteRanking]) -> None:
        assert [r.rank for r in ranked] == [1, 2, 3, 4]
        assert ranked[0].circumstances.location.name == "Ponferrada"
        assert ranked[-1].circumstances.location.name == "Madrid"

    def test_solar_altitude_beats_a_few_extra_seconds_of_totality(
        self, ranked: list[SiteRanking]
    ) -> None:
        names = [entry.circumstances.location.name for entry in ranked]
        assert names.index("Ponferrada") < names.index("Mallorca")

    def test_duration_decides_when_the_sun_is_high(self) -> None:
        """On 2 August 2027 Málaga's Sun is 1° higher but Ceuta gets 3 more minutes."""
        malaga = Location(name="Málaga", latitude=36.721, longitude=-4.421, elevation_m=0)
        ceuta = Location(name="Ceuta", latitude=35.889, longitude=-5.316, elevation_m=0)
        ranked = rank_sites([malaga, ceuta], datetime(2027, 8, 2, tzinfo=UTC))
        assert [r.circumstances.location.name for r in ranked] == ["Ceuta", "Málaga"]

    def test_totality_outranks_any_partial(self, ranked: list[SiteRanking]) -> None:
        """A 99.9% partial must never outrank a site with real totality."""
        totals = [r.rank for r in ranked if r.circumstances.is_total]
        partials = [r.rank for r in ranked if not r.circumstances.is_total]
        assert max(totals) < min(partials)


class TestInputContract:
    def test_rejects_naive_datetime(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            compute_eclipse_circumstances(_MADRID, datetime(2026, 8, 12))


class TestQuietDay:
    def test_no_eclipse_on_an_ordinary_date(self) -> None:
        quiet = compute_eclipse_circumstances(_MADRID, datetime(2026, 8, 20, tzinfo=UTC))
        assert quiet.magnitude == 0.0
        assert quiet.first_contact is None
