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
| Sᵉ | embedded PTS references and note calls are removed |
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

## 5. Blocks

A base of at least 800 words is divided at words that occur once in the base and
once in every witness. Each block before the last has at least
`WORDS_PER_BLOCK = 400` base words.

A block over `BLOCK_LIMIT = 14000` words is divided again. If that fails, the
fewest possible witnesses are left uncollated there and reported. Cuts can also
use a witness's own five-word anchors (`OWN_ANCHOR_NGRAM = 5`). If nothing works,
`TooBigBlock` is raised. In the separate Mᵉ call, Mᵉ is left out of that block.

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

## 7. Mᵉ is collated apart

Mᵉ is compared with the base in its own call, because adding it to the main table
moved the other editions. `aparte=True` marks that call; it changes how oversized
blocks are handled. `agree`, `quiet` and `collated` gather agreements, reasons for
silence and admitted witnesses. Mᵉ readings join a note only when its position and
lemma are exactly equal; otherwise they get their own note.

## 8. Cutting the next unit's title

The VRI text can end with the next unit's title. The engine searches backwards for
the **last** exact occurrence of that title and cuts there. It does this in the
comparison text and in the displayed text. Trailing punctuation and numbers such
as `2.` are also removed from the displayed text.

## 9. Which numbers must be measured again

| Value | For another corpus |
|---|---|
| `WITNESS_THRESHOLD` | measure again: it was set from a gap seen in 200 units |
| Mᵉ `SHORT`, `WORDS_PER_BASE`, `MARGIN` | measure again: based on this corpus |
| PTS hyphen counts | recomputed from the GRETIL files |
| `KEY_WORDS`, `PAGES`, `LIMIT`, `DEPTH` | the source says they were not calibrated |
| `MINIMUM_KEY` | logical minimum |
| Other constants on this page | not classified; test before relying on them |

## 10. Diagnostics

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
| `junturas de sandhi` | sandhi junctions split |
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
