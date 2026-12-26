# ADR-0004: OpenNGC empaquetado en el wheel y scoring derivado por fórmulas

**Status:** Accepted
**Date:** 2026-05-03
**Deciders:** Enrique Vasallo (single maintainer — Sprint 3)

---

## Decisión

Este ADR captura dos decisiones arquitectónicas independientes de Sprint 3 que, juntas, cierran la brecha entre el planner nocturno y la capa de dominio:

**D1 — OpenNGC empaquetado en el wheel:** el catálogo OpenNGC (~14k objetos) se distribuye dentro del paquete Nadir como `src/nadir/data/opennc/opennc.csv` (~2 MB). Se accede vía `importlib.resources`, nunca mediante descarga dinámica. Los ficheros curados complementarios (`aliases.toml`, `featured.toml`) se empaquetan en el mismo árbol `nadir.data/`.

**D5 — Scoring derivado por fórmulas:** los campos antes mantenidos a mano en `nadir.planner.catalog._CATALOG` (`moonlight_sensitivity`, `recommended_min_aperture_mm`, `best_for_modes`) se eliminan. En su lugar, el módulo `nadir.core.scoring` los computa sobre la marcha a partir de magnitud, tamaño angular y subtipo extraídos de OpenNGC. El planner los consulta vía `derive_metrics(target: DeepSkyTarget) -> DerivedTargetMetrics`.

## Contexto

### Estado heredado de Sprint 2.5

Sprint 2.5 cerró el planner nocturno usando un catálogo curado de 17 entradas hard-coded en `nadir.planner.catalog._CATALOG`. Cada entrada mezclaba **datos físicos verificables** (RA, Dec, magnitud, tamaño) con **opinión de producto** (`moonlight_sensitivity=0.95`, `recommended_min_aperture_mm=120`, `notes="needs short focal"`).

Esto producía dos tensiones irresolubles a escala:

1. **Desconexión framing / planner.** `rank_targets` recomendaba M 31, pero `frame` no sabía encuadrarla (solo conocía el Sol). El sistema mentía.
2. **Deuda de curaduría perpetua.** Con 14k objetos en OpenNGC, mantener tres campos de opinión por objeto a mano no escala. Las fórmulas estándar de astrofísica (surface brightness, límite de magnitud por apertura) producen los mismos valores de forma determinista y auditable.

### Fuerzas

1. **Offline-first explícito.** `CLAUDE.md` declara `astropy.iers.conf.auto_download = False`. Cualquier solución que requiera red para resolver "M 31" lo viola directamente.
2. **MCP latency predecible.** El host (Claude Desktop, ChatGPT, Cursor) espera respuestas deterministas en sub-segundo. Descargas dinámicas al primer uso introducen modos de fallo nuevos y latencias variables incompatibles con esta garantía.
3. **Tests deterministas.** Mockear descargas o setear fixtures de red consume el presupuesto de tiempo del suite y complica CI.
4. **Explicabilidad.** La comunidad astronómica tolera mejor una recomendación cuando entiende por qué. Exponer `derived_metrics` en cada `RankedTarget` es más honesto que mostrar una puntuación opaca derivada de campos curados invisibles.
5. **Pre-1.0 permite breaking changes.** Reemplazar `CatalogTarget` y el catálogo de 17 entradas es disruptivo, pero no hay API pública estabilizada. El momento adecuado para hacerlo es ahora.

## Decisión D1 — OpenNGC empaquetado

OpenNGC se distribuye dentro del wheel de Nadir (nota: `opennc` es el token de ruta corto utilizado en todos los nombres de módulo, p. ej. `nadir.data.opennc`; el nombre de marca canónico en prosa sigue siendo OpenNGC):

```
src/nadir/data/
├── opennc/
│   ├── opennc.csv         # ~14k filas, ~2 MB
│   └── loader.py          # lazy load + lru_cache + lookup
├── aliases.toml           # ~30-50 folk names → IDs OpenNGC
├── featured.toml          # ~50 IDs canónicos por estación
└── LICENSE-OPENNGC.txt    # texto literal CC-BY-SA-4.0
```

El loader usa `importlib.resources` para localizar el CSV (`files("nadir.data.opennc") / "opennc.csv"`), parsea al primer `lookup_opennc()` call y mantiene el resultado en un `@lru_cache(maxsize=1)` de proceso. El catálogo completo (`dict[canonical_id → OpenNGCEntry]`) ocupa <5 MB de RAM. No se usa SQLite.

**Empaquetado en `pyproject.toml`:**

```toml
[tool.hatch.build.targets.wheel.force-include]
"src/nadir/data/opennc/opennc.csv"  = "nadir/data/opennc/opennc.csv"
"src/nadir/data/aliases.toml"       = "nadir/data/aliases.toml"
"src/nadir/data/featured.toml"      = "nadir/data/featured.toml"
"src/nadir/data/LICENSE-OPENNGC.txt"= "nadir/data/LICENSE-OPENNGC.txt"
```

**Atribución CC-BY-SA-4.0:** OpenNGC es obra de Mattia Verga, licenciado bajo Creative Commons Attribution-ShareAlike 4.0. Nadir incluye `THIRD_PARTY_LICENSES.md` en la raíz con el texto literal; `pyproject.toml` declara `license-files = ["LICENSE", "THIRD_PARTY_LICENSES.md"]`. El Share-Alike no afecta al código de Nadir (MIT), pero la separación se documenta explícitamente.

**Override opcional futuro:** si un usuario necesita una versión más reciente de OpenNGC sin reinstalar Nadir, puede colocar su propio CSV en `$NADIR_DATA_HOME/opennc/opennc.csv`. El loader comprueba esta variable antes de recurrir al path del paquete. Esta salida de escape requiere ~20 líneas adicionales y no está bloqueando en Sprint 3.

## Decisión D5 — Scoring derivado por fórmulas

Las métricas antes hard-coded se computan en `nadir.core.scoring` a partir de datos físicos del catálogo:

```python
class DerivedTargetMetrics(BaseModel):
    surface_brightness_mag_arcsec2: float | None
    moonlight_sensitivity: float  # [0.1, 1.0]
    recommended_min_aperture_mm: float
    best_for_modes: frozenset[ObservingMode]
    model_config = ConfigDict(frozen=True)

def derive_metrics(target: DeepSkyTarget) -> DerivedTargetMetrics: ...
```

**Surface brightness:** `μ = mag_v + 2.5 · log10(π · a'' · b'')` donde `a''`, `b''` son los semiejes en arcsec. Si `mag_v` o `major_arcmin` son `None` (OpenNGC tiene huecos), retorna `None`.

**moonlight_sensitivity:** función lineal de `μ` normalizada al rango [0.1, 1.0]. Objetos de baja brillo superficial (μ alto) son más sensibles a la contaminación lunar.

**recommended_min_aperture_mm:** combina la apertura mínima por magnitud puntual (fórmula de límite visual) con un término extra para objetos extendidos de bajo brillo superficial (μ > 22.5). Cota mínima 60 mm.

**best_for_modes:** basado en tamaño angular y magnitud. Objetos con `major_arcmin > 0.3` son candidatos para imaging; objetos con `mag_v < 8.5` o `μ < 22.0` también para visual.

**sky_brightness_increment_from_moon (en `core.scoring.moon`):** aproximación inspirada en Krisciunas & Schaefer (1991) sin reproducir la fórmula literal. Captura la dinámica correcta (decae con separación angular, crece con fase e altitud lunar) en ~10 líneas, suficiente para ranking nocturno. Si en el futuro se necesita precisión investigadora, la sustitución es local.

Cada `RankedTarget` retornado por `rank_targets` incluye `derived_metrics` en su payload, haciendo la explicabilidad parte del contrato, no un añadido opcional.

## Por qué no otras opciones

### D1 — Descartado: descarga al primer uso a `~/.nadir/cache/`

Parecería más limpio no inflar el wheel. **Pero rompe cuatro restricciones del sistema:**

1. **Viola offline-first.** La primera llamada a `frame("M 31", ...)` fallaría en redes corporativas con proxy, Wi-Fi caprichoso o entornos air-gapped.
2. **Coste en tests.** Requiere mockear descargas o mantener fixtures de red; presupuesto de tiempo del suite del test crece sin beneficio real.
3. **Complejidad operativa.** Retry, checksum de integridad, gestión de versiones de cache, limpieza eventual — toda esa superficie es deuda sin contraparte.
4. **El peso es irrelevante.** astropy ya pesa ~80 MB instalado. Un delta de ~2 MB no es un argumento de peso frente a los cuatro puntos anteriores.

### D5 — Descartado: mantener curaduría hand-tuned por objeto

Funciona para 17 objetos, no para 14k. Implica que cada nuevo objeto en el catálogo necesita revisión manual de tres campos. Las fórmulas estándar de astrofísica reproducen el juicio experto de forma auditada y escalable.

### D5 — Descartado: fórmula literal de Krisciunas & Schaefer 1991

La fórmula completa requiere tablas de atenuación atmosférica dependientes de longitud de onda y es significativamente más compleja de implementar, testear y mantener. La aproximación de ~10 líneas captura el comportamiento correcto para ranking nocturno (no para investigación fotométrica). Si algún día se necesita precisión científica, la sustitución es local al módulo `moon.py`.

## Consecuencias

**Se hace más fácil:**

- añadir cualquier objeto del catálogo OpenNGC sin tocar código de scoring;
- testear el planner de forma determinista con el fixture mini de ~30 entradas;
- auditar por qué un target recibió una puntuación concreta (los `derived_metrics` son parte del output);
- mantener CI totalmente offline;
- contribuir correcciones a datos astronómicos enviando un PR a OpenNGC upstream, no a Nadir.

**Se hace más difícil:**

- actualizar la versión de OpenNGC requiere un nuevo release de Nadir (mitigado por `$NADIR_DATA_HOME` override);
- usuarios que quieran overridear métricas individuales para un objeto específico no tienen salida fácil (aceptable en pre-1.0; si hay demanda real, se añade un override en `~/.nadir/scoring_overrides.toml`).

**Breaking changes:**

- `nadir.planner.catalog.CatalogTarget` desaparece; sustituida por `DeepSkyTarget`.
- `nadir.planner.catalog._CATALOG` (17 entradas hand-tuned) desaparece.
- `RankedTarget` gana el campo `derived_metrics` (adición no-breaking para código que no lo inspecciona; breaking para código que serializa la estructura completa).
- `SessionPreferences.target_classes` amplía sus valores válidos de 6 (`TargetClass`) a 11 (`DSOSubtype`). Hosts que pasaban `"dark_nebula"` antes fallaban validación; ahora es válido.

## Referencias

- [ADR-0001 — Contrato de la capa feeds](./0001-feeds-layer-contract.md)
- [ADR-0002 — Abstracción `Target` y frontera de astropy](./0002-target-abstraction-and-ephemeris-boundary.md)
- [ADR-0003 — Nadir como servidor MCP de capacidades](./0003-nadir-mcp-capability-server.md)
- [Sprint 3 design spec](https://github.com/Vasallo94/nadir-astro/blob/v0.0.1/docs/superpowers/specs/2026-05-02-sprint-3-dso-design.md) — secciones D1, D5, Sección 1 (capa de datos), Sección 3 (scoring derivado)
- [OpenNGC upstream](https://github.com/mattiaverga/OpenNGC) (CC-BY-SA-4.0, Mattia Verga)
- Krisciunas, K., & Schaefer, B. E. (1991). *A model of the brightness of moonlight.* PASP, 103, 1033.
- Kasten, F., & Young, A. T. (1989). *Revised optical air mass tables and approximation formula.* Applied Optics, 28(22), 4735–4738.
