"""Refresh the bundled OpenNGC catalog CSV.

Downloads the latest NGC.csv and addendum.csv from the upstream OpenNGC
repository (https://github.com/mattiaverga/OpenNGC), normalises every row
into the ``nadir.data.opennc`` schema, and writes the result to
``src/nadir/data/opennc/opennc.csv``.

Also updates ``src/nadir/data/opennc/README.md`` with the upstream commit
SHA at capture time, today's UTC date, and entry count.

Upstream column layout (separator ``;``)::

    Name;Type;RA;Dec;Const;MajAx;MinAx;PosAng;B-Mag;V-Mag;...;M;NGC;IC;...

Output CSV columns (comma-separated, UTF-8)::

    canonical_id,aliases,object_type,ra_deg,dec_deg,
    magnitude_v,major_arcmin,minor_arcmin,position_angle_deg,constellation

Usage::

    uv run python scripts/refresh_opennc.py

The script is idempotent and deterministic: running it twice with the same
upstream data produces byte-identical output.

Type-code mapping (upstream ``Type`` → ``DSOSubtype``)::

    G         → galaxy
    OCl       → open_cluster
    GCl       → globular_cluster
    Neb       → emission_nebula   (generic nebula bucketed with emission)
    EmN       → emission_nebula
    HII       → emission_nebula
    PN        → planetary_nebula
    RfN       → reflection_nebula
    DrkN      → dark_nebula
    *Ass      → asterism
    **        → double_star
    *         → other             (single star)
    SNR       → supernova_remnant
    GGroup    → other
    GPair     → other
    GTrpl     → other
    Cl+N      → emission_nebula   (cluster + nebula complex; nebulosity dominates)
    NonEx     → other             (non-existent)
    Nova      → other
    Other     → other
    Dup       -> (skipped - duplicate cross-reference entries)

Canonical ID derivation (v0 — only NGC and IC objects, plus a handful of
Messier-only objects in the addendum)::

    NGC prefix in Name  → "NGC " + int(number)  e.g. "NGC0224" → "NGC 224"
    IC  prefix in Name  → "IC "  + int(number)  e.g. "IC0001"  → "IC 1"
    M   prefix in Name  → "M "   + int(number)  e.g. "M040"    → "M 40"
    Non-NGC/IC, has M#  → "M "   + int(M field) e.g. Mel022+M=045 → "M 45"
    Otherwise           → skipped (no stable NGC/IC/M anchor)
"""

from __future__ import annotations

import contextlib
import csv
import io
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import httpx

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_TIMEOUT_SECONDS = 30.0
_REPO = "mattiaverga/OpenNGC"
_BASE_RAW = f"https://raw.githubusercontent.com/{_REPO}/master/database_files"
_NGC_URL = f"{_BASE_RAW}/NGC.csv"
_ADDENDUM_URL = f"{_BASE_RAW}/addendum.csv"
_GITHUB_API_COMMITS = (
    f"https://api.github.com/repos/{_REPO}/commits"
    "?path=database_files/NGC.csv&per_page=1"
)

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
_OUT_CSV = _REPO_ROOT / "src" / "nadir" / "data" / "opennc" / "opennc.csv"
_OUT_README = _REPO_ROOT / "src" / "nadir" / "data" / "opennc" / "README.md"

# Output CSV field names — must match the loader's expected columns exactly.
_OUT_COLUMNS = [
    "canonical_id",
    "aliases",
    "object_type",
    "ra_deg",
    "dec_deg",
    "magnitude_v",
    "major_arcmin",
    "minor_arcmin",
    "position_angle_deg",
    "constellation",
]

# Upstream header columns we require to be present (schema guard).
_REQUIRED_UPSTREAM_COLUMNS = {
    "Name",
    "Type",
    "RA",
    "Dec",
    "Const",
    "MajAx",
    "MinAx",
    "PosAng",
    "V-Mag",
    "M",
}

# ---------------------------------------------------------------------------
# Type-code → DSOSubtype mapping
# ---------------------------------------------------------------------------

_TYPE_MAP: dict[str, str] = {
    "G": "galaxy",
    "OCl": "open_cluster",
    "GCl": "globular_cluster",
    "Neb": "emission_nebula",
    "EmN": "emission_nebula",
    "HII": "emission_nebula",
    "PN": "planetary_nebula",
    "RfN": "reflection_nebula",
    "DrkN": "dark_nebula",
    "*Ass": "asterism",
    "**": "double_star",
    "*": "other",
    "SNR": "supernova_remnant",
    "GGroup": "other",
    "GPair": "other",
    "GTrpl": "other",
    "Cl+N": "emission_nebula",
    "NonEx": "other",
    "Nova": "other",
    "Other": "other",
}

# Entries with this type are skipped entirely (duplicate cross-references).
_SKIP_TYPES: frozenset[str] = frozenset({"Dup"})


# ---------------------------------------------------------------------------
# Data class for a normalised row
# ---------------------------------------------------------------------------


class _NormalisedRow(NamedTuple):
    canonical_id: str
    aliases: str        # pipe-separated, may be empty
    object_type: str
    ra_deg: str         # decimal degrees, 6 dp
    dec_deg: str        # decimal degrees, 6 dp
    magnitude_v: str    # empty string when unknown
    major_arcmin: str   # empty string when unknown
    minor_arcmin: str   # empty string when unknown
    position_angle_deg: str  # empty string when unknown
    constellation: str  # empty string when unknown


# ---------------------------------------------------------------------------
# Coordinate conversion
# ---------------------------------------------------------------------------


def _ra_to_deg(ra_hms: str) -> float:
    """Convert ``HH:MM:SS.ss`` RA to decimal degrees.

    Formula: degrees = (H + M/60 + S/3600) * 15
    """
    parts = ra_hms.strip().split(":")
    if len(parts) != 3:
        raise ValueError(f"unexpected RA format: {ra_hms!r}")
    h, m, s = float(parts[0]), float(parts[1]), float(parts[2])
    return (h + m / 60.0 + s / 3600.0) * 15.0


def _dec_to_deg(dec_dms: str) -> float:
    """Convert ``±DD:MM:SS.s`` Dec to decimal degrees.

    Formula: degrees = sign * (D + M/60 + S/3600)
    """
    stripped = dec_dms.strip()
    if stripped.startswith("-"):
        sign = -1.0
        stripped = stripped[1:]
    else:
        sign = 1.0
        if stripped.startswith("+"):
            stripped = stripped[1:]
    parts = stripped.split(":")
    if len(parts) != 3:
        raise ValueError(f"unexpected Dec format: {dec_dms!r}")
    d, m, s = float(parts[0]), float(parts[1]), float(parts[2])
    return sign * (d + m / 60.0 + s / 3600.0)


# ---------------------------------------------------------------------------
# Canonical ID derivation
# ---------------------------------------------------------------------------


def _derive_canonical_id(name: str, m_field: str) -> str | None:
    """Derive a stable canonical ID from upstream Name and M columns.

    Returns:
        A string like ``"NGC 224"``, ``"IC 1"``, or ``"M 45"``, or
        ``None`` if no stable canonical ID can be derived (skip the row).
    """
    name = name.strip()
    m = m_field.strip()

    if name.startswith("NGC"):
        try:
            num = int(name[3:])
        except ValueError:
            return None
        return f"NGC {num}"

    if name.startswith("IC"):
        try:
            num = int(name[2:])
        except ValueError:
            return None
        return f"IC {num}"

    # Addendum entries whose Name IS an M-number (e.g. "M040")
    if name.startswith("M") and name[1:].isdigit():
        try:
            num = int(name[1:])
        except ValueError:
            return None
        return f"M {num}"

    # Addendum entries like "Mel022" that carry an M field (e.g. "045" → M 45)
    if m:
        try:
            num = int(m)
        except ValueError:
            return None
        return f"M {num}"

    return None


# ---------------------------------------------------------------------------
# Row normalisation
# ---------------------------------------------------------------------------


def _fmt_float(value: str, *, dp: int = 6) -> str:
    """Strip and format a float string; return empty string for missing data."""
    v = value.strip()
    if not v:
        return ""
    try:
        return f"{float(v):.{dp}f}"
    except ValueError:
        return ""


def _normalise_row(row: dict[str, str]) -> _NormalisedRow | None:
    """Normalise one upstream row.

    Returns:
        A :class:`_NormalisedRow`, or ``None`` to skip this row.

    Raises:
        ValueError: If required coordinate fields are missing or malformed.
    """
    obj_type_raw = row["Type"].strip()

    # Skip duplicate cross-reference entries.
    if obj_type_raw in _SKIP_TYPES:
        return None

    canonical_id = _derive_canonical_id(row["Name"], row.get("M", ""))
    if canonical_id is None:
        return None

    # Convert object type, defaulting unknown codes to "other".
    object_type = _TYPE_MAP.get(obj_type_raw, "other")

    # Coordinates — required fields; raise on failure.
    try:
        ra_deg = _ra_to_deg(row["RA"])
        dec_deg = _dec_to_deg(row["Dec"])
    except ValueError as exc:
        raise ValueError(
            f"coordinate parse error for {row['Name']!r}: {exc}"
        ) from exc

    # Build alias string: M field → "M {N}" alias (only for NGC/IC entries).
    m_raw = row.get("M", "").strip()
    aliases: list[str] = []
    if m_raw and (canonical_id.startswith("NGC ") or canonical_id.startswith("IC ")):
        with contextlib.suppress(ValueError):
            aliases.append(f"M {int(m_raw)}")

    return _NormalisedRow(
        canonical_id=canonical_id,
        aliases="|".join(aliases),
        object_type=object_type,
        ra_deg=f"{ra_deg:.6f}",
        dec_deg=f"{dec_deg:.6f}",
        magnitude_v=_fmt_float(row.get("V-Mag", ""), dp=4),
        major_arcmin=_fmt_float(row.get("MajAx", ""), dp=4),
        minor_arcmin=_fmt_float(row.get("MinAx", ""), dp=4),
        position_angle_deg=_fmt_float(row.get("PosAng", ""), dp=1),
        constellation=row.get("Const", "").strip(),
    )


# ---------------------------------------------------------------------------
# Upstream fetch helpers
# ---------------------------------------------------------------------------


def _fetch_text(client: httpx.Client, url: str) -> str:
    response = client.get(url)
    response.raise_for_status()
    return response.text


def _fetch_commit_sha(client: httpx.Client) -> str:
    """Return the latest upstream commit SHA for the database files.

    Falls back to ``"unknown"`` if the GitHub API is unreachable or rate-limited.
    """
    try:
        response = client.get(_GITHUB_API_COMMITS, timeout=10.0)
        response.raise_for_status()
        data = response.json()
        if isinstance(data, list) and data:
            return str(data[0]["sha"])
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        print(f"  [warn] could not fetch commit SHA: {exc}", file=sys.stderr)
    return "unknown"


# ---------------------------------------------------------------------------
# CSV parsing
# ---------------------------------------------------------------------------


def _parse_upstream_csv(text: str, source: str) -> list[dict[str, str]]:
    """Parse an upstream CSV (semicolon-delimited) and validate the header."""
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    if reader.fieldnames is None:
        raise ValueError(f"{source}: CSV has no headers")
    actual_columns = set(reader.fieldnames)
    missing = _REQUIRED_UPSTREAM_COLUMNS - actual_columns
    if missing:
        raise ValueError(
            f"{source}: upstream schema drift — missing columns: {sorted(missing)}"
        )
    return list(reader)


# ---------------------------------------------------------------------------
# Main logic
# ---------------------------------------------------------------------------


def _process_rows(rows: list[dict[str, str]]) -> list[_NormalisedRow]:
    """Normalise a list of upstream rows, skipping ineligible entries."""
    normalised: list[_NormalisedRow] = []
    skipped_no_id = 0
    skipped_dup = 0
    errors = 0
    unknown_types: dict[str, int] = {}

    for row in rows:
        obj_type_raw = row.get("Type", "").strip()
        if obj_type_raw in _SKIP_TYPES:
            skipped_dup += 1
            continue
        if obj_type_raw not in _TYPE_MAP:
            unknown_types[obj_type_raw] = unknown_types.get(obj_type_raw, 0) + 1
        try:
            result = _normalise_row(row)
        except ValueError as exc:
            print(f"  [warn] skipping {row.get('Name','?')!r}: {exc}", file=sys.stderr)
            errors += 1
            continue
        if result is None:
            skipped_no_id += 1
            continue
        normalised.append(result)

    if skipped_no_id:
        print(f"  Skipped {skipped_no_id} rows (no NGC/IC/M canonical ID)")
    if skipped_dup:
        print(f"  Skipped {skipped_dup} Dup (duplicate cross-reference) rows")
    if errors:
        print(f"  Skipped {errors} rows (coordinate parse errors)")
    if unknown_types:
        total = sum(unknown_types.values())
        print(
            f"  [warn] {total} unknown Type code(s), all mapped to 'other':",
            file=sys.stderr,
        )
        for code in sorted(unknown_types):
            print(f"    {code!r}: {unknown_types[code]} entries", file=sys.stderr)
    return normalised


def _dedup_and_sort(rows: list[_NormalisedRow]) -> list[_NormalisedRow]:
    """Deduplicate by canonical_id (first occurrence wins) and sort stably."""
    seen: set[str] = set()
    unique: list[_NormalisedRow] = []
    for row in rows:
        if row.canonical_id not in seen:
            seen.add(row.canonical_id)
            unique.append(row)

    # Sort key: object family (NGC / IC / M) then integer number
    def _sort_key(r: _NormalisedRow) -> tuple[int, int]:
        cid = r.canonical_id
        if cid.startswith("NGC "):
            return (0, int(cid[4:]))
        if cid.startswith("IC "):
            return (1, int(cid[3:]))
        if cid.startswith("M "):
            return (2, int(cid[2:]))
        return (3, 0)

    unique.sort(key=_sort_key)
    return unique


def _write_csv(rows: list[_NormalisedRow], out_path: Path) -> None:
    """Write normalised rows to the output CSV (comma-delimited, UTF-8)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(_OUT_COLUMNS)
        for row in rows:
            writer.writerow(list(row))


def _write_readme(
    out_path: Path, commit_sha: str, capture_date: str, entry_count: int
) -> None:
    """Update the OpenNGC data README with capture metadata."""
    content = f"""\
# OpenNGC Data

Bundled snapshot of the [OpenNGC](https://github.com/mattiaverga/OpenNGC)
catalog, normalised into the `nadir.data.opennc` schema.

## Capture metadata

| Field           | Value                                      |
|-----------------|--------------------------------------------|
| Upstream commit | `{commit_sha}`                             |
| Capture date    | {capture_date} (UTC)                       |
| Entries         | {entry_count:,}                            |
| Source files    | `database_files/NGC.csv` + `addendum.csv`  |

## Refresh

To re-capture the latest upstream data:

```bash
uv run python scripts/refresh_opennc.py
```

## License

Data from OpenNGC is licensed under **CC BY-SA 4.0**.
See [`src/nadir/data/LICENSE-OPENNGC.txt`](../../../../LICENSE-OPENNGC.txt)
for the full license text, and
[`THIRD_PARTY_LICENSES.md`](../../../../THIRD_PARTY_LICENSES.md)
for attribution.
"""
    out_path.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> int:
    capture_dt = datetime.now(UTC)
    capture_date = capture_dt.strftime("%Y-%m-%d")

    print("Fetching upstream OpenNGC commit SHA...")
    with httpx.Client(timeout=_TIMEOUT_SECONDS) as client:
        commit_sha = _fetch_commit_sha(client)
        print(f"  Upstream commit: {commit_sha}")

        print("Downloading NGC.csv...")
        try:
            ngc_text = _fetch_text(client, _NGC_URL)
        except httpx.HTTPError as exc:
            print(f"  [error] failed to download NGC.csv: {exc}", file=sys.stderr)
            return 1
        print(f"  Downloaded {len(ngc_text):,} bytes")

        print("Downloading addendum.csv...")
        try:
            addendum_text = _fetch_text(client, _ADDENDUM_URL)
        except httpx.HTTPError as exc:
            print(f"  [error] failed to download addendum.csv: {exc}", file=sys.stderr)
            return 1
        print(f"  Downloaded {len(addendum_text):,} bytes")

    print("Parsing NGC.csv...")
    try:
        ngc_rows = _parse_upstream_csv(ngc_text, "NGC.csv")
    except ValueError as exc:
        print(f"  [error] {exc}", file=sys.stderr)
        return 1
    print(f"  Parsed {len(ngc_rows):,} rows")

    print("Parsing addendum.csv...")
    try:
        addendum_rows = _parse_upstream_csv(addendum_text, "addendum.csv")
    except ValueError as exc:
        print(f"  [error] {exc}", file=sys.stderr)
        return 1
    print(f"  Parsed {len(addendum_rows):,} rows")

    print("Normalising NGC.csv rows...")
    ngc_normalised = _process_rows(ngc_rows)
    print(f"  {len(ngc_normalised):,} entries retained")

    print("Normalising addendum.csv rows...")
    addendum_normalised = _process_rows(addendum_rows)
    print(f"  {len(addendum_normalised):,} entries retained")

    combined = ngc_normalised + addendum_normalised
    print(f"Deduplicating and sorting {len(combined):,} combined entries...")
    final_rows = _dedup_and_sort(combined)
    print(f"  {len(final_rows):,} unique entries after dedup")

    if not final_rows:
        print("[error] no entries produced — aborting", file=sys.stderr)
        return 1

    print(f"Writing {_OUT_CSV} ...")
    _write_csv(final_rows, _OUT_CSV)
    size_kb = _OUT_CSV.stat().st_size / 1024
    rel_out = _OUT_CSV.relative_to(_REPO_ROOT)
    print(f"  Written: {rel_out}  ({size_kb:.1f} KB, {len(final_rows):,} entries)")

    print(f"Updating {_OUT_README} ...")
    _write_readme(_OUT_README, commit_sha, capture_date, len(final_rows))
    print(f"  Updated: {_OUT_README.relative_to(_REPO_ROOT)}")

    print(f"\nDone. {len(final_rows):,} entries written to {_OUT_CSV.relative_to(_REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
