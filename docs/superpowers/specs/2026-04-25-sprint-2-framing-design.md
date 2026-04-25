# Sprint 2 — Framing y ephemeris: spec de diseño

**Fecha:** 2026-04-25
**Autor:** Enrique Vasallo
**Estado:** Draft listo para implementación
**ADR de respaldo:** [ADR-0002](../../adr/0002-target-abstraction-and-ephemeris-boundary.md)

---

## Resumen ejecutivo

Sprint 2 entrega **planificación de encuadre solar end-to-end**: dado un sitio (resoluble por nombre), un equipo (telescopio + cámara + Barlow) y un instante en el tiempo, Nadir devuelve la posición del Sol en el cielo desde ese sitio, las dimensiones del FOV proyectadas sobre el disco solar, y un SVG determinista que representa la composición visual.

La abstracción `Target` queda baked-in desde el día uno (Option C del brainstorm) — Sprint 2 v0 ships solar, Sprint 2.5 añadirá lunar+planetary sin tocar API pública, Sprint 3+ DSOs con catálogo.

## Alcance del v0

**Incluye:**
- `core.ephemeris.positions.compute_target_position` — Sun-only.
- `core.framing.compose.compose_frame` — composición FOV-sobre-disco para cualquier `TargetPosition`.
- `core.framing.svg.render_svg` — Sun-only renderer. Otros tipos raisean.
- `core.targets.catalog.resolve_target` — v0 mapea "sun"/"sol" a Target solar; resto raisea.
- `feeds.nominatim.geocode` — geocoding nombre → lat/lon.
- `feeds.open_meteo.get_elevation` — elevación lat/lon → metros.
- `feeds.places.resolve_place` — composer atómico de los dos anteriores.
- CLI `nadir frame` + `nadir resolve`.
- MCP tools `frame` + `resolve_place`.
- Fixtures Nominatim + Open-Meteo + SVG snapshots.
- Tests unitarios + feed + integration.

**Explícitamente fuera (Sprint 2.5+):**
- Lunar / planetary / DSO targets (`NotImplementedError` con mensaje accionable).
- Presets de equipo (`~/.nadir/equipment.toml`).
- Feed de seeing forecast (7Timer! / Meteoblue) — `seeing_arcsec` queda hardcoded a 2.0.
- Casos de eclipse fino (P/B angles, helio-coordinates en SVG).
- Refresh automatizado de IERS-A.

## Decisiones arquitectónicas (referencia rápida)

Resumen de [ADR-0002](../../adr/0002-target-abstraction-and-ephemeris-boundary.md):

| Decisión | Resolución |
|----------|------------|
| Generalización de Target | Abstracción ya, ship Sun-only (Option C) |
| Frontera astropy | `iers.conf.auto_download = False`, IERS-B bundled (P1) |
| Forma de tools MCP | Dos atómicas: `resolve_place` + `frame` (Z) |
| Geocoding | Nominatim + Open-Meteo composados en `feeds/places.py` |
| Renderizado | SVG hand-rolled, no matplotlib |
| Airmass | Kasten-Young, no `secz` |

## Estructura de directorios nuevos

```
src/nadir/
├── core/
│   ├── ephemeris/
│   │   ├── __init__.py
│   │   ├── schemas.py       # TargetPosition
│   │   └── positions.py     # compute_target_position + helpers (incluye Kasten-Young)
│   ├── framing/
│   │   ├── __init__.py
│   │   ├── schemas.py       # FrameDescription
│   │   ├── compose.py       # compose_frame
│   │   └── svg.py           # render_svg + helpers de layout
│   └── targets/
│       ├── __init__.py
│       └── catalog.py       # resolve_target + diccionario v0
└── feeds/
    ├── nominatim.py         # geocode
    ├── open_meteo.py        # get_elevation
    └── places.py            # resolve_place (composer)

tests/
├── test_ephemeris_positions.py
├── test_ephemeris_kasten_young.py
├── test_targets_catalog.py
├── test_framing_compose.py
├── test_framing_svg.py
├── test_mcp_frame.py
└── feeds/
    ├── test_nominatim.py
    ├── test_open_meteo.py
    └── test_places.py

tests/fixtures/
├── feeds/
│   ├── nominatim/mahon_2026-04-25.json
│   └── open_meteo/elevation_mahon_2026-04-25.json
└── svg/
    ├── sun_mahon_native_heliostar.svg
    └── sun_mahon_5x_barlow.svg

scripts/
└── refresh_fixtures.py     # extendido con Nominatim + Open-Meteo
```

## Schemas nuevos

### `core/ephemeris/schemas.py::TargetPosition`

Snapshot inmutable de dónde aparece un objeto celeste desde un observador en un instante.

| Campo | Tipo | Constraint | Notas |
|-------|------|------------|-------|
| `target` | `Target` | — | Objeto celeste consultado |
| `location` | `Location` | — | Sitio del observador (auto-contenido) |
| `observed_at` | `datetime` UTC-aware | — | Instante consultado |
| `computed_at` | `datetime` UTC-aware | — | Cuándo lo calculamos (audit) |
| `altitude_deg` | `float` | `ge=-90, le=90` | Negativo = bajo horizonte |
| `azimuth_deg` | `float` | `ge=0, lt=360` | Desde N, sentido horario |
| `airmass` | `float \| None` | `gt=0` cuando no es None | None si bajo horizonte |
| `angular_diameter_arcmin` | `float` | `gt=0` | Sun: ~31.5–32.5 según distancia |
| `distance_au` | `float \| None` | `gt=0` cuando no es None | None para DSOs (Sprint 3+) |

`model_config = ConfigDict(frozen=True)`.

### `core/framing/schemas.py::FrameDescription`

| Campo | Tipo | Constraint |
|-------|------|------------|
| `computed_at` | `datetime` UTC | — |
| `location` | `Location` | — |
| `equipment` | `Equipment` | — |
| `target_position` | `TargetPosition` | — |
| `image_scale_arcsec_per_px` | `float` | `gt=0` |
| `fov_width_deg` | `float` | `gt=0` |
| `fov_height_deg` | `float` | `gt=0` |
| `target_fits_in_frame` | `bool` | — |
| `sampling` | `SamplingResult` (Sprint 0) | — |

`frozen=True` también.

### Schemas existentes — sin cambios

`Location`, `Equipment`, `Target`, `Session` (de `core/schemas.py`) y `SamplingResult` (de `core/imaging.py`) **se reutilizan tal cual**. No se introduce ni se modifica ningún tipo donde un tipo existente sirve.

## Funciones núcleo

### `core/ephemeris/positions.py`

Configuración módulo-level al importar:

```python
from astropy.utils import iers
iers.conf.auto_download = False
iers.conf.iers_degraded_accuracy = "ignore"
```

Constante:

```python
_SUN_MEAN_ANGULAR_DIAMETER_ARCMIN: float = 31.989  # at 1 AU
```

Firmas:

```python
def compute_target_position(
    target: Target, location: Location, when: datetime
) -> TargetPosition: ...

def _compute_solar_position(
    location: Location, when: datetime
) -> TargetPosition: ...

def _kasten_young_airmass(altitude_deg: float) -> float:
    """Kasten-Young 1989 airmass for an altitude above horizon (>0 deg)."""
    h = altitude_deg
    return 1.0 / (
        math.sin(math.radians(h))
        + 0.50572 * (h + 6.07995) ** -1.6364
    )
```

Comportamiento:
- `compute_target_position` dispatcha por `target.type`. Solo `"solar"` resuelve; resto → `NotImplementedError` con mensaje del Sprint donde aterriza.
- `_compute_solar_position` usa `astropy.coordinates.get_sun(t)` + `.transform_to(AltAz(obstime, location))`.
- `airmass = None` si `altitude_deg <= 0`.

### `core/targets/catalog.py`

```python
_BUILT_IN: dict[str, Target] = {
    "sun": Target(name="Sun", type="solar"),
    "sol": Target(name="Sun", type="solar"),
}

def resolve_target(name: str) -> Target:
    """Resolve human-readable name (case-insensitive) to a Target.

    Sprint 2 v0 supports only solar names. Other names raise ValueError
    with a message indicating which Sprint adds the missing target type.
    """
```

### `core/framing/compose.py`

```python
def compose_frame(
    target_position: TargetPosition,
    equipment: Equipment,
    *,
    seeing_arcsec: float = 2.0,
) -> FrameDescription: ...
```

Reutiliza `compute_image_scale`, `compute_fov`, `check_sampling` de `core.imaging`. Cálculo de `target_fits_in_frame`:

```python
target_diameter_deg = target_position.angular_diameter_arcmin / 60.0
target_fits_in_frame = target_diameter_deg < min(fov_w_deg, fov_h_deg) * 0.9
```

(Margen del 10% para no declarar "fits" cuando el target apenas cabe.)

### `core/framing/svg.py`

```python
def render_svg(frame: FrameDescription) -> str:
    """Render a FrameDescription as a deterministic SVG string.

    Dispatches on frame.target_position.target.type. Sprint 2 v0 only
    handles 'solar'; other types raise NotImplementedError.
    """
```

Layout (canvas 600×600 px):

```python
SCENE_ARCMIN = max(
    target_diameter_arcmin * 1.5,
    fov_w_arcmin * 1.2,
    fov_h_arcmin * 1.2,
)
px_per_arcmin = 600 / SCENE_ARCMIN
```

Elementos SVG:
- `<rect>` fondo: `#0a0a1a`
- `<circle>` disco solar: `cx=300 cy=300 r=target_radius_px fill="#ffb000"`
- `<rect>` FOV: centrado, `stroke="#ff3030" fill="none" stroke-width=2`
- `<text>` cardinales N/E/S/W en bordes
- `<text>` título: `"Sun from {location.name} at {observed_at} UTC"`
- `<text>` footer multi-línea: FOV, scale, alt, az, airmass, sampling verdict
- Si `altitude_deg <= 0`: `<text>` banner adicional `"Sun is below horizon (alt = X.X°)"`

## Feeds nuevos

Patrón idéntico a `noaa_swpc.py` de Sprint 1: `async`, `@ttl_cached`, errores tipados, `client: httpx.AsyncClient | None` inyectable.

### `feeds/nominatim.py`

```python
@ttl_cached(seconds=86400)
async def geocode(
    query: str, *, client: httpx.AsyncClient | None = None,
) -> Location: ...
```

| Aspecto | Valor |
|---------|-------|
| Endpoint | `GET https://nominatim.openstreetmap.org/search` |
| Query params | `q={query}&format=json&limit=1` |
| Header obligatorio | `User-Agent: nadir-astro/{__version__} (+https://github.com/nadir-astro)` |
| TTL cache | 86400 s (24 h) |
| Errores | empty result → `FeedParseError`; 429 → `FeedRateLimitedError`; otros HTTPError → `FeedUnavailableError` |
| Output | `Location(name=display_name, latitude=float(lat), longitude=float(lon), elevation_m=0.0)` |

### `feeds/open_meteo.py`

```python
@ttl_cached(seconds=86400)
async def get_elevation(
    latitude: float, longitude: float, *, client: httpx.AsyncClient | None = None,
) -> float: ...
```

| Aspecto | Valor |
|---------|-------|
| Endpoint | `GET https://api.open-meteo.com/v1/elevation` |
| Query params | `latitude={lat}&longitude={lon}` |
| TTL cache | 86400 s |
| Parse | `{"elevation": [16.0]}` → `float(payload["elevation"][0])` |
| Errores | malformado → `FeedParseError`; resto estándar |

### `feeds/places.py`

```python
@ttl_cached(seconds=86400)
async def resolve_place(
    query: str, *, client: httpx.AsyncClient | None = None,
) -> Location:
    loc = await nominatim.geocode(query, client=client)        # debe tener éxito
    try:
        elevation = await open_meteo.get_elevation(
            loc.latitude, loc.longitude, client=client,
        )
    except FeedError as exc:
        logger.warning("elevation fetch failed for %s: %s", loc.name, exc)
        return loc
    return loc.model_copy(update={"elevation_m": elevation})
```

`logger = logging.getLogger(__name__)`. Stdlib, sin deps nuevas.

## Surface CLI

### `nadir resolve --query "Mahón"`

| Flag | Tipo | Default | Descripción |
|------|------|---------|-------------|
| `--query` / `-q` | str | required | Nombre del sitio |
| `--json` | bool | False | Output JSON en vez de texto |

Output texto:
```
Name:       Mahón, Menorca, Illes Balears, España
Latitude:   39.8896°
Longitude:   4.2658°
Elevation: 16 m
```

### `nadir frame`

| Flag | Tipo | Default | Descripción |
|------|------|---------|-------------|
| `--target` | str | "Sun" | Nombre del objeto celeste |
| `--place` | str | None | Nombre de sitio (mutex con --lat/--lon) |
| `--lat` | float | None | Latitud explícita |
| `--lon` | float | None | Longitud explícita |
| `--elevation` | float | 0.0 | Elevación en metros (solo aplica con --lat/--lon) |
| `--when` | datetime | now UTC | ISO 8601 |
| `--focal` | float | required | Focal length en mm |
| `--aperture` | float | required | Apertura en mm |
| `--pixel` | float | required | Pixel pitch en µm |
| `--sensor-w` | float | required | Sensor width en mm |
| `--sensor-h` | float | required | Sensor height en mm |
| `--barlow` | float | 1.0 | Multiplicador Barlow/reducer |
| `--telescope` | str | "" | Label opcional |
| `--camera` | str | "" | Label opcional |
| `--seeing` | float | 2.0 | Expected FWHM seeing |
| `--out` | path | None | Escribir SVG a archivo (else stdout) |

Validación: `--place` o (`--lat`+`--lon`) requerido. Mutex.

Errores: `FeedError`, `NotImplementedError`, `ValueError` → exit 1 con mensaje legible vía `typer.echo(err=True)`.

## Surface MCP

### `resolve_place(query: str) -> dict`

Wrapper de `feeds.places.resolve_place`. Devuelve `Location.model_dump(mode="json")`.

### `frame(target: str, location: dict, equipment: dict, when: datetime, seeing_arcsec: float = 2.0, include_svg: bool = True) -> dict`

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

Inputs como `dict` con `Pydantic.model_validate` interno: portable across MCP clients, errores de validación con detalle por campo que el LLM puede corregir.

## Tests

| Archivo | Casos esperados | Cuenta aprox. |
|---------|-----------------|---------------|
| `test_ephemeris_positions.py` | Sun en sitio conocido a hora conocida (snapshots vs astropy real); below horizon → airmass=None; `NotImplementedError` para 3 tipos no-solar; observación en ecuador en equinoccio a mediodía local → altitud cerca de 90° | ~8 |
| `test_ephemeris_kasten_young.py` | 90°→1.0; 30°→~2.0; 5°→~10–11; 1°→finito y > 20; monotónico decreciente conforme altitud aumenta. La función es interna (`_`-prefixed); la precondición `altitude>0` la garantiza el call site, así que no se testea rechazo aquí. | ~5 |
| `test_targets_catalog.py` | "sun"/"Sun"/"SOL"→solar; ""→ValueError; "M31"→ValueError con mensaje sobre Sprint 3 | ~5 |
| `test_framing_compose.py` | HelioStar nativo→fits=True; con 5×Barlow→fits=False; field validation propagada; reuso correcto de `core.imaging` | ~6 |
| `test_framing_svg.py` | output válido (`<svg…</svg>`); contiene `<circle>`, `<rect>`, labels N/E/S/W; **snapshot test** vs fixture SVG; banner below-horizon presente cuando alt<0; ambos casos (Sun cabe / no cabe) renderizan | ~7 |
| `test_mcp_frame.py` | E2E con feeds mockeados: Location → TargetPosition → FrameDescription → SVG; `include_svg=False` omite key svg | ~3 |
| `feeds/test_nominatim.py` | Happy con fixture; empty result→FeedParseError; 429→FeedRateLimitedError; network error→FeedUnavailableError; **User-Agent header verificado**; cache hit | ~7 |
| `feeds/test_open_meteo.py` | Happy; malformed→FeedParseError; cache hit | ~4 |
| `feeds/test_places.py` | Happy compose; open_meteo falla→fallback a 0m con warning capturado; nominatim falla→propaga | ~4 |

**Total estimado:** ~50 tests nuevos. Sumados a los 70 existentes ≈ **120 tests** al cerrar Sprint 2.

Reuso de `tests/feeds/conftest.py::_reset_feed_caches` ya existente para aislamiento de cache entre tests.

## Fixtures

`scripts/refresh_fixtures.py` se extiende con dos endpoints nuevos:

```python
_ENDPOINTS_NEW = (
    _Endpoint("nominatim_mahon", "https://nominatim.openstreetmap.org/search?q=Mahón,+España&format=json&limit=1"),
    _Endpoint("open_meteo_elevation_mahon", "https://api.open-meteo.com/v1/elevation?latitude=39.8896&longitude=4.2658"),
)
```

Headers: `User-Agent` para Nominatim configurado en el script.

Nombres de archivo:
- `tests/fixtures/feeds/nominatim/mahon_2026-04-25.json`
- `tests/fixtures/feeds/open_meteo/elevation_mahon_2026-04-25.json`

SVG snapshots se generan **manualmente** la primera vez ejecutando el código en un test que escriba a fixture, y se commitean. Subsecuentemente, el snapshot se compara byte-a-byte.

## Quality gates (obligatorios al cerrar Sprint 2)

```bash
uv sync --extra dev
uv run pytest                  # ~120 tests, todos verdes
uv run ruff check .            # zero warnings
uv run mypy src tests          # zero errors, --strict
```

Smoke test E2E:
```bash
uv run nadir resolve --query "Mahón"
uv run nadir frame --target Sun --place "Mahón" --when 2026-08-12T17:00 \
    --focal 4000 --aperture 100 --pixel 9.0 --sensor-w 14.47 --sensor-h 9.94 \
    --barlow 5.0 --out /tmp/eclipse-mahon.svg
open /tmp/eclipse-mahon.svg    # validación visual humana
```

## Asunciones y open questions a vigilar

1. **FastMCP soporta `dict` en signatures de tools async**: confirmado por el patrón existente en `sun_now`, pero a verificar empíricamente que pasar un dict desde un cliente MCP llega bien al `model_validate`.
2. **`get_sun(t)` con IERS-B bundled cubre fechas hasta ~6 meses antes del release de astropy**: para el eclipse 2026-08-12 con astropy ≥7.0 (release 2026), debería estar cubierto. Si una fecha cae fuera, mensaje accionable hacia `nadir refresh-ephemeris` (Sprint 2.5).
3. **Snapshot SVG es estable**: depende de orden de atributos f-string + precisión de números. Hay que congelar precision de floats en SVG (`f"{x:.2f}"` etc.) para que el snapshot no flake.
4. **Logging vía stdlib `logging`**: nadie lo configura aún en Nadir; los warnings de `feeds/places.py` se imprimen al root logger. Aceptable para v0; configuración de logging es Sprint 2.5+.

## Implementación: orden sugerido

1. Schemas (`core/ephemeris/schemas.py`, `core/framing/schemas.py`).
2. `core/targets/catalog.py` con dispatcher v0.
3. `core/ephemeris/positions.py` — Kasten-Young primero (más fácil de testear), luego `_compute_solar_position`, luego dispatcher.
4. `core/framing/compose.py` — reutiliza primitivas existentes.
5. `core/framing/svg.py` — renderer; iterar hasta SVG visualmente correcto y snapshotear.
6. `feeds/nominatim.py`, `feeds/open_meteo.py`, `feeds/places.py` — patrón Sprint 1.
7. Extender `scripts/refresh_fixtures.py` y capturar fixtures.
8. Tests por módulo conforme se va escribiendo.
9. CLI `nadir frame` y `nadir resolve`.
10. MCP tools `frame` y `resolve_place`.
11. Integration test `test_mcp_frame.py`.
12. Smoke test E2E manual.
13. Actualizar `CLAUDE.md` (Sprint 2 DONE).

Cada paso pasa los 3 quality gates antes de continuar.
