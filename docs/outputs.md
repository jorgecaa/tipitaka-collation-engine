# Outputs

All generated files live under `build/`. The directory is ignored by Git.

Generated XML files contain the VRI text and are for non-commercial use only,
with attribution to Vipassana Research Institute. See [`NOTICE.md`](../NOTICE.md).

## Single-unit output

```text
build/
├── 00-provenance.json
├── 01-sources/
│   ├── B-vri.txt
│   ├── C-bjt.txt
│   ├── E-pts.txt
│   ├── K-ke.txt
│   ├── M-ms.txt
│   └── S-se.txt
├── 02-normalized/
│   └── (same six names)
├── 03-alignment.tsv
├── 04-variants.tsv
├── 04-variants.json
├── 05-engine/
│   ├── 00-gate.tsv
│   ├── 01-collation-form/
│   ├── 02-windows.tsv
│   ├── 03-blocks.tsv
│   ├── 04-collate-calls.tsv
│   ├── 05-prepared/
│   ├── 06-alignment/
│   ├── 07-diagnostics.json
│   └── 08-decisions.jsonl
├── sn56.11.xml
└── REPORT.md
```

### `00-provenance.json`

The fetch manifest, copied from `data/manifests/provenance.json`: unit, title,
retrieval time, note, source records and support files. The volume copy is
`build/sn1/00-provenance.json`, copied from
`data/manifests/provenance-sn1.json`. A source record contains:

```json
{
  "id": "vri",
  "source_id": "vri",
  "edition": "vri",
  "siglum": "Bᵉ",
  "name": "VRI / Chaṭṭha Saṅgāyana (Burmese)",
  "url": "https://raw.githubusercontent.com/.../s0305m.mul.xml",
  "commit": "eb6870b1...",
  "commit_date": "2026-11-24T13:13:41Z",
  "sha256": "95300f79...",
  "source_sha256": "95300f79...",
  "bytes": 1720656,
  "dest": "data/raw/vri-xml/s0305m.mul.xml",
  "locator": "s0305m:1081 (VRI paragraph)",
  "license": "Non-commercial use with attribution ...",
  "obtained": "download"
}
```

`source_sha256` is the hash of the downloaded source; `sha256` is the hash of
the file actually used. They differ for BJT (Sinhala source vs transliterated
file) and GRETIL (ZIP vs extracted member).

### `01-sources/`

The starting extracts, before normalisation. Page-cited editions show the
initial page extraction; `02-normalized/` shows the full window that enters the
collation.

### `02-normalized/`

The six sequences passed to the aligner. `qnullq` is the engine sentinel for a
PTS word truncated in the source; it is not Pāli text.

### `03-alignment.tsv`

The direct CollateX table of the normalised texts, before window trimming and
abbreviation rules.

| Column | Meaning |
|---|---|
| `column` | column number |
| `Be`, `Se`, `Ke`, `Ee`, `Ce`, `Ms` | cell text |
| `∅` | gap |
| `…` | placeholder for `qnullq` in the display |

A cell may contain a run of words, not necessarily one word. This table is not
the table used by the final apparatus; see `05-engine/06-alignment/`.

### `04-variants.tsv`

The published apparatus.

| Column | Meaning |
|---|---|
| `n` | row number |
| `start` | 1-based start of the lemma in the collated VRI text |
| `end` | 1-based end of the lemma |
| `lemma` | base reading |
| `Be` … `Ms` | `=` no recorded difference; `om.` omission; otherwise the reading |

`=` is not proof that the witness reads exactly the same; it means the engine
has no supported difference at that lemma.

### `04-variants.json`

The same variants with the full engine fields. See
[glossary.md](glossary.md) for `position`, `base`, `readings`, `lectura`,
`quiet`, `abbreviate`, `reach`, `run`, `citations`, `complete`, `mark`, `page`,
`address`, `concord`, `concord_page`.

### `05-engine/`

Trace of the engine stages. See [pipeline.md](pipeline.md) and
[single-unit.md](single-unit.md).

`07-diagnostics.json` is the engine’s own report; it retains the engine’s field
names, which are partly Spanish.

#### `08-decisions.jsonl`

One JSON object per line, one per rule application that changed a row or a
reading. The trace wraps the engine, so the file records the decision without
altering it. Row-level records have:

| Field | Meaning |
|---|---|
| `call` | `_collate` call, matching `04-collate-calls.tsv` |
| `rule` | `merge_orphans`, `a_correspondences`, `split_order`, `class_b`, `additions`, `pull`, `split_at_mark`, `uncross_at_mark` |
| `changes` | up to 40 changed cells: `row`, `witness`, `base`, `from`/`to` (1-based base-word range), `before`, `after` |
| `changes_total` | number of changed cells before the 40-cell cap |
| `rows_added`, `rows_removed` | rows split or joined by the rule |
| `summary` | rule-specific count, e.g. additions and complete passages |

Variant-level records (`junta_ms`, `note_exceptions`, `coherence`,
`withdraw_truncated`)
carry `position`, `witness`, `before` and `after` in `changes`, and `call` is
`null` because they run after the block calls. `transposition` records `spans`
with the first and last variant position. A change to the `Be` (base) cell is a
row split, not a claim about the base text; `rows_added` confirms it.

The log is not a diagnostic counter: predicates inside the row loop (sandhi,
abbreviation inspection, window surplus) remain aggregate values in
`07-diagnostics.json`.

### `sn56.11.xml`

TEI document. Structure:

```xml
<TEI xmlns="http://www.tei-c.org/ns/1.0">
  <teiHeader>
    <fileDesc>
      <titleStmt>...</titleStmt>
      <publicationStmt>...</publicationStmt>
      <sourceDesc>
        <listWit>
          <witness xml:id="Be" corresp="#src-vri">...</witness>
          ...
        </listWit>
        <bibl xml:id="src-vri">...</bibl>
        ...
      </sourceDesc>
    </fileDesc>
    <encodingDesc>...</encodingDesc>
    <revisionDesc>...</revisionDesc>
  </teiHeader>
  <text>
    <body>
      <div type="sutta" n="SN 56.11">
        <head>Dhammacakkappavattanasuttaṃ</head>
        <p type="collation-base">
          ...
          <app n="19" type="collation">
            <lem>sevitabbā.</lem>
            <rdg wit="#Ee">sevittabbā</rdg>
          </app>
          ...
        </p>
      </div>
    </body>
  </text>
</TEI>
```

The base text is the normalised VRI. `<app>` replaces the lemma in the running
text; `<lem>` carries the lemma; `<rdg>` carries each difference; `<gap
reason="absent"/>` marks an omission.

`display_map_failures` in the build summary is empty when every variant could be
anchored in the punctuated text. If it is not empty, the XML uses the collated
form without punctuation and the report says so.

### `REPORT.md`

Generated report. Do not edit by hand.

## Volume output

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

### `04-variants.tsv`

Same columns as the unit table, plus `unit` as the first column:

```text
unit  n  start  end  lemma  Be  Se  Ke  Ee  Ce  Ms
```

### `units.tsv`

| Column | Meaning |
|---|---|
| `unit` | unit identifier |
| `title` | Pāli title |
| `base_words` | words after title cutoff |
| `window_words` | words in the complete collation window |
| `variants` | published variants |
| `n_Be` … `n_Ms` | variants in which each witness appears |
| `seconds` | wall-clock time for the unit |
| `status` | `ok` or `error` |
| `error` | exception text if the unit failed |

### `REPORT.md`

Totals, source table, first 30 units, slowest 20 units, errors,
trace sample, method and limitations.

## Full SN I output

`python -m tipitaka_collation_engine sn1-full` writes:

```text
build/sn1-full/
└── s0301m.mul.xml
```

This is the full VRI file with the current apparatus (TEI.2, UTF-16). Its `<app>` and `<rdg>` counts follow the
editorial layers of the full workspace and are not fixed to the standalone counts.

### `absent` in the full XML

`silence="absent"` in a `<rdg>` says one thing: the edition does not print the words there. It does
not say why. By the owner's decision (12 December 2026) an abbreviation is written with the same word
as an omission, since what looks like an abbreviation may not be one. The two can still be told apart
where the edition's own mark was found:

| Note | What it says |
|---|---|
| `<app lemma="…">` with `silence="absent"` | the lemma is not there |
| `<app after="…">`, no `lemma`, text «inserts …pe…» | the edition prints its abbreviation mark after that word (`unreliable`: for Eᵉ, also where it prints only dots or «etc.») |

A count of omissions must leave out the notes with `after`. Among the readings marked
`unreliable="true"` in a note with a lemma, some are abbreviations, and the XML does not say which.

### `full` in the full XML

`full` in a `<rdg>` says that the edition writes out a passage the VRI abbreviates with its mark, from
the marked word on.

| Attribute | What it says |
|---|---|
| `full="true"` | the whole passage, with no abbreviation mark of the edition's own |
| `full="partial"` | only part of it: the edition has a mark of its own inside the passage or at its end |
| `full-words` | how many words it writes there, without the marked word |
| `full-from`, `full-to` | the pages where the passage begins and ends, written as in `at` (`dn-1-3:282`, `9:176`, `Kh 15:28`); one is left out when it is not known |

`reading` holds only the beginning: the marked word and three more. The visible text gives the same
beginning and the number of words: `‖ Cᵉ sammāsambuddho vijjācaraṇasampanno sugato lokavidū in full
(1150 words)`, or `in full in part (677 words)`. `raw`, where there is one, copies the whole passage. How many marks of its own a partial passage has is
kept in the collation's record (`extension`), not in the XML.

A passage in full is `unreliable`, with one exception: `full="partial"` in Cᵉ, Sᵉ, Kᵉ and Eᵉ, where the page
bears it out by three routes (`verification/in_full.py`). Mᵉ has not been measured.

Where the edition writes the marked word itself in another form, the word and the passage are two
claims, so the note has two `<rdg>` of that edition: the word, a reading like any other, and the passage,
with `full` and always `unreliable`, in Cᵉ too (AN 7.49: `Eᵉ paṭilīyati ‖ Eᵉ paṭilīyati paṭikuṭati paṭivaṭṭati na in
full (9 words)`). The PDF shows only the word.

### `for` in the full XML

The collation may compare several words together. When an edition is set aside, the note's lemma is
shortened to the words where the remaining editions differ, but the reading set aside still answers to
all the words compared. `for` in its `<rdg>` gives them, and the visible text too:

`‖ Kᵉ sāhuppaññākusalesu (for sādhu paññā kusalesu)`, on the lemma `sādhu`.

It also tells the opposite case. When notes that share a word are joined, an edition may have a reading
on some words of the joined lemma only. The words at either end that it is not known to have are not
written as its own, and `for` gives the ones it answers to:

`‖ Sᵉ sāvatthīnidānaṃ (for sāvatthinidānaṃ)`, on the lemma `maggasuttaṃ sāvatthinidānaṃ`.

Only readings with `unreliable="true"` carry it. Without `for`, the reading answers to the lemma.

## New style output

`regenerate --all` ends by writing it; to make it alone,
`python -m foureditions.apparatus.xml_notes_new_style --write` writes
`build/collated/tipitaka-new_style/`: the 61 files of the published XML with fewer notes
([rules.md](rules.md#11-the-new-style)), and `NEW_STYLE.json`, the count of what was shown and
what was not, by kind. The notes keep their numbers (`n`), so numbers are missing where a note
was removed, and the unit's «N entries» counts those left.

## Build summaries

`python -m tipitaka_collation_engine build` prints JSON with:

- `stats`: variants, base words, per-witness counts;
- `tei`: path, apps, base words, `used_collation_text`, mapping failures;
- `trace`: artifact counts;
- paths to the variants table and report.

`python -m tipitaka_collation_engine sn1` prints JSON with volume, units, errors, variants, words,
seconds, XML, report and TEI summary.
