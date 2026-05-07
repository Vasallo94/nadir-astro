"""Resolve human-readable target names to Target objects.

Sprint 2 v0 supports only solar names.
Sprint 3 Task 10 adds OpenNGC + folk-name alias resolution, returning the
discriminated union ``Target | TargetGroup``.

Resolution order
----------------
1. Solar built-ins (``"sun"``, ``"sol"``).
2. Folk-name aliases (``nadir.data.aliases``); single-member aliases return a
   :class:`DeepSkyTarget`, multi-member aliases return a :class:`TargetGroup`.
3. Direct OpenNGC lookup (``"M 31"``, ``"NGC 224"``, ``"IC 434"`` …).
4. :class:`TargetNotFoundError` raised with the original name.
"""

from __future__ import annotations

from nadir.core.schemas import DeepSkyTarget, SolarTarget, TargetGroup
from nadir.data.aliases import lookup_alias
from nadir.data.opennc.loader import OpenNGCEntry, load_opennc, lookup_opennc

# ---------------------------------------------------------------------------
# Public exception
# ---------------------------------------------------------------------------


class TargetNotFoundError(LookupError):
    """Raised when a target name cannot be resolved via any built-in or catalog.

    Attributes:
        name: The original name that was looked up.
    """

    def __init__(self, name: str) -> None:
        super().__init__(
            f"Target {name!r} not found in solar built-ins, aliases, or OpenNGC."
        )
        self.name = name


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


_SOLAR_ALIASES: frozenset[str] = frozenset({"sun", "sol"})


def _pick_display_name(canonical_id: str, aliases: tuple[str, ...]) -> str:
    """Return the most user-friendly display name for an OpenNGC entry.

    Preference order: Messier alias (e.g. "M 31") -> first alias as written -> canonical_id.
    Stable across catalog refreshes regardless of alias-column ordering.
    """
    messier = [a for a in aliases if a.startswith("M ") and a[2:].split()[0].isdigit()]
    if messier:
        return min(messier, key=len)  # shortest, e.g. "M 31" over "Messier 31"
    if aliases:
        return aliases[0]
    return canonical_id


def _target_from_opennc(canonical_id: str) -> DeepSkyTarget:
    """Build a :class:`DeepSkyTarget` from a canonical OpenNGC ID.

    Args:
        canonical_id: The canonical ID (e.g. ``"NGC 224"``).  A ``KeyError``
            here indicates a real bug — an alias entry references an ID that
            is not in the catalog.

    Returns:
        A frozen :class:`DeepSkyTarget`.
    """
    entries: dict[str, OpenNGCEntry] = load_opennc()
    entry = entries[canonical_id]

    name = _pick_display_name(entry.canonical_id, entry.aliases_in_catalog)
    return DeepSkyTarget(
        name=name,
        canonical_id=entry.canonical_id,
        subtype=entry.object_type,
        ra_deg=entry.ra_deg,
        dec_deg=entry.dec_deg,
        magnitude_v=entry.magnitude_v,
        angular_size_major_arcmin=entry.angular_size_major_arcmin,
        angular_size_minor_arcmin=entry.angular_size_minor_arcmin,
        position_angle_deg=entry.position_angle_deg,
        constellation=entry.constellation,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


# Narrowed to v0-supported concrete types. Widen to ``Target | TargetGroup``
# when Sprint 4 lands lunar/planetary resolution (LunarTarget, PlanetaryTarget).
def resolve_target(name: str) -> SolarTarget | DeepSkyTarget | TargetGroup:
    """Resolve a human-readable name to a :class:`Target` or :class:`TargetGroup`.

    Args:
        name: Target name, e.g. ``"Sun"``, ``"M 31"``, ``"Leo Triplet"``.
            Whitespace is stripped internally.

    Returns:
        A :class:`SolarTarget`, :class:`DeepSkyTarget`, or :class:`TargetGroup`.

    Raises:
        TargetNotFoundError: If the name cannot be resolved via solar built-ins,
            folk-name aliases, or the OpenNGC catalog.
    """
    # 1. Solar built-ins
    key = name.strip().lower()
    if key in _SOLAR_ALIASES:
        return SolarTarget()

    # 2. Folk-name aliases (case-insensitive; lookup_alias does its own
    #    normalisation so we pass the original name rather than `key`).
    alias = lookup_alias(name)
    if alias is not None:
        members = tuple(_target_from_opennc(oid) for oid in alias.members)
        if len(members) == 1:
            return members[0]
        return TargetGroup(name=alias.display_name, members=members)

    # 3. Direct OpenNGC lookup (normalises "M31" → "M 31", etc.)
    entry = lookup_opennc(name)
    if entry is not None:
        return _target_from_opennc(entry.canonical_id)

    raise TargetNotFoundError(name)
