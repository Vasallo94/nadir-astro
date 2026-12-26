# Nadir

<!-- mcp-name: io.github.Vasallo94/nadir-astro -->

[![PyPI](https://img.shields.io/pypi/v/nadir-astro)](https://pypi.org/project/nadir-astro/)
[![CI](https://github.com/Vasallo94/nadir-astro/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Vasallo94/nadir-astro/actions/workflows/ci.yml)

[English](#nadir-in-english)

**Pregúntale a tu asistente de IA qué puedes observar, cuándo y si cabe en tu
equipo.** Nadir hace los cálculos para el Sol y el cielo nocturno, a simple
vista, con ocular o con cámara, desde cualquier lugar.

Es un servidor [MCP](https://modelcontextprotocol.io/) que funciona en tu
ordenador, sin cuenta ni servidor de Nadir. También se usa desde la terminal.

<img src="https://raw.githubusercontent.com/Vasallo94/nadir-astro/main/docs/img/m31-framing.svg" width="420" alt="Encuadre de la galaxia de Andrómeda: una elipse gris inclinada que cabe justa dentro del rectángulo rojo del sensor, con el campo, la escala y la altura sobre el horizonte.">

*Encuadre de M 31 generado por Nadir para 480 mm de focal y un sensor APS-C.*

## Un ejemplo

> «Compara Ceuta, Cádiz, Málaga y Sevilla para el eclipse del 2 de agosto de 2027.»

| Sitio | Eclipse | Máximo (hora local) | Altura del Sol |
|---|---|---|---|
| Ceuta | Total, 4 min 51 s | 10:47 | 38° |
| Cádiz | Total, 2 min 57 s | 10:46 | 37° |
| Málaga | Total, 1 min 58 s | 10:49 | 39° |
| Sevilla | Parcial, 98,3 % del disco | 10:47 | 38° |

Son estimaciones de planificación, calculadas para el centro de cada ciudad.
Cerca del borde de la totalidad, contrástalas con una fuente oficial.

> [!WARNING]
> Nunca mires al Sol con telescopio, buscador, prismáticos u objetivo sin un
> filtro solar certificado que cubra la parte delantera. Nadir no puede
> comprobar tus filtros.

## Instalación

Necesitas [uv](https://docs.astral.sh/uv/) y Python 3.12 o posterior. El primer
arranque descarga las bibliotecas.

**Claude Code**

```text
/plugin install nadir-astro --marketplace Vasallo94/nadir-astro
```

**Codex**: añade el catálogo e instala Nadir desde la aplicación.

```bash
codex plugin marketplace add Vasallo94/nadir-astro
```

**Otros clientes MCP**: instala el paquete y copia la configuración que imprime.

```bash
uv tool install --python 3.12 nadir-astro
nadir mcp-config
```

Para comprobarlo, pide «Resuelve M 31 con Nadir». Debe responder NGC 224.

## Qué puedes pedirle

- «¿Qué puedo ver esta noche desde mi pueblo con prismáticos?»
- «¿Cabe M 31 en mi cámara con 480 mm? ¿Y si la giro?»
- «Prepárame una sesión de cuatro horas para mañana.»
- «¿Hay manchas en el Sol ahora mismo?»
- «Guarda mi telescopio y mis oculares.»
- «¿Qué darks y flats me faltan para estas tomas?»

La [guía](https://github.com/Vasallo94/nadir-astro/blob/main/docs/guia.md) explica cada función, la terminal y el resto de
instalaciones.

## Qué no hace

- No incluye planetas, cometas ni la Luna como objetivos.
- No controla telescopios ni hace fotos.
- La puntuación no mide lo vistoso que es un objeto.
- Los planes dan las horas en UTC; el asistente las convierte a tu hora local.

Es una primera versión. Si algo falla, [cuéntalo aquí](https://github.com/Vasallo94/nadir-astro/issues).

## Tus datos

Tus lugares y tu equipo se guardan en tu ordenador, y solo si aceptas. Nadir
consulta tres servicios: Nominatim recibe el nombre del lugar que buscas,
Open-Meteo recibe coordenadas y fechas, y NOAA no recibe datos tuyos.
[Más detalles](https://github.com/Vasallo94/nadir-astro/blob/main/docs/guia.md#privacidad-y-servicios-externos).

## Desarrollo

```bash
git clone https://github.com/Vasallo94/nadir-astro.git
cd nadir-astro
uv sync --locked --extra dev
uv run pytest
```

Lee [AGENTS.md](https://github.com/Vasallo94/nadir-astro/blob/main/AGENTS.md) antes de contribuir. Las
[decisiones de arquitectura](https://github.com/Vasallo94/nadir-astro/blob/main/docs/adr/README.md) y las
[propuestas futuras](https://github.com/Vasallo94/nadir-astro/blob/main/docs/design/2026-06-11-observing-reality-roadmap.md)
están en `docs/`.

## Licencia

[MIT](https://github.com/Vasallo94/nadir-astro/blob/main/LICENSE). El catálogo [OpenNGC](https://github.com/mattiaverga/OpenNGC)
de Mattia Verga conserva su licencia
[CC BY-SA 4.0](https://github.com/Vasallo94/nadir-astro/blob/main/THIRD_PARTY_LICENSES.md).

---

# Nadir in English

**Ask your AI assistant what you can observe, when, and whether it fits your
equipment.** Nadir does the calculations for the Sun and the night sky, by eye,
through an eyepiece or with a camera, from anywhere.

It is an [MCP](https://modelcontextprotocol.io/) server that runs on your
computer, with no account and no Nadir server. It also works from the terminal.

For example, "Compare Ceuta, Cádiz, Málaga and Seville for the 2 August 2027
eclipse" gives about 4 min 51 s of totality in Ceuta, 2 min 57 s in Cádiz,
1 min 58 s in Málaga and a 98.3% partial eclipse in Seville. These are planning
estimates for each city centre. Check an official source near the path edge.

> [!WARNING]
> Never look at the Sun through a telescope, finder, binoculars or lens without
> a certified solar filter over the front. Nadir cannot check your filters.

## Install

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 or later. The first
start downloads the libraries.

**Claude Code**

```text
/plugin install nadir-astro --marketplace Vasallo94/nadir-astro
```

**Codex**: add the marketplace, then install Nadir from the app.

```bash
codex plugin marketplace add Vasallo94/nadir-astro
```

**Other MCP clients**: install the package and copy the configuration it prints.

```bash
uv tool install --python 3.12 nadir-astro
nadir mcp-config
```

To check it, ask "Resolve M 31 with Nadir". It should answer NGC 224.

## What you can ask

- "What can I see tonight from my town with binoculars?"
- "Does M 31 fit my camera at 480 mm? What if I rotate it?"
- "Plan a four-hour session for tomorrow."
- "Are there sunspots right now?"
- "Save my telescope and eyepieces."
- "Which darks and flats am I missing for these frames?"

The [guide](https://github.com/Vasallo94/nadir-astro/blob/main/docs/guide.md) covers every feature, the terminal and other ways
to install.

## What it does not do

- Planets, comets and the Moon are not available as targets.
- It does not control telescopes or take pictures.
- Scores do not measure how impressive an object looks.
- Plans use UTC. Your assistant converts them to local time.

This is a first version. [Report problems here](https://github.com/Vasallo94/nadir-astro/issues).

## Your data

Sites and equipment stay on your computer, and are saved only if you agree.
Nominatim receives the place name you search for, Open-Meteo receives
coordinates and dates, and NOAA receives nothing about you.
[More details](https://github.com/Vasallo94/nadir-astro/blob/main/docs/guide.md#interpreting-results-and-privacy).

## Licence

[MIT](https://github.com/Vasallo94/nadir-astro/blob/main/LICENSE). The [OpenNGC](https://github.com/mattiaverga/OpenNGC)
catalogue by Mattia Verga keeps its [CC BY-SA 4.0](https://github.com/Vasallo94/nadir-astro/blob/main/THIRD_PARTY_LICENSES.md)
licence.
