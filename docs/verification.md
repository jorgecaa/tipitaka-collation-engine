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

Last result (31 December 2026; the whole suite in three groups at once, 8 minutes): **1,712 passed, 6 skipped,
1 expected failure, 3 failures**. The three were corrected and run again: a test that still expected an error of the
digital text of Sᵉ; the check of the corrections of Eᵉ, which stopped «avuso» of SN 1.1; and
`test_no_edition_omits_both_a_lemma_and_the_addition_beside_it_in_the_xml`, which found 306 unreliable omissions beside
a lemma the edition omits too. These are accepted (Jorge, 31 December): 305 are places of `…pe…` with only dots, set
aside in the finished files and listed in `editorial/cotejo/abreviadas-con-puntos.json`, and one is older
(Paṭṭh VI.11, Cᵉ). Any other still fails. No reliable reading is concerned.

The result before that (10 December 2026; Python 3.14, working copy, with the
builds present, the Cython accelerators compiled after the last change to
`collate.py` and the dictionary available):
**489 passed, 5 skipped, 1 expected failure**, in 7 minutes 6 seconds, on the XML
regenerated on 10 December 2026 (190,339 notes, 6,248 collated units). This is the whole
suite, with the slow test (about 4 minutes). Other Python versions were not tested.

The count was 438 on 4 December. Of the 51 more, 17 are the test functions added in the
working copy since the last commit: sixteen in `tests/test_engine.py` and one in
`tests/test_colacionada.py` (the absent editions, the gate with the divisions joined,
the Cᵉ window across files, the Paṭṭhāna pages, the hash seed, the DPD's place,
the set-aside readings of Cᵉ and the printed page of Cᵉ, the books the Siamese canon
lacks, the row of AN 3.156 and the three Petavatthu stories). Where the other 34 come
from was not audited here.

A fresh clone was also tried. Before the Cᵉ update it made all 61 XML files. After it,
it made SN 56.11 (63 variants) and the SN I tables (4,331 variants).

Of the 5 skipped tests, 4 need an old commit of the precision study, which is not
included. The other is about the Jātaka, which is not read from GRETIL. One Cᵉ test also needs Node; without it, it is
skipped.

This project ships without scans and applies every approved correction of the Eᵉ text.

`tests/test_engine.py` has the tests of this project that read the whole table and the
editions. Run only those with `python -m pytest -q tests/test_engine.py`. The other files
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
| `test_unknown_says_absent_where_the_pts_lacks_the_unit` | `pts:ausente` prints `Ee:absent` |
| `test_unknown_says_absent_where_the_bjt_lacks_the_unit` | `bjt:ausente` prints `Ce:absent` |
| `test_unknown_says_absent_where_the_table_marks_ke_and_se` | `ke:ausente` and `se:ausente` print `Ke:absent` and `Se:absent` |
| `test_rows_marked_absent_do_not_locate_the_edition` | no row marked absent carries a locator of that edition |
| `test_milinda_rows_say_the_bjt_lacks_them` | the 248 Mil rows carry `bjt:ausente` and no page |
| `test_rows_of_the_books_the_siamese_canon_lacks_say_so` | the 294 Mil, Nett and Peṭ rows carry `se:ausente` and no Siamese locator |
| `test_an_3_156_is_the_pubbanhasutta_and_its_own_unit` | the row `AN 3.156` is the Pubbaṇhasutta, collated and bounded by `AN 3.157`; every edition passes its gate |
| `test_the_three_petavatthu_stories_refer_se_and_ke_elsewhere` | in Pv 17, 37 and 39 Sᵉ and Kᵉ stay out and every entry names them `referred`; the address, the vimāna's text and the gate's measure are required |
| `test_the_gate_reads_a_witness_with_its_divisions_joined` | a divided witness stays out as printed (0.25) and enters joined (1.0) |
| `test_the_trace_gate_table_measures_as_the_gate_does` | `00-gate.tsv` measures as the gate does |
| `test_the_bjt_index_numbers_the_patthana_pages_by_ones` | the index's page step per file; `following` |
| `test_the_ce_window_crosses_into_the_following_files_of_its_book` | Vin VIII.56 reads `vp-pv-5`; Vin II.30 does not cross |
| `test_the_base_spelling_of_a_canonical_form_does_not_depend_on_the_hash_seed` | two spellings of one canonical form: the most frequent wins, in Python and compiled |
| `test_the_set_aside_readings_of_ce_enter_the_note_as_unreliable` | a set-aside reading of Cᵉ enters the note as Eᵉ's does, with its page address and without the page of a P mark |
| `test_the_page_of_ce_is_read_in_the_file_the_collation_cites` | a page of Cᵉ is read in the file the collation cites; two files of MN I share p. 154 |
| `test_the_page_of_ce_bears_out_a_set_aside_reading` | the record keeps the page of a set-aside reading of Cᵉ, and the page reads the reading once where the engine put it |
| `test_the_confirmations_keep_the_rows_of_the_other_editions` | `verify_ce --confirmadas` rewrites the rows of Cᵉ only, and the collation lets a reading of Cᵉ in by them |

Six tests depend on build outputs: the XML, the variants table, the gate table, the
decision log, the volume table and, for `test_the_page_of_ce_bears_out_a_set_aside_reading`,
the published XML of `regenerate` (`build/collated`) with the whole units table. They are
skipped, not failed, when those files are absent. Run the builds first for the full suite.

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
- The apparatus is not compared note by note with the full XML made by `regenerate`.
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
