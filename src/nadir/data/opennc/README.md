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

## License

Data from OpenNGC is licensed under **CC BY-SA 4.0**.
See [`src/nadir/data/LICENSE-OPENNGC.txt`](../../../../LICENSE-OPENNGC.txt)
for the full license text, and
[`THIRD_PARTY_LICENSES.md`](../../../../THIRD_PARTY_LICENSES.md)
for attribution.
