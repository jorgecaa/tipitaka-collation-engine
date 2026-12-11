# tipitaka-collation-engine

This program compares six printed or digital editions of the Pāli Tipiṭaka, word
by word, and records where they differ. This comparison is called a *collation*.

The result is 61 XML files. They hold the Burmese (VRI) text and 186,792 notes
with the readings of the other editions.

The source texts are included. The notes are made by a program, and they were
not all checked by hand. Use them as a guide to the editions, not as proof of
what an edition prints.

## What it can make

| You want | Command | Time | Needs the dictionary |
|---|---|---|---|
| One sutta, SN 56.11, with every step shown | `all` | under a minute | no |
| Tables for the whole of SN I | `sn1` | 20 seconds to 3 minutes | no |
| The XML of one volume | `regenerate --all --files s0301m` | minutes | yes |
| All 61 XML files | `regenerate --all` | about 1 hour | yes |

The times come from one computer with 4 processor cores and 31 GB of memory. The
compiled accelerators were on.

## The six editions

| Sign | Edition | Where the text comes from |
|---|---|---|
| Bᵉ | Burmese, Chaṭṭha Saṅgāyana (VRI) | `VipassanaTech/tipitaka-xml`, commit `eb6870b1…` |
| Sᵉ | Thai, Syāmaraṭṭha | `jorgecaa/tipitaka.rte`, commit `a8903ac7…` |
| Kᵉ | Cambodian | Taipei group; free distribution; copy included here |
| Eᵉ | Pali Text Society | GRETIL, `2_pali.zip`, checked by its SHA-256 |
| Cᵉ | Sinhalese, Buddha Jayanti | `pathnirvana/tipitaka.lk`, commit `ae84b8fb…` (1 December 2026), turned into Roman letters |
| Mᵉ | Mahāsaṅgīti (SuttaCentral) | `suttacentral/bilara-data`, commit `f6d46478…` |

Bᵉ is the base: every note hangs on a word of Bᵉ. An edition may lack a text, or
the program may not find the place. Those cases are marked as unknown or left
out. Silence is not counted as agreement.

Mᵉ starts from the VRI text, so it seldom differs from Bᵉ and adds very few notes. When
Mᵉ agrees with Bᵉ, that is not independent support for Bᵉ.

The source files used by `all` and `sn1` are listed with their SHA-256 in
[`sources.lock.json`](sources.lock.json) and
[`sources-sn1.lock.json`](sources-sn1.lock.json). These commands stop if a file
differs. `regenerate` uses the included texts.

## Install

You need:

- Linux and **Python 3.14** (no other version was tested);
- a C compiler and the Python development files (`python3-devel` on Fedora,
  `python3-dev` on Debian);
- about 3 GB of free disk space, or about 6 GB for all 61 files;
- memory: 16 GB in the computer is recommended for all 61 files. The measured maximum
  was 11 GB, with 3 processes. One volume used up to 1.5 GB (two volumes measured, one
  process). Less memory was not tested for all 61 files;
- no minimum processor was measured. One core was enough for one volume; all 61 files
  took 1 hour and 7 minutes with 3 processes on 4 cores.

```bash
git clone https://github.com/jorgecaa/tipitaka-collation-engine.git
cd tipitaka-collation-engine
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Recommended: compile the optional parts. They make the collation faster.

```bash
python -m pip install -e '.[accelerators]'
make cython PYTHON=python
```

More detail: [`docs/install.md`](docs/install.md).

## Try it

```bash
python -m tipitaka_collation_engine all
python -m tipitaka_collation_engine sn1
```

- `all` collates SN 56.11. Expected: **63 variants**.
- `sn1` collates the 271 units of SN I. Expected: **4,331 variants**, no errors.

The results go to `build/` and `build/sn1/`. Each folder has a `REPORT.md`.

## Make the full XML

### 1. Get the dictionary

The full collation uses the Digital Pāḷi Dictionary to divide compound words.
Download
[version v0.4.20261124](https://github.com/digitalpalidictionary/dpd-db/releases/download/v0.4.20261124/dpd.db.tar.xz)
(171 MB; 2.3 GB unpacked) and unpack it in the project:

```bash
mkdir -p data/dpd
tar -xJf dpd.db.tar.xz -C data/dpd
```

If you already have `dpd.db`, give its place instead:
`export FOUREDITIONS_DPD=/path/to/dpd.db`. Another version of the dictionary can
change the result.

### 2. Run it

```bash
python -m tipitaka_collation_engine regenerate --all --files s0301m   # SN I only
python -m tipitaka_collation_engine regenerate --all --progress       # all 61 files
```

The program leaves one processor core free, runs at low priority, limits its
processes to the free memory and stops if the disk is nearly full. A second run
reuses work already done; add `--no-cache` to start from zero.

The files go to `build/collated/tipitaka-collated/`. To check SN I:

```bash
sha256sum build/collated/tipitaka-collated/s0301m.mul.xml
# c83c1c603c1054ed24a80063348ed86b60128538773d224c3692ea5fcd37afa3
```

`sn1-full` is an older command that needs a separate, larger workspace that is
not included. Most people should use `regenerate`.

## What a note looks like

```xml
<note type="collation" n="1" concord="Be Ce Ke Ms Se" …>Eᵉ avuso
  <app lemma="āvuso" base-position="44" …>
    <rdg wit="Ee" reading="avuso" freq="30" at="SN I 1#63" …/>
  </app>
</note>
```

Bᵉ has `āvuso`. Eᵉ has `avuso`, at SN I page 1, and that word occurs 30 times in
Eᵉ. The other four editions agree with Bᵉ. The example is shortened. Other
fields are explained in [`docs/outputs.md`](docs/outputs.md) and
[`docs/glossary.md`](docs/glossary.md).

## How it works

1. **Find the place.** Each edition is read by its own numbers: paragraphs,
   pages, lines or segments.
2. **Make the spelling comparable.** Capitals, punctuation, nasals and similar
   differences are evened out for the comparison.
3. **Line up the words.** CollateX and the engine's own rules match the words.
4. **Write the notes.** Each difference gets its word, its place and its reading.
5. **Check again.** For the full XML, the program looks for each claim in the
   source texts. Claims it cannot support are taken out, and the files are made
   again until none is left.

Step 5 uses the same source texts. If a source text has an error, the check does
not find it.

More detail: [`docs/pipeline.md`](docs/pipeline.md) and
[`docs/rules.md`](docs/rules.md).

## What was checked

- All 61 files were made on 3 December 2026 with no engine errors. All are
  well-formed XML.
- They were made again on 4 December 2026, without errors, after a fix to the Mᵉ reader:
  it no longer counts bold marks as words. 50 files came out the same, byte for byte. The
  other 11 changed a little: 186,817 notes in all, 25 more. The changed readings were not
  checked one by one. The 186,792 notes named in this page, and those on the reader's
  site, were made before the fix.
- No word of the Bᵉ text changed when Cᵉ was updated.
- SN I was made twice and came out the same, byte for byte.
- A fresh clone made all 61 files without the network. This was done with the
  older Cᵉ text, and the clone matched the original run byte for byte.
- A reader, [Collated Tipiṭaka](https://collated-tipitaka.net), imported all the
  notes with none lost.
- The complete test suite was run on 4 December 2026: 438 passed, 5 were skipped, 1
  failed as expected.

## How much it finds

In a sample of the real texts, the notes record **about 88% (84–91%)** of what a
perfect collation under the same rules would record: between 84% and 90% depending
on the edition. About 99% of the notes tested were correct.

It was measured in two main ways:

| Test | Date | Share found | 95% interval |
|---|---|---|---|
| Texts with changes added on purpose (20 text units), without Mᵉ | 28 November 2026 | 73.9% | 68.6–76.8% |
| A sample of the real texts (60 text units per edition), all five editions | 11 December 2026 | 87.7% | 83.8–91.1% |

The second test, by edition:

| Edition | Share found | 95% interval | On 3 December |
|---|---|---|---|
| Sᵉ | 89.5% | 87.0–91.6% | 83.3% |
| Eᵉ | 87.4% | 83.9–90.3% | 78.8% |
| Kᵉ | 86.1% | 79.8–90.9% | 85.6% |
| Cᵉ | 84.4% | 80.0–88.3% | 85.1% |
| Mᵉ | 65.1% | 51.6–77.3% | — |

- The 88% is the second test, rounded. The first test was not repeated after
  28 November; the earlier summary, 76% (±5 points, not a calculated interval), combined
  both tests of that date.
- The 99% comes from the first test.
- Only readings the notes give with confidence count as found. A place whose only reading
  is marked unreliable (`unreliable="true"`, listed bare after «‖»; 149,080 in the XML of
  11 December 2026) counts as missing. Counted as found, the share would be at most about
  93.5% (91.5–95.3%) for all five editions, 93–96% for Sᵉ, Eᵉ, Cᵉ and Kᵉ. This is a
  ceiling: the places counted include readings the collation set aside without publishing,
  and how many unreliable readings are right was not measured.
- The second test was measured on the regeneration of 11 December 2026, the first with
  each unit reading Mᵉ by a one-to-one alignment of its whole VRI book
  (`docs/PLAN-ms-mapeo-1a1.md`). The rise since 3 December is not due to that change alone:
  every edition was measured again, and the cause of each rise was not measured. Eᵉ rose
  the most.
- In the second test a program sorts the missing places by fixed rules, and sorts some
  wrongly. On 28 November, reading 45 of them by hand lowered the estimate then (79.6%,
  with Mᵉ) to about 77%. The new result was not corrected in that way.
- For Mᵉ, 1,227 of its 1,459 missing places are words of a section heading of the
  Mahāsaṅgīti, which the notes leave out by rule but the sorting program does not
  recognise. Counted as headings, Mᵉ would be about 74% (62–84%) and all five together
  87.9%. Since then the headings of Mᵉ are no longer collated (not yet regenerated).
- Mᵉ starts from the VRI text (Bᵉ) and differs little from it, nearly always in spelling,
  so it adds few notes; with so few differences its percentage is less certain.
- A third check, against the Cᵉ and Bᵉ differences published by tipitaka.lk (nikāyas
  only), gave 66.9% on 28 November. It is a lower limit, because its list also holds
  differences that do not belong in the notes.
- The programs are in `src/foureditions/research/precision/` (`measure_*.py`); the
  results of the second test are in `research/precision/coverage_bound.json` and
  `uncovered_sites.json`.

## What was not checked

- Each reading, one by one. Some known errors in SN I are listed in
  [`docs/limitations.md`](docs/limitations.md).
- The fresh clone with the new Cᵉ text.
- Windows, macOS and other versions of Python.

## Limits

- The approved corrections to the Eᵉ text are applied. They are in
  [`editorial/`](editorial/).
- The page scans are not included.
- The XML files made here may differ slightly from the notes shown on the
  [Collated Tipiṭaka](https://collated-tipitaka.net) site, because the two may have been
  built at different times.
- The web reader, viewer and full review tools are not included. Some of their
  files remain in `src/foureditions/`.
- Many comments in the engine and some field names are in Spanish.

## Folders

| Folder | Content |
|---|---|
| `src/tipitaka_collation_engine/` | commands, downloads, reports and resource limits |
| `src/foureditions/` | the collation engine |
| `src/collatex/` | CollateX, which lines up the words |
| `src/sandhi_engine/` | splits joined Pāli words |
| `data/raw/` | texts of the six editions |
| `data/support/` | search index and other support data |
| `editorial/` | corrections and exceptions |
| `var/frecuencias/` | word counts of each edition |
| `tests/` | tests |
| `docs/` | full documentation; start at [`docs/index.md`](docs/index.md) |
| `build/` | results; not kept in Git |

## Licences

- **Code:** GPL-3.0-only, © 2026 Jorge Contreras. Parts made by others keep their
  own licences: CollateX is GPL-3.0 and RangeSet is CeCILL-C.
- **Sandhi splitter data:** CC BY-NC-SA 4.0.
- **Source texts:** each keeps its own licence.
- **Not for commercial use:** the Bᵉ (VRI) text, the XML files made from it and
  the sandhi splitter data. This limit does not apply to the GPL-3.0 code.

The full list is in [`NOTICE.md`](NOTICE.md).

## Cite and help

To cite the project, see [`CITATION.cff`](CITATION.cff). To help, see
[`CONTRIBUTING.md`](CONTRIBUTING.md).
