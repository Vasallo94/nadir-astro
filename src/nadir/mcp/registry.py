"""Nadir MCP registry."""

from __future__ import annotations

from fastmcp import FastMCP

# Sent to every client on connection. Hosts may show nothing else before the
# first question, and some truncate long text, so keep each block short.
INTRODUCTION = """\
Nadir helps people plan astronomy: what to observe, when, and whether it fits
their equipment. It covers the Sun and the night sky, by eye or with a camera,
from anywhere on Earth. It calculates and recommends. It does not control
telescopes or take pictures. Planets, comets and the Moon are not available as
targets, so do not offer them.

SAFETY: Nadir cannot verify solar filters. Whenever someone plans to look at or
photograph the Sun, say first that every telescope, finder, camera lens and pair
of binoculars needs a certified solar filter over its front. Eclipse glasses
behind optics do not protect. The exception is a dedicated solar telescope, used
exactly as its maker specifies.
"""

_LOCAL_GUIDE = """
Start with the user's question. Nothing has to be registered. Ask only for what
is missing: place, date and local hours, and equipment. Pass them inline with a
UTC offset, or omit place and equipment to use saved defaults.

Nadir can remember observing sites, telescopes, cameras, eyepieces, filters and
setups between sessions, on this computer. After answering, offer once to save
what the user mentioned. Save only if they agree.

- When is something visible, and does it fit? nadir_target_observability
- What should I look at tonight? nadir_build_session_plan, or nadir_rank_targets
  for a list. For beginners set preferences.session_style="showpiece". The
  default searches the whole catalog, including faint, obscure objects.
  Check framing_label first: "too_wide" means tiny in the picture.
- Picture framing with a camera: nadir_compose_frame
- Solar activity now: nadir_get_sun_now. Eclipses: nadir_eclipse_circumstances

Some popular names are missing, mostly southern ones. Retry with the NGC number.
Give times in the user's local time and explain catalog names in plain words.
Say when a forecast is missing. Never present it as clear or bad weather.
"""

mcp: FastMCP = FastMCP("nadir", instructions=INTRODUCTION + _LOCAL_GUIDE)

# ---------------------------------------------------------------------------
# Tool annotation presets
# ---------------------------------------------------------------------------
# Network access and local profile mutations are declared independently.

_OFFLINE_READ_ONLY: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
_ONLINE_READ_ONLY: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}
_OFFLINE_WRITE_ADDITIVE: dict[str, bool] = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
# A save can overwrite an existing entry or allocate a fresh slug on retry.
_OFFLINE_WRITE_DESTRUCTIVE: dict[str, bool] = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": False,
    "openWorldHint": False,
}
