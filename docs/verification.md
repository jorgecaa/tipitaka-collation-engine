# Verification

Verification has three levels: source hashes, output integrity, and the test
suite. Each level answers a different question.

## 1. Source verification

Every fetch verifies the pinned SHA-256. No build proceeds from a file that does
not match its lock.

```bash
python -m tipitaka_collation_engine fetch
python -m tipitaka_collation_engine sn1 --offline
```

The first command prints the provenance path. The second verifies the existing
SN I sources without using the network.

A hash mismatch is an error, not a warning:

```text
SHA-256 of ... does not match ...
```

## 2. Output verification

Single unit:

```bash
python -m tipitaka_collation_engine check
```

Expected:

```json
{
  "xml": "build/sn56.11.xml",
  "base_words": 606,
  "apparatus": 63,
  "readings": 140,
  "witnesses": ["Be", "Ce", "Ee", "Ke", "Ms", "Se"]
}
```

`check` parses the XML, verifies the six witnesses and the presence of
`<app>`/`<rdg>`, and compares `base_words`, `apparatus` and `readings` with
`expected` in `sources.lock.json` (606, 63, 140). A mismatch fails the command;
a different edition updates the lock, not the check.

Volume:

```bash
python -m tipitaka_collation_engine check-sn1
```

Expected:

```json
{
  "table": "build/sn1/04-variants.tsv",
  "units": 271,
  "variants": 4331,
  "witnesses": ["Be", "Se", "Ke", "Ee", "Ce", "Ms"]
}
```

`check-sn1` also fails if any row in `units.tsv` has `status=error`, and
compares the number of variants with `expected.variants` in
`sources-sn1.lock.json` (4,331) unless `--limit` is used.

## 3. Test suite

```bash
python -m pytest -q
# or
make test
```

Last result (Python 3.14, isolated copy), with the SN 56.11 and SN I builds present, the
Cython accelerators compiled and the dictionary available: **433 passed, 5 skipped,
1 expected failure**, in about 63 seconds. This run left out one slow test, which takes
over 5 minutes; it passed in the previous full run. It was made before the Cᵉ update of 3 December 2026; after it, only `test_engine.py`
and `test_bjt.py` were run, and all 61 tests passed. Other Python versions were not tested.

A fresh clone was also tried. Before the Cᵉ update it made all 61 XML files. After it,
it made SN 56.11 (63 variants) and the SN I tables (4,331 variants).

The 5 skipped tests need things this project does not include: the precision study's old
commit (4) and another Eᵉ database (1). One Cᵉ test also needs Node; without it, it is
skipped.

This project ships without scans and applies every approved correction of the Eᵉ text.
Four Editions, without scans, applies only those from the DoP.

`tests/test_engine.py` has the 13 tests of this project. All 13 pass; run only those with
`python -m pytest -q tests/test_engine.py`. The other files come from Four Editions and
share code with the engine, so they are not an independent check.

| Test | What it checks |
|---|---|
| `test_lock_pins_the_six_editions` | six editions, 64-character hashes, destination |
| `test_display_map_handles_peyyala_and_punctuation` | lemma anchoring with `pe…` |
| `test_report_reset_removes_only_its_own_outputs` | single-unit reset preserves `sn1/` and `sn1-full/` |
| `test_pts_layer_loads_without_local_pdfs` | PTS corrections and the Nett and Peṭ transcriptions load without scans |
| `test_cython_accelerators_load_when_compiled` | every compiled accelerator loads; skipped if none is compiled |
| `test_xml_has_six_witnesses_and_apparatus` | six witnesses and 63 `<app>` |
| `test_variants_table_has_start_and_end` | TSV header and position ordering |
| `test_trace_has_gate_windows_and_tables` | trace artifacts and table header |
| `test_trace_has_decision_log` | `08-decisions.jsonl` parses and carries `rule` and `call` |
| `test_pipeline_document_exists` | module map references the collation path |
| `test_sn1_volume_has_all_units` | 271 units, zero errors, 271 divisions |
| `test_unit_xml_base_matches_collation_base_word_for_word` | every base word of `sn56.11.xml` |
| `test_clean_removes_only_what_can_be_made_again` | `clean` keeps everything else |

Five tests depend on build outputs: the XML, the variants table, the gate table,
the decision log and the volume table. They are skipped, not failed, when those
files are absent. Run the builds first for the full suite.

## 4. Fresh-copy test

The repository can be copied without generated data and rebuilt:

```bash
mkdir -p ../fresh-copy
tar --exclude='./data/raw' \
    --exclude='./data/cache' \
    --exclude='./data/derived' \
    --exclude='./data/manifests/provenance.json' \
    --exclude='./data/manifests/provenance-sn1.json' \
    --exclude='./build' \
    --exclude='__pycache__' \
    -cf - . | tar -xf - -C ../fresh-copy

cd ../fresh-copy
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m tipitaka_collation_engine all
python -m tipitaka_collation_engine sn1
```

The copy must retain `data/local/`, `editorial/`, `data/units/` and the lock
files. If `data/local/khmer/` is missing, the Cambodian witness cannot be built.

## 5. Reproducibility

### Single unit

Two consecutive builds without a new `fetch` produce identical files:

```bash
python -m tipitaka_collation_engine build
find build -type f -exec sha256sum {} + | sort -k2 > ../a.sha
python -m tipitaka_collation_engine build
find build -type f -exec sha256sum {} + | sort -k2 > ../b.sha
diff ../a.sha ../b.sha
```

`build/sn1/` is excluded from this comparison because the volume report carries
timings.

### Volume

The counts are stable. The following vary between runs:

- `units.tsv` `seconds` column;
- `REPORT.md` timing lines;
- the provenance `retrieved` timestamp.

Therefore the volume output is not byte-identical. The test is about engine
behaviour and coverage, not byte-for-byte output.

## 6. What is not verified

- The XML is not validated against an external TEI schema.
- The apparatus is not compared note by note with the full Four Editions XML.
- The volume test does not apply the full editorial layers.
- No independent philological review of every reading is included.

These are deliberate boundaries of this standalone package; see
[limitations.md](limitations.md).

## 7. Adding a check

A new check should:

1. use a fixed expected count or a fixed invariant;
2. name the artifact it reads;
3. fail with a message that identifies the mismatch;
4. be skipped when the required build is absent, unless the test is meant to
   build it.

The current tests are in `tests/test_engine.py`.
