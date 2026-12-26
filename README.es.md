# Nadir

[![PyPI](https://img.shields.io/pypi/v/nadir-astro)](https://pypi.org/project/nadir-astro/)
[![CI](https://github.com/Vasallo94/nadir-astro/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Vasallo94/nadir-astro/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/Vasallo94/nadir-astro)](https://github.com/Vasallo94/nadir-astro/blob/main/LICENSE)

[English](https://github.com/Vasallo94/nadir-astro/blob/main/README.md)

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

Lee la [guía de contribución](https://github.com/Vasallo94/nadir-astro/blob/main/CONTRIBUTING.md) antes de empezar. Las
[decisiones de arquitectura](https://github.com/Vasallo94/nadir-astro/blob/main/docs/adr/README.md) y las
[propuestas futuras](https://github.com/Vasallo94/nadir-astro/blob/main/docs/design/2026-06-11-observing-reality-roadmap.md)
están en `docs/`.

## Licencia

[MIT](https://github.com/Vasallo94/nadir-astro/blob/main/LICENSE). El catálogo [OpenNGC](https://github.com/mattiaverga/OpenNGC)
de Mattia Verga conserva su licencia
[CC BY-SA 4.0](https://github.com/Vasallo94/nadir-astro/blob/main/THIRD_PARTY_LICENSES.md).
