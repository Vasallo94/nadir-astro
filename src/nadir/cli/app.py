"""Typer CLI for Nadir.

Exposed as ``nadir`` via the console script in ``pyproject.toml``.
"""

from __future__ import annotations

import asyncio

import typer

from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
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


if __name__ == "__main__":
    app()
