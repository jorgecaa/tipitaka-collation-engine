# Modules

The project has two code layers:

- `src/tipitaka_collation_engine/` — the CLI and build orchestration;
- `src/foureditions/` — the collation engine (133 Python files).

The orchestration layer is fully described below. The engine layer is described at the
level of the modules on the main collation path; the rest is readable in place.

## Orchestration modules

| Module | Main functions | Responsibility |
|---|---|---|
| `paths.py` | `find_root`, `configure`, `ensure_dirs` | project root, engine environment, directories |
| `fetch.py` | `fetch`, `fetch_sn1`, `_fetch_ms` | download, hash verification, BJT transliteration, MS manifest |
| `workspace.py` | `prepare_table`, `configure_engine`, `load_units` | reduced unit table and one-volume GRETIL/PTS setup |
| `collation.py` | `run`, `run_unit`, `_unit_cutoff`, `_direct_alignment`, `variant_rows`, `stats` | calls the engine, filters title variants, flattens results |
| `trace.py` | `Tracer`, `publish` | wraps engine functions and writes `05-engine/` |
| `tei.py` | `write`, `_unit_content` | TEI XML, inline apparatus |
| `report.py` | `reset`, `publish` | single-unit tables, provenance copy, `REPORT.md` |
| `volume.py` | `build`, `publish_volume` | loops over SN I, writes tables in `build/sn1/` |
| `cli.py` | `main`, `_do_*` | command-line interface and checks |
| `__main__.py` | — | runs `cli.main` |

## Engine layout

```text
src/foureditions/
├── alignment/      collation orchestration, normalization, alignment, blocks
├── sources/        VRI, Thai, Khmer, PTS/GRETIL, BJT, Mahāsaṅgīti readers
├── apparatus/      sigla composition
├── config/         path resolution
├── verification/   corruption checks used by readers
├── rendering/      OCR support module required by the PTS clean cache; scan addresses and pages of Cᵉ
├── review/         scan policy and persistence helpers used by PTS
├── web/            scan-link helper, plus leftover review pages (no runnable web application)
├── accelerators/   optional Cython sources (compiled by `make cython`) and fallback helpers
└── _vendor/        RangeSet adaptation
```

`src/sandhi_engine/` is the required sandhi splitter: a C engine, its Cython wrapper
and its data. `alignment/collate.py` opens it with `sandhi_engine.load()`.

## Key engine modules

| Module | Functions | Role |
|---|---|---|
| `alignment/collate.py` | `texts`, `variantes`, `_collate`, `blocks`, `trim_window`, `_for_collation`, `_junta_ms` | the collation path |
| `alignment/pali_norm.py` | `document`, `normalize`, `vocabulary_overlap` | extraction assembly and notation conversion |
| `alignment/colony.py` | `swarm` | abbreviation-span walk |
| `alignment/ce_windows.py` | `bounds`, `sheets`, `stale` | the prepared windows of Cᵉ (`data/units/ce-ventanas.json`) |
| `alignment/ce_windows_build.py` | `pairs`, `borders`, `build` | makes that file: the two editions aligned word by word, book by book; not part of the collation |
| `alignment/quarantine_release.py` | `decide`, `measured` | makes `editorial/cotejo/cuarentena-liberada.json`, the rows released from quarantine; not part of the collation |
| `alignment/edge_spans.py` | `measured` | makes `editorial/cotejo/tramos-bordes.json`, the locators of Kᵉ and Sᵉ that are lengthened; not part of the collation |
| `alignment/expansion.py` | `spans_in_base` | expansion-based span location |
| `alignment/anchors.py` | anchor and block helpers | block construction |
| `alignment/sequences.py`, `elementary.py`, `peyyala.py` | sequence and abbreviation helpers | preparation |
| `sources/vri.py` | `paragraph`, `paragraphs`, `at`, `page` | VRI XML reader |
| `sources/se.py` | `_body_of`, `_pages`, `page`, `at` | Thai reader |
| `sources/ke.py` | `_body_of`, `sheets_of`, `page_text` | Khmer reader |
| `sources/pts.py` | `page`, `book`, `parse_ref` | PTS reader, from GRETIL |
| `sources/gretil.py` | `page`, `numbers`, `corrections` | GRETIL parsing and PTS corrections |
| `rendering/ce_scans.py` | `page` | the scanned page behind a location of Cᵉ, fetched from pitaka.lk once and kept; the collation does not use it |
| `sources/pts_strip.py` | `canonical`, `strip` | takes the apparatus, the note calls and the running head out of a PTS page, and says what it took |
| `sources/pts_clean.py` | `page`, `volumes` | the stripped pages, kept in `data/derived/pts-limpio/` |
| `sources/pts_xml.py` | `page_xml`, `read`, `document` | the stripped page as XML, made on the fly, and its text back for the collation |
| `sources/pts_corruption.py` | `segments` | the corrupt stretches of a PTS page, for `<corruption>` |
| `sources/bjt.py` | `page`, `clean`, `book` | Buddha Jayanti reader |
| `sources/ms.py` | `link`, `span`, `segments` | Mahāsaṅgīti reader |
| `apparatus/sigla.py` | `of_edition`, `name_of` | sigla `Bᵉ` … `Mᵉ` |
| `config/runtime.py` | `project_path`, `workspace_root` | workspace mapping |

## Reader assumptions

Each reader accepts one digitisation format. The table states what it assumes
and what breaks when another digitisation of the same edition is supplied. The
unit-table fields that feed these readers are in [units.md](units.md); the
origins and licences are in [sources.md](sources.md).

| Reader | Input assumption | Locator consumed | Failure mode |
|---|---|---|---|
| `sources/vri.py` | UTF-16 TEI XML from `romn/`, with four `<pb>` paginations (`myanmar`, `vri`, `pts`, `thai`) and `suddha`/`romn` text | `cst.file` + `cst.paragraph` | a different XML schema, a missing pagination or a renumbered paragraph changes the span and the page marks silently |
| `sources/se.py` | Thai line layout: `page number:`, `---` page separators and `footnote:` markers | `se.file` + `se.lines` | a different page marker or line numbering shifts the unit and its page citations |
| `sources/ke.py` | the same Thai-style layout in the local Khmer copy, plus `ke-volumes.json`, `ke-headers.json` and `ke-page-basis.json` | `ke.file` + `ke.lines` | wrong sidecar maps place the page boundary on another line; the text still builds |
| `sources/pts.py`, `sources/gretil.py` | the GRETIL ZIP (`2_pali.zip`), its HTML page tables per volume, and the correction layer in `editorial/pts/` | `pts.ref` (printed page) | different GRETIL markup or page tables break page lookup; correction keys are `volumen`/`pagina` |
| `sources/bjt.py` | Buddha Jayanti JSON; the leaf page is computed as `first_page + step*i`, by twos everywhere and by ones in the seven Paṭṭhāna files (`bjt.step`) | `bjt.file` + `bjt.page` | a different JSON schema or page convention shifts every leaf page and the window |
| `sources/ms.py` | SuttaCentral `root/` and `html/` pairing; segment exclusions are applied | `sc.id` | a different bilara layout breaks the link; excluded segments would enter the witness |

## Call order

```text
cli.main
  ├─ fetch.fetch / fetch_sn1
  ├─ workspace.prepare_table
  ├─ workspace.configure_engine
  ├─ collation.run / volume.build
  │    └─ collation.run_unit
  │         ├─ collate.texts
  │         └─ collate.variantes
  │              └─ collate._collate
  ├─ tei.write / tei.volume_*
  └─ report.publish / volume.publish_volume
```

## Compiled modules

Since 25 December 2026 every module that the collation and the writing of the XML run is compiled by
Cython: 76 Python modules (`_PURE` in `cli/build_cython.py`), sealed to their source, and 26 kernels
(`MODULES`, in `accelerators/`). `make cython` compiles up to three at once. A module new to that path
goes into `_PURE`, with the header the others have; `tests/test_compiled_path.py` fails if one is
missing. The compiled copy is loaded in place of the `.py`, that does not run (`accelerators.pure`),
except in `rendering.tex`, whose `.py` hands over to its compiled copy by itself.
Left out, because they do not collate: `accelerators.pure` and `cli.build_cython`, that load and
compile the rest; the reviewer's tools and the web. The vendored `collatex` and `rangeset` are only imported: none of their functions runs.

Compiling a module as it is changes its speed little. What costs time goes to a kernel, with the
Python version kept as the reference: `signals_fast` serves `verification.corruption.review` and
`sources.layout_kinds.is_colophon`.

Everything is compiled with `-O3 -mavx2` (`CFLAGS`), the sandhi splitter included (`setup.py`). The
flags are written beside the compiled files; with others, `make cython` compiles everything again and
`regenerate` refuses to run.

## Data in C

From the text of an edition to the list of variants, the collation keeps its data in C (Jorge,
2026-12-26). The rest of the engine reads them as before: a word is still a `str`, a record still
has its fields.

| Data | Before | Now | Where |
|---|---|---|---|
| words and texts, with the page and place each word comes from | `str` subclasses with a `dict` each | C types with fixed fields | `text_fast` |
| the number of each word | a `dict` from text to `int` in every vocabulary | one table | `ids_fast.Ids`, used by `ints_fast`, `vocab_fast`, `prep_fast`, `colony_fast`, `sequences_fast`, `text_fast`, `rows_fast`, `norm_fast` |
| word codes and places | lists of `int` | contiguous 32-bit integers | `ints_fast`, used by `anchors`, `index`, `expansion` |
| the collation table | a `dict` per word and column | columns of integers, turned into rows once | `collatex_fast`, `text_fast.table_rows` |
| abbreviation marks, colony memory and stops | Python objects | C records | `marks_fast`, `colony_fast` |
| what each edition says of each word (agrees, silent) | a `dict` of `dict` | one table, word by edition | `per_word_fast` |
| the alignment tables of the Paṭṭhāna, Yamaka and Cūḷaniddesa | lists of lists of `float` | one block of memory | `patthana_fast` |
| the letters compared at the edge of a unit | two lists of `int` | arrays | `bounds_fast.match` |
| the words of the base and its groups of two and three, asked for each word of a witness | eight `dict` and `set` of texts | tables whose keys are the letters | `prep_fast.Spelt`, `BaseIndex` |
| the letters compared to say that two readings are the same | a text for each step of `re` | one buffer | `prep_fast.same_reading`, `identical_key`, `spelling` |
| a text with its marks, and the tables of likeness between a passage and a text | lists of texts, a `dict` of places, lists of lists | numbers and one block of memory | `marked_fast` |
| the distance between two words, their longest common run | a list for each letter | two rows in C | `bounds_fast` |
| the blocks two texts share | `difflib`, in some places | `sequences`, in all that the collation runs | `sequences_fast` |
| pages and entries of the editions, `Variant` | dataclasses | the same dataclasses as C types (`@cython.cclass`) | `sources/*.py`, `collate` |

Left as Python objects, because they already are C inside: `dict`, `set` and `list` of strings,
named tuples and `re` matches. So is left the table of cells that the rules of `collate` walk: read from
them, a list of lists took 0.16 s for four million cells and a table in C 0.23 s (2026-12-26). The Python version of each kernel stays, for when it is not compiled
and as the reference to compare with; `FOUREDITIONS_PURE_PY=1` runs the `.py` of
the modules instead of their compiled copies; the kernels stay in C, each with its own switch
(`PREP_IN_C`, `ROWS_IN_C`, `TABLES_IN_C`…).

The modules keep `infer_types=False` in their header. Without it Cython takes the pieces of a text for
exact `str` and refuses a word that carries its page (`text_fast.Word`): tried on 2026-12-26, 172 of
175 units stopped with a `TypeError`.

## What stays in memory

`config.ram` keeps two things in memory (Jorge, 2026-12-26). `dictionary` copies `dpd.db` to
`/dev/shm` the first time it is opened, and every process reads that copy. The file on disk is the
truth: a copy of another file is neither read nor overwritten. If there is no memory for it, the
file on disk is read and a warning says so. `load_editions` maps the files of the six editions, whole,
when a collation starts; the workers share those pages. Without the right to lock memory the system
may still drop some of them when memory runs out.

## What the filter rounds repeat

`regenerate --all` checks its notes and rebuilds files several times. What does not change between two
rounds is worked out once and kept in the rounds folder, removed at the end:

| File | What it keeps |
|---|---|
| `<unit>.pesado` | the unit's claims, reviewed and scored (`collated._weighed`) |
| `<unit>.pkl` | the unit's finished notes, with the keys they hold for |
| `<unit or file>.sitios` | what the witnesses' pages say at the places asked about (`collated._Facts`) |
| `*.una` | tables made from the sources alone: Mᵉ correspondences, BJT volumes and sheets (`runtime.kept_in_run`) |

The library calls the rounds made hundreds of thousands of times now go to a kernel, or to a cheaper operation:

| Module | Before | Now |
|---|---|---|
| `apparatus.collated` | `re` for sigla and letters, `xml.sax.saxutils`, a walk of the XML in Python | `elementary_fast`, `xml_fast` |
| `apparatus.compounds` | `difflib` | `sequences_fast` |
| `apparatus.xml_notes` | `re` patterns looked up at each call, `html.unescape` | patterns compiled once, `elementary.unescape` |
| `verification.verify` | `re` for literal text, `html.unescape` | `str.find`, `elementary_fast` |
| `sources.ke`, `sources.bjt` | `re` for numbers, a slow constructor | `elementary_fast`, fields set at once |

Still outside Cython: `json`, `pickle`, `expat`, `sqlite3` and `rapidfuzz`, that are C or C++ already,
and `re` where the pattern is more than a literal. `rendering.tex` was left as it was.

## What is not documented module by module

The engine has 133 Python files. Not all are on the standalone collation path: research, the full
review application, the web interface and OCR workflows are removed or unused;
accelerators are used only when compiled. This documentation covers the modules that the two build
targets execute. For any other module, read its docstring and the call sites in
`alignment/collate.py`.

The engine retains upstream Spanish comments and some Spanish field names. This
repository does not rewrite them; see [glossary.md](glossary.md) for the fields that
surface in JSON.
