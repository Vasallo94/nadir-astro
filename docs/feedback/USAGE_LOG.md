# Nadir — usage log

> **📦 ARCHIVADO (desde 2026-05-31).** Este log queda como **registro histórico**.
> La captura de fricción nueva pasa a hacerse vía **AFP (Agent Feedback Protocol)**:
> el agente deposita field reports en `.afp/drafts/` (spool local, gitignored) y se
> revisan/promueven con `afp drafts list|show|promote`. El manifiesto está en
> `afp.json` (raíz del repo). Las 6 entradas de abajo se migraron a drafts AFP el
> 2026-05-31. No añadas entradas nuevas aquí; usa AFP.

Raw stream of friction, bugs, doc gaps, missing features, and naming problems
observed while dogfooding Nadir before the public release.

This log is intentionally low-ceremony: append-only, grouped by date, terse
entries. **Triage and conversion into GitHub issues / sprint tasks happens
elsewhere** — don't reformat or close entries here.

## How to read this log

Entries use one of five categories:

- `[bug]` — clear malfunction.
- `[docs-unclear]` — docstring or resource markdown is ambiguous or wrong.
- `[ux-friction]` — works but clunky.
- `[missing-feature]` — desired capability has no tool.
- `[naming]` — confusing or wrong tool/parameter/field name.

Severity: `blocker` (can't proceed), `annoying` (degrades flow), `nice-to-have`.

## How to append (assistant)

Follow the `nadir-astro` user-level skill at
`~/.claude/skills/nadir-astro/SKILL.md`. In short:

1. Detect the friction (user reports, or agent notices).
2. Confirm with Enrique before writing.
3. Read this file to find today's `## YYYY-MM-DD` header (or add one).
4. Append a new entry using the template below.

```markdown
### [<category>] <one-line title>

- **When**: ISO timestamp or session description
- **Context**: what the user was trying to do
- **What happened**: actual behavior
- **Expected**: what was expected
- **Proposal** (optional): suggested fix
- **Severity**: blocker | annoying | nice-to-have
```

---

## 2026-05-15

*(First entry will land during the upcoming solar telescope session.)*

## 2026-05-17

### [docs-unclear] Missing Literal enums in save_telescope / save_camera docstrings

- **When**: 2026-05-17 profile bootstrap session before first solar trip to Pedralba.
- **Context**: First call ever to `nadir_save_telescope` (FF80-APO, then HelioStar 100Ha) and `nadir_save_camera` (ASI2600MC AIR). Agent had read `nadir://docs/profile-usage` and the schema example.
- **What happened**: `nadir_save_telescope` rejected `optical_design="refractor"` with a Pydantic `literal_error` listing the valid set (`refractor-achromat`, `refractor-apo`, `refractor-petzval`, `newton`, `sct`, `edge-sct`, `rasa`, `hyperstar`, `rc`, `cdk`, `mak-cass`, `mak-newton`, `solar-ha`, `solar-white-light`, `other`). Same with `nadir_save_camera.sensor_type="color"` → valid set is `{mono, osc, dslr, other}`. Agent learned the allowed values only from the error.
- **Expected**: The docstring for these parameters should enumerate the allowed Literal values, or the assistant-facing doc should explicitly tell the agent to call `nadir_describe_profile_entry` before any `nadir_save_*`.
- **Proposal**: (a) Inline the Literal values in the parameter description on both tools. (b) Add a one-liner to `profile-usage.md` ("If unsure about field constraints, call `nadir_describe_profile_entry(kind=...)` first"). Currently `describe_profile_entry` exists but isn't mentioned in the workflow guide for the save flow.
- **Severity**: annoying

### [ux-friction] New-user detection requires two reads plus null comparison

- **When**: 2026-05-17, session start.
- **Context**: Agent followed `nadir://docs/profile-usage`: "Read `nadir://user/profile` at session start. If `default_location` is null AND `nadir://user/locations` is empty → the user is new."
- **What happened**: Two `ReadMcpResourceTool` calls + a boolean combine to detect new-user state. Works, but adds ceremony on a hot path that runs every conversation.
- **Expected**: One resource read or one flag answers the question.
- **Proposal**: Add `is_empty: bool` (or `entity_counts: { locations: int, telescopes: int, cameras: int, eyepieces: int, setups: int }`) to `nadir://user/profile`. Lets the agent branch on a single read.
- **Severity**: nice-to-have

### [bug] nadir_get_sun_now crashes on malformed NOAA SWPC payload

- **When**: 2026-05-17, planning a solar session for 2026-05-24 from Pedralba.
- **Context**: Routine call `nadir_get_sun_now()` to get the snapshot of solar activity. No args.
- **What happened**: Tool returned an error: `Error calling tool 'nadir_get_sun_now': NOAA SWPC payload malformed: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'`. The agent could not present any current solar activity context to the user (active regions, X-ray flux, Kp index).
- **Expected**: Either (a) a successful snapshot with fields populated where data is available and explicit nulls elsewhere, or (b) a structured warning that gracefully degrades — not a crash.
- **Proposal**: In the NOAA SWPC parser, treat `None` / missing fields defensively. Wrap the `int()` cast in a try/except and surface a partial response with a `feed_warnings: []` field instead of raising. The Nadir feed contract (ADR-0001) seems to allow typed errors; this is a candidate for that path. Also: re-capture fixtures via `scripts/refresh_fixtures.py` to catch the current real-world payload shape.
- **Severity**: blocker (when it happens — no solar planning possible until manual fallback)

## 2026-05-26

### [bug] nadir_get_sun_now still crashing on NOAA SWPC payload (recurrence)

- **When**: 2026-05-26, planning a solar session for 2026-05-27 from Pedralba.
- **Context**: Repeat of the 2026-05-17 incident. Routine `nadir_get_sun_now()` to inform Barlow-2x AR targeting for the next-day session.
- **What happened**: Same error nine days later — `NOAA SWPC payload malformed: int() argument must be a string, ..., not 'NoneType'`. Suggests the fixture-refresh + defensive-parse work hasn't landed yet. Agent had to send the user to SolarMonitor / SDO manually to decide whether AR close-ups were worth shooting.
- **Expected**: Either the tool returns a partial snapshot with nulls, or the fix from the 2026-05-17 entry lands.
- **Proposal**: Bump priority. This is the second consecutive solar session where it blocks live activity context. Consider adding a regression test that asserts graceful degradation when a NOAA JSON field is null.
- **Severity**: blocker (recurrent — full planning workflow degraded for solar)

### [docs-unclear] check_sampling / compose_frame verdict ignores capture regime (lucky vs long-exposure)

- **When**: 2026-05-26, framing the Sun at 800 mm nativo + ASI432MM (2.32"/px).
- **Context**: Planning solar Ha session. `nadir_compose_frame` returned `sampling: [2.32, 4.64, "oversampled"]` for the native setup, and `nadir_check_sampling(focal=800, pixel=9, seeing=3)` returned `verdict: "oversampled"`.
- **What happened**: The Nyquist verdict treats "oversampled" as a deviation from optimum, but for solar Hα / planetary lucky imaging, oversampling at native focal is **correct** — you want extra pixels per arcsec because each frame is a short freeze of seeing, not a long average. The verdict misleads the user into thinking native is wrong when it's exactly right.
- **Expected**: Either a `regime: "long-exposure" | "lucky-imaging"` parameter that flips the heuristic, or the docstring + output explicitly noting that the verdict assumes long-exposure (seeing-limited) imaging and is not meaningful for lucky-imaging workflows.
- **Proposal**: (a) Add `regime` arg with default `"long-exposure"`. In lucky-imaging mode, the comparison should be against the diffraction limit (Dawes / Rayleigh), not seeing. (b) Minimally, append a footnote to the verdict like `"assumes long-exposure (seeing-limited) capture"`.
- **Severity**: annoying (the user is experienced and will ignore it, but a less experienced user could mis-choose Barlow)

### [missing-feature] Zoom eyepieces have no first-class representation

- **When**: 2026-05-26, registering a Baader Hyperion Universal Zoom Mark IV 8-24mm after the user tested it visually.
- **Context**: User asked to register the Hyperion zoom. The `Eyepiece` schema accepts a single `focal_mm` and `afov_deg`, but a zoom has a range (8-24 mm focal, 50-68° AFOV) — and the AFOV is non-linear with focal.
- **What happened**: Agent had to pick one representative value (chose 16 mm / 60° as midpoint) and stuff the full range into `notes`. Any downstream tool (magnification, exit pupil, true field) only sees the midpoint.
- **Expected**: Zoom eyepieces are common enough (Hyperion, Nagler zoom, Baader Morpheus Mark V, all the Svbony zooms) to deserve dedicated handling.
- **Proposal**: Either (a) `focal_mm: float | list[float]` + parallel `afov_deg: float | list[float]` (click-stop arrays), or (b) a `ZoomEyepiece` variant with `focal_min`, `focal_max`, optional `click_stops: list[tuple[float, float]]` for (focal, afov) pairs. Visual setup tools could then accept `eyepiece="hyperion-zoom@8mm"` shorthand.
- **Severity**: nice-to-have (workaround exists: register multiple entries per click-stop, ugly but works)

