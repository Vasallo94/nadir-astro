# Sprint 5 — Filters & Acquisition Plans Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add first-class filter profiles, filter-aware target scoring, and acquisition recommendations that can be translated directly into an ASIAIR-style plan.

**Architecture:** Keep `nadir.core` pure and add deterministic filter/acquisition logic under `nadir.planner`. Extend `nadir.profile` with `FilterEntry` persistence while keeping `SetupEntry.filters: list[str]` backwards-compatible. MCP remains a thin surface over profile CRUD, ranking, planning, and a new acquisition recommendation tool.

**Tech Stack:** Python 3.12 · Pydantic v2 frozen models · TOML profile store · FastMCP · pytest · ruff · mypy strict.

**Reference design:** `docs/design/2026-06-11-observing-reality-roadmap.md`

---

## File Map

### Create

| Path | Responsibility |
|---|---|
| `src/nadir/planner/filters.py` | Resolve string filters into typed `ResolvedFilter` specs and classify target/filter compatibility. |
| `src/nadir/planner/acquisition.py` | Build deterministic acquisition recommendations from target, equipment, filter, sky, and session duration. |
| `tests/profile/test_filters.py` | Profile schema/store tests for `FilterEntry`. |
| `tests/test_planner_filters.py` | Unit tests for filter resolution and target compatibility. |
| `tests/test_planner_acquisition.py` | Unit tests for exposure/frame/dither recommendations. |
| `tests/test_mcp_profile_filters.py` | MCP tests for save/remove/describe/resources around filters. |
| `tests/test_mcp_acquisition.py` | MCP tests for acquisition recommendation tool. |

### Modify

| Path | Changes |
|---|---|
| `src/nadir/profile/schemas.py` | Add `FilterEntry` and filter literal types. |
| `src/nadir/profile/store.py` | Add `load_filters`, `save_filter`, `remove_filter`; validate setup filter refs when possible. |
| `src/nadir/profile/resolve.py` | Keep returning string filters in `Equipment`, but validate saved setup filter slugs opportunistically. |
| `src/nadir/planner/schemas.py` | Add filter/acquisition schemas and attach acquisition recommendations to session plan items. |
| `src/nadir/planner/scoring.py` | Replace simple string-token `_filter_bonus` with `planner.filters` compatibility logic. |
| `src/nadir/planner/plan.py` | Include acquisition recommendations per scheduled target when mode is imaging. |
| `src/nadir/planner/service.py` | Pass equipment through plan assembly and expose acquisition helper. |
| `src/nadir/mcp/server.py` | Add filter CRUD, filter resources, `nadir_recommend_acquisition`; update capabilities/profile schemas. |
| `README.md` | Update Sprint 5 status/usage examples after implementation. |
| `docs/design/2026-06-11-observing-reality-roadmap.md` | Mark implemented subset and leave exclusions under Future. |

## Conventions

- One commit per task.
- Every task follows test red → implementation green → full checks.
- Always run before each commit:

```bash
uv run ruff check .
uv run mypy src tests
uv run pytest
```

- New Pydantic models use `model_config = ConfigDict(frozen=True, extra="forbid")`.
- Do not change `Equipment.filters: list[str]` in Sprint 5; profile filters enrich semantics without breaking existing APIs.
- Do not implement SQM import, light domes, mounts, guiding, or lunar/planetary features in this sprint.

---

## Task 1: Filter Profile Entity

**Files:**
- Modify: `src/nadir/profile/schemas.py`
- Modify: `src/nadir/profile/store.py`
- Test: `tests/profile/test_filters.py`

- [ ] **Step 1: Write failing schema/store tests**

Create `tests/profile/test_filters.py`:

```python
"""Tests for first-class filter profile entries."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.profile import store
from nadir.profile.schemas import FilterEntry


def _now() -> datetime:
    return datetime(2026, 6, 11, 12, 0, tzinfo=UTC)


def test_filter_entry_accepts_dual_band_osc_filter() -> None:
    entry = FilterEntry(
        slug="optolong-l-extreme",
        name="Optolong L-eXtreme",
        filter_type="dual-band",
        compatible_modes=["imaging"],
        compatible_sensors=["osc"],
        bands=["ha", "oiii"],
        bandwidth_nm=7.0,
        notes="Good for emission nebulae with OSC cameras.",
        created_at=_now(),
    )

    assert entry.filter_type == "dual-band"
    assert entry.bands == ["ha", "oiii"]


def test_filter_entry_rejects_empty_bands_for_dual_band() -> None:
    with pytest.raises(ValueError, match="requires at least one band"):
        FilterEntry(
            slug="bad-dual",
            name="Bad Dual",
            filter_type="dual-band",
            compatible_modes=["imaging"],
            compatible_sensors=["osc"],
            bands=[],
            created_at=_now(),
        )


def test_save_load_remove_filter_roundtrip(isolated_profile) -> None:
    entry = FilterEntry(
        slug="uv-ir-cut",
        name="UV/IR Cut",
        filter_type="broadband",
        compatible_modes=["imaging"],
        compatible_sensors=["osc", "mono"],
        bands=[],
        created_at=_now(),
    )

    store.save_filter(entry)
    assert store.load_filters()["uv-ir-cut"] == entry

    removed = store.remove_filter("uv-ir-cut")
    assert removed == entry
    assert store.load_filters() == {}
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
uv run pytest tests/profile/test_filters.py -v
```

Expected: FAIL because `FilterEntry`, `save_filter`, `load_filters`, and `remove_filter` do not exist.

- [ ] **Step 3: Add `FilterEntry` schema**

Modify `src/nadir/profile/schemas.py`:

```python
FilterType = Literal[
    "broadband",
    "light-pollution",
    "dual-band",
    "narrowband",
    "planetary",
    "solar",
    "other",
]
FilterBand = Literal["luminance", "red", "green", "blue", "ha", "oiii", "sii", "hb", "uv", "ir"]
FilterCompatibleMode = Literal["imaging", "visual", "planetary", "solar"]
FilterCompatibleSensor = Literal["mono", "osc", "dslr", "eyepiece", "other"]
```

Add after `CameraEntry`:

```python
class FilterEntry(BaseModel):
    """Optical filter in ``filters.toml``."""

    slug: str
    name: str
    filter_type: FilterType
    compatible_modes: list[FilterCompatibleMode] = Field(default_factory=lambda: ["imaging"])
    compatible_sensors: list[FilterCompatibleSensor] = Field(default_factory=list)
    bands: list[FilterBand] = Field(default_factory=list)
    bandwidth_nm: float | None = Field(default=None, gt=0)
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def _validate_filter_semantics(self) -> FilterEntry:
        if self.filter_type in {"dual-band", "narrowband"} and not self.bands:
            raise ValueError(f"{self.filter_type} requires at least one band")
        if self.filter_type == "dual-band" and len(self.bands) < 2:
            raise ValueError("dual-band requires at least two bands")
        if self.filter_type == "narrowband" and len(self.bands) != 1:
            raise ValueError("narrowband requires exactly one band")
        return self
```

- [ ] **Step 4: Add store wrappers**

Modify imports in `src/nadir/profile/store.py` to include `FilterEntry`.

Add before `SetupEntry wrappers`:

```python
# ---------------------------------------------------------------------------
# FilterEntry wrappers
# ---------------------------------------------------------------------------

_FILTERS_FILE = "filters.toml"


def load_filters() -> dict[str, FilterEntry]:
    """Return all stored filters keyed by slug."""
    return _load_entity_file(_FILTERS_FILE, FilterEntry)


def save_filter(entry: FilterEntry, *, overwrite_existing: bool = False) -> None:
    """Persist a FilterEntry."""
    _save_entity(_FILTERS_FILE, FilterEntry, entry, overwrite_existing=overwrite_existing)


def remove_filter(slug: str) -> FilterEntry:
    """Delete a FilterEntry by slug; returns the removed entry."""
    return _remove_entity(_FILTERS_FILE, FilterEntry, slug)
```

- [ ] **Step 5: Run tests**

Run:

```bash
uv run pytest tests/profile/test_filters.py -v
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/nadir/profile/schemas.py src/nadir/profile/store.py tests/profile/test_filters.py
git commit -m "feat(profile): add first-class filter entries"
```

---

## Task 2: Filter Resolution And Compatibility

**Files:**
- Create: `src/nadir/planner/filters.py`
- Test: `tests/test_planner_filters.py`

- [ ] **Step 1: Write failing filter planner tests**

Create `tests/test_planner_filters.py`:

```python
"""Tests for planner filter semantics."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.schemas import DeepSkyTarget
from nadir.planner.filters import (
    filter_score_adjustment,
    resolve_filter_specs,
)
from nadir.profile import store
from nadir.profile.schemas import FilterEntry


def _target(subtype: str) -> DeepSkyTarget:
    return DeepSkyTarget(
        name=f"Test {subtype}",
        canonical_id="NGC 9999",
        subtype=subtype,  # type: ignore[arg-type]
        ra_deg=10.0,
        dec_deg=20.0,
        magnitude_v=8.0,
        angular_size_major_arcmin=20.0,
        angular_size_minor_arcmin=10.0,
        position_angle_deg=None,
        constellation="Tes",
    )


def test_resolve_filter_specs_understands_legacy_dual_band_string() -> None:
    specs = resolve_filter_specs(["dual-band"])

    assert specs[0].slug == "dual-band"
    assert specs[0].filter_type == "dual-band"
    assert specs[0].bands == ("ha", "oiii")


def test_resolve_filter_specs_prefers_saved_filter(isolated_profile) -> None:
    store.save_filter(
        FilterEntry(
            slug="my-ha",
            name="My Ha",
            filter_type="narrowband",
            compatible_modes=["imaging"],
            compatible_sensors=["mono"],
            bands=["ha"],
            bandwidth_nm=3.0,
            created_at=datetime(2026, 6, 11, tzinfo=UTC),
        )
    )

    specs = resolve_filter_specs(["my-ha"])

    assert specs[0].name == "My Ha"
    assert specs[0].bandwidth_nm == 3.0


def test_dual_band_boosts_emission_nebulae() -> None:
    score, reasons, warnings = filter_score_adjustment(_target("emission_nebula"), ["dual-band"])

    assert score > 0
    assert any("dual-band" in item for item in reasons)
    assert warnings == []


def test_dual_band_penalizes_galaxies() -> None:
    score, reasons, warnings = filter_score_adjustment(_target("galaxy"), ["dual-band"])

    assert score < 0
    assert reasons == []
    assert any("galaxies" in item for item in warnings)


def test_broadband_is_neutral_for_galaxies() -> None:
    score, reasons, warnings = filter_score_adjustment(_target("galaxy"), ["uv-ir-cut"])

    assert score == pytest.approx(0.0)
    assert reasons == []
    assert warnings == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
uv run pytest tests/test_planner_filters.py -v
```

Expected: FAIL because `nadir.planner.filters` does not exist.

- [ ] **Step 3: Implement `planner.filters`**

Create `src/nadir/planner/filters.py`:

```python
"""Filter semantics for target scoring and acquisition planning."""

from __future__ import annotations

from dataclasses import dataclass

from nadir.core.schemas import DeepSkyTarget
from nadir.profile import store
from nadir.profile.schemas import FilterBand, FilterType


@dataclass(frozen=True)
class ResolvedFilter:
    slug: str
    name: str
    filter_type: FilterType
    bands: tuple[FilterBand, ...]
    bandwidth_nm: float | None = None


_BUILTINS: dict[str, ResolvedFilter] = {
    "dual-band": ResolvedFilter("dual-band", "Generic dual-band", "dual-band", ("ha", "oiii"), None),
    "duoband": ResolvedFilter("dual-band", "Generic dual-band", "dual-band", ("ha", "oiii"), None),
    "tri-band": ResolvedFilter("tri-band", "Generic tri-band", "dual-band", ("ha", "oiii", "hb"), None),
    "uv-ir-cut": ResolvedFilter("uv-ir-cut", "UV/IR Cut", "broadband", (), None),
    "l-pro": ResolvedFilter("l-pro", "Light pollution broadband", "light-pollution", (), None),
    "ha": ResolvedFilter("ha", "Hydrogen-alpha", "narrowband", ("ha",), None),
    "h-alpha": ResolvedFilter("ha", "Hydrogen-alpha", "narrowband", ("ha",), None),
    "oiii": ResolvedFilter("oiii", "Oxygen III", "narrowband", ("oiii",), None),
    "sii": ResolvedFilter("sii", "Sulfur II", "narrowband", ("sii",), None),
}


def resolve_filter_specs(filters: list[str]) -> tuple[ResolvedFilter, ...]:
    """Resolve saved filter slugs and legacy strings into semantic specs."""
    saved = store.load_filters()
    resolved: list[ResolvedFilter] = []
    for raw in filters:
        key = raw.strip().lower()
        if key in saved:
            entry = saved[key]
            resolved.append(
                ResolvedFilter(
                    slug=entry.slug,
                    name=entry.name,
                    filter_type=entry.filter_type,
                    bands=tuple(entry.bands),
                    bandwidth_nm=entry.bandwidth_nm,
                )
            )
        elif key in _BUILTINS:
            resolved.append(_BUILTINS[key])
        else:
            resolved.append(ResolvedFilter(raw, raw, "other", (), None))
    return tuple(resolved)


def filter_score_adjustment(target: DeepSkyTarget, filters: list[str]) -> tuple[float, list[str], list[str]]:
    """Return score delta plus human reasons/warnings for target/filter fit."""
    specs = resolve_filter_specs(filters)
    if not specs:
        return 0.0, [], []

    reasons: list[str] = []
    warnings: list[str] = []
    delta = 0.0
    has_emission_filter = any(
        spec.filter_type in {"dual-band", "narrowband"} and {"ha", "oiii", "sii"} & set(spec.bands)
        for spec in specs
    )
    has_broadband = any(spec.filter_type in {"broadband", "light-pollution"} for spec in specs)

    if target.subtype == "emission_nebula" and has_emission_filter:
        delta += 8.0
        reasons.append("Emission target benefits from the selected dual-band/narrowband filter.")
    elif target.subtype in {"planetary_nebula", "supernova_remnant"} and has_emission_filter:
        delta += 5.0
        reasons.append("Line-emission target is a good match for the selected filter.")
    elif target.subtype == "galaxy" and has_emission_filter:
        delta -= 8.0
        warnings.append("Dual-band/narrowband filters are a poor match for broadband galaxies.")
    elif target.subtype in {"open_cluster", "globular_cluster"} and has_emission_filter:
        delta -= 3.0
        warnings.append("Aggressive emission filters reduce natural star colour for clusters.")
    elif target.subtype == "galaxy" and has_broadband:
        delta += 0.0

    return delta, reasons, warnings
```

- [ ] **Step 4: Run tests**

Run:

```bash
uv run pytest tests/test_planner_filters.py -v
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/nadir/planner/filters.py tests/test_planner_filters.py
git commit -m "feat(planner): resolve filter semantics"
```

---

## Task 3: Filter-Aware Ranking

**Files:**
- Modify: `src/nadir/planner/scoring.py`
- Modify: `src/nadir/planner/schemas.py`
- Test: `tests/test_planner_scoring.py`

- [ ] **Step 1: Add failing scoring tests**

Append inside `class TestRankTargets` in `tests/test_planner_scoring.py`:

```python
    def test_dual_band_ranking_adds_filter_reasons_and_warnings(
        self, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        prefs = SessionPreferences(
            mode="imaging",
            session_style="showpiece",
            target_classes=["emission_nebula", "galaxy"],
            max_targets=8,
        )
        equipment = _equipment().model_copy(update={"filters": ["dual-band"]})
        window = _window()
        grid = build_observation_grid(_mahon(), window)
        overview = compute_night_overview(_mahon(), window, grid, forecast=None)

        ranked = rank_targets(_mahon(), window, equipment, prefs, overview, grid)

        emission = [item for item in ranked.targets if item.target.subtype == "emission_nebula"]
        galaxies = [item for item in ranked.targets if item.target.subtype == "galaxy"]
        assert emission
        assert galaxies
        assert any("filter" in " ".join(item.reasons).lower() for item in emission)
        assert any("filter" in " ".join(item.warnings).lower() for item in galaxies)
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
uv run pytest tests/test_planner_scoring.py::TestRankTargets::test_dual_band_ranking_adds_filter_reasons_and_warnings -v
```

Expected: FAIL because ranking warnings/reasons do not yet use `planner.filters`.

- [ ] **Step 3: Replace `_filter_bonus` implementation**

Modify `src/nadir/planner/scoring.py`:

```python
from nadir.planner.filters import filter_score_adjustment
```

In `_score_target`, replace:

```python
filter_bonus = _filter_bonus(target, equipment, preferences.mode)
```

with:

```python
filter_bonus = 0.0
if preferences.mode == "imaging":
    filter_bonus, _, _ = filter_score_adjustment(target, equipment.filters)
```

Delete the old `_filter_bonus` function.

- [ ] **Step 4: Add filter reasons and warnings**

In `_build_reasons`, add an `equipment: Equipment` parameter and append filter reasons:

```python
    if preferences.mode == "imaging":
        _, filter_reasons, _ = filter_score_adjustment(target, equipment.filters)
        reasons.extend(filter_reasons)
```

Update call site:

```python
reasons = _build_reasons(target, metrics, visibility, equipment, preferences)
```

In `_build_warnings`, append:

```python
    if preferences.mode == "imaging":
        _, _, filter_warnings = filter_score_adjustment(target, equipment.filters)
        warnings.extend(filter_warnings)
```

- [ ] **Step 5: Run tests**

Run:

```bash
uv run pytest tests/test_planner_scoring.py tests/test_planner_filters.py -v
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/nadir/planner/scoring.py tests/test_planner_scoring.py
git commit -m "feat(planner): make target ranking filter-aware"
```

---

## Task 4: Acquisition Recommendation Core

**Files:**
- Modify: `src/nadir/planner/schemas.py`
- Create: `src/nadir/planner/acquisition.py`
- Test: `tests/test_planner_acquisition.py`

- [ ] **Step 1: Write failing acquisition tests**

Create `tests/test_planner_acquisition.py`:

```python
"""Tests for acquisition recommendation heuristics."""

from __future__ import annotations

from datetime import timedelta

from nadir.core.schemas import DeepSkyTarget, Equipment
from nadir.planner.acquisition import recommend_acquisition


def _equipment(filters: list[str]) -> Equipment:
    return Equipment(
        telescope="ZWO FF80 APO",
        focal_length_mm=600,
        aperture_mm=80,
        camera="ZWO ASI2600MC AIR",
        pixel_um=3.76,
        sensor_width_mm=23.5,
        sensor_height_mm=15.7,
        barlow=1.0,
        filters=filters,
    )


def _target(subtype: str, magnitude: float | None = 8.0) -> DeepSkyTarget:
    return DeepSkyTarget(
        name=f"Test {subtype}",
        canonical_id="NGC 9999",
        subtype=subtype,  # type: ignore[arg-type]
        ra_deg=10.0,
        dec_deg=20.0,
        magnitude_v=magnitude,
        angular_size_major_arcmin=20.0,
        angular_size_minor_arcmin=10.0,
        position_angle_deg=None,
        constellation="Tes",
    )


def test_galaxy_without_filter_uses_two_minute_subs() -> None:
    rec = recommend_acquisition(
        target=_target("galaxy", 8.3),
        equipment=_equipment([]),
        available_duration=timedelta(minutes=90),
        sky_bortle=5,
    )

    assert rec.exposure_seconds == 120
    assert rec.frame_count == 45
    assert rec.dither_every_frames == 3
    assert any("broadband" in note.lower() for note in rec.notes)


def test_emission_nebula_with_dual_band_uses_longer_subs() -> None:
    rec = recommend_acquisition(
        target=_target("emission_nebula", None),
        equipment=_equipment(["dual-band"]),
        available_duration=timedelta(minutes=120),
        sky_bortle=5,
    )

    assert rec.exposure_seconds == 300
    assert rec.frame_count == 24
    assert rec.filter_recommendation == "Use selected dual-band/narrowband filter."


def test_bright_globular_warns_about_saturation() -> None:
    rec = recommend_acquisition(
        target=_target("globular_cluster", 5.8),
        equipment=_equipment([]),
        available_duration=timedelta(minutes=60),
        sky_bortle=4,
    )

    assert rec.exposure_seconds == 60
    assert any("saturation" in warning.lower() for warning in rec.warnings)
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
uv run pytest tests/test_planner_acquisition.py -v
```

Expected: FAIL because `nadir.planner.acquisition` and `AcquisitionRecommendation` do not exist.

- [ ] **Step 3: Add acquisition schemas**

Modify `src/nadir/planner/schemas.py`:

```python
class AcquisitionRecommendation(BaseModel):
    """Practical imaging recommendation for one target slot."""

    exposure_seconds: int = Field(gt=0)
    frame_count: int = Field(ge=1)
    total_integration_minutes: float = Field(gt=0)
    dither_every_frames: int = Field(ge=1)
    gain: str | None = None
    offset: str | None = None
    cooling: str | None = None
    filter_recommendation: str
    autofocus: str
    notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True, extra="forbid")
```

Add to `SessionPlanItem`:

```python
    acquisition: AcquisitionRecommendation | None = None
```

- [ ] **Step 4: Implement acquisition heuristics**

Create `src/nadir/planner/acquisition.py`:

```python
"""Deterministic acquisition recommendations for imaging sessions."""

from __future__ import annotations

from datetime import timedelta

from nadir.core.schemas import DeepSkyTarget, Equipment
from nadir.planner.filters import resolve_filter_specs
from nadir.planner.schemas import AcquisitionRecommendation


def recommend_acquisition(
    *,
    target: DeepSkyTarget,
    equipment: Equipment,
    available_duration: timedelta,
    sky_bortle: int | None,
) -> AcquisitionRecommendation:
    """Return a practical sub-exposure plan for a target slot.

    The heuristic is intentionally conservative: it avoids pretending to know
    mount/guiding limits before Sprint 7.
    """
    filters = resolve_filter_specs(equipment.filters)
    has_emission_filter = any(
        spec.filter_type in {"dual-band", "narrowband"} for spec in filters
    )
    exposure = _exposure_seconds(target, has_emission_filter, sky_bortle)
    frame_count = max(1, int(available_duration.total_seconds() // exposure))
    total_minutes = round(frame_count * exposure / 60.0, 1)

    notes = _notes(target, has_emission_filter)
    warnings = _warnings(target, has_emission_filter)
    return AcquisitionRecommendation(
        exposure_seconds=exposure,
        frame_count=frame_count,
        total_integration_minutes=total_minutes,
        dither_every_frames=3 if exposure <= 180 else 2,
        gain="camera/profile default",
        offset="camera/profile default",
        cooling="-10 C if your camera and ambient conditions allow it",
        filter_recommendation=_filter_recommendation(target, has_emission_filter),
        autofocus="Before first target, after filter changes, and after large temperature shifts.",
        notes=notes,
        warnings=warnings,
    )


def _exposure_seconds(target: DeepSkyTarget, has_emission_filter: bool, sky_bortle: int | None) -> int:
    if target.subtype in {"globular_cluster", "open_cluster"}:
        return 60
    if target.subtype == "planetary_nebula":
        return 120 if not has_emission_filter else 180
    if target.subtype == "emission_nebula":
        return 300 if has_emission_filter else 180
    if target.subtype == "galaxy":
        if sky_bortle is not None and sky_bortle >= 6:
            return 90
        return 120
    return 120


def _filter_recommendation(target: DeepSkyTarget, has_emission_filter: bool) -> str:
    if target.subtype == "galaxy":
        return "Use broadband/UV-IR cut; avoid dual-band for galaxy color and continuum signal."
    if target.subtype == "emission_nebula" and has_emission_filter:
        return "Use selected dual-band/narrowband filter."
    if target.subtype == "emission_nebula":
        return "A dual-band or narrowband filter would improve contrast from mediocre skies."
    return "Use the least aggressive filter that matches your optical train."


def _notes(target: DeepSkyTarget, has_emission_filter: bool) -> list[str]:
    notes: list[str] = []
    if target.subtype == "galaxy":
        notes.append("Broadband target: prioritize dark sky and total integration.")
    if target.subtype == "emission_nebula" and has_emission_filter:
        notes.append("Emission target: longer sub-exposures are useful if guiding supports them.")
    return notes


def _warnings(target: DeepSkyTarget, has_emission_filter: bool) -> list[str]:
    warnings: list[str] = []
    if target.magnitude_v is not None and target.magnitude_v < 6.5:
        warnings.append("Bright target: watch core/star saturation and consider shorter subs.")
    if target.subtype == "galaxy" and has_emission_filter:
        warnings.append("Selected emission filter is not recommended for broadband galaxy imaging.")
    return warnings
```

- [ ] **Step 5: Run tests**

Run:

```bash
uv run pytest tests/test_planner_acquisition.py -v
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/nadir/planner/schemas.py src/nadir/planner/acquisition.py tests/test_planner_acquisition.py
git commit -m "feat(planner): recommend imaging acquisition settings"
```

---

## Task 5: Acquisition In Session Plans

**Files:**
- Modify: `src/nadir/planner/plan.py`
- Modify: `src/nadir/planner/service.py`
- Test: `tests/test_planner_plan.py`

- [ ] **Step 1: Write failing session-plan test**

Append inside `class TestBuildSessionPlan` in `tests/test_planner_plan.py`:

```python
    async def test_imaging_session_plan_includes_acquisition_recommendations(
        self, monkeypatch: pytest.MonkeyPatch, mini_opennc: pytest.MonkeyPatch
    ) -> None:
        async def _no_forecast(*args: object, **kwargs: object) -> None:
            return None

        monkeypatch.setattr(planner_service, "_safe_get_forecast", _no_forecast)
        request = SessionRequest(
            location=_mahon(),
            window=_window(),
            equipment=_equipment().model_copy(update={"filters": ["dual-band"]}),
            preferences=SessionPreferences(mode="imaging", session_style="relaxed", max_targets=2),
        )

        plan = await planner_service.build_session_plan(request)

        assert plan.recommended_targets
        assert plan.recommended_targets[0].acquisition is not None
        assert plan.recommended_targets[0].acquisition.frame_count >= 1
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
uv run pytest tests/test_planner_plan.py::TestBuildSessionPlan::test_imaging_session_plan_includes_acquisition_recommendations -v
```

Expected: FAIL because `SessionPlanItem.acquisition` is always `None`.

- [ ] **Step 3: Thread equipment into plan assembly**

Modify `src/nadir/planner/plan.py` signature:

```python
from nadir.core.schemas import Equipment
from nadir.planner.acquisition import recommend_acquisition
```

Change:

```python
def build_session_plan(
    ranked_targets: list[RankedTarget],
    overview: NightOverview,
    preferences: SessionPreferences,
) -> SessionPlan:
```

to:

```python
def build_session_plan(
    ranked_targets: list[RankedTarget],
    overview: NightOverview,
    preferences: SessionPreferences,
    equipment: Equipment,
) -> SessionPlan:
```

Change `_schedule_targets` signature:

```python
def _schedule_targets(
    ranked_targets: list[RankedTarget],
    window: TimeWindow,
    preferences: SessionPreferences,
    equipment: Equipment,
) -> list[SessionPlanItem]:
```

Pass `equipment` from the caller.

- [ ] **Step 4: Attach acquisition per scheduled item**

Inside `_schedule_targets`, before creating `SessionPlanItem`, add:

```python
        acquisition = None
        if preferences.mode == "imaging":
            acquisition = recommend_acquisition(
                target=ranked.target,
                equipment=equipment,
                available_duration=end - start,
                sky_bortle=None,
            )
```

And set:

```python
                acquisition=acquisition,
```

- [ ] **Step 5: Pass equipment from service**

Modify `src/nadir/planner/service.py` where it calls `build_session_plan`:

```python
return build_session_plan(ranked.targets, ranked.overview, request.preferences, request.equipment)
```

- [ ] **Step 6: Run tests**

Run:

```bash
uv run pytest tests/test_planner_plan.py tests/test_planner_acquisition.py -v
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/nadir/planner/plan.py src/nadir/planner/service.py tests/test_planner_plan.py
git commit -m "feat(planner): include acquisition in session plans"
```

---

## Task 6: MCP Filter CRUD And Resources

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Test: `tests/test_mcp_profile_filters.py`

- [ ] **Step 1: Write failing MCP filter tests**

Create `tests/test_mcp_profile_filters.py`:

```python
"""MCP tests for filter profile tools."""

from __future__ import annotations

import pytest

from nadir.mcp.server import (
    describe_profile_entry,
    remove_filter,
    save_filter,
    user_filters_resource,
)


@pytest.mark.asyncio
async def test_save_filter_roundtrip(isolated_profile) -> None:
    result = await save_filter(
        name="Optolong L-eXtreme",
        slug="l-extreme",
        filter_type="dual-band",
        compatible_modes=["imaging"],
        compatible_sensors=["osc"],
        bands=["ha", "oiii"],
        bandwidth_nm=7.0,
    )

    assert result["slug"] == "l-extreme"
    assert "l-extreme" in user_filters_resource()


@pytest.mark.asyncio
async def test_remove_filter(isolated_profile) -> None:
    await save_filter(
        name="UV IR Cut",
        slug="uv-ir-cut",
        filter_type="broadband",
        compatible_modes=["imaging"],
        compatible_sensors=["osc"],
        bands=[],
    )

    removed = await remove_filter("uv-ir-cut")

    assert removed["slug"] == "uv-ir-cut"
    assert "uv-ir-cut" not in user_filters_resource()


def test_describe_profile_entry_includes_filter() -> None:
    schema = describe_profile_entry("filter")

    assert schema["properties"]["filter_type"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
uv run pytest tests/test_mcp_profile_filters.py -v
```

Expected: FAIL because MCP filter functions/resources do not exist.

- [ ] **Step 3: Wire schema registry and resource**

Modify `src/nadir/mcp/server.py` imports to include `FilterEntry`.

Add `"filter": FilterEntry` to `_PROFILE_SCHEMAS`.

Add resource:

```python
@mcp.resource("nadir://user/filters")
def user_filters_resource() -> str:
    """Return stored user filters as JSON."""
    return _entries_payload(store.load_filters())
```

- [ ] **Step 4: Add save/remove tools**

Add near other profile save tools:

```python
@mcp.tool(
    name="nadir_save_filter",
    annotations=_OFFLINE_WRITE_ADDITIVE,
    output_schema=FilterEntry.model_json_schema(),
)
async def save_filter(
    name: str,
    filter_type: str,
    slug: str | None = None,
    compatible_modes: list[str] | None = None,
    compatible_sensors: list[str] | None = None,
    bands: list[str] | None = None,
    bandwidth_nm: float | None = None,
    notes: str | None = None,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Save (or update) an optical filter in the user profile."""
    if slug is None:
        slug = store.slugify(name, set(store.load_filters().keys()), kind="filter")
    entry = FilterEntry(
        slug=slug,
        name=name,
        filter_type=filter_type,  # type: ignore[arg-type]
        compatible_modes=compatible_modes or ["imaging"],  # type: ignore[arg-type]
        compatible_sensors=compatible_sensors or [],  # type: ignore[arg-type]
        bands=bands or [],  # type: ignore[arg-type]
        bandwidth_nm=bandwidth_nm,
        notes=notes,
        created_at=_now(),
    )
    store.save_filter(entry, overwrite_existing=overwrite_existing)
    return entry.model_dump(mode="json")
```

Add near other remove tools:

```python
@mcp.tool(
    name="nadir_remove_filter",
    annotations=_OFFLINE_WRITE_DESTRUCTIVE,
    output_schema=FilterEntry.model_json_schema(),
)
async def remove_filter(slug: str) -> dict[str, Any]:
    """Remove a Filter from the user profile."""
    removed = store.remove_filter(slug)
    return removed.model_dump(mode="json")
```

- [ ] **Step 5: Update `describe_profile_entry` error text**

Change error message valid kinds to include `filter`:

```python
f"eyepiece, filter, setup."
```

- [ ] **Step 6: Run tests**

Run:

```bash
uv run pytest tests/test_mcp_profile_filters.py -v
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/nadir/mcp/server.py tests/test_mcp_profile_filters.py
git commit -m "feat(mcp): expose filter profile tools"
```

---

## Task 7: MCP Acquisition Tool

**Files:**
- Modify: `src/nadir/mcp/server.py`
- Test: `tests/test_mcp_acquisition.py`

- [ ] **Step 1: Write failing MCP acquisition tests**

Create `tests/test_mcp_acquisition.py`:

```python
"""MCP tests for acquisition recommendation."""

from __future__ import annotations

from nadir.mcp.server import recommend_acquisition


async def test_recommend_acquisition_for_galaxy_with_inline_equipment() -> None:
    result = await recommend_acquisition(
        target="M 51",
        duration_minutes=90,
        location={"name": "Test", "latitude": 41.5, "longitude": -4.6, "elevation_m": 700, "bortle": 5},
        telescope={"name": "FF80", "focal_mm": 600, "aperture_mm": 80},
        camera={"name": "ASI2600MC", "pixel_um": 3.76, "sensor_width_mm": 23.5, "sensor_height_mm": 15.7},
    )

    assert result["exposure_seconds"] == 120
    assert result["frame_count"] == 45
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
uv run pytest tests/test_mcp_acquisition.py -v
```

Expected: FAIL because `recommend_acquisition` MCP wrapper does not exist.

- [ ] **Step 3: Add MCP tool**

Modify imports in `src/nadir/mcp/server.py`:

```python
from datetime import timedelta
from nadir.planner.acquisition import recommend_acquisition as _recommend_acquisition
```

Add tool near planner tools:

```python
@mcp.tool(
    name="nadir_recommend_acquisition",
    annotations=_OFFLINE_READ_ONLY,
    output_schema=AcquisitionRecommendation.model_json_schema(),
)
async def recommend_acquisition(
    target: str,
    duration_minutes: int,
    location: dict[str, Any] | str | None = None,
    setup: str | None = None,
    telescope: dict[str, Any] | str | None = None,
    camera: dict[str, Any] | str | None = None,
    barlow: float | None = None,
    reducer: float | None = None,
    filters: list[str] | None = None,
) -> dict[str, Any]:
    """Recommend exposure, frames, dither, and filter notes for imaging a target."""
    resolved = _resolve_target_core(target)
    if not isinstance(resolved, DeepSkyTarget):
        raise ValueError("nadir_recommend_acquisition currently supports single deep-sky targets.")
    from nadir.profile.resolve import resolve_observation_context
    loc, eq = resolve_observation_context(
        location=location,
        setup=setup,
        telescope=telescope,
        camera=camera,
        eyepiece=None,
        barlow=barlow,
        reducer=reducer,
        filters=filters,
        required_mode="imaging",
    )
    rec = _recommend_acquisition(
        target=resolved,
        equipment=eq,
        available_duration=timedelta(minutes=duration_minutes),
        sky_bortle=loc.bortle,
    )
    return rec.model_dump(mode="json")
```

- [ ] **Step 4: Export function for tests**

Add `"recommend_acquisition"` to `__all__` at the bottom of `src/nadir/mcp/server.py`.

- [ ] **Step 5: Run tests**

Run:

```bash
uv run pytest tests/test_mcp_acquisition.py tests/test_planner_acquisition.py -v
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/nadir/mcp/server.py tests/test_mcp_acquisition.py
git commit -m "feat(mcp): recommend imaging acquisition plans"
```

---

## Task 8: Documentation And Roadmap Closure

**Files:**
- Modify: `README.md`
- Modify: `docs/design/2026-06-11-observing-reality-roadmap.md`
- Test: full quality gate

- [ ] **Step 1: Update README usage**

In `README.md`, add under MCP usage examples:

```markdown
> *"Con mi dual-band, dime una secuencia para NGC 6888 de dos horas."*

Llama a `nadir_recommend_acquisition` o usa `nadir_build_session_plan`, que ya
incluye recomendaciones de exposición, frames, dithering, filtro y autofocus.
```

In Roadmap, mark Sprint 5 as implemented:

```markdown
- **Sprint 5** — filtros como entidad de perfil, scoring sensible al filtro,
  recomendaciones de adquisición y salida operativa tipo ASIAIR.
```

Move it from `Próximo` to `Cerrado` only after all checks pass.

- [ ] **Step 2: Update design roadmap**

In `docs/design/2026-06-11-observing-reality-roadmap.md`, add an implementation note:

```markdown
## Implementation Notes

Sprint 5 implements the first practical layer: filter profiles, filter-aware
ranking, and ASIAIR-friendly acquisition recommendations. It intentionally does
not implement mount/guiding limits, site obstructions, or SQM importers; those
remain in later sprints.
```

- [ ] **Step 3: Run full quality gate**

Run:

```bash
uv run ruff check .
uv run mypy src tests
uv run pytest
```

Expected: all pass.

- [ ] **Step 4: Commit**

```bash
git add README.md docs/design/2026-06-11-observing-reality-roadmap.md
git commit -m "docs: document Sprint 5 filter acquisition workflow"
```

---

## Task 9: Final Review

**Files:**
- Review all changed files

- [ ] **Step 1: Inspect status**

Run:

```bash
git status --short
```

Expected: clean worktree except unrelated `.codex/` and `.codex-artifacts/` if they remain untracked.

- [ ] **Step 2: Inspect commits**

Run:

```bash
git log --oneline -8
```

Expected: commits for filter profile, filter semantics, scoring, acquisition, MCP, docs.

- [ ] **Step 3: Smoke test MCP semantics**

Run the MCP functions through tests plus one direct Python smoke:

```bash
uv run python - <<'PY'
from datetime import timedelta
from nadir.core.schemas import DeepSkyTarget, Equipment
from nadir.planner.acquisition import recommend_acquisition

t = DeepSkyTarget(
    name="NGC 6888",
    canonical_id="NGC 6888",
    subtype="emission_nebula",
    ra_deg=303.027292,
    dec_deg=38.354944,
    magnitude_v=None,
    angular_size_major_arcmin=20.0,
    angular_size_minor_arcmin=10.0,
    position_angle_deg=None,
    constellation="Cyg",
)
eq = Equipment(
    telescope="FF80",
    focal_length_mm=600,
    aperture_mm=80,
    camera="ASI2600MC",
    pixel_um=3.76,
    sensor_width_mm=23.5,
    sensor_height_mm=15.7,
    filters=["dual-band"],
)
rec = recommend_acquisition(target=t, equipment=eq, available_duration=timedelta(hours=2), sky_bortle=5)
print(rec.model_dump(mode="json"))
PY
```

Expected: exposure `300`, frame count `24`, filter recommendation says dual-band/narrowband.

- [ ] **Step 4: Report**

Report:

- New profile entity: filters.
- Ranking now understands filter/target compatibility.
- Session plans include acquisition recommendations.
- MCP exposes filter CRUD and `nadir_recommend_acquisition`.
- Full verification results.
