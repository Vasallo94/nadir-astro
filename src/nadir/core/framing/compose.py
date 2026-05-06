"""Compose a TargetPosition with Equipment into a full FrameDescription."""

from __future__ import annotations

from datetime import UTC, datetime

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.schemas import FrameDescription
from nadir.core.imaging import check_sampling, compute_fov, compute_image_scale
from nadir.core.schemas import Equipment

_TARGET_FIT_MARGIN: float = 0.9  # claim "fits" only when target uses < 90% of FOV


def compose_frame(
    target_position: TargetPosition,
    equipment: Equipment,
    *,
    seeing_arcsec: float = 2.0,
) -> FrameDescription:
    """Compose a target position with equipment FOV and a sampling verdict.

    Args:
        target_position: Output of ``compute_target_position``.
        equipment: Telescope + camera + Barlow stack.
        seeing_arcsec: Expected FWHM seeing for the sampling check. Defaults
            to 2.0 (typical Madrid sky); will become a fed-in value once the
            seeing forecast feed (Sprint 2.5+) lands.

    Returns:
        A frozen :class:`FrameDescription`.
    """
    focal = equipment.effective_focal_mm
    scale = compute_image_scale(focal, equipment.pixel_um)
    fov_w_deg, fov_h_deg = compute_fov(
        focal, equipment.sensor_width_mm, equipment.sensor_height_mm
    )
    sampling = check_sampling(scale, expected_seeing_arcsec=seeing_arcsec)

    # angular_diameter_arcmin is None for targets without a catalogued size (some
    # DSOs).  When unknown, we conservatively report the target as not fitting in
    # frame rather than crashing or fabricating a number.
    if target_position.angular_diameter_arcmin is not None:
        target_diameter_deg = target_position.angular_diameter_arcmin / 60.0
        target_fits_in_frame = target_diameter_deg < (
            min(fov_w_deg, fov_h_deg) * _TARGET_FIT_MARGIN
        )
    else:
        target_fits_in_frame = False

    return FrameDescription(
        computed_at=datetime.now(UTC),
        location=target_position.location,
        equipment=equipment,
        target_position=target_position,
        image_scale_arcsec_per_px=scale,
        fov_width_deg=fov_w_deg,
        fov_height_deg=fov_h_deg,
        target_fits_in_frame=target_fits_in_frame,
        sampling=sampling,
    )
