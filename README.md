# Nadir

<!-- mcp-name: io.github.Vasallo94/nadir-astro -->

[![PyPI](https://img.shields.io/pypi/v/nadir-astro)](https://pypi.org/project/nadir-astro/)
[![CI](https://github.com/Vasallo94/nadir-astro/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Vasallo94/nadir-astro/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/github/license/Vasallo94/nadir-astro)](https://github.com/Vasallo94/nadir-astro/blob/main/LICENSE)

[Español](https://github.com/Vasallo94/nadir-astro/blob/main/README.es.md)

**Ask your AI assistant what you can observe, when, and whether it fits your
equipment.** Nadir does the calculations for the Sun and the night sky, by eye,
through an eyepiece or with a camera, from anywhere.

It is an [MCP](https://modelcontextprotocol.io/) server that runs on your
computer, with no account and no Nadir server. It also works from the terminal.

<img src="https://raw.githubusercontent.com/Vasallo94/nadir-astro/main/docs/img/m31-framing.svg" width="420" alt="Framing of the Andromeda Galaxy: a tilted grey ellipse that just fits inside the red sensor rectangle, with field of view, scale and altitude.">

*M 31 framed by Nadir for a 480 mm focal length and an APS-C sensor.*

## An example

> "Compare Ceuta, Cádiz, Málaga and Seville for the 2 August 2027 eclipse."

| Site | Eclipse | Maximum (local time) | Sun altitude |
|---|---|---|---|
| Ceuta | Total, 4 min 51 s | 10:47 | 38° |
| Cádiz | Total, 2 min 57 s | 10:46 | 37° |
| Málaga | Total, 1 min 58 s | 10:49 | 39° |
| Seville | Partial, 98.3% of the disc | 10:47 | 38° |

These are planning estimates for each city centre. Check an official source
near the path edge.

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

This is a first version. [Report problems here](https://github.com/Vasallo94/nadir-astro/issues).

## Your data

Sites and equipment stay on your computer, and are saved only if you agree.
Nominatim receives the place name you search for, Open-Meteo receives
coordinates and dates, and NOAA receives nothing about you.
[More details](https://github.com/Vasallo94/nadir-astro/blob/main/docs/guide.md#interpreting-results-and-privacy).

## Development

```bash
git clone https://github.com/Vasallo94/nadir-astro.git
cd nadir-astro
uv sync --locked --extra dev
uv run pytest
```

Read the [contributing guide](https://github.com/Vasallo94/nadir-astro/blob/main/CONTRIBUTING.md) first. The
[architecture decisions](https://github.com/Vasallo94/nadir-astro/blob/main/docs/adr/README.md) and
[future proposals](https://github.com/Vasallo94/nadir-astro/blob/main/docs/design/2026-06-11-observing-reality-roadmap.md)
are in `docs/`, in Spanish.

## Licence

[MIT](https://github.com/Vasallo94/nadir-astro/blob/main/LICENSE). The [OpenNGC](https://github.com/mattiaverga/OpenNGC)
catalogue by Mattia Verga keeps its [CC BY-SA 4.0](https://github.com/Vasallo94/nadir-astro/blob/main/THIRD_PARTY_LICENSES.md)
licence.
