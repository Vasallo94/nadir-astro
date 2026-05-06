"""Resolve human-readable target names to Target objects.

Sprint 2 v0 supports only solar names. Lunar/planetary land in Sprint 2.5
via astropy.coordinates.get_body; deep-sky lands in Sprint 3 Task 10 with
OpenNGC lookup.
"""

from __future__ import annotations

from nadir.core.schemas import SolarTarget, Target

_SOLAR_ALIASES: frozenset[str] = frozenset({"sun", "sol"})


def resolve_target(name: str) -> Target:
    """Resolve a human-readable name (case-insensitive) to a Target.

    Args:
        name: Target name, e.g. ``"Sun"``, ``"sol"``. Whitespace is stripped.

    Returns:
        A :class:`Target` for the recognised name.

    Raises:
        ValueError: If the name is empty or not in the v0 built-in catalogue.
            The message indicates which Sprint adds the missing target type.
    """
    key = name.strip().lower()
    if key in _SOLAR_ALIASES:
        return SolarTarget()
    supported = ", ".join(sorted(_SOLAR_ALIASES))
    raise ValueError(
        f"Target {name!r} not recognised. Sprint 2 v0 supports: "
        f"{supported}. Lunar / planetary arrive in Sprint 2.5; deep-sky in "
        f"Sprint 3 Task 10."
    )
