# Troubleshooting

## `ModuleNotFoundError: No module named 'tipitaka_collation_engine'` or `'foureditions'`

Run from the checkout with the source path:

```bash
PYTHONPATH=src python3 -m tipitaka_collation_engine all
```

or install the package:

```bash
python -m pip install -e .
```

The `Makefile` uses `PYTHONPATH=src` for every target.

## `sandhi splitter is not compiled` or `missing data files`

For the first message, install a C compiler and the Python development headers, then
run `python -m pip install -e .`. Do this again after changing Python version.

For the second, restore the files named in the message in `src/sandhi_engine/data/`.

## `Python.h` not found

Install the development headers of the Python you use (`python3-devel` on Fedora,
`python3-dev` on Debian).

## `missing data/manifests/provenance.json`

`build` needs the unit provenance:

```bash
python -m tipitaka_collation_engine fetch
python -m tipitaka_collation_engine build
```

`python -m tipitaka_collation_engine all` does both.

## `missing data/manifests/provenance-sn1.json`

`sn1` needs the volume provenance:

```bash
python -m tipitaka_collation_engine sn1
```

or, if the sources are already present:

```bash
python -m tipitaka_collation_engine sn1 --offline
```

## `SHA-256 of ... does not match`

The file on disk is not the pinned file. Do not edit the hash to make the build
pass.

```bash
python -m tipitaka_collation_engine fetch --force
```

If the mismatch persists, the lock and the source disagree. Check:

- the URL and commit in the lock;
- whether the upstream file changed;
- whether a local copy (`data/local/khmer/`) was modified.

For the volume, the same applies to `sources-sn1.lock.json` and
`data/manifests/ms-sn1.sha256`.

## `missing local copy of the Cambodian text`

`data/local/khmer/` must contain the versioned working files. It is not
downloaded. Restore:

```text
data/local/khmer/39-sn11.txt
data/local/khmer/29-sn1.txt
data/local/khmer/30-sn2.txt
data/local/khmer/ke-volumes.json
data/local/khmer/ke-headers.json
data/local/khmer/ke-page-basis.json
```

Then run `fetch` again.

## `missing ...; run without --offline`

`--offline` forbids downloads and a required file is absent. Run once without
`--offline`, or restore the file from the cache.

## `missing build/sn56.11.xml`

```bash
python -m tipitaka_collation_engine build
python -m tipitaka_collation_engine check
```

## `missing build/sn1/units.tsv` or `04-variants.tsv`

```bash
python -m tipitaka_collation_engine sn1
python -m tipitaka_collation_engine check-sn1
```

## `BJTError: no conozco el libro 'sn-1-3'`

The unit table uses a BJT file that was not downloaded. For SN I the files are
`sn-1`, `sn-1-3` and `sn-1-7`. Check that all three are in
`sources-sn1.lock.json` and present under `data/raw/bjt-roman/`.

Run:

```bash
python -m tipitaka_collation_engine fetch --force
```

## `KEError` or missing Khmer volume

The Cambodian reader expects `29-sn1.txt` and `30-sn2.txt` for SN I. Confirm both
are in `data/local/khmer/` and copied to `data/raw/khmer/Canonical/`.

## `PTSError` or GRETIL file missing

The PTS reader uses the extracted GRETIL member. Confirm:

```text
data/raw/gretil/Pali Text Society Edition (Ee)/2_sut/3_samyu/samyu5ou.htm
data/raw/gretil/Pali Text Society Edition (Ee)/2_sut/3_samyu/samyu1ou.htm
```

The ZIP cache may be removed safely; the next fetch extracts it again.

## `MSError`

A Mahāsaṅgīti file is missing. For the single-unit build it is `sn56.11`; for the volume
it is the `sn1.*` set. Run:

```bash
python -m tipitaka_collation_engine fetch --force
```

The volume uses `data/manifests/ms-sn1.sha256`; if that file is missing, the
fetch cannot verify the Mᵉ set.

## `used_collation_text: true`

The XML uses the collated form without punctuation because at least one variant
could not be anchored unambiguously in the punctuated text. The build summary
lists the cases in `display_map_failures`. The apparatus is still produced; only
the presentation changes.

## `qnullq` appears in a text

`qnullq` is the engine sentinel for a word truncated in the PTS source. It is
not Pāli text. In `03-alignment.tsv` and the trace tables it is shown as `…`;
the normalised source file keeps the sentinel because that is what the engine
reads.

## `Ms` has zero variants in SN 56.11

The engine finds no supported Mᵉ difference in that sutta. This is a result, not
a missing witness. The witness is still declared in the XML and counted in the
gate table, where `overlap_joined` is empty: it is asked only when `overlap`
falls below the threshold.

## A title variant is missing

The build cuts the title of the next unit, which the VRI window drags in. The
excluded variant is declared in `REPORT.md` with its position and lemma. This is
intentional.

## The volume report has different timings

`seconds` is wall-clock time and varies by machine and load. The counts are the
stable part. The sample unit `SN 1.20` includes trace and direct-alignment
overhead.

## A unit gives another number of entries from one run to the next

`regenerate` collates in worker processes, and each process walks sets in an
order of its own (`PYTHONHASHSEED`). A rule that keeps "the last word a set
iteration met" gives another answer in each run. It happened in
`collate._join_divisions` (2026-12-09): the base of DN 27 prints `tesaṃyeva` six
times and `tesaññeva` twice, the index kept one of the two for Eᵉ `tesaṃ ñeva`,
and the unit came out with 516 or 519 entries. The index now keeps the most
frequent spelling, the first read between equals (`FORMS_S_MOST_FREQUENT`), in
the Python and the compiled preparation. To look for another case:

```bash
PYTHONHASHSEED=0 python -m foureditions.research.precision.measure_hash_seed --salida a.json --todas
PYTHONHASHSEED=1 python -m foureditions.research.precision.measure_hash_seed --salida b.json --todas
python -m foureditions.research.precision.measure_hash_seed --comparar a.json b.json
```

The last line lists the units whose claims differ. Between two runs only
timings should differ; counts should not.

## `--limit` replaced the full volume output

A partial run overwrites `build/sn1/`. Rerun without `--limit`:

```bash
python -m tipitaka_collation_engine sn1
```

## The unit build deleted the volume build

Current versions replace only the files of the unit build when `build` runs.
If an older copy deleted it, rebuild:

```bash
python -m tipitaka_collation_engine sn1
```

## What `make clean` keeps

`clean` removes only what the program can make again:

- the unit build in `build/`, and `build/sn1/`;
- `provenance.json` and `provenance-sn1.json` (`fetch` writes them again);
- in `data/derived/`: the unit table, `dop-errores.json` and the unpacked index,
  each only if its original is in the repository.

It keeps everything else, including `build/collated/`, `build/sn1-full/`, `data/raw/`,
`data/cache/` and your own files.

## Disk space

The unit output is under 2 MB. The volume output is under 5 MB. The GRETIL ZIP is
about 28 MB in `data/cache/`; remove it manually if space is
tight. The next fetch downloads it again.
