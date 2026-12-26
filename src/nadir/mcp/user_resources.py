"""Nadir MCP user resources."""

from __future__ import annotations

import json
from collections.abc import Mapping
from textwrap import dedent
from typing import Any

from pydantic import BaseModel

from nadir.mcp.registry import (
    mcp,
)
from nadir.profile import store

# ---------------------------------------------------------------------------
# Profile — user/* resources
# ---------------------------------------------------------------------------


def _entries_payload(entries: Mapping[str, BaseModel]) -> str:
    """Build the JSON payload for a user/<entity> resource."""
    return json.dumps(
        {
            "schema_version": store.CURRENT_SCHEMA_VERSION,
            "entries": [e.model_dump(mode="json") for e in entries.values()],
        },
        indent=2,
    )


def _profile_payload() -> dict[str, Any]:
    profile = store.load_profile().model_dump(mode="json")
    entity_counts = {
        "locations": len(store.load_locations()),
        "telescopes": len(store.load_telescopes()),
        "cameras": len(store.load_cameras()),
        "eyepieces": len(store.load_eyepieces()),
        "filters": len(store.load_filters()),
        "setups": len(store.load_setups()),
    }
    defaults = (
        profile["default_location"],
        profile["default_imaging_setup"],
        profile["default_visual_setup"],
    )
    return {
        **profile,
        "is_empty": all(v is None for v in defaults)
        and all(count == 0 for count in entity_counts.values()),
        "entity_counts": entity_counts,
    }


@mcp.resource(
    "nadir://user/profile",
    name="User profile defaults",
    title="User profile defaults",
    description="The user's profile metadata (schema_version + default location/setups).",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_profile_resource() -> str:
    return json.dumps(_profile_payload(), indent=2)


@mcp.resource(
    "nadir://user/locations",
    name="User observing locations",
    title="User observing locations",
    description="List of the user's saved observing sites.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_locations_resource() -> str:
    return _entries_payload(store.load_locations())


@mcp.resource(
    "nadir://user/telescopes",
    name="User telescopes",
    title="User telescopes",
    description="List of the user's saved telescopes.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_telescopes_resource() -> str:
    return _entries_payload(store.load_telescopes())


@mcp.resource(
    "nadir://user/cameras",
    name="User cameras",
    title="User cameras",
    description="List of the user's saved cameras.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_cameras_resource() -> str:
    return _entries_payload(store.load_cameras())


@mcp.resource(
    "nadir://user/eyepieces",
    name="User eyepieces",
    title="User eyepieces",
    description="List of the user's saved eyepieces.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_eyepieces_resource() -> str:
    return _entries_payload(store.load_eyepieces())


@mcp.resource(
    "nadir://user/filters",
    name="User filters",
    title="User filters",
    description="List of the user's saved optical filters.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_filters_resource() -> str:
    return _entries_payload(store.load_filters())


@mcp.resource(
    "nadir://user/setups",
    name="User setups",
    title="User setups",
    description="List of the user's saved gear combinations.",
    mime_type="application/json",
    annotations={"audience": ["assistant"], "priority": 0.95},
)
async def user_setups_resource() -> str:
    return _entries_payload(store.load_setups())


def _profile_usage_markdown() -> str:
    return dedent(
        """
        # How to use the Nadir user profile

        This document is for the AI assistant orchestrating Nadir. Read it once
        per session. Examples below are written in English; translate them to
        whatever language the user is using when speaking with them.

        ## On first session: detecting an empty profile

        Read `nadir://user/profile` at session start. If `is_empty` is true,
        the user is new. Use `entity_counts` when you only need to know
        whether a category already has entries; read the detailed
        `nadir://user/<entity>` resources only when you need the entries.

        Offer onboarding proactively in your first turn, but make it skippable:

        > "It looks like this is your first session with Nadir. Want me to
        >  register your usual observing site and gear now? Otherwise we can
        >  pick it up as we go — I'll ask whenever something comes up."

        ### If the user accepts → guided onboarding
        1. Ask for the observing site. Use coordinates directly when available.
           Confirm the details before calling `nadir_save_location`.
        2. Ask "astrophotography, visual, or both?".
        3. For each active mode: telescope → camera/eyepiece → setup.
        4. Set defaults with `nadir_set_default_*`.
        5. Summarise what was saved.

        ### If the user declines → opportunistic capture
        Answer their current question. Then, whenever profile-worthy facts
        appear in conversation, offer a single targeted follow-up. Rules of
        opportunistic capture:
        - One follow-up at a time. Never bundle.
        - After answering the user's actual request, not before.
        - Skip if the user already declined for this entity this session.
        - After two declines in a session, stop asking until next session.

        | User says… | Offer |
        |---|---|
        | "tonight from Teruel" | "Save Teruel as one of your sites?" |
        | "with my Newton 200/1000" | "Add this telescope to your profile?" |
        | "using the ASI533MM" | "Register this camera in your profile?" |
        | "I'd use the 21mm Ethos" | (same, eyepiece) |
        | "through my L-eXtreme" | "Save that filter to your profile?" |
        | "as I always do" (combo) | "Save this combination as a setup?" |

        ## Pattern: user mentions a known slug → just use it
        Resolve via the resource. Don't call `register_missing`.

        ## Pattern: user mentions an entity you don't recognise
        1. Don't invent slugs.
        2. Keep private site labels local. For a public place name,
           `nadir_register_missing(kind="location", hint=...)` sends the name to
           Nominatim and coordinates to Open-Meteo. Confirm the result.
        3. Other kinds return a local skeleton. Fill in the equipment details.
        4. If unsure about constraints or enum values, call
           `nadir_describe_profile_entry(kind=...)` before asking the user to
           confirm. Common values: telescope `optical_design` includes
           `refractor-apo`, `solar-ha`, `newton`; camera `sensor_type` uses
           `mono`, `osc`, `dslr`, `other`; filter `filter_type` includes
           `broadband`, `dual-band`, `narrowband`, `solar`, `other`.
        5. Show the filled payload in natural language. Ask "save it like this?".
        6. On confirm, call `nadir_save_<kind>(...)`. Use the returned slug onwards.

        ## Pattern: "like my setup but with X different"
        Don't create a new setup. Pass the saved setup as base + inline override:

            nadir_compose_frame(target=..., setup="newton-asi533", barlow=2.0, ...)

        If the user later wants to keep the combo, call `nadir_save_setup`
        explicitly.

        ## Pattern: user asks something without specifying location/setup
        - If `default_location` / `default_<mode>_setup` exists → use silently.
        - Otherwise ask once and offer to set as default with `nadir_set_default_*`.

        ## Pattern: delete something used by a setup
        The remove will fail listing dependent setups. Show the list to the
        user and ask whether to delete those setups too or modify them first.
        Orchestrate explicitly. Never cascade silently.
        """
    ).strip()


@mcp.resource(
    "nadir://docs/profile-usage",
    name="Profile usage guide",
    title="Profile usage guide",
    description="Assistant-facing guide for using the Nadir user profile.",
    mime_type="text/markdown",
    annotations={"audience": ["assistant"], "priority": 1.0},
)
def profile_usage_resource() -> str:
    return _profile_usage_markdown()
