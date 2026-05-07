"""Physical formulas for deriving target metrics from catalog data.

Surface brightness formula uses semi-axes (standard astronomy convention):
    area_arcsec2 = pi * (major/2 * 60) * (minor/2 * 60)

This gives the correct effective area of an ellipse where major/minor are
full angular extents in arcmin.  Using the full extents (pi * a * b) would
overestimate the area by 4x, producing values ~1.5 mag too faint.

Spec note: the design spec's literal formula uses full extents (pi * a * b)
and its per-target μ table (M 33 ~23.5, NGC 7000 ~23.6, etc.) was hand-
written without re-deriving from the formula.  Both have been corrected here:
the formula uses semi-axes, and the per-target test ranges in
``tests/test_scoring_derived.py`` are tightened around the actual computed
values (M 33 ~22.95 ∈ [22.8, 23.2]; NGC 7000 ~22.83 ∈ [22.6, 23.1]).  Spec
markdown reconciliation is a Sprint 3 follow-up.
"""

from __future__ import annotations

import math

from nadir.core.schemas import DeepSkyTarget
from nadir.core.scoring.schemas import DerivedTargetMetrics
from nadir.planner.schemas import ObservingMode

__all__ = [
    "derive_best_modes",
    "derive_metrics",
    "derive_min_aperture_visual_mm",
    "derive_moonlight_sensitivity",
    "surface_brightness",
]


def surface_brightness(
    mag_v: float | None,
    major_arcmin: float | None,
    minor_arcmin: float | None,
) -> float | None:
    """Compute surface brightness in mag/arcsec².

    Uses the semi-axes convention: major_arcmin and minor_arcmin are treated
    as full angular extents; the effective ellipse area uses (extent/2) for
    each axis.

    Args:
        mag_v: Visual magnitude of the object.
        major_arcmin: Major axis in arcminutes (full extent).
        minor_arcmin: Minor axis in arcminutes (full extent).  If ``None``,
            the major axis is used (assumes a circular source).

    Returns:
        Surface brightness in mag/arcsec², or ``None`` if inputs are
        insufficient.
    """
    if mag_v is None or major_arcmin is None:
        return None
    minor = minor_arcmin if minor_arcmin is not None else major_arcmin
    # Semi-axes in arcseconds
    a_arcsec = (major_arcmin / 2.0) * 60.0
    b_arcsec = (minor / 2.0) * 60.0
    area_arcsec2 = math.pi * a_arcsec * b_arcsec
    return mag_v + 2.5 * math.log10(area_arcsec2)


def derive_moonlight_sensitivity(surface_brightness_val: float | None) -> float:
    """Map surface brightness to a moonlight sensitivity score in [0, 1].

    Higher score = more sensitive to moonlight (fainter surface brightness).
    Returns 0.6 when surface brightness is unknown.

    Args:
        surface_brightness_val: Surface brightness in mag/arcsec², or ``None``.

    Returns:
        Sensitivity in [0.1, 1.0].
    """
    if surface_brightness_val is None:
        return 0.6
    return max(0.1, min(1.0, (surface_brightness_val - 20.0) / 4.0))


def derive_min_aperture_visual_mm(
    mag_v: float | None, surface_brightness_val: float | None
) -> float:
    """Estimate minimum aperture in mm for a satisfying visual observation.

    Args:
        mag_v: Visual magnitude of the object.
        surface_brightness_val: Surface brightness in mag/arcsec², or ``None``.

    Returns:
        Recommended minimum aperture in mm (never below 60 mm).
    """
    if mag_v is None:
        return 60.0
    point_aperture: float = 10 ** (mag_v / 5.0)
    if surface_brightness_val is not None and surface_brightness_val > 22.5:
        extended_aperture: float = 80.0 * (1.4 ** ((surface_brightness_val - 22.5) / 0.5))
        return max(60.0, point_aperture, extended_aperture)
    return max(60.0, point_aperture)


def derive_best_modes(
    mag_v: float | None,
    angular_size_major_arcmin: float | None,
    surface_brightness_val: float | None,
) -> frozenset[ObservingMode]:
    """Determine the best observing modes for a target.

    Args:
        mag_v: Visual magnitude.
        angular_size_major_arcmin: Major axis in arcminutes (full extent).
        surface_brightness_val: Surface brightness in mag/arcsec², or ``None``.

    Returns:
        Frozenset of applicable :data:`ObservingMode` values.  Falls back to
        ``frozenset({"imaging"})`` when neither visual nor imaging conditions
        are met.
    """
    modes: set[ObservingMode] = set()
    if angular_size_major_arcmin is not None and angular_size_major_arcmin > 0.3:
        modes.add("imaging")
    if (mag_v is not None and mag_v < 8.5) or (
        surface_brightness_val is not None and surface_brightness_val < 22.0
    ):
        modes.add("visual")
    return frozenset(modes) or frozenset({"imaging"})


def derive_metrics(target: DeepSkyTarget) -> DerivedTargetMetrics:
    """Compute all derived metrics from physical catalog data.

    Args:
        target: A :class:`~nadir.core.schemas.DeepSkyTarget` from the catalog.

    Returns:
        A frozen :class:`~nadir.core.scoring.schemas.DerivedTargetMetrics`.
    """
    sb = surface_brightness(
        target.magnitude_v,
        target.angular_size_major_arcmin,
        target.angular_size_minor_arcmin,
    )
    return DerivedTargetMetrics(
        surface_brightness_mag_arcsec2=sb,
        moonlight_sensitivity=derive_moonlight_sensitivity(sb),
        recommended_min_aperture_mm=derive_min_aperture_visual_mm(target.magnitude_v, sb),
        best_for_modes=derive_best_modes(
            target.magnitude_v, target.angular_size_major_arcmin, sb
        ),
    )
