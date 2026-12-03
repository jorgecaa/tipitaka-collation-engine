# Whole-volume test: SN I

The volume target collates every unit of **SN I** through the same engine. It is
the stress test for the collation path.

## Run

```bash
python -m tipitaka_collation_engine sn1
# or
make sn1
```

Verification without recollating:

```bash
python -m tipitaka_collation_engine check-sn1
```

## Scope

| Item | Value |
|---|---|
| VRI file | `s0301m` |
| Units | 271 |
| VRI words | 36,413 |
| VRI words in the full windows | 36,935 |
| Published variants | 4,339 |
| Failed units | 0 |
| Reference runtime | about 20 seconds with compiled accelerators |

The unit table includes the 271 SN I rows plus the next row (`SN 12.1`) as a
sentinel. The sentinel bounds the PTS/BJT window of the last unit; it is not
collated.

## Sources

| Edition | Files |
|---|---|
| Bᵉ VRI | `s0301m.mul.xml` |
| Sᵉ Thai | `15-Samyutta-1.txt` |
| Kᵉ Cambodian | `29-sn1.txt`, `30-sn2.txt` |
| Eᵉ PTS/GRETIL | `samyu1ou.htm`, PTS pages of SN I |
| Cᵉ Buddha Jayanti | `sn-1.json`, `sn-1-3.json`, `sn-1-7.json` |
| Mᵉ Mahāsaṅgīti | all 271 units; the lock lists the 162 SN 1 files under `root/pli/ms/sutta/sn/sn1/` and `html/...`, listed in `data/manifests/ms-sn1.sha256` |

Pins and hashes are in `sources-sn1.lock.json`.

## Output tree

```text
build/sn1/
├── 00-provenance.json
├── 01-sources/
├── 04-variants.tsv
├── units.tsv
├── REPORT.md
└── 05-engine/
    └── SN-1-20/
```

This target writes tables, not XML. For the full SN I XML use `regenerate`
(see [cli.md](cli.md)).

## Per-unit table

`units.tsv` has one row per unit and these columns:

| Column | Meaning |
|---|---|
| `unit` | project unit identifier, e.g. `SN 1.20` |
| `title` | Pāli title from the unit table |
| `base_words` | words after title cutoff |
| `window_words` | words in the complete collation window |
| `variants` | published variants for the unit |
| `n_Be` … `n_Ms` | variants in which each witness appears |
| `seconds` | wall-clock time for that unit |
| `status` | `ok` or `error` |
| `error` | exception text when `status=error` |

The volume report shows the first 30 units and the 20 slowest. The full table is
`units.tsv`.

## Complex units in the current run

| Unit | Words | Variants | Notes |
|---|---|---|---|
| SN 1.20 | 689 | 69 | sample unit with the full engine trace; timing includes trace overhead |
| SN 4.25 | 592 | 108 | many readings |
| SN 2.29 | 510 | 123 | many readings |
| SN 3.21 | 605 | 75 | long unit |
| SN 6.10 | 536 | 71 | long unit |

## Trace sample

By default the full trace is published for `SN 1.20`:

```bash
python -m tipitaka_collation_engine sn1 --sample "SN 1.20"
```

The trace contains the same artifacts as the single-unit build:

```text
00-gate.tsv
01-collation-form/
02-windows.tsv
03-blocks.tsv
04-collate-calls.tsv
05-prepared/
06-alignment/
07-diagnostics.json
08-decisions.jsonl
```

Only one unit is traced. Tracing all 271 units would multiply the output and the
runtime.

## Partial runs

```bash
python -m tipitaka_collation_engine sn1 --limit 3
```

This collates the first three units and writes a three-unit `build/sn1/`. The
check expects exactly three units. A partial run overwrites the full
volume output; rerun without `--limit` to restore it.

## Error handling

A unit that raises is recorded in `units.tsv` and `REPORT.md`; the loop
continues. `check-sn1` fails if any row has `status=error`. The current full run
has zero errors.

## Timing and reproducibility

The counts are stable. `seconds`, the provenance
`retrieved` timestamp and the report’s timing line vary between runs, so the
volume output is not byte-identical across runs. The single-unit build is
byte-identical when `fetch` is not rerun.
