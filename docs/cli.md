# Command line reference

The entry point is:

```bash
python -m tipitaka_collation_engine [command] [options]
```

After an editable install, `tipitaka-collation-engine` is equivalent:

```bash
tipitaka-collation-engine [command] [options]
```

Global options:

| Option | Meaning |
|---|---|
| `-h`, `--help` | show help |
| `--version` | print the package version |

## Commands

### `fetch`

```bash
python -m tipitaka_collation_engine fetch [--force] [--offline]
```

Downloads and verifies the six SN 56.11 sources and writes
`data/manifests/provenance.json`.

| Option | Meaning |
|---|---|
| `--force` | download everything again, even if the hash matches |
| `--offline` | do not use the network; fail if a file is missing |

The command verifies every SHA-256 against `sources.lock.json`. It also copies
the versioned Cambodian files from `data/local/khmer/` and writes the support
files to `data/raw/khmer/`.

Exit status: 0 on success; an exception or `SystemExit` on a missing file or
hash mismatch.

### `build`

```bash
python -m tipitaka_collation_engine build
```

Collates SN 56.11 using the sources already fetched and writes the single-unit
outputs under `build/`.

It requires `data/manifests/provenance.json`; if it is missing, the command
stops with:

```text
missing data/manifests/provenance.json; run `python -m tipitaka_collation_engine fetch`
```

`build` does not download. It replaces only its own files in `build/`
and leaves everything else there untouched.

### `check`

```bash
python -m tipitaka_collation_engine check
```

Parses `build/sn56.11.xml` and checks:

- six witnesses with `xml:id` `Be`, `Se`, `Ke`, `Ee`, `Ce`, `Ms`;
- at least one `<app>` and one `<rdg>`;
- well-formed XML;
- `base_words`, `apparatus` and `readings` against `expected` in
  `sources.lock.json` (606, 63 and 140).

Exit status: 0 if all checks pass; 1 if a check fails or the XML is missing.
Update `expected` in the lock when the target edition legitimately changes the
counts.

### `all`

```bash
python -m tipitaka_collation_engine all
```

Equivalent to `fetch`, then `build`, then `check`.

### `sn1`

```bash
python -m tipitaka_collation_engine sn1 [--force] [--offline] [--limit N] [--sample UNIT]
```

Fetches the SN I sources, collates the complete volume and writes
`build/sn1/`, then runs the volume check.

| Option | Meaning |
|---|---|
| `--force` | download all SN I sources again |
| `--offline` | no network; fail if a file is missing |
| `--limit N` | collate only the first `N` units (smoke test) |
| `--sample UNIT` | unit whose full engine trace is published; default `SN 1.20` |

The volume build catches errors per unit and continues. Failed units appear in
`units.tsv` with `status=error` and in `REPORT.md`; the final check fails if any
unit failed.

`--limit` is for quick tests. The check expects the same number of units as
the limit.

### `sn1-full`

```bash
python -m tipitaka_collation_engine sn1-full [--home ../foureditions] [--output build/sn1-full]
```

Runs the full `foureditions.apparatus.collated` engine for `s0301m` (SN I)
against a separate, larger workspace that is not included. Use `regenerate` instead. The command writes
`build/sn1-full/s0301m.mul.xml` with the full VRI structure and apparatus, then
prints the `<app>` and `<rdg>` counts.

| Option | Meaning |
|---|---|
| `--home` | full workspace root; default `../foureditions` |
| `--output` | output directory; default `build/sn1-full` |

The result is the full edition, not the reduced standalone volume. Its counts follow
the current editorial layers and are not fixed to the standalone build’s 4,331 variants.

### `regenerate`

```bash
python -m tipitaka_collation_engine regenerate s0301m
python -m tipitaka_collation_engine regenerate --all
```

Builds full VRI XML files with the full engine. The files needed for all 61 volumes are included. All 61 were built on 3 December 2026 with no engine errors; their readings were not all checked one by one.

To reproduce the SN I XML:

```bash
python -m tipitaka_collation_engine regenerate --all --files s0301m
sha256sum build/collated/tipitaka-collated/s0301m.mul.xml
```

The file of version 0.2.0, of 29 December 2026: the complete regeneration on the development computer (Python 3.14, compiled),
with the false readings set aside and the lines of Cᵉ added afterwards:
`8ef92e5b2954ba51bb9467ff524f129fabcb24a417ff533d218235ae8d073385`. It was not checked from a
new copy of the project with DPD v0.4.20261124.

It does not run in pure Python (since 13 December 2026): if a module is not compiled, or was
compiled from an older source, it stops and names it. Run `make cython` first.

It also needs the dictionary `dpd.db`. Without it the command stops (exit status 2)
and prints how to download it. `sn1-full` does the same.

Output goes to `build/collated`. With `--all`, review and verification rounds run
by default and can take a long time.

With `--all`, the last step writes the new-style XML to `tipitaka-new_style/` in the same
folder, from the XML just made (since 14 December 2026). It is skipped with `--no-review` or
`--no-mark`, which leave out data it reads.

Then the readings of Cᵉ get their printed line by calculation (`calculated-line`), in both styles. To do only that, on an XML already made, in
half a minute: `python -m foureditions.apparatus.calculated_lines [folder]`. If the new style is cut again from the full XML, the lines come with it.

After it, the false readings of `editorial/cotejo/falsas-una-por-una.json` are looked for in the files just made. If one
is given as reliable again, at its place, near it or in a note cut otherwise, a line that begins with `WARNING` says which;
the files stay as they are, and the reading has to be looked at. The rows of `editorial/cotejo/abreviadas-con-puntos.json` (places where an edition
prints dots or «etc.», and no *peyyāla*) are looked for with them; the collation does not read that list, so after a complete regeneration they are
all back and `--set-aside`, below, is needed. To do only the check, in a few seconds:
`python -m foureditions.apparatus.xml_notes_blacklist [folder]` (exit status 1 if there is something to look at).

A row added to either list after a regeneration does not need another one. With `--set-aside` before the folder, the listed
readings are marked `unreliable` in the full XML already made, and nothing else changes in it; then
`python -m foureditions.apparatus.xml_notes_new_style --write` cuts the new style again. Both take less than a minute.

| Option | Meaning |
|---|---|
| volume names | VRI file names without extension, such as `s0103m` |
| `--all` | all volumes, with review, verification and marking |
| `--files A,B` | with `--all`, rebuild only these volumes |
| `--unit ID` | only one unit of the named volume |
| `--output DIR` | output folder; default `build/collated` |
| `--home DIR` | workspace; default this repository |
| `--progress` | show progress |
| `--force` | run even if nothing changed |
| `--no-review` | skip the reviewer |
| `--no-filter` | skip the verification rounds; unproved claims stay, marked |
| `--no-mark` | skip the final XML marking |
| `--with-subvariants` | include readings reported by the editions' own notes |
| `--review-all` | ignore saved reviewer verdicts |
| `--no-cache` | do not use caches |

### `check-sn1`

```bash
python -m tipitaka_collation_engine check-sn1 [--limit N]
```

Checks an existing `build/sn1/` without recollating:

- the tables exist and agree with each other;
- there are 271 units (or `N` with `--limit`);
- the table has the six witnesses;
- `units.tsv` has no unit with `status=error`;
- the number of variants equals `expected.variants` in `sources-sn1.lock.json`
  (4,331), unless `--limit` is used.

Exit status: 0 if all checks pass; 1 otherwise.

### `clean`

```bash
python -m tipitaka_collation_engine clean
```

`clean` removes only what the program can make again:

- the unit build in `build/`, and `build/sn1/`;
- `provenance.json` and `provenance-sn1.json` (`fetch` writes them again);
- in `data/derived/`: the unit table, `dop-errores.json` and the unpacked index,
  each only if its original is in the repository.

It keeps everything else, including `build/collated/`, `build/sn1-full/`, `data/raw/`,
`data/cache/` and your own files.

## Make targets

| Target | Equivalent |
|---|---|
| `make all` | `python -m tipitaka_collation_engine all` |
| `make fetch` | `python -m tipitaka_collation_engine fetch` |
| `make build` | `python -m tipitaka_collation_engine build` |
| `make check` | `python -m tipitaka_collation_engine check` |
| `make sn1` | `python -m tipitaka_collation_engine sn1` |
| `make sandhi` | compile the sandhi splitter (needs Cython) |
| `make cython` | compile the accelerators; needed by `regenerate` (needs Cython and `nasm`) |
| `make clean-cython` | remove the compiled accelerators |
| `make test` | `PYTHONPATH=src python -m pytest -q` |
| `make install` | `python -m pip install -e .` |
| `make clean` | `python -m tipitaka_collation_engine clean` |

## Exit status summary

| Code | Situation |
|---|---|
| 0 | success |
| 1 | a `check` or `check-sn1` condition failed; missing output |
| other | uncaught exception or `SystemExit` from a missing prerequisite |

The commands print JSON summaries for successful builds and checks, so they can
be consumed by scripts.

## Examples

```bash
# Full single-unit build
python -m tipitaka_collation_engine all

# Quick volume smoke test, three units
python -m tipitaka_collation_engine sn1 --limit 3

# Full volume, trace a different unit
python -m tipitaka_collation_engine sn1 --sample "SN 4.25"

# Recheck existing outputs
python -m tipitaka_collation_engine check
python -m tipitaka_collation_engine check-sn1
```
