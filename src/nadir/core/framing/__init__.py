"""Pure framing calculations: composing a target snapshot with equipment FOV."""

from __future__ import annotations

from nadir.core.framing.compose import compose_frame
from nadir.core.framing.schemas import FrameDescription
from nadir.core.framing.svg import render_svg

__all__ = ["FrameDescription", "compose_frame", "render_svg"]
