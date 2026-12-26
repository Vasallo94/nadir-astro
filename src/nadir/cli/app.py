"""Typer CLI for Nadir.

Exposed as ``nadir`` via the console script in ``pyproject.toml``.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import typer

from nadir.core.eclipse import compute_eclipse_circumstances, parse_eclipse_date, rank_sites
from nadir.core.eclipse_schemas import EclipseCircumstances, EclipseContact
from nadir.core.ephemeris.positions import compute_group_position, compute_target_position
from nadir.core.framing.compose import compose_frame, compose_group_frame
from nadir.core.framing.svg import render_svg
from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.core.schemas import DeepSkyTarget, Equipment, Location, TargetGroup
from nadir.core.targets.catalog import TargetNotFoundError, resolve_target, target_from_opennc
from nadir.data.aliases import lookup_alias
from nadir.feeds import places as _places
from nadir.feeds.calibration import calibration_gaps
from nadir.feeds.errors import FeedError
from nadir.feeds.noaa_swpc import fetch_solar_status
from nadir.planner.calibration import BiasSet, DarkSet, FlatSet
from nadir.planner.observability import compute_target_observability
from nadir.planner.schemas import TimeWindow
from nadir.profile.resolve import resolve_location_only

app = typer.Typer(
    name="nadir",
    help="Nadir — anchor point from which we contemplate the cosmos.",
    no_args_is_help=True,
    add_completion=False,
)


@app.command("mcp-config")
def mcp_config(
    layout: Annotated[
        Literal["mcpServers", "servers", "entry"], typer.Option("--layout")
    ] = "mcpServers",
    portable: bool = typer.Option(False, "--portable", help="Only profile-free tools."),
    remote: Annotated[str | None, typer.Option("--remote", help="Public HTTPS origin.")] = None,
) -> None:
    """Print a stdio or HTTPS configuration. Never edit client files or include tokens."""
    entry: dict[str, object]
    if remote is not None:
        from nadir.mcp.remote import remote_endpoint

        try:
            entry = {"type": "http", "url": remote_endpoint(remote)}
        except ValueError as exc:
            raise typer.BadParameter("Use an HTTPS origin or /mcp URL without secrets.") from exc
    else:
        args = ["-I", "-m", "nadir.mcp.server"]
        if portable:
            args.append("--portable")
        entry = {"command": sys.executable, "args": args}
        if layout == "servers":
            entry["type"] = "stdio"
    typer.echo(json.dumps(entry if layout == "entry" else {layout: {"nadir": entry}}, indent=2))


@app.command("calibration-gaps")
def calibration_report(
    lights_dir: Annotated[Path, typer.Option("--lights-dir", help="Local raw light directory.")],
    darks_dir: Annotated[Path | None, typer.Option("--darks-dir")] = None,
    darks_per_set: int | None = typer.Option(None, "--darks-per-set", min=1),
    flats_dir: Annotated[Path | None, typer.Option("--flats-dir")] = None,
    flats_per_set: int | None = typer.Option(None, "--flats-per-set", min=1),
    bias_dir: Annotated[Path | None, typer.Option("--bias-dir")] = None,
    bias_per_set: int | None = typer.Option(None, "--bias-per-set", min=1),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Pair each raw FITS directory with its desired count per setup. Includes subfolders."""
    try:
        plan = calibration_gaps(
            lights_dir, darks_dir, darks_per_set, flats_dir, flats_per_set, bias_dir, bias_per_set,
        )
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    if as_json:
        typer.echo(plan.model_dump_json(indent=2))
        return
    if plan.needs_review:
        typer.echo("Review required. Coverage may be incomplete.")
    if not (plan.sets or plan.flat_sets or plan.bias_sets):
        typer.echo("No usable light headers. Coverage is unknown.")
    def show(item: DarkSet | FlatSet | BiasSet, kind: str, available: int) -> None:
        s = item.setup
        temp = f"{s.set_temp_c:g} C" if s.set_temp_c is not None else "unknown temperature"
        origin = f"{s.origin_x},{s.origin_y}" if None not in (s.origin_x, s.origin_y) else "unknown"
        details = ""
        if isinstance(item, DarkSet):
            details = f"{item.setup.exposure_s:g} s | "
        elif isinstance(item, FlatSet):
            flat = item.setup
            details = f"filter {flat.filter_name} | {flat.telescope or 'unknown optics'} | "
            if flat.focal_mm is not None:
                details += f"{flat.focal_mm:g} mm | "
            if flat.rotation_deg is not None:
                details += f"rotation {flat.rotation_deg:g} deg | "
        typer.echo(
            f"{s.camera} | {details}gain {s.gain:g} offset {s.offset:g} | {temp} | "
            f"bin {s.bin_x}x{s.bin_y} | {s.width_px}x{s.height_px} "
            f"origin {origin} mode {s.read_mode or 'unknown'} | "
            f"{item.light_count} lights, {available} {kind}, capture {item.missing}"
        )

    for dark in plan.sets:
        show(dark, "darks", dark.dark_count)
    for flat in plan.flat_sets:
        show(flat, "flats", flat.flat_count)
    for bias in plan.bias_sets:
        show(bias, "bias", bias.bias_count)
    if plan.lights_with_invalid_optics:
        typer.echo(f"Invalid optics, excluded from flats: {plan.lights_with_invalid_optics}")
    if plan.lights_without_filter:
        typer.echo(f"Lights excluded from flats (missing FILTER): {plan.lights_without_filter}")
    if plan.lights_without_set_temp:
        typer.echo(f"Lights excluded from darks (missing SET-TEMP): {plan.lights_without_set_temp}")
    for kind, counts in (
        ("lights", plan.skipped_lights), ("darks", plan.skipped_darks),
        ("flats", plan.skipped_flats), ("bias", plan.skipped_bias),
    ):
        for reason, count in counts.items():
            typer.echo(f"Skipped {count} {kind}: {reason}")
    for name, target, unmatched in (
        ("darks", darks_per_set, plan.unmatched_darks),
        ("flats", flats_per_set, plan.unmatched_flats),
        ("bias", bias_per_set, plan.unmatched_bias),
    ):
        if target is not None:
            typer.echo(f"Unmatched {name}: {unmatched}")
    unit = "darks" if flats_per_set is None and bias_per_set is None else "frames"
    duration = "total time unknown"
    if plan.capture_seconds is not None:
        duration = f"{plan.capture_seconds / 60:.2f} min"
    elif plan.sets:
        duration += f" (known darks only: {plan.dark_capture_seconds / 60:.2f} min)"
    typer.echo(f"Missing: {plan.missing_frames} {unit}, {duration}")
    typer.echo(plan.note)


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
    lower, upper = result.well_sampled_seeing_range_arcsec
    typer.echo(f"Seeing FWHM:      {seeing / scale:.2f} px")
    typer.echo(f"Well-sampled:     {lower:.3f} to {upper:.3f} arcsec (heuristic)")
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


@app.command(name="place")
def place_cmd(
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


@app.command(name="resolve")
def resolve_cmd(
    name: str = typer.Argument(..., help="Target name (catalog ID, Messier, folk alias)."),
) -> None:
    """Resolve a target name (catalog ID or folk alias) to a Target or TargetGroup."""
    try:
        res = resolve_target(name)
    except TargetNotFoundError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if isinstance(res, TargetGroup):
        typer.echo(f"Group: {res.name} ({len(res.members)} members)")
        for m in res.members:
            assert isinstance(m, DeepSkyTarget)
            typer.echo(
                f"  - {m.canonical_id} ({m.name}) {m.subtype}"
                + (f" mag {m.magnitude_v:.1f}" if m.magnitude_v is not None else "")
            )
    elif isinstance(res, DeepSkyTarget):
        typer.echo(f"Single: {name}")
        typer.echo(f"  Canonical ID: {res.canonical_id}")
        typer.echo(f"  Type: {res.type}")
        typer.echo(f"  Subtype: {res.subtype}")
        if res.constellation is not None:
            typer.echo(f"  Constellation: {res.constellation}")
        if res.magnitude_v is not None:
            typer.echo(f"  Mag: {res.magnitude_v}")
        if res.angular_size_major_arcmin is not None:
            minor = res.angular_size_minor_arcmin
            pa = res.position_angle_deg
            if minor is not None and pa is not None:
                typer.echo(
                    f"  Size: {res.angular_size_major_arcmin:.1f}' x {minor:.1f}'"
                    f" @ PA {pa:.1f} deg"
                )
            elif minor is not None:
                typer.echo(
                    f"  Size: {res.angular_size_major_arcmin:.1f}' x {minor:.1f}'"
                )
            else:
                typer.echo(f"  Size: {res.angular_size_major_arcmin:.1f}'")
        typer.echo(f"  RA/Dec: {res.ra_deg} deg, {res.dec_deg} deg")
    else:
        # SolarTarget, LunarTarget, PlanetaryTarget
        typer.echo(f"Single: {res.name}")
        typer.echo(f"  Type: {res.type}")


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
        if isinstance(target_obj, TargetGroup):
            raise ValueError(
                f"Target {target!r} resolved to a group ({target_obj.name!r}). "
                "Use 'nadir frame-group' for multi-member folk groups."
            )
        target_pos = compute_target_position(target_obj, location, observed_at)
    except (ValueError, NotImplementedError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    frame_desc = compose_frame(target_pos, equipment, seeing_arcsec=seeing)
    svg = render_svg(frame_desc)

    typer.echo(f"Target:    {target_obj.name}")
    # DSO-specific fields
    if isinstance(target_obj, DeepSkyTarget):
        typer.echo(f"Canonical ID: {target_obj.canonical_id}")
        typer.echo(f"Subtype:   {target_obj.subtype}")
        if target_obj.magnitude_v is not None:
            typer.echo(f"Mag:       {target_obj.magnitude_v:.1f}")
        # Size line: major x minor' @ PA deg
        if target_obj.angular_size_major_arcmin is not None:
            minor = target_obj.angular_size_minor_arcmin
            pa = target_obj.position_angle_deg
            if minor is not None and pa is not None:
                typer.echo(
                    f"Size:      {target_obj.angular_size_major_arcmin:.1f}"
                    f"x{minor:.1f}' @ PA {pa:.0f} deg"
                )
            elif minor is not None:
                typer.echo(
                    f"Size:      {target_obj.angular_size_major_arcmin:.1f}"
                    f"x{minor:.1f}'"
                )
            else:
                typer.echo(f"Size:      {target_obj.angular_size_major_arcmin:.1f}'")
    typer.echo(
        f"Location:  {location.name} "
        f"({location.latitude:.4f}°, {location.longitude:.4f}°, "
        f"{location.elevation_m:.0f} m)"
    )
    typer.echo(f"When:      {observed_at.isoformat()}")
    typer.echo(f"Alt:       {target_pos.altitude_deg:.2f}°")
    typer.echo(f"Az:        {target_pos.azimuth_deg:.2f}°")
    if target_pos.airmass is not None:
        typer.echo(f"Airmass:   {target_pos.airmass:.2f}")
    else:
        typer.echo("Airmass:   N/A (below horizon)")
    typer.echo(
        f"FOV:       {frame_desc.fov_width_deg:.3f} x "
        f"{frame_desc.fov_height_deg:.3f} deg"
    )
    typer.echo(f"Scale:     {frame_desc.image_scale_arcsec_per_px:.3f} arcsec/px")
    typer.echo(f"Sampling:  {frame_desc.sampling.verdict}")
    fit = {True: "yes", False: "no", None: "unknown (missing angular size)"}
    typer.echo(f"Fits:      {fit[frame_desc.target_fits_in_frame]} (90% short-side test)")
    rotation = frame_desc.rotation_fit
    if rotation is not None:
        typer.echo(f"Catalog ellipse at best rotation, no margin: {fit[rotation.fits]}")
        if rotation.angle_to_width_deg is not None:
            typer.echo(f"Major axis to sensor width: {rotation.angle_to_width_deg:.2f} deg")
            pa = rotation.sensor_width_pa_deg
            typer.echo("Sensor width PA: " + ("unknown" if pa is None else f"{pa:.2f} deg E of N"))

    if out is not None:
        out.write_text(svg, encoding="utf-8")
        typer.echo(f"\nSVG written to {out}")
    else:
        typer.echo("")
        typer.echo(svg)


@app.command(name="frame-group")
def frame_group(
    group: str = typer.Option(
        ..., "--group", help="Folk name of the group, e.g. 'Leo Triplet'."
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
    """Compose a framing description for a folk-name group (e.g. 'Leo Triplet')."""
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

    # Resolve the alias
    alias = lookup_alias(group)
    if alias is None:
        typer.echo(f"Error: Alias '{group}' not found.", err=True)
        raise typer.Exit(code=1)
    if len(alias.members) == 1:
        typer.echo(
            f"Error: '{group}' is a single-target alias. Use 'nadir frame' instead.",
            err=True,
        )
        raise typer.Exit(code=1)

    members = tuple(target_from_opennc(oid) for oid in alias.members)
    group_obj = TargetGroup(name=alias.display_name, members=members)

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

    gp = compute_group_position(group_obj, location, observed_at)
    desc = compose_group_frame(gp, equipment, seeing_arcsec=seeing)
    svg = render_svg(desc)

    typer.echo(f"Group:     {group_obj.name}")
    typer.echo("Members:")
    for mpos in gp.members:
        mt = mpos.target
        assert isinstance(mt, DeepSkyTarget)
        parts = [f"  · {mt.canonical_id}"]
        if mt.name != mt.canonical_id:
            parts.append(f"({mt.name})")
        parts.append(f"— {mt.subtype}")
        if mt.magnitude_v is not None:
            parts.append(f"mag {mt.magnitude_v:.1f}")
        if mt.angular_size_major_arcmin is not None:
            major = mt.angular_size_major_arcmin
            minor = mt.angular_size_minor_arcmin
            if minor is not None:
                parts.append(f"size {major:.1f}x{minor:.1f}'")
            else:
                parts.append(f"size {major:.1f}'")
        typer.echo(" ".join(parts))

    centroid_ra, centroid_dec = group_obj.centroid_ra_dec
    bbox_w, bbox_h = desc.group_position.bounding_box_deg
    typer.echo("")
    typer.echo(f"Centroid:  RA {centroid_ra:.2f}° Dec {centroid_dec:.2f}°")
    typer.echo(f"Bounding:  {bbox_w:.2f} x {bbox_h:.2f} deg")
    typer.echo("")
    typer.echo(
        f"Location:  {location.name} "
        f"({location.latitude:.4f}°, {location.longitude:.4f}°, "
        f"{location.elevation_m:.0f} m)"
    )
    typer.echo(f"When:      {observed_at.isoformat()}")
    typer.echo(f"Alt:       {gp.centroid.altitude_deg:.2f}°")
    typer.echo(f"Az:        {gp.centroid.azimuth_deg:.2f}°")
    typer.echo(
        f"FOV:       {desc.fov_width_deg:.3f} x "
        f"{desc.fov_height_deg:.3f} deg"
    )
    group_fits_str = "YES" if desc.group_fits_in_frame else "NO"
    typer.echo(f"Group fits in frame: {group_fits_str}")
    if desc.members_outside_frame:
        typer.echo(f"Members outside frame: {', '.join(desc.members_outside_frame)}")
    typer.echo(f"Scale:     {desc.image_scale_arcsec_per_px:.3f} arcsec/px")
    typer.echo(f"Sampling:  {desc.sampling.verdict}")

    if out is not None:
        out.write_text(svg, encoding="utf-8")
        typer.echo(f"\nSVG written to {out}")
    else:
        typer.echo("")
        typer.echo(svg)


def _parse_dt(value: str, param_name: str) -> datetime:
    """Parse an ISO 8601 datetime string (with or without trailing Z) to UTC-aware datetime."""
    # Python 3.11+ fromisoformat handles 'Z'; normalise for older compatibility.
    normalised = value.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalised)
    except ValueError:
        typer.echo(
            f"Error: '--{param_name}' value {value!r} is not a valid ISO 8601 datetime.",
            err=True,
        )
        raise typer.Exit(code=2) from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


@app.command(name="target")
def target_cmd(
    name: str = typer.Option(
        ..., "--name", help="Target name (catalog ID, Messier, NGC/IC, or folk alias)."
    ),
    place: str = typer.Option(..., "--place", help="Observer location name."),
    start: str = typer.Option(
        ..., "--start", help="Window start (ISO datetime, UTC e.g. 2026-10-15T19:00:00Z)."
    ),
    end: str = typer.Option(..., "--end", help="Window end (ISO datetime, UTC)."),
    min_altitude_deg: float = typer.Option(
        30.0, "--min-altitude", help="Minimum altitude for visibility minutes."
    ),
) -> None:
    """Show observability summary for a target over a time window."""
    start_dt = _parse_dt(start, "start")
    end_dt = _parse_dt(end, "end")

    try:
        location = asyncio.run(_places.resolve_place(place))
    except FeedError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    try:
        resolved = resolve_target(name)
    except (KeyError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    win = TimeWindow(start=start_dt, end=end_dt)
    resp = compute_target_observability(resolved, location, win, None, min_altitude_deg)

    # Header line: describe the target type.
    if isinstance(resolved, TargetGroup):
        typer.echo(f"Target: {resolved.name} (group, {len(resolved.members)} members)")
    elif isinstance(resolved, DeepSkyTarget):
        typer.echo(f"Target: {resolved.name} ({resolved.canonical_id})")
    else:
        typer.echo(f"Target: {resolved.name}")

    typer.echo(f"Window: {win.start.isoformat()} -> {win.end.isoformat()}")
    typer.echo(f"Above {min_altitude_deg:.0f} deg: {resp.minutes_above_min_altitude} minutes")
    typer.echo(f"Max altitude: {resp.max_altitude_deg:.1f} deg")
    if resp.culmination_time is not None:
        typer.echo(f"Culmination: {resp.culmination_time.isoformat()}")
    moon_sep_str = (
        f"{resp.moon_separation_at_culmination_deg:.1f} deg"
        if resp.moon_separation_at_culmination_deg is not None
        else "N/A"
    )
    typer.echo(f"Moon sep: {moon_sep_str}")
    typer.echo(f"Rating: {resp.rating}")


@app.command(name="eclipse")
def eclipse_cmd(
    date: str = typer.Option(..., "--date", help="UTC date in YYYY-MM-DD format."),
    location: list[str] | None = typer.Option(  # noqa: B008
        None, "--location", help="Saved location slug. Repeat to compare sites."
    ),
    place: str | None = typer.Option(None, "--place", help="Place name to geocode."),
    lat: float | None = typer.Option(None, "--lat", help="Observer latitude in degrees."),
    lon: float | None = typer.Option(None, "--lon", help="Observer longitude in degrees."),
    elevation: float = typer.Option(0.0, "--elevation", help="Elevation in metres."),
    tz: str = typer.Option(
        "UTC", "--tz", help="IANA timezone for displayed times, e.g. Europe/Madrid."
    ),
) -> None:
    """Show local solar-eclipse circumstances or compare saved sites."""
    try:
        when = parse_eclipse_date(date)
        zone = ZoneInfo(tz)
        sites = _eclipse_locations(location or [], place, lat, lon, elevation)
    except (FeedError, KeyError, ValueError, ZoneInfoNotFoundError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if len(sites) == 1:
        _print_eclipse_detail(compute_eclipse_circumstances(sites[0], when), zone)
        return

    typer.echo(f"Eclipse of {date} — {len(sites)} candidate sites\n")
    for entry in rank_sites(sites, when):
        circumstances = entry.circumstances
        low_horizon = (
            " [LOW HORIZON]"
            if circumstances.is_visible
            and circumstances.maximum.sun_altitude_deg < 15
            else ""
        )
        typer.echo(
            f"{entry.rank}. {circumstances.location.name:<28} "
            f"{circumstances.headline}{low_horizon}   "
            f"(Sun {circumstances.maximum.sun_altitude_deg:.1f}° alt, "
            f"az {circumstances.maximum.sun_azimuth_deg:.0f}°)"
        )
    typer.echo("\nPlanning-grade geometry only; verify path-edge calls against")
    typer.echo("an authoritative Besselian-elements source.")
    typer.echo("Real horizon obstructions are not modeled; inspect the western horizon.")


def _eclipse_locations(
    slugs: list[str],
    place: str | None,
    lat: float | None,
    lon: float | None,
    elevation: float,
) -> list[Location]:
    explicit_coordinates = lat is not None or lon is not None
    if sum((bool(slugs), place is not None, explicit_coordinates)) > 1:
        raise ValueError("--location, --place and --lat/--lon are mutually exclusive")
    if slugs:
        return [resolve_location_only(slug) for slug in slugs]
    if place is not None:
        return [asyncio.run(_places.resolve_place(place))]
    if explicit_coordinates:
        if lat is None or lon is None:
            raise ValueError("--lat and --lon must be given together")
        return [
            Location(
                name=f"({lat:.4f}, {lon:.4f})",
                latitude=lat,
                longitude=lon,
                elevation_m=elevation,
            )
        ]
    return [resolve_location_only(None)]


def _print_eclipse_detail(
    circumstances: EclipseCircumstances, zone: ZoneInfo
) -> None:
    def stamp(contact: EclipseContact) -> str:
        return contact.when.astimezone(zone).strftime("%H:%M:%S")

    location = circumstances.location
    typer.echo(
        f"Site:      {location.name} "
        f"({location.latitude:.4f}°, {location.longitude:.4f}°, "
        f"{location.elevation_m:.0f} m)"
    )
    typer.echo(f"Verdict:   {circumstances.headline}")
    typer.echo(
        f"Magnitude: {circumstances.magnitude:.4f}   "
        f"Obscuration: {circumstances.obscuration * 100:.2f}%"
    )
    typer.echo("")

    rows = (
        ("C1  first contact", circumstances.first_contact),
        ("C2  totality begins", circumstances.second_contact),
        ("MAX maximum", circumstances.maximum),
        ("C3  totality ends", circumstances.third_contact),
        ("C4  last contact", circumstances.fourth_contact),
    )
    typer.echo(f"{'':21} {zone!s:<16} {'Sun alt':>8}  {'Sun az':>7}")
    for label, contact in rows:
        if contact is not None:
            typer.echo(
                f"{label:<21} {stamp(contact):<16} "
                f"{contact.sun_altitude_deg:>7.2f}°  "
                f"{contact.sun_azimuth_deg:>6.1f}°"
            )

    if not circumstances.is_visible:
        typer.echo("\nWarning: the geometric eclipse maximum is below the horizon here.")
    elif circumstances.maximum.sun_altitude_deg < 15:
        typer.echo(
            f"\nWarning: the Sun is only "
            f"{circumstances.maximum.sun_altitude_deg:.1f}° up at maximum, "
            f"bearing {circumstances.maximum.sun_azimuth_deg:.0f}°."
        )
        typer.echo("         Manually verify an unobstructed horizon in that direction.")
    if (
        circumstances.is_visible
        and circumstances.central_duration_s is not None
        and circumstances.central_duration_s < 60
    ):
        typer.echo("Warning: under a minute of central phase is close to a path edge;")
        typer.echo("         verify against an authoritative Besselian-elements source.")


if __name__ == "__main__":
    app()
