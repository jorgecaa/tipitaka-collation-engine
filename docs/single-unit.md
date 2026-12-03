# Single-unit build: SN 56.11

The quick target collates **SN 56.11, Dhammacakkappavattanasutta**, across the
six editions.

## Run

```bash
python -m tipitaka_collation_engine all
# or
make all
```

Outputs are written under `build/`.

## Inputs

| Edition | Locator |
|---|---|
| Bᵉ VRI | `s0305m:1081`, VRI paragraph |
| Sᵉ Thai | `19-Samyutta-5.txt:13904-14022` |
| Kᵉ Cambodian | `39-sn11.txt:4522-4681` |
| Eᵉ PTS/GRETIL | pages `S v 420–423` |
| Cᵉ Buddha Jayanti | `sn-5-12:270–273` |
| Mᵉ Mahāsaṅgīti | `sn56.11`, segments |

The full pins are in `sources.lock.json`.

## Expected result

| Metric | Value |
|---|---|
| VRI words in the collation window | 608 |
| VRI words in the XML base | 606 |
| VRI words after `_for_collation` | 604 |
| Published variants | 63 |
| `<app>` elements | 63 |
| `<rdg>` elements | 140 |
| Raw entries from the main `_collate` call | 65 |
| Eᵉ window before trimming | 859 words |
| Cᵉ window before trimming | 657 words |
| Failed units | 0 |

The two-word difference between the 608-word window and the 606-word XML base is
the title of SN 56.12, which the VRI window drags in. The build cuts the title
and excludes its variant. The raw `_collate` count of 65 becomes 63 after the
engine composition and that cutoff.

Mᵉ records no difference in this sutta under the engine; the table shows 0 for
`Ms`.

## Output tree

```text
build/
├── 00-provenance.json
├── 01-sources/
├── 02-normalized/
├── 03-alignment.tsv
├── 04-variants.tsv
├── 04-variants.json
├── 05-engine/
├── sn56.11.xml
└── REPORT.md
```

See [outputs.md](outputs.md) for every column and field.

## Reading the apparatus

In `04-variants.tsv`:

- `start` and `end` are 1-based positions in the collated VRI text;
- `lemma` is the base reading;
- `=` means the witness has no recorded difference at that lemma — not proof
  that it reads exactly the same;
- `om.` means the witness omits the lemma;
- any other value is the witness reading.

Example:

```text
n  start  end  lemma       Be  Se  Ke  Ee         Ce  Ms
1  19     19   sevitabbā   =   =   =   sevittabbā =   =
2  20     21   katame dve  =   =   =   =          om. =
```

The XML represents the same data as inline `<app>` elements. The lemma is inside
`<lem>`; each difference is a `<rdg wit="#Ee">`; an omission uses
`<gap reason="omitted"/>`.

## Engine trace

`build/05-engine/` contains the stages behind `variantes()`:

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

The unit trace shows:

- six admitted witnesses, minimum overlap 0.6916 (Eᵉ), threshold 0.3;
- Eᵉ window 766 → 610 words, 156 trimmed;
- Cᵉ window 641 → 626, 15 trimmed;
- two blocks and two `_collate` calls (main and separate Mᵉ);
- 65 raw entries in the main call.

`08-decisions.jsonl` records each row or reading change with its base-word
range, witness and before/after text. It does not record every predicate inside
the row loop. See [limitations.md](limitations.md).

## Report

`build/REPORT.md` contains the same figures plus the source table, normalization
counts, diagnostics and the complete method. It is generated; do not edit it by
hand.
