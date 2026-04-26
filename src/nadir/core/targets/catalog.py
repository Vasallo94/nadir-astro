"""Resolve human-readable target names to Target objects.

Sprint 2 v0 supports only solar names. Lunar/planetary land in Sprint 2.5
via astropy.coordinates.get_body; deep-sky lands in Sprint 3+ with a local
catalogue plus optional Sesame fallback through feeds/.
"""

from __future__ import annotations

from nadir.core.schemas import Target

_BUILT_IN: dict[str, Target] = {
    "sun": Target(name="Sun", type="solar"),
    "sol": Target(name="Sun", type="solar"),
}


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
    if key in _BUILT_IN:
        return _BUILT_IN[key]
    supported = ", ".join(sorted(_BUILT_IN.keys()))
    raise ValueError(
        f"Target {name!r} not recognised. Sprint 2 v0 supports: "
        f"{supported}. Lunar / planetary arrive in Sprint 2.5; deep-sky in "
        f"Sprint 3+."
    )
