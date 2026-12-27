# Pipeline

This page describes the path from the pinned source files to the TEI edition and
the report. The functions named here are those executed on the pure-Python path,
which runs when no accelerator is compiled. The CLI requests the compiled path
by default; §5 describes it.

## Call graph

```text
fetch / fetch_sn1
  └─ data/raw/*
       └─ tipitaka_collation_engine.collation.run()  or  tipitaka_collation_engine.volume.build()
            └─ collate.texts()
                 ├─ pali_norm.document()
                 │    ├─ sources.vri
                 │    ├─ sources.se
                 │    ├─ sources.ke
                 │    ├─ sources.pts / gretil
                 │    └─ sources.bjt
                 ├─ window assembly for Eᵉ/Cᵉ
                 ├─ sources.ms.link / span / segments
                 └─ pali_norm.normalize()
                      └─ txt: six normalised texts
                           └─ collate.variantes()
                                ├─ witness gate
                                ├─ _for_collation()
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
                                     ├─ tipitaka_collation_engine.tei
                                     └─ tipitaka_collation_engine.report
```

## 1. Fetch and verification

`tipitaka_collation_engine.fetch.fetch()` and `fetch_sn1()` read a lock file, download missing files,
verify SHA-256 and write a provenance manifest. They do not collate.

| Lock | Manifest | Target |
|---|---|---|
| `sources.lock.json` | `data/manifests/provenance.json` | SN 56.11 |
| `sources-sn1.lock.json` | `data/manifests/provenance-sn1.json` | SN I |

BJT is downloaded in Sinhala and transliterated with
`foureditions.sources.pali_script.to_roman`; the derived file has its own hash.
The Mahāsaṅgīti volume is downloaded from a SHA-256 file manifest. The Cambodian
text is copied from `data/local/khmer/`.

## 2. Extraction

`collate.texts(units, index, report, sheets)` builds one unit:

| Edition | Reader | Citation |
|---|---|---|
| Bᵉ | `sources/vri.py` | VRI paragraph |
| Sᵉ | `sources/se.py` | file:lines |
| Kᵉ | `sources/ke.py` | file:lines, page sheets |
| Eᵉ | `sources/pts.py`, `sources/gretil.py` | printed page |
| Cᵉ | `sources/bjt.py` | printed page |
| Mᵉ | `sources/ms.py` | segment |

`_vri_span()` reads from the unit’s paragraph to the next unit’s paragraph.
PTS and BJT are cited by page, so their windows include neighbouring text.
`sheets` keeps the per-page or per-segment pieces used later for citations.
The input format each reader assumes, and the failure mode when a different
digitisation is supplied, are listed in [modules.md](modules.md#reader-assumptions).

Before normalisation, PTS pages pass through `gretil.corrections()`: the approved
entries of `editorial/pts/correcciones-gretil.json` and
`capa-caracteres.json` are applied by volume and page. The schema and the
approval rule are in
[sources.md](sources.md#pts-corrections-and-character-layer). The collation
exceptions in `editorial/cotejo/excepciones-a.json` are applied later, inside
`_a_correspondences()`; their schema is in
[sources.md](sources.md#collation-exceptions).

## 3. Normalisation

`pali_norm.document()` asks each reader for raw text and returns both raw and
normalised forms. `pali_norm.normalize()` unifies:

- case;
- nasal notation (`ṃ`/`ṁ`);
- retroflex consonants and long vowels;
- punctuation and typographic marks;
- word division and joining by elision sandhi;
- abbreviation marks.

The six normalised texts are the input to the aligner. `qnullq` is the engine’s
sentinel for a word truncated in the PTS source; it is not Pāli text.

## 4. Gate and preparation

`collate.variantes()` first checks each witness:

```text
pali_norm.vocabulary_overlap(base, witness)
```

A witness below `WITNESS_THRESHOLD` (0.3 in the current engine) is measured once
more, with its word divisions joined to the base's (`collate.gate_score`). A witness
below the threshold both ways is discarded and reported. The trace's gate table
records both scores (`overlap`, `overlap_joined`) and the admission.

The exact rules and constants are in [rules.md](rules.md). The preparation stages are:

| Stage | Function |
|---|---|
| comparison form | `_for_collation()` |
| word division and sandhi splitter | `_join_divisions()`, `_by_sandhi()` |
| window trim | `trim_window()` |
| block split | `blocks()` |
| abbreviation spans | `colony.swarm()`, `expansion.spans_in_base()` |
| marks | `base_marks()`, `witness_marks()`, `abbreviate_after()` |

## 5. Per-block collation

For each block, `_collate()` builds a CollateX table:

```python
col = Collation()
col.add_plain_witness("Be", base_txt)
for siglum, text in prepared.items():
    col.add_witness({"id": siglum, "tokens": _tokens(text)})
table = collate(col, output="json")
```

The table is read by columns. A cell may contain a run of words, not necessarily
one word. The engine applies these rules before it produces
`Variant(position, base, readings, ...)`:

| Rule | Function and constants | Criterion | Effect |
|---|---|---|---|
| A correspondences | `_a_correspondences`; `A_MAX = 3`, `A_EXCEPTIONS` | stretches of 1–3 base and witness words between exact anchors; entries in `excepciones-a.json` make A abstain on an exact stretch | witness words move to the rows they correspond to, or A abstains and records the reason |
| orphan fusion | `_merge_orphans`; `_ORPHAN_FUSION_THRESHOLD = 0.8` | a baseless cell in a witness is joined to a neighbour when the joined text resembles the base word at least 0.8 and better than the neighbour alone | the half reading becomes one cell; the orphan is emptied |
| split order | `_split_order`; `SPLIT_ORDER_WORDS = 5` | a witness silence plus a baseless group within 5 words whose letters are identical | silence is not printed: it is half of a reordering |
| class-b absorption | `_class_b`; threshold 0.8 | witness text beside its own silence resembles the silent base words as an orphan must to be fused | text becomes the reading; otherwise the silence is suppressed, not printed as `om.` |
| sandhi | `sandhi_only`, `canonical_sandhi` | base and reading are the same sequence with a different word junction | the reading is not printed as a variant |
| abbreviation inspection | `_inspected`, `paradas`, `tramos` | a suspected abbreviation must start at a witness mark; a span is inspected once and all its fragments inherit the result | abbreviation is printed, or the silence remains `om.` and the failed inspection is counted |
| additions | `_additions`; `NEAR_MARK = 5`, `TRANSPOSED_NEIGHBORHOOD = 3`, `EDGE_SURPLUS = 10`, `ZONE_IN_FULL = 40` | baseless witness text at a window edge is discarded; text exactly at a base mark is an `in full` passage; text near a mark is counted; text beside the same witness’s silence is not an addition; the rest is attached to the preceding base row | a reading is attached, or the cell is suppressed and counted |
| mark repositioning | `_pull`, `_part`, `_split_at_mark` (`_SPLIT_MIN = 60`, `_SPLIT_MARGIN = 10`), `_uncross_at_mark` (`_ISLANDS = 12`, `_UNCROSS_ROWS = 4`) | a mark inside a cell is moved to the row of the word it follows; splitting requires resemblance 60 and a 10-point margin; uncrossing requires identical letters and a glued mark | the mark lands on its base row, or the case is counted and left unlocated |
| coverage | `coverage`, `_window_surplus`; `EDGE_SURPLUS = 10` | a witness is inspected between its first and last reading; surplus at a unit boundary is discarded when the reading exceeds ten words and ten times the lemma | no `om.` outside coverage; edge surplus is counted, not printed |
| misalignment | row loop | a reading at least two words longer than its lemma, unless it is an addition or exempt | the reading is removed and counted; the entry disappears if no readings remain |
| transposition | `transposed`; `MINIMUM_TRANSPOSITION = 2` | the same word multiset in a different order across at least two entries | the readings are removed and counted as transposition |
| left out | `left_out.left_out`, `_tell_left_out`; `TELL_LEFT_OUT`, `ORDER_WORDS = 8`, `WORDS = 10`, `BESIDE = 3`, `WIDE = 12`, `LIKE = 0.7` | the texts compared directly once the notes are made: the same words in another order, or a difference between neighbours that agree, that no note tells | a note on all the words that move, in the place of those on a part of them; or a note of the difference |
| Mᵉ merge | `_junta_ms` | exact `(position, lemma)` equality | Mᵉ reading joins the note or remains its own |
| concordance | `_with_concord` | a witness reads the lemma under the verification rule | recorded in `concord` for the table and the report |

`position` is the 1-based end of the lemma in the collated base text. The
orchestration layer derives `start` as `position - len(base.split()) + 1`.

Two optional compiled paths exist. `PREP_IN_C` selects the compiled preparation
helpers whenever their module is present. The compiled aligner needs
`ALIGN_IN_C`, its module, and `FOUREDITIONS_ALINEADOR` not set to
`python`. Without the modules, the Python functions above run. A machine with
the `.so` files therefore takes the C path unless the variable is overridden; the result is intended to be identical and is checked by the
accelerator’s own tests.

When tracing is on, `05-engine/08-decisions.jsonl` records every application of
these row rules that changes a cell or a reading, with the base-word range, the
witness and the before/after text. Predicates internal to the row loop (sandhi,
abbreviation inspection, window surplus) remain counts in
`07-diagnostics.json`.

## 6. Mahāsaṅgīti merge

Mᵉ is collated in a separate two-witness call. The reason is documented in the
engine: adding Mᵉ to the main table shifts the other witnesses’ alignment.
`_junta_ms()` merges Mᵉ readings into notes with the same position and lemma, or
leaves them as their own notes.

## 7. Title cutoff

The VRI paragraph of a unit often ends with the title of the next unit. The
collation runner computes the title’s position in the collated base and:

- cuts the XML base before the title;
- excludes variants whose lemma extends into the title.

The excluded variant is reported in `REPORT.md` with its position and lemma. The
counts before and after the cutoff are both reported where they differ.

## 8. TEI and report

`tipitaka_collation_engine.tei` writes the edition. For each variant it inserts an `<app>` where the
lemma stands, removes the lemma words from the running text and writes them in
`<lem>`. Omissions are `<gap reason="absent"/>`.

`tipitaka_collation_engine.report` writes:

- the source table;
- the step-by-step report;
- `03-alignment.tsv` (the direct CollateX table of the normalised texts);
- `04-variants.tsv` and `04-variants.json`;
- the trace artifacts;
- a copy of the fetch manifest at `build/00-provenance.json`.

The two provenance files are different objects: `data/manifests/provenance.json`
is written by `fetch`, and `build/00-provenance.json` is its copy inside the
build. The volume build does the same for `build/sn1/00-provenance.json`.

`tipitaka_collation_engine.volume` runs the same path over every unit of SN I and appends one
`<div type="sutta">` per unit to a single TEI tree.

## 9. Trace

`tipitaka_collation_engine.trace` wraps `_for_collation`, `trim_window`, `blocks`, `_collate`,
`collatex.collate`, the row rules named in §5, `transposed` and the
post-collation filters. The wrappers call the original function and record
arguments, results and, for the row rules, a diff of the affected cells. They do
not change the result.

Artifacts:

| File | Stage |
|---|---|
| `00-gate.tsv` | overlap scores (as printed, and with the divisions joined) and admission |
| `01-collation-form/` | text after `_for_collation` |
| `02-windows.tsv` | before/after `trim_window` |
| `03-blocks.tsv` | `blocks()` output |
| `04-collate-calls.tsv` | `_collate()` calls |
| `05-prepared/` | text passed to `_collate` |
| `06-alignment/` | CollateX tables |
| `07-diagnostics.json` | engine diagnostics |
| `08-decisions.jsonl` | per-rule changes to rows and readings |

The trace is produced for the single unit and for one sample unit of the volume
test. The decision log covers the rules that move or remove text; predicates
inside the row loop remain aggregate counts in `07-diagnostics.json`.

## 10. Reports

The reports are generated, not hand-written. They include:

- source table with commits and licences;
- counts before and after normalisation;
- gate and window diagnostics;
- alignment size;
- apparatus counts per witness;
- excluded title variants;
- trace summary;
- method and limits.

See [outputs.md](outputs.md) for the exact files and columns, including
`03-alignment.tsv`, the volume tree and the TEI structure.
