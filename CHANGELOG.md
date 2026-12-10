# Changelog

## 0.1.0 — unreleased

- Builds SN 56.11 (63 variants) and SN I (4,331 variants, tables only).
- Bundles the sandhi splitter. A missing splitter is now an error.
- `build` and `clean` remove only what they can make again.
- States separate licences for code, splitter data and source texts.
- Reproduces the full SN I XML byte for byte with `regenerate`.
- Cᵉ updated to tipitaka.lk commit ae84b8fb (1 December 2026), with its frequency
  table and search index. The XML files now differ from those made with the older text.
- Includes the source texts; requires `dpd.db` for the full XML.
- Collation leaves one processor core free, runs at low priority and limits its
  processes to the memory available.
- Adds the Cūḷaniddesa page table needed by the full collation.
- Documents the engine rules, settings and the `regenerate` command.
- The witness gate measures a witness once more with its word divisions joined to
  the base's when it falls below the threshold (`GATE_AFTER_DIVISIONS`). Cᵉ enters
  the Paccanīya units of the Paṭṭhāna (VI.2–VI.6) and Eᵉ enters Dhs I.6; measured
  over every unit, no witness leaves. `00-gate.tsv` gains the column
  `overlap_joined`.
- The Cᵉ window crosses into the following files of its book
  (`BJT_WINDOW_CROSSES_FILES`). Cᵉ enters Vin VIII.56 and Paṭṭh IV.1, and 142 units
  read other pages of Cᵉ than before; none falls under the threshold.
- The BJT index numbers the pages of the seven Paṭṭhāna files by ones, as the
  edition does.
- The units table gives a page of Cᵉ to 21 units that had none (SN 35.34–35.52
  among them) and moves it in 35 (Vin I.16, Vin II.123, Paṭṭh III.1, Paṭṭh V.2,
  AN 3.37, AN 4.150, AN 8.32, SN 45.85-89 among them). The rows corrected against
  the page text carry `bjt:corregida`.
- The 248 rows of the Milindapañha are flagged `bjt:ausente`: the Sinhalese
  edition does not contain the book, and the card prints `Ce:absent`.
- The card prints `absent`, not `unavailable`, for a row flagged `ke:ausente` or
  `se:ausente`, as it already did for `bjt:ausente` and `pts:ausente`.
- Adds two measurements to `research/precision`, `measure_gate_divisions.py` and
  `measure_bjt_window.py`, and lists in `ref` the flags `ke:ausente`,
  `bjt:corregida` and `bjt:pagina-añadida`.
- The DPD is looked for inside the project: `/dev/shm/dpd.db` when it is not
  empty, and if not `data/dpd/dpd.db` (`FOUREDITIONS_DPD` rules if set). No
  route leads to a neighbouring repository, and the fingerprint of the
  regeneration names the file the lexicon opens.
- The base word chosen for a canonical form that the base prints in two
  spellings (`tesaṃyeva`, `tesaññeva`) no longer depends on Python's hash seed:
  the most frequent spelling is taken. DN 27 came out with 516 or 519 entries
  from one run to the next; it now gives 519. Adds
  `research/precision/measure_hash_seed.py` to look for another case.
- Cᵉ follows Eᵉ's procedure for a reading the collation set aside. Where the card
  said `Ce:variant`, `Ce:omits` or `Ce:abbreviates`, the note now carries it as
  `<rdg wit="Ce" … unreliable="true"/>` and the card no longer names Cᵉ there.
  Eᵉ cites the page of the P mark; Cᵉ cites the word address the collation
  checked on its page (`at`), when it checked one. Eᵉ keeps its card in the books
  where it is not measured; there Cᵉ goes on. Measured on the published XML of
  9 December 2026: 6,839 readings of Cᵉ enter the notes that exist (3,839
  readings, 2,946 omissions, 54 abbreviations), beside the 9,966 of Eᵉ.
- The printed page is one more route for Cᵉ, as it is for Eᵉ
  (`python -m foureditions.verification.verify_ce`, new). A reading of Cᵉ set
  aside for its score or because one route alone rebuilt it, which its page has
  at the note's place, enters at the next collation. The record beside the XML
  keeps the page of the note with each set-aside reading, and the page is read
  by file (`xml_notes.bjt_page`; in MN I two files share a page number).
  Measured on the XML of 9 December 2026: of 1,903 such readings in the notes
  that exist, the page confirms 374 in 278 units, and the collation lets 371 of
  them in (three are set aside again by union or elision); Eᵉ had 540 on
  8 December. The file of confirmations keeps the rows of Eᵉ and those of Cᵉ
  whose note is no longer set aside.
- The validator of Eᵉ (`ee_validators`) takes its notes by the card only, and
  the card no longer names Eᵉ where it has a set-aside reading: on the XML of
  9 December it finds 31 notes and confirms none. Its `--confirmadas` is not run
  until it reads those readings; `verify_ce` leaves the rows of Eᵉ as they are.
