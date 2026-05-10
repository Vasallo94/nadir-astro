"""Render a FrameDescription as a deterministic SVG string.

Hand-rolled -- no matplotlib. The SVG is constructed via f-strings with
fixed-precision floats so the output is byte-stable for snapshot testing.
Layout coordinates are computed in arcminutes of sky and projected onto a
600x600 px canvas.
"""

from __future__ import annotations

from html import escape

from nadir.core.framing.schemas import FrameDescription
from nadir.core.schemas import DeepSkyTarget, SolarTarget

_CANVAS_PX: int = 600
_CENTER: float = _CANVAS_PX / 2.0
_BG_COLOR: str = "#0a0a1a"
_SUN_COLOR: str = "#ffb000"
_FOV_STROKE: str = "#ff3030"
_TEXT_COLOR: str = "#ffffff"
_BANNER_COLOR: str = "#ff8080"

_DSO_COLOR_BY_SUBTYPE: dict[str, str] = {
    "galaxy": "#dadada",
    "emission_nebula": "#ff7070",
    "planetary_nebula": "#70ff90",
    "globular_cluster": "#a0a0ff",
    "open_cluster": "#80c0ff",
    "reflection_nebula": "#a0c0ff",
    "dark_nebula": "#202020",
    "supernova_remnant": "#ffd070",
    "double_star": "#ffffff",
    "asterism": "#ffffe0",
    "other": "#cccccc",
}


def render_svg(frame: FrameDescription) -> str:
    """Render a FrameDescription as an SVG string.

    Dispatches on ``frame.target_position.target.type``. Handles solar and
    deep-sky targets. Lunar and planetary targets raise NotImplementedError
    until Sprint 4.
    """
    target = frame.target_position.target
    if isinstance(target, SolarTarget):
        return _render_solar(frame)
    if isinstance(target, DeepSkyTarget):
        return _render_dso(frame)
    raise NotImplementedError(
        f"SVG rendering for target.type={target.type!r} arrives in "
        f"Sprint 4 (lunar / planetary)."
    )


def _render_solar(frame: FrameDescription) -> str:
    # The solar code path always populates angular_diameter_arcmin; guard here
    # so mypy strict mode is satisfied and a regression produces a clear error.
    if frame.target_position.angular_diameter_arcmin is None:
        raise ValueError(
            "angular_diameter_arcmin must not be None for solar SVG rendering"
        )
    target_diameter_arcmin: float = frame.target_position.angular_diameter_arcmin
    fov_w_arcmin = frame.fov_width_deg * 60.0
    fov_h_arcmin = frame.fov_height_deg * 60.0

    scene_arcmin = max(
        target_diameter_arcmin * 1.5,
        fov_w_arcmin * 1.2,
        fov_h_arcmin * 1.2,
    )
    px_per_arcmin = _CANVAS_PX / scene_arcmin

    sun_radius_px = (target_diameter_arcmin / 2.0) * px_per_arcmin
    fov_w_px = fov_w_arcmin * px_per_arcmin
    fov_h_px = fov_h_arcmin * px_per_arcmin
    fov_x = _CENTER - fov_w_px / 2.0
    fov_y = _CENTER - fov_h_px / 2.0

    pos = frame.target_position
    location = frame.location
    title = (
        f"Sun from {escape(location.name, quote=False)} at "
        f"{pos.observed_at.strftime('%Y-%m-%d %H:%M')} UTC"
    )
    fov_label = (
        f"FOV: {frame.fov_width_deg:.3f} x {frame.fov_height_deg:.3f} deg"
    )
    scale_label = f"Scale: {frame.image_scale_arcsec_per_px:.3f} arcsec/px"
    alt_label = f"Alt: {pos.altitude_deg:.1f} deg"
    az_label = f"Az: {pos.azimuth_deg:.1f} deg"
    airmass_label = (
        f"Airmass: {pos.airmass:.2f}" if pos.airmass is not None else "Airmass: N/A"
    )
    sampling_label = f"Sampling: {frame.sampling.verdict}"

    banner = ""
    if pos.altitude_deg <= 0:
        banner = (
            f'  <text x="{_CENTER:.2f}" y="60" fill="{_BANNER_COLOR}" '
            f'font-size="20" text-anchor="middle">'
            f"Sun is below horizon (alt = {pos.altitude_deg:.1f} deg)"
            f"</text>\n"
        )

    tc = _TEXT_COLOR
    fs14 = 'font-size="14"'
    fs16 = 'font-size="16"'
    cx = f"{_CENTER:.0f}"
    cy_e = f"{_CENTER:.0f}"
    bottom = _CANVAS_PX

    line_fov = (
        f'  <text x="20" y="{bottom - 110:.0f}" fill="{tc}" {fs14}>'
        f"{fov_label}</text>\n"
    )
    line_scale = (
        f'  <text x="20" y="{bottom - 90:.0f}" fill="{tc}" {fs14}>'
        f"{scale_label}</text>\n"
    )
    line_alt = (
        f'  <text x="20" y="{bottom - 70:.0f}" fill="{tc}" {fs14}>'
        f"{alt_label}</text>\n"
    )
    line_az = (
        f'  <text x="20" y="{bottom - 50:.0f}" fill="{tc}" {fs14}>'
        f"{az_label}</text>\n"
    )
    line_airmass = (
        f'  <text x="20" y="{bottom - 30:.0f}" fill="{tc}" {fs14}>'
        f"{airmass_label}</text>\n"
    )
    line_sampling = (
        f'  <text x="20" y="{bottom - 10:.0f}" fill="{tc}" {fs14}>'
        f"{sampling_label}</text>\n"
    )
    line_n = (
        f'  <text x="{cx}" y="20" fill="{tc}" {fs14}'
        f' text-anchor="middle">N</text>\n'
    )
    line_e = (
        f'  <text x="{_CANVAS_PX - 12:.0f}" y="{cy_e}" fill="{tc}" {fs14}'
        f' text-anchor="end">E</text>\n'
    )
    line_s = (
        f'  <text x="{cx}" y="{bottom - 6:.0f}" fill="{tc}" {fs14}'
        f' text-anchor="middle">S</text>\n'
    )
    line_w = f'  <text x="14" y="{cy_e}" fill="{tc}" {fs14}>W</text>\n'

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {_CANVAS_PX} {_CANVAS_PX}" '
        f'width="{_CANVAS_PX}" height="{_CANVAS_PX}">\n'
        f'  <rect x="0" y="0" width="{_CANVAS_PX}" height="{_CANVAS_PX}" '
        f'fill="{_BG_COLOR}"/>\n'
        f'  <circle cx="{_CENTER:.2f}" cy="{_CENTER:.2f}" '
        f'r="{sun_radius_px:.2f}" fill="{_SUN_COLOR}"/>\n'
        f'  <rect x="{fov_x:.2f}" y="{fov_y:.2f}" '
        f'width="{fov_w_px:.2f}" height="{fov_h_px:.2f}" '
        f'fill="none" stroke="{_FOV_STROKE}" stroke-width="2"/>\n'
        f'  <text x="20" y="30" fill="{tc}" {fs16}>{title}</text>\n'
        f"{line_fov}"
        f"{line_scale}"
        f"{line_alt}"
        f"{line_az}"
        f"{line_airmass}"
        f"{line_sampling}"
        f"{line_n}"
        f"{line_e}"
        f"{line_s}"
        f"{line_w}"
        f"{banner}"
        f"</svg>\n"
    )


def _render_dso(frame: FrameDescription) -> str:
    """Render a deep-sky target as an oriented ellipse on a dark field."""
    target = frame.target_position.target
    assert isinstance(target, DeepSkyTarget)

    fov_w_arcmin = frame.fov_width_deg * 60.0
    fov_h_arcmin = frame.fov_height_deg * 60.0

    # Scene scale: zoom to the target or the FOV, whichever is larger.
    bbox_arcmin = target.angular_size_major_arcmin or fov_w_arcmin
    scene_arcmin = max(bbox_arcmin * 1.3, fov_w_arcmin * 1.2, fov_h_arcmin * 1.2)
    px_per_arcmin = _CANVAS_PX / scene_arcmin

    fov_w_px = fov_w_arcmin * px_per_arcmin
    fov_h_px = fov_h_arcmin * px_per_arcmin
    fov_x = _CENTER - fov_w_px / 2.0
    fov_y = _CENTER - fov_h_px / 2.0

    # Ellipse radii.
    if target.angular_size_major_arcmin is not None:
        rx = target.angular_size_major_arcmin / 2.0 * px_per_arcmin
        minor = (
            target.angular_size_minor_arcmin
            if target.angular_size_minor_arcmin is not None
            else target.angular_size_major_arcmin
        )
        ry = minor / 2.0 * px_per_arcmin
    else:
        rx = ry = 5.0  # tiny placeholder when no size is catalogued

    color = _DSO_COLOR_BY_SUBTYPE.get(target.subtype, _DSO_COLOR_BY_SUBTYPE["other"])
    rotate_attr = (
        f' transform="rotate({target.position_angle_deg:.2f}, {_CENTER:.2f}, {_CENTER:.2f})"'
        if target.position_angle_deg is not None
        else ""
    )

    pos = frame.target_position
    location = frame.location

    name_escaped = escape(target.name, quote=False)
    cid_escaped = escape(target.canonical_id, quote=False)
    subtype_label = target.subtype.replace("_", " ")
    mag_label = (
        f"Mag: {target.magnitude_v:.1f}" if target.magnitude_v is not None else "Mag: N/A"
    )
    title = (
        f"{name_escaped} ({cid_escaped}) from "
        f"{escape(location.name, quote=False)} at "
        f"{pos.observed_at.strftime('%Y-%m-%d %H:%M')} UTC"
    )
    fov_label = f"FOV: {frame.fov_width_deg:.3f} x {frame.fov_height_deg:.3f} deg"
    scale_label = f"Scale: {frame.image_scale_arcsec_per_px:.3f} arcsec/px"
    alt_label = f"Alt: {pos.altitude_deg:.1f} deg"
    az_label = f"Az: {pos.azimuth_deg:.1f} deg"
    airmass_label = (
        f"Airmass: {pos.airmass:.2f}" if pos.airmass is not None else "Airmass: N/A"
    )
    sampling_label = f"Sampling: {frame.sampling.verdict}"

    tc = _TEXT_COLOR
    fs14 = 'font-size="14"'
    fs16 = 'font-size="16"'
    cx = f"{_CENTER:.0f}"
    cy_e = f"{_CENTER:.0f}"
    bottom = _CANVAS_PX

    banner = ""
    if pos.altitude_deg <= 0:
        banner = (
            f'  <text x="{_CENTER:.2f}" y="60" fill="{_BANNER_COLOR}" '
            f'font-size="20" text-anchor="middle">'
            f"{name_escaped} is below horizon (alt = {pos.altitude_deg:.1f} deg)"
            f"</text>\n"
        )

    line_subtype = (
        f'  <text x="20" y="50" fill="{tc}" {fs14}>{subtype_label}</text>\n'
    )
    line_mag = (
        f'  <text x="20" y="70" fill="{tc}" {fs14}>{mag_label}</text>\n'
    )
    line_fov = (
        f'  <text x="20" y="{bottom - 110:.0f}" fill="{tc}" {fs14}>'
        f"{fov_label}</text>\n"
    )
    line_scale = (
        f'  <text x="20" y="{bottom - 90:.0f}" fill="{tc}" {fs14}>'
        f"{scale_label}</text>\n"
    )
    line_alt = (
        f'  <text x="20" y="{bottom - 70:.0f}" fill="{tc}" {fs14}>'
        f"{alt_label}</text>\n"
    )
    line_az = (
        f'  <text x="20" y="{bottom - 50:.0f}" fill="{tc}" {fs14}>'
        f"{az_label}</text>\n"
    )
    line_airmass = (
        f'  <text x="20" y="{bottom - 30:.0f}" fill="{tc}" {fs14}>'
        f"{airmass_label}</text>\n"
    )
    line_sampling = (
        f'  <text x="20" y="{bottom - 10:.0f}" fill="{tc}" {fs14}>'
        f"{sampling_label}</text>\n"
    )
    line_n = (
        f'  <text x="{cx}" y="20" fill="{tc}" {fs14}'
        f' text-anchor="middle">N</text>\n'
    )
    line_e = (
        f'  <text x="{_CANVAS_PX - 12:.0f}" y="{cy_e}" fill="{tc}" {fs14}'
        f' text-anchor="end">E</text>\n'
    )
    line_s = (
        f'  <text x="{cx}" y="{bottom - 6:.0f}" fill="{tc}" {fs14}'
        f' text-anchor="middle">S</text>\n'
    )
    line_w = f'  <text x="14" y="{cy_e}" fill="{tc}" {fs14}>W</text>\n'

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {_CANVAS_PX} {_CANVAS_PX}" '
        f'width="{_CANVAS_PX}" height="{_CANVAS_PX}">\n'
        f'  <rect x="0" y="0" width="{_CANVAS_PX}" height="{_CANVAS_PX}" '
        f'fill="{_BG_COLOR}"/>\n'
        f'  <ellipse cx="{_CENTER:.2f}" cy="{_CENTER:.2f}" '
        f'rx="{rx:.2f}" ry="{ry:.2f}" '
        f'fill="{color}" opacity="0.6"{rotate_attr}/>\n'
        f'  <rect x="{fov_x:.2f}" y="{fov_y:.2f}" '
        f'width="{fov_w_px:.2f}" height="{fov_h_px:.2f}" '
        f'fill="none" stroke="{_FOV_STROKE}" stroke-width="2"/>\n'
        f'  <text x="20" y="30" fill="{tc}" {fs16}>{title}</text>\n'
        f"{line_subtype}"
        f"{line_mag}"
        f"{line_fov}"
        f"{line_scale}"
        f"{line_alt}"
        f"{line_az}"
        f"{line_airmass}"
        f"{line_sampling}"
        f"{line_n}"
        f"{line_e}"
        f"{line_s}"
        f"{line_w}"
        f"{banner}"
        f"</svg>\n"
    )
