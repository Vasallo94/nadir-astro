---
name: manage-observing-profile
description: Set up or maintain a Nadir observing profile when the user wants to save, inspect, change, default, or remove observing locations, telescopes, cameras, eyepieces, filters, or equipment setups.
license: MIT
compatibility: Requires the bundled Nadir MCP server. Saving profile data writes to the user's local Nadir configuration directory.
---

# Manage a Nadir observing profile

Profile writes require explicit user confirmation. Never invent specifications, silently overwrite a different entity, or cascade a deletion.

## Start with context

1. Read `nadir://docs/profile-usage` and `nadir://user/profile` once per conversation.
2. Use `entity_counts` to decide which detailed `nadir://user/*` resources are needed.
3. If the profile is empty, offer optional guided onboarding. If the user declines, complete their current task and use opportunistic capture later.

## Add an entity

1. Identify one entity at a time: location, telescope, camera, eyepiece, filter, or setup.
2. If the entity already exists, use its slug rather than creating a duplicate.
3. Call `nadir_register_missing` for an unknown entity.
4. Call `nadir_describe_profile_entry` when enum values or required fields are unclear.
5. Gather missing technical specifications from the user or a reliable source. Do not guess model specifications.
6. Present the normalized payload in natural language and ask for confirmation.
7. Only after confirmation, call the matching `nadir_save_*` tool.
8. Offer to set a default only when that would remove repeated ambiguity.

## Defaults and overrides

- Use `nadir_set_default_location`, `nadir_set_default_imaging_setup`, or `nadir_set_default_visual_setup` only after confirmation.
- For “my usual setup but with X,” pass the saved setup plus an inline override. Do not save a new setup unless the user asks to keep it.

## Removal

1. Call the matching `nadir_remove_*` tool.
2. If dependencies prevent removal, show the dependent setups.
3. Ask whether to modify or remove those setups first.
4. Never cascade silently.

## Output

Summarize exactly what was read or changed, including returned slugs and defaults. Do not expose private coordinates unless they are needed for the user's current task.
