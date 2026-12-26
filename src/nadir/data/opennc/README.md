# OpenNGC Data

Bundled snapshot of the [OpenNGC](https://github.com/mattiaverga/OpenNGC)
catalog, normalised into the `nadir.data.opennc` schema.

## Capture metadata

| Field           | Value                                      |
|-----------------|--------------------------------------------|
| Upstream commit | `36cb178a0f69dba8bfc03a99c10512831edf1c6b`                             |
| Capture date    | 2026-05-03 (UTC)                       |
| Entries         | 12,577                            |
| Source files    | `database_files/NGC.csv` + `addendum.csv`  |

## Refresh

To re-capture the latest upstream data:

```bash
uv run python scripts/refresh_opennc.py
```

## Supplemental positions

[`supplement.csv`](supplement.csv) supplies three missing entries
without editing the upstream snapshot. The loader prefers existing IDs.
Coordinates are in degrees. Magnitudes and angular sizes of B 33 and NGC 2244
are intentionally blank. Unknown sizes yield a null fit verdict and a marker in SVG output.

- B 33 uses the [Hubble Horsehead field](https://science.nasa.gov/asset/hubble/the-horsehead-nebula/)
  at 05h 40m 58.99s, −02° 27′ 29.99″. This is a pointing reference for the
  dark cloud. IC 434 is the emission nebula behind it.
- NGC 2244 uses the J2000 cluster position in
  [Table 3, Oxford Academic](https://academic.oup.com/view-large/91753484)
  at 06h 31m 55s, +04° 56′ 30″. For the extended Rosette Nebula, the
  name lookup uses NGC 2237 as a representative catalog entry. See the
  [NASA Rosette field](https://science.nasa.gov/image-article/apod-2024-february-14-rosette-deep-field/).
- ESO 056-115 is the Large Magellanic Cloud. Position, V magnitude and size
  are copied from upstream `addendum.csv`, read on 2026-12-26. The capture
  above kept only NGC, IC and Messier objects.

## License

Data from OpenNGC is licensed under **CC BY-SA 4.0**.
See [`src/nadir/data/LICENSE-OPENNGC.txt`](../LICENSE-OPENNGC.txt)
for the full license text, and
[`THIRD_PARTY_LICENSES.md`](../../../../THIRD_PARTY_LICENSES.md)
for attribution.
