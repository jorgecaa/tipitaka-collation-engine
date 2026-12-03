# Tipiṭaka Collation Engine

Collation of **SN 56.11, Dhammacakkappavattanasutta**, and **SN I** across six
editions of the Tipiṭaka. The repository clones and builds without depending on
`../foureditions`: the required engine is copied into `src/`, the sources are
downloaded from GitHub at pinned commits, and the result is published as TEI XML
plus a report that shows every step.

The runnable web application, the interactive viewer and the complete review
tools are not included. Some of their support modules, templates and static
files remain in `src/foureditions/web/` and `src/foureditions/review/`. How to cite: `CITATION.cff`. How to help: `CONTRIBUTING.md`. Full documentation is in [`docs/index.md`](docs/index.md).

## Quick start

```bash
git clone <REPOSITORY-URL> tipitaka-collation-engine
cd tipitaka-collation-engine
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m tipitaka_collation_engine all
```

`python -m tipitaka_collation_engine all` does three things:

1. `fetch`: downloads and verifies the sources.
2. `build`: collates and writes `build/`.
3. `check`: verifies the XML and the counts.

`make` works too:

```bash
make all        # fetch + build + check
make fetch      # downloads only
make build      # collation only
make check      # verification only
make clean      # removes only what the program can make again
```

## Output

| File | Content |
|---|---|
| `build/00-provenance.json` | Copy of `data/manifests/provenance.json`: URL, commit, SHA-256, bytes and licence for each source |
| `build/01-sources/*.txt` | Starting extracts before normalisation; for page-cited editions, the unit page only |
| `build/02-normalized/*.txt` | The six sequences that enter the aligner; for page-cited editions, the full window |
| `build/03-alignment.tsv` | Direct alignment matrix (CollateX) |
| `build/04-variants.tsv` | Apparatus: lemma and readings by siglum |
| `build/04-variants.json` | The same apparatus with all engine fields |
| `build/05-engine/` | Traced internal stages: gate, windows, blocks, prepared texts, tables, decisions |
| `build/sn1/` | Whole-volume SN I test, TEI volume and per-unit report |
| `build/sn56.11.xml` | TEI edition with one `<app>` per variant |
| `build/REPORT.md` | Human-readable report of the process and its counts |

Reference result for this passage: **63 variants** over 606 words of the VRI;
six witnesses; 859 words in the Eᵉ window and 657 in the Cᵉ window before
trimming. Exact figures are recomputed on every build and written to
`REPORT.md`.

The stage-by-stage call graph and module map are in
[`PIPELINE.md`](PIPELINE.md) and, in more detail, in
[`docs/pipeline.md`](docs/pipeline.md) and
[`docs/modules.md`](docs/modules.md).

## Full-volume test: SN I

The single-unit build is the quick check. The whole-volume test runs the same
engine over all **271 units of SN I** (`s0301m`, 36,413 VRI words):

```bash
python -m tipitaka_collation_engine sn1          # fetch + collate + check
python -m tipitaka_collation_engine check-sn1    # check an existing volume build
make sn1                                         # same as python -m tipitaka_collation_engine sn1
```

It writes `build/sn1/`:

| File | Content |
|---|---|
| `units.tsv` | per-unit words, variants, witness counts, seconds and status |
| `04-variants.tsv` | all recorded variants with unit and position |
| `REPORT.md` | totals, slowest units, errors and method |
| `05-engine/` | full engine trace of one complex unit (default SN 1.20) |
| `01-sources/` | the volume source files used |
| `00-provenance.json` | copy of `data/manifests/provenance-sn1.json` |

The test catches errors per unit and continues. A run of 271 units takes about
20 seconds with compiled accelerators; the current result is 4,339
published variants and zero engine exceptions. The volume run does not replace
the single-unit build.

## Full SN I edition

The `sn1` target above is the reduced standalone edition. To generate the
complete SN I XML with the full VRI structure and the current editorial layers:

```bash
python -m tipitaka_collation_engine sn1-full --home ../foureditions
```

This runs `foureditions.apparatus.collated` for `s0301m` against the full
workspace and writes `build/sn1-full/s0301m.mul.xml`. The full workspace is not
part of this repository; the default `--home ../foureditions` expects it as a
sibling checkout. The output counts follow the current editorial layers and are
therefore not the standalone build’s 4,339 variants.

## The six editions

| Siglum | Edition | Origin | Pinning |
|---|---|---|---|
| Bᵉ | VRI / Chaṭṭha Saṅgāyana (Burmese) | `VipassanaTech/tipitaka-xml`, `romn/` | commit `eb6870b1…` |
| Sᵉ | Syāmaraṭṭha / Thai Royal | `jorgecaa/tipitaka.rte`, `Canonical/` | commit `a8903ac7…` |
| Kᵉ | Cambodian (Kambūja) | Taipei group; free distribution | verified local copy |
| Eᵉ | Pali Text Society / GRETIL | `gretil.sub.uni-goettingen.de`, `2_pali.zip` | ZIP and member SHA-256 |
| Cᵉ | Buddha Jayanti (Sinhalese) | `pathnirvana/tipitaka.lk`, `public/static/text` | commit `48993aad…`; verified transliteration |
| Mᵉ | Mahāsaṅgīti (SuttaCentral) | `suttacentral/bilara-data`, `root/pli/ms` | commit `f6d46478…` |

Full commits and hashes are in [`sources.lock.json`](sources.lock.json). The
build fails if a single byte differs from the pinned hash.

The Cambodian text is not downloaded from GitHub: it is copied from
`data/local/khmer/`. It comes from a Taipei group and is distributed free of
charge; the working copy of volume 39 and its page indexes are included.

## How the collation works

The engine is the Four Editions engine, copied and trimmed into
`src/foureditions/`. The sequence is the project's sequence, without the
complete editorial layers or the web application:

1. **Extraction.** Each edition is read through its own locator: VRI paragraph,
   Thai and Khmer lines, PTS and BJT pages, Mᵉ segments. Page-cited editions
   bring neighbouring text.
2. **Normalisation.** Notation, case, punctuation, nasals and elision sandhi are
   unified. The result is what the aligner sees.
3. **Alignment.** CollateX produces word columns. The direct table is published
   in `03-alignment.tsv`; the engine then applies its window, abbreviation
   (`pe…`), mark and block rules.
4. **Apparatus.** Every sustainable difference is recorded with its lemma, its
   position and each witness's reading. A witness's silence is not written as
   agreement: only what the engine can support from that edition's window is
   written.
5. **XML.** The base text is the normalised VRI. Each `<app>` is placed where its
   lemma stands; omissions use `<gap reason="omitted"/>`.

### What is faithful and what is not

It is faithful to the engine: it uses the same extraction, normalisation,
alignment and apparatus-composition functions. It is not a complete critical
edition:

- it applies the included approved PTS corrections, but not the complete
  editorial layers or the reviewer's decisions;
- it does not query a DPD database or use AI judgements; it uses the bundled sandhi
  splitter;
- it does not reproduce the project's 61 XML documents or its viewer;
- the PTS and BJT windows include neighbouring text that the engine trims; the
  report states how many words were trimmed;
- the internal trace covers stage boundaries (gate, collation form, window,
  blocks, prepared texts, CollateX tables), not every decision inside `_collate`.
  A per-variant rule chain is not included.

The edition shows the direct process: sources → normalisation → alignment →
variants → XML. One variant that falls on the title of SN 56.12, dragged in by
the VRI window, is excluded from the apparatus; the report declares it with its
position.

## Requirements

- Python 3.11 or later.
- PyPI dependencies: `rapidfuzz`, `networkx`, `prettytable`,
  `python-Levenshtein`.
- A C compiler and the Python development headers (the sandhi splitter is compiled by `pip install`).
- Network access only for `fetch`. After the first `fetch`, `build` runs
  offline.

The engine includes CollateX and RangeSet. CollateX is distributed under
GPL-3.0; RangeSet under CeCILL-C. The sandhi splitter code is GPL-3.0 and its
data CC BY-NC-SA 4.0 (non-commercial). The project's own code is offered under CC0
where it is separable; the combined code is GPL-3.0. The sandhi
splitter data and the edition texts keep their own licences. See
[`NOTICE.md`](NOTICE.md).

Generated XML files contain the VRI text and may not be used commercially. The
sandhi splitter data may not be used commercially either. The GPL-3.0 code does
not carry that restriction.

The orchestration layer (README, CLI, report, XML metadata, tests, `docs/`) is
in English. The copied Four Editions engine keeps its upstream comments, which
mix English and Spanish; some engine JSON fields also remain Spanish. Both are
documented in [`docs/glossary.md`](docs/glossary.md); rewriting them would
diverge from the original source.

## Layout

```
src/foureditions/                  engine copied from Four Editions (no runnable web application)
src/collatex/                      vendored CollateX
src/tipitaka_collation_engine/     fetch, collation, TEI and report
data/units/                        unit-table rows for SN 56.11 and its neighbours
data/local/khmer/                  local copy of the Cambodian text
editorial/                         collation exceptions and PTS corrections
sources.lock.json                  URLs, commits and hashes
build/                             generated output (not versioned)
```

## Verification

`python -m tipitaka_collation_engine check` verifies that the XML:

- declares six witnesses with `xml:id` Bᵉ, Sᵉ, Kᵉ, Eᵉ, Cᵉ, Mᵉ;
- contains apparatus entries and readings;
- parses again.

It does not validate against an external TEI schema or compare against the full
project XML: it is an integrity check for the build, not a philological
certification.
