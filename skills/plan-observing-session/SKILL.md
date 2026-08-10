---
name: plan-observing-session
description: Plan a practical visual or imaging astronomy session with Nadir when the user asks what to observe, requests a night plan, wants targets ranked, or needs framing and acquisition guidance for a specific night.
license: MIT
compatibility: Requires the bundled Nadir MCP server. Live weather, geocoding, and solar status need network access; astronomy calculations are local.
---

# Plan an observing session

Use Nadir as the source of truth for astronomy calculations, saved equipment, and saved locations. Do not invent site coordinates, gear specifications, target observability, weather, or local times.

## Workflow

1. At the start of the first Nadir workflow in a conversation, read:
   - `nadir://docs/capabilities`
   - `nadir://docs/profile-usage`
   - `nadir://user/profile`
2. Use `entity_counts` from the profile before loading detailed user resources. Load only the relevant resources, normally locations and setups plus their referenced components.
3. Determine:
   - visual or imaging mode;
   - observing date and time window;
   - location;
   - setup or components;
   - target preferences, Moon tolerance, minimum altitude, and desired number of targets.
4. Use saved defaults silently when they exist. Ask one focused question when a required default or time window is missing. Never invent a slug.
5. If the destination is a place name rather than a saved location, call `nadir_resolve_place` before planning.
6. Call `nadir_build_session_plan` for the composed recommendation. Use `nadir_get_night_overview`, `nadir_rank_targets`, or `nadir_target_observability` when the user requests deeper comparison or explanation.
7. For imaging finalists, use the acquisition recommendation already included in the session plan or call `nadir_recommend_acquisition` for a specific target and duration.
8. Call `nadir_compose_frame` or `nadir_compose_frame_group` for the final target when framing affects the decision. Present the returned SVG or visual resource when the host supports it.
9. Convert UTC timestamps to civil time only when the site's timezone is known. Show the timezone explicitly; otherwise keep UTC.

## Output

Return a concise operational plan containing:

- site, date, mode, setup, and timezone;
- darkness and Moon summary;
- ordered target slots with local or explicitly UTC times;
- acquisition settings for imaging;
- framing verdict for the primary target;
- weather limitations and one fallback target or fallback plan.

Separate measured or calculated facts from recommendations. If live weather is unavailable or outside forecast range, say so rather than substituting climatology.

## Profile capture

Answer the observing request before offering to save newly mentioned gear or locations. Offer at most one profile follow-up at a time and follow `nadir://docs/profile-usage` for confirmation and defaults.
