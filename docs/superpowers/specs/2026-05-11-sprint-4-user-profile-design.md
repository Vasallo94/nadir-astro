# Sprint 4 — User profile & shorthand resolution

- **Date:** 2026-05-11
- **Status:** Design approved, pending implementation plan
- **Author:** Enrique Vasallo (driving) + Claude Opus 4.7 (drafting)
- **Related:**
  - [ADR-0001](../../adr/0001-feeds-layer-contract.md) — feeds layer contract
  - [ADR-0003](../../adr/0003-nadir-mcp-capability-server.md) — Nadir as MCP capability server
  - [ADR-0005](../../adr/0005-profile-layer-and-user-state.md) — *to be written as part of this sprint*

---

## 1. Goal

Give the MCP a persistent user profile so the assistant can plan and frame
without re-collecting the user's site, telescopes, cameras, eyepieces and gear
combinations on every turn. Designed for **astronomers everywhere**, not for a
single user — defaults, schemas and ergonomics must be agnostic to Enrique's
specific setup.

The flagship UX is:

> User: *"Plan tonight's session for me."*
> Agent: (reads `nadir://user/profile`, sees defaults, calls
> `nadir_build_session_plan` with `setup=default_imaging_setup`,
> `location=default_location`, current night window. Returns full plan.)

…with graceful, **proactive** fallbacks when data is missing.

## 2. Non-goals (this sprint)

- Light-pollution estimation from satellite data.
- Mount-derived calculations (tracking error, periodic error, field rotation).
- Filter-aware scoring or filter catalog as a first-class entity.
- Direction-aware light pollution domes.
- Cross-device sync of the profile.
- Multiple user profiles per machine.
- Web-based profile editor.

A more complete list lives in [§13 Future / out of scope](#13-future--out-of-scope).

## 3. Design summary (TL;DR)

- New package `nadir.profile` holds **all** user-state I/O. `nadir.core` remains
  pure.
- Profile files live in `platformdirs.user_config_dir("nadir")`. Six TOML files:
  `profile.toml`, `locations.toml`, `telescopes.toml`, `cameras.toml`,
  `eyepieces.toml`, `setups.toml`. Each file carries `schema_version`.
- Five catalogued entities — Location, Telescope, Camera, Eyepiece, Setup —
  selected by the rule **"catalogue what enters a physical formula AND is
  re-used between setups."** Everything else (barlow, reducer, filters, mount)
  stays inline as fields of `SetupEntry`.
- Two defaults split by mode: `default_imaging_setup`, `default_visual_setup`,
  plus a single `default_location`.
- All MCP calculation tools accept a unified **shorthand**: `location: dict | str |
  None`, `setup: str | None`, component overrides (`telescope`, `camera`, …).
  The pre-existing `equipment` dict parameter is **removed** (BREAKING for tests
  only; no external users yet).
- 15 new MCP tools (5 save + 5 remove + 3 set-default + 1 `register_missing` + 1
  `describe_profile_entry`), 7 new resources (6 `nadir://user/*` + 1
  `nadir://docs/profile-usage`), 0 new prompts (onboarding lives in the doc
  resource — proactive, not discovery-poor).
- Errors stay structured (`ValueError` subclasses) with actionable next-step
  hints, following the pattern already used by `frame_group`.

## 4. Architecture

### 4.1 Layering

`nadir.profile` is a new sibling to `nadir.core`, `nadir.feeds`, `nadir.cli`,
`nadir.mcp`, `nadir.planner`. Allowed imports:

- `profile` MAY import `core.schemas` (entries are serialisable supersets of
  `Location`, `Equipment` etc.) and `feeds.places` (for `register_missing`
  Location auto-fill).
- `core` MUST NOT import `profile` (stays pure, per AGENTS.md).
- `mcp.server` imports `profile` for the new tools and resources.
- `planner` and `cli` MAY import `profile` for shorthand resolution.

### 4.2 Module layout

```
src/nadir/profile/
├── __init__.py
├── schemas.py     # Pydantic: ProfileMeta + 5 *Entry models
├── store.py       # paths, atomic load/save, .bak, slugify, schema_version
└── resolve.py     # shorthand (slug|dict|None) → (Location, Equipment)
```

`migrations.py` will appear only when the first schema bump happens.

### 4.3 Cross-platform paths

`platformdirs.user_config_dir("nadir")`:

| OS | Resolved path |
|---|---|
| macOS | `~/Library/Application Support/nadir/` |
| Linux | `~/.config/nadir/` (honours `XDG_CONFIG_HOME`) |
| Windows | `%APPDATA%\nadir\` |

Internal-only override via env `NADIR_PROFILE_DIR` (used by pytest fixtures;
not documented as a user feature).

## 5. Schemas

All entries are `frozen=True, extra="forbid"`. Schema versioning lives at the
**file level** (root of each TOML), not per-entry — entries are sub-tables of
their file, the file is the migration unit.

### 5.1 `ProfileMeta` (`profile.toml`)

```python
class ProfileMeta(BaseModel):
    schema_version: int = 1
    default_location: str | None = None             # slug
    default_imaging_setup: str | None = None        # slug
    default_visual_setup: str | None = None         # slug
```

### 5.2 `LocationEntry` (`locations.toml`)

```python
class LocationEntry(BaseModel):
    slug: str
    name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float = Field(ge=0)
    bortle: int | None = Field(default=None, ge=1, le=9)
    sqm_mag_arcsec2: float | None = Field(default=None, ge=14, le=23)
    horizon_obstruction_deg: float | None = Field(default=None, ge=0, le=90)
    timezone: str | None = None              # IANA, e.g. "Europe/Madrid"
    notes: str | None = None
    created_at: AwareDatetime
```

Both `bortle` and `sqm_mag_arcsec2` may coexist. Calculations prefer SQM if
present (more precise). Bortle is kept as a human-friendly indicator.

### 5.3 `TelescopeEntry` (`telescopes.toml`)

```python
class TelescopeEntry(BaseModel):
    slug: str
    name: str
    optical_design: Literal[
        "refractor-achromat",
        "refractor-apo",
        "refractor-petzval",
        "newton",
        "sct",
        "edge-sct",
        "rasa",
        "hyperstar",
        "rc",
        "cdk",
        "mak-cass",
        "mak-newton",
        "solar-ha",
        "solar-white-light",
        "other",
    ]
    focal_mm: float = Field(gt=0)            # native focal, no barlow/reducer
    aperture_mm: float = Field(gt=0)
    notes: str | None = None
    created_at: AwareDatetime
```

`focal_ratio` is derived (`focal_mm / aperture_mm`), not stored.

### 5.4 `CameraEntry` (`cameras.toml`)

```python
class CameraEntry(BaseModel):
    slug: str
    name: str
    sensor_type: Literal["mono", "osc", "dslr", "other"]
    pixel_um: float = Field(gt=0)
    sensor_width_mm: float = Field(gt=0)
    sensor_height_mm: float = Field(gt=0)
    resolution_x_px: int | None = Field(default=None, gt=0)
    resolution_y_px: int | None = Field(default=None, gt=0)
    cooled: bool | None = None
    read_noise_e: float | None = Field(default=None, ge=0)
    full_well_e: int | None = Field(default=None, gt=0)
    notes: str | None = None
    created_at: AwareDatetime
```

`mono` = monochrome CMOS/CCD (external filters); `osc` = One Shot Color
(Bayer matrix); `dslr` = DSLR/mirrorless (astro-modified or not).

### 5.5 `EyepieceEntry` (`eyepieces.toml`)

```python
class EyepieceEntry(BaseModel):
    slug: str
    name: str
    focal_mm: float = Field(gt=0)
    afov_deg: float = Field(gt=0, le=120)
    barrel_mm: Literal[24.5, 31.75, 50.8, 76.2] | None = None
    eye_relief_mm: float | None = Field(default=None, gt=0)
    optical_design: str | None = None         # free string: Plossl, Ethos, ...
    notes: str | None = None
    created_at: AwareDatetime
```

Optical design is a free string (not an enum) because eyepiece designs churn
faster than telescope optical families.

### 5.6 `SetupEntry` (`setups.toml`)

```python
class SetupEntry(BaseModel):
    slug: str
    name: str
    mode: Literal["visual", "imaging"]
    telescope: str                                       # ref → telescopes
    camera: str | None = None                            # required if imaging
    eyepiece: str | None = None                          # required if visual
    barlow: float = Field(default=1.0, gt=0)
    reducer: float | None = Field(default=None, gt=0, le=1)
    filters: list[str] = Field(default_factory=list)    # free strings
    mount: str | None = None                            # free string
    coma_corrector: bool = False
    flattener: bool = False
    default_location: str | None = None                 # ref, overrides global
    notes: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _validate_mode_requires_component(self) -> SetupEntry:
        if self.mode == "imaging" and self.camera is None:
            raise ValueError("setup in 'imaging' mode requires camera")
        if self.mode == "visual" and self.eyepiece is None:
            raise ValueError("setup in 'visual' mode requires eyepiece")
        if self.reducer is not None and self.barlow != 1.0:
            raise ValueError("barlow and reducer are mutually exclusive in a setup")
        return self
```

## 6. Storage

### 6.1 File layout

```
${user_config_dir("nadir")}/
├── profile.toml          # ProfileMeta
├── locations.toml        # [<slug>] = LocationEntry  ...
├── telescopes.toml
├── cameras.toml
├── eyepieces.toml
└── setups.toml
```

Each file carries a top-level `schema_version` and one sub-table per entry,
keyed by slug:

```toml
# locations.toml
schema_version = 1

[pedralba]
slug = "pedralba"
name = "Pedralba de la Pradería"
latitude = 41.9913
longitude = -6.7066
elevation_m = 848.0
bortle = 2
timezone = "Europe/Madrid"
created_at = 2026-05-11T20:30:00Z

[albarracin]
# ...
```

### 6.2 Operations

`nadir.profile.store` exposes per-entity:

- `load_locations() -> dict[str, LocationEntry]` and equivalents for the other
  four entities. If the file does not exist, returns `{}`. Validates via
  Pydantic, applies migrations if `schema_version` is older than current.
- `load_setups()` additionally **does not** fail on broken references — it
  returns the parsed setups as-is. A separate `validate_setup_references()`
  helper inspects a single setup against the current catalog and returns the
  list of broken refs. Tools that **use** a setup call this helper and raise
  `BrokenReferenceError` on demand, with the broken refs in the message. This
  keeps the system usable even if the user manually edits a TOML to a broken
  state — only the affected setup fails, not the whole load.
- `save_location(entry: LocationEntry, *, overwrite_existing: bool = False)`
  and equivalents. Atomic write:
  1. Read existing file (or start fresh).
  2. Inject/update the sub-table.
  3. Write to `<file>.tmp`.
  4. Copy current `<file>` to `<file>.bak` (single rolling backup).
  5. `os.replace(<file>.tmp, <file>)`.
- `remove_location(slug: str)` and equivalents. Same atomic + backup pattern.
- `load_profile()`, `save_profile(meta: ProfileMeta)` for `profile.toml`.

### 6.3 Schema versioning

- Every file carries `schema_version: int`. Default `1` if missing.
- `load_*` checks: `loaded.schema_version > CURRENT` → raise
  `ProfileSchemaTooNewError("file '<path>' is schema_version={n}, this Nadir
  build understands up to {CURRENT}. Update Nadir.")`.
- `loaded.schema_version < CURRENT` → run `migrate_<entity>(data, from_v,
  to_v)`. Hoy no existe `migrations.py`; lo creamos sólo al subir versión.
  Backup `.bak` antes de migrar.

### 6.4 Slug generation

`store.slugify(name: str, existing: set[str]) -> str`:

1. Unicode NFKD normalize, drop non-ASCII (`"Pedralba de la Pradería"` →
   `"Pedralba de la Pradera"`).
2. Lowercase.
3. Drop brand/manufacturer noise tokens: `zwo`, `sky-watcher`, `gso`,
   `celestron`, `tele vue`, `televue`, `william optics`, `askar`, etc.
4. Drop linguistic noise (`de`, `la`, `el`, `the`, `of`, `with`).
5. Replace non-alphanumeric with `-`, collapse repeated `-`, trim.
6. If empty after filtering, fall back to `entity-<n>` (n = next free integer).
7. If slug collides with `existing`, append `-2`, `-3`, …

Examples:

| Name | Slug |
|---|---|
| "Pedralba de la Pradería" | `pedralba-pradera` |
| "Newton 1200/f6 GSO" | `newton-1200-f6` |
| "ZWO ASI533MM Pro" | `asi533mm-pro` |
| "Tele Vue Ethos 21" | `ethos-21` |

Users can override by passing `slug=` explicitly to `nadir_save_*`.

### 6.5 Concurrency

Single-writer assumption. No lockfile in v1. Adding `portalocker` is a Future
item if multi-process MCP scenarios appear.

## 7. Shorthand resolution

### 7.1 Unified signature for calculation tools

All MCP calculation tools accept:

| Argument | Type | Meaning |
|---|---|---|
| `location` | `dict \| str \| None` | full dict, slug, or `None` → `default_location` |
| `setup` | `str \| None` | slug of a `SetupEntry`, expands to telescope+camera+barlow+reducer+filters |
| `telescope` | `dict \| str \| None` | inline override |
| `camera` | `dict \| str \| None` | inline override |
| `eyepiece` | `dict \| str \| None` | inline override |
| `barlow` | `float \| None` | inline override |
| `reducer` | `float \| None` | inline override |
| `filters` | `list[str] \| None` | inline override |

### 7.2 Precedence (highest wins)

1. Inline component arguments (`telescope=`, `camera=`, `barlow=`, ...).
2. Expansion of `setup=<slug>`.
3. Mode-appropriate default (`default_imaging_setup` or `default_visual_setup`).
4. Error if nothing yields a valid `Equipment`.

For `location`:

1. Inline `location` (dict or slug).
2. `setup`'s `default_location` if `setup=` resolves a setup that has one.
3. `profile.default_location`.
4. Error.

### 7.3 Mode inference

`required_mode` (passed by each tool to the resolver) drives which default
setup to pick:

- `nadir_compose_frame(target=...)`:
  - Solar / DSO targets → infer `imaging` (no eyepiece can frame a sensor).
- `nadir_compose_frame_group` → always `imaging`.
- `nadir_rank_targets(preferences=...)`, `nadir_build_session_plan(preferences=...)`
  → `preferences.mode` is authoritative.
- `nadir_target_observability` → optional equipment. If `equipment` resolution
  is needed at all, infer from any explicit hint (eyepiece arg → visual;
  camera arg → imaging). Otherwise no default lookup, equipment stays `None`.
- `nadir_get_night_overview` → no equipment ever.

### 7.4 Error taxonomy

All inherit from `ValueError` to stay consistent with the pre-existing pattern
(e.g. `nadir_compose_frame_group`).

| Class | Raised when | Message includes |
|---|---|---|
| `ProfileEntryNotFound` | slug referenced but not in catalog | `kind`, `slug`, suggested `register_missing` call |
| `NoDefaultSetupError` | tool needs equipment, none passed, no default for mode | available setup slugs, `set_default_*` hint |
| `ConflictingArgumentsError` | e.g. `setup="visual-...", camera=...` (visual setup + camera override) | the conflicting fields and the explicit override |
| `BrokenReferenceError` | a tool tries to **use** a `SetupEntry` whose telescope/camera/eyepiece/location reference is missing from the catalog | broken refs grouped by setup slug |
| `ProfileEntryExists` | `save_*` with existing slug and `overwrite_existing=False` | slug, suggestion to pass `overwrite_existing=True` |
| `ProfileSchemaTooNewError` | `schema_version > CURRENT` | file path, versions |

### 7.5 Inline overrides on top of a saved setup

`nadir_compose_frame(target=..., setup="newton-asi533", barlow=2.0, ...)` is a
common case: "like my saved setup but with X different". Component arguments
override the corresponding field in the expanded setup. The override does
**not** modify the saved setup.

If the override is mode-incompatible (e.g. `setup="<visual-setup>"` plus
`camera=...`) → `ConflictingArgumentsError`.

## 8. MCP surface

### 8.1 New tools (15 total)

All under the `nadir_*` prefix established in Sprint 3's MCP audit.

#### 8.1.1 CRUD — 10 tools

```
nadir_save_location(slug=None, name, latitude, longitude, elevation_m,
                    bortle=None, sqm_mag_arcsec2=None,
                    horizon_obstruction_deg=None, timezone=None,
                    notes=None, overwrite_existing=False) -> LocationEntry
nadir_save_telescope(slug=None, name, optical_design, focal_mm, aperture_mm,
                     notes=None, overwrite_existing=False) -> TelescopeEntry
nadir_save_camera(slug=None, name, sensor_type, pixel_um,
                  sensor_width_mm, sensor_height_mm,
                  resolution_x_px=None, resolution_y_px=None,
                  cooled=None, read_noise_e=None, full_well_e=None,
                  notes=None, overwrite_existing=False) -> CameraEntry
nadir_save_eyepiece(slug=None, name, focal_mm, afov_deg,
                    barrel_mm=None, eye_relief_mm=None,
                    optical_design=None, notes=None,
                    overwrite_existing=False) -> EyepieceEntry
nadir_save_setup(slug=None, name, mode, telescope, camera=None, eyepiece=None,
                 barlow=1.0, reducer=None, filters=[], mount=None,
                 coma_corrector=False, flattener=False,
                 default_location=None, notes=None,
                 overwrite_existing=False) -> SetupEntry

nadir_remove_location(slug)
nadir_remove_telescope(slug)     # fails listing dependent setups
nadir_remove_camera(slug)        # fails listing dependent setups
nadir_remove_eyepiece(slug)      # fails listing dependent setups
nadir_remove_setup(slug)
```

- `save_*` annotations: `readOnlyHint=False, destructiveHint=False,
  idempotentHint=True, openWorldHint=False`. Destructive only via
  `overwrite_existing=True`, accepted as a hint-level imprecision (annotations
  are static).
- `remove_*` annotations: `readOnlyHint=False, destructiveHint=True,
  idempotentHint=False, openWorldHint=False`.
- Both `save_*` and `remove_*` return the affected entry (saved or deleted)
  so the agent can show "undo" affordances and never has to re-read a resource
  just to get a slug.
- `remove_telescope/camera/eyepiece/location` **fail listing dependents**.
  Never cascade silently. The agent decides what to do (modify the setups or
  delete them too, then retry).

#### 8.1.2 Defaults — 3 tools

```
nadir_set_default_location(slug: str | None) -> ProfileMeta
nadir_set_default_imaging_setup(slug: str | None) -> ProfileMeta
nadir_set_default_visual_setup(slug: str | None) -> ProfileMeta
```

Passing `slug=None` clears the default. Passing a non-existing slug fails with
`ProfileEntryNotFound` listing available slugs. Returns the updated
`ProfileMeta` so the agent has the new state immediately.

#### 8.1.3 Assistance — 2 tools

```
nadir_register_missing(kind, hint) -> dict
```

`kind ∈ {"location", "telescope", "camera", "eyepiece", "setup"}`.

For `kind="location"`: internally calls `nadir.feeds.places.resolve_place(hint)`
(Nominatim + Open-Meteo). Returns a payload with `name`, `latitude`,
`longitude`, `elevation_m` populated and a draft `slug`, plus a `_needs_confirmation: true` flag so the host knows to ask the user before saving.

For the other kinds: returns a skeleton with all required fields as `null`
except `name=hint`, plus the model's JSON Schema (descriptions, validation
constraints, examples) for the host to know what to ask.

Annotations: `readOnlyHint=True, idempotentHint=True, openWorldHint=True`.
The `openWorldHint=True` is deliberate even though only `kind="location"`
actually hits the network — MCP annotations are static per-tool, and the
worst-case (online) is the safe disclosure.

```
nadir_describe_profile_entry(kind) -> dict   # JSON Schema
```

Returns the Pydantic JSON Schema of the entry kind. Useful for the agent to
introspect fields when guiding the user through a non-trivial save. Annotations:
read-only, offline, idempotent.

### 8.2 New resources (7 total)

```
nadir://user/profile             application/json   ProfileMeta
nadir://user/locations           application/json   {schema_version, entries: [...]}
nadir://user/telescopes          application/json   idem
nadir://user/cameras             application/json   idem
nadir://user/eyepieces           application/json   idem
nadir://user/setups              application/json   idem
nadir://docs/profile-usage       text/markdown      assistant-facing guide
```

All with `annotations={"audience": ["assistant"], "priority": 0.95}`. Empty
profile returns `{schema_version: 1, entries: []}` — never errors.

The capabilities resource (`nadir://docs/capabilities`) gains a new section
listing the profile family.

### 8.3 No new prompts

Onboarding lives inside `nadir://docs/profile-usage`. The assistant reads it
at session start, detects empty profile, and offers onboarding inline.
Prompts have a known discoverability problem (users don't know they exist);
proactive agent behaviour is preferred. See [§9](#9-assistant-facing-documentation).

## 9. Assistant-facing documentation

### 9.1 `nadir://docs/profile-usage` structure

```markdown
# How to use the Nadir user profile

This document is for the AI assistant orchestrating Nadir. Read it once per
session. Examples below are written in English; translate them to whatever
language the user is using when speaking with them.

## On first session: detecting an empty profile
Read `nadir://user/profile` at session start. If `default_location` is null
AND `nadir://user/locations` is empty → the user is new.

Offer onboarding proactively in your first turn, but make it skippable.

### If the user accepts → guided onboarding
1. Ask where they usually observe → `nadir_register_missing(kind="location", ...)`
   → confirm payload → `nadir_save_location`.
2. Ask "astrophotography, visual, or both?".
3. For each active mode: telescope → camera/eyepiece → setup.
4. Defaults via `nadir_set_default_*`.
5. Summary.

### If the user declines → opportunistic capture
Answer their current question. Then, whenever profile-worthy facts appear in
conversation, offer a single targeted follow-up. Rules of opportunistic capture:
- One follow-up at a time. Never bundle.
- After answering the user's actual request, not before.
- Skip if the user already declined for this entity this session.
- After two declines in a session, stop asking until next session.

| User says… | Offer |
|---|---|
| "tonight from Pedralba" | Save Pedralba as one of your sites? |
| "with my Newton 200/1000" | Is this telescope yours? Add it so you can refer to it by name. |
| "using the ASI533MM" | Register this camera in your profile? |
| "I'd use the 21mm Ethos" | (same, eyepiece) |
| "as I always do" (combo) | Save this combination as a setup? |
| Both place and setup mentioned, no defaults set | After answering, offer to mark them as defaults. |

## Pattern: user mentions a known slug → just use it
Resolve via the appropriate resource. Don't call register_missing.

## Pattern: user mentions an entity you don't recognise
1. Don't invent slugs.
2. Call `nadir_register_missing(kind=..., hint=<what the user said>)`.
3. For `location`, the response is auto-filled via geocoding; for others it's a
   skeleton — use WebSearch if needed to gather specs.
4. Show the filled payload in natural language. Ask "save it like this?".
5. On confirm, call `nadir_save_<kind>(...)`. Use the returned slug onwards.

## Pattern: "like my setup but with X different"
Don't create a new setup. Pass the saved setup as base plus inline override:
  nadir_compose_frame(target=..., setup="newton-asi533", barlow=2.0, ...)
If the user later wants to keep the combo, call `nadir_save_setup` explicitly.

## Pattern: user asks something without specifying location/setup
- If `default_location` / `default_<mode>_setup` exists → use them silently.
- Otherwise ask once and offer to set as default with `nadir_set_default_*`.

## Pattern: delete something used by a setup
The remove will fail listing dependent setups. Show the list to the user and
ask whether to delete those setups too or modify them first. Orchestrate
explicitly. Never cascade silently.
```

### 9.2 Tool docstrings

Every new tool gets a docstring that is **prescriptive about when to use it**,
not just "what it does". Example skeleton:

```python
@mcp.tool(
    name="nadir_register_missing",
    annotations={"readOnlyHint": True, ...},
    output_schema=...,
)
def register_missing(kind: str, hint: str) -> dict:
    """Produce a pre-filled or skeleton payload for a profile entry the agent
    is about to create.

    When to use this:
        Whenever the user mentions a location/telescope/camera/eyepiece/setup
        that does not appear in `nadir://user/<entity>`. Always before
        `nadir_save_*`, never after.

    What you get back:
        - For kind="location": a geocoded payload with latitude, longitude,
          elevation_m. Show it to the user as a single confirmation prompt
          before calling nadir_save_location.
        - For all other kinds: a skeleton with name=hint and JSON Schema
          metadata describing required fields. Use WebSearch to gather missing
          specs, then ask the user to confirm before nadir_save_<kind>.

    Args:
        kind: one of {"location", "telescope", "camera", "eyepiece", "setup"}.
        hint: what the user said (free text). Used as the seed for the payload.

    Returns:
        A dict matching the relevant *Entry schema, with `_needs_confirmation:
        true` to signal the host that user confirmation is required before
        saving.
    """
```

## 10. Changes to existing tools

### 10.1 BREAKING: `equipment` dict removed from calculation tools

The pre-Sprint-4 signature `equipment: dict[str, Any]` (required) disappears
from:

- `nadir_compose_frame`
- `nadir_compose_frame_group`
- `nadir_rank_targets`
- `nadir_build_session_plan`
- `nadir_target_observability`

Replaced by the unified shorthand of [§7.1](#71-unified-signature-for-calculation-tools).

### 10.2 BREAKING: `location` now accepts `dict | str | None`

Previously `dict[str, Any]` required. Now:
- `dict` → ad-hoc Location, passed through.
- `str` → slug lookup.
- `None` → use `default_location`. If unset → error.

Validation: a dict missing `latitude`/`longitude` errors with "to reference a
saved location pass its slug as a string".

### 10.3 Capabilities resource

`nadir://docs/capabilities` gains a "User profile" section enumerating the
new tools, resources, and the link to `nadir://docs/profile-usage`.

### 10.4 No changes to

- `nadir_resolve_place`, `nadir_resolve_target` (free-string inputs unchanged).
- `nadir_get_sun_now` (no args).
- `nadir_compute_image_scale`, `nadir_compute_fov`, `nadir_check_sampling`
  (pure number-in-number-out; shorthand makes no sense here).

## 11. Testing strategy

### 11.1 Isolation from the real user profile

Two combined mechanisms:

- `paths.get_profile_dir()` reads `NADIR_PROFILE_DIR` env var with priority
  over `platformdirs`.
- `tests/profile/conftest.py` autouse fixture sets that env to a per-test
  `tmp_path`.

```python
@pytest.fixture(autouse=True)
def isolated_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path))
    yield tmp_path
```

### 11.2 New test files

| File | Coverage |
|---|---|
| `tests/profile/test_schemas.py` | Pydantic models, validators (`mode` requires component, barlow⊕reducer mutex, etc.) |
| `tests/profile/test_store.py` | load/save roundtrip per file, atomic write, `.bak` creation, schema_version mismatch, missing file → empty dict |
| `tests/profile/test_slug.py` | slugify cases: accents, brand noise, collisions, empty-fallback |
| `tests/profile/test_resolve.py` | precedence rules, `ProfileEntryNotFound`/`NoDefaultSetupError`/`ConflictingArgumentsError`/`BrokenReferenceError`, mode inference |
| `tests/test_mcp_profile_save.py` | 5 `nadir_save_*`, `overwrite_existing` behaviour, return value shape |
| `tests/test_mcp_profile_remove.py` | 5 `nadir_remove_*`, dependency listing on failure |
| `tests/test_mcp_profile_defaults.py` | `set_default_*`, `slug=None` clears, missing slug errors |
| `tests/test_mcp_register_missing.py` | location auto-resolve (mocked Nominatim+Open-Meteo), skeletons for the other kinds |
| `tests/test_mcp_describe_profile_entry.py` | JSON Schema return shape |
| `tests/test_mcp_user_resources.py` | 6 `nadir://user/*` resources, empty-profile returns empty list (never errors) |
| `tests/test_mcp_calc_tools_shorthand.py` | calc tools accept slug, dict, None, sueltos, overrides; structured errors |

Estimated ~40 new tests.

### 11.3 Existing tests to update

The MCP tests in `tests/test_mcp_frame.py`, `tests/test_mcp_frame_group.py`,
`tests/test_mcp_target_observability.py` that currently pass
`equipment={...}` as a dict directly need migration to the new component-suelto
form. Expected ~6–8 test cases.

### 11.4 Test-time budget

Current suite: ~10s, 393 tests. New tests are offline-only (no real network).
Expected new suite total: ~13–14s, ~430 tests. Within the documented tolerance
of 12–15s.

## 12. Rollout

- **CHANGELOG**: anotar BREAKING explícito en los tools de cálculo.
- **AGENTS.md / CLAUDE.md**: extender la sección de Sprint 4 con bullets DONE.
- **ADR-0005**: nuevo, documenta "`nadir.profile` owns user state; `core`
  stays pure; CRUD via MCP tools; assistant-facing onboarding via doc resource,
  not prompt".
- **No data migration** — first sprint that introduces persistent profile.

## 13. Future / out of scope

| # | Item | Notes |
|---|---|---|
| 1 | Mount-derived calculations | Tracking error, periodic error, FWHM ⊕ guiding RMS, alt-az field rotation. Promotes `mounts.toml` to a first-class entity when these land. |
| 2 | Filters as first-class entity | `filters.toml` when scoring becomes filter-aware (bandpass-target matching). |
| 3 | `nadir_estimate_sky_brightness(lat, lon)` | Falchi 2016 atlas or VIIRS DNB lookup, auto-fill bortle/SQM. Probably its own `nadir.lightpollution` module. |
| 4 | `nadir_import_sky_brightness_survey(location_slug, csv_path)` | Ingest user-measured SQM CSVs (e.g. Enrique's TFG data). Fills `sqm_mag_arcsec2` and directional light-dome data when sampling is dense. |
| 5 | Directional light pollution | `LocationEntry.light_domes: list[LightDome]` with azimuth ranges + max altitudes + intensity classes. |
| 6 | `central_obstruction_pct` and MTF/contrast calculations | Visual planetary contrast, Strehl approximation. |
| 7 | `nadir_rename_<entity>(old_slug, new_slug)` | Renames slug + propagates updates across `setups.toml` and defaults atomically. |
| 8 | Schema v2 migration template | First real `migrate_v1_to_v2` when a field becomes required or changes type. |
| 9 | EAA mode | Differentiated from imaging if scoring justifies it. |
| 10 | Lockfile concurrency | `portalocker` if Nadir ever serves multiple processes/clients. |
| 11 | Optional onboarding prompt `/setup_profile` | Trivial to add if some users prefer an explicit command — the script already lives in `profile-usage.md`. |
| 12 | Web/CLI profile editor | If users want to edit outside the MCP. |

## 14. Open questions

None at design close. All sub-decisions were resolved during brainstorming.

If implementation surfaces a new question, it goes here as an addendum.

---

*End of design spec. Next step: `superpowers:writing-plans` to produce the
sprint implementation plan.*
