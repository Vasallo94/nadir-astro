# ADR-0001: Contrato de la capa `feeds/` y modelo de datos solar

**Status:** Accepted
**Date:** 2026-04-24
**Deciders:** Enrique Vasallo (single maintainer — Sprint 0/1)

---

## Decisión

La capa `feeds/` de Nadir usa **`httpx.AsyncClient` + caché TTL in-memory + contratos Pydantic definidos en `core/`**, con fixtures JSON checkeados en el repo y tests servidos por `pytest-httpx`. Sin caché en disco. Sin retries implícitos. Errores tipados propios que nunca dejan escapar excepciones HTTP crudas.

Reglas del contrato:

1. **Capa nueva `src/nadir/feeds/`**, separada de `core/`. Única responsabilidad: traer datos externos y devolverlos tipados.
2. **Los schemas Pydantic viven en `core/<dominio>/schemas.py`**, no en `feeds/`. Ejemplo: `core/solar/schemas.py` define `SolarStatus`, `ActiveRegion`, `XrayFlux`, `KpIndex`. El feed los importa; no los define.
3. **Los feeds son `async`**. Cada uno expone `async def fetch_*(...) -> <PydanticModel>`.
4. **Protocolo común `Feed[T]`** en `feeds/base.py` como guía, no herencia obligatoria. Los feeds son funciones; clases solo si el estado lo justifica.
5. **Caché TTL in-memory** en `feeds/cache.py`, opt-in por feed. Nada en disco en Sprint 1.
6. **Fixtures en `tests/fixtures/feeds/<feed>/`**, capturados con `scripts/refresh_fixtures.py`. Tests sirven con `pytest-httpx`; nunca tocan red.
7. **Errores contratados** en `feeds/errors.py`: `FeedUnavailableError`, `FeedParseError`, `FeedRateLimitedError`. Ninguna `httpx.HTTPError` cruda sube a `mcp/` o `cli/`.
8. **Sin retries automáticos en el feed**. La política de retry la decide el llamante (agent / CLI). Mantiene feeds testables y predecibles.

## Contexto

Sprint 0 cerró con `core/` puro y expuesto por MCP y CLI. Sprint 1 introduce el primer feed externo (NOAA SWPC) para `nadir sun` y la tool MCP `sun_now()`. Esta es la primera vez que Nadir toca la red, y la forma que le demos aquí se va a replicar en cada feed futuro (SDO, Meteoblue, astroplan wrappers, NINA/ASCOM remoto).

Fuerzas sobre la mesa:

1. **`core/` debe permanecer puro** (regla de `AGENTS.md`). Tests de `core/` terminan en 0.02 s sin red. No se negocia.
2. **Tests deterministas.** NOAA SWPC puede caerse, cambiar formato o rate-limitar. CI no puede depender de que SWPC esté vivo.
3. **Deadline del eclipse (12 agosto 2026).** No hay presupuesto para sobreingeniería.
4. **Proyecto OSS con objetivo de visibilidad.** El código tiene que ser didáctico: un colaborador externo debería añadir un feed en menos de un día siguiendo el patrón.
5. **Agente futuro (Sprint 3) necesita fan-out.** El `session_planner` va a consultar sol + meteo + efemérides en paralelo. Bloqueante = latencia acumulada.
6. **Paridad con Solvay.** Solvay es async; mantener el mismo patrón reduce fricción cognitiva al cambiar de repo.
7. **Formato NOAA SWPC estable pero no versionado.** Los endpoints JSON existen desde hace años pero sin contrato de retrocompatibilidad. Necesitamos fixtures propios como red de seguridad.

## Por qué no otras opciones

### Descartado: sync + sin caché + raw dicts

Es la vía más rápida — una tarde de trabajo y funciona. **Falla en dos frentes**: (a) dicts sin tipar se convierten en deuda a los dos feeds, porque cada consumidor tiene que conocer la forma de cada dict a mano; (b) llamadas síncronas bloquean al agente de Sprint 3 cuando quiera fan-out sobre varios feeds. El coste de migrar después (cambiar firmas, pasar a `async`, añadir Pydantic) es mayor que el coste de nacer bien.

### Descartado: async + caché en disco + Pydantic

Arquitectura "de verdad", con `~/.cache/nadir/feeds/` persistente entre procesos. **Resuelve un problema que hoy no tenemos**: apagón de NOAA durante una sesión, modo offline para demos. Además, caché en disco trae invalidación, migraciones de formato cuando el schema cambia, permisos en multiusuario y limpieza periódica — complejidad real. El MCP server (proceso largo) y el agente (proceso largo) ya amortizan la caché in-memory. El CLI (proceso corto, uso humano) no necesita amortizar nada. Si un feed concreto justifica disco más adelante, se añade un decorador `@disk_cached` junto al actual sin tocar consumidores. **Lo dejamos para cuando duela.**

## Consecuencias

**Se hace más fácil:**

- Añadir un feed nuevo: copiar `noaa_swpc.py`, cambiar URL, definir schema en `core/`, grabar fixture, escribir test. Patrón reproducible.
- Testear el agente: cada feed es mockeable inyectando un `httpx.AsyncClient` fake.
- Migrar a caché en disco en el futuro: un decorador más, firmas públicas intactas.

**Se hace más difícil:**

- El primer feed cuesta más que con la alternativa trivial. Hay que escribir `feeds/base.py`, `feeds/cache.py`, `feeds/errors.py` antes de la primera línea de NOAA. Son ~150 líneas de infraestructura amortizadas sobre todos los feeds futuros.
- Debug de async pide disciplina: timeouts explícitos (`timeout=10.0` por defecto) y log start/end en cada feed.

**Se revisa este ADR cuando:**

- Un feed tarde > 5 s en fresco y la caché in-memory no baste → ADR-00XX para caché en disco.
- Aparezca un feed con autenticación (SDO hires, NINA remoto) → ADR-00XX para credenciales.
- Queramos streaming (eventos meteorológicos push) → ADR-00XX para feeds push.

## Forma canónica de un feed

```python
# src/nadir/feeds/noaa_swpc.py
from __future__ import annotations

import httpx

from nadir.core.solar.schemas import SolarStatus
from nadir.feeds.cache import ttl_cached
from nadir.feeds.errors import FeedParseError, FeedUnavailableError

_BASE_URL = "https://services.swpc.noaa.gov"


@ttl_cached(seconds=300)
async def fetch_solar_status(
    *, client: httpx.AsyncClient | None = None,
) -> SolarStatus:
    """Snapshot de actividad solar (regiones activas, flujo X, Kp)."""
    owned = client is None
    c = client or httpx.AsyncClient(base_url=_BASE_URL, timeout=10.0)
    try:
        ...  # GETs en paralelo, parse -> SolarStatus
    except httpx.HTTPError as exc:
        raise FeedUnavailableError("NOAA SWPC unreachable") from exc
    finally:
        if owned:
            await c.aclose()
```

Consumido en tests así:

```python
async def test_fetch_solar_status(httpx_mock):
    httpx_mock.add_response(
        url="https://services.swpc.noaa.gov/json/solar_regions.json",
        json=_load_fixture("noaa_swpc/solar_regions_2026-04-23.json"),
    )
    status = await fetch_solar_status()
    assert status.active_regions[0].number == 14042
```

## Action items

- [x] Crear `src/nadir/feeds/__init__.py`, `base.py`, `cache.py`, `errors.py`.
- [x] Crear `src/nadir/core/solar/__init__.py` y `core/solar/schemas.py` con `SolarStatus`, `ActiveRegion`, `XrayFlux`, `KpIndex`. (Also added `core/solar/flares.py` with pure `classify_flux`.)
- [x] Implementar `feeds/noaa_swpc.py` con `fetch_solar_status()`.
- [x] Grabar fixtures reales en `tests/fixtures/feeds/noaa_swpc/` (`solar_regions_2026-04-24.json`, `goes_xrays_2026-04-24.json`, `planetary_k_index_2026-04-24.json`).
- [x] Añadir `scripts/refresh_fixtures.py` que regenera los fixtures contra la API real.
- [x] ~~Añadir `pytest-httpx` a `[dev]` en `pyproject.toml`.~~ Already present in Sprint 0.
- [x] Tests `tests/feeds/test_noaa_swpc.py`: happy path, parse error, network error, cache hit/miss.
- [x] Añadir comando CLI `nadir sun` y tool MCP `sun_now`.
- [x] Actualizar `CLAUDE.md`: Sprint 1 DONE, este ADR linkado desde ahí.

## Referencias

- [Vision doc 2026-04-24](../design/2026-04-24-nadir-vision.md)
- [AGENTS.md](../../AGENTS.md) — sección "Architecture principles"
- Repo hermano Solvay — patrón async + sub-agentes
- NOAA SWPC JSON: `/json/solar_regions.json`, `/json/goes/primary/xrays-6-hour.json`, `/json/planetary_k_index_1m.json`
