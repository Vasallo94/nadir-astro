# Nadir Astronomy

Plan solar and night-sky observing for your place and equipment. Nadir tells
you what is up, when to look, and whether it fits your eyepiece or camera.

It runs on your computer: no account and no Nadir server.

## Requirements

- [uv](https://docs.astral.sh/uv/) on your PATH.
- Python 3.12 or newer.
- Internet the first time it starts, to download its locked Python packages.

## Install

In Claude Code:

```
/plugin install nadir-astro --marketplace Vasallo94/nadir-astro
```

For Codex, add the marketplace, then install Nadir from the ChatGPT desktop app:

```bash
codex plugin marketplace add Vasallo94/nadir-astro
```

## What you can ask

- "What can I observe tonight from my town with binoculars?"
- "Compare two places for the 2 August 2027 solar eclipse."
- "Remember my telescope and eyepieces."

## Skills

- `plan-observing-session`: choose targets, times and settings for a night.
- `plan-solar-eclipse`: compare sites and prepare a checklist.
- `manage-observing-profile`: save, change or remove sites and equipment.

## Your data

Saved sites and equipment stay in Nadir's configuration folder on your
computer, and Nadir asks before saving. Place searches go to Nominatim,
forecasts and elevation to Open-Meteo, and solar activity to NOAA. Those
services receive the place name or coordinates they need. Calibration checks
read the headers of FITS files in the folders you choose.

## Safety

Never look at the Sun through any optics without a certified solar filter
fitted over the front.

## Licence

MIT. Source and support: https://github.com/Vasallo94/nadir-astro
