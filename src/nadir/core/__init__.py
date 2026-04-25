"""Pure domain logic for Nadir. No I/O, no network, deterministic."""

from __future__ import annotations

from nadir.core.imaging import (
    SamplingResult,
    check_sampling,
    compute_fov,
    compute_image_scale,
)

__all__ = [
    "SamplingResult",
    "check_sampling",
    "compute_fov",
    "compute_image_scale",
]
