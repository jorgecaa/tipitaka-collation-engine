# Installation

## Requirements

- Linux (the reference platform), Python 3.14 (the only version tested).
- A C compiler and the Python development headers (`python3-devel` on Fedora,
  `python3-dev` on Debian), to compile the bundled sandhi splitter during `pip install`
  (or `make sandhi`, which also needs Cython). The other accelerators are
  optional for `all` and `sn1`, which run without them in pure Python. `regenerate` and the new
  style need them, and stop if one is missing or older than its source (since 13 December 2026).
  `make cython` builds them (Cython 3, a C compiler and `nasm` needed); the
  CLI uses them by default once built. See
  [pipeline.md](pipeline.md#5-per-block-collation).
- PyPI dependencies: `rapidfuzz`, `networkx`, `prettytable`,
  `python-Levenshtein`.
- Network access if `fetch` must replace a file that differs from its lock.
- About 3 GB of free disk: a new copy of the repository takes about 1.8 GB, plus Python
  packages, caches and results. `regenerate --all` needs about 6 GB in all, with the
  dictionary.
- Memory for `regenerate --all`: 16 GB in the computer is recommended. The maximum measured
  on 4 December 2026 was 11 GB, with 3 processes. One volume used up to 1.5 GB (SN I and
  `abh03m8` measured, one process): it finished with a limit of 1.6 GB, and not with 1 GB.

No web application, browser, database server or external service is needed.

## Virtual environment

```bash
git clone https://github.com/jorgecaa/tipitaka-collation-engine.git
cd tipitaka-collation-engine
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

To compile the accelerators, which `regenerate` requires, install their packages first:

```bash
python -m pip install -e '.[accelerators]'
make cython PYTHON=python
```

The editable install exposes the package and the console script:

```bash
tipitaka-collation-engine --version
tipitaka-collation-engine all
```

## Running from the checkout without installing

If the dependencies are already available in the interpreter, the package can
be used directly:

```bash
PYTHONPATH=src python3 -m tipitaka_collation_engine all
```

The `Makefile` uses this form:

```bash
make all        # single-unit build: fetch + build + check
make sn1        # whole SN I volume: fetch + build + check
make test       # pytest
make clean      # removes only what the program can make again
```

`make install` runs `python -m pip install -e .`.

## First run

Single unit:

```bash
python -m tipitaka_collation_engine all
```

This checks the six SN 56.11 sources by their hashes (and downloads any that
differ), collates and writes `build/`. Expected result: 63 variants, 606 VRI words in the XML base,
six witnesses.

Whole volume:

```bash
python -m tipitaka_collation_engine sn1
```

This downloads the SN I sources, collates 271 units and writes `build/sn1/`.
Expected result: 271 units, 4,331 published variants, zero failed units. The run
takes roughly two to three minutes on the reference machine.

Both commands can be run one after the other. The single-unit build replaces only its
own files in `build/`; the volume build does not delete the single-unit files.

## Data layout

| Path | State |
|---|---|
| `data/units/` | versioned unit tables |
| `data/local/khmer/` | versioned working copy of the Cambodian text |
| `data/support/` | data read by the full collation; included |
| `data/raw/` | source texts of the six editions; included |
| `data/cache/` | generated downloads; ignored by Git |
| `data/derived/` | generated unit table and PTS clean cache; ignored by Git |
| `data/manifests/` | generated provenance plus the versioned MS manifest |
| `editorial/` | versioned collation exceptions and PTS corrections |
| `build/` | generated unit and volume outputs; ignored by Git |

`clean` removes only what the program can make again:

- the unit build in `build/`, and `build/sn1/`;
- `provenance.json` and `provenance-sn1.json` (`fetch` writes them again);
- in `data/derived/`: the unit table, `dop-errores.json` and the unpacked index,
  each only if its original is in the repository.

It keeps everything else, including `build/collated/`, `build/sn1-full/`, `data/raw/`,
`data/cache/` and your own files.

## Network and offline use

The first `fetch` downloads:

- raw files from `raw.githubusercontent.com` at pinned commits;
- the GRETIL ZIP from `gretil.sub.uni-goettingen.de` (about 28 MB);
- 162 Mahāsaṅgīti JSON files for the volume test, at a pinned commit.

After a successful fetch:

```bash
python -m tipitaka_collation_engine build
python -m tipitaka_collation_engine sn1 --offline   # only if all SN I sources are already present
```

`--offline` never opens the network. It fails with a clear message if a required
file is missing.

## Environment variables

| Variable | Effect |
|---|---|
| `TIPITAKA_ENGINE_HOME` | overrides the project root (`TIPITAKA_DEMO_HOME` is also accepted as a fallback) |
| `FOUREDITIONS_HOME` | workspace root used by the copied engine; set by the CLI |
| `FOUREDITIONS_MS` | `0` disables the Mahāsaṅgīti witness |
| `FOUREDITIONS_KE` | `0` disables the Cambodian witness |
| `FOUREDITIONS_ALINEADOR` | `c` (set by default) requests the compiled aligner; `python` selects the Python one |
| `PYTHONDONTWRITEBYTECODE` | set by the CLI; keeps generated trees clean |

The CLI sets `FOUREDITIONS_HOME` and `PYTHONPATH` itself. Manual overrides are
only needed for alternative checkouts or experiments.

See [settings.md](settings.md) for every variable.

## What is installed

The editable install exposes:

- `tipitaka_collation_engine` — the orchestration package;
- `foureditions` — the copied and trimmed engine;
- `collatex` — the vendored CollateX package.

`regenerate` and `sn1-full` need the DPD dictionary `dpd.db` (171 MB download, 2.3 GB
unpacked) and print how to get it. The `all` and `sn1` builds do not need it. The
sandhi splitter is bundled in `src/sandhi_engine/` and is required. Compiled accelerators are required by `regenerate` only; build them with `make cython`. See [limitations.md](limitations.md).
