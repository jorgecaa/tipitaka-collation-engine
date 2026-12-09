# Pipeline and module map

The full documentation index is in [`docs/index.md`](docs/index.md); the detailed
pipeline is in [`docs/pipeline.md`](docs/pipeline.md) and the module reference in
[`docs/modules.md`](docs/modules.md). This page is the concise technical map.

This document describes the path from the six source files to the TEI edition,
and identifies the module that performs each step. It also states what the
build exposes and what remains inside the engine.

```
fetch
  └─ data/raw/*
       └─ collate.texts()
            ├─ pali_norm.document()  → source readers
            ├─ VRI span, PTS/BJT windows, Thai/Khmer pages, Mᵉ segments
            └─ pali_norm.normalize() → six normalised texts
                 └─ collate.variantes()
                      ├─ witness gate (vocabulary overlap)
                      ├─ _for_collation()
                      ├─ _join_divisions() → sandhi_engine
                      ├─ trim_window()
                      ├─ blocks()
                      ├─ colony.swarm() / expansion
                      ├─ _collate() per block
                      │    └─ CollateX table
                      ├─ _junta_ms()
                      ├─ _note_exceptions()
                      ├─ _coherence()
                      ├─ _with_concord()
                      └─ Variant objects
                           ├─ tei.write() → build/sn56.11.xml
                           └─ report.publish() → build/REPORT.md,
                                03-alignment.tsv, 04-variants.*,
                                00-provenance.json
```

## 1. Sources

`src/tipitaka_collation_engine/fetch.py` downloads the files pinned in `sources.lock.json`, checks
each SHA-256 and writes `data/raw/`. BJT is transliterated from Sinhala to roman
with `foureditions.sources.pali_script.to_roman`; the derived file is checked
against its own hash. The Cambodian volume is copied from `data/local/khmer/`.
The fetch manifest `data/manifests/provenance.json` is written here; the build
copies it to `build/00-provenance.json` (and to `build/sn1/00-provenance.json`
for the volume).

## 2. Extraction and normalisation

`src/tipitaka_collation_engine/collation.py::run()` calls `foureditions.alignment.collate.texts()`.

| Step | Module / function | Output |
|---|---|---|
| Read VRI paragraph span | `sources/vri.py`, `collate._vri_span` | raw VRI passage |
| Read Thai lines | `sources/se.py::_body_of`, `_se_pages` | raw Thai text and pages |
| Read Khmer lines/pages | `sources/ke.py::_body_of`, `sheets_of` | raw Khmer text and pages |
| Read PTS pages | `sources/pts.py`, `sources/gretil.py` | PTS page text |
| Read BJT pages | `sources/bjt.py` | BJT page text |
| Read Mᵉ segments | `sources/ms.py::link`, `segments`, `span` | segment text |
| Normalise | `alignment/pali_norm.py::normalize` | six normalised texts |
| Assemble | `alignment/pali_norm.py::document`, `collate.texts` | `txt` dict |

`texts()` also receives `sheets`, the per-page or per-segment pieces used later
to cite readings. The build publishes the final normalised texts in
`build/02-normalized/` and the starting extracts in `build/01-sources/`.

## 3. Collation

`collate.variantes()` is the main function. Its stages are:

| Stage | Function | What it does |
|---|---|---|
| Witness gate | `collate.gate_score` (`pali_norm.vocabulary_overlap`) | discards a witness whose reference does not identify the passage; below the threshold it is measured again with its word divisions joined to the base's |
| Collation form | `collate._for_collation` | removes punctuation and unifies the sequence used for comparison |
| Word division | `collate._join_divisions`, `_by_sandhi` | joins or splits words to match the base; uses the sandhi splitter last |
| Window | `collate.trim_window` | cuts the page window to the base span |
| Blocks | `collate.blocks` | splits long spans at shared anchors |
| Abbreviation spans | `collate.colony.swarm`, `alignment/expansion.py` | locates `pe…` spans |
| Marks | `collate.base_marks`, `witness_marks`, `abbreviate_after` | records abbreviation positions |
| Per-block collation | `collate._collate` | builds the CollateX table and the `Variant` objects |
| Merge Mᵉ | `collate._junta_ms` | joins the separate Mahāsaṅgīti collation |
| Concordance | `collate._with_concord` | records which witnesses read the lemma |

Inside `_collate`, the table is built by CollateX:

```python
col = Collation()
col.add_plain_witness("Be", base_txt)
for siglum, text in prepared.items():
    col.add_witness({"id": siglum, "tokens": _tokens(text)})
table = collate(col, output="json")
```

The table is read by columns; a cell may contain a run of words, not necessarily
one word. The engine then merges orphan cells, classifies additions and
omissions, moves marks, checks coverage, absorbs class-b silences, applies the
transposition rule, and produces `Variant(position, base, readings, ...)`. The
criteria and constants of each rule are tabulated in
[`docs/pipeline.md` §5](docs/pipeline.md#5-per-block-collation); the trace
records their application in `05-engine/08-decisions.jsonl`.

The compiled aligner is selected only when its accelerator is compiled and
`FOUREDITIONS_ALINEADOR=c` is set; otherwise the Python aligner above runs. The
standalone CLI sets the variable by default.

`src/tipitaka_collation_engine/collation.py::variant_rows()` flattens those objects into the table in
`build/04-variants.tsv`; `build/04-variants.json` keeps the full dictionary.

## 4. TEI and report

- `src/tipitaka_collation_engine/tei.py` places each `<app>` where its lemma stands. The base text is
  the normalised VRI; the lemma is removed from the running text and written
  inside `<lem>`. Omissions use `<gap reason="omitted"/>`.
- `src/tipitaka_collation_engine/report.py` writes the step-by-step report, `03-alignment.tsv`, the
  TSV/JSON apparatus and the provenance copy.

## 5. What the trace exposes

`src/tipitaka_collation_engine/trace.py` wraps the engine functions during one run without changing
their behaviour. It writes `build/05-engine/`:

| Artifact | Stage |
|---|---|
| `00-gate.tsv` | overlap score for each witness, as printed and with its divisions joined where the first falls short, and its admission |
| `01-collation-form/` | text after `_for_collation` for each edition |
| `02-windows.tsv` | words before/after `trim_window` |
| `03-blocks.tsv` | blocks returned by `blocks()` |
| `04-collate-calls.tsv` | each `_collate` call, witnesses and variant count |
| `05-prepared/` | exact texts passed to `_collate` |
| `06-alignment/` | CollateX tables for those calls |
| `07-diagnostics.json` | engine diagnostics |
| `08-decisions.jsonl` | per-rule changes to rows and readings |

The trace is deliberately non-invasive: it calls the original function and
records arguments/results. It does not rewrite `collate.py`.

## 6. Module map

| Path | Role |
|---|---|
| `src/tipitaka_collation_engine/fetch.py` | download, hash verification, BJT transliteration |
| `src/tipitaka_collation_engine/workspace.py` | reduced unit table and single-volume GRETIL setup |
| `src/tipitaka_collation_engine/collation.py` | calls `texts`/`variantes`, direct alignment, flattened variants |
| `src/tipitaka_collation_engine/trace.py` | stage tracing and `05-engine/` artifacts |
| `src/tipitaka_collation_engine/tei.py` | TEI writer |
| `src/tipitaka_collation_engine/report.py` | report and intermediate tables |
| `src/tipitaka_collation_engine/volume.py` | whole-volume orchestrator and volume report |
| `src/foureditions/alignment/collate.py` | collation orchestration |
| `src/foureditions/alignment/pali_norm.py` | normalisation and `document()` |
| `src/foureditions/alignment/colony.py` | abbreviation-span walk |
| `src/foureditions/alignment/expansion.py` | expansion-based span location |
| `src/foureditions/alignment/anchors.py` | block anchors |
| `src/foureditions/sources/vri.py` | VRI reader |
| `src/foureditions/sources/se.py` | Thai reader |
| `src/foureditions/sources/ke.py` | Khmer reader |
| `src/foureditions/sources/pts.py`, `gretil.py` | PTS/GRETIL reader |
| `src/foureditions/sources/bjt.py` | Buddha Jayanti reader |
| `src/foureditions/sources/ms.py` | Mahāsaṅgīti reader |
| `src/foureditions/apparatus/sigla.py` | sigla composition |
| `src/sandhi_engine/` | bundled sandhi splitter |
| `src/collatex/` | vendored CollateX |

## 7. Volume test (SN I)

`src/tipitaka_collation_engine/volume.py` runs the same engine over the 271 units of SN I
(`s0301m`, Thai 15, Khmer 29/30, BJT `sn-1*`, GRETIL `samyu1`, Mᵉ `sn1.*`).
For every unit it calls `collation.run_unit()`, appends one
`<div type="sutta">` to a single TEI document and writes compact metrics to
`build/sn1/units.tsv`. It also writes `build/sn1/00-provenance.json` (copy of
`data/manifests/provenance-sn1.json`), `04-variants.tsv` and `REPORT.md`. One
unit —by default SN 1.20, 691 words and 70 raw variants— also
gets a full engine trace under `build/sn1/05-engine/`.

The volume test catches per-unit errors and continues, so a failure is reported
in `units.tsv` and `REPORT.md` instead of stopping the run.

## 8. Limits

- The trace captures function boundaries and the row/variant rules that move or
  remove text; predicates internal to the row loop remain aggregate counts in
  `07-diagnostics.json`.
- The compiled aligner is active only when the accelerator is compiled and
  `FOUREDITIONS_ALINEADOR=c` is set; `ALIGN_IN_C` alone does not switch it on.
  The CLI sets the variable by default; without compiled accelerators the pure
  Python path runs.
- Trace files are diagnostic, not part of the edition. `build/sn56.11.xml` is
  produced from the same `Variant` objects, not from the trace.
- The engine retains upstream field names such as `lectura` or `quiet`; the
  exported TSV uses the public sigla, while the JSON keeps those field names.
