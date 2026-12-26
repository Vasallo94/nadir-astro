"""Filter resolution and target/filter compatibility semantics for planning."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from nadir.core.schemas import DeepSkyTarget, DSOSubtype
from nadir.profile import store
from nadir.profile.schemas import FilterBand, FilterEntry, FilterType

_EMISSION_BANDS: frozenset[FilterBand] = frozenset({"ha", "hb", "oiii", "sii"})
_CLUSTER_TARGETS: frozenset[DSOSubtype] = frozenset({
    "open_cluster",
    "globular_cluster",
})


@dataclass(frozen=True)
class ResolvedFilter:
    """A planner-ready filter spec from the profile store, builtins, or fallback."""

    slug: str
    name: str
    filter_type: FilterType
    bands: tuple[FilterBand, ...]
    bandwidth_nm: float | None = None


_BUILTIN_FILTERS: dict[str, ResolvedFilter] = {
    "dual-band": ResolvedFilter(
        slug="dual-band",
        name="Dual-band",
        filter_type="dual-band",
        bands=("ha", "oiii"),
    ),
    "duoband": ResolvedFilter(
        slug="dual-band",
        name="Dual-band",
        filter_type="dual-band",
        bands=("ha", "oiii"),
    ),
    "tri-band": ResolvedFilter(
        slug="tri-band",
        name="Tri-band",
        filter_type="dual-band",
        bands=("ha", "hb", "oiii"),
    ),
    "uv-ir-cut": ResolvedFilter(
        slug="uv-ir-cut",
        name="UV/IR Cut",
        filter_type="broadband",
        bands=(),
    ),
    "l-pro": ResolvedFilter(
        slug="l-pro",
        name="L-Pro",
        filter_type="light-pollution",
        bands=(),
    ),
    "ha": ResolvedFilter(
        slug="ha",
        name="Hydrogen-alpha",
        filter_type="narrowband",
        bands=("ha",),
    ),
    "h-alpha": ResolvedFilter(
        slug="ha",
        name="Hydrogen-alpha",
        filter_type="narrowband",
        bands=("ha",),
    ),
    "oiii": ResolvedFilter(
        slug="oiii",
        name="OIII",
        filter_type="narrowband",
        bands=("oiii",),
    ),
    "sii": ResolvedFilter(
        slug="sii",
        name="SII",
        filter_type="narrowband",
        bands=("sii",),
    ),
}


def resolve_filter_specs(filters: list[str]) -> tuple[ResolvedFilter, ...]:
    """Resolve filter slugs to planner specs.

    Saved profile filters win over builtin aliases. Unknown values remain
    usable as ``other`` filters so planning can stay deterministic.
    """
    if not filters:
        return ()
    saved_filters = store.load_filters()
    return tuple(_resolve_filter_spec(value, saved_filters) for value in filters)


def filter_score_adjustment(
    target: DeepSkyTarget,
    filters: list[str],
) -> tuple[float, list[str], list[str]]:
    """Return score adjustment, reasons, and warnings for target/filter fit."""
    if not filters:
        return 0.0, [], []

    specs = resolve_filter_specs(filters)
    return filter_score_adjustment_for_specs(target, specs)


def filter_score_adjustment_for_specs(
    target: DeepSkyTarget,
    specs: Sequence[ResolvedFilter],
) -> tuple[float, list[str], list[str]]:
    """Return target/filter fit adjustment for already-resolved filter specs."""
    emission_specs = [spec for spec in specs if _is_emission_filter(spec)]
    if not emission_specs:
        return 0.0, [], []

    reasons: list[str] = []
    warnings: list[str] = []
    primary = emission_specs[0]

    if target.subtype == "emission_nebula":
        reasons.append(
            f"{primary.slug} filter emphasizes emission nebula signal "
            f"({_format_bands(primary.bands)})."
        )
        return 6.0, reasons, warnings

    if target.subtype in {"planetary_nebula", "supernova_remnant"}:
        reasons.append(
            f"{primary.slug} filter helps isolate strong emission lines "
            f"for this {target.subtype.replace('_', ' ')}."
        )
        return 4.0, reasons, warnings

    if target.subtype == "galaxy":
        warnings.append(
            "Emission filters can suppress broadband galaxy continuum; "
            "galaxies usually prefer luminance or broadband filters."
        )
        return -3.0, reasons, warnings

    if target.subtype in _CLUSTER_TARGETS:
        warnings.append(
            "Emission filters can dim stellar cluster light; clusters usually "
            "prefer broadband filters."
        )
        return -1.5, reasons, warnings

    return 0.0, reasons, warnings


def _resolve_filter_spec(
    value: str,
    saved_filters: dict[str, FilterEntry],
) -> ResolvedFilter:
    slug = value.strip().lower()
    if slug in saved_filters:
        return _from_filter_entry(saved_filters[slug])
    if slug in _BUILTIN_FILTERS:
        return _BUILTIN_FILTERS[slug]
    return ResolvedFilter(
        slug=slug,
        name=value.strip() or "Unknown filter",
        filter_type="other",
        bands=(),
    )


def _from_filter_entry(entry: FilterEntry) -> ResolvedFilter:
    return ResolvedFilter(
        slug=entry.slug,
        name=entry.name,
        filter_type=entry.filter_type,
        bands=tuple(entry.bands),
        bandwidth_nm=entry.bandwidth_nm,
    )


def _is_emission_filter(spec: ResolvedFilter) -> bool:
    return (
        spec.filter_type in {"dual-band", "narrowband"}
        and bool(_EMISSION_BANDS.intersection(spec.bands))
    )


def _format_bands(bands: tuple[FilterBand, ...]) -> str:
    return "/".join(bands).upper()
