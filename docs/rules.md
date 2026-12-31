# Engine rules and constants

This page explains the rules that decide the result. Read [pipeline.md](pipeline.md)
first. File names are relative to `src/foureditions/`.

The base edition is fixed: it is always the VRI (Bᵉ). Choosing another base needs
code changes: `BASE` in `alignment/collate.py`, and `normalize()` in
`alignment/pali_norm.py`, which rejects any other target.

## 1. What text is read

| Edition | Text read |
|---|---|
| Bᵉ | from the unit's paragraph to the next unit's paragraph |
| Sᵉ, Kᵉ | the line span in the unit table |
| Eᵉ, Cᵉ | a page window, starting at the cited page |
| Mᵉ | the linked SuttaCentral segments |

`pali_norm.document()` reads the cited page and the next one for Eᵉ and Cᵉ. The
collation window in `collate.texts()` can be longer.

**The windows of Cᵉ are prepared.** Since 25 December 2026 each unit collated with Cᵉ has
its first and last word of Cᵉ written in `data/units/ce-ventanas.json`, as sheet and
order of the word in it (`docs/PLAN-ventanas-ce.md`). The two editions are aligned word
by word over the whole book, so that where two neighbours say the same the order of the
book decides, and each border falls between the last word paired with one unit and the
first paired with the next; titles, colophons and uddānas go by what they are. The
collation reads those sheets, cuts there, and asks neither the table's page nor the trims
of [section 4](#4-preparing-a-witness). A row whose words have moved is not used: that unit
keeps the rule below and is counted in its report. `FOUREDITIONS_CE_WINDOWS=0` turns the
prepared windows off. The file is made by
`python -m foureditions.alignment.ce_windows_build --write` (about a minute and a half
with three processes); `--check` says whether it is what the sources give today.

**When Cᵉ runs past the end of its file.** The window of Cᵉ ends where the next
unit's page begins, or at a cap derived from the unit's length (`limit`). A unit
that runs past the end of the BJT file its page is in is read on through the
following files of its book, under the same cap (`BJT_WINDOW_CROSSES_FILES`): Vin
VIII.56 opens at `vp-pv-2:264` and ends in `vp-pv-14`. Every page keeps its own
citation (`file:page`), so a unit read in several files cites several volumes.
`research/precision/measure_bjt_window.py` measures the switch over every row
whose window reaches the end of its file; its summary is beside it. Measured on
9 December 2026 over 191 such rows: 142 read other pages, none falls under the
threshold, none ends with fewer Cᵉ words, and none loses Cᵉ at the gate. Cᵉ
enters in Vin VIII.56 and Paṭṭh IV.1. The longer text of Cᵉ moves the alignment
of the other editions in 32 units: 412 sites are said in another note, and 48
are no longer said where they were (`bjt_window_silent.tsv`); 31 of these are
said again within 40 words. Of the other 17, nine are Mᵉ compound abbreviations,
six are sandhi spellings of Eᵉ or Sᵉ, and two are `dosassa` in AN 4.277-303.

**When Mᵉ is too short.** If the linked text has fewer than `SHORT = 0.8` of the
base words, the engine reads the following ids. It stops at the next unit's
citation, or once it has read `base words × WORDS_PER_BASE (1.25) + MARGIN (300)`
words. Some units are excluded by a table in `alignment/collate.py` (after
`MS_SPAN`). The rule is in `sources/ms.py`.

## 2. Normalisation

Applied to every edition: one sign for niggahīta, `ṃ` before `k`/`g` becomes `ṅ`,
quotation marks, dashes and spaces are evened out, abbreviation marks become
`…pe…`, and letters become lower case. Hyphens and apostrophes are then removed
for comparison.

| Edition | Extra rules |
|---|---|
| Bᵉ | a split `…pe. …` is read as `…pe…` |
| Sᵉ | embedded PTS references and note calls are removed; the text of a page ends at its first note: unmarked lines after it go on with the note (99 places read, `se._note_goes_on`, 2026-12-28) |
| Kᵉ | `nṭ` becomes `nt`; then the Sᵉ rules |
| Eᵉ | English headings and recognisable Roman numerals are removed; `-pe-` becomes `…pe…`; `â î û ê ô` become `ā ī ū e o`; `º` becomes `°`; note digits are removed |
| Cᵉ | formatting marks, `{…}` note calls, Kathāvatthu labels and two Roman verse numbers are removed |
| Mᵉ | only the abbreviation marks, besides the common rules |

**Hyphens at a PTS line end.** The engine counts, in the GRETIL text, how often
the two pieces occur with a hyphen and how often joined. It keeps the hyphen only
if the hyphen is more frequent. These counts are cached. **The standalone build
counts only the GRETIL volume being collated**, so using more volumes may change
the result.

**PTS apostrophes.** `_pts_apostrophe()` can join an elision (`tath' eva`) when
signs are off. By default `SIGNS` is on: the sign is kept during normalisation,
then removed for comparison without joining words printed apart.

## 3. Which witnesses are admitted

The score is: distinct base words of four or more letters that also occur in the
witness, divided by all such base words. It is 0 if either side has none. The
direction matters: extra witness text is not penalised.

A witness below `WITNESS_THRESHOLD = 0.30` is left out and reported.

Below the threshold the witness is measured once more, after `_join_divisions` has
joined the divisions the base writes as one word —Cᵉ prints `na kusalaṃ` where the
VRI prints `nakusalaṃ`— (`GATE_AFTER_DIVISIONS`). When that measure passes, the
witness is admitted and the report says so with both scores. Only the admission
changes: what is collated is what the preparation below yields, as before. In the
Paccanīya sections of the Paṭṭhāna 29–45 % of the base's words begin with that
joined `na`: Cᵉ measured 0.15–0.22 there as printed, and 0.72–0.82 once joined.
`research/precision/measure_gate_divisions.py` measures the switch over every
unit; its summary is beside it. Measured on 9 December 2026 over the 6,255 units
the collation reads: no witness leaves. Cᵉ enters in Paṭṭh VI.2–VI.6 and Eᵉ in
Dhs I.6 (0.19 → 0.845); Kᵉ, Sᵉ and Mᵉ enter nowhere.

Sᵉ stays out in three units only (`gate_stays_out_by_reason.json`): Pv 17, 37 and
39, where the Siamese edition prints a verse and refers to the Vimānavatthu
(0.01–0.02). There it is not collated, as Eᵉ is not, and the card says
`Se:abbreviated-passage`. Three things are the evidence (`LINE_VV_REFERRAL`): the
address is printed in the unit's lines, the table locates the vimāna in that
edition, and the base's vocabulary in the Siamese text with the vimāna's passes
the threshold (0.82–0.88). Kᵉ prints the same reference and gets the same card.
AN 3.155 no longer stays out: its row was repaired in the table on 9 December
2026 (the Pubbaṇhasutta, `AN 3.156`, is its own unit), and Sᵉ and Kᵉ enter both.
On the XML of 10 December 2026 two notes say `Se:unavailable`, in SN 24.39 and
SN 34.35-40: rows in quarantine, released for the collation, without a Siamese
locator.

### Where Eᵉ is out of scope

**Read this before measuring, scanning or changing anything that touches Eᵉ.** By the
project owner's decision (16 November and 7 December 2026), the general engine reads no Eᵉ in
three works, and they are left out of its measurements. Since 24 December 2026 (his decision
too) Eᵉ enters there **by another way**: see
[Works collated on their own path](#works-collated-on-their-own-path). What this section says
holds for the general engine and for every figure measured on it.

| Work | Units left out (those in the XML) | Why |
|---|---|---|
| Yamaka | all: Yam I.1–I.7, II.1, II.3, II.5 | the PTS abbreviates too much |
| Paṭṭhāna | all: Paṭṭh I.1–I.3, II.1, III.1, IV.1, V.1–V.3, VI.2–VI.6, VI.8–VI.13, VI.15–VI.20 | too many repetitions, which the PTS abridges; no note has a PTS page |
| Cūḷaniddesa | all: Nidd II 5–23 | the PTS source has only pp. 1–73, the root verses without the commentary |

«The Paṭṭhāna without a PTS page», as other pages and comments say, means all of it: in an XML made before the own path each of their notes has `Ee="absent"`. The Mahāniddesa (Nidd I) and
the other Abhidhamma books are **not** left out.

What follows from it:

- No measurement, sample, count or test of Eᵉ includes these units. Remove `Yam`, `Paṭṭh`
  and `Nidd II` from the list of units first.
- A silence of Eᵉ there is not an omission. The PTS abridges the passage, or the
  source does not have it.
- If a change to the **general engine** makes readings or omissions of Eᵉ appear there, the change is
  wrong. It is not a gain. On 21 December 2026, collating each edition alone gave Eᵉ
  11,554 readings in Paṭṭh I.3, where the published XML has none: 9,991 of them were
  silences told as omissions. `_tables_apart` (`alignment/collate.py`) now keeps out the edition
  that the common table sets aside, and Eᵉ no longer enters there at all.

The code enforces it since 22 December 2026, with one definition: `EE_OUT_OF_SCOPE` and
`ee_out_of_scope(unit)` in `alignment/collate.py`. `texts` gives no PTS text for these
units, so Eᵉ is in no table, and `out_of_scope` in `verification/ee_validators.py` asks the
same function. Two tests in `tests/test_engine.py` check it. Write no second list: use
that function.

Before, Eᵉ entered in Yam I.4 and Paṭṭh I.1, I.2 and III.1. An XML made before that date
still has its readings there; do not count them.

### Works collated on their own path

`alignment/own_path.py` says which way each unit goes (`docs/PLAN-patthana.md`, phase 6).

| Work | On its own path | By the general engine |
|---|---|---|
| Paṭṭhāna, 27 units | all the editions, cell by cell (`patthana_align.py`) | nothing |
| Yamaka, 10 units | Eᵉ (`ee_apart.py`) | the other editions |
| Cūḷaniddesa, Nidd II 5–23 | Eᵉ, the root verses only (`ee_apart.py`) | the other editions |

- **What goes with what is worked out beforehand** and read from a file:
  `data/units/patthana-ventanas.json` and `data/units/ee-aparte.json`. Each keeps the hash of the
  texts it was made from; with other texts the collation stops and says how to make it again.
- **A word cut short is never a variant** (`r.kh.` for `rūpakkhandho`, `°paccayā`): it says nothing.
  The note is silent about Eᵉ and its card says `Ee:abbreviated-passage`.
- **What the book leaves out by its scheme is not an omission**: what a mark `…pe…` or a word cut
  short stands for, a sentence of more than six words, a passage it does not print.
- **The score comes from the routes** that reach the note at its place. In the Paṭṭhāna they are
  the letters around it, the order and the question it is in; in the other two, the letters, the
  order and the likeness of the paragraph. In the Paṭṭhāna a fourth counts beside the order, never alone or with another:
  the letters just before and just after the place it cites are the base's (`vecinas`); a neighbour that varies too is compared as its own note says it. Two or more: 0.99 (0.96 in the other two). Fewer: 0.8 (0.84), and the note is marked
  unreliable. A passage written out in full has no route and no score, but in the Paṭṭhāna, where it is demonstrated if
  the order and fourteen letters on each side, one by one, bear it out. The figures are in
  `editorial/cotejo/fiabilidad-camino-propio.json`; they come from two samples **judged by a language
  model**, not by a person.
- `COLACIONADA_CAMINO_PROPIO=0` sends every unit back to the general engine, without Eᵉ.

## 4. Preparing a witness

1. **Word division** (`_join_divisions`). Two or three words are joined, or one is
   split, only to match words found in the base. A joined witness form is
   replaced by the base word of the same canonical form; when the base prints
   two spellings of that form, the most frequent is taken, the first read
   between equals (`FORMS_S_MOST_FREQUENT`), so that the result does not depend
   on the order Python walks a set in.
2. **Sandhi splitter** (`_by_sandhi`). It is the last attempt, for a word of six or
   more letters that is not in the base. The splitter proposes up to 8 readings
   (`SANDHI_CANDIDATES`). The first one that is a word sequence of the base is
   used. If none is, the word stays as it is.
   In an earlier test, SN I had 4,346 variants without the splitter and 4,332 with it.
3. **Window trim** (`trim_window`). Anchors are words that occur once in the base
   and once in the witness, in the same order. The text is cut at the first and
   last anchor, allowing for the base words outside them, plus
   `ANCHOR_MARGIN = 20` words. With fewer than two anchors nothing is cut.
   In Sᵉ and Kᵉ an edge that opens or closes with the base's own words is not cut
   when the text kept pairs with the base five words better (`OWN_EDGE`): the
   anchors had taken another copy of the formula (SN 46.77-88).
4. **Windows read one by one** (`WINDOW_EXCEPTIONS`). Where the cut keeps a
   neighbour's text and loses the unit's own, the window is written down by hand.
   On 27 December 2026 every cut that pairs far fewer words than its page was read:
   94, of which 23 were wrong. A word of the window with no address of its own on
   the page stays in it.

## 5. Blocks

A base of at least 800 words is divided at words that occur once in the base and
once in every witness. Each block before the last has at least
`WORDS_PER_BLOCK = 400` base words.

Such a word may be a title printed in another section. It does not cut when it
crosses more long passages (`CROSSED_NGRAM = 8` words, found once in each text)
than there are single words crossing the same passages (`CROSSED_ANCHORS_OUT`).
In Yam I.7 five titles of Mᵉ, up to 4,596 words away, had given 230 false readings.

A block over `BLOCK_LIMIT = 14000` words is divided again. If that fails, the
fewest possible witnesses are left uncollated there and reported. Cuts can also
use a witness's own five-word anchors (`OWN_ANCHOR_NGRAM = 5`). If nothing works,
`TooBigBlock` is raised. In the separate Mᵉ call, the block is cut by the long
passages of Mᵉ; if that is not enough, Mᵉ is left out of it.

A block of one witness over `LONG_SPAN = 8000` words is cut inside the passages
found once in each text, where those in a row at the same distance add up to
`LONG_PASSAGE = 24` words: every 400 words, and around each place where one text
has over `LONG_SHIFT = 20` words more.
Without it, CollateX lost the place by a paragraph in Yam II.5 (Kᵉ, Sᵉ, Cᵉ).

A witness left uncollated in a stretch is collated there after all when its long
passages cut the stretch into pieces of 8,000 words at most: it prints the text.
This concerns Kᵉ in Paṭṭh I.3 (39,508 words); Eᵉ, which abridges it, stays out.

**A stretch that slipped is paired again** (`PAIRED_AGAIN`). CollateX does not look
for the best pairing of the whole, and one word equal by chance can tie a clause to
the next one. In a table of the base and one witness, the two texts are paired in
order once more, by their spelling. Between two places where both agree, the new
pairing is taken only if it wins three words and sets two words fewer against words
that are not theirs. So SN 12.66 (Cᵉ) no longer reads «dakkhinti» for «passanti». A
silence that only moves among equal passages stays where it was.
Where the PTS tells each term with «k. h.», three times or more, the new pairs must
also keep 80 % of the equal words (`PAIRED_KEPT`, `TERMS_TOLD`): in Vin VI.3 one long
silence cost less than the short ones, which were right. The last word of a
stretch keeps a row of its own when both forms are near (`_near`): «upapajja →
uppajje», AN 3.34, Eᵉ.

An omission is checked by a direct comparison (`DISPROVED_BY_COUNT`): if every word
of it stands in the witness between the same two words before and after, as many
times as in the base, the witness prints it, and the stretch is paired again. It is
counted because one copy proves nothing in a formula: in AN 2.33-42 the VRI has
«namo tassa…» three times and Cᵉ two, and that omission is true. The note is not
simply deleted, since the same slip often leaves a false reading beside it.

**Tokens.** `_tokens()` divides each word with `\w+\s*|\W+`. Each piece keeps the
number of its word.

## 6. Abbreviations

| Constant | Value | Meaning |
|---|---|---|
| `colony.WINDOW` | 20 | words used to test where an abbreviated text resumes |
| `colony.NEIGHBORHOOD` | 6 | how close three aligned words must be to count as a run |
| `expansion.KEY_WORDS` | 5 | opening words tried as a search key |
| `expansion.MINIMUM_KEY` | 2 | shortest key |
| `expansion.PAGES` | 4 | pages read after a match |
| `expansion.LIMIT` | 900 | longest passage opened, in words |
| `expansion.DEPTH` | 2 | times an opened passage is opened again |

- **A word of the PTS cut short with its point is no reading** (`PRINTED_TRUNCATION`): `dukkhas.` for
  `dukkhasamudayo`. One that ends in `m` or `n` (`dvem.` for `dvemāsappaṭicchannānaṃ`, Vin VI.79) may also be
  a niggahīta at the end of a sentence: it counts as cut only where the reading is the base's words, in
  order, and lacks three letters or more (`cut_at_a_nasal`, 2026-12-28).
  So too a form the pages also print elided: `aṭṭh. bhed.` for `aṭṭhārasa bhedakaravatthūni` (Vin VIII.56)
  is cut, `aṭṭh’ eva` is not.

## 7. Mᵉ is collated apart

Mᵉ is compared with the base in its own call, because adding it to the main table
moved the other editions. `aparte=True` marks that call; it changes how oversized
blocks are handled. `agree`, `quiet` and `collated` gather agreements, reasons for
silence and admitted witnesses. Mᵉ readings join a note only when its position and
lemma are exactly equal; otherwise they get their own note.

The headings of its editors («13. Nīvaraṇanīvaraṇasampayuttaduka») are no part of a reading (`HEADINGS_OFF_READINGS`,
2026-12-28). They hung from the word before or after: Dhs I.1, `nīvaraṇā nīvaraṇanīvaraṇasampayuttaduka` for `nīvaraṇā`.
Their words are taken out of the reading, by its address, where that brings it nearer the lemma. If what is left is the
lemma, or the same words joined by sandhi, there is no note. A reading that is all heading stands, against the VRI's title.

## 8. Cutting the next unit's title

The VRI text can end with the next unit's title. The engine searches backwards for
the **last** exact occurrence of that title and cuts there. It does this in the
comparison text and in the displayed text. Trailing punctuation and numbers such
as `2.` are also removed from the displayed text.

**A title and the text after it are two notes** (`TITLE_NOTE_APART`, 28 December 2026). One edition's reading ran from
the unit's title into its text, and joining the notes took the other editions with it: in SN 1.4 the note on
`accentisuttaṃ sāvatthinidānaṃ` gave `accentisuttaṃ` as the reading of Kᵉ and Sᵉ, which only lack the place. Each edition's
note is parted before they are joined: title against title, text against text. What is title is told by the edition's
layout, and where the layout does not say it, by the words (`_title_head`). Titles are still not shown in the new
style. Not covered: titles inside a unit, and SN 49.1-12 and Vin V.82.

## 9. What a note says of a reading that was set aside

The composition of the XML sets claims aside by rules in `apparatus/collated.py`:
a reliability score under 0.93, a single route to the reading, the truth
verification, crossed pairs, the abbreviation marks, among others. Four of them are
the same in every edition:

| Rule | What is set aside |
|---|---|
| `DISCARD_BY_FORM` | a one-word reading that differs from the base only by a retroflex for a dental or by a nasal, beyond the first three letters, where the frozen list of pairs (`revision-pts/descarte-pares.json`) does not keep it |
| `DOUBLE_VYA_SPELLING` | a doubled consonant, or `vya` for `bya` |
| `UNION` | two words joined, or one split, where only the junction changes |
| `ELISION` | a word with its vowel elided before the next word (`so agāravo` / `sagāravo`) |

`REVISION-MANUAL.tsv` lists every claim set aside, with its reason.

Two spelling readings are written as readings: the first of each type in a book,
for each edition (`FIRST_SPELLING`), and one that the other three collated
editions read alike against the base (`SPELLING_IF_ALL`).

Every other claim stays out of the note, and the note's card (`unknown="…"`,
`apparatus/unknown.py`) says why. `spelling` and `vowel` carry the form the
edition prints, in `unknown-reading`.

**Eᵉ and Cᵉ go further** (`UNRELIABLE`, 9 December 2026). Where the card would say
`variant`, `omits` or `abbreviates`, the note carries the reading as
`<rdg wit="Ee" … unreliable="true"/>` or `<rdg wit="Ce" … unreliable="true"/>`,
and the card no longer names the edition there. Eᵉ carries the page of the note's
P mark (`facs`). Cᵉ has no mark by note: it carries the word address the collation
checked for its reading on its page (`at`, `at-check`, `raw`), or nothing. An
omission carries no page. Eᵉ keeps its card in the books where it is not measured
(for the general engine, the Yamaka, the Cūḷaniddesa and the Paṭṭhāna: see
[Where Eᵉ is out of scope](#where-eᵉ-is-out-of-scope)); there Cᵉ goes on.

Measured on the XML regenerated on 2026-12-09: Eᵉ has 9,966 unreliable readings
in its notes (5,284 readings, 4,653 omissions, 29 abbreviations) and Cᵉ 6,839
(3,839 readings, 2,946 omissions, 54 abbreviations). Of the 3,839 readings of
Cᵉ, 2,254 carry the word address (2,196 literal, 58 of a division). Of the rest,
943 are Cᵉ's own text where the collation placed no reading of it, 312 have no
traced address, 310 are texts the marking stage read on the page, with no entry
in the record, and 20 have an address the collation checked as transformed,
which is not written.

**The printed page is one more route** (Eᵉ since 8 December 2026; Cᵉ since
9 December 2026, Jorge: «es copiar lógica y procedimiento según sea posible»,
«Hazlo»). A reading set aside for its score, or because one route alone rebuilt
it, that the edition's printed page has at the note's place, enters. A validator
decides it, one by edition, with the same question and the same verdicts:
`verification/ee_validators.py` (Eᵉ) and `verification/verify_ce.py` (Cᵉ, which
takes `locate`, `order` and `finished` from Eᵉ's).

1. **The page.** Eᵉ reads the page of the note's P mark. No note of Cᵉ has a
   mark: the collation gives the page of the lemma in Cᵉ (`paginas`), and the
   record beside the XML keeps it with each set-aside reading (`apartan.pagina`,
   `file:page`). The page is read by file, because one volume of the BJT holds
   several files; two pages of MN I are in two files each (p. 154: `mn-1` and
   `mn-1-2`; p. 308: `mn-1-2` and `mn-1-3`).
2. **What the page reads there** (`silence.classify`): another text, the lemma,
   an omission, an abbreviation, a title, or nothing found. Eᵉ's validator takes
   a note by its card (`Ee:variant`); Cᵉ's takes it by its card (`Ce:variant`)
   or by the unreliable reading the note carries.
3. **The verdict.** `validada`: the page reads the set-aside reading.
   `validada-inicio`: its beginning. `grafía`: the page has the lemma, and the
   reading is the lemma in another spelling. `base-contra`: the page has the
   lemma, against another reading. `otra`, `omite`, `abrevia`, `título`, `sin
   sitio`: the page reads a third thing, or the site cannot be had.
4. **The check** (`locate`). The reading must stand once on the page between the
   words of the VRI at each side of the lemma, on word boundaries, every part's
   letters equal (canonical forms: spelling does not count), within 25 page
   words of the place the engine aligned. With two neighbours that do not stand
   as printed, one on each side; with a reading that reaches a neighbour, the
   other side's neighbour alone. A `validada` that fails the check is
   `validada-sin-comprobar`. On one page, the places go in the order of the
   notes.
5. **The confirmations.** With `--confirmadas`, the `validada` readings set
   aside for their score or for one route alone are written to
   `editorial/cotejo/pagina-confirmada.json`. The next collation lets them in
   (`collated.PRINTED_PAGE`), matched on the unit, the base position of the
   lemma's last word (`posicion`) and the witness, the letters of the reading
   being equal. The verification then counts the page as one more route
   (`verify.PRINTED_PAGE`): with one other route the reading stands; alone it
   is «solo la reconstruye un camino: página».
   Both switches are off since 13 December 2026: the list is kept, and lets nothing in.
6. **Checked one by one.** `editorial/cotejo/pagina-una-por-una.json` is a short
   list of readings read each on the image of its page (23 December 2026: two of
   SN 2.29 and one of Vibh I.17). Only its rows count as reliable, whatever set
   them aside (`collated.confirmed_one_by_one`, `verify.one_by_one`); the
   threshold and both switches stay as they are. A note that carries a word the
   page does not print (`relleno` in the record) must not enter: as a reliable
   note it would be published whole.

```bash
PYTHONPATH=src python -m foureditions.verification.ee_validators   # the report of Eᵉ, read only
PYTHONPATH=src python -m foureditions.verification.verify_ce --confirmadas
```

Both read the tree `regenerate` wrote: set `FOUREDITIONS_SALIDAS=build/collated`.
Each writes its report to its `informes/`. The confirmed readings enter at the
next `regenerate --all`. `verify_ce --confirmadas` rewrites the rows of Cᵉ of
the file only: those of Eᵉ stay, and so do those of Cᵉ whose note is no longer
set aside, since without its row the next collation would set the reading aside
again. `ee_validators --confirmadas` writes the rows of Eᵉ only (see the limit
below).

**A limit of Eᵉ's validator.** It takes Eᵉ's notes by the card only, and since
8 December the card no longer names Eᵉ where it has a set-aside reading. On the
XML of 9 December it finds 31 notes and would confirm none, where the file keeps
540 rows. Its `--confirmadas` would rewrite the file with none: the readings
those rows let in would be set aside again at the next collation. Until it reads
the unreliable readings as `verify_ce` does, it is not run with `--confirmadas`.
`verify_ce` leaves the rows of Eᵉ as they are.

Three things differ in Cᵉ besides the page. No book is left out (Eᵉ's validator
leaves out the [works out of scope](#where-eᵉ-is-out-of-scope)). The
abbreviation «&c» of the PTS is not read as a reading in Eᵉ; Cᵉ has none. A
record written before 9 December keeps no page: the unit is composed again for
it.

Measured twice on the XML of 9 December 2026, before and after the
regeneration of that evening (the same figures), and before any reading of Cᵉ
entered by its page: Cᵉ has 1,903 readings set aside for their score (957) or
for one route alone (946) in the notes that exist. The page confirms 374 of
them (219 and 155) in 278 units. Composed again with those rows in the file,
the units let 371 in, and set the other three aside once more by the rules of
union and of elision (`UNION`, `ELISION`), which come later and win. Of the
1,903, the page has the lemma against the reading in 552, and has the lemma
where the reading is its spelling in 228; it reads a third thing in 219; 127
readings are on the page but fail the check; 139 have no site on the page (in
112 of them no anchor of the engine's site is found beside the lemma, as with a
sandhi of the base that the page does not print joined, Paṭṭh V.1
«naārammaṇe»); the rest are titles (100), omissions (75), the beginning of a
longer reading (50) and abbreviations (39). Eᵉ: 540 on 8 December (247 and 293).
The 946 of one route are set aside by the verification of each run; the
regeneration of that evening set aside the same 946.

With the 374 rows in the file of confirmations, the full collation of 10
December 2026 lets 364 of them in. Ten stay set aside: in seven the page alone
rebuilds the note (`solo la reconstruye un camino`), in two a union or division
wins, in one a sandhi of elision. Cᵉ then has 6,472 unreliable readings in its
notes, beside 9,970 of Eᵉ.

**Since 13 December 2026:**

- **No shortcuts.** From the next regeneration on, a reading counts as reliable only by its own
  score (0.93 or more) and by passing the verification rounds. These are switched off: the entry
  below 0.93 of readings found in the witness (`RECOVER_CHECKED`), the support of other editions
  (`TWIN_READINGS`), the forms of the nidāna (`NIDANA_FORMS`, `verify.NIDANA_ROUTE`), the printed
  page (`PRINTED_PAGE`, in the collation and in the verification), the second chance
  (`SECOND_CHANCE`), and the pass without routes of a reading with a literal address
  (`verify.DETERMINISTIC`). What this page says of them describes the earlier regenerations.
- **Readings other editions support** (`_attest`, rounds 2 and 3). When approved parallel
  editions have the same reading at the same place, its score rises: what it lacks to 1 is
  divided by 10 for each of them (`ATTESTED_BY`; the 10 is a choice, not a measured value).
  Omissions and abbreviations never get this: they must reach 0.93 alone.
- **False absences** (`FALSE_ABSENCES_OUT`). An absence is not published when the edition's own
  text has the words between the same neighbours on both sides; or on one side only, if the
  collation's own check had already found them. The card says `base`, and the claim stays in the
  manual review. 3,824 were taken out of the corpus. 1,667 more, found on one side only and not
  supported by that check, are still published as `absent`.
- **Additions not confirmed** by the check no longer use the score of the confirmed ones.
- **A reading that is not on the page it cites** (`NOT_ON_PAGE_OUT`, 2026-12-28). It is set aside when, on that page
  and the ones beside it, the reading is not there and at least one of its words is not there either. Being on the page
  proves nothing and gives nothing. It is judged as published, with its lemma cut to
  what the note needs. Nasals, doubled letters, `ññ` for `ṃy`, `ā` for `a`, joined words and «…pe…» make no difference. Only readings
  not found at their exact words are looked for. The Paṭṭhāna, the PTS Jātaka, an edition's own apparatus, the readings
  confirmed one by one, Mᵉ, and readings without a page, or beside a page the copy lacks, are not looked at.
- **The last check** (`LAST_CHECK`, `apparatus/last_check.py`, 2026-12-28). When every other rule has spoken, the base
  with all the notes of an edition is set against that edition's text. A reading is set aside, never let in, when
  1. with the notes beside it, it gives the base again (one adds `vedanā`, the next gives `khandho` for
     `vedanākkhandho`);
  2. without it the edition is better explained in every stretch compared, short and long, and in the nearest no more
     than 2 letters are left unexplained: a word told in two notes, a false absence, a word of another place;
  3. the edition prints there the phrase as the base has it, and not the phrase the note makes. Only phrases the base has once.
     Where the edition's text also has the units beside (whole pages of the PTS), the note has to say what one of those
     has in the base: the `aniccā` of SN 22.12 in SN 22.14;
  4. it is one of several absences side by side and the edition prints them all (`tassatthi muñcitabbaṃ tassa`, Nidd I 14);
  5. the words it adds hold the opening of this sutta again or of one beside: the note ran on into the next (AN 4.61, Eᵉ).

  A reading that brings the base nearer to the edition by itself stays. Length of vowels, doubled letters and the kind
  of nasal are not judged. The Paṭṭhāna, and Eᵉ in the Yamaka, are only asked the first question.

  After it, a reading that is its lemma, spelling aside, with a heading before or after is set aside
  (`HEADING_BESIDE_OUT`: `cakkavaggo cattārīmāni`), and so are the few that no rule tells from a good one, checked one by
  one against the edition's text (`editorial/cotejo/falsas-una-por-una.json`). Since 29 December every complete regeneration ends
  by looking for them in the XML, and warns if one is reliable again (`apparatus/xml_notes_blacklist.py`).
  The list also has the headings an edition prints that were compared as if they were text, and the places where an edition was
  compared with the text of the next or the previous sutta. `--set-aside` applies it to an XML already made.
- **An edition counts for what its book prints** (Jorge, 31 December 2026). An error of the digital text of Sᵉ found on the
  scan is corrected when the text is read (`editorial/se/correcciones.json`), as those of Eᵉ already were, and the collation
  compares what the book prints. Before, such a reading was only set aside. The source file is not touched.
- **Dots and «etc.» are no `…pe…`** (Jorge, 29 December 2026). A *peyyāla* is Pāli and part of the text; the dots (`. . .`) and the «etc.» of
  an edition are its editor's notation, and the model of the new style does not note them. The 4,887 places where the note said
  that an edition inserts `…pe…` and its page has only those signs, right after the word (Eᵉ 4,756, Sᵉ 113, Mᵉ 17, Kᵉ 1), are in `editorial/cotejo/abreviadas-con-puntos.json`, and
  `--set-aside` marks them unreliable. A place that the notes do not give exactly is not in the list.

**Since 26 December 2026**:

- **A reading that gives what the edition prints** (`PRINTED_TEXT`, `apparatus/printed_text.py`). A reading,
  omission or addition of an edition set aside only by its score or its routes is reliable when the base,
  with it and with the readings of that edition that are reliable without this rule, gives the edition's text
  letter by letter, on the note and 15 letters on each side. This is one exception to «No shortcuts».
  The later rules (crossed pairs, visual confusion of Cᵉ, titles) still set it aside, and it is asked
  again at the end with the readings left. Of a claim said `throughout`, only its own place is kept.
- **Left out of it**: readings that change nothing but titles (see `PRINTED_TITLES`, below), or have a digit; an abbreviation taken for a word (`pe`,
  `…pe… saṅkhittaṃ`);
  places at the edge of a unit; Eᵉ in the Cūḷaniddesa.
- **Mᵉ** entered the rule last, with one condition: a reading with a word of a section label of SuttaCentral
  (`dhammā dassanenapahātabbattika`) stays out, and so does one whose place in its files is not known. Of 7,145 false
  readings none stood; of 6,973 false omissions, 2 did. The 118 that stood were all read: none was false, but 7
  were `saṅkhittaṃ` and are now out, and 35 are omissions of headings, which the rules on titles keep out.
- **Eᵉ in the Yamaka** is compared paragraph by paragraph, as it is collated there. A word the PTS cuts short
  (`r.kh.`) agrees with the word of the base that has its letters in that order; for the 15 letters on each side only
  those printed count. A note on a word cut short is never made. Of 6,528 false claims, 5 stood: the edition's own
  reading with another final nasal, or better cut. Of 36 that stood, read one by one, none was false and 3 were
  badly shared out between two notes.
- **Eᵉ in the Paṭṭhāna** is compared section by section, in the same way: what the PTS cuts short (`Naā 5`) or
  leaves out at a `…pe…` counts for no letter it does not print. No false reading stood of 2,132 tried; of 1,116 false
  omissions, 6 stood. Of 40 that stood, read one by one, none was false.
- **What it shows, and what not.** The note tells the edition's digital text faithfully. A misprint of that text
  stands as well, and the words may be paired badly inside the note. Of 1,843 false notes, 3 stood. Of 40
  readings that stood, read one by one, none was false, 2 were badly paired and 3 looked like misprints of
  Cᵉ (`v` and `c`), which the rule of visual confusion already keeps out.
- **Readings proved together** (`PRINTED_TOGETHER`). Two readings of one edition side by side, both set aside, hid
  each other, for the rule leant only on reliable ones. Now a reading is asked also with all that the edition has in
  the notes near it. Two conditions are added: the words must be shared out among those notes at the least cost
  (`shared_out`), and the edition must not have there the base's own words too. Measured on the 43,874 claims set
  aside, titles apart: 10,905 stand so, and 2,258 agree but fail the first condition. Of 19,546 false readings, 1
  stood; of 20,039 false omissions, 41. Of 45 read one by one, 44 were right; the other was a remark in English of the
  PTS's editor, and readings with a letter that is not Pāli are now out. In eight files put together from start to
  end, with both proofs, 4,141 claims more are reliable and 1 less; of 40 of them read one by one, none was false.
  Since 27 December, in the Vinaya only, the notes may cost up to an eighth more than the least (`OVER`) if no word of a reading is like one
  of another note's lemma (`_misplaced`): in Vin VIII, `paṭhamapārājike` for `na vācato` beside an omission.
- **Passages «in full»** (`PRINTED_IN_FULL`). The edition must have, letter by letter, the 15 letters before the
  passage, its first words and, as many words on as the note says, the 15 letters that the base has after its mark.
  7,061 of the 8,110 set aside stand. Of 32,434 false ones moved one or three words, 74 stood; of 7,016 with the words of
  another passage, 28; of 23,374 with one or two words more or less than they have, 492 (2.1 %): where a formula
  is repeated, the number of words is the least sure part. The 26 read one by one were right. This is the method
  that `in full` lacked on 24 December; until then only `in full in part` could be reliable. A passage told apart
  from its marked word (`Variant.unfolded`) is not asked.
- **Readings beside an abbreviation or an edge** (`PRINTED_OPEN`). A `…pe…`, of the base or of the edition, or the end of
  either text leaves less than 15 letters on one side. The reading stands if that side agrees as far as it goes and the two
  sides give 30 letters between them (`Printed.stands_open`), with the two conditions of the readings proved together. More is
  asked: no note it leans on may be left unproved; with fewer than 6 letters on the short side, the reading must be like
  the lemma; and it may not be a word the edition abbreviates (`pakatūpa` for `pakatūpanissayo`), nor lack words of the
  lemma that are under the mark. Never an omission: of 20 read, about 9 were real, the others were words abbreviated. Not in
  the Yamaka, until its cases are read (`PRINTED_OPEN_NOT_IN`), nor for Eᵉ in the Paṭṭhāna and the Cūḷaniddesa. Of the 9,368
  readings still set aside, titles apart, 1,501 stand. Of 36,021 false ones, 52 stood (0.14 %) before the last
  condition was completed: most are another word of a formula that is repeated (`apaṭiññāya`, `apaṭipucchā`), where the
  place is the least sure part. In eight files put together from start to end 227
  readings more are reliable and none less; of 40 read one by one, 38 were right, and in the other 2 the note took in words
  the PTS abbreviates, which led to that condition.
- **A title beside a reading** (`PRINTED_TITLES`). Until 26 December any reading that brought or dropped a word such as
  `vagga`, `sutta` or `nidāna` was left out of the rule. Now the titles, closings and ordinals are taken away from both
  sides, and it is asked if each has text left and it differs (`printed_text.titles_alone`): `abhisamitoti aṭṭhamaṃ`,
  `abhisametoti`. The formula of the place (`sāvatthinidānaṃ`, `sāvatthī`) counts as text. An omission of a title, a title
  in the place of a verse, and what differs in a title alone stay out, as titles are not variants. The Yamaka and
  the Paṭṭhāna keep the old filter. Of the 4,071 claims it kept out and the edition's text proves, 2,094 are now asked, 628
  of them for the formula of the place. In eight files put together from start to end 914 readings more are reliable and 3
  less, in notes that change their extent when another edition enters. Of 60 read one by one, none was false and 2 differ
  in a title alone. The rules on titles still weigh them afterwards.
- **What no note told** (`TELL_LEFT_OUT`, `alignment/left_out.py`; Jorge, 27 December 2026). The columns of the
  collation split a change of order in two halves, a word missing and the same word added, and both were withdrawn; words
  added up to five words from an abbreviation of the base were counted and not told. Now, once the notes of an edition
  are made, its text and the base's are compared directly. A **change of order** of up to eight words is told whole
  (`kulaputtassa dhammā`, `dhammā kulaputtassa`), and the notes on a part of it go. Any **other difference** of up to
  ten words is told if three words agree on each side, the dozen beyond are alike, and neither text has elsewhere what the
  other has here: that is how a passage paired with its like shows (MN 126, milk and butter). Left out: what touches an
  abbreviation, titles, numbers, words cut short, the same words joined or divided, and the labels of Mᵉ. These notes are
  weighed as any other.
- **The same in the Paṭṭhāna, by its own path** (`patthana_align.py`; Jorge, the same day). A change of order is told whole
  (`TELL_ORDER`). What an edition adds after a `…pe…` of the base is set against the words beside it (`FACE_AFTER_MARK`).
  One compound for several words, or a reading that is more like the missing words beside it than like its lemma, is one
  reading of them all (`ONE_COMPOUND`). The base with its notes is set against the edition, and a difference left over is
  told if two words agree on each side (`TELL_UNTOLD`). A word that lost the dot it has elsewhere in the section is an
  abbreviation, not a reading (`WITHOUT_ITS_DOT`), and a word written as one with the next is not missing. Of two
  sentences alike of which the edition has one, the missing one is the one it has not (`_shifted`): `nanissaye nava` is not
  a reading of `naadhipatiyā nava`.
- **What an edition abridges in a joined note** (`_abbreviated_still`; the same day). Where another edition's reading makes
  the lemma longer, `domanassasahagatā, vicikicchā…pe…` was told as the reading `domanassasahagatā`. If but for the words
  it abridges the edition has the base, the note says that it abridges. Where it writes another word too, the reading stays.
- **How the Paṭṭhāna is counted** (`measure_uncovered_sites.left_untold`; the same day). The base with the notes of an
  edition is set against that edition so that the fewest words differ, and what is left is missing, also inside a passage
  it abridges. An abbreviation, a title, a spelling the style does not show and what the base itself abridges are not
  charged. A mark joined to a word (`kilese…pe…`) stands after it; until that day it was put before, in every work.
- **Two proofs more for a reading set aside** (`PRINTED_PLAINLY`, `PRINTED_PAIRED`; the same day). A spelling beside it
  that no note tells hid the reading. The first asks the proofs above again, comparing the neighbours without length,
  dots, doubling and nasals; the reading itself must be printed letter by letter, in whole words. The second asks whether
  the two texts, compared directly, have just that at the place, with the conditions of what no note told. Neither
  takes a word that stands a few words off, an elision, a title or a word cut short.
- **The labels of the Yamaka are headings** (`LABELS_ARE_TITLES`). The VRI closes a group of questions with its
  name in brackets, `(Ghānāyatanamūlakaṃ)`. An edition without it has no variant there, as with any other
  heading. Only one word ending in `mūlakaṃ`, alone in its brackets; that form is found in the Yamaka and in no
  other book.
- **Eᵉ of the Dhammapada** is cited by the page of the text collated (edition of 1995), not by the VRI's marks
  (edition of 1914).

## 10. Which numbers must be measured again

| Value | For another corpus |
|---|---|
| `WITNESS_THRESHOLD` | measure again: it was set from a gap seen in 200 units |
| Mᵉ `SHORT`, `WORDS_PER_BASE`, `MARGIN` | measure again: based on this corpus |
| PTS hyphen counts | recomputed from the GRETIL files |
| `KEY_WORDS`, `PAGES`, `LIMIT`, `DEPTH` | the source says they were not calibrated |
| `MINIMUM_KEY` | logical minimum |
| Other constants on this page | not classified; test before relying on them |

## 11. The new style

`apparatus/xml_notes_new_style.py` reads the published XML and cuts its notes. It decides
each reading by its kind (`kind_of`):

| Kind | When | Shown |
|---|---|---|
| nasals | the two differ only in how a nasal is written | never |
| sandhi or division | the same words joined or divided; two vowels in contact written apart or as one (`naadhipatiyā`, `nādhipatiyā`) | by the conditions below |
| declared abbreviation | in the Paṭṭhāna, a reading that only adds `saṅkhittaṃ`, `vitthāretabbaṃ`, `kātabbaṃ`… to the base's words, or has them in their place | never |
| spelling | `v`/`b`, retroflex or dental, double or single consonant, or a long or short vowel outside the last syllable | by the conditions below |
| substantive | all the rest; also two forms the DPD gives different meanings, a compound against a phrase, and `vīriya` / `viriya` in any word (Jorge, 2026-12-25). Not for what is one word written in two ways, whatever the DPD says: `by`/`vy`, `kathina`/`kaṭhina`, and the ending `-iya`/`-īya` after two syllables (`rajanīya`) | always |

The conditions (`SPORADIC`): the first time that edition makes that change in that file;
beside a reading of another kind in the same note; when every other collated edition, Mᵉ
aside, has the same reading against the base; or, since 27 December 2026, when the PTS stands alone: every
other edition collated, two at least, has the base's words. This last is told the first time the PTS writes
that word so in that file. The model's own text is the PTS's, and it notes a spelling where all the others agree
against it. Compared with the model in Saṃyutta IV, of the 158 places where it notes a spelling or a sandhi
between the PTS and Bᵉ, 89 are now shown (48 before). Since 29 December 2026 there is a fifth: the VRI's own note there, at most three
words later in the same paragraph, gives that very form, letter by letter, from `sī.` (Sinhalese books) or `ka.` (Burmese manuscripts):
`bahūpāyāsā`, MN 14, Sᵉ and Kᵉ. It is asked last and is not counted as a first time, so no other spelling is shown or hidden
for it (631 readings). `absent` and «inserts …pe…» are always shown (but see «Dots and «etc.»» above),
unreliable readings never. A short `a` for `a` + `a` is sandhi only in a closed syllable
(`maghadevambavane`): in `avitakkavicāro`, for `avitakkaavicāro`, what is lost is the negation, and it is shown.
Where an edition declares an abbreviation, its card says `base` if it has the base's words too, `spelling` if it
writes them otherwise, and `abbreviated-passage` if it has only the declaration; with another word besides, or where
the base declares one too, the reading is shown whole. In a note that stays, the card keeps the cause of what is not shown;
a note with nothing left is removed. Two words in the other order are worded as the model words them: «Cᵉ inverts»,
«Cᵉ Sᵉ invert» (`inverted`); the reading stays in the `<rdg>`.

## 12. The form and the place of a reading

`apparatus/word_place.py` runs last over the finished XML, before the new style is cut. It changes neither the base nor the
lemmas, nor what was decided of each edition.

**As the edition prints it** (`raw_form.py`, `AS_PRINTED`; Jorge, 28 December 2026: «la lectura que está establecida como
variante, debe encontrarse perfectamente en su fuente»). The collation compares words brought to one notation
(`katam’ assa` as `katamassa`), and that form was also the one written. Now `reading` and the note's text have the
edition's own form, from the words at its address: its division, its letters, its apostrophes and hyphens, and its
marks of abbreviation as it prints them (`-pe-`, `.pe.`, `. pe .`, `viharati… tatra`). This replaces, for readings, the
common `…pe…` of 22 November; a note that only tells an abbreviation («Cᵉ inserts …pe…») keeps it. Editions that
print a reading differently are told apart in the note.

- The form compared stays in `compared`, where it is not the one written. The new style sorts the readings by it.
- Left out of the printed text: capitals, sentence punctuation, quotation marks, brackets, and the digits of note calls. `ṁ`
  is written `ṃ`, and the Cambodian `nṭ` is read `nt`. A word broken at the end of a line is joined.
- **Without its exact words, a reading is not reliable** and leaves the new style. Most are part of a longer word of the
  edition: `atha`, where Kᵉ prints `athakho`. Some of these are true variants. Where the edition has no page to read,
  nothing is set aside.

**The last word is of the edition's own text** (`CONFIRMED`, `confirmed`; the same day). Whatever was decided before, every
reading still reliable is looked for in the text as the source has it, letter by letter and with nothing in between but
marks of abbreviation, brackets and references: at its address, give or take four words, or, without an address, on the pages of
the unit. One that is not there is marked `unreliable`: the full XML shows it so, and the new style does not have it. It takes out
headings of the PTS given as text (`hoti kālo`, SN 46.53, where `II. KĀLO.` is a heading), words that an `etc.` stands for, the
beginning of the next sutta, and `sabbāni tāni` (Tha-ap 2), where Cᵉ prints `sabbāni pe’tāni`. `pe` is a mark only where it stands
alone. A reading with neither an address nor a page to read is not confirmed either, though it may be right: 37 of Eᵉ, in
the Yamaka and the Cūḷaniddesa.

**Its place on the page.** Only words with the very same letters count.

| Attribute | On | Meaning |
|---|---|---|
| `line="12:6"`, `"12:6-8"`, `"12:6-13:1"` | readings of Eᵉ, Sᵉ, Kᵉ | the line of the page and the word on it |
| `paragraph="4:28-29"` | readings of Cᵉ, whose text has no lines | the paragraph of the page and the word in it |
| `calculated-line="38"`, `"38-39"`, `"38^39"` | readings and absences of Cᵉ that have a `paragraph` | the printed line, by calculation |
| `gap="AN I 116#94^95"` | absences | the two words between which the lemma would stand |
| `gap-words="adhigantuṃ ^ vā"` | absences | those two words |

**The lines of Cᵉ** (Jorge, 29 December 2026). Its text has no lines, but the edition is set in one type, one size and one measure, so
`apparatus/calculated_lines.py` works them out from the widths of the letters, counted from the top of the page's text with its headings.
Against the scans, 142 paragraphs begin on the line calculated in 70% of the cases and within one line of it in 94%: it is a guide to
find the word, and `paragraph` stays the exact place. No word on the line is given, since the text does not tell where a word is divided.

Mᵉ is cited by its segment and has no line. An absence has a `gap` only where the edition prints the two words side by side.

## 13. Diagnostics

`07-diagnostics.json` keeps its Spanish keys. These are the keys found in the
SN 56.11 and SN 1.20 builds; other units can produce more.

| Key | English |
|---|---|
| `A: abstención` | rule A left a stretch unchanged |
| `A: correspondencias` | rule A cases, with their decision |
| `A: recolocado` | rule A moved words |
| `abrevia sin alcance conocido` | abbreviations of unknown extent |
| `abreviaciones no llamadas om.` | abbreviations not reported as omissions |
| `adiciones` | additions |
| `añadido que el testigo calla al lado` | addition beside a silence of the same witness |
| `cambios de orden partidos` | word-order changes split into two parts |
| `coherencia: fusión con lecturas conservadas` | entries merged, readings kept |
| `coherencia: fusión reparada` | merge repaired |
| `direcciones` | word addresses |
| `divisiones unidas` | word divisions joined or split |
| `elisiones impresas juntadas` | printed elisions joined |
| `escrito entero donde la base abrevia` | written in full where the base abbreviates |
| `exención CE abstenida` | CE exemption not applied |
| `in full donde el testigo también abrevia` | “in full” where the witness also abbreviates |
| `in full situado por el contexto` | “in full” located by its context |
| `in full situado por su peyyāla extendido` | “in full” located by a marked extended peyyāla of Cᵉ; counted before the last checks, so a note may not follow |
| `palabra distinta dentro de un peyyāla extendido de Cᵉ` | word that differs from the usual text of the same formula in Cᵉ: `[reference, word, usual word]` |
| `palabra igual en el borde, separada` | words at the edge of a difference that are the base's in another spelling, parted from it |
| `frase repetida tras la marca, alineada de nuevo` | the witness repeats a phrase after a mark of the base and the first copy was read as other words: rows aligned again |
| `junturas de sandhi` | sandhi junctions split |
| `pasaje separado de la palabra marcada` | the marked word, in the witness's spelling, parted from the passage after it |
| `lecturas de la PTS donde estaba una palabra con °, no afirmadas, recortadas` | PTS readings at a word with `°`, cut or not asserted |
| `lecturas desalineadas` | misaligned readings removed |
| `marcas con inserts …pe…` | marks recorded as `inserts …pe…` |
| `marcas dentro de una lectura` | marks inside a reading |
| `marcas donde la base abrevia igual` | marks where the base abbreviates too |
| `marcas en el texto cotejado` | marks in the collated text |
| `palabras de sobra por delante` | extra words before the unit |
| `palabras de ventana recortadas` | words trimmed from the window |
| `peyyāla` | abbreviation marks counted |
| `sandhi externo` | junctions between words |
| `Ce: palabras fuera de la ventana preparada` | words of the sheets of Cᵉ that belong to the units before and after |
| `Ce: ventana preparada que ya no casa con la hoja` | the unit's row in `ce-ventanas.json` no longer names its own words: the general rule is used; make the file again |
| `ventana de Cᵉ cortada por el tope` | the cap on the pages came before the page that bounds the unit in Cᵉ: page of the cap, that page, and page of the closing if it was found (the window then goes on to it) |
| `palabra marcada con otra grafía, aparte de su pasaje` | the edition writes the marked word in another form and the passage after it: two claims, the word as any reading and the passage `in full` (`Variant.unfolded`) |
| `escrito en parte donde la base abrevia` | written out in part where the base abbreviates: the edition has a mark of its own further on (`full="partial"`) |
| `pasaje llevado a la marca de al lado` | a passage a few words from a mark of the base, taken to it over words equal in the two editions |
| `pasaje con dos marcas a su alcance` | the same, with two marks it could be taken to: left where it was, and not said |
| `declaración de Cᵉ tomada por marca` | words in brackets with which Cᵉ abbreviates («(… vitthāretabbaṃ)»), taken for a mark; not in the Paṭṭhāna |
| `declaración de Cᵉ donde la base también declara` | the same words where the base has a declaration of its own at that place: collated as text |
| `texto de más por edición` | text a witness has where the base has none, by edition (`siglum\|key`): the counts of additions, `in full` and text not said, each under its own key |
