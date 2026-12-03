# Limitations

This standalone repository runs the collation engine directly, without the
complete Four Editions critical-edition workflow. The limits below are
deliberate and affect how the output should be read.

## Collation scope

- The single-unit target collates one sutta, SN 56.11.
- The volume target collates SN I, 271 units.
- `regenerate` builds the full SN I XML and the other volumes. All 61 were built on
  3 December 2026 with no engine errors; their readings were not all checked one by one.
- The base edition is always the VRI.
- The engine is run per unit; the volume target does not reproduce the full
  project’s 61 XML documents, review workflow or publication pipeline.

## Known issues in the full SN I XML

A separate check compared `s0301m.mul.xml` with the source texts (3 December 2026).
The figures below were checked with the Cᵉ text of 26 November 2026, before its update.

The base text is identical to the VRI file. Of the 5,710 recorded readings and
omissions, 5,643 passed. Most of the other 67 could be matched only in part.

The cases below are kept as they are, so that the XML stays reproducible. This list
does not say which reading is better.

| Note | What was found |
|---|---|
| SN 1.78, notes 3 and 4 | Eᵉ is given as `pāpikañca`, and as omitting `ca`. The Eᵉ file has `pāpiyaṃ ca`; an approved correction changes `pāpiyaṃ` to `pāpikaṃ`. `ca` is present. |
| SN 4.24, note 4; SN 4.25, note 33 | Kᵉ is given as omitting `na`. The Kᵉ file has `jane na`; the base has `janena na`. |
| SN 2.29, note 47 | Eᵉ `asaṃsattho` is given as a variant of `āraddhavīriyo`. The base has `asaṃsaṭṭho` just before. |
| SN 4.23, note 8 | `godhiko` (Cᵉ Eᵉ Kᵉ Sᵉ) is given as a variant of `vimuttiyā`, next to a base abbreviation (`…pe…`). |
| SN 7.10, notes 10 and 23 | The note shows `-koṭṭhasmi-`. The recorded reading is `tucchakoṭṭhasmiṃ`; the final `ṃ`, the only difference, is hidden. |
| SN 3.18, note 12; SN 3.19, note 26 | The Kᵉ page is one too low: 239 for 240, and 245 for 246. |
| SN 4.25, note 54 | The Cᵉ reading includes `therā`, a bracketed label in the source. |
| Eᵉ: SN 1.4 n. 1, 1.10 n. 1, 1.21 n. 1, 1.41 n. 2, 1.71 n. 1, 2.8 n. 1, 2.10 n. 1, 4.25 n. 4. Kᵉ: SN 2.10 n. 17, 3.10 n. 7, 4.20 n. 13. Sᵉ and Cᵉ: SN 4.25 n. 4 | Section titles are recorded as running text. In Cᵉ 4.25, a title stands between the two words. |
| Kᵉ: SN 2.23 n. 2, 6.5 n. 9, 6.6 n. 10, 6.14 n. 22 | The reading is part of `athakho`, printed as one word. |

Not checked: scanned pages, frequencies, the two DoP notes and the notes that were
not published. 66 of 12,264 base page numbers did not match the checker's own count;
the cause is unresolved. The check is weak on one point: a note moved to another place with the
same word was detected in only 10 of 20 trials.

## Editorial layers

The standalone targets do not apply:

- the complete reviewer decisions;
- correction layers beyond the PTS corrections included in `editorial/pts/`;
- the abbreviation and attestation layers of the complete project;
- AI judgements or model-assisted review.

The included PTS corrections cover 42 volumes; only those on the pages read by a
build take effect. The volume report states how many approved corrections fall inside the
window.

## External resources

The following are not used:

- a DPD database, needed only by `regenerate` and `sn1-full` (the bundled sandhi splitter carries data derived from DPD);
- OCR clients, credentials or scan images.

The CLI requests the compiled path by default
(`FOUREDITIONS_ALINEADOR=c`). It runs only if the accelerators have been built
with `make cython`; otherwise the engine uses pure Python. This is intended to
change performance, not the rules; see
[pipeline.md](pipeline.md#5-per-block-collation).

## Per-variant trace

The trace covers stage boundaries:

- witness gate;
- collation form;
- window trim;
- blocks;
- prepared texts;
- CollateX tables;
- engine diagnostics.

It now includes `08-decisions.jsonl`: one record per rule application that
changes a row or a reading, with the base-word range, the witness and the
before/after text. For each of the 63 unit variants or 4,331 volume variants,
the trace still does not say which combination of every predicate —`_additions`,
class-b absorption, coverage, mark inspection, transposition, sandhi— kept or
discarded the reading. Predicates internal to the row loop remain aggregate
counts in `07-diagnostics.json`.

The volume target traces one sample unit, not all 271.

## TEI

- The XML is well-formed and follows the TEI structure used here.
- It is not validated against an external TEI schema.
- It is not compared note by note with the full Four Editions XML.
- The base text is normalised: punctuation, case and some sandhi distinctions
  are not diplomatic.
- The apparatus is inline; `<lem>` and `<rdg>` are part of the paragraph.

## Textual windows

- PTS and BJT are cited by page, so their windows include neighbouring text.
- The engine trims the window, but front matter may remain and be recorded as an
  addition. The Eᵉ uddāna in the single-unit alignment is an example.
- The VRI window may include the next unit’s title. The build cuts it and excludes
  its variant; the report declares the cutoff.
- A witness’s silence is not written as agreement. `=` means no supported
  difference, not proof of identical reading.

## Reproducibility

- The single-unit build is byte-identical across consecutive builds when the
  provenance is not rewritten by a new `fetch`.
- The volume output contains per-unit wall-clock times and a provenance
  timestamp, so it is not byte-identical. Counts and structure are stable.
- Timings depend on machine, load and the traced sample unit.

## Language and inherited data

- The documentation in this directory is English.
- The copied Four Editions engine keeps upstream comments and docstrings, which
  mix English and Spanish.
- Some engine JSON fields remain Spanish (`lectura`, `quiet`, `qnullq`,
  `volumen`, `pagina`, `de`, `a`). They are documented in
  [glossary.md](glossary.md); renaming them would diverge from the upstream
  engine.
- The Cambodian and PTS/GRETIL source data retain their own notices.

## Licences

The code and text licences differ. In particular:

- VRI is non-commercial with attribution;
- BJT is CC BY-ND;
- GRETIL/PTS is CC BY-SA;
- the project's own code and CollateX are GPL-3.0;
- the sandhi splitter code is GPL-3.0 and its data CC BY-NC-SA 4.0 (no commercial use);
- generated XML files contain the VRI text and are for non-commercial use only.

This repository does not grant rights over the source texts. See
[`NOTICE.md`](../NOTICE.md).

## What would be needed for a full edition

- The complete editorial decision set and correction layers.
- DPD and the optional accelerators, at their pinned identities.
- A rule-by-rule trace for every variant.
- A TEI schema validation and a note-by-note comparison with the full XML.
- A review interface and the publication pipeline.

Those are outside this standalone package.
