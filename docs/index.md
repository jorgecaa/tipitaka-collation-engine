# Documentation index

This directory documents the Tipiṭaka collation engine (`tipitaka-collation-engine`).
It covers installation, the command line, the pipeline, the modules,
the outputs, the sources, verification, troubleshooting and known limitations.

The documentation is written in English. The copied Four Editions engine keeps
its upstream comments and some engine field names in Spanish; those are
identified where they surface. The documentation does not claim to translate
the upstream engine.

## Targets

| Target | Command | Result |
|---|---|---|
| Single unit | `python -m tipitaka_collation_engine all` | SN 56.11, 606 VRI words, 63 variants |
| Standalone volume | `python -m tipitaka_collation_engine sn1` | SN I, 271 units, 36,413 VRI words, 4,331 variants |
| Full XML of one volume or of all 61 | `python -m tipitaka_collation_engine regenerate` | see [cli.md](cli.md) |
| Full SN I edition | `python -m tipitaka_collation_engine sn1-full` | older route, with a separate workspace; use `regenerate` |

The single-unit build is the quick check. The standalone volume target is the stress
test of the same engine over a complete nikāya volume. `regenerate` makes the full
XML, with the corrections included in this repository and the review steps.

## Documentation map

| Page | Contents |
|---|---|
| [install.md](install.md) | requirements, virtual environment, installation, offline use |
| [cli.md](cli.md) | every command, option, exit status and output location |
| [single-unit.md](single-unit.md) | SN 56.11 walkthrough and expected counts |
| [volume-sn1.md](volume-sn1.md) | whole-volume SN I test and expected counts |
| [pipeline.md](pipeline.md) | stages from source files to TEI and report |
| [modules.md](modules.md) | authored modules and key engine modules |
| [rules.md](rules.md) | exact engine rules, constants and diagnostics |
| [settings.md](settings.md) | environment variables |
| [outputs.md](outputs.md) | output tree, table schemas and TEI structure |
| [units.md](units.md) | unit-table format, locators, sentinels and extension |
| [sources.md](sources.md) | editions, pins, hashes, licences and update procedure |
| [verification.md](verification.md) | checks, tests, fresh-copy and reproducibility |
| [troubleshooting.md](troubleshooting.md) | common failures and exact fixes |
| [limitations.md](limitations.md) | scope and known limitations |
| [glossary.md](glossary.md) | sigla, engine fields and collation terms |

## Scope of this documentation

It documents the supported surface of `tipitaka-collation-engine`:

- the build targets and their outputs;
- the source locks and the update procedure;
- the stage-by-stage trace and the module map;
- the checks and their expected results;
- the known limitations.

It does not document every internal function of the copied engine.
The engine is readable in `src/foureditions/`; `modules.md` identifies the
functions used on the main collation path and points to the rest.

## Current expected results

| Check | Expected |
|---|---|
| Unit XML | 63 `<app>`, 140 `<rdg>`, six witnesses |
| Unit base text | 606 VRI words |
| Volume table | 271 units, 4,331 variants |
| Volume report | 0 failed units |
| Test suite | 434 pass (one slow test run separately), 5 skipped, 1 expected failure; the 13 in `test_engine.py` pass |

Timings vary by machine. Counts do not.
