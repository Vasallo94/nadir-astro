"""Typer CLI for Nadir.

Exposed as ``nadir`` via the console script in ``pyproject.toml``.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import typer

from nadir.core.ephemeris.positions import compute_target_position
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.svg import render_svg
from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.core.schemas import Equipment, Location, TargetGroup
from nadir.core.targets.catalog import resolve_target
from nadir.feeds import places as _places
from nadir.feeds.errors import FeedError
from nadir.feeds.noaa_swpc import fetch_solar_status

app = typer.Typer(
    name="nadir",
    help="Nadir — anchor point from which we contemplate the cosmos.",
    no_args_is_help=True,
    add_completion=False,
)


@app.command()
def sampling(
    focal: float = typer.Option(
        ..., "--focal", "-f", help="Effective focal length in mm (include Barlow)."
    ),
    pixel: float = typer.Option(..., "--pixel", "-p", help="Pixel pitch in microns."),
    seeing: float = typer.Option(
        2.0, "--seeing", "-s", help="Expected FWHM seeing in arcseconds."
    ),
) -> None:
    """Check whether your setup is under- / well- / over-sampled for a given seeing."""
    scale = compute_image_scale(focal, pixel)
    result = check_sampling(scale, seeing)

    typer.echo(f"Image scale:      {result.scale_arcsec_per_px:.3f} arcsec/px")
    typer.echo(f"Nyquist seeing:   {result.nyquist_seeing_arcsec:.3f} arcsec")
    typer.echo(f"Expected seeing:  {seeing:.3f} arcsec")
    typer.echo(f"Verdict:          {result.verdict}")


@app.command()
def fov(
    focal: float = typer.Option(
        ..., "--focal", "-f", help="Effective focal length in mm."
    ),
    width: float = typer.Option(
        ..., "--width", "-w", help="Sensor width in mm."
    ),
    height: float = typer.Option(
        ..., "--height", "-H", help="Sensor height in mm."
    ),
) -> None:
    """Compute the field of view for a telescope + sensor combination."""
    width_deg, height_deg = compute_fov(focal, width, height)
    typer.echo(f"FOV width:   {width_deg:.3f}°  ({width_deg * 60:.1f}')")
    typer.echo(f"FOV height:  {height_deg:.3f}°  ({height_deg * 60:.1f}')")


@app.command()
def sun() -> None:
    """Snapshot of current solar activity from NOAA SWPC (X-ray, regions, Kp)."""
    try:
        status = asyncio.run(fetch_solar_status())
    except FeedError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Captured at:     {status.captured_at.isoformat()}")
    typer.echo(
        f"X-ray (latest):  {status.latest_xray_flux.class_label}  "
        f"({status.latest_xray_flux.flux_watts_per_m2:.2e} W/m^2)"
    )
    typer.echo(
        f"X-ray (6h peak): {status.peak_xray_flux_6h.class_label}  "
        f"({status.peak_xray_flux_6h.flux_watts_per_m2:.2e} W/m^2)"
    )
    typer.echo(
        f"Kp:              {status.latest_kp.value:.2f} "
        f"({status.latest_kp.value_label})"
    )
    typer.echo(f"Active regions:  {len(status.active_regions)}")

    top_regions = sorted(
        status.active_regions,
        key=lambda r: r.flare_probability_x,
        reverse=True,
    )[:5]
    if top_regions:
        typer.echo("")
        typer.echo("Top regions by X-flare probability:")
        for region in top_regions:
            typer.echo(
                f"  AR{region.number:<5}  {region.location:>6}  "
                f"C/M/X: {region.flare_probability_c:>3}/"
                f"{region.flare_probability_m:>3}/"
                f"{region.flare_probability_x:>3}%  "
                f"class={region.spot_class}/{region.magnetic_class or '-'}"
            )


@app.command()
def resolve(
    query: str = typer.Option(
        ..., "--query", "-q", help="Place name, e.g. 'Mahón'."
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Emit JSON instead of human-readable text."
    ),
) -> None:
    """Geocode a place name to a Location with elevation."""
    try:
        location = asyncio.run(_places.resolve_place(query))
    except FeedError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if json_output:
        typer.echo(location.model_dump_json(indent=2))
        return

    typer.echo(f"Name:      {location.name}")
    typer.echo(f"Latitude:  {location.latitude:.4f}°")
    typer.echo(f"Longitude: {location.longitude:.4f}°")
    typer.echo(f"Elevation: {location.elevation_m:.0f} m")


@app.command()
def frame(
    target: str = typer.Option(
        "Sun", "--target", help="Target name (Sprint 2 v0 supports 'Sun')."
    ),
    place: str | None = typer.Option(
        None, "--place", help="Place name (mutually exclusive with --lat/--lon)."
    ),
    lat: float | None = typer.Option(
        None, "--lat", help="Observer latitude in degrees."
    ),
    lon: float | None = typer.Option(
        None, "--lon", help="Observer longitude in degrees."
    ),
    elevation: float = typer.Option(
        0.0, "--elevation", help="Observer elevation in metres (used with --lat/--lon)."
    ),
    when: datetime | None = typer.Option(  # noqa: B008
        None, "--when", help="ISO 8601 UTC datetime; default: now."
    ),
    focal: float = typer.Option(
        ..., "--focal", help="Telescope base focal length in mm (without --barlow)."
    ),
    aperture: float = typer.Option(..., "--aperture", help="Aperture in mm."),
    pixel: float = typer.Option(..., "--pixel", help="Pixel pitch in microns."),
    sensor_w: float = typer.Option(..., "--sensor-w", help="Sensor width in mm."),
    sensor_h: float = typer.Option(..., "--sensor-h", help="Sensor height in mm."),
    barlow: float = typer.Option(
        1.0, "--barlow", help="Barlow / reducer multiplier (effective = focal x barlow)."
    ),
    telescope: str = typer.Option("", "--telescope", help="Telescope label (optional)."),
    camera: str = typer.Option("", "--camera", help="Camera label (optional)."),
    seeing: float = typer.Option(2.0, "--seeing", help="Expected FWHM seeing in arcsec."),
    out: Path | None = typer.Option(  # noqa: B008
        None, "--out", help="Write the SVG to this path; default: stdout."
    ),
) -> None:
    """Compose a target framing description (FOV-on-target) with an SVG."""
    if place is None and (lat is None or lon is None):
        typer.echo(
            "Error: must provide either --place or both --lat and --lon.",
            err=True,
        )
        raise typer.Exit(code=2)
    if place is not None and (lat is not None or lon is not None):
        typer.echo(
            "Error: --place is mutually exclusive with --lat/--lon.", err=True
        )
        raise typer.Exit(code=2)

    try:
        if place is not None:
            location = asyncio.run(_places.resolve_place(place))
        elif lat is not None and lon is not None:
            location = Location(
                name=f"({lat:.4f}, {lon:.4f})",
                latitude=lat,
                longitude=lon,
                elevation_m=elevation,
            )
        else:  # unreachable — validated above
            raise RuntimeError(
                "internal error: location guard above should have caught this"
            )
    except FeedError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    equipment = Equipment(
        telescope=telescope,
        focal_length_mm=focal,
        aperture_mm=aperture,
        camera=camera,
        pixel_um=pixel,
        sensor_width_mm=sensor_w,
        sensor_height_mm=sensor_h,
        barlow=barlow,
    )
    observed_at = when if when is not None else datetime.now(UTC)
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=UTC)

    try:
        target_obj = resolve_target(target)
        # TargetGroup framing is handled in Task 19; reject groups until then.
        if isinstance(target_obj, TargetGroup):
            raise ValueError(
                f"Target {target!r} resolved to a group ({target_obj.name!r}). "
                "Use individual member IDs for framing (e.g. 'NGC 3623')."
            )
        target_pos = compute_target_position(target_obj, location, observed_at)
    except (ValueError, NotImplementedError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    frame_desc = compose_frame(target_pos, equipment, seeing_arcsec=seeing)
    svg = render_svg(frame_desc)

    typer.echo(f"Target:    {target_obj.name}")
    typer.echo(
        f"Location:  {location.name} "
        f"({location.latitude:.4f}°, {location.longitude:.4f}°, "
        f"{location.elevation_m:.0f} m)"
    )
    typer.echo(f"When:      {observed_at.isoformat()}")
    typer.echo(f"Altitude:  {target_pos.altitude_deg:.2f}°")
    typer.echo(f"Azimuth:   {target_pos.azimuth_deg:.2f}°")
    if target_pos.airmass is not None:
        typer.echo(f"Airmass:   {target_pos.airmass:.2f}")
    else:
        typer.echo("Airmass:   N/A (below horizon)")
    typer.echo(
        f"FOV:       {frame_desc.fov_width_deg:.3f}° x "
        f"{frame_desc.fov_height_deg:.3f}°"
    )
    typer.echo(f"Scale:     {frame_desc.image_scale_arcsec_per_px:.3f} arcsec/px")
    typer.echo(f"Sampling:  {frame_desc.sampling.verdict}")
    typer.echo(f"Fits:      {'yes' if frame_desc.target_fits_in_frame else 'no'}")

    if out is not None:
        out.write_text(svg, encoding="utf-8")
        typer.echo(f"\nSVG written to {out}")
    else:
        typer.echo("")
        typer.echo(svg)


if __name__ == "__main__":
    app()
