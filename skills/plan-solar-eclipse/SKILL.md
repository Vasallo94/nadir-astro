---
name: plan-solar-eclipse
description: Prepare or compare sites for a solar eclipse with Nadir when the user asks about eclipse contacts, totality duration, site choice, solar framing, equipment, horizon risk, weather, or an observing checklist.
license: MIT
compatibility: Requires the bundled Nadir MCP server. Authoritative path-edge validation and current weather may require external sources available to the host.
---

# Plan a solar-eclipse session

Treat Nadir's eclipse output as planning-grade geometry, not a Besselian-elements prediction. Never present a geometric overlap below the horizon as observable, and never use Nadir alone to commit to a site near the path edge.

## Workflow

1. Read `nadir://docs/capabilities`, `nadir://docs/profile-usage`, `nadir://user/profile`, and the saved locations relevant to the request.
2. Resolve the observing date and candidate sites. Use the default location only when the user is not asking for a comparison.
3. Call `nadir_eclipse_circumstances` once with all candidate sites.
4. Exclude `is_visible=false` sites from recommendations while retaining them in the explanation as geometric, non-observable results.
5. Compare visible sites using:
   - total versus partial phase;
   - Sun altitude and azimuth at maximum;
   - central duration;
   - first and last visible contact timing.
6. Mark maximum altitude below 15 degrees as a low-horizon risk. Ask about real obstructions in that azimuth; Nadir currently models only the geometric horizon.
7. If a site is near the totality edge, has less than roughly 60 seconds of central phase, or materially changes the travel decision, cross-check it against an authoritative Besselian-elements source. State the source and any disagreement.
8. Check current cloud and weather information near the event when the host has a suitable source. Keep weather evidence separate from eclipse geometry and state forecast age.
9. If the user provides or has a default imaging setup, call `nadir_compose_frame` for the Sun at maximum. Confirm whether the full disk fits and whether the proposed Barlow or reducer is appropriate.
10. Produce a short operational checklist, including safe solar filtration. Never imply that an H-alpha telescope, camera filter, ND filter, or eclipse glasses can be substituted for a certified front-aperture solar filter unless the equipment is explicitly designed for solar use.

## Output

Return:

- a ranked site table with local time and explicit timezone;
- C1, C2, maximum, C3, and C4 where applicable;
- totality or obscuration, Sun altitude, and azimuth;
- path-edge, horizon, and weather warnings;
- framing verdict for the selected setup;
- primary site, fallback site, and a go/no-go checklist.

Keep uncertainty visible. Weather, local terrain, traffic, access permissions, and the lunar limb can matter more than a few extra calculated seconds.
