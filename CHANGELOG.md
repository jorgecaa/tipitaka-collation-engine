# Changelog

## Unreleased

- 23 errors of the digital text of Sᵉ in SN 1–11, read on the scans of the book, are corrected when the text is read
  (`editorial/se/correcciones.json`). The source files are not touched.
  SN I was made again with them: 297,459 notes in the full version and 187,613 in the new style.
- The frequency table of Sᵉ is made again. It was older than the rule of 28 December on footnotes that go on in the
  next line, and still counted 95 pages with that text of notes.
- The frequency tables of Eᵉ, Bᵉ, Cᵉ, Kᵉ and Mᵉ are made again: they were of November and early December. That of Eᵉ
  still counted letters and text of footnotes, and that of Mᵉ 17,738 letters «b». `freq` and `concord-freq` are
  written again in the 61 files.
- The check of the corrections of Eᵉ admits one on a word GRETIL gives in braces when it was read on the scan. «avuso»
  of SN 1.1 is one, and it stopped a complete regeneration.
- DN 22: Eᵉ prints «pe» (DN II 303) where the list of places with only dots had it by error. The row is gone, 4,886
  are left, and the file of DN 14–23 is made again.
- «avuso» of Eᵉ in SN 1.1, where the scan has «āvuso», is corrected with the others of the PTS.
- «rati» (SN 5.7) and «asitakhāyita» (SN 2.26) of Sᵉ leave the list of false readings: the book prints them.

## 0.2.0 — 2026-12-29

The XML files: 297,474 notes in the full version (298,468 in 0.1.0) and 187,614 in the new style (169,310).
Of every 100 readings they should have by their own rules, the new style has 96 and the full version 98.
0.1.0 gave 78.2% and 83.3%, measured in another way: the figures cannot be compared. The README tells each step.

- Each edition is collated alone with the Burmese text, and the notes are joined afterwards.
- The edges of each unit are found in Eᵉ and Cᵉ, and headings are no longer variants. The pages of Cᵉ that
  belong to each unit are worked out beforehand, from the two editions aligned book by book.
- 399 more units are compared: 6,648 in all.
- The Paṭṭhāna has an algorithm of its own. Eᵉ is read there, in the Yamaka and in the Cūḷaniddesa.
- The passages that Cᵉ writes out where the Burmese text abbreviates are recognised.
- Changes of order between editions are told.
- Every reading is given as its edition prints it, with its page, line and word. The line of Cᵉ is a calculation.
- Every reading is looked for in its edition's own text. One that is not at its place is marked unreliable, and
  the new style does not show it.
- Lists of false readings, checked one by one, are applied to the finished files. In the last ones: 4,887 places
  where a note said that an edition inserts «…pe…» and the page has only dots or «etc.», and 42 errors of the
  digital text of Sᵉ. The texts of the editions themselves are not corrected.
- The new style shows `vīriya` / `viriya` in every word, a spelling of the PTS alone, and a spelling that the VRI's
  own note reports. It does not show vowels in contact nor declared abbreviations.
- Cᵉ updated to tipitaka.lk of 27 December 2026, and the VRI text of the same day.
- All the modules of the collation are compiled and must be: it needs a processor with AVX2, uses three cores and keeps
  the dictionary and the editions in memory.
- The complete test suite was not run on this version.

## 0.1.0 — 2026-12-14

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
- The Siamese canon has no Milindapañha, Nettippakaraṇa or Peṭakopadesa: the 45
  volumes the engine reads hold none of the three. Their 294 rows (248, 37 and 9)
  are flagged `se:ausente`, and the card prints `Se:absent` there. That edition
  prints the Milindapañha outside its canon; the text does not enter this project
  (Jorge, 9 December 2026: «Non-Canonical no entra en este proyecto, porque
  pertenece a la lectura comentarial y no al canon pali»). Measured on the XML
  regenerated on 10 December 2026: 7,411 notes in 262 units say `Se:absent` (52
  on 9 December), and two keep `Se:unavailable` (7,527), in SN 24.39 and
  SN 34.35-40, rows in quarantine without a Siamese locator.
- The row `AN 3.156` held two suttas: the VRI paragraph, the Sinhalese page, the
  PTS reference and the SuttaCentral id of the Paṭipadāsutta (VRI §157), and the
  Siamese and Cambodian spans and the commentary of the Pubbaṇhasutta (VRI §156).
  In quarantine, it let the base of AN 3.155 run through §156 while Sᵉ and Kᵉ
  held the Vandanāsutta alone: the gate set both aside (0.133), and 8 notes said
  `Se:unavailable`. The row is now the Pubbaṇhasutta, collated (SuttaCentral
  an3.155, Sinhalese p. 532), and the Paṭipadā's locators are in `AN 3.157`,
  which stays in quarantine and bounds it. Collated alone, AN 3.155 has no notes
  and AN 3.156 has 15, every edition collated in it; in the full collation
  AN 3.156 has 13. The XML has one collated unit more, 6,248 (6,247), and
  190,339 notes (190,320).
- Sᵉ and Kᵉ are not collated in Pv 17, 37 and 39, where they print a verse and
  the address of the vimāna in the Vimānavatthu, as Eᵉ is not (`LINE_VV_REFERRAL`,
  as `PTS_JA_REFERRAL`). Every note names them as referring the passage
  elsewhere, and the card says `Se:abbreviated-passage` and
  `Ke:abbreviated-passage` where 106 notes said `unavailable` of each. The address
  must be printed in the unit's lines, the table must locate the vimāna, and the
  base's vocabulary in the edition's text with the vimāna's must pass the gate's
  threshold: Sᵉ 0.015, 0.007, 0.019 → 0.881, 0.823, 0.853; Kᵉ 0.015, 0.009,
  0.019 → 0.881, 0.821, 0.848. In the full collation of 10 December 2026 the
  three units keep their 21, 65 and 20 notes, each saying
  `Se:abbreviated-passage` and `Ke:abbreviated-passage`.
- The Cambodian edition prints the Serissaka vimāna (Vv 84, `55-vv1.txt`
  3818–4118), which the table marked `ke:ausente`: the card said `Ke:absent` on
  its 111 notes. The row has its Cambodian span and carries `enlace:corregido`.
  In the full collation Vv 84 has 125 notes (111), and Kᵉ reads in 82 of them
  (`paṭidesayiṃsu`, `ālabhantu`, `mahiddhiyā`). The other rows with `ke:ausente`
  were not checked.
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
  readings, 2,946 omissions, 54 abbreviations), beside the 9,966 of Eᵉ. On
  10 December 2026, with 364 of them let in by their page: 6,472 of Cᵉ beside
  9,970 of Eᵉ.
- The printed page is one more route for Cᵉ, as it is for Eᵉ
  (`python -m foureditions.verification.verify_ce`, new). A reading of Cᵉ set
  aside for its score or because one route alone rebuilt it, which its page has
  at the note's place, enters at the next collation. The record beside the XML
  keeps the page of the note with each set-aside reading, and the page is read
  by file (`xml_notes.bjt_page`; in MN I two files share a page number).
  Measured on the XML of 9 December 2026: of 1,903 such readings in the notes
  that exist, the page confirms 374 in 278 units, and the collation lets 371 of
  them in (three are set aside again by union or elision); Eᵉ had 540 on
  8 December. With those 374 written into the file, the full collation of
  10 December 2026 lets 364 in: ten stay set aside, in seven of them because the
  page alone rebuilds the note. The file of confirmations keeps the rows of Eᵉ
  and those of Cᵉ whose note is no longer set aside.
- The validator of Eᵉ (`ee_validators`) takes its notes by the card only, and
  the card no longer names Eᵉ where it has a set-aside reading: on the XML of
  9 December it finds 31 notes and confirms none. Its `--confirmadas` is not run
  until it reads those readings; `verify_ce` leaves the rows of Eᵉ as they are.
- Adds the new style (`tipitaka-new_style`): the same 61 files with only the notes a
  printed critical apparatus shows, and no unreliable readings. A complete regeneration
  ends by writing it. On 14 December 2026 it keeps 169,310 of 298,468 notes.
- No shortcuts in the score: a reading is reliable only by its own score and the
  verification rounds. The literal search, the printed page (for Eᵉ and Cᵉ) and the other
  indirect routes described above are off. In the regeneration of 13-14 December 2026,
  377,842 readings are reliable (411,068 before); coverage is 83.3% in the full XML and
  78.2% in the new style.
- A regeneration runs only with the compiled (Cython) modules.
