# /// script
# requires-python = ">=3.12"
# dependencies = ["skyfield==1.55", "skyfield-data==7.0.0"]
# ///
"""Print independent airless reference positions. Run with uv run --script.

Uses the packaged JPL DE421 kernel and Skyfield's built-in timescale.
No Nadir or Astropy imports, online ephemeris lookups or profile reads.
Fixed ICRS coordinates are inputs shared with the catalog, not a catalog check.
"""

import json
from datetime import datetime, timedelta
from importlib.resources import files

from skyfield import almanac
from skyfield.api import Star, load, load_file, wgs84

# Site, latitude, longitude, height in metres, UTC start, fixed target, RA and Dec (deg).
CASES = (
    ("Cape Town", -33.925, 18.424, 0, "2026-12-15T12:00Z", "M 42", 83.818667, -5.389667),
    ("Quito", -0.18, -78.47, 2850, "2026-12-15T17:00Z", "M 45", 56.869167, 24.105278),
    ("Madrid", 40.4168, -3.7038, 667, "2026-10-15T13:00Z", "M 31", 10.684792, 41.269056),
    ("Sydney", -33.8688, 151.2093, 10, "2026-06-15T02:00Z", "NGC 5139", 201.691208, -47.476861),
    ("Kathmandu", 27.7172, 85.324, 1400, "2026-12-15T06:00Z", "M 42", 83.818667, -5.389667),
    ("Chatham", -43.95, -176.55, 0, "2026-12-15T00:00Z", "M 42", 83.818667, -5.389667),
    ("Tromso", 69.6492, 18.9553, 0, "2026-03-19T11:00Z", "M 31", 10.684792, 41.269056),
)


def main() -> None:
    ts = load.timescale(builtin=True)
    eph = load_file(str(files("skyfield_data") / "data" / "de421.bsp"))
    rows = []
    for name, lat, lon, height, start, target, ra, dec in CASES:
        site = wgs84.latlon(lat, lon, elevation_m=height)
        observer = eph["earth"] + site
        noon = datetime.fromisoformat(start)
        midnight = noon + timedelta(hours=12)
        sun = observer.at(ts.from_datetime(noon)).observe(eph["sun"]).apparent()
        night = observer.at(ts.from_datetime(midnight))
        star = night.observe(Star(ra_hours=ra / 15, dec_degrees=dec)).apparent()
        moon = night.observe(eph["moon"]).apparent()
        times, states = almanac.find_discrete(
            ts.from_datetime(noon), ts.from_datetime(noon + timedelta(days=1)),
            almanac.dark_twilight_day(eph, site),
        )
        dusk = next(i for i, state in enumerate(states) if state == 0)
        assert states[dusk + 1] == 1
        crossings, above = almanac.find_discrete(
            ts.from_datetime(noon), ts.from_datetime(noon + timedelta(days=1)),
            almanac.risings_and_settings(eph, eph["sun"], site, horizon_degrees=10),
        )
        assert list(above) == [0, 1]
        rows.append({
            "site": {"name": name, "latitude": lat, "longitude": lon, "elevation_m": height},
            "start": start, "target": target,
            "sun_altaz": [round(x.degrees, 6) for x in sun.altaz()[:2]],
            "target_altaz": [round(x.degrees, 6) for x in star.altaz()[:2]],
            "moon_separation": round(star.separation_from(moon).degrees, 6),
            "dusk": times[dusk].utc_iso(), "dawn": times[dusk + 1].utc_iso(),
            "sun_below_10": crossings[0].utc_iso(), "sun_above_10": crossings[1].utc_iso(),
        })
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
