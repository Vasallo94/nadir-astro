"""Candidate target selection from OpenNGC for the night-session planner.

Replaces the curated ``_CATALOG`` with a live filter over the full OpenNGC
catalog, scoped by declination reach, magnitude limit, and requested subtypes.

Season-aware ``showpiece`` sessions pull targets from the seasonal featured list
rather than from the full pre-filtering path.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from nadir.core.schemas import DeepSkyTarget, Equipment, Location
from nadir.core.targets.catalog import target_from_opennc
from nadir.data.featured import SeasonName, featured_for_season
from nadir.data.opennc.loader import load_opennc
from nadir.planner.schemas import SessionPreferences, TimeWindow

# ---------------------------------------------------------------------------
# Season helpers
# ---------------------------------------------------------------------------


def _catalog_season(window: TimeWindow) -> SeasonName:
    """Map the month to the catalog's northern calendar labels at all latitudes.

    The evening right ascension does not shift by 12 hours across the equator.
    Declination and the actual alt/az track determine local visibility.
    """
    month = window.start.month
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    if month in (9, 10, 11):
        return "autumn"
    return "winter"


# ---------------------------------------------------------------------------
# Core candidate generator
# ---------------------------------------------------------------------------


def _magnitude_limit(preferences: SessionPreferences, equipment: Equipment) -> float:
    """The visual aperture heuristic cannot bound photographic integration."""
    if preferences.mode == "imaging":
        return math.inf
    return 5.0 + 5.0 * math.log10(equipment.aperture_mm)


def _candidate_targets(
    preferences: SessionPreferences,
    location: Location,
    equipment: Equipment,
) -> Iterable[DeepSkyTarget]:
    """Yield DeepSkyTarget objects that pass pre-filtering for the session.

    Filters applied (in order):
    1. Declination reachability given the observer latitude and min altitude.
    2. Magnitude limit derived from aperture (entries without magnitude_v pass).
    3. Subtype filter if preferences.target_classes is non-empty.
    """
    # 1. Declination filter
    min_dec = location.latitude - 90.0 + preferences.min_altitude_deg
    max_dec = location.latitude + 90.0 - preferences.min_altitude_deg

    # 2. Magnitude limit: empirical formula gives reasonable DSO reach
    mag_limit = _magnitude_limit(preferences, equipment)

    # 3. Subtype filter
    subtypes = set(preferences.target_classes) if preferences.target_classes else None

    # Iterate only canonical IDs (aliases duplicate each entry in load_opennc)
    seen: set[str] = set()
    for entry in load_opennc().values():
        if entry.canonical_id in seen:
            continue
        seen.add(entry.canonical_id)

        if not (min_dec <= entry.dec_deg <= max_dec):
            continue
        if entry.magnitude_v is not None and entry.magnitude_v > mag_limit:
            continue
        if subtypes and entry.object_type not in subtypes:
            continue

        yield target_from_opennc(entry.canonical_id)


# ---------------------------------------------------------------------------
# Session-style-aware selector
# ---------------------------------------------------------------------------


def _candidates_for_session_style(
    preferences: SessionPreferences,
    location: Location,
    equipment: Equipment,
    window: TimeWindow,
) -> Iterable[DeepSkyTarget]:
    """Select candidate targets based on session style.

    * ``showpiece`` → iterate over seasonal featured list (both hemispheres).
    * All other styles → full pre-filter via :func:`_candidate_targets`.

    Targets that fail the declination or magnitude pre-filters are silently
    skipped even in the showpiece branch (they're in the featured list but
    might not be reachable from this location).
    """
    if preferences.session_style == "showpiece":
        season = _catalog_season(window)
        canonical_ids = featured_for_season(season)
        min_dec = location.latitude - 90.0 + preferences.min_altitude_deg
        max_dec = location.latitude + 90.0 - preferences.min_altitude_deg
        mag_limit = _magnitude_limit(preferences, equipment)
        subtypes = set(preferences.target_classes) if preferences.target_classes else None
        catalog = load_opennc()
        for cid in canonical_ids:
            entry = catalog.get(cid)
            if entry is None:
                # Featured ID not in catalog (edge case with mini fixture)
                continue
            if not (min_dec <= entry.dec_deg <= max_dec):
                continue
            if entry.magnitude_v is not None and entry.magnitude_v > mag_limit:
                continue
            if subtypes and entry.object_type not in subtypes:
                continue
            yield target_from_opennc(cid)
    else:
        yield from _candidate_targets(preferences, location, equipment)
