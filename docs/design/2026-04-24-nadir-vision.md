# Nadir — Documento de visión

**Fecha:** 2026-04-24
**Autor:** Enrique Vasallo
**Estado:** Draft — Sprint 0 en curso

---

## Resumen ejecutivo

Nadir es un asistente de astrofotografía por capas: biblioteca Python pura, servidor MCP, CLI, y — en el futuro — un agente deepagents con notebook virtual. Objetivo inmediato: estar listo para el **eclipse solar total del 12 de agosto de 2026** con herramientas sólidas de planificación solar. Objetivo a medio plazo: abrir la puerta a control remoto de observatorios (NINA, ASCOM Alpaca) cuando el hardware llegue.

OSS bajo MIT. Visibilidad antes que monetización. Build in public.

## Por qué Nadir

> *Nadir es el punto de anclaje desde donde contemplamos el cosmos — y ahora además te ayuda a hacerlo más sencillo.*

El nombre captura dos ideas que me importan: el punto fijo desde el que se mira (el observador, el suelo bajo los pies, la casa del pueblo donde algún día habrá un observatorio) y la humildad de mirar hacia arriba. Poéticamente es el opuesto del cenit: no es hacia donde miras, es desde donde miras.

## Problema

Hoy, planificar una sesión de astrofotografía exige saltar entre:

- Calculadoras online de sampling y FOV (Astronomy Tools, AstronomyGear, etc.)
- Stellarium / Telescopius para efemérides y encuadre
- NOAA SWPC para actividad solar (flares, Kp, regiones activas)
- Clear Outside / Meteoblue astro para meteo y seeing
- PixInsight / Siril / AutoStakkert para procesar

Cada herramienta sabe una parte. Ninguna compone la decisión completa: *"¿esta noche merece la pena? ¿con qué barlow? ¿qué objeto tiene mejor altura? ¿cómo queda encuadrado?"*

## Arquitectura por capas

```
┌─────────────────────────────────────────────────────┐
│  agent/    deepagents orchestrator (opt-in)         │
│            Sub-agentes: solar, planner, framer,     │
│            processor, vault_scribe                  │
├─────────────────────────────────────────────────────┤
│  cli/      Typer: nadir sampling, nadir fov, ...    │
├─────────────────────────────────────────────────────┤
│  mcp/      FastMCP server: expone tools a Claude    │
│            Desktop, Cowork, cualquier cliente MCP   │
├─────────────────────────────────────────────────────┤
│  feeds/    I/O: NOAA SWPC, SDO, ephemerides         │
├─────────────────────────────────────────────────────┤
│  core/     Puro, sin I/O, sin red, determinista     │
│            imaging, sampling, schemas Pydantic      │
└─────────────────────────────────────────────────────┘
```

**Principio clave:** `core/` es invariante. Todo lo demás se monta encima. Un test de `core/` nunca necesita mockear red, disco, ni reloj.

## Sprint 0 — lo que hay hoy

- [x] `core.imaging.compute_image_scale(focal_mm, pixel_um) -> arcsec/px`
- [x] `core.imaging.compute_fov(focal_mm, sensor_w, sensor_h) -> (deg, deg)`
- [x] `core.imaging.check_sampling(scale, seeing) -> SamplingResult`
- [x] `core.schemas`: Location, Equipment, Target, Session
- [x] MCP server: `image_scale`, `field_of_view`, `sampling_check`
- [x] CLI: `nadir sampling`, `nadir fov`
- [x] Tests con el setup real (HelioStar 100Ha + ASI432MM + 5x Barlow)

**Decisión de calibración:** validado con mi setup. 800 mm + 9 µm → 2.32"/px (nativo, infrautiliza el seeing típico de Madrid). 4000 mm + 9 µm → 0.46"/px (con 5x Barlow, bien muestreado para seeing de ~0.9", útil en regiones activas con etalón).

## Sprint 1 — actividad solar

Objetivo: `nadir sun` y MCP tool `sun_now()`.

- Fuentes: NOAA SWPC (regiones activas, rayos X GOES, Kp), SDO HMI/AIA para imagen de contexto.
- Modelo: `core.solar.schemas.SolarStatus` con flares recientes, regiones activas numeradas, Kp actual, ventana de oportunidad.
- Criterios de "sesión recomendada": flujo X ≥ B-class, región activa visible, Kp no relevante para solar (sí para nocturna).

## Sprint 2 — planificación de encuadre

- `core.ephemeris`: wrappers sobre astropy/astroplan para altitud, airmass, hora solar.
- `core.framing`: dado `Target` + `Equipment` + `Location` + tiempo → FOV dibujado sobre el objeto.
- Tool MCP: `frame(target, equipment, when)` devuelve descripción + SVG opcional.

## Sprint 3 — agente deepagents

Sigue el patrón de **Solvay** (repo hermano):

- Orchestrator + sub-agentes con responsabilidades claras.
- Virtual lab notebook como memoria compartida.
- Sub-agentes previstos:
  - `solar_scout`: consulta `sun_now`, interpreta.
  - `session_planner`: compone target + equipment + weather + site.
  - `framer`: decide barlow/reducer y encuadre.
  - `post_processor`: recomienda workflow (AutoStakkert → ImPPG → Photoshop).
  - `vault_scribe`: escribe notas en Obsidian vía mi MCP propio.

## Sprint 4+ — control remoto (horizonte)

Cuando haya hardware:
- Integración con NINA Advanced API para secuencias.
- ASCOM Alpaca para mount/focuser/filter wheel.
- `remote_observatory` como sub-agente que traduce plan de sesión → secuencia NINA.

No estoy construyendo esto todavía. Pero la arquitectura lo admite sin reescribir core.

## Calidad

- `ruff` para lint y formato.
- `mypy --strict` sobre `src/` y `tests/`.
- `pytest` con cobertura mínima del 85% en `core/`.
- `pre-commit` local antes de cada push.
- CI con GitHub Actions (pendiente en Sprint 0.5).

## Qué no es Nadir

- No es un sustituto de PixInsight / Siril — orquesta, no procesa píxeles.
- No es Stellarium — usa efemérides, no renderiza cielo.
- No es una app móvil — es una librería + servidor + CLI + agente.
- No es solo solar, pero arranca solar por el eclipse.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|--------|------------|
| APIs NOAA cambian formato | Contrato Pydantic estricto + tests contra fixtures grabados |
| `deepagents` evoluciona rápido | Mantener agente en capa opcional; core no depende de él |
| Naming collision "Nadir" en PyPI | Empaquetado como `nadir-astro`; CLI sigue siendo `nadir` |
| No hay tiempo antes del eclipse | Sprint 0 + 1 + 2 bastan para planificación solar; agente puede esperar |

## Referencias

- Repo hermano: [Solvay](https://github.com/enriquevasallo/Solvay)
- deepagents: https://docs.langchain.com/oss/python/deepagents/overview
- FastMCP: https://github.com/jlowin/fastmcp
- HelioStar 100Ha: Sky-Watcher, 760–800 mm FL, etalón < 0.5 Å
