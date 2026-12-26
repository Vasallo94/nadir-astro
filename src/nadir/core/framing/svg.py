"""Render a FrameDescription as a deterministic SVG string.

Hand-rolled -- no matplotlib. The SVG is constructed via f-strings with
fixed-precision floats so the output is byte-stable for snapshot testing.
Layout coordinates are computed in arcminutes of sky and projected onto a
600x600 px canvas.
"""

from __future__ import annotations

from datetime import UTC
from html import escape

from nadir.core.framing.schemas import FrameDescription, FrameGroupDescription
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


def render_svg(frame: FrameDescription | FrameGroupDescription) -> str:
    """Render a FrameDescription or FrameGroupDescription as an SVG string.

    For single targets, dispatches on ``frame.target_position.target.type``.
    Handles solar and deep-sky targets. Lunar and planetary targets raise
    NotImplementedError until Sprint 4.

    For group frames (``FrameGroupDescription``), renders all members as
    ellipses with a bounding box and optional FOV-fit banner.
    """
    if isinstance(frame, FrameGroupDescription):
        return _render_group(frame)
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
        f"{pos.observed_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M')} UTC"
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


def _render_dso_ellipse(
    target: DeepSkyTarget, cx: float, cy: float, px_per_arcmin: float,
    *, angle_deg: float | None = None,
) -> str:
    """Return an ``<ellipse>`` SVG element for a single DSO.

    Args:
        target: The deep-sky target with optional angular size data.
        cx: Canvas X coordinate of the ellipse centre (pixels).
        cy: Canvas Y coordinate of the ellipse centre (pixels).
        px_per_arcmin: Scale factor mapping arcminutes to canvas pixels.

    Returns:
        A single ``<ellipse .../>`` line (no trailing newline).
    """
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
    angle = angle_deg if angle_deg is not None else target.position_angle_deg
    rotate_attr = (
        f' transform="rotate({angle:.2f}, {cx:.2f}, {cy:.2f})"'
        if angle is not None
        else ""
    )
    return (
        f'  <ellipse cx="{cx:.2f}" cy="{cy:.2f}" '
        f'rx="{rx:.2f}" ry="{ry:.2f}" '
        f'fill="{color}" opacity="0.6"{rotate_attr}/>'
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

    rotation = frame.rotation_fit
    angle = rotation.angle_to_width_deg if rotation else None
    ellipse_line = _render_dso_ellipse(
        target, _CENTER, _CENTER, px_per_arcmin, angle_deg=angle
    )

    pos = frame.target_position
    location = frame.location

    name_escaped = escape(target.name, quote=False)
    cid_escaped = escape(target.canonical_id, quote=False)
    subtype_label = target.subtype.replace("_", " ")
    if target.angular_size_major_arcmin is None:
        subtype_label += " (size unknown)"
    mag_label = (
        f"Mag: {target.magnitude_v:.1f}" if target.magnitude_v is not None else "Mag: N/A"
    )
    title = (
        f"{name_escaped} ({cid_escaped}) from "
        f"{escape(location.name, quote=False)} at "
        f"{pos.observed_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M')} UTC"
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
    if rotation and angle is not None:
        pa = rotation.sensor_width_pa_deg
        label = "unknown" if pa is None else f"{pa:.2f} deg E of N"
        line_n = (
            f'  <text x="20" y="90" fill="{tc}" {fs14}>'
            f'Best relative angle {angle:.2f} deg | Sensor width PA {label}</text>\n'
        )
        line_e = line_s = line_w = ""

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {_CANVAS_PX} {_CANVAS_PX}" '
        f'width="{_CANVAS_PX}" height="{_CANVAS_PX}">\n'
        f'  <rect x="0" y="0" width="{_CANVAS_PX}" height="{_CANVAS_PX}" '
        f'fill="{_BG_COLOR}"/>\n'
        f"{ellipse_line}\n"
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


def _render_group(frame: FrameGroupDescription) -> str:
    """Render a folk-name group as member ellipses, bounding box, and FOV rect.

    Layout:
    - Black background.
    - Grey dashed rect: catalog bounding box of the group.
    - Red solid rect: sensor FOV (centred on the group centroid).
    - Member ellipses positioned by their RA/Dec offset from the centroid.
    - Yellow banner when the group bounding box exceeds the FOV.
    - Text labels: group name, member canonical_ids, FOV, scale, alt/az, etc.

    Astronomy orientation convention: North is up (+Dec goes up on canvas),
    East is left (+RA goes left on canvas).
    """
    gp = frame.group_position
    centroid_ra, centroid_dec = gp.group.centroid_ra_dec
    bbox_w_deg, bbox_h_deg = gp.bounding_box_deg

    fov_w_arcmin = frame.fov_width_deg * 60.0
    fov_h_arcmin = frame.fov_height_deg * 60.0

    # Scene scale: fit the larger of (bbox * 1.3) or (FOV * 1.2) in both axes.
    scene_arcmin = max(
        bbox_w_deg * 60.0 * 1.3,
        bbox_h_deg * 60.0 * 1.3,
        fov_w_arcmin * 1.2,
        fov_h_arcmin * 1.2,
    )
    px_per_arcmin = _CANVAS_PX / scene_arcmin

    # Bounding box (dashed grey rect, centred on canvas).
    bbox_w_px = bbox_w_deg * 60.0 * px_per_arcmin
    bbox_h_px = bbox_h_deg * 60.0 * px_per_arcmin
    bbox_x = _CENTER - bbox_w_px / 2.0
    bbox_y = _CENTER - bbox_h_px / 2.0

    # FOV rect (solid red, centred on canvas — centroid is at canvas centre).
    fov_w_px = fov_w_arcmin * px_per_arcmin
    fov_h_px = fov_h_arcmin * px_per_arcmin
    fov_x = _CENTER - fov_w_px / 2.0
    fov_y = _CENTER - fov_h_px / 2.0

    # Member ellipses: position each by its RA/Dec offset from the centroid.
    # Astronomy convention: +RA (east) goes left; +Dec (north) goes up.
    member_lines: list[str] = []
    member_label_lines: list[str] = []
    for m in gp.members:
        target = m.target
        assert isinstance(target, DeepSkyTarget)
        delta_ra_deg = target.ra_deg - centroid_ra
        delta_dec_deg = target.dec_deg - centroid_dec
        # East is left (negate RA offset), North is up (negate Dec for canvas Y).
        member_cx = _CENTER - delta_ra_deg * 60.0 * px_per_arcmin
        member_cy = _CENTER - delta_dec_deg * 60.0 * px_per_arcmin
        member_lines.append(_render_dso_ellipse(target, member_cx, member_cy, px_per_arcmin))
        # Label just above each ellipse.
        label_y = member_cy - 8.0
        member_label_lines.append(
            f'  <text x="{member_cx:.2f}" y="{label_y:.2f}" '
            f'fill="{_TEXT_COLOR}" font-size="11" text-anchor="middle">'
            f'{escape(target.canonical_id, quote=False)}</text>'
        )

    # Optional yellow banner when group exceeds FOV.
    _banner_yellow = "#ffd700"
    banner_lines: list[str] = []
    if not frame.group_fits_in_frame:
        banner_text = (
            f"Group exceeds FOV ({bbox_w_deg:.2f}° vs {frame.fov_width_deg:.2f}°)"
        )
        banner_lines = [
            f'  <rect x="0" y="0" width="{_CANVAS_PX}" height="30" fill="{_banner_yellow}"/>',
            f'  <text x="10" y="20" font-family="sans-serif" font-size="14" fill="#000000">'
            f'{banner_text}</text>',
        ]

    # Group name and member list label.
    group_name_escaped = escape(gp.group.name, quote=False)
    member_ids = ", ".join(
        escape(m.target.canonical_id, quote=False)  # type: ignore[union-attr]
        for m in gp.members
    )
    centroid_pos = gp.centroid
    location = gp.location

    title = (
        f"{group_name_escaped} from "
        f"{escape(location.name, quote=False)} at "
        f"{centroid_pos.observed_at.astimezone(UTC).strftime('%Y-%m-%d %H:%M')} UTC"
    )
    members_label = f"Members: {member_ids}"
    fov_label = f"FOV: {frame.fov_width_deg:.3f} x {frame.fov_height_deg:.3f} deg"
    scale_label = f"Scale: {frame.image_scale_arcsec_per_px:.3f} arcsec/px"
    alt_label = f"Alt: {centroid_pos.altitude_deg:.1f} deg"
    az_label = f"Az: {centroid_pos.azimuth_deg:.1f} deg"
    airmass_label = (
        f"Airmass: {centroid_pos.airmass:.2f}"
        if centroid_pos.airmass is not None
        else "Airmass: N/A"
    )
    sampling_label = f"Sampling: {frame.sampling.verdict}"

    tc = _TEXT_COLOR
    fs14 = 'font-size="14"'
    fs16 = 'font-size="16"'
    cxs = f"{_CENTER:.0f}"
    cy_e = f"{_CENTER:.0f}"
    bottom = _CANVAS_PX

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {_CANVAS_PX} {_CANVAS_PX}" '
        f'width="{_CANVAS_PX}" height="{_CANVAS_PX}">',
        f'  <rect x="0" y="0" width="{_CANVAS_PX}" height="{_CANVAS_PX}" '
        f'fill="{_BG_COLOR}"/>',
        # Bounding box (grey dashed).
        f'  <rect x="{bbox_x:.2f}" y="{bbox_y:.2f}" '
        f'width="{bbox_w_px:.2f}" height="{bbox_h_px:.2f}" '
        f'fill="none" stroke="#888888" stroke-width="1" stroke-dasharray="5,5"/>',
        # FOV (solid red).
        f'  <rect x="{fov_x:.2f}" y="{fov_y:.2f}" '
        f'width="{fov_w_px:.2f}" height="{fov_h_px:.2f}" '
        f'fill="none" stroke="{_FOV_STROKE}" stroke-width="2"/>',
        # Member ellipses.
        *member_lines,
        # Member labels.
        *member_label_lines,
        # Compass labels.
        f'  <text x="{cxs}" y="20" fill="{tc}" {fs14} text-anchor="middle">N</text>',
        f'  <text x="{_CANVAS_PX - 12:.0f}" y="{cy_e}" fill="{tc}" {fs14}'
        f' text-anchor="end">E</text>',
        f'  <text x="{cxs}" y="{bottom - 6:.0f}" fill="{tc}" {fs14} text-anchor="middle">S</text>',
        f'  <text x="14" y="{cy_e}" fill="{tc}" {fs14}>W</text>',
        # Metadata labels.
        f'  <text x="20" y="30" fill="{tc}" {fs16}>{title}</text>',
        f'  <text x="20" y="50" fill="{tc}" {fs14}>{members_label}</text>',
        f'  <text x="20" y="{bottom - 110:.0f}" fill="{tc}" {fs14}>{fov_label}</text>',
        f'  <text x="20" y="{bottom - 90:.0f}" fill="{tc}" {fs14}>{scale_label}</text>',
        f'  <text x="20" y="{bottom - 70:.0f}" fill="{tc}" {fs14}>{alt_label}</text>',
        f'  <text x="20" y="{bottom - 50:.0f}" fill="{tc}" {fs14}>{az_label}</text>',
        f'  <text x="20" y="{bottom - 30:.0f}" fill="{tc}" {fs14}>{airmass_label}</text>',
        f'  <text x="20" y="{bottom - 10:.0f}" fill="{tc}" {fs14}>{sampling_label}</text>',
        # Optional FOV warning banner (drawn on top so it's always visible).
        *banner_lines,
        "</svg>",
    ]
    return "\n".join(lines) + "\n"
