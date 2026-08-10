# Nadir

> *Nadir es el punto de anclaje desde donde contemplamos el cosmos — y ahora además te ayuda a hacerlo más sencillo.*

**Nadir** es un servidor MCP de astronomía para Claude (y cualquier otro host MCP).
Planifica sesiones de observación, calcula encuadres de telescopio + cámara,
clasifica targets por noche y sitio, vigila la actividad solar, y mantiene un
perfil persistente con tus sitios y equipos para que el asistente no te pregunte
los datos cada vez.

> **Estado**: servidor MCP funcional con planificación de eclipse y paquete
> Agent Plugin local; `mypy --strict` + `ruff` limpios. Pre-1.0.

## Qué hace hoy

- **Resolución de sitios y targets**: geocodifica un nombre de pueblo + altitud,
  resuelve cualquier objeto del catálogo OpenNGC (~14k DSOs), aliases folk
  (Leo Triplet, Pleyades), o targets solares.
- **Encuadre (framing)**: dada una combinación telescopio + cámara, devuelve
  FOV, escala arcsec/px, verdict de sampling vs seeing, y un SVG con el
  objeto dentro del sensor.
- **Planificación de noche**: dado un sitio + ventana horaria + tu setup,
  produce un overview (oscuridad astronómica, luna, meteo), ranking de
  targets viables, y un plan de sesión con slots ordenados.
- **Observabilidad detallada**: curva de altitud cada 5 min, hora de culminación,
  separación lunar, rating de la noche para ese target específico.
- **Solar**: snapshot en vivo de NOAA SWPC (manchas activas, fulguraciones,
  índice Kp).
- **Perfil de usuario**: guarda tus sitios, telescopios, cámaras, filtros,
  oculares y setups en `~/Library/Application Support/nadir/` (macOS) /
  `~/.config/nadir/` (Linux) / `%APPDATA%\nadir\` (Windows). Defaults
  separados por modo (imaging vs visual). El agente lee el perfil al inicio
  y resuelve referencias por nombre natural.
- **Filtros y adquisición** (Sprint 5): los filtros son entidades de perfil,
  el ranking entiende compatibilidad target/filtro, y los planes de sesión
  incluyen exposición, frames, dithering, filtro, autofocus y avisos prácticos.

## Instalación

Necesitas Python 3.12+ y [`uv`](https://github.com/astral-sh/uv).

```bash
git clone https://github.com/Vasallo94/nadir-astro.git
cd nadir-astro
uv sync --extra dev
```

Verifica que arranca:

```bash
uv run nadir --help
uv run nadir-mcp                 # arranca el servidor MCP en stdio
```

## Agent Plugin local

El repositorio es también un paquete [Agent Plugins 1.0](https://agent-plugins.org/):
combina el servidor MCP con tres workflows portables.

- `plan-observing-session`: planificación visual o imaging, adquisición y framing.
- `plan-solar-eclipse`: comparación de sitios, horizonte, framing y checklist.
- `manage-observing-profile`: onboarding y mantenimiento seguro del perfil.

Incluye dos manifestaciones del mismo paquete:

- `plugin.json` + `mcp.json`: estándar Agent Plugins 1.0 portable.
- `.codex-plugin/plugin.json` + `.mcp.json`: integración local de OpenAI/ChatGPT/Codex.

El marketplace local está en `.agents/plugins/marketplace.json`. Abre este
repositorio en ChatGPT Desktop Work mode, reinicia la aplicación y, en Plugins
Directory, selecciona **Nadir Local** e instala **Nadir Astronomy**. Las versiones
recientes de Codex también pueden registrar marketplaces por CLI; el binario
instalado debe exponer `codex plugin marketplace` antes de usar ese flujo.

El servidor incluido usa `uv` y guarda el perfil en el directorio de
configuración local de Nadir. Las herramientas de geocoding, elevación, meteo y
actividad solar consultan Nominatim, Open-Meteo o NOAA únicamente cuando se
invocan.

Esta primera versión es local y usa MCP por stdio. Publicarlo en el directorio
universal requerirá un endpoint Streamable HTTP con autenticación y persistencia
por usuario; no se incluye todavía.

## Integración con Claude Desktop

Añade Nadir a tu `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "nadir": {
      "command": "uv",
      "args": ["run", "--directory", "/ruta/absoluta/a/nadir-astro", "nadir-mcp"]
    }
  }
}
```

Reinicia Claude Desktop. El primer turno, el asistente detectará que tu perfil
está vacío y te ofrecerá registrar tu sitio + setup principal. Aceptar es
opcional — también puedes ir guardándolos según los menciones en conversación
(*"esta noche desde Teruel con el Newton 200"* → "¿guardo Teruel y el
Newton como favoritos?").

## Uso rápido — CLI

```bash
# Cálculo de sampling
uv run nadir sampling --focal 1000 --pixel 3.76 --seeing 2.0
# → Scale: 0.776 arcsec/px ; Nyquist: 1.55" ; Verdict: well-sampled

# Campo de visión
uv run nadir fov --focal 1000 --width 11.31 --height 11.31
# → FOV: 0.648° x 0.648°

# Encuadre de M 31 desde Teruel
uv run nadir frame --target "M 31" --place "Teruel" \
                   --when 2026-10-15T22:00:00Z --focal 1000 --aperture 200 \
                   --pixel 3.76 --sensor-width 11.31 --sensor-height 11.31

# Snapshot solar en vivo
uv run nadir sun

# Eclipse del 12 de agosto de 2026 desde coordenadas
uv run nadir eclipse --date 2026-08-12 --lat 42.546 --lon -6.591 \
                     --elevation 540 --tz Europe/Madrid

# Comparar sitios guardados
uv run nadir eclipse --date 2026-08-12 \
                     --location ponferrada --location sanabria \
                     --tz Europe/Madrid
```

Las circunstancias del eclipse son geometría de planificación, no una
predicción besseliana de precisión. Cerca del borde de la totalidad hay que
contrastarlas con una fuente oficial. La altura y el azimut son geométricos:
comprueba manualmente que el horizonte oeste real esté despejado.

## Uso desde el asistente (MCP)

Una vez conectado, basta con preguntar en lenguaje natural:

> *"Encuádrame M 31 desde mi sitio habitual esta noche."*

El agente lee `nadir://user/profile`, encuentra tu `default_location` y tu
`default_imaging_setup`, llama a `nadir_compose_frame(target="M 31", when=...)`
y te muestra el SVG resultante.

> *"Plan de sesión para esta noche, modo showpiece imaging."*

Llama a `nadir_build_session_plan` con tus defaults y devuelve los 4 mejores
targets ordenados por timing práctico. En modo imaging, cada target planificado
incluye una recomendación de adquisición.

> *"Con mi dual-band, dime una secuencia para NGC 6888 de dos horas."*

Llama a `nadir_recommend_acquisition` o usa `nadir_build_session_plan`, que ya
incluye recomendaciones de exposición, frames, dithering, filtro y autofocus.

> *"Compara mis sitios para el eclipse del 12 de agosto y avísame si el Sol queda demasiado bajo."*

Llama a `nadir_eclipse_circumstances`, descarta como observables los máximos
bajo el horizonte y ordena los sitios visibles. Cerca del borde de la banda se
debe contrastar el resultado con elementos besselianos oficiales.

> *"Igual que mi setup pero con la barlow 2x, a ver cómo queda M 13."*

`nadir_compose_frame(target="M 13", setup="newton-asi533", barlow=2.0)`.
Si te gusta el combo, te ofrecerá guardarlo como setup nuevo.

## Calidad y tests

```bash
uv run pytest              # 583 passed, 1 skipped
uv run ruff check .        # clean
uv run mypy src tests      # mypy --strict clean
```

## Arquitectura

```
┌──────────── superficies ────────────┐
│  CLI    MCP    (agente futuro)      │
└────┬─────┬───────────┬──────────────┘
     │     │           │
  ┌──▼─────▼───────────▼──┐
  │  nadir.core           │  pura: matemática, modelos
  │  nadir.feeds          │  I/O remoto (NOAA, Nominatim, Open-Meteo)
  │  nadir.profile        │  I/O local del usuario (sitios, equipo, setups)
  │  nadir.planner        │  scoring + ranking + sesiones
  └───────────────────────┘
```

Decisiones documentadas en [`docs/adr/`](docs/adr/) (5 ADRs). Specs por sprint
en [`docs/superpowers/specs/`](docs/superpowers/specs/).

## Roadmap

Cerrado:
- **Sprint 0** — sampling / FOV / check_sampling (CLI + MCP)
- **Sprint 1** — NOAA SWPC solar feed + cache infrastructure
- **Sprint 2** — target framing + ephemeris (Sun-only)
- **Sprint 2.5** — planner: night overview + ranking + session plan
- **Sprint 3** — deep-sky targets + OpenNGC catalog (~14k) + derived metrics
- **Sprint 4** — user profile (locations / telescopes / cameras / eyepieces /
  setups) con defaults; shorthand resolution en todos los tools de cálculo;
  15 nuevos tools MCP + 7 resources
- **Sprint 5** — filtros como entidad de perfil, scoring sensible al filtro,
  recomendaciones de adquisición y salida operativa tipo ASIAIR.
- **Eclipse 2026** — circunstancias locales, contactos, visibilidad geométrica,
  comparación de sitios y avisos de horizonte/precisión.

Próximo:
- **Sprint 6** — restricciones cualitativas del sitio: contaminación por
  dirección, obstáculos/horizonte y notas de observatorio sin exigir SQM.
- **Sprint 7** — montura, guiding y condiciones finas: RMS, viento, seeing,
  transparencia, rocío y límites realistas de exposición.
- **Sprint 8** — lunar + planetary targets: terminador/libración lunar,
  diámetro aparente, oposición, altura y sampling planetario.

Futuro estructurado:
- **Sky brightness avanzado** — Falchi/VIIRS e importadores SQM/NixNox/TAS
  como capa opcional, no requisito para usuarios normales.
- **Planificación multi-noche** — repartir targets/canales entre varias noches
  y comparar ubicaciones.
- **EAA mode** — scoring específico para observación asistida electrónicamente.
- **Exporters** — Markdown/CSV/ASIAIR-friendly para bitácoras y secuencias.

Detalle del criterio de producto:
[`docs/design/2026-06-11-observing-reality-roadmap.md`](docs/design/2026-06-11-observing-reality-roadmap.md).

## Convenciones para contribuir

Si te animas a contribuir, lee primero
[`AGENTS.md`](AGENTS.md) (convenciones para agentes de IA y humanos).
Resumen rápido: Python 3.12, `mypy --strict`, `ruff`, TDD obligatorio,
Pydantic `frozen=True, extra="forbid"`, `nadir.core` debe seguir puro.

## Datos de terceros

Nadir incluye el catálogo [OpenNGC](https://github.com/mattiaverga/OpenNGC)
de Mattia Verga (~14k entradas), bajo licencia **CC BY-SA 4.0**.
Texto completo en [`src/nadir/data/LICENSE-OPENNGC.txt`](src/nadir/data/LICENSE-OPENNGC.txt).
Índice de todas las dependencias y sus licencias en
[`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

## Licencia

MIT — véase [`LICENSE`](./LICENSE). El catálogo OpenNGC empaquetado conserva
su licencia CC BY-SA 4.0 original.

---

# Nadir (English)

> *Nadir is the anchor point from which we contemplate the cosmos — and now
> it also helps you do it more easily.*

**Nadir** is an astronomy MCP server for Claude (and any MCP host). It plans
observing sessions, computes telescope + camera framing, ranks targets per
night and site, watches solar activity, and keeps a persistent profile of
your sites and gear so the assistant doesn't have to ask for the data every
time.

> **Status**: functional MCP server with eclipse planning and a local Agent
> Plugin package; `mypy --strict` + `ruff` clean. Pre-1.0.

See the sections above for installation, Claude Desktop integration, and
usage examples — commands and MCP behavior are identical.

## License

MIT — see [`LICENSE`](./LICENSE). Bundled OpenNGC catalog retains its
original CC BY-SA 4.0 license.
