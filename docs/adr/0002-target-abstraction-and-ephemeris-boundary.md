# ADR-0002: Abstracción `Target`, frontera de astropy y contratos de superficie del Sprint 2

**Status:** Accepted
**Date:** 2026-04-25
**Deciders:** Enrique Vasallo (single maintainer — Sprint 2)

---

## Decisión

Sprint 2 introduce **planificación de encuadre** y queda anclado en cinco decisiones arquitectónicas:

1. **Abstracción `Target` generalizada desde día uno** — schema `TargetPosition` y función `compute_target_position(target, location, when)` cubren Sun, Moon, planetas y DSOs por contrato. Sprint 2 v0 implementa solo `target.type == "solar"`; los demás tipos lanzan `NotImplementedError` con mensaje accionable apuntando a Sprint 2.5+/3.

2. **`core/ephemeris` puro, IERS auto-download deshabilitado** — astropy se configura al importar el módulo con `iers.conf.auto_download = False`. La precisión IERS-B bundled (< 1 arcsec) es más que suficiente para framing fotográfico. Si una fecha cae fuera de la cobertura IERS-B, falla con error legible y un escape hatch documentado (`nadir refresh-ephemeris`).

3. **MCP expone tools atómicas, no monolíticas** — `resolve_place(query)` y `frame(target, location, equipment, when)` son tools independientes. El LLM/agente las compone. El CLI sigue ergonómico (`nadir frame --place "Mahón"` hace el 2-step internamente).

4. **`feeds/places.py` es un composer atómico** que combina `feeds/nominatim.geocode()` (nombre → lat/lon) y `feeds/open_meteo.get_elevation()` (lat/lon → metros) en un único `Location` completo. Los sub-feeds permanecen aislados y reutilizables; el composer es su propia entidad cacheada.

5. **SVG hand-rolled, no matplotlib** — `core/framing/svg.py` genera strings SVG con f-strings y aritmética escalar pura. Sin dependencias nuevas. Determinismo byte-a-byte habilita snapshot tests.

Decisiones de cálculo concretas que respetan el principio de "real physics":

- **Airmass por Kasten-Young**, no `altaz.secz` de astropy — la fórmula estándar (`1/(sin h + 0.50572·(h+6.07995)^-1.6364)`) es honesta a baja altitud (errores <1% bajo 30° donde `secz` diverge).
- **Diámetro angular** del Sol como `31.989' / distance_au`, derivado de la distancia que astropy calcula. Constante documentada en módulo.
- **Por debajo del horizonte**: `altitude_deg` puede ser negativa, `airmass = None` (más honesto que `inf`).

## Contexto

Sprint 1 cerró con `nadir.feeds.noaa_swpc` integrando actividad solar. Sprint 2 introduce el primer cálculo astronómico real (posición de objetos celestes desde un sitio dado en un instante dado) y la primera salida visual (SVG). Es también el primer sprint donde el alcance arquitectónico se decide sin que un ADR previo lo dicte línea por línea — toca decidir.

Fuerzas sobre la mesa:

1. **Deadline del eclipse (12 agosto 2026).** Sprint 2 tiene que aterrizar con framing solar funcional. Lo demás puede esperar.

2. **Diseño "para cualquier usuario", no para Enrique.** El proyecto apunta a despliegue en marketplace de MCPs comunitarios; defaults hardcoded del setup del autor son anti-patrón.

3. **Real physics, no LLM-generation.** Toda salida cuantitativa o visual proviene de cálculo determinista (astropy + matemática pura). El LLM consume el resultado, no lo produce.

4. **API pública estable desde día uno.** Si Sprint 2 ships `compute_sun_position` y Sprint 2.5 lo renombra a `compute_target_position`, los consumidores (incluido el agente futuro de Sprint 3) rompen. La abstracción tiene que existir desde la primera línea publicada.

5. **First-call UX en marketplace.** Un usuario que añade `nadir-astro` a su Claude Desktop no quiere descargas silenciosas de IERS-A en background, ni stack traces de `astropy.utils.data` filtrándose al cliente MCP.

6. **Reutilización del patrón Sprint 1.** `feeds/` async, `@ttl_cached`, errores tipados, fixtures checkeados — todo eso aplica tal cual. Sprint 2 no reabre el contrato de `feeds/`; lo reusa.

7. **Trazabilidad para agentes.** Tools atómicas hacen el log del agente legible (`geocoded "Mahón" → 39.89, 4.27` aparece como paso explícito en el thinking). Tools monolíticas entierran subpaso.

## Por qué no otras opciones

### Descartado: Sun-only sin abstracción `Target`

Implementar `compute_sun_position(location, when) -> SunPosition` sin pensar en futuros casos. **Falla en dos frentes**: (a) los consumidores (CLI, MCP, agente Sprint 3) se acoplan a "Sol implícito" — cuando llegue `compute_moon_position` los consumidores tienen que multiplicar; (b) la API pública del MCP marketplace queda **frágil**: usuarios externos que se enganchen ven un contrato que va a cambiar. Refactorizar después significa romper consumidores. **Trabajo desperdiciado para ganar dos semanas.**

### Descartado: implementación completa de Moon + planetas + DSOs en Sprint 2

Generalización con cobertura total — Sun, Moon, 8 planetas, DSOs nombradas. **Dispara el alcance**: requiere catálogo DSO local (~5000 objetos, decisión sobre Saguaro vs Best of NGC vs IAU), resolución de nombres con fallback opcional a Sesame, schema `Target` extendido con `angular_size_w/h`, SVG renderer con casos para puntuales (estrellas) vs extensos (galaxias) vs disco (planetas). **Riesgo real de no llegar al eclipse.** La opción C (abstracción ya, implementación incremental) captura el valor de la generalización sin pagar el coste de cubrir todo.

### Descartado: astropy con IERS auto-download habilitado

Es el default de astropy y "funciona". **Pero**: (a) primera llamada tras instalar nadir-astro stallea ~5-30s mientras astropy baja IERS-A en background — desastroso first-impression en un MCP de marketplace; (b) usuarios detrás de proxies corporativos donde Anthropic está allowlisted pero `astropy.org` no, ven errores opacos; (c) tests deterministas requieren mockear `astropy.utils.data`, complicación innecesaria. La precisión que IERS-A aporta (microsegundos de UT1-UTC) es físicamente irrelevante para framing fotográfico — el seeing real es 1-2 arcsec, mil veces mayor que el error que IERS-B introduce.

### Descartado: `frame(place_string, equipment, when)` monolítica

Una sola tool MCP que acepta nombre de sitio y hace todo. **Pierde trazabilidad** (el geocoding queda enterrado), **frustra debugging** (si el LLM pasa "Mahón, México" en vez de "Mahón, España", el usuario ve el resultado equivocado sin pista de qué pasó), y **acopla** dos operaciones independientes que deberían poderse usar por separado (un agente futuro puede querer geocoding sin framing). El patrón Z (atomic en MCP, ergonomic en CLI) es estándar en arquitecturas de tools para LLMs.

### Descartado: matplotlib para renderizar el SVG/PNG

Dependencia gigante (~50 MB con numpy, pillow, fontTools, kiwisolver) para un dibujo que es tres formas geométricas y texto. **Coste no justificado**. Strings SVG son **determinísticos byte-a-byte** (snapshot tests triviales), **renderizables en cualquier cliente MCP o navegador** sin librerías extra, y **legibles** (un humano puede leer el SVG y ver `<circle cx="300" cy="300" r="180" fill="#ffb000"/>` y saber qué es). Si más adelante hace falta PNG (para otros clientes), una conversión SVG→PNG es trivial con `cairosvg` o herramienta externa, opt-in.

### Descartado: `airmass = altaz.secz` (secante de zenith)

Lo que astropy expone directamente. **Diverge significativamente bajo 30° de altitud** — donde justo el agente puede preguntar (amanecer, atardecer, observación a baja altura). Kasten-Young es la fórmula estándar moderna en astronomía y ocupa 3 líneas. Coste cero, honestidad ganada.

## Consecuencias

**Se hace más fácil:**

- **Extender a Moon y planetas en Sprint 2.5**: añadir ramas al switch de `compute_target_position` y al switch de `render_svg`. Cero cambios de schema o signature. `astropy.coordinates.get_body` está bundled (DE440 builtin offline).
- **Tests deterministas**: `core/ephemeris` no toca red en runtime; tests usan `pytest-httpx` solo para feeds. Snapshot tests para SVG son triviales (string vs string).
- **Despliegue en marketplace**: `uvx nadir-astro` o `pip install nadir-astro` produce un MCP que funciona desde la primera llamada, sin downloads silenciosas.
- **Agente Sprint 3**: las tools atómicas se componen sin fricción. `resolve_place` por sí sola es útil para razonamiento de viajes; `frame` puede llamarse con location pre-resuelta cacheada.

**Se hace más difícil:**

- **Mantenimiento del switch sobre `target.type`**: cada nuevo tipo añade rama en 2-3 lugares (`compute_target_position`, `render_svg`, posiblemente `compose_frame`). Vigilancia: si la rama crece más allá de un dispatch trivial, refactorizar a registry / strategy pattern.
- **Catálogo DSO**: cuando llegue Sprint 3, hay que decidir entre catálogo bundled (offline-first, requiere mantenimiento) y `feeds/sesame.py` (online-pull, depende de servicio externo). Esto se difiere a un ADR-0003.
- **Verbosidad del CLI**: `nadir frame` tiene ~10 flags. Aceptable para v0; presets (`~/.nadir/equipment.toml`) son Sprint 2.5.

**Se revisa este ADR cuando:**

- Aparezca el primer DSO (Sprint 3) — necesitará ADR-0003 para catálogo y resolución de nombres.
- Un caso de uso real requiera precisión IERS-A (eventos finos del eclipse, ocultaciones planetarias) — ADR-00XX para refresh-ephemeris automatizado.
- Un cliente MCP del marketplace no soporte SVG nativamente — evaluar render PNG opcional.

## Forma canónica de un cálculo de posición

```python
# core/ephemeris/positions.py

def compute_target_position(
    target: Target, location: Location, when: datetime
) -> TargetPosition:
    """Dispatcher por tipo de target. Sprint 2 v0 sólo solar."""
    if target.type == "solar":
        return _compute_solar_position(location, when)
    raise NotImplementedError(
        f"target.type={target.type!r} arrives in Sprint 2.5+ (lunar/planetary) "
        f"or Sprint 3+ (deep_sky); only 'solar' is supported in Sprint 2 v0"
    )


def _compute_solar_position(
    location: Location, when: datetime
) -> TargetPosition:
    earth_loc = EarthLocation(
        lat=location.latitude * u.deg,
        lon=location.longitude * u.deg,
        height=location.elevation_m * u.m,
    )
    t = Time(when)
    sun_icrs = get_sun(t)
    altaz = sun_icrs.transform_to(AltAz(obstime=t, location=earth_loc))

    altitude_deg = float(altaz.alt.deg)
    azimuth_deg = float(altaz.az.deg) % 360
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
```

## Action items

- [x] Spec detallada del Sprint 2 (retirada del árbol, enlazada abajo).
- [x] `core/ephemeris/{schemas,positions}.py` con `TargetPosition` y dispatcher.
- [x] `core/framing/{schemas,compose,svg}.py` con `FrameDescription`, `compose_frame`, `render_svg` (dispatcher por target.type).
- [x] `core/targets/catalog.py` con `resolve_target` v0 (solo solar).
- [x] `feeds/nominatim.py` con `geocode(query) -> Location`.
- [x] `feeds/open_meteo.py` con `get_elevation(lat, lon) -> float`.
- [x] `feeds/places.py` con `resolve_place(query) -> Location` (composer).
- [x] CLI: `nadir frame` y `nadir resolve` en `cli/app.py`.
- [x] MCP: tools `frame` y `resolve_place` en `mcp/server.py`.
- [x] `scripts/refresh_fixtures.py` extendido con Nominatim + Open-Meteo.
- [x] Tests por módulo y snapshot tests del SVG (161 tests passing al cerrar Sprint 2).
- [x] Actualizar `CLAUDE.md` con Sprint 2 DONE y enlazar este ADR.

## Referencias

- [Vision doc 2026-04-24](../design/2026-04-24-nadir-vision.md)
- [ADR-0001 — Contrato de la capa feeds y modelo de datos solar](./0001-feeds-layer-contract.md)
- [Spec Sprint 2 — Framing y ephemeris](https://github.com/Vasallo94/nadir-astro/blob/v0.0.1/docs/superpowers/specs/2026-04-25-sprint-2-framing-design.md)
- [AGENTS.md](../../AGENTS.md) — sección "Architecture principles"
- Astropy IERS configuration: https://docs.astropy.org/en/stable/utils/iers.html
- Astropy solar system ephemerides: https://docs.astropy.org/en/stable/coordinates/solarsystem.html
- Nominatim Usage Policy: https://operations.osmfoundation.org/policies/nominatim/
- Open-Meteo Elevation API: https://open-meteo.com/en/docs/elevation-api
- Kasten F. & Young A. T. (1989), "Revised optical air mass tables and approximation formula", Applied Optics 28, 4735.
