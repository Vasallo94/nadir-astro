# Sprint 3 — Deep-sky targets + unificación de catálogos

**Status:** Approved (design)
**Date:** 2026-05-02
**Deciders:** Enrique Vasallo
**Predecessors:** [Sprint 2 — framing + ephemeris](./2026-04-25-sprint-2-framing-design.md), [ADR-0003 — Nadir como capability server](../../adr/0003-nadir-mcp-capability-server.md)

---

## Resumen ejecutivo

Sprint 2.5 cerró el planner nocturno usando un catálogo curado de 17 entradas hardcoded en `nadir.planner.catalog._CATALOG`. Esto produce un divorcio incómodo: el planner recomienda M 31, pero `frame` no sabe encuadrarlo (solo conoce el Sol). Sprint 3 cierra ese divorcio.

**Decisión central:** sustituir el catálogo curado por **OpenNGC empaquetado** (~14k objetos) más un mapa de aliases folk minúsculo. El scoring que antes leía campos hand-tuned (`moonlight_sensitivity`, `recommended_min_aperture_mm`, `best_for_modes`) pasa a derivarse de fórmulas físicas sobre los datos físicos del catálogo. La capa de dominio se refactoriza para soportar deep-sky en `compute_target_position` y se introduce `TargetGroup` para nombres folk de varios objetos (Triplete de Leo, Markarian's Chain, etc.).

Este sprint tiene tres entregables visibles:

1. `nadir frame --target "M 31"` (single) y `nadir frame-group --group "Leo Triplet"` (group) funcionan end-to-end.
2. MCP tool nueva `target_observability` (prometida en ADR-0003 y faltante).
3. `rank_targets` y `build_session_plan` operan sobre OpenNGC con scoring derivado, sin perder la UX del modo "showpiece" gracias a `featured.toml`.

## Contexto

### Estado heredado de Sprint 2.5

`src/nadir/planner/catalog.py` define `_CATALOG: tuple[CatalogTarget, ...]` con 17 entradas hand-tuned. Cada entrada mezcla **datos físicos verificables** (RA, Dec, magnitud, tamaño) con **opinión de producto** (`moonlight_sensitivity=0.95`, `recommended_min_aperture_mm=120`, `notes="needs short focal"`).

`src/nadir/core/targets/catalog.py` solo resuelve `"sun"` y `"sol"` a un `Target`. Los DSO no están conectados.

`src/nadir/core/ephemeris/positions.py` solo sabe del Sol; cualquier otro `target.type` lanza `NotImplementedError`.

`src/nadir/core/framing/svg.py` solo dibuja el disco solar.

### Fuerzas

1. **Cero deuda perpetua.** Mantener `moonlight_sensitivity` por objeto a mano no escala. Los datos físicos vienen de catálogos serios; las opiniones derivables salen de fórmulas.
2. **Offline-first explícito.** `CLAUDE.md` ya configura `astropy.iers.conf.auto_download = False`. Cualquier solución que requiera red para resolver "M 31" lo viola.
3. **MCP latency predecible.** El host (Claude Desktop, ChatGPT, etc.) llama tools con expectativa de respuesta determinista en sub-segundo. Descargas dinámicas introducen modos de fallo nuevos y latencias variables.
4. **Honestidad arquitectónica.** Si Nadir recomienda M 31 pero no sabe encuadrarla, el sistema miente. Sprint 3 cierra eso.

## Decisiones arquitectónicas

### D1: OpenNGC empaquetado en el wheel (vs descarga dinámica)

**Decisión:** OpenNGC se distribuye dentro del paquete (`src/nadir/data/opennc/opennc.csv`, ~2 MB).

**Rationale:**

1. **Coherencia con offline-first.** `CLAUDE.md` declara `iers.conf.auto_download = False`. Romper eso para ahorrar 600 KB de wheel sería incongruente con un principio ya escrito.
2. **MCP first-call predecible.** Si la primera tool call (`frame("M 31", ...)`) tuviera que descargar un CSV, fallaría con timeouts en Wi-Fi caprichoso o redes corporativas con proxy. El usuario instala Nadir y espera que funcione.
3. **Tests deterministas.** Mockear descargas o setup-ear fixtures de red consume el presupuesto de tiempo del suite. CI offline rompería.
4. **+2 MB es ruido.** astropy ya pesa ~80 MB instalado. El delta es irrelevante.
5. **Updates entre releases no son problema real ahora.** OpenNGC se actualiza ~1-2 veces al año; Nadir va a liberar más a menudo. Si en el futuro un usuario lo pide, se añade un override opcional vía `$NADIR_DATA_HOME` (~20 líneas, decisión reversible).

**Descartado:** descarga al primer uso a `~/.nadir/cache/`. Paga complejidad (retry, checksum, errores de red) por un beneficio que nadie ha pedido.

### D2: `Target` como discriminated union (vs Target con campos opcionales)

**Decisión:** refactorizar `nadir.core.schemas.Target` a una unión discriminada de `SolarTarget | LunarTarget | PlanetaryTarget | DeepSkyTarget`.

**Rationale:** la alternativa (un `Target` con todos los campos opcionales según el caso) obliga a `assert target.ra_deg is not None` en cada call site DSO, contaminando el código y rompiendo el espíritu de `mypy --strict`. La discriminated union convierte el dispatcher de `compute_target_position` en un `match` exhaustivo verificado por mypy. Es un breaking change aceptable en pre-1.0 y prepara Sprint 4 (lunar/planetary) sin más refactor.

### D3: `TargetGroup` como tipo de dominio

**Decisión:** introducir `TargetGroup` como schema separado, conteniendo `tuple[DeepSkyTarget, ...]` y derivando centroide y bounding box.

**Rationale:** los nombres folk multi-objeto ("Triplete de Leo", "Markarian's Chain") son **el lenguaje real del astrofotógrafo**. No están en OpenNGC. La alternativa (delegar la descomposición al host) traslada conocimiento astronómico fuera de Nadir, contradice el ADR-0003 y obliga a re-implementar bounding box en cada host.

### D4: Tools MCP separadas para single vs group

**Decisión:** `frame` (solo single, error accionable si se le pasa un grupo) + `frame_group` (solo group). Output schemas separados.

**Rationale:** schemas más simples, decisión explícita del host, un `output_schema` por tool. La alternativa (una tool con discriminador `kind` en la salida) era más compacta pero menos honesta.

`target_observability` y `resolve_target` se mantienen únicas porque su salida ya es heterogénea por naturaleza.

### D5: Scoring derivado por fórmulas, no por curaduría

**Decisión:** los campos antes hand-tuned (`moonlight_sensitivity`, `recommended_min_aperture_mm`, `best_for_modes`) se computan en `nadir.core.scoring` a partir de magnitud, tamaño y subtipo del catálogo OpenNGC más el estado del observador.

**Rationale:** las opiniones derivables (qué tan sensible a la Luna, qué apertura mínima recomendar) son **deducibles de física estándar** (surface brightness, mag límite del telescopio). Mantenerlas curadas a mano es deuda perpetua que no escala a 14k objetos. El usuario puede inspeccionar las métricas derivadas en cada `RankedTarget`, manteniéndose la explicabilidad.

**Descartado:** fórmula literal de Krisciunas & Schaefer (1991) para sky brightness lunar. Sustituida por aproximación de ~10 líneas que captura la dinámica correcta (decae con separación, crece con fase y altitud lunar). Si algún día hace falta precisión investigadora, sustituir es local.

### D6: Curaduría irreducible

**Decisión:** se mantienen DOS ficheros curados, ambos minúsculos:

- `aliases.toml` (~30-50 entradas): folk names → IDs OpenNGC. Singular ("Andromeda" → ["NGC 224"]) o múltiple ("Leo Triplet" → ["NGC 3623", "NGC 3627", "NGC 3628"]).
- `featured.toml` (~50 IDs por estación): listas para "qué hay bonito en otoño". **Sin metadata, solo IDs**.

Cero `moonlight_sensitivity = 0.95`. Cero `recommended_min_aperture_mm`. Esa categoría de curaduría desaparece.

## Sección 1 — Capa de datos

### Estructura de paquete

```
src/nadir/data/
├── __init__.py
├── opennc/
│   ├── __init__.py
│   ├── README.md          # versión, fecha de captura, URL fuente, licencia
│   ├── opennc.csv         # ~14k filas, ~2 MB
│   └── loader.py          # parsing + normalización + cache en memoria
├── aliases.toml           # ~30-50 nombres folk
├── featured.toml          # ~50 IDs por estación
└── LICENSE-OPENNGC.txt    # texto literal CC-BY-SA-4.0
```

### `OpenNGCEntry` schema

```python
class OpenNGCEntry(BaseModel):
    id: str                                  # forma normalizada: "NGC 224", "M 31"
    canonical_id: str                        # siempre NGC/IC: "NGC 224"
    aliases_in_catalog: tuple[str, ...]      # ("M 31", "Messier 31")
    object_type: DSOSubtype                  # enum: galaxy, emission_nebula, ...
    ra_deg: float
    dec_deg: float
    magnitude_v: float | None                # OpenNGC tiene huecos
    angular_size_major_arcmin: float | None
    angular_size_minor_arcmin: float | None
    position_angle_deg: float | None
    constellation: str | None

    model_config = ConfigDict(frozen=True)
```

`DSOSubtype = Literal["galaxy", "open_cluster", "globular_cluster", "emission_nebula", "planetary_nebula", "reflection_nebula", "dark_nebula", "double_star", "asterism", "supernova_remnant", "other"]`.

**Unificación con `TargetClass` actual del planner:** el alias `TargetClass` en [`nadir/planner/schemas.py`](../../../src/nadir/planner/schemas.py) (6 valores) se sustituye por `DSOSubtype` (11 valores). Esto es un breaking change documentado: el host MCP que pasara `preferences.target_classes = ["dark_nebula"]` antes habría fallado validación; ahora es válido.

### `loader.py` — contrato

```python
@lru_cache(maxsize=1)
def load_opennc() -> dict[str, OpenNGCEntry]:
    """Parse the bundled OpenNGC CSV. Cached for the process lifetime.
    Returns a dict keyed by canonical_id, with all aliases mapped to the same entry.
    """

def lookup_opennc(query: str) -> OpenNGCEntry | None:
    """Case-insensitive lookup, normalizing 'M31'/'M 31'/'Messier 31' to the same entry."""
```

**Decisiones clave:**

- **Lazy load.** El CSV se parsea al primer `lookup_opennc()`, no al import. `nadir --help` sigue siendo instantáneo.
- **In-memory dict.** 14k entries × ~10 campos cabe en <5 MB de RAM. Sin sqlite.
- **Pydantic models.** Coherencia con el resto del repo, `mypy --strict` clean.
- **`canonical_id` = NGC/IC siempre.** M 31 y NGC 224 son la misma entrada con `canonical_id = "NGC 224"` y `aliases_in_catalog = ("M 31",)`.

### `aliases.toml` — formato

```toml
[leo_triplet]
display_name = "Leo Triplet"
members = ["NGC 3623", "NGC 3627", "NGC 3628"]

[markarian_chain]
display_name = "Markarian's Chain"
members = ["NGC 4374", "NGC 4406", "NGC 4435", "NGC 4438", "NGC 4458", "NGC 4461"]

[andromeda]
display_name = "Andromeda Galaxy"
members = ["NGC 224"]
```

Alias de **un solo miembro**: cubre nombres folk que OpenNGC no indexa como string libre. Resuelve a `DeepSkyTarget` directamente, no a `TargetGroup` de un elemento.

Alias de **varios miembros**: define un grupo visual. Resuelve a `TargetGroup`.

### `featured.toml` — formato

```toml
[spring]
ids = ["NGC 5194", "NGC 5457", "NGC 4565", "NGC 3623", "NGC 3627", "NGC 3628"]

[summer]
ids = ["NGC 6611", "NGC 6523", "NGC 6720", ...]

[autumn]
ids = ["NGC 224", "NGC 598", "NGC 6960", ...]

[winter]
ids = ["NGC 1976", "NGC 2244", "NGC 2168", ...]
```

Solo IDs canónicos. Sin metadata. Para `rank_targets(session_style="showpiece")`: ranking sobre estos ~50 en lugar de OpenNGC entero.

### Empaquetado en el wheel

```toml
# pyproject.toml
[tool.hatch.build.targets.wheel.force-include]
"src/nadir/data/opennc/opennc.csv" = "nadir/data/opennc/opennc.csv"
"src/nadir/data/aliases.toml" = "nadir/data/aliases.toml"
"src/nadir/data/featured.toml" = "nadir/data/featured.toml"
"src/nadir/data/LICENSE-OPENNGC.txt" = "nadir/data/LICENSE-OPENNGC.txt"
```

### Lo que se borra

- `src/nadir/planner/catalog.py:_CATALOG` (los 17 entries hand-tuned).
- `src/nadir/planner/schemas.py:CatalogTarget` (lo reemplaza `DeepSkyTarget`).

## Sección 2 — Dominio

### `Target` como discriminated union

```python
class SolarTarget(BaseModel):
    type: Literal["solar"] = "solar"
    name: str = "Sun"

class LunarTarget(BaseModel):
    type: Literal["lunar"] = "lunar"
    name: str = "Moon"

class PlanetaryTarget(BaseModel):
    type: Literal["planetary"] = "planetary"
    body_name: Literal["mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune"]
    name: str

class DeepSkyTarget(BaseModel):
    type: Literal["deep_sky"] = "deep_sky"
    name: str
    canonical_id: str
    subtype: DSOSubtype
    ra_deg: float
    dec_deg: float
    magnitude_v: float | None = None
    angular_size_major_arcmin: float | None = None
    angular_size_minor_arcmin: float | None = None
    position_angle_deg: float | None = None
    constellation: str | None = None

Target = Annotated[
    SolarTarget | LunarTarget | PlanetaryTarget | DeepSkyTarget,
    Discriminator("type"),
]
```

**Cambios a `TargetPosition`:**

- `angular_diameter_arcmin: float | None` (antes obligatorio). DSO sin tamaño catalogado → `None`. Para DSO extensos, mantiene el eje mayor como "diámetro" representativo.
- `angular_size_minor_arcmin: float | None` (nuevo). Eje menor de la elipse de un DSO. `None` para circulares (Sol) o desconocidos.
- `position_angle_deg: float | None` (nuevo). Ángulo de orientación del eje mayor (de N hacia E). Lo necesita el SVG renderer para dibujar la elipse rotada.

### `TargetGroup`

```python
class TargetGroup(BaseModel):
    name: str                                              # "Leo Triplet"
    members: tuple[DeepSkyTarget, ...] = Field(min_length=2)

    @property
    def primary(self) -> DeepSkyTarget:
        return self.members[0]

    @property
    def centroid_ra_dec(self) -> tuple[float, float]:
        ras = [m.ra_deg for m in self.members]
        decs = [m.dec_deg for m in self.members]
        return (sum(ras) / len(ras), sum(decs) / len(decs))

    @property
    def bounding_box_deg(self) -> tuple[float, float]:
        """(width, height). Asume el grupo NO cruza RA=0h."""
        ras = [m.ra_deg for m in self.members]
        decs = [m.dec_deg for m in self.members]
        return (max(ras) - min(ras), max(decs) - min(decs))

    model_config = ConfigDict(frozen=True)
```

**Wrap-around RA = 0h:** los grupos folk son chicos (<5°). Si en el futuro aparece uno que cruza, añadimos detección. **No construimos por adelantado.**

### `resolve_target` extendido

```python
def resolve_target(name: str) -> Target | TargetGroup:
    key = name.strip().lower()

    # 1. Solar built-in
    if key in {"sun", "sol"}:
        return SolarTarget()

    # 2. Aliases folk
    alias = lookup_alias(key)
    if alias is not None:
        members = tuple(_target_from_opennc(oid) for oid in alias.members)
        if len(members) == 1:
            return members[0]
        return TargetGroup(name=alias.display_name, members=members)

    # 3. OpenNGC directo
    entry = lookup_opennc(name)
    if entry is not None:
        return _target_from_opennc(entry)

    raise TargetNotFoundError(name)
```

### `compute_target_position` extendido

```python
def compute_target_position(target: Target, location: Location, when: datetime) -> TargetPosition:
    match target:
        case SolarTarget():
            return _compute_solar_position(location, when)
        case DeepSkyTarget():
            return _compute_dso_position(target, location, when)
        case LunarTarget() | PlanetaryTarget():
            raise NotImplementedError(
                f"{target.type!r} arrives in Sprint 4; only solar and deep_sky "
                f"are supported in Sprint 3."
            )
```

`_compute_dso_position` construye `SkyCoord(ra=target.ra_deg * u.deg, dec=target.dec_deg * u.deg, frame='icrs')`, transforma a AltAz local, calcula airmass con la misma Kasten-Young que el solar, propaga `angular_diameter_arcmin = target.angular_size_major_arcmin`, `angular_size_minor_arcmin = target.angular_size_minor_arcmin`, `position_angle_deg = target.position_angle_deg` (todos pueden ser `None` si OpenNGC no los tiene). `distance_au = None` (DSO no se mide en AU).

### `compute_group_position`

```python
class GroupPosition(BaseModel):
    group: TargetGroup
    location: Location
    observed_at: AwareDatetime
    computed_at: AwareDatetime
    centroid: TargetPosition
    members: tuple[TargetPosition, ...]
    bounding_box_deg: tuple[float, float]

    model_config = ConfigDict(frozen=True)


def compute_group_position(group: TargetGroup, location: Location, when: datetime) -> GroupPosition:
    members = tuple(compute_target_position(m, location, when) for m in group.members)
    centroid_target = DeepSkyTarget(
        name=f"{group.name} centroid",
        canonical_id=group.primary.canonical_id,
        subtype=group.primary.subtype,
        ra_deg=group.centroid_ra_dec[0],
        dec_deg=group.centroid_ra_dec[1],
    )
    centroid = compute_target_position(centroid_target, location, when)
    return GroupPosition(
        group=group,
        location=location,
        observed_at=when,
        computed_at=datetime.now(UTC),
        centroid=centroid,
        members=members,
        bounding_box_deg=group.bounding_box_deg,
    )
```

## Sección 3 — Scoring derivado

### Nuevo módulo `nadir.core.scoring`

```
src/nadir/core/scoring/
├── __init__.py
├── schemas.py        # DerivedTargetMetrics
├── physical.py       # surface_brightness, derive_*
└── moon.py           # sky_brightness_increment_from_moon
```

### `DerivedTargetMetrics`

```python
class DerivedTargetMetrics(BaseModel):
    surface_brightness_mag_arcsec2: float | None
    moonlight_sensitivity: float = Field(ge=0, le=1)
    recommended_min_aperture_mm: float
    best_for_modes: frozenset[ObservingMode]

    model_config = ConfigDict(frozen=True)


def derive_metrics(target: DeepSkyTarget) -> DerivedTargetMetrics:
    """Compute all derived metrics from physical catalog data."""
```

### Fórmulas

**Surface brightness:**

```python
def surface_brightness(
    mag_v: float | None,
    major_arcmin: float | None,
    minor_arcmin: float | None,
) -> float | None:
    if mag_v is None or major_arcmin is None:
        return None
    minor = minor_arcmin if minor_arcmin is not None else major_arcmin
    area_arcsec2 = math.pi * (major_arcmin * 60) * (minor * 60)
    return mag_v + 2.5 * math.log10(area_arcsec2)
```

Sanity (rangos esperados):

| Target | μ esperado |
|--------|-----------|
| M 42 (mag 4, 65'×60') | ~22.0 |
| M 31 (mag 3.4, 190'×60') | ~22.2 |
| M 33 (mag 5.7, 70'×40') | ~23.5 |
| NGC 7000 (mag 4, 120'×100') | ~23.6 |
| M 13 (mag 5.8, 20'×20') | ~20.5 |

**moonlight_sensitivity:**

```python
def derive_moonlight_sensitivity(surface_brightness: float | None) -> float:
    if surface_brightness is None:
        return 0.6
    return max(0.1, min(1.0, (surface_brightness - 20.0) / 4.0))
```

**recommended_min_aperture_mm:**

```python
def derive_min_aperture_visual_mm(
    mag_v: float | None, surface_brightness: float | None
) -> float:
    if mag_v is None:
        return 60.0
    point_aperture = 10 ** (mag_v / 5.0)
    if surface_brightness is not None and surface_brightness > 22.5:
        extended_aperture = 80.0 * (1.4 ** ((surface_brightness - 22.5) / 0.5))
        return max(60.0, point_aperture, extended_aperture)
    return max(60.0, point_aperture)
```

**best_for_modes:**

```python
def derive_best_modes(
    mag_v: float | None,
    angular_size_major_arcmin: float | None,
    surface_brightness: float | None,
) -> frozenset[ObservingMode]:
    modes: set[ObservingMode] = set()
    if angular_size_major_arcmin is not None and angular_size_major_arcmin > 0.3:
        modes.add("imaging")
    if mag_v is not None and mag_v < 8.5:
        modes.add("visual")
    elif surface_brightness is not None and surface_brightness < 22.0:
        modes.add("visual")
    return frozenset(modes) or frozenset({"imaging"})
```

**sky_brightness_increment_from_moon (`moon.py`):** aproximación inspirada en Krisciunas & Schaefer 1991 sin reproducir literalmente.

```python
def sky_brightness_increment_from_moon(
    moon_illumination: float,
    moon_altitude_deg: float,
    target_altitude_deg: float,
    moon_target_separation_deg: float,
) -> float:
    """mag/arcsec² de aclaramiento del cielo cerca del target. 0 si Luna bajo horizonte."""
    if moon_altitude_deg <= 0 or target_altitude_deg <= 0:
        return 0.0
    phase_factor = moon_illumination ** 0.7
    altitude_factor = math.sin(math.radians(moon_altitude_deg))
    sep_factor = math.exp(-moon_target_separation_deg / 40.0)
    return 5.0 * phase_factor * altitude_factor * sep_factor
```

### Cambios al planner

`nadir/planner/scoring.py:_score_target` se simplifica: deja de leer `target.moonlight_sensitivity`, `target.recommended_min_aperture_mm`, `target.best_for_modes`, y consulta `derive_metrics(target)` en su lugar. El esqueleto de score (altitude_score, duration_score, mode_bonus, aperture_bonus, fit_bonus, filter_bonus, moon_penalty, weather_multiplier) se mantiene.

`_filter_bonus` lee `target.subtype` en vez de `target.target_class`.

### Pre-filtering para no rankear 14k objetos

```python
def _candidate_targets(
    preferences: SessionPreferences,
    location: Location,
    equipment: Equipment,
) -> Iterable[DeepSkyTarget]:
    # 1. Filtro por declinación
    min_dec = location.latitude - 90.0 + preferences.min_altitude_deg
    max_dec = location.latitude + 90.0 - preferences.min_altitude_deg

    # 2. Magnitud límite del equipo + margen
    mag_limit = 2.0 + 5.0 * math.log10(equipment.aperture_mm) + 3.0

    # 3. Subtypes solicitados
    subtypes = set(preferences.target_classes) if preferences.target_classes else None

    for entry in load_opennc().values():
        if not (min_dec <= entry.dec_deg <= max_dec):
            continue
        if entry.magnitude_v is not None and entry.magnitude_v > mag_limit:
            continue
        if subtypes and entry.object_type not in subtypes:
            continue
        yield _target_from_opennc(entry)
```

**Open question:** qué hacer con entries sin `magnitude_v` catalogada. Por ahora: **pasan el filtro por mag** (no podemos descartarlos). Se decide en el plan.

**Modo "showpiece":** si `preferences.session_style == "showpiece"`, iteramos solo sobre los IDs de la estación correspondiente de `featured.toml` (~50 objetos). Latencia <100ms.

### Cambio a `RankedTarget`

```python
class RankedTarget(BaseModel):
    target: DeepSkyTarget                    # antes CatalogTarget
    derived_metrics: DerivedTargetMetrics    # NUEVO — explicabilidad
    score: float
    ...                                       # resto igual
```

## Sección 4 — Superficie pública

### Tools MCP

#### Modificadas

**`frame`** — solo accepta single targets. Si `resolve_target` devuelve `TargetGroup`, error accionable: `"'<name>' resolves to a group of N targets. Use frame_group instead."`.

**`rank_targets`** — misma signature pública. Internamente: OpenNGC + scoring derivado. Defaults: si `preferences.session_style == "showpiece"`, usa `featured.toml`; en otros estilos, `_candidate_targets`. Cada `RankedTarget` ahora incluye `derived_metrics`.

**`build_session_plan`** — misma signature. Reescrito sobre OpenNGC con misma lógica que `rank_targets`.

#### Nuevas

**`frame_group`**

```python
@mcp.tool(output_schema=FrameGroupDescription.model_json_schema())
async def frame_group(
    group_name: str,
    location: dict[str, Any],
    equipment: dict[str, Any],
    when: AwareDatetime,
    seeing_arcsec: float = 2.0,
    include_svg: bool = True,
) -> dict[str, Any]:
    """Frame a multi-object group from aliases.toml."""
```

Resuelve `group_name` vía `lookup_alias`. Si no existe o es alias singular, error accionable.

**`target_observability`**

```python
@mcp.tool(output_schema=TargetObservabilityResponse.model_json_schema())
async def target_observability(
    target: str,
    location: dict[str, Any],
    start: datetime,
    end: datetime,
    equipment: dict[str, Any] | None = None,
    min_altitude_deg: float = 30.0,
) -> dict[str, Any]:
    """Compute alt/az curve, culmination, Moon separation, suitability rating."""
```

Output schema:

```python
class TargetObservabilityResponse(BaseModel):
    target: Target | TargetGroup
    location: Location
    window: TimeWindow
    altitude_curve: tuple[AltAzSample, ...]   # cada 5 min
    culmination_time: AwareDatetime | None
    max_altitude_deg: float
    minutes_above_min_altitude: int
    moon_separation_at_culmination_deg: float | None
    derived_metrics: DerivedTargetMetrics | None  # None si grupo
    framing_fit_score: float | None    # 0..1, solo si equipment != None
    framing_label: FramingLabel | None # de planner.schemas, solo si equipment != None
    rating: NightRating
```

Para grupos, `derived_metrics = None`. El host puede llamar `target_observability` por cada miembro si quiere métricas individuales.

**`resolve_target`** (NEW como tool pública)

```python
@mcp.tool
async def resolve_target(name: str) -> dict[str, Any]:
    """Resolve folk name or catalog ID to Target or TargetGroup.
    Returns: {kind: "single", ...} | {kind: "group", ...}
    """
```

### Resources MCP

#### Nuevos

**`nadir://catalog/featured-targets/{season}`**

```python
@mcp.resource(
    uri="nadir://catalog/featured-targets/{season}",
    name="Featured targets by season",
    mime_type="application/json",
)
async def featured_targets(season: str) -> str:
    """List of canonical OpenNGC IDs recommended for the season.
    season: 'spring' | 'summer' | 'autumn' | 'winter'
    """
```

Sin scoring, sin nightly state. Lista estática del TOML.

**`nadir://catalog/aliases`** (opcional)

Volcado JSON de `aliases.toml`. Útil para que el host conozca el vocabulario folk soportado.

### CLI

**`nadir frame`** — extendido. Solo single targets. Output más rico para DSO (subtype, mag, size). Si el target es grupo, error accionable apuntando a `nadir frame-group`.

**`nadir frame-group`** (NEW) — para grupos folk.

**`nadir target`** (NEW) — paralela a `target_observability` MCP. Útil para "¿es buena noche para M 31?":

```bash
nadir target --name "M 31" --place "Mahón" \
             --start 2026-10-15T19:00:00Z --end 2026-10-16T06:00:00Z
```

**`nadir resolve`** — **breaking change**: pasa de resolver places a resolver targets. El comando actual de places se renombra a `nadir place`.

### SVG renderer extendido

Dispatcher en `core/framing/svg.py:render_svg`:

```python
def render_svg(frame: FrameDescription | FrameGroupDescription) -> str:
    if isinstance(frame, FrameGroupDescription):
        return _render_group(frame)
    target = frame.target_position.target
    match target:
        case SolarTarget():
            return _render_solar(frame)
        case DeepSkyTarget():
            return _render_dso(frame)
        case LunarTarget() | PlanetaryTarget():
            raise NotImplementedError("Sprint 4")
```

`_render_dso` dibuja elipse (semiejes mayor/menor del catálogo) rotada por `position_angle_deg`. Color por subtype. Etiqueta con magnitud.

`_render_group` dibuja cada miembro en su posición relativa al centroide, bounding box punteado, FOV rectángulo, banner amarillo si el grupo no cabe.

## Sección 5 — Testing y empaquetado

### Refresh script

`scripts/refresh_opennc.py` — análogo a `scripts/refresh_fixtures.py`. Descarga upstream, normaliza, escribe el CSV en orden determinista (sorted by `canonical_id`), actualiza el README con versión + fecha. **Sin CI**, ejecución manual con commit explícito. Cambios al CSV se documentan en `CHANGELOG.md`.

### Estrategia de tests

**Fixture mini:** `tests/fixtures/opennc/opennc_mini.csv` con ~30 entries seleccionados (M 1, M 13, M 31, M 33, M 42, M 45, M 51, M 57, M 65, M 66, M 81, M 82, NGC 224, NGC 3623, NGC 3627, NGC 3628, NGC 7000, NGC 6960, NGC 1976, etc.). Usado por la mayoría de tests vía monkeypatch al loader. El catálogo completo solo se carga en `tests/data/test_opennc_loader.py`.

**Distribución de tests nuevos (~109 estimados):**

| Capa | Tests aprox. | Ficheros |
|------|--------------|----------|
| Loader OpenNGC | 8 | `tests/data/test_opennc_loader.py` |
| Aliases | 6 | `tests/data/test_aliases.py` |
| Featured | 4 | `tests/data/test_featured.py` |
| Discriminated union schemas | 10 | `tests/test_target_discriminated_union.py` |
| `resolve_target` (reescrito) | 12 | `tests/test_targets_catalog.py` |
| Ephemeris DSO | 8 | `tests/test_ephemeris_positions_dso.py` |
| Ephemeris group | 5 | `tests/test_ephemeris_group.py` |
| Scoring derivado | 15 | `tests/test_scoring_derived.py` |
| Scoring lunar | 6 | `tests/test_scoring_moon.py` |
| Planner reescrito | 8 | `tests/test_planner_*.py` (actualizados) |
| SVG snapshots DSO | 6 | `tests/test_framing_svg_dso.py` |
| MCP tools nuevas | 12 | `test_mcp_frame_group.py`, `test_mcp_target_observability.py`, `test_mcp_resolve_target.py` |
| CLI nuevos comandos | 9 | `test_cli_target.py`, `test_cli_frame_group.py`, `test_cli_resolve_target.py` |

Total estimado: ~109 nuevos sobre los 164 actuales = ~273.

**Sanity tests críticos del scoring:** parametrizados sobre M 31, M 42, M 33, NGC 7000, M 13. Si las fórmulas no caen en los rangos esperados, son bugs de fórmula no ajustables relajando thresholds.

**Snapshots SVG:** `m31_long_focal.svg`, `m31_wide_field.svg`, `leo_triplet_fits.svg`, `leo_triplet_too_tight.svg`, `m13_globular.svg`, `ngc7000_emission_nebula.svg`. Byte-stable.

### Presupuesto de tiempo

`AGENTS.md` dice "<10s total". Aceptable subir a 12-15s con justificación si las nuevas computaciones astropy + group calculations lo empujan. Mitigaciones disponibles:

- Fixture compartido a nivel `session` con `EarthLocation` y `Time` precomputados (evita re-construcción astropy).
- `@pytest.mark.slow` para tests que sí necesitan workflow astronómico completo.

Si nos pasamos de 15s, paramos y refactorizamos.

### Atribución y licencia

OpenNGC es **CC-BY-SA-4.0**. Implicaciones:

1. Sección "Datos de terceros" en `README.md` con atribución a Mattia Verga, versión, fuente.
2. `THIRD_PARTY_LICENSES.md` en raíz con el texto literal.
3. `pyproject.toml` declara `license-files = ["LICENSE", "THIRD_PARTY_LICENSES.md"]`.

Share-Alike no afecta al código de Nadir (MIT seguro, datos están separados), pero hay que documentar la separación.

## Inventario de archivos

### NEW

```
src/nadir/data/__init__.py
src/nadir/data/opennc/__init__.py
src/nadir/data/opennc/README.md
src/nadir/data/opennc/opennc.csv
src/nadir/data/opennc/loader.py
src/nadir/data/aliases.toml
src/nadir/data/featured.toml
src/nadir/data/LICENSE-OPENNGC.txt
src/nadir/core/scoring/__init__.py
src/nadir/core/scoring/schemas.py
src/nadir/core/scoring/physical.py
src/nadir/core/scoring/moon.py
scripts/refresh_opennc.py
THIRD_PARTY_LICENSES.md
tests/fixtures/opennc/opennc_mini.csv
tests/fixtures/svg/m31_long_focal.svg
tests/fixtures/svg/m31_wide_field.svg
tests/fixtures/svg/leo_triplet_fits.svg
tests/fixtures/svg/leo_triplet_too_tight.svg
tests/fixtures/svg/m13_globular.svg
tests/fixtures/svg/ngc7000_emission_nebula.svg
tests/data/__init__.py
tests/data/test_opennc_loader.py
tests/data/test_aliases.py
tests/data/test_featured.py
tests/test_target_discriminated_union.py
tests/test_ephemeris_positions_dso.py
tests/test_ephemeris_group.py
tests/test_scoring_derived.py
tests/test_scoring_moon.py
tests/test_framing_svg_dso.py
tests/test_mcp_frame_group.py
tests/test_mcp_target_observability.py
tests/test_mcp_resolve_target.py
tests/test_cli_target.py
tests/test_cli_frame_group.py
tests/test_cli_resolve_target.py
```

### MODIFIED

```
src/nadir/core/schemas.py             (Target → discriminated union)
src/nadir/core/ephemeris/positions.py (match exhaustivo + DSO branch)
src/nadir/core/ephemeris/schemas.py   (angular_diameter opcional + position_angle)
src/nadir/core/targets/catalog.py     (reescrito sobre OpenNGC + aliases)
src/nadir/core/framing/svg.py         (DSO single + group)
src/nadir/planner/scoring.py          (usa core.scoring.derived)
src/nadir/planner/schemas.py          (CatalogTarget → DeepSkyTarget)
src/nadir/planner/catalog.py          (replaced — itera OpenNGC con filtros)
src/nadir/cli/app.py                  (frame-group, target, resolve renombrado)
src/nadir/mcp/server.py               (frame_group, target_observability, resolve_target tools + featured-targets resource)
pyproject.toml                        (force-include data files + license-files)
README.md                             (atribución OpenNGC)
CHANGELOG.md                          (Sprint 3 breaking changes)
CLAUDE.md                             (mark Sprint 3 done, add ADR pointer)
AGENTS.md                             (actualizar test budget si se rebasa <10s)
```

### DELETED

```
src/nadir/planner/catalog.py:_CATALOG y CatalogTarget
```

## Open questions para el plan

1. **Entries sin `magnitude_v`:** decidir comportamiento del filtro de candidates. Default propuesto: dejarlos pasar (no podemos descartar lo que no conocemos). Reconsiderar tras medir cuántos entries reales caen en este caso.
2. **`_render_dso` colores por subtype:** falta concretar paleta. Propuesta: galaxy=#dadada, emission_nebula=#ff7070, planetary_nebula=#70ff90, globular_cluster=#a0a0ff, open_cluster=#80c0ff, dark_nebula=#202020, otros=#cccccc.
3. **Versión inicial de OpenNGC empaquetada:** decidir release concreto en el momento de ejecutar `refresh_opennc.py` por primera vez.
4. **Listas iniciales de `featured.toml`:** seleccionar los ~50 IDs por estación. Sugerencia: arrancar con Messier list filtrada por hora de culminación.
5. **`aliases.toml` v0:** lista mínima inicial. Sugerencia: ~15-20 entradas (singulares para Andromeda/Pinwheel/Sombrero/etc., grupos para Leo Triplet/Markarian's Chain/M81 Group).
6. **MCP prompts opt-in:** `frame_target_prompt`, `compare_sites_for_trip` mencionados en ADR-0003. Posiblemente fuera de scope de Sprint 3 — confirmar.

## Action items

Para `writing-plans` skill:

1. ADR-0004: actualizar `docs/adr/` con la decisión de empaquetado OpenNGC + scoring derivado.
2. Capa de datos completa (loader, aliases, featured, refresh script, atribución).
3. Refactor de `Target` a discriminated union + `TargetGroup`.
4. `compute_target_position` extendido + `compute_group_position`.
5. Módulo `nadir.core.scoring` completo (physical + moon + DerivedTargetMetrics).
6. Reescribir `nadir.planner.scoring` y `nadir.planner.catalog` sobre OpenNGC.
7. Tools MCP nuevas (`frame_group`, `target_observability`, `resolve_target`) + resource `featured-targets`.
8. CLI: `frame-group`, `target`, renombrado `resolve`/`place`.
9. SVG renderer extendido.
10. Tests por capa (~109 nuevos) + actualización de los actuales.
11. Documentación: README atribución, THIRD_PARTY_LICENSES, CHANGELOG, CLAUDE.md.

## Referencias

- [ADR-0001 — Contrato de la capa feeds](../../adr/0001-feeds-layer-contract.md)
- [ADR-0002 — Abstracción Target y frontera de astropy](../../adr/0002-target-abstraction-and-ephemeris-boundary.md)
- [ADR-0003 — Nadir como capability server](../../adr/0003-nadir-mcp-capability-server.md)
- [Sprint 2 spec — framing + ephemeris](./2026-04-25-sprint-2-framing-design.md)
- [OpenNGC upstream](https://github.com/mattiaverga/OpenNGC) (CC-BY-SA-4.0)
- Krisciunas, K., & Schaefer, B. E. (1991). *A model of the brightness of moonlight.* PASP, 103, 1033.
- Kasten, F., & Young, A. T. (1989). *Revised optical air mass tables and approximation formula.* Applied Optics, 28(22), 4735–4738.
