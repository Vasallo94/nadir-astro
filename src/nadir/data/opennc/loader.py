"""OpenNGC catalog loader.

Parses the bundled ``opennc.csv`` CSV file on first call and caches the result
for the process lifetime.  Exposes a :func:`lookup_opennc` helper that handles
case-insensitive, spacing-normalised queries so that "M31", "M 31", and
"Messier 31" all resolve to the same :class:`OpenNGCEntry`.

Schema notes
------------
* ``canonical_id`` is always the NGC/IC identifier (e.g. ``"NGC 224"``).
  The one exception is M 45 (Pleiades), which has no NGC number; there
  ``canonical_id = "M 45"``.
* ``aliases_in_catalog`` is a tuple of alternate names (e.g. ``("M 31",
  "Messier 31")``).  The ``load_opennc`` return dict contains keys for every
  alias and the canonical_id, all pointing at the same entry.
* ``DSOSubtype`` is defined here temporarily and will be promoted to
  ``nadir.core.schemas`` in Sprint 3 Task 7.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from importlib.resources import files
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

# ---------------------------------------------------------------------------
# Type alias — promoted to core.schemas in Task 7
# ---------------------------------------------------------------------------

DSOSubtype = Literal[
    "galaxy",
    "open_cluster",
    "globular_cluster",
    "emission_nebula",
    "planetary_nebula",
    "reflection_nebula",
    "dark_nebula",
    "double_star",
    "asterism",
    "supernova_remnant",
    "other",
]

_VALID_SUBTYPES: frozenset[str] = frozenset(get_args(DSOSubtype))

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------


class OpenNGCEntry(BaseModel):
    """One row in the OpenNGC catalog (frozen Pydantic model)."""

    id: str
    canonical_id: str
    aliases_in_catalog: tuple[str, ...]
    object_type: DSOSubtype
    ra_deg: float
    dec_deg: float
    magnitude_v: float | None
    angular_size_major_arcmin: float | None
    angular_size_minor_arcmin: float | None
    position_angle_deg: float | None
    constellation: str | None

    model_config = ConfigDict(frozen=True)


# ---------------------------------------------------------------------------
# Module-level path — tests can monkeypatch this before calling load_opennc()
# ---------------------------------------------------------------------------

_OPENNC_PATH = files("nadir.data.opennc") / "opennc.csv"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_optional_float(value: str, *, field: str = "") -> float | None:
    stripped = value.strip()
    if stripped == "":
        return None
    try:
        return float(stripped)
    except ValueError as e:
        raise ValueError(f"invalid float in {field!r}: {stripped!r}") from e


def _parse_optional_str(value: str) -> str | None:
    stripped = value.strip()
    return stripped if stripped else None


def _coerce_subtype(raw: str) -> DSOSubtype:
    """Map the CSV ``object_type`` value to a valid DSOSubtype.

    Unknown values are mapped to ``"other"`` rather than raising so that
    new object types in future OpenNGC releases don't break the loader.
    """
    stripped = raw.strip()
    return stripped if stripped in _VALID_SUBTYPES else "other"  # type: ignore[return-value]


def _normalise_query(query: str) -> str:
    """Normalise a user query for lookup.

    Rules:
    * lower-case
    * strip leading/trailing whitespace
    * collapse runs of whitespace to a single space
    * ``"messier 31"`` → ``"m 31"`` (translate Messier prefix to M)
    * ``"m31"`` → ``"m 31"`` (insert space after a leading 'M'/'NGC'/'IC' prefix
      when immediately followed by digits)
    """
    q = " ".join(query.lower().split())
    # "messier 31" → "m 31"
    q = re.sub(r"^messier\s+(\d+)$", r"m \1", q)
    # "m31" → "m 31", "ngc224" → "ngc 224", "ic434" → "ic 434"
    q = re.sub(r"^(m|ngc|ic)(\d)", r"\1 \2", q)
    return q


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def load_opennc() -> dict[str, OpenNGCEntry]:
    """Parse the bundled OpenNGC CSV and return a lookup dict.

    The dict is keyed by every searchable name: ``canonical_id`` and all
    aliases, preserving original casing (e.g. ``"NGC 224"``).
    For case-insensitive lookup use :func:`lookup_opennc`.

    Returns:
        Mapping from original-case name → :class:`OpenNGCEntry`.

    Raises:
        RuntimeError: If the bundled CSV is empty (Sprint 3 Task 4 has not
            yet populated it).
        ValueError: If a row cannot be parsed.
    """
    path = str(_OPENNC_PATH)

    entries: list[OpenNGCEntry] = []

    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_aliases = row["aliases"].strip()
            aliases: tuple[str, ...] = (
                tuple(a.strip() for a in raw_aliases.split("|") if a.strip())
                if raw_aliases
                else ()
            )
            canonical = row["canonical_id"].strip()
            entry = OpenNGCEntry(
                id=canonical,
                canonical_id=canonical,
                aliases_in_catalog=aliases,
                object_type=_coerce_subtype(row["object_type"]),
                ra_deg=float(row["ra_deg"]),
                dec_deg=float(row["dec_deg"]),
                magnitude_v=_parse_optional_float(
                    row["magnitude_v"], field="magnitude_v"
                ),
                angular_size_major_arcmin=_parse_optional_float(
                    row["major_arcmin"], field="major_arcmin"
                ),
                angular_size_minor_arcmin=_parse_optional_float(
                    row["minor_arcmin"], field="minor_arcmin"
                ),
                position_angle_deg=_parse_optional_float(
                    row["position_angle_deg"], field="position_angle_deg"
                ),
                constellation=_parse_optional_str(row["constellation"]),
            )
            entries.append(entry)

    if not entries:
        raise RuntimeError(
            "nadir.data.opennc/opennc.csv is empty — "
            "Sprint 3 Task 4 has not yet populated the catalog."
        )

    result: dict[str, OpenNGCEntry] = {}
    for entry in entries:
        result[entry.canonical_id] = entry
        for alias in entry.aliases_in_catalog:
            result[alias] = entry

    return result


@lru_cache(maxsize=1)
def _load_opennc_lowercase() -> dict[str, OpenNGCEntry]:
    """Return a lowercase-keyed view of the catalog for case-insensitive lookup.

    Built once from :func:`load_opennc` and cached independently.
    """
    return {k.lower(): v for k, v in load_opennc().items()}


def lookup_opennc(query: str) -> OpenNGCEntry | None:
    """Case-insensitive, spacing-normalised lookup into the OpenNGC catalog.

    Normalises ``"M31"``, ``"M 31"``, and ``"Messier 31"`` to the same entry.

    Args:
        query: Target name or alias (e.g. ``"M 31"``, ``"NGC 224"``, ``"m31"``).

    Returns:
        The matching :class:`OpenNGCEntry`, or ``None`` if not found.
    """
    catalog = _load_opennc_lowercase()
    key = _normalise_query(query)
    return catalog.get(key)
