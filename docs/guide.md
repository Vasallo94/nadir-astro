# Nadir guide

[Español](guia.md) · [Back to the README](../README.md)

Other ways to install, client setup, detailed use and privacy.

## Installation and first use

### Experimental standalone extension

On Apple Silicon Macs, import `nadir-astro-0.0.1-darwin-arm64-pyinstaller.mcpb`
in a client that accepts binary MCPB extensions. Review permissions and ask
Nadir to resolve M 31. Expect NGC 224. Python, scientific libraries and catalog
data are bundled. No uv, Nadir account or hosted server is required.

This test build has not been notarized by Apple. The client or OS may block
it. Keep system protections enabled and use an alternative below if needed.
Choose one variant per client and review [data flows](#interpreting-results-and-privacy).

The [Native MCPB workflow](https://github.com/Vasallo94/nadir-astro/blob/main/.github/workflows/native.yml) targets Windows x64,
Linux x86-64 and Intel Macs. Each successful job retains its bundle, checksum
and test report as a temporary Actions artifact.

### Experimental desktop extension with uv

If your client can import MCPB files and run [uv](https://github.com/astral-sh/uv),
import `nadir-astro-0.0.1.mcpb` and review its permissions. No Nadir account,
server URL or JSON editing is needed. The first launch needs network access
for Python 3.12 and missing dependencies, plus a writable extension directory.
Ask Nadir to resolve M 31 and expect NGC 224.

Local tools can edit profiles and read selected FITS headers. Review
[data flows](#interpreting-results-and-privacy). If the client rejects
the bundle or cannot locate uv, use the wheel below. Pick one installation
method per client. Remove the extension through the client. Nadir keeps its
profile separately. This build has not been approved by any marketplace.

### Python package

Install Nadir from [PyPI](https://pypi.org/project/nadir-astro/) with
[uv](https://github.com/astral-sh/uv). The first install needs internet access.
There is no need to clone the repository.

```bash
uv tool install --python 3.12 nadir-astro
nadir-mcp --check
nadir mcp-config
```

Use `uv tool dir --bin` to locate the executables and
`uv tool uninstall nadir-astro` to remove the installation. Omit `uv run`
in subsequent examples when using the installed package. To work from source
with Python 3.12+ and uv, run

```bash
git clone https://github.com/Vasallo94/nadir-astro.git
cd nadir-astro
uv sync --locked
uv run nadir --help
uv run nadir sampling --focal 1000 --pixel 3.76 --seeing 2.0
```

For local stdio, run `uv run nadir mcp-config` to print a ready-to-merge
`mcpServers` configuration. Use `--layout servers` or `--layout entry` for
other layouts. Add `--portable` for the HTTP tool subset. After installing
with `uv tool install .`, use `nadir mcp-config` directly. Regenerate after
moving the environment. No client files are edited.

For URL-based clients, `uv run nadir-mcp --transport http` serves
`http://127.0.0.1:8000/mcp` locally. Hosted clients require a reachable
HTTPS endpoint. Check transport and authentication support in your specific
Claude, ChatGPT or Google client. Vendor applications have not been tested.
The [Dockerfile](../Dockerfile) accepts `PORT` and binds all container interfaces.
The container requires OAuth. Configure an external authorization server
using the [deployment guide](https://github.com/Vasallo94/nadir-astro/blob/main/deploy/README.md) and [template](https://github.com/Vasallo94/nadir-astro/blob/main/deploy/oauth.env.example).
Run `docker build -t nadir-mcp .` then
`docker run --rm --env-file .env.local nadir-mcp --check` to check configuration.
Keep the container behind HTTPS. The host sees your coordinates and equipment.
Use `nadir mcp-config --remote https://nadir.example.org` with your own origin
to print an HTTP entry. Never put tokens in the URL.

Portable mode offers eight read-only tools for target lookup, image scale,
field of view, sampling, solar eclipses, night overview, ranking and planning.
Provide explicit coordinates and equipment with effective focal length.
Windows are limited to 24 hours. Profiles, FITS, weather, saved filters and
SVG framing require full local stdio.

Ask the client to call `nadir_resolve_target` with `{"name":"M 31"}`.
The bundled catalog should return NGC 224 without network access or a profile.

For a night overview, provide timestamps with UTC offsets and a location
such as `{"name":"Example","latitude":-34,"longitude":18,"elevation_m":20}`.
Latitude and longitude are decimal degrees, positive north and east.

The planner answers in the UTC offset you give in `start`. If the clocks change
that night, later times keep the first offset. Version 0.0.1 always answers in
UTC. For a visual session without a profile,
pass `preferences={"mode":"visual"}`, `telescope={"focal_mm":1000,"aperture_mm":200}`
and `eyepiece={"focal_mm":20,"afov_deg":50}` to `nadir_build_session_plan`
along with the site and time window. At 50× the estimated true field is 1°.
Use the selected focal length and corresponding apparent field for a zoom
eyepiece. The estimate can differ from a measured field. Deep-sky plans require
astronomical darkness (Sun at or below −18°).

## Comparing targets

`nadir_target_observability` returns `above_threshold_windows` based on
five-minute samples and interpolated crossings, including daylight. The final
sample always includes the window end. A peak at either endpoint can put the
actual transit outside the window. Use `include_curve=true` for the
complete curve. For dark-sky targets, `nadir_rank_targets` excludes objects
with no observable minutes. Try “Horsehead Nebula”, “Rosette Cluster” or
“Pleiades”. A missing angular diameter gives a null `target_fits_in_frame`.
The SVG marker then indicates position only. See the
[catalog references](https://github.com/Vasallo94/nadir-astro/blob/main/src/nadir/data/opennc/README.md).

Use `preferences.session_style="showpiece"` for highlights from both
hemispheres. The observing site determines visibility for the same calendar
dates. Visual scores consider aperture and eyepiece coverage. Imaging scores
consider framing and uninterrupted time around peak usable altitude. Total
observable minutes may span several intervals.

Only `latitude` and `longitude` are required for an inline `location`.
The sampled peak also appears in `culmination_at_input_offset` when both
endpoints share a UTC offset. Otherwise use `culmination_time`.
For a single deep-sky object, send the telescope with a camera or eyepiece.
Check `field_of_view` for dimensions in degrees and visual `magnification`.
A null `fits_entire_target` indicates missing data or a possible dependence on
orientation. With a telescope alone, `equipment_warning` explains what is
missing. The `rating` reflects sky geometry alone, independent of gear and weather.

### Camera rotation and missing calibration frames

For a single DSO with both axes known, `rotation_fit.fits` tests the centered
catalog ellipse at its best orientation without padding. The SVG previews
this orientation. `angle_to_width_deg` is relative to the major axis.
`sensor_width_pa_deg` gives one absolute width-axis angle east of north
when the catalog provides a PA. The conservative `target_fits_in_frame`
check still requires less than 90% of the short side.

Run `uv run nadir calibration-gaps --lights-dir ./lights --darks-dir ./darks --darks-per-set 20`
for a target of 20 raw darks per setup. Add `--json` for structured output.
For flats and bias alone, try
`uv run nadir calibration-gaps --lights-dir ./lights --flats-dir ./flats --flats-per-set 25 --bias-dir ./bias --bias-per-set 50`.
Counts are examples. For MCP, provide `lights_dir` and any combination of
directory and target pairs (`flats_dir` and `flats_per_set`, `bias_dir` and
`bias_per_set`, `darks_dir` and `darks_per_set`) to `nadir_calibration_gaps`.
Use separate absolute directories on the server. It reads uncompressed
2D FITS primary headers recursively and returns settings and counts.
Matching uses camera, gain, offset, binning, dimensions and any recorded
temperature setpoint, crop origin and read mode. Darks require matching
exposure and setpoint. Flats require `FILTER` and match recorded telescope,
focal length and rotation. Verify optics, focus, dust and illumination.
Bias counts span light exposures and filters. Check camera support and bias
exposures manually. Dark flats are excluded. Review camera identity,
`needs_review` and skipped inputs. Missing flats or bias or incomplete light
coverage leave `capture_seconds` null. `dark_capture_seconds` retains known
dark integration time. No images are modified or camera commands issued.

## Interpreting results and privacy

In full local mode, night overviews, rankings and plans send unrounded site coordinates and UTC
dates to Open-Meteo. Place lookup and `nadir_register_missing` for locations
send the query to Nominatim and coordinates to Open-Meteo for elevation.
Solar activity requests to NOAA SWPC omit site data. To keep site aliases
local, save known coordinates directly. MCP framing, eclipse and observability
calculations work offline with a site object or slug. The host can see the
returned data. HTTP logs may contain full request URLs and parameters.

Eclipse results are estimates for planning.

### Is there a four-hour stretch for imaging?

Check `weather_summary.clear_windows` and look for at least 240 minutes in
`longest_clear_minutes`. The total `clear_dark_minutes` can include separate
stretches. `cloudiest_window` identifies the first peak in forecast cloud cover.
Each hourly value applies to the hour beginning at its timestamp.
Only astronomical darkness with forecast cloud cover below 30% counts.
Missing hours break the stretch and leave weather and overall ratings
`unknown` when dark time lacks coverage. No darkness means a `poor` deep-sky
night. Plans keep astronomical slots and flag those outside or only partly
inside low-cloud intervals. Check wind, humidity and local conditions too.

### Dew and seeing

Check `weather_summary.dew_risk_windows` for periods when forecast air
temperature is at most 2 °C above the dew point. The optics may be at a
different temperature. Plans flag affected slots even under clear skies.
If coverage is incomplete and no known hour triggers the warning, `dew_risk`
is null.

Use `include_hourly=true` on `nadir_get_night_overview` for clipped rows
in `weather_summary.hourly`. Surface wind and 250 hPa wind are in km/h.
Check `wind_250hpa_coverage` before quoting the peak. Seeing in arcseconds
requires an independent estimate.

With `nadir_check_sampling(focal_mm=480, pixel_um=3.76, expected_seeing_arcsec=2)`,
the assumed FWHM spans 1.24 pixels. The heuristic well-sampled range for this
setup is 2.26″ to 4.85″. Framing returns `assumed_seeing_arcsec` (default 2″).

### Local obstructions

Use `horizon_obstruction_deg` for a uniform limit or supply `horizon_profile`
as azimuth and altitude pairs in degrees, inline or when saving a site.
For example, `[[0,45],[90,22],[180,38],[270,45]]` describes north, east,
south and west. The directional profile takes precedence. It interpolates
across north, so use 0 instead of 360 and sample both edges of narrow obstacles.

Observability, rankings and plans respect the horizon. If
`peak_blocked_by_horizon` is true, the geometric peak is hidden. Check
`above_threshold_windows` for clear intervals and `horizon_blocked_windows`
for time lost above the requested minimum. Framing and eclipse calculations
remain geometric.
