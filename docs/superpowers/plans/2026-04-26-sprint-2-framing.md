# Sprint 2 Framing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Sprint 2 (target framing + ephemeris) per [ADR-0002](../../adr/0002-target-abstraction-and-ephemeris-boundary.md) and the [spec](../specs/2026-04-25-sprint-2-framing-design.md), shipping Sun-only with a Target abstraction baked in for lunar/planetary/DSO support in later sprints.

**Architecture:** Pure `core/ephemeris` (astropy with IERS auto-download disabled), pure `core/framing` (compose + hand-rolled SVG render), pure `core/targets` (name-to-Target catalog). I/O isolated in three new feeds (`nominatim`, `open_meteo`, `places` composer) following the Sprint 1 pattern. Two atomic MCP tools (`resolve_place`, `frame`); CLI commands (`nadir frame`, `nadir resolve`) compose internally.

**Tech Stack:** Python 3.12, Pydantic v2 (frozen models), astropy ≥7.0 with IERS-B bundled (offline), httpx async (existing), FastMCP (existing), Typer (existing), pytest + pytest-httpx + pytest-asyncio (existing), ruff + mypy strict (existing).

---

## File Structure

**Create (new):**

| Path | Responsibility |
|------|---------------|
| `src/nadir/core/ephemeris/__init__.py` | Re-exports `TargetPosition`, `compute_target_position` |
| `src/nadir/core/ephemeris/schemas.py` | `TargetPosition` Pydantic model |
| `src/nadir/core/ephemeris/positions.py` | `compute_target_position` dispatcher + `_compute_solar_position` + `_kasten_young_airmass` + IERS config side-effect |
| `src/nadir/core/framing/__init__.py` | Re-exports `FrameDescription`, `compose_frame`, `render_svg` |
| `src/nadir/core/framing/schemas.py` | `FrameDescription` Pydantic model |
| `src/nadir/core/framing/compose.py` | `compose_frame` pure function |
| `src/nadir/core/framing/svg.py` | `render_svg` SVG string renderer |
| `src/nadir/core/targets/__init__.py` | Re-exports `resolve_target` |
| `src/nadir/core/targets/catalog.py` | `resolve_target` name-to-Target lookup |
| `src/nadir/feeds/nominatim.py` | Geocoding feed (name → Location with elevation_m=0.0) |
| `src/nadir/feeds/open_meteo.py` | Elevation feed (lat,lon → meters) |
| `src/nadir/feeds/places.py` | `resolve_place` composer of the two feeds above |
| `tests/test_ephemeris_schemas.py` | `TargetPosition` validation tests |
| `tests/test_ephemeris_kasten_young.py` | `_kasten_young_airmass` tests |
| `tests/test_ephemeris_positions.py` | `compute_target_position` solar + dispatcher tests |
| `tests/test_targets_catalog.py` | `resolve_target` tests |
| `tests/test_framing_schemas.py` | `FrameDescription` validation tests |
| `tests/test_framing_compose.py` | `compose_frame` tests |
| `tests/test_framing_svg.py` | `render_svg` + snapshot tests |
| `tests/test_mcp_frame.py` | End-to-end MCP `frame` tool integration test |
| `tests/feeds/test_nominatim.py` | Nominatim feed tests |
| `tests/feeds/test_open_meteo.py` | Open-Meteo feed tests |
| `tests/feeds/test_places.py` | Places composer tests |
| `tests/fixtures/feeds/nominatim/mahon_2026-04-26.json` | Captured by `refresh_fixtures.py` |
| `tests/fixtures/feeds/open_meteo/elevation_mahon_2026-04-26.json` | Captured by `refresh_fixtures.py` |
| `tests/fixtures/svg/sun_native_heliostar.svg` | SVG snapshot |
| `tests/fixtures/svg/sun_5x_barlow.svg` | SVG snapshot |

**Modify:**

| Path | Reason |
|------|--------|
| `src/nadir/feeds/__init__.py` | Re-export new feeds |
| `src/nadir/cli/app.py` | Add `nadir resolve` and `nadir frame` commands |
| `src/nadir/mcp/server.py` | Add `resolve_place` and `frame` tools |
| `scripts/refresh_fixtures.py` | Add Nominatim + Open-Meteo capture |
| `CLAUDE.md` | Mark Sprint 2 DONE, preview Sprint 2.5 |

---

## Quality gates (run after every commit)

```bash
uv run ruff check .
uv run mypy src tests
uv run pytest -q
```

All three must pass before moving to the next task.

---

## Task 1: `TargetPosition` schema

**Files:**
- Create: `src/nadir/core/ephemeris/__init__.py`
- Create: `src/nadir/core/ephemeris/schemas.py`
- Create: `tests/test_ephemeris_schemas.py`

- [ ] **Step 1: Create empty package marker**

Create `src/nadir/core/ephemeris/__init__.py`:

```python
"""Pure ephemeris calculations for celestial targets. No I/O at runtime."""

from __future__ import annotations
```

- [ ] **Step 2: Write failing tests for `TargetPosition`**

Create `tests/test_ephemeris_schemas.py`:

```python
"""Tests for nadir.core.ephemeris.schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.schemas import Location, Target


def _sample_location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _sample_target() -> Target:
    return Target(name="Sun", type="solar")


def _sample_kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "target": _sample_target(),
        "location": _sample_location(),
        "observed_at": datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
        "computed_at": datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        "altitude_deg": 35.4,
        "azimuth_deg": 178.2,
        "airmass": 1.74,
        "angular_diameter_arcmin": 31.6,
        "distance_au": 1.012,
    }
    base.update(overrides)
    return base


def _make(**overrides: Any) -> TargetPosition:
    """Construct a TargetPosition through model_validate so mypy accepts a
    dict[str, object] payload (Sprint 1 precedent in test_solar_schemas.py)."""
    return TargetPosition.model_validate(_sample_kwargs(**overrides))


class TestTargetPosition:
    def test_accepts_realistic_solar_payload(self) -> None:
        pos = _make()
        assert pos.target.type == "solar"
        assert pos.altitude_deg == pytest.approx(35.4)
        assert pos.airmass == pytest.approx(1.74)

    def test_is_frozen(self) -> None:
        pos = _make()
        with pytest.raises(ValidationError):
            pos.altitude_deg = 90.0

    def test_airmass_can_be_none_below_horizon(self) -> None:
        pos = _make(altitude_deg=-10.0, airmass=None)
        assert pos.airmass is None

    def test_distance_au_can_be_none_for_dsos(self) -> None:
        pos = _make(distance_au=None)
        assert pos.distance_au is None

    def test_rejects_altitude_above_90(self) -> None:
        with pytest.raises(ValidationError):
            _make(altitude_deg=95.0)

    def test_rejects_altitude_below_minus_90(self) -> None:
        with pytest.raises(ValidationError):
            _make(altitude_deg=-95.0)

    def test_rejects_azimuth_at_360(self) -> None:
        with pytest.raises(ValidationError):
            _make(azimuth_deg=360.0)

    def test_rejects_negative_azimuth(self) -> None:
        with pytest.raises(ValidationError):
            _make(azimuth_deg=-1.0)

    def test_rejects_non_positive_airmass(self) -> None:
        with pytest.raises(ValidationError):
            _make(airmass=0.0)

    def test_rejects_non_positive_angular_diameter(self) -> None:
        with pytest.raises(ValidationError):
            _make(angular_diameter_arcmin=0.0)

    def test_rejects_naive_observed_at(self) -> None:
        with pytest.raises(ValidationError):
            _make(observed_at=datetime(2026, 8, 12, 17, 0))

    def test_rejects_naive_computed_at(self) -> None:
        with pytest.raises(ValidationError):
            _make(computed_at=datetime(2026, 4, 26, 12, 0))
```

Note: the spec uses `datetime` for the time fields but Pydantic v2's `AwareDatetime` (used in the implementation below) rejects naive datetimes — code review I2 caught the silent footgun. The two final tests pin that rejection.

- [ ] **Step 3: Run tests to verify they fail**

```bash
uv run pytest tests/test_ephemeris_schemas.py -v
```

Expected: `ImportError: cannot import name 'TargetPosition' from 'nadir.core.ephemeris.schemas'` (module does not exist yet).

- [ ] **Step 4: Implement `TargetPosition`**

Create `src/nadir/core/ephemeris/schemas.py`:

```python
"""Pydantic schemas for celestial-target positions.

A ``TargetPosition`` is an immutable snapshot of where a celestial target
appears from a specific observer at a specific instant. The feed/computation
layer fills in every field; consumers (CLI, MCP, agent) treat instances as
read-only.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from nadir.core.schemas import Location, Target


class TargetPosition(BaseModel):
    """Snapshot of a celestial target's apparent position from an observer."""

    target: Target
    location: Location
    observed_at: AwareDatetime = Field(
        description="UTC-aware timestamp of the instant queried (the 'when')."
    )
    computed_at: AwareDatetime = Field(
        description="UTC-aware timestamp of when this snapshot was produced."
    )
    altitude_deg: float = Field(
        ge=-90, le=90, description="Negative when target is below horizon."
    )
    azimuth_deg: float = Field(
        ge=0, lt=360, description="From north, clockwise."
    )
    airmass: float | None = Field(
        default=None,
        gt=0,
        description="Kasten-Young airmass; None when target is below horizon.",
    )
    angular_diameter_arcmin: float = Field(
        gt=0, description="Apparent angular diameter at observed_at."
    )
    distance_au: float | None = Field(
        default=None,
        gt=0,
        description="Earth-target distance in AU; None for fixed-position DSOs.",
    )

    model_config = ConfigDict(frozen=True)
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_ephemeris_schemas.py -v
```

Expected: 10 passed.

- [ ] **Step 6: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

Expected: ruff clean, mypy clean, all tests pass.

- [ ] **Step 7: Commit**

```bash
git add src/nadir/core/ephemeris/ tests/test_ephemeris_schemas.py
git commit -m "$(cat <<'EOF'
feat(ephemeris): add TargetPosition schema

Frozen Pydantic model holding an immutable snapshot of a celestial target's
position from a specific observer at a specific instant. Field constraints
match astronomical convention: altitude in [-90, 90], azimuth in [0, 360),
airmass strictly positive when populated (None when below horizon),
distance_au strictly positive when populated (None for fixed-position DSOs).

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 2: `FrameDescription` schema

**Files:**
- Create: `src/nadir/core/framing/__init__.py`
- Create: `src/nadir/core/framing/schemas.py`
- Create: `tests/test_framing_schemas.py`

- [ ] **Step 1: Create package marker**

Create `src/nadir/core/framing/__init__.py`:

```python
"""Pure framing calculations: composing a target snapshot with equipment FOV."""

from __future__ import annotations
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_framing_schemas.py`:

```python
"""Tests for nadir.core.framing.schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.schemas import FrameDescription
from nadir.core.imaging import SamplingResult
from nadir.core.schemas import Equipment, Location, Target


def _equipment() -> Equipment:
    return Equipment(
        telescope="HelioStar 100Ha",
        focal_length_mm=800.0,
        aperture_mm=100.0,
        camera="ASI432MM",
        pixel_um=9.0,
        sensor_width_mm=14.47,
        sensor_height_mm=9.94,
        barlow=5.0,
    )


def _location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _target_position() -> TargetPosition:
    return TargetPosition(
        target=Target(name="Sun", type="solar"),
        location=_location(),
        observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
        computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        altitude_deg=35.4,
        azimuth_deg=178.2,
        airmass=1.74,
        angular_diameter_arcmin=31.6,
        distance_au=1.012,
    )


def _sampling() -> SamplingResult:
    return SamplingResult(
        scale_arcsec_per_px=0.464,
        nyquist_seeing_arcsec=0.928,
        verdict="well-sampled",
    )


def _kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "computed_at": datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        "location": _location(),
        "equipment": _equipment(),
        "target_position": _target_position(),
        "image_scale_arcsec_per_px": 0.464,
        "fov_width_deg": 0.207,
        "fov_height_deg": 0.142,
        "target_fits_in_frame": False,
        "sampling": _sampling(),
    }
    base.update(overrides)
    return base


def _make(**overrides: Any) -> FrameDescription:
    """Construct a FrameDescription via model_validate so mypy accepts a
    dict[str, object] payload (Sprint 1 / Task 1 precedent)."""
    return FrameDescription.model_validate(_kwargs(**overrides))


class TestFrameDescription:
    def test_accepts_realistic_payload(self) -> None:
        frame = _make()
        assert frame.target_fits_in_frame is False
        assert frame.image_scale_arcsec_per_px == pytest.approx(0.464)

    def test_is_frozen(self) -> None:
        frame = _make()
        with pytest.raises(ValidationError):
            frame.target_fits_in_frame = True

    def test_rejects_non_positive_image_scale(self) -> None:
        with pytest.raises(ValidationError):
            _make(image_scale_arcsec_per_px=0.0)

    def test_rejects_non_positive_fov_width(self) -> None:
        with pytest.raises(ValidationError):
            _make(fov_width_deg=0.0)

    def test_rejects_non_positive_fov_height(self) -> None:
        with pytest.raises(ValidationError):
            _make(fov_height_deg=-1.0)

    def test_rejects_naive_computed_at(self) -> None:
        with pytest.raises(ValidationError):
            _make(computed_at=datetime(2026, 4, 26, 12, 0))
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
uv run pytest tests/test_framing_schemas.py -v
```

Expected: ImportError on `FrameDescription`.

- [ ] **Step 4: Implement `FrameDescription`**

Create `src/nadir/core/framing/schemas.py`:

```python
"""Pydantic schema for a composed framing description.

A ``FrameDescription`` is the output of ``compose_frame``: an immutable bundle
of the target snapshot, the equipment used, and the derived FOV / sampling
quantities. ``render_svg`` consumes it.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.imaging import SamplingResult
from nadir.core.schemas import Equipment, Location


class FrameDescription(BaseModel):
    """Composition of a target position with equipment FOV and sampling check."""

    computed_at: AwareDatetime
    location: Location
    equipment: Equipment
    target_position: TargetPosition
    image_scale_arcsec_per_px: float = Field(gt=0)
    fov_width_deg: float = Field(gt=0)
    fov_height_deg: float = Field(gt=0)
    target_fits_in_frame: bool
    sampling: SamplingResult

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)
```

Note: `arbitrary_types_allowed=True` is needed because `SamplingResult` is a `NamedTuple`, not a Pydantic model.

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_framing_schemas.py -v
```

Expected: 5 passed.

- [ ] **Step 6: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

Expected: all green.

- [ ] **Step 7: Commit**

```bash
git add src/nadir/core/framing/ tests/test_framing_schemas.py
git commit -m "$(cat <<'EOF'
feat(framing): add FrameDescription schema

Frozen Pydantic model bundling a TargetPosition with equipment metrics and
sampling verdict. Field constraints enforce strictly positive image scale
and FOV. Allows arbitrary types so the existing core.imaging.SamplingResult
NamedTuple can compose without a parallel Pydantic mirror.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 3: `resolve_target` catalog

**Files:**
- Create: `src/nadir/core/targets/__init__.py`
- Create: `src/nadir/core/targets/catalog.py`
- Create: `tests/test_targets_catalog.py`

- [ ] **Step 1: Create package marker with re-export**

Create `src/nadir/core/targets/__init__.py`:

```python
"""Resolution of human-readable names to Target objects."""

from __future__ import annotations

from nadir.core.targets.catalog import resolve_target

__all__ = ["resolve_target"]
```

- [ ] **Step 2: Write failing tests**

Create `tests/test_targets_catalog.py`:

```python
"""Tests for nadir.core.targets.catalog."""

from __future__ import annotations

import pytest

from nadir.core.schemas import Target
from nadir.core.targets.catalog import resolve_target


class TestResolveTarget:
    @pytest.mark.parametrize("name", ["Sun", "sun", "SUN", "Sol", "sol", "  Sun  "])
    def test_resolves_solar_names_case_insensitively(self, name: str) -> None:
        target = resolve_target(name)
        assert isinstance(target, Target)
        assert target.type == "solar"
        assert target.name == "Sun"

    def test_rejects_empty_name(self) -> None:
        with pytest.raises(ValueError, match="not recognised"):
            resolve_target("")

    def test_rejects_whitespace_only(self) -> None:
        with pytest.raises(ValueError, match="not recognised"):
            resolve_target("   ")

    def test_rejects_dso_name_with_sprint_hint(self) -> None:
        with pytest.raises(ValueError, match="Sprint"):
            resolve_target("M31")

    def test_rejects_planetary_name_with_sprint_hint(self) -> None:
        with pytest.raises(ValueError, match="Sprint"):
            resolve_target("Jupiter")

    def test_rejects_lunar_name_with_sprint_hint(self) -> None:
        with pytest.raises(ValueError, match="Sprint"):
            resolve_target("Moon")
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
uv run pytest tests/test_targets_catalog.py -v
```

Expected: ImportError on `resolve_target`.

- [ ] **Step 4: Implement `resolve_target`**

Create `src/nadir/core/targets/catalog.py`:

```python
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
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_targets_catalog.py -v
```

Expected: 11 passed (parametrize unfolds 6, plus 5 standalone).

- [ ] **Step 6: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 7: Commit**

```bash
git add src/nadir/core/targets/ tests/test_targets_catalog.py
git commit -m "$(cat <<'EOF'
feat(targets): add resolve_target name catalogue (v0 solar only)

Built-in mapping handles Sun/sol case-insensitively. Any other name raises
ValueError pointing at the Sprint that will add it (2.5 for lunar /
planetary, 3+ for deep-sky). Pure function, zero I/O.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 4: Kasten-Young airmass formula

**Files:**
- Create: `src/nadir/core/ephemeris/positions.py` (partial — only the airmass helper for now)
- Create: `tests/test_ephemeris_kasten_young.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_ephemeris_kasten_young.py`:

```python
"""Tests for the Kasten-Young airmass helper in nadir.core.ephemeris.positions."""

from __future__ import annotations

import pytest

from nadir.core.ephemeris.positions import _kasten_young_airmass


class TestKastenYoungAirmass:
    def test_zenith_returns_unity(self) -> None:
        assert _kasten_young_airmass(90.0) == pytest.approx(1.0, abs=1e-3)

    def test_thirty_degrees_about_two(self) -> None:
        # Kasten-Young at 30 deg is ~1.995
        assert _kasten_young_airmass(30.0) == pytest.approx(2.0, abs=0.05)

    def test_five_degrees_around_ten(self) -> None:
        # Around 10.3 in Kasten-Young
        result = _kasten_young_airmass(5.0)
        assert 9.5 < result < 11.5

    def test_one_degree_finite_and_above_twenty(self) -> None:
        result = _kasten_young_airmass(1.0)
        assert 20 < result < 50  # ~26.96 in Kasten-Young

    def test_monotonic_decreasing_with_altitude(self) -> None:
        values = [_kasten_young_airmass(h) for h in (5.0, 15.0, 30.0, 60.0, 90.0)]
        assert all(values[i] > values[i + 1] for i in range(len(values) - 1))
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/test_ephemeris_kasten_young.py -v
```

Expected: ImportError on `_kasten_young_airmass`.

- [ ] **Step 3: Implement the helper**

Create `src/nadir/core/ephemeris/positions.py`:

```python
"""Compute apparent positions of celestial targets from an observer.

Astropy is configured at module import to forbid network access:
``iers.conf.auto_download = False`` keeps the IERS-B table bundled with the
installed astropy version (precision < 1 arcsec, sufficient for framing).
``iers.conf.iers_degraded_accuracy = "ignore"`` lets the library serve dates
near the IERS-B edge without raising.
"""

from __future__ import annotations

import math

from astropy.utils import iers

iers.conf.auto_download = False
iers.conf.iers_degraded_accuracy = "ignore"


def _kasten_young_airmass(altitude_deg: float) -> float:
    """Kasten & Young (1989) airmass for an altitude above the horizon.

    Precondition: ``altitude_deg`` must be > 0. Below-horizon callers must
    short-circuit and pass ``None`` upstream.
    """
    h = altitude_deg
    return 1.0 / (
        math.sin(math.radians(h)) + 0.50572 * (h + 6.07995) ** -1.6364
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/test_ephemeris_kasten_young.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 6: Commit**

```bash
git add src/nadir/core/ephemeris/positions.py tests/test_ephemeris_kasten_young.py
git commit -m "$(cat <<'EOF'
feat(ephemeris): add Kasten-Young airmass helper and configure astropy offline

Standard astronomical airmass formula (Kasten & Young 1989) as a private
helper. More accurate than astropy's secz at low altitudes (< 1% vs sec
diverging > 5% below 30 deg).

Module import disables astropy's IERS auto-download so core/ never touches
the network at runtime, per ADR-0002. IERS-B bundled with astropy is
sufficient for sub-arcsec framing precision.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 5: `compute_target_position` (solar implementation + dispatcher)

**Files:**
- Modify: `src/nadir/core/ephemeris/positions.py`
- Modify: `src/nadir/core/ephemeris/__init__.py`
- Create: `tests/test_ephemeris_positions.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_ephemeris_positions.py`:

```python
"""Tests for nadir.core.ephemeris.positions.compute_target_position.

Reference values come from astropy itself — they are *consistency* tests
(does the wrapper return what astropy computes for the input?) rather than
external truth tests. That keeps the suite deterministic and fast.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.schemas import Location, Target


def _mahon() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _sun_target() -> Target:
    return Target(name="Sun", type="solar")


class TestComputeTargetPositionSolar:
    def test_sun_above_horizon_at_local_noon(self) -> None:
        """Eclipse-day local noon over Mahón: Sun should be high in the sky."""
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert isinstance(pos, TargetPosition)
        assert pos.altitude_deg > 50.0  # mid-summer noon at 40 deg N
        assert pos.airmass is not None and pos.airmass < 2.0
        assert 30.0 < pos.angular_diameter_arcmin < 33.0
        assert pos.distance_au is not None and 0.95 < pos.distance_au < 1.05

    def test_sun_below_horizon_at_local_midnight(self) -> None:
        when = datetime(2026, 8, 12, 0, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.altitude_deg < 0.0
        assert pos.airmass is None

    def test_azimuth_in_valid_range(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert 0.0 <= pos.azimuth_deg < 360.0

    def test_target_field_populated(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.target.name == "Sun"
        assert pos.target.type == "solar"

    def test_location_field_preserved(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.location.name == "Mahón"

    def test_observed_at_field_preserved(self) -> None:
        when = datetime(2026, 8, 12, 17, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.observed_at == when

    def test_computed_at_is_utc_aware(self) -> None:
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        pos = compute_target_position(_sun_target(), _mahon(), when)
        assert pos.computed_at.tzinfo is not None


class TestComputeTargetPositionDispatcher:
    @pytest.mark.parametrize("target_type", ["lunar", "planetary", "deep_sky"])
    def test_non_solar_targets_raise_with_sprint_hint(self, target_type: str) -> None:
        target = Target(name="Test", type=target_type)  # type: ignore[arg-type]
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        with pytest.raises(NotImplementedError, match="Sprint"):
            compute_target_position(target, _mahon(), when)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/test_ephemeris_positions.py -v
```

Expected: ImportError on `compute_target_position`.

- [ ] **Step 3: Implement `compute_target_position`**

Replace `src/nadir/core/ephemeris/positions.py` with the full version (overwrite the partial file from Task 4):

```python
"""Compute apparent positions of celestial targets from an observer.

Astropy is configured at module import to forbid network access:
``iers.conf.auto_download = False`` keeps the IERS-B table bundled with the
installed astropy version (precision < 1 arcsec, sufficient for framing).
``iers.conf.iers_degraded_accuracy = "ignore"`` lets the library serve dates
near the IERS-B edge without raising.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime

from astropy import units as u
from astropy.coordinates import AltAz, EarthLocation, get_sun
from astropy.time import Time
from astropy.utils import iers

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.schemas import Location, Target

iers.conf.auto_download = False
iers.conf.iers_degraded_accuracy = "ignore"

# Mean apparent angular diameter of the Sun at 1 AU (arcminutes).
# Source: IAU nominal solar values, derived from R_sun / 1 AU.
_SUN_MEAN_ANGULAR_DIAMETER_ARCMIN: float = 31.989


def compute_target_position(
    target: Target, location: Location, when: datetime
) -> TargetPosition:
    """Compute the apparent position of a celestial target from an observer.

    Args:
        target: The celestial target. Sprint 2 v0 supports only ``type="solar"``.
        location: Observer's position on Earth.
        when: UTC instant of observation. Must be timezone-aware.

    Returns:
        A frozen :class:`TargetPosition` snapshot.

    Raises:
        NotImplementedError: If ``target.type`` is not ``"solar"``.
    """
    if target.type == "solar":
        return _compute_solar_position(location, when)
    raise NotImplementedError(
        f"target.type={target.type!r} arrives in Sprint 2.5+ "
        f"(lunar / planetary) or Sprint 3+ (deep_sky); only 'solar' is "
        f"supported in Sprint 2 v0."
    )


def _compute_solar_position(location: Location, when: datetime) -> TargetPosition:
    earth_loc = EarthLocation(
        lat=location.latitude * u.deg,
        lon=location.longitude * u.deg,
        height=location.elevation_m * u.m,
    )
    t = Time(when)
    sun_icrs = get_sun(t)
    altaz = sun_icrs.transform_to(AltAz(obstime=t, location=earth_loc))

    altitude_deg = float(altaz.alt.deg)
    azimuth_deg = float(altaz.az.deg) % 360.0
    distance_au = float(sun_icrs.distance.to(u.au).value)
    angular_diameter_arcmin = _SUN_MEAN_ANGULAR_DIAMETER_ARCMIN / distance_au
    airmass = (
        _kasten_young_airmass(altitude_deg) if altitude_deg > 0 else None
    )

    return TargetPosition(
        target=Target(name="Sun", type="solar"),
        location=location,
        observed_at=when,
        computed_at=datetime.now(UTC),
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
        airmass=airmass,
        angular_diameter_arcmin=angular_diameter_arcmin,
        distance_au=distance_au,
    )


def _kasten_young_airmass(altitude_deg: float) -> float:
    """Kasten & Young (1989) airmass for an altitude above the horizon.

    Precondition: ``altitude_deg`` must be > 0. Below-horizon callers must
    short-circuit and pass ``None`` upstream.
    """
    h = altitude_deg
    return 1.0 / (
        math.sin(math.radians(h)) + 0.50572 * (h + 6.07995) ** -1.6364
    )
```

- [ ] **Step 4: Update package re-exports**

Replace `src/nadir/core/ephemeris/__init__.py`:

```python
"""Pure ephemeris calculations for celestial targets. No I/O at runtime."""

from __future__ import annotations

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.ephemeris.schemas import TargetPosition

__all__ = ["TargetPosition", "compute_target_position"]
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/test_ephemeris_positions.py tests/test_ephemeris_kasten_young.py -v
```

Expected: 12 passed.

- [ ] **Step 6: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 7: Commit**

```bash
git add src/nadir/core/ephemeris/ tests/test_ephemeris_positions.py
git commit -m "$(cat <<'EOF'
feat(ephemeris): implement compute_target_position (solar v0) and dispatcher

Public dispatcher routes by target.type. Sprint 2 v0 implements only the
solar branch via astropy's get_sun + AltAz transform; lunar / planetary /
deep_sky branches raise NotImplementedError pointing at the Sprint that
adds them (2.5 / 3+) per ADR-0002.

Solar branch: angular diameter derived from astropy distance via the IAU
mean of 31.989' at 1 AU; airmass via Kasten-Young when above horizon, None
when below. observed_at preserved from the caller; computed_at stamped at
call time for audit.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 6: `compose_frame`

**Files:**
- Create: `src/nadir/core/framing/compose.py`
- Create: `tests/test_framing_compose.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_framing_compose.py`:

```python
"""Tests for nadir.core.framing.compose.compose_frame."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.schemas import FrameDescription
from nadir.core.schemas import Equipment, Location, Target


def _location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _heliostar_native() -> Equipment:
    return Equipment(
        telescope="HelioStar 100Ha",
        focal_length_mm=800.0,
        aperture_mm=100.0,
        camera="ASI432MM",
        pixel_um=9.0,
        sensor_width_mm=14.47,
        sensor_height_mm=9.94,
        barlow=1.0,
    )


def _heliostar_5x() -> Equipment:
    return Equipment(
        telescope="HelioStar 100Ha",
        focal_length_mm=800.0,
        aperture_mm=100.0,
        camera="ASI432MM",
        pixel_um=9.0,
        sensor_width_mm=14.47,
        sensor_height_mm=9.94,
        barlow=5.0,
    )


def _sun_position() -> TargetPosition:
    return TargetPosition(
        target=Target(name="Sun", type="solar"),
        location=_location(),
        observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
        computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        altitude_deg=35.4,
        azimuth_deg=178.2,
        airmass=1.74,
        angular_diameter_arcmin=31.6,
        distance_au=1.012,
    )


class TestComposeFrame:
    def test_native_heliostar_fits_sun_in_frame(self) -> None:
        """800mm + ASI432 (14.47x9.94mm) -> FOV ~ 1.04 x 0.71 deg vs Sun ~ 0.53 deg."""
        frame = compose_frame(_sun_position(), _heliostar_native())
        assert isinstance(frame, FrameDescription)
        assert frame.target_fits_in_frame is True
        assert frame.fov_width_deg > 1.0
        assert frame.image_scale_arcsec_per_px == pytest.approx(2.32, abs=1e-2)

    def test_5x_barlow_does_not_fit_sun(self) -> None:
        """4000mm tightens FOV to ~0.21 x 0.14 deg, smaller than Sun ~0.53 deg."""
        frame = compose_frame(_sun_position(), _heliostar_5x())
        assert frame.target_fits_in_frame is False
        assert frame.fov_width_deg < 0.5
        assert frame.image_scale_arcsec_per_px == pytest.approx(0.464, abs=1e-2)

    def test_sampling_verdict_propagated(self) -> None:
        frame = compose_frame(_sun_position(), _heliostar_5x(), seeing_arcsec=0.9)
        assert frame.sampling.verdict in {"undersampled", "well-sampled", "oversampled"}

    def test_seeing_default_is_2_arcsec(self) -> None:
        # With seeing=2 and scale=2.32 (native), nyquist=4.64; seeing < 0.7*4.64 -> oversampled
        frame = compose_frame(_sun_position(), _heliostar_native())
        assert frame.sampling.verdict == "oversampled"

    def test_target_position_preserved(self) -> None:
        pos = _sun_position()
        frame = compose_frame(pos, _heliostar_5x())
        assert frame.target_position is pos

    def test_equipment_preserved(self) -> None:
        eq = _heliostar_5x()
        frame = compose_frame(_sun_position(), eq)
        assert frame.equipment is eq
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/test_framing_compose.py -v
```

Expected: ImportError on `compose_frame`.

- [ ] **Step 3: Implement `compose_frame`**

Create `src/nadir/core/framing/compose.py`:

```python
"""Compose a TargetPosition with Equipment into a full FrameDescription."""

from __future__ import annotations

from datetime import UTC, datetime

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.schemas import FrameDescription
from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.core.schemas import Equipment

_TARGET_FIT_MARGIN: float = 0.9  # claim "fits" only when target uses < 90% of FOV


def compose_frame(
    target_position: TargetPosition,
    equipment: Equipment,
    *,
    seeing_arcsec: float = 2.0,
) -> FrameDescription:
    """Compose a target position with equipment FOV and a sampling verdict.

    Args:
        target_position: Output of ``compute_target_position``.
        equipment: Telescope + camera + Barlow stack.
        seeing_arcsec: Expected FWHM seeing for the sampling check. Defaults
            to 2.0 (typical Madrid sky); will become a fed-in value once the
            seeing forecast feed (Sprint 2.5+) lands.

    Returns:
        A frozen :class:`FrameDescription`.
    """
    focal = equipment.effective_focal_mm
    scale = compute_image_scale(focal, equipment.pixel_um)
    fov_w_deg, fov_h_deg = compute_fov(
        focal, equipment.sensor_width_mm, equipment.sensor_height_mm
    )
    sampling = check_sampling(scale, expected_seeing_arcsec=seeing_arcsec)

    target_diameter_deg = target_position.angular_diameter_arcmin / 60.0
    target_fits_in_frame = target_diameter_deg < (
        min(fov_w_deg, fov_h_deg) * _TARGET_FIT_MARGIN
    )

    return FrameDescription(
        computed_at=datetime.now(UTC),
        location=target_position.location,
        equipment=equipment,
        target_position=target_position,
        image_scale_arcsec_per_px=scale,
        fov_width_deg=fov_w_deg,
        fov_height_deg=fov_h_deg,
        target_fits_in_frame=target_fits_in_frame,
        sampling=sampling,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/test_framing_compose.py -v
```

Expected: 6 passed.

- [ ] **Step 5: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 6: Commit**

```bash
git add src/nadir/core/framing/compose.py tests/test_framing_compose.py
git commit -m "$(cat <<'EOF'
feat(framing): add compose_frame composing TargetPosition + Equipment

Pure function that reuses core.imaging primitives (image scale, FOV,
sampling check). Sun-fits-in-frame uses a 90% margin so the verdict only
flips to True when there is breathing room. Default seeing of 2 arcsec
matches typical Madrid sky; designed to be replaced by a feed-injected
value when the seeing forecast feed lands in Sprint 2.5+.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 7: `render_svg` + snapshot tests

**Files:**
- Create: `src/nadir/core/framing/svg.py`
- Modify: `src/nadir/core/framing/__init__.py`
- Create: `tests/test_framing_svg.py`
- Create: `tests/fixtures/svg/sun_native_heliostar.svg`
- Create: `tests/fixtures/svg/sun_5x_barlow.svg`

- [ ] **Step 1: Write failing tests (will use snapshot files generated in Step 4)**

Create `tests/test_framing_svg.py`:

```python
"""Tests for nadir.core.framing.svg.render_svg."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.schemas import FrameDescription
from nadir.core.framing.svg import render_svg
from nadir.core.schemas import Equipment, Location, Target

_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "svg"


def _location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _heliostar(barlow: float) -> Equipment:
    return Equipment(
        telescope="HelioStar 100Ha",
        focal_length_mm=800.0,
        aperture_mm=100.0,
        camera="ASI432MM",
        pixel_um=9.0,
        sensor_width_mm=14.47,
        sensor_height_mm=9.94,
        barlow=barlow,
    )


def _sun_position(altitude_deg: float = 35.4) -> TargetPosition:
    return TargetPosition(
        target=Target(name="Sun", type="solar"),
        location=_location(),
        observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
        computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        altitude_deg=altitude_deg,
        azimuth_deg=178.2,
        airmass=1.74 if altitude_deg > 0 else None,
        angular_diameter_arcmin=31.6,
        distance_au=1.012,
    )


def _frame_native() -> FrameDescription:
    return compose_frame(_sun_position(), _heliostar(barlow=1.0))


def _frame_5x() -> FrameDescription:
    return compose_frame(_sun_position(), _heliostar(barlow=5.0))


def _frame_below_horizon() -> FrameDescription:
    return compose_frame(_sun_position(altitude_deg=-12.3), _heliostar(barlow=1.0))


class TestRenderSvgStructure:
    def test_starts_with_svg_open_tag(self) -> None:
        svg = render_svg(_frame_native())
        assert svg.startswith("<svg")

    def test_ends_with_svg_close_tag(self) -> None:
        svg = render_svg(_frame_native())
        assert svg.rstrip().endswith("</svg>")

    def test_contains_solar_disk_circle(self) -> None:
        svg = render_svg(_frame_native())
        assert "<circle" in svg
        assert "#ffb000" in svg

    def test_contains_fov_rectangle(self) -> None:
        svg = render_svg(_frame_native())
        assert "<rect" in svg
        assert "#ff3030" in svg

    def test_contains_cardinal_labels(self) -> None:
        svg = render_svg(_frame_native())
        for cardinal in ("N", "E", "S", "W"):
            assert f">{cardinal}<" in svg

    def test_below_horizon_includes_banner(self) -> None:
        svg = render_svg(_frame_below_horizon())
        assert "below horizon" in svg.lower()

    def test_above_horizon_omits_banner(self) -> None:
        svg = render_svg(_frame_native())
        assert "below horizon" not in svg.lower()


class TestRenderSvgDispatcher:
    def test_non_solar_target_raises(self) -> None:
        # Build a synthetic FrameDescription with a non-solar target_position
        pos = TargetPosition(
            target=Target(name="Moon", type="lunar"),
            location=_location(),
            observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
            computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
            altitude_deg=35.0,
            azimuth_deg=180.0,
            airmass=1.74,
            angular_diameter_arcmin=31.0,
            distance_au=0.0026,
        )
        frame = compose_frame(pos, _heliostar(barlow=1.0))
        with pytest.raises(NotImplementedError, match="Sprint"):
            render_svg(frame)


class TestRenderSvgSnapshots:
    def test_native_heliostar_matches_snapshot(self) -> None:
        actual = render_svg(_frame_native())
        expected = (_FIXTURE_DIR / "sun_native_heliostar.svg").read_text(encoding="utf-8")
        assert actual == expected

    def test_5x_barlow_matches_snapshot(self) -> None:
        actual = render_svg(_frame_5x())
        expected = (_FIXTURE_DIR / "sun_5x_barlow.svg").read_text(encoding="utf-8")
        assert actual == expected
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/test_framing_svg.py -v
```

Expected: ImportError on `render_svg`.

- [ ] **Step 3: Implement `render_svg`**

Create `src/nadir/core/framing/svg.py`:

```python
"""Render a FrameDescription as a deterministic SVG string.

Hand-rolled — no matplotlib. The SVG is constructed via f-strings with
fixed-precision floats so the output is byte-stable for snapshot testing.
Layout coordinates are computed in arcminutes of sky and projected onto a
600x600 px canvas.

User-supplied strings (currently only ``location.name``) are escaped via
``html.escape`` before interpolation — Nominatim display_names can contain
``&`` (and rarer XML specials), which would produce malformed SVG.
"""

from __future__ import annotations

from html import escape

from nadir.core.framing.schemas import FrameDescription

_CANVAS_PX: int = 600
_CENTER: float = _CANVAS_PX / 2.0
_BG_COLOR: str = "#0a0a1a"
_SUN_COLOR: str = "#ffb000"
_FOV_STROKE: str = "#ff3030"
_TEXT_COLOR: str = "#ffffff"
_BANNER_COLOR: str = "#ff8080"


def render_svg(frame: FrameDescription) -> str:
    """Render a FrameDescription as an SVG string.

    Dispatches on ``frame.target_position.target.type``. Sprint 2 v0 only
    handles the solar case; other types raise NotImplementedError.
    """
    target_type = frame.target_position.target.type
    if target_type == "solar":
        return _render_solar(frame)
    raise NotImplementedError(
        f"SVG rendering for target.type={target_type!r} arrives in "
        f"Sprint 2.5+ (lunar / planetary) or Sprint 3+ (deep_sky)."
    )


def _render_solar(frame: FrameDescription) -> str:
    target_diameter_arcmin = frame.target_position.angular_diameter_arcmin
    fov_w_arcmin = frame.fov_width_deg * 60.0
    fov_h_arcmin = frame.fov_height_deg * 60.0

    scene_arcmin = max(
        target_diameter_arcmin * 1.5,
        fov_w_arcmin * 1.2,
        fov_h_arcmin * 1.2,
    )
    px_per_arcmin = _CANVAS_PX / scene_arcmin

    sun_radius_px = (target_diameter_arcmin / 2.0) * px_per_arcmin
    fov_w_px = fov_w_arcmin * px_per_arcmin
    fov_h_px = fov_h_arcmin * px_per_arcmin
    fov_x = _CENTER - fov_w_px / 2.0
    fov_y = _CENTER - fov_h_px / 2.0

    pos = frame.target_position
    location = frame.location
    title = (
        f"Sun from {escape(location.name, quote=False)} at "
        f"{pos.observed_at.strftime('%Y-%m-%d %H:%M')} UTC"
    )
    fov_label = (
        f"FOV: {frame.fov_width_deg:.3f} x {frame.fov_height_deg:.3f} deg"
    )
    scale_label = f"Scale: {frame.image_scale_arcsec_per_px:.3f} arcsec/px"
    alt_label = f"Alt: {pos.altitude_deg:.1f} deg"
    az_label = f"Az: {pos.azimuth_deg:.1f} deg"
    airmass_label = (
        f"Airmass: {pos.airmass:.2f}" if pos.airmass is not None else "Airmass: N/A"
    )
    sampling_label = f"Sampling: {frame.sampling.verdict}"

    banner = ""
    if pos.altitude_deg <= 0:
        banner = (
            f'  <text x="{_CENTER:.2f}" y="60" fill="{_BANNER_COLOR}" '
            f'font-size="20" text-anchor="middle">'
            f"Sun is below horizon (alt = {pos.altitude_deg:.1f} deg)"
            f"</text>\n"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {_CANVAS_PX} {_CANVAS_PX}" '
        f'width="{_CANVAS_PX}" height="{_CANVAS_PX}">\n'
        f'  <rect x="0" y="0" width="{_CANVAS_PX}" height="{_CANVAS_PX}" '
        f'fill="{_BG_COLOR}"/>\n'
        f'  <circle cx="{_CENTER:.2f}" cy="{_CENTER:.2f}" '
        f'r="{sun_radius_px:.2f}" fill="{_SUN_COLOR}"/>\n'
        f'  <rect x="{fov_x:.2f}" y="{fov_y:.2f}" '
        f'width="{fov_w_px:.2f}" height="{fov_h_px:.2f}" '
        f'fill="none" stroke="{_FOV_STROKE}" stroke-width="2"/>\n'
        f'  <text x="20" y="30" fill="{_TEXT_COLOR}" font-size="16">{title}</text>\n'
        f'  <text x="20" y="{_CANVAS_PX - 110:.0f}" fill="{_TEXT_COLOR}" font-size="14">{fov_label}</text>\n'
        f'  <text x="20" y="{_CANVAS_PX - 90:.0f}" fill="{_TEXT_COLOR}" font-size="14">{scale_label}</text>\n'
        f'  <text x="20" y="{_CANVAS_PX - 70:.0f}" fill="{_TEXT_COLOR}" font-size="14">{alt_label}</text>\n'
        f'  <text x="20" y="{_CANVAS_PX - 50:.0f}" fill="{_TEXT_COLOR}" font-size="14">{az_label}</text>\n'
        f'  <text x="20" y="{_CANVAS_PX - 30:.0f}" fill="{_TEXT_COLOR}" font-size="14">{airmass_label}</text>\n'
        f'  <text x="20" y="{_CANVAS_PX - 10:.0f}" fill="{_TEXT_COLOR}" font-size="14">{sampling_label}</text>\n'
        f'  <text x="{_CENTER:.0f}" y="20" fill="{_TEXT_COLOR}" font-size="14" text-anchor="middle">N</text>\n'
        f'  <text x="{_CANVAS_PX - 12:.0f}" y="{_CENTER:.0f}" fill="{_TEXT_COLOR}" font-size="14" text-anchor="end">E</text>\n'
        f'  <text x="{_CENTER:.0f}" y="{_CANVAS_PX - 6:.0f}" fill="{_TEXT_COLOR}" font-size="14" text-anchor="middle">S</text>\n'
        f'  <text x="14" y="{_CENTER:.0f}" fill="{_TEXT_COLOR}" font-size="14">W</text>\n'
        f"{banner}"
        f"</svg>\n"
    )
```

- [ ] **Step 4: Update package re-exports**

Replace `src/nadir/core/framing/__init__.py`:

```python
"""Pure framing calculations: composing a target snapshot with equipment FOV."""

from __future__ import annotations

from nadir.core.framing.compose import compose_frame
from nadir.core.framing.schemas import FrameDescription
from nadir.core.framing.svg import render_svg

__all__ = ["FrameDescription", "compose_frame", "render_svg"]
```

- [ ] **Step 5: Generate the snapshot fixtures**

```bash
mkdir -p tests/fixtures/svg
uv run python -c "
from datetime import UTC, datetime
from pathlib import Path

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.svg import render_svg
from nadir.core.schemas import Equipment, Location, Target

loc = Location(name='Mahón', latitude=39.8896, longitude=4.2658, elevation_m=16.0)
pos = TargetPosition(
    target=Target(name='Sun', type='solar'),
    location=loc,
    observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
    computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
    altitude_deg=35.4, azimuth_deg=178.2, airmass=1.74,
    angular_diameter_arcmin=31.6, distance_au=1.012,
)
eq_native = Equipment(telescope='HelioStar 100Ha', focal_length_mm=800.0, aperture_mm=100.0,
    camera='ASI432MM', pixel_um=9.0, sensor_width_mm=14.47, sensor_height_mm=9.94, barlow=1.0)
eq_5x = eq_native.model_copy(update={'barlow': 5.0})

Path('tests/fixtures/svg/sun_native_heliostar.svg').write_text(render_svg(compose_frame(pos, eq_native)), encoding='utf-8')
Path('tests/fixtures/svg/sun_5x_barlow.svg').write_text(render_svg(compose_frame(pos, eq_5x)), encoding='utf-8')
print('snapshots written')
"
```

Expected: `snapshots written`. Inspect both SVGs visually in a browser to confirm they look right (Sun centered, FOV rectangle correct size).

- [ ] **Step 6: Run tests to verify they pass**

```bash
uv run pytest tests/test_framing_svg.py -v
```

Expected: 10 passed.

- [ ] **Step 7: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 8: Commit**

```bash
git add src/nadir/core/framing/svg.py src/nadir/core/framing/__init__.py tests/test_framing_svg.py tests/fixtures/svg/
git commit -m "$(cat <<'EOF'
feat(framing): hand-rolled SVG renderer with snapshot tests

Deterministic byte-stable SVG via f-strings with fixed-precision floats.
Renderer dispatches on target.type; v0 only renders solar (others raise
NotImplementedError per ADR-0002).

Layout: 600x600 canvas, Sun centered, FOV rectangle proportional, four
cardinal labels, footer with FOV / scale / alt / az / airmass / sampling
verdict. When altitude <= 0 a banner says so explicitly.

Snapshot fixtures cover both the native HelioStar (Sun fits in frame) and
the 5x Barlow (Sun overflows the FOV) cases.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 8: Extend `refresh_fixtures.py` and capture Nominatim + Open-Meteo fixtures

**Files:**
- Modify: `scripts/refresh_fixtures.py`
- Create: `tests/fixtures/feeds/nominatim/mahon_2026-04-26.json` (captured)
- Create: `tests/fixtures/feeds/open_meteo/elevation_mahon_2026-04-26.json` (captured)

- [ ] **Step 1: Update the fixture script**

Replace `scripts/refresh_fixtures.py` (rebuild the existing structure with two endpoint groups):

```python
"""Refresh JSON fixtures used by the feeds test suite.

Calls the live upstream endpoints once and writes the raw JSON payloads to
``tests/fixtures/feeds/<feed>/<name>_<date>.json``, where ``<date>`` is
today's UTC date.

Endpoints captured:
- NOAA SWPC: solar regions, GOES X-ray flux, planetary K-index
- Nominatim: geocoding for Mahón (used as canonical place fixture)
- Open-Meteo: elevation for Mahón

Usage::

    uv run python scripts/refresh_fixtures.py

Fails atomically per group: if any endpoint in a group errors, that group's
fixtures are not written. Other groups proceed independently.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, date, datetime
from importlib.metadata import version
from pathlib import Path
from typing import NamedTuple

import httpx

_TIMEOUT_SECONDS = 10.0
_FIXTURES_ROOT = (
    Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "feeds"
)

_NOAA_BASE = "https://services.swpc.noaa.gov"
_NOAA_DIR = _FIXTURES_ROOT / "noaa_swpc"
_NOMINATIM_DIR = _FIXTURES_ROOT / "nominatim"
_OPEN_METEO_DIR = _FIXTURES_ROOT / "open_meteo"

try:
    _PKG_VERSION = version("nadir-astro")
except Exception:  # pragma: no cover - source checkout without metadata
    _PKG_VERSION = "0.0.0"

_NOMINATIM_USER_AGENT = (
    f"nadir-astro/{_PKG_VERSION} (+https://github.com/nadir-astro)"
)


class _Endpoint(NamedTuple):
    name: str
    url: str
    headers: dict[str, str] | None = None


_NOAA_ENDPOINTS: tuple[_Endpoint, ...] = (
    _Endpoint("solar_regions", f"{_NOAA_BASE}/json/solar_regions.json"),
    _Endpoint("goes_xrays", f"{_NOAA_BASE}/json/goes/primary/xrays-6-hour.json"),
    _Endpoint("planetary_k_index", f"{_NOAA_BASE}/json/planetary_k_index_1m.json"),
)

_NOMINATIM_ENDPOINTS: tuple[_Endpoint, ...] = (
    _Endpoint(
        "mahon",
        "https://nominatim.openstreetmap.org/search?q=Mahón&format=json&limit=1",
        headers={"User-Agent": _NOMINATIM_USER_AGENT},
    ),
)

_OPEN_METEO_ENDPOINTS: tuple[_Endpoint, ...] = (
    _Endpoint(
        "elevation_mahon",
        "https://api.open-meteo.com/v1/elevation?latitude=39.8896&longitude=4.2658",
    ),
)


async def _fetch(
    client: httpx.AsyncClient, endpoint: _Endpoint
) -> tuple[_Endpoint, object]:
    response = await client.get(endpoint.url, headers=endpoint.headers or {})
    response.raise_for_status()
    return endpoint, response.json()


async def _fetch_group(
    endpoints: tuple[_Endpoint, ...],
) -> list[tuple[_Endpoint, object]]:
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        results: list[tuple[_Endpoint, object]] = await asyncio.gather(
            *(_fetch(client, endpoint) for endpoint in endpoints)
        )
        return results


def _write(
    out_dir: Path, endpoint: _Endpoint, payload: object, snapshot_date: date
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{endpoint.name}_{snapshot_date.isoformat()}.json"
    path = out_dir / filename
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def _run_group(
    label: str,
    endpoints: tuple[_Endpoint, ...],
    out_dir: Path,
    snapshot_date: date,
) -> int:
    print(f"Fetching {label} fixtures for {snapshot_date.isoformat()} (UTC)...")
    try:
        results = asyncio.run(_fetch_group(endpoints))
    except httpx.HTTPError as exc:
        print(f"  [error] {label} request failed: {exc}", file=sys.stderr)
        print(
            f"  No {label} fixtures were written. Re-run when the upstream is healthy.",
            file=sys.stderr,
        )
        return 1

    cwd = Path.cwd()
    for endpoint, payload in results:
        path = _write(out_dir, endpoint, payload, snapshot_date)
        size_kb = path.stat().st_size / 1024
        try:
            rel = path.relative_to(cwd)
        except ValueError:
            rel = path
        print(f"  [ok] {endpoint.name:<24s} -> {rel} ({size_kb:.1f} KB)")
    return 0


def main() -> int:
    snapshot_date = datetime.now(UTC).date()
    rc = 0
    rc |= _run_group("NOAA SWPC", _NOAA_ENDPOINTS, _NOAA_DIR, snapshot_date)
    rc |= _run_group("Nominatim", _NOMINATIM_ENDPOINTS, _NOMINATIM_DIR, snapshot_date)
    rc |= _run_group(
        "Open-Meteo", _OPEN_METEO_ENDPOINTS, _OPEN_METEO_DIR, snapshot_date
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Run ruff on the script**

```bash
uv run ruff check scripts/refresh_fixtures.py
```

Expected: clean.

- [ ] **Step 3: Run the script to capture fixtures**

```bash
uv run python scripts/refresh_fixtures.py
```

Expected: three groups succeed, six fixtures written total (three NOAA already exist for 2026-04-24; the new run also writes 2026-04-26 versions of those, plus the two new ones). Note: the older 2026-04-24 NOAA fixtures stay as-is (no overwrite); the new date suffixes coexist.

- [ ] **Step 4: Verify the new fixtures look sane**

```bash
jq 'length' tests/fixtures/feeds/nominatim/mahon_2026-04-26.json
jq '.elevation[0]' tests/fixtures/feeds/open_meteo/elevation_mahon_2026-04-26.json
```

Expected: Nominatim returns an array of length >= 1; Open-Meteo elevation is a positive float (typically 10-30 m for Mahón coastal area).

- [ ] **Step 5: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 6: Commit**

```bash
git add scripts/refresh_fixtures.py tests/fixtures/feeds/nominatim/ tests/fixtures/feeds/open_meteo/ tests/fixtures/feeds/noaa_swpc/
git commit -m "$(cat <<'EOF'
feat(scripts): extend refresh_fixtures with Nominatim + Open-Meteo capture

Three independent groups (NOAA SWPC, Nominatim, Open-Meteo) each fail
atomically without affecting siblings. Nominatim sends the User-Agent the
upstream's TOS requires. Capture run produces the 2026-04-26 fixtures used
by the new feed test suites.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 9: `feeds/nominatim.py`

**Files:**
- Create: `src/nadir/feeds/nominatim.py`
- Create: `tests/feeds/test_nominatim.py`

- [ ] **Step 1: Write failing tests**

Create `tests/feeds/test_nominatim.py`:

```python
"""Tests for nadir.feeds.nominatim."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.core.schemas import Location
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)
from nadir.feeds.nominatim import _USER_AGENT, geocode

_FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "feeds" / "nominatim"
_FIXTURE_DATE = "2026-04-26"
_BASE_URL = "https://nominatim.openstreetmap.org/search"


def _load_fixture(name: str) -> Any:
    path = _FIXTURE_DIR / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestGeocodeHappyPath:
    async def test_returns_location_for_known_query(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load_fixture("mahon"),
        )
        loc = await geocode("Mahón")
        assert isinstance(loc, Location)
        assert loc.latitude == pytest.approx(39.8896, abs=0.05)
        assert loc.longitude == pytest.approx(4.2658, abs=0.05)
        assert loc.elevation_m == 0.0  # nominatim never provides elevation
        assert "Mahón" in loc.name or "Maó" in loc.name

    async def test_sends_user_agent_header(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load_fixture("mahon"),
        )
        await geocode("Mahón")
        recorded = httpx_mock.get_requests()
        assert recorded[0].headers["User-Agent"] == _USER_AGENT


class TestGeocodeErrors:
    async def test_empty_array_raises_feed_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=ZZZNotARealPlaceZZZ&format=json&limit=1",
            json=[],
        )
        with pytest.raises(FeedParseError, match="no result"):
            await geocode("ZZZNotARealPlaceZZZ")

    async def test_missing_lat_raises_feed_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=[{"display_name": "Mahón", "lon": "4.2658"}],  # missing lat
        )
        with pytest.raises(FeedParseError):
            await geocode("Mahón")

    async def test_429_raises_feed_rate_limited(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            status_code=429,
        )
        with pytest.raises(FeedRateLimitedError):
            await geocode("Mahón")

    async def test_5xx_raises_feed_unavailable(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            status_code=503,
        )
        with pytest.raises(FeedUnavailableError):
            await geocode("Mahón")

    async def test_network_error_raises_feed_unavailable(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_exception(
            httpx.ConnectError("boom"),
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
        )
        with pytest.raises(FeedUnavailableError):
            await geocode("Mahón")


class TestGeocodeCaching:
    async def test_second_call_with_same_query_is_cache_hit(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_BASE_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load_fixture("mahon"),
        )
        first = await geocode("Mahón")
        second = await geocode("Mahón")
        assert first is second
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/feeds/test_nominatim.py -v
```

Expected: ImportError on `geocode`.

- [ ] **Step 3: Implement `geocode`**

Create `src/nadir/feeds/nominatim.py`:

```python
"""Nominatim (OpenStreetMap) geocoding feed.

Resolves a place name to a Location. Elevation is left at the schema default
(0.0); the composer in feeds/places.py augments with Open-Meteo. Per
Nominatim's TOS we send a descriptive User-Agent and cache aggressively
(24h) to stay well below the 1 req/s rate limit.
"""

from __future__ import annotations

from importlib.metadata import version
from typing import Any

import httpx

from nadir.core.schemas import Location
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

try:
    _PKG_VERSION = version("nadir-astro")
except Exception:  # pragma: no cover - editable installs without metadata
    _PKG_VERSION = "0.0.0"

_BASE_URL = "https://nominatim.openstreetmap.org/search"
_TIMEOUT_SECONDS = 10.0
_CACHE_SECONDS = 86400.0
_USER_AGENT = f"nadir-astro/{_PKG_VERSION} (+https://github.com/nadir-astro)"


@ttl_cached(seconds=_CACHE_SECONDS)
async def geocode(
    query: str, *, client: httpx.AsyncClient | None = None
) -> Location:
    """Resolve a place name to a Location (without elevation).

    Args:
        query: Name of the place, e.g. ``"Mahón"`` or ``"Mahón, España"``.
        client: Optional injected ``httpx.AsyncClient`` (tests, connection reuse).

    Returns:
        A :class:`Location` with ``elevation_m=0.0``. The composer in
        ``feeds.places.resolve_place`` augments elevation via Open-Meteo.

    Raises:
        FeedParseError: Empty result or response missing ``display_name`` /
            ``lat`` / ``lon`` fields.
        FeedRateLimitedError: 429 from Nominatim.
        FeedUnavailableError: Any other transport failure.
    """
    owned = client is None
    c = client or httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    try:
        try:
            response = await c.get(
                _BASE_URL,
                params={"q": query, "format": "json", "limit": 1},
                headers={"User-Agent": _USER_AGENT},
            )
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Nominatim unreachable: {exc}"
            ) from exc

        if response.status_code == 429:
            raise FeedRateLimitedError(f"Nominatim rate-limited for query={query!r}")
        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Nominatim returned {response.status_code}"
            ) from exc

        payload = response.json()
    finally:
        if owned:
            await c.aclose()

    return _parse(query, payload)


def _parse(query: str, payload: Any) -> Location:
    if not isinstance(payload, list):
        raise FeedParseError(
            f"Nominatim payload must be a JSON array, got {type(payload).__name__}"
        )
    if not payload:
        raise FeedParseError(f"Nominatim returned no result for query={query!r}")
    first = payload[0]
    if not isinstance(first, dict):
        raise FeedParseError(
            f"Nominatim entry must be a dict, got {type(first).__name__}"
        )
    try:
        return Location(
            name=str(first["display_name"]),
            latitude=float(first["lat"]),
            longitude=float(first["lon"]),
            elevation_m=0.0,
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise FeedParseError(
            f"Nominatim payload missing or malformed: {exc}"
        ) from exc
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/feeds/test_nominatim.py -v
```

Expected: 9 passed.

- [ ] **Step 5: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 6: Commit**

```bash
git add src/nadir/feeds/nominatim.py tests/feeds/test_nominatim.py
git commit -m "$(cat <<'EOF'
feat(feeds): add Nominatim geocoding feed

geocode(query) -> Location with elevation_m=0.0; the composer in
feeds/places.py augments with Open-Meteo elevation. Sends the descriptive
User-Agent the Nominatim TOS requires. Caches 24h to stay well below the
1 req/s rate limit. Standard typed-error contract: empty result or missing
fields -> FeedParseError, 429 -> FeedRateLimitedError, anything else ->
FeedUnavailableError.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 10: `feeds/open_meteo.py`

**Files:**
- Create: `src/nadir/feeds/open_meteo.py`
- Create: `tests/feeds/test_open_meteo.py`

- [ ] **Step 1: Write failing tests**

Create `tests/feeds/test_open_meteo.py`:

```python
"""Tests for nadir.feeds.open_meteo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.feeds.errors import FeedParseError, FeedUnavailableError
from nadir.feeds.open_meteo import get_elevation

_FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "feeds" / "open_meteo"
_FIXTURE_DATE = "2026-04-26"
_URL = "https://api.open-meteo.com/v1/elevation"


def _load_fixture(name: str) -> Any:
    path = _FIXTURE_DIR / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestGetElevationHappyPath:
    async def test_returns_elevation_meters(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json=_load_fixture("elevation_mahon"),
        )
        elevation = await get_elevation(39.8896, 4.2658)
        assert isinstance(elevation, float)
        assert 0.0 < elevation < 200.0  # Mahón is coastal


class TestGetElevationErrors:
    async def test_missing_elevation_key_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json={"foo": "bar"},
        )
        with pytest.raises(FeedParseError):
            await get_elevation(39.8896, 4.2658)

    async def test_empty_elevation_array_raises_parse_error(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json={"elevation": []},
        )
        with pytest.raises(FeedParseError):
            await get_elevation(39.8896, 4.2658)

    async def test_5xx_raises_feed_unavailable(self, httpx_mock: HTTPXMock) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            status_code=503,
        )
        with pytest.raises(FeedUnavailableError):
            await get_elevation(39.8896, 4.2658)

    async def test_network_error_raises_feed_unavailable(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_exception(
            httpx.ConnectError("boom"),
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
        )
        with pytest.raises(FeedUnavailableError):
            await get_elevation(39.8896, 4.2658)


class TestGetElevationCaching:
    async def test_second_call_with_same_coords_is_cache_hit(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_URL}?latitude=39.8896&longitude=4.2658",
            json=_load_fixture("elevation_mahon"),
        )
        first = await get_elevation(39.8896, 4.2658)
        second = await get_elevation(39.8896, 4.2658)
        assert first == second
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/feeds/test_open_meteo.py -v
```

Expected: ImportError on `get_elevation`.

- [ ] **Step 3: Implement `get_elevation`**

Create `src/nadir/feeds/open_meteo.py`:

```python
"""Open-Meteo elevation feed.

Maps (latitude, longitude) -> elevation in metres above sea level.
Open-Meteo is free, requires no API key, and has generous rate limits;
we still cache 24h since elevations are effectively immutable.
"""

from __future__ import annotations

from typing import Any

import httpx

from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import (
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

_BASE_URL = "https://api.open-meteo.com/v1/elevation"
_TIMEOUT_SECONDS = 10.0
_CACHE_SECONDS = 86400.0


@ttl_cached(seconds=_CACHE_SECONDS)
async def get_elevation(
    latitude: float,
    longitude: float,
    *,
    client: httpx.AsyncClient | None = None,
) -> float:
    """Return the elevation in metres above sea level at (lat, lon).

    Raises:
        FeedParseError: Response missing the ``elevation`` array or it is empty.
        FeedRateLimitedError: 429 from Open-Meteo.
        FeedUnavailableError: Any other transport failure.
    """
    owned = client is None
    c = client or httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
    try:
        try:
            response = await c.get(
                _BASE_URL,
                params={"latitude": latitude, "longitude": longitude},
            )
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Open-Meteo unreachable: {exc}"
            ) from exc

        if response.status_code == 429:
            raise FeedRateLimitedError("Open-Meteo rate-limited")
        try:
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FeedUnavailableError(
                f"Open-Meteo returned {response.status_code}"
            ) from exc

        payload = response.json()
    finally:
        if owned:
            await c.aclose()

    return _parse(payload)


def _parse(payload: Any) -> float:
    if not isinstance(payload, dict):
        raise FeedParseError(
            f"Open-Meteo payload must be a JSON object, got {type(payload).__name__}"
        )
    elevation = payload.get("elevation")
    if not isinstance(elevation, list) or not elevation:
        raise FeedParseError(
            "Open-Meteo payload missing non-empty 'elevation' array"
        )
    try:
        return float(elevation[0])
    except (ValueError, TypeError) as exc:
        raise FeedParseError(
            f"Open-Meteo elevation[0] is not a float: {exc}"
        ) from exc
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/feeds/test_open_meteo.py -v
```

Expected: 6 passed.

- [ ] **Step 5: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 6: Commit**

```bash
git add src/nadir/feeds/open_meteo.py tests/feeds/test_open_meteo.py
git commit -m "$(cat <<'EOF'
feat(feeds): add Open-Meteo elevation feed

get_elevation(lat, lon) -> float meters above sea level. No API key, 24h
cache. Standard typed-error contract.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 11: `feeds/places.py` composer

**Files:**
- Create: `src/nadir/feeds/places.py`
- Create: `tests/feeds/test_places.py`
- Modify: `src/nadir/feeds/__init__.py`

- [ ] **Step 1: Write failing tests**

Create `tests/feeds/test_places.py`:

```python
"""Tests for nadir.feeds.places.resolve_place (composer)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_httpx import HTTPXMock

from nadir.core.schemas import Location
from nadir.feeds.errors import FeedParseError
from nadir.feeds.places import resolve_place

_FIXTURE_DATE = "2026-04-26"
_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_OPEN_METEO_URL = "https://api.open-meteo.com/v1/elevation"


def _load(group: str, name: str) -> Any:
    path = (
        Path(__file__).parent.parent
        / "fixtures" / "feeds" / group / f"{name}_{_FIXTURE_DATE}.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))


class TestResolvePlaceHappyPath:
    async def test_combines_geocode_and_elevation(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load("nominatim", "mahon"),
        )
        # Real lat/lon from the fixture; the composer reuses them in the
        # second call. Use the fixture itself to discover the expected lat/lon.
        nominatim_payload = _load("nominatim", "mahon")
        lat = float(nominatim_payload[0]["lat"])
        lon = float(nominatim_payload[0]["lon"])
        httpx_mock.add_response(
            url=f"{_OPEN_METEO_URL}?latitude={lat}&longitude={lon}",
            json=_load("open_meteo", "elevation_mahon"),
        )
        loc = await resolve_place("Mahón")
        assert isinstance(loc, Location)
        assert loc.latitude == pytest.approx(lat)
        assert loc.longitude == pytest.approx(lon)
        assert loc.elevation_m > 0.0


class TestResolvePlaceFallbacks:
    async def test_open_meteo_failure_falls_back_to_zero_elevation(
        self, httpx_mock: HTTPXMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=_load("nominatim", "mahon"),
        )
        nominatim_payload = _load("nominatim", "mahon")
        lat = float(nominatim_payload[0]["lat"])
        lon = float(nominatim_payload[0]["lon"])
        httpx_mock.add_exception(
            httpx.ConnectError("boom"),
            url=f"{_OPEN_METEO_URL}?latitude={lat}&longitude={lon}",
        )
        with caplog.at_level(logging.WARNING, logger="nadir.feeds.places"):
            loc = await resolve_place("Mahón")
        assert loc.elevation_m == 0.0
        assert any("elevation" in rec.message for rec in caplog.records)

    async def test_nominatim_failure_propagates(
        self, httpx_mock: HTTPXMock
    ) -> None:
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=ZZZ&format=json&limit=1",
            json=[],
        )
        with pytest.raises(FeedParseError):
            await resolve_place("ZZZ")
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
uv run pytest tests/feeds/test_places.py -v
```

Expected: ImportError on `resolve_place`.

- [ ] **Step 3: Implement `resolve_place`**

Create `src/nadir/feeds/places.py`:

```python
"""Composer feed: combines Nominatim (name -> lat/lon) and Open-Meteo (lat/lon -> elevation).

Atomic from the consumer's perspective — one call returns a fully-populated
Location. If the elevation lookup fails, the Location is returned with
elevation_m=0.0 and a warning is logged; Nominatim failures propagate as-is.
"""

from __future__ import annotations

import logging

import httpx

from nadir.core.schemas import Location
from nadir.feeds import nominatim, open_meteo
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import FeedError

_logger = logging.getLogger(__name__)
_CACHE_SECONDS = 86400.0


@ttl_cached(seconds=_CACHE_SECONDS)
async def resolve_place(
    query: str, *, client: httpx.AsyncClient | None = None
) -> Location:
    """Geocode ``query`` and augment the result with real elevation.

    Args:
        query: Place name passed to Nominatim, e.g. ``"Mahón"``.
        client: Optional injected ``httpx.AsyncClient``.

    Returns:
        A :class:`Location` with elevation populated by Open-Meteo when the
        elevation lookup succeeds, otherwise ``elevation_m=0.0`` and a warning
        is logged.

    Raises:
        FeedError: Any failure of the underlying Nominatim call propagates
            (FeedParseError / FeedRateLimitedError / FeedUnavailableError).
    """
    loc = await nominatim.geocode(query, client=client)
    try:
        elevation = await open_meteo.get_elevation(
            loc.latitude, loc.longitude, client=client
        )
    except FeedError as exc:
        _logger.warning(
            "Open-Meteo elevation lookup failed for %s (lat=%.4f, lon=%.4f); "
            "falling back to elevation_m=0.0: %s",
            loc.name,
            loc.latitude,
            loc.longitude,
            exc,
        )
        return loc
    return loc.model_copy(update={"elevation_m": elevation})
```

- [ ] **Step 4: Update feeds package re-exports**

Replace `src/nadir/feeds/__init__.py`:

```python
"""External-data fetchers for Nadir (I/O lives here; core stays pure)."""

from __future__ import annotations

from nadir.feeds import nominatim, open_meteo, places
from nadir.feeds.base import Feed
from nadir.feeds.cache import clear_all_caches, ttl_cached
from nadir.feeds.errors import (
    FeedError,
    FeedParseError,
    FeedRateLimitedError,
    FeedUnavailableError,
)

__all__ = [
    "Feed",
    "FeedError",
    "FeedParseError",
    "FeedRateLimitedError",
    "FeedUnavailableError",
    "clear_all_caches",
    "nominatim",
    "open_meteo",
    "places",
    "ttl_cached",
]
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
uv run pytest tests/feeds/test_places.py -v
```

Expected: 3 passed.

- [ ] **Step 6: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 7: Commit**

```bash
git add src/nadir/feeds/places.py src/nadir/feeds/__init__.py tests/feeds/test_places.py
git commit -m "$(cat <<'EOF'
feat(feeds): add resolve_place composer of Nominatim + Open-Meteo

Atomic feed exposing a single call that returns a fully-populated Location.
Nominatim failures propagate; Open-Meteo failures degrade gracefully to
elevation_m=0.0 with a stdlib warning logged via logging.getLogger(__name__).

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 12: `nadir resolve` CLI command

**Files:**
- Modify: `src/nadir/cli/app.py`

- [ ] **Step 1: Add the `resolve` command**

Edit `src/nadir/cli/app.py`. After the existing imports add:

```python
from nadir.feeds import places as _places
```

After the existing `sun` command, add:

```python
@app.command()
def resolve(
    query: str = typer.Option(
        ..., "--query", "-q", help="Place name, e.g. 'Mahón'."
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Emit JSON instead of human-readable text."
    ),
) -> None:
    """Geocode a place name to a Location with elevation."""
    try:
        location = asyncio.run(_places.resolve_place(query))
    except FeedError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if json_output:
        typer.echo(location.model_dump_json(indent=2))
        return

    typer.echo(f"Name:      {location.name}")
    typer.echo(f"Latitude:  {location.latitude:.4f}°")
    typer.echo(f"Longitude: {location.longitude:.4f}°")
    typer.echo(f"Elevation: {location.elevation_m:.0f} m")
```

- [ ] **Step 2: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 3: Smoke-test against live network**

```bash
uv run nadir resolve --query "Mahón"
```

Expected: human-readable output with name / lat / lon / elevation. Then:

```bash
uv run nadir resolve --query "Mahón" --json
```

Expected: indented JSON object.

- [ ] **Step 4: Commit**

```bash
git add src/nadir/cli/app.py
git commit -m "$(cat <<'EOF'
feat(cli): add 'nadir resolve' for place name -> Location

Wrapper over feeds.places.resolve_place. Human-readable text by default,
--json flag for machine-readable output. FeedError -> exit 1 with message.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 13: `nadir frame` CLI command

**Files:**
- Modify: `src/nadir/cli/app.py`

- [ ] **Step 1: Add imports**

In `src/nadir/cli/app.py`, add to existing imports:

```python
from datetime import UTC, datetime
from pathlib import Path

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.svg import render_svg
from nadir.core.schemas import Equipment, Location
from nadir.core.targets.catalog import resolve_target
```

- [ ] **Step 2: Add the `frame` command**

After the `resolve` command, add:

```python
@app.command()
def frame(
    target: str = typer.Option(
        "Sun", "--target", help="Target name (Sprint 2 v0 supports 'Sun')."
    ),
    place: str | None = typer.Option(
        None, "--place", help="Place name (mutually exclusive with --lat/--lon)."
    ),
    lat: float | None = typer.Option(
        None, "--lat", help="Observer latitude in degrees."
    ),
    lon: float | None = typer.Option(
        None, "--lon", help="Observer longitude in degrees."
    ),
    elevation: float = typer.Option(
        0.0, "--elevation", help="Observer elevation in metres (used with --lat/--lon)."
    ),
    when: datetime | None = typer.Option(
        None, "--when", help="ISO 8601 UTC datetime; default: now."
    ),
    focal: float = typer.Option(..., "--focal", help="Focal length in mm."),
    aperture: float = typer.Option(..., "--aperture", help="Aperture in mm."),
    pixel: float = typer.Option(..., "--pixel", help="Pixel pitch in microns."),
    sensor_w: float = typer.Option(..., "--sensor-w", help="Sensor width in mm."),
    sensor_h: float = typer.Option(..., "--sensor-h", help="Sensor height in mm."),
    barlow: float = typer.Option(1.0, "--barlow", help="Barlow / reducer multiplier."),
    telescope: str = typer.Option("", "--telescope", help="Telescope label (optional)."),
    camera: str = typer.Option("", "--camera", help="Camera label (optional)."),
    seeing: float = typer.Option(2.0, "--seeing", help="Expected FWHM seeing in arcsec."),
    out: Path | None = typer.Option(
        None, "--out", help="Write the SVG to this path; default: stdout."
    ),
) -> None:
    """Compose a target framing description (FOV-on-target) with an SVG."""
    if place is None and (lat is None or lon is None):
        typer.echo(
            "Error: must provide either --place or both --lat and --lon.",
            err=True,
        )
        raise typer.Exit(code=2)
    if place is not None and (lat is not None or lon is not None):
        typer.echo(
            "Error: --place is mutually exclusive with --lat/--lon.", err=True
        )
        raise typer.Exit(code=2)

    try:
        if place is not None:
            location = asyncio.run(_places.resolve_place(place))
        else:
            assert lat is not None and lon is not None
            location = Location(
                name=f"({lat:.4f}, {lon:.4f})",
                latitude=lat,
                longitude=lon,
                elevation_m=elevation,
            )
    except FeedError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    equipment = Equipment(
        telescope=telescope,
        focal_length_mm=focal,
        aperture_mm=aperture,
        camera=camera,
        pixel_um=pixel,
        sensor_width_mm=sensor_w,
        sensor_height_mm=sensor_h,
        barlow=barlow,
    )
    observed_at = when if when is not None else datetime.now(UTC)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=UTC)

    try:
        target_obj = resolve_target(target)
        target_pos = compute_target_position(target_obj, location, observed_at)
    except (ValueError, NotImplementedError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    frame_desc = compose_frame(target_pos, equipment, seeing_arcsec=seeing)
    svg = render_svg(frame_desc)

    typer.echo(f"Target:    {target_obj.name}")
    typer.echo(f"Location:  {location.name} ({location.latitude:.4f}°, {location.longitude:.4f}°, {location.elevation_m:.0f} m)")
    typer.echo(f"When:      {observed_at.isoformat()}")
    typer.echo(f"Altitude:  {target_pos.altitude_deg:.2f}°")
    typer.echo(f"Azimuth:   {target_pos.azimuth_deg:.2f}°")
    if target_pos.airmass is not None:
        typer.echo(f"Airmass:   {target_pos.airmass:.2f}")
    else:
        typer.echo("Airmass:   N/A (below horizon)")
    typer.echo(f"FOV:       {frame_desc.fov_width_deg:.3f}° x {frame_desc.fov_height_deg:.3f}°")
    typer.echo(f"Scale:     {frame_desc.image_scale_arcsec_per_px:.3f} arcsec/px")
    typer.echo(f"Sampling:  {frame_desc.sampling.verdict}")
    typer.echo(f"Fits:      {'yes' if frame_desc.target_fits_in_frame else 'no'}")

    if out is not None:
        out.write_text(svg, encoding="utf-8")
        typer.echo(f"\nSVG written to {out}")
    else:
        typer.echo("")
        typer.echo(svg)
```

- [ ] **Step 3: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 4: Smoke test against live network**

```bash
uv run nadir frame --target Sun --place "Mahón" --when 2026-08-12T17:00 \
    --focal 4000 --aperture 100 --pixel 9.0 \
    --sensor-w 14.47 --sensor-h 9.94 --barlow 5.0 \
    --out /tmp/eclipse-mahon.svg
```

Expected: facts printed; SVG written. Open `/tmp/eclipse-mahon.svg` in a browser and confirm Sun + FOV rectangle look right.

- [ ] **Step 5: Commit**

```bash
git add src/nadir/cli/app.py
git commit -m "$(cat <<'EOF'
feat(cli): add 'nadir frame' for FOV-on-target composition

Verbose-but-explicit CLI: --place or --lat/--lon required (mutually
exclusive); equipment as flat flags; --when defaults to now UTC; --out
writes SVG to file else stdout. Errors map to exit codes (2 = bad usage,
1 = upstream / target / not implemented). No defaults of equipment values
to keep the tool usable for any user, not just the maintainer.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 14: MCP `resolve_place` tool

**Files:**
- Modify: `src/nadir/mcp/server.py`

- [ ] **Step 1: Add the tool**

Edit `src/nadir/mcp/server.py`. Add to imports:

```python
from nadir.feeds import places as _places
```

After the `sun_now` tool, add:

```python
@mcp.tool
async def resolve_place(query: str) -> dict[str, Any]:
    """Geocode a place name to a Location with elevation.

    Combines Nominatim (name -> lat/lon) and Open-Meteo (lat/lon -> elevation_m).
    Open-Meteo failures degrade gracefully to elevation_m=0.0 with a logged
    warning; Nominatim failures propagate as-is.

    Args:
        query: Place name, e.g. "Mahón" or "Mahón, España".

    Returns:
        Dict with keys: name, latitude, longitude, elevation_m, bortle.
    """
    location = await _places.resolve_place(query)
    return location.model_dump(mode="json")
```

- [ ] **Step 2: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 3: Commit**

```bash
git add src/nadir/mcp/server.py
git commit -m "$(cat <<'EOF'
feat(mcp): add resolve_place tool

Thin wrapper over feeds.places.resolve_place. Returns the model_dump JSON
shape directly — clients deserialise into a Location object as needed.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 15: MCP `frame` tool

**Files:**
- Modify: `src/nadir/mcp/server.py`

- [ ] **Step 1: Add imports and the tool**

Edit `src/nadir/mcp/server.py`. Add to imports:

```python
from datetime import datetime

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.svg import render_svg
from nadir.core.schemas import Equipment, Location
from nadir.core.targets.catalog import resolve_target
```

After `resolve_place`, add:

```python
@mcp.tool
async def frame(
    target: str,
    location: dict[str, Any],
    equipment: dict[str, Any],
    when: datetime,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Compose a target framing description (FOV-on-target) with optional SVG.

    Sprint 2 v0 supports target='Sun' (case-insensitive). Other targets raise
    NotImplementedError pointing at the Sprint that adds them (2.5 for
    lunar / planetary, 3+ for deep-sky).

    Args:
        target: Target name; resolved via core.targets.catalog.resolve_target.
        location: Serialised Location dict (name, latitude, longitude,
            elevation_m, bortle).
        equipment: Serialised Equipment dict (telescope, focal_length_mm,
            aperture_mm, camera, pixel_um, sensor_width_mm, sensor_height_mm,
            barlow).
        when: UTC instant. Must be timezone-aware in the JSON ISO string.
        seeing_arcsec: Expected FWHM seeing for the sampling check.
        include_svg: When True (default), the response includes a 'svg' key
            with the rendered SVG string.

    Returns:
        Dict with FrameDescription fields plus optional 'svg'.
    """
    target_obj = resolve_target(target)
    loc = Location.model_validate(location)
    eq = Equipment.model_validate(equipment)
    target_pos = compute_target_position(target_obj, loc, when)
    frame_desc = compose_frame(target_pos, eq, seeing_arcsec=seeing_arcsec)
    payload = frame_desc.model_dump(mode="json")
    if include_svg:
        payload["svg"] = render_svg(frame_desc)
    return payload
```

- [ ] **Step 2: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 3: Commit**

```bash
git add src/nadir/mcp/server.py
git commit -m "$(cat <<'EOF'
feat(mcp): add frame tool composing ephemeris + framing + SVG

Inputs as JSON dicts (Location, Equipment, datetime, etc.) validated with
Pydantic.model_validate so deserialisation errors surface field-by-field.
The 'svg' key is included by default; agents that only need numbers can
opt out via include_svg=False.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 16: End-to-end MCP integration test

**Files:**
- Create: `tests/test_mcp_frame.py`

- [ ] **Step 1: Write the integration test**

Create `tests/test_mcp_frame.py`:

```python
"""End-to-end test for the MCP 'frame' tool with mocked feeds."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pytest_httpx import HTTPXMock

from nadir.mcp.server import frame, resolve_place

_FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "feeds"
_FIXTURE_DATE = "2026-04-26"
_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_OPEN_METEO_URL = "https://api.open-meteo.com/v1/elevation"


def _load(group: str, name: str) -> Any:
    path = _FIXTURE_ROOT / group / f"{name}_{_FIXTURE_DATE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class TestMcpResolvePlace:
    async def test_returns_full_location_dict(self, httpx_mock: HTTPXMock) -> None:
        nominatim_payload = _load("nominatim", "mahon")
        lat = float(nominatim_payload[0]["lat"])
        lon = float(nominatim_payload[0]["lon"])
        httpx_mock.add_response(
            url=f"{_NOMINATIM_URL}?q=Mah%C3%B3n&format=json&limit=1",
            json=nominatim_payload,
        )
        httpx_mock.add_response(
            url=f"{_OPEN_METEO_URL}?latitude={lat}&longitude={lon}",
            json=_load("open_meteo", "elevation_mahon"),
        )
        result = await resolve_place("Mahón")
        assert {"name", "latitude", "longitude", "elevation_m", "bortle"} <= result.keys()
        assert result["elevation_m"] > 0


class TestMcpFrame:
    async def test_full_pipeline_solar(self) -> None:
        location_dict = {
            "name": "Mahón",
            "latitude": 39.8896,
            "longitude": 4.2658,
            "elevation_m": 16.0,
        }
        equipment_dict = {
            "telescope": "HelioStar 100Ha",
            "focal_length_mm": 800.0,
            "aperture_mm": 100.0,
            "camera": "ASI432MM",
            "pixel_um": 9.0,
            "sensor_width_mm": 14.47,
            "sensor_height_mm": 9.94,
            "barlow": 5.0,
        }
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        result = await frame(
            target="Sun",
            location=location_dict,
            equipment=equipment_dict,
            when=when,
        )
        assert "target_position" in result
        assert "image_scale_arcsec_per_px" in result
        assert "fov_width_deg" in result
        assert "target_fits_in_frame" in result
        assert result["target_fits_in_frame"] is False  # 5x Barlow
        assert "svg" in result
        assert result["svg"].startswith("<svg")

    async def test_include_svg_false_omits_svg_key(self) -> None:
        location_dict = {
            "name": "Mahón", "latitude": 39.8896, "longitude": 4.2658, "elevation_m": 16.0,
        }
        equipment_dict = {
            "telescope": "HelioStar", "focal_length_mm": 800.0, "aperture_mm": 100.0,
            "camera": "ASI432MM", "pixel_um": 9.0, "sensor_width_mm": 14.47,
            "sensor_height_mm": 9.94, "barlow": 1.0,
        }
        when = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
        result = await frame(
            target="Sun",
            location=location_dict,
            equipment=equipment_dict,
            when=when,
            include_svg=False,
        )
        assert "svg" not in result
```

- [ ] **Step 2: Run the integration tests**

```bash
uv run pytest tests/test_mcp_frame.py -v
```

Expected: 3 passed.

- [ ] **Step 3: Run all quality gates**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 4: Commit**

```bash
git add tests/test_mcp_frame.py
git commit -m "$(cat <<'EOF'
test(mcp): add end-to-end frame and resolve_place integration tests

Exercises the full pipeline through the MCP tool entry points with
pytest-httpx mocking the feeds layer. Confirms include_svg=False omits the
svg key (atomic option for agents that only want the numbers).

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Task 17: Smoke test, CLAUDE.md update, close Sprint 2

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Run a final clean smoke test**

```bash
rm -rf .venv && uv sync --extra dev
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

Expected: ~120 tests pass, ruff clean, mypy clean.

- [ ] **Step 2: Manual end-to-end smoke test**

```bash
uv run nadir resolve --query "Mahón"
uv run nadir frame --target Sun --place "Mahón" --when 2026-08-12T17:00 \
    --focal 4000 --aperture 100 --pixel 9.0 \
    --sensor-w 14.47 --sensor-h 9.94 --barlow 5.0 \
    --out /tmp/eclipse-mahon.svg
open /tmp/eclipse-mahon.svg
```

Visually confirm the SVG shows the Sun centered, the 5x-Barlow FOV as a small red rectangle inside the disk, and the footer reports realistic values for Mahón at the eclipse moment (Sun should be at low altitude — eclipse 2026-08-12 maximum is ~17:30 UTC at altitude ~5°).

- [ ] **Step 3: Update `CLAUDE.md`**

Replace the `## Next — Sprint 2 (framing)` section with:

```markdown
## Sprint 2 — DONE (target framing + ephemeris)

Per [ADR-0002](./docs/adr/0002-target-abstraction-and-ephemeris-boundary.md)
and the [spec](./docs/superpowers/specs/2026-04-25-sprint-2-framing-design.md).

- [x] `nadir.core.ephemeris`: `TargetPosition`, `compute_target_position` (Sun-only, dispatcher)
- [x] `nadir.core.ephemeris._kasten_young_airmass` (Kasten & Young 1989)
- [x] `nadir.core.framing`: `FrameDescription`, `compose_frame`, `render_svg` (hand-rolled SVG)
- [x] `nadir.core.targets.catalog.resolve_target` (v0 solar; lunar/planetary in 2.5)
- [x] `nadir.feeds.nominatim.geocode` and `nadir.feeds.open_meteo.get_elevation`
- [x] `nadir.feeds.places.resolve_place` (composer)
- [x] CLI: `nadir frame`, `nadir resolve`
- [x] MCP tools: `frame`, `resolve_place`
- [x] Fixtures + SVG snapshots; ~50 new tests, ~120 total
- [x] astropy with IERS auto-download disabled (offline core)

## Next — Sprint 2.5 (incremental)

- Lunar + planetary targets (`get_body` branches in dispatcher).
- Equipment presets at `~/.nadir/equipment.toml` (CLI ergonomics).
- 7Timer! / Open-Meteo seeing forecast feed; `seeing_arcsec` becomes injected.
- Pre-commit hooks + GitHub Actions CI.
```

- [ ] **Step 4: Final quality gate sweep**

```bash
uv run ruff check . && uv run mypy src tests && uv run pytest -q
```

- [ ] **Step 5: Commit**

```bash
git add CLAUDE.md
git commit -m "$(cat <<'EOF'
docs: mark Sprint 2 DONE and preview Sprint 2.5

Updates CLAUDE.md to reflect completion of the target-framing sprint per
ADR-0002 and the spec. Sprint 2.5 preview lists lunar/planetary, equipment
presets, the seeing forecast feed and CI as the immediate follow-ons.

Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>
EOF
)"
```

---

## Self-review notes

- All 17 tasks have explicit file paths, complete code (no placeholders), and a commit step.
- Type names and signatures used in later tasks match earlier definitions: `TargetPosition` (Task 1) is the import target in Tasks 2/5/6/7/16; `FrameDescription` (Task 2) in Tasks 6/7/16; `_kasten_young_airmass` (Task 4) in Task 5; `compose_frame` (Task 6) in Tasks 7/13/15/16; `render_svg` (Task 7) in Tasks 13/15/16; `geocode` and `get_elevation` (Tasks 9/10) in Task 11; `resolve_place` (Task 11) in Tasks 12/13/14/16; `resolve_target` (Task 3) in Tasks 13/15.
- Spec coverage: every requirement in the spec maps to one or more tasks. The `core/ephemeris/__init__.py` export is set up in Task 5 (after positions.py is complete). The IERS configuration is enabled at module load in Task 4 (introducing the file) and remains intact in Task 5. The 50 ± tests in the spec correspond to the parametrize-expanded counts across Tasks 1–11 + 16.
- Fixture date `2026-04-26` is consistent across the script (Task 8), the feed tests (Tasks 9/10/11), and the integration test (Task 16). If implementation slips to a different day, capture and use that day's date end-to-end.
