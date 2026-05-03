# Nadir

> *Nadir es el punto de anclaje desde donde contemplamos el cosmos — y ahora además te ayuda a hacerlo más sencillo.*

**Nadir** es un asistente multi-agente de IA para astrofotografía: planificación de sesiones, vigilancia solar en tiempo real, cálculos de equipamiento, estrategia para el eclipse total del **12 de agosto de 2026**, e integración con tu knowledge base (Obsidian).

Construido sobre `deepagents` + LangGraph + `astropy`, con arquitectura en capas:

- `nadir.core` — lógica de dominio pura (matemática, modelos)
- `nadir.feeds` — adaptadores a fuentes externas (NOAA SWPC, SDO, meteo)
- `nadir.mcp` — servidor MCP que expone herramientas a Claude / Cursor / Zed
- `nadir.cli` — Typer CLI para scripts y crons
- `nadir.agent` — orquestador `deepagents` con sub-agentes especializados *(futuro)*

> **Estado**: pre-alpha. Iteración en abierto.

## Instalación (desarrollo)

```bash
uv sync --extra dev
cp .env.example .env
```

## Uso rápido

### CLI

```bash
# Cálculo de sampling (focal efectiva y pixel pitch)
uv run nadir sampling --focal 4000 --pixel 9 --seeing 2.0
# → Scale:   0.464 arcsec/px
# → Nyquist: 0.928" seeing required
# → Verdict: oversampled (expected seeing: 2.0")

# Campo de visión
uv run nadir fov --focal 800 --width 14.5 --height 10.0
# → FOV: 1.038° x 0.716°
```

### MCP server

```bash
uv run nadir-mcp
```

Luego añádelo a tu `claude_desktop_config.json` (u otro cliente MCP):

```json
{
  "mcpServers": {
    "nadir": {
      "command": "uv",
      "args": ["run", "--directory", "/ruta/a/nadir-astro", "nadir-mcp"]
    }
  }
}
```

## Tests y calidad

```bash
uv run pytest
uv run ruff check .
uv run mypy src tests
```

## Arquitectura

Nadir sigue el patrón **layered + thin wrappers** inspirado en [Solvay](https://github.com/enriquevasallo/Solvay):

```
┌─────────────────────────────────────────────────────────┐
│  CLI       MCP       deepagents-agent       (PWA?)      │
└──────┬──────────┬──────────┬──────────────────┬─────────┘
       └──────────┴──────────┴──────────────────┘
                          │
                  ┌───────▼───────┐
                  │  nadir.core   │  pura, sin I/O
                  │  nadir.feeds  │  I/O externo
                  └───────────────┘
```

Un único core reutilizable; múltiples superficies encima.

## Roadmap

- **v0.1** — sampling, FOV, check_sampling via CLI + MCP *(en construcción)*
- **v0.2** — `sun_now()` consumiendo NOAA SWPC
- **v0.3** — eclipse: contact times + distancia a centralidad
- **v0.4** — ephemerides: `target_visibility()` con astroplan
- **v0.5** — `vault_scribe` — integración con Obsidian via MCP
- **v1.0** — agente `deepagents` con sub-agentes (session_planner, solar_watcher, eclipse_strategist, post_processor)

## Datos de terceros

Nadir incluye un snapshot del catálogo [OpenNGC](https://github.com/mattiaverga/OpenNGC)
de Mattia Verga, con licencia **CC BY-SA 4.0**.
El texto completo de la licencia está en
[`src/nadir/data/LICENSE-OPENNGC.txt`](src/nadir/data/LICENSE-OPENNGC.txt).
Para el listado completo de fuentes de terceros, véase
[`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md).

## Licencia

MIT. Véase [`LICENSE`](./LICENSE).

---

# Nadir (English)

> *Nadir is the anchor point from which we contemplate the cosmos — and now it also helps you do it more easily.*

Multi-agent AI assistant for astrophotography: session planning, real-time solar watching, equipment math, strategy for the **12 August 2026 total solar eclipse**, and Obsidian knowledge-base integration.

Built on `deepagents` + LangGraph + `astropy`, with a layered architecture (core / feeds / MCP / CLI / agent).

See sections above for installation and usage — the CLI and MCP commands are the same.

## Third-party data

Nadir bundles a snapshot of the [OpenNGC](https://github.com/mattiaverga/OpenNGC)
catalog by Mattia Verga, licensed under **CC BY-SA 4.0**.
Full license text: [`src/nadir/data/LICENSE-OPENNGC.txt`](src/nadir/data/LICENSE-OPENNGC.txt).
See [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) for the full third-party index.

## License

MIT.
