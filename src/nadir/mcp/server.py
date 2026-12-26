"""FastMCP server exposing Nadir's astronomy capabilities.

Run with:
    uv run nadir-mcp

Print a client configuration with absolute paths using ``nadir mcp-config``.
Use ``nadir-mcp --check`` to verify installation without opening a listener.

Tool naming
-----------
All MCP tools are exposed under the ``nadir_*`` prefix to avoid collisions when
hosted alongside other MCP servers.  The Python bindings keep their short names
(``frame``, ``resolve_target`` …) for ergonomic in-process imports.
"""

from __future__ import annotations

from fastmcp import FastMCP

from nadir.data.featured import SeasonName
from nadir.mcp.astronomy import (
    compose_frame,
    compose_frame_group,
    field_of_view,
    image_scale,
    resolve_place,
    resolve_target,
    sampling_check,
    sun_now,
)
from nadir.mcp.contracts import (
    FieldOfViewResult,
    FrameGroupWithSvg,
    FrameWithSvg,
    ImageScaleResult,
    PaginatedRankedTargets,
    ResolvedTarget,
    SamplingCheckResult,
)
from nadir.mcp.planning import (
    build_session_plan,
    calibration_gaps,
    eclipse_circumstances,
    night_overview,
    rank_targets,
    recommend_acquisition,
    target_observability,
)
from nadir.mcp.profile_tools import (
    describe_profile_entry,
    register_missing,
    remove_camera,
    remove_eyepiece,
    remove_filter,
    remove_location,
    remove_setup,
    remove_telescope,
    save_camera,
    save_eyepiece,
    save_filter,
    save_location,
    save_setup,
    save_telescope,
    set_default_imaging_setup,
    set_default_location,
    set_default_visual_setup,
)
from nadir.mcp.registry import (
    mcp,
)
from nadir.mcp.resources import (
    aliases_resource,
    capabilities_resource,
    equipment_profile_resource,
    featured_targets_resource,
    night_planning_playbook_resource,
    plan_night_session,
    session_preferences_resource,
    session_request_resource,
)
from nadir.mcp.user_resources import (
    profile_usage_resource,
    user_cameras_resource,
    user_eyepieces_resource,
    user_filters_resource,
    user_locations_resource,
    user_profile_resource,
    user_setups_resource,
    user_telescopes_resource,
)


def main() -> None:
    """Entry point for the ``nadir-mcp`` console script."""
    import argparse
    import os

    parser = argparse.ArgumentParser(description="Run Nadir over MCP.")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--check", action="store_true", help="Check locally without listening.")
    parser.add_argument("--portable", action="store_true", help="Only profile-free tools.")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind address.")
    parser.add_argument("--port", type=int, help="HTTP port (defaults to PORT or 8000).")
    args = parser.parse_args()
    from nadir.mcp.portable import portable

    if args.transport == "stdio":
        server = portable if args.portable else mcp
        if args.check:
            _check(server, "stdio")
            return
        server.run(transport="stdio", show_banner=False)
        return
    from nadir.mcp.remote import MCP_PATH, http_server

    try:
        port = args.port if args.port is not None else int(os.environ.get("PORT", "8000"))
    except ValueError:
        parser.error("Expected PORT to be an integer between 1 and 65535.")
    if not 1 <= port <= 65535:
        parser.error("Expected an HTTP port between 1 and 65535.")
    try:
        server = http_server(args.host, os.environ)
    except ValueError as exc:
        parser.error(str(exc))
    if args.check:
        server.http_app(path=MCP_PATH, stateless_http=True, json_response=True)
        _check(server, "http")
        return
    server.run(
        transport="http", host=args.host, port=port, path=MCP_PATH,
        stateless_http=True, json_response=True, show_banner=False,
    )


def _check(server: FastMCP, transport: str) -> None:
    """Exercise installed resources and tool discovery without starting a service."""
    import asyncio
    import json

    from nadir import __version__
    from nadir.core.targets.catalog import target_from_opennc
    from nadir.data.featured import load_featured

    targets = {name for season in load_featured().values() for name in season}
    for name in targets:
        target_from_opennc(name)
    tools = asyncio.run(server.list_tools())
    print(json.dumps({
        "version": __version__, "transport": transport, "tools": len(tools),
        "featured": len(targets), "oauth_configured": server.auth is not None,
    }))


if __name__ == "__main__":
    main()


# Preserve the public Python entry points while modules register with the shared server.
__all__ = [
    "FieldOfViewResult",
    "FrameGroupWithSvg",
    "FrameWithSvg",
    "ImageScaleResult",
    "PaginatedRankedTargets",
    "ResolvedTarget",
    "SamplingCheckResult",
    "SeasonName",
    "aliases_resource",
    "build_session_plan",
    "calibration_gaps",
    "capabilities_resource",
    "compose_frame",
    "compose_frame_group",
    "describe_profile_entry",
    "eclipse_circumstances",
    "equipment_profile_resource",
    "featured_targets_resource",
    "field_of_view",
    "image_scale",
    "main",
    "mcp",
    "night_overview",
    "night_planning_playbook_resource",
    "plan_night_session",
    "profile_usage_resource",
    "rank_targets",
    "recommend_acquisition",
    "register_missing",
    "remove_camera",
    "remove_eyepiece",
    "remove_filter",
    "remove_location",
    "remove_setup",
    "remove_telescope",
    "resolve_place",
    "resolve_target",
    "sampling_check",
    "save_camera",
    "save_eyepiece",
    "save_filter",
    "save_location",
    "save_setup",
    "save_telescope",
    "session_preferences_resource",
    "session_request_resource",
    "set_default_imaging_setup",
    "set_default_location",
    "set_default_visual_setup",
    "sun_now",
    "target_observability",
    "user_cameras_resource",
    "user_eyepieces_resource",
    "user_filters_resource",
    "user_locations_resource",
    "user_profile_resource",
    "user_setups_resource",
    "user_telescopes_resource",
]
