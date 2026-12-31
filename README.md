# tipitaka-collation-engine

This program compares six printed or digital editions of the Pāli Tipiṭaka, word
by word, and records where they differ. This comparison is called a *collation*.

The result is 61 XML files. They hold the Burmese (VRI) text and 297,459 notes
with the readings of the other editions (31 December 2026). A shorter version, the
*new style*, keeps 187,613 notes: the kinds of data a printed critical apparatus shows.

**How complete is it?** Of every 100 readings it should have by its own rules, the new style has **96** and lacks **4**.
The full notes have **98**, 1 of them marked unreliable, and lack **2**. The count charges too much:
by samples read by an AI model, the real figures are nearer **98** (96.4–98.6) and **99** (97.7–99.4). This counts what is there, not
whether it is right: see [How much it finds](#how-much-it-finds).

The source texts are included. The notes are made by a program, and they were
not all checked by hand. Use them as a guide to the editions, not as proof of
what an edition prints.

## What it can make

| You want | Command | Time | Needs the dictionary |
|---|---|---|---|
| One sutta, SN 56.11, with every step shown | `all` | under a minute | no |
| Tables for the whole of SN I | `sn1` | 20 seconds to 3 minutes | no |
| The XML of one volume | `regenerate --all --files s0301m` | minutes | yes |
| All 61 XML files | `regenerate --all` | about 1 hour | yes |
| The new style, from those 61 files | see [The new style](#the-new-style) | half a minute | yes |

The times come from one computer with 4 processor cores and 31 GB of memory. The
compiled accelerators were on.

## The six editions

| Sign | Edition | Where the text comes from |
|---|---|---|
| Bᵉ | Burmese, Chaṭṭha Saṅgāyana (VRI) | `VipassanaTech/tipitaka-xml`, `deva master`, commit `f3baabf6…` (27 December 2026), turned into Roman letters |
| Sᵉ | Thai, Syāmaraṭṭha | `jorgecaa/tipitaka.rte`, commit `a8903ac7…` |
| Kᵉ | Cambodian | Taipei group; free distribution; copy included here |
| Eᵉ | Pali Text Society | GRETIL, `2_pali.zip`, checked by its SHA-256 |
| Cᵉ | Sinhalese, Buddha Jayanti | `pathnirvana/tipitaka.lk`, commit `dbc3a84f…` (27 December 2026), turned into Roman letters |
| Mᵉ | Mahāsaṅgīti (SuttaCentral) | `suttacentral/bilara-data`, commit `f6d46478…` |

Bᵉ is the base: every note hangs on a word of Bᵉ. An edition may lack a text, or
the program may not find the place. Those cases are marked as unknown or left
out. Silence is not counted as agreement.

Mᵉ starts from the VRI text, so it seldom differs from Bᵉ and adds very few notes. When
Mᵉ agrees with Bᵉ, that is not independent support for Bᵉ.

The source files used by `all` and `sn1` are listed with their SHA-256 in
[`sources.lock.json`](sources.lock.json) and
[`sources-sn1.lock.json`](sources-sn1.lock.json). These commands stop if a file
differs. `regenerate` uses the included texts.

## Install

You need:

- Linux and **Python 3.14** (no other version was tested);
- a C compiler and the Python development files (`python3-devel` on Fedora,
  `python3-dev` on Debian);
- about 3 GB of free disk space, or about 6 GB for all 61 files;
- memory: 16 GB in the computer is recommended for all 61 files. The measured maximum
  was 11 GB, with 3 processes. One volume used up to 1.5 GB (two volumes measured, one
  process). Less memory was not tested for all 61 files;
- a processor with AVX2: the code is always compiled for it. One core was enough for one volume; all 61 files
  took 55 minutes with 3 processes on 4 cores.

```bash
git clone https://github.com/jorgecaa/tipitaka-collation-engine.git
cd tipitaka-collation-engine
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Compile the engine. `all` and `sn1` work without this step; `regenerate` and the new
style **refuse to run in pure Python**, and stop with the names of what is not compiled.
Compile again after any change to the code. It takes about 6 minutes and needs `nasm`.

```bash
python -m pip install -e '.[accelerators]'
make cython PYTHON=python
```

More detail: [`docs/install.md`](docs/install.md).

## Try it

```bash
python -m tipitaka_collation_engine all
python -m tipitaka_collation_engine sn1
```

- `all` collates SN 56.11. Expected: **63 variants**.
- `sn1` collates the 271 units of SN I. Expected: **4,331 variants**, no errors.

The results go to `build/` and `build/sn1/`. Each folder has a `REPORT.md`.

## Make the full XML

### 1. Get the dictionary

The full collation uses the Digital Pāḷi Dictionary to divide compound words.
Download
[version v0.4.20261124](https://github.com/digitalpalidictionary/dpd-db/releases/download/v0.4.20261124/dpd.db.tar.xz)
(171 MB; 2.3 GB unpacked) and unpack it in the project:

```bash
mkdir -p data/dpd
tar -xJf dpd.db.tar.xz -C data/dpd
```

If you already have `dpd.db`, give its place instead:
`export FOUREDITIONS_DPD=/path/to/dpd.db`. Another version of the dictionary can
change the result.

### 2. Run it

```bash
python -m tipitaka_collation_engine regenerate --all --files s0301m   # SN I only
python -m tipitaka_collation_engine regenerate --all --progress       # all 61 files
```

The program works on three processor cores, always, at low priority. When a run starts it
keeps in memory the dictionary (2.3 GB, in `/dev/shm`, where it stays until the computer
restarts) and the texts of the six editions (0.4 GB). It says so when memory is short, and
stops if the disk is nearly full. A second run
reuses work already done; add `--no-cache` to start from zero.

The files go to `build/collated/tipitaka-collated/`. To check SN I:

```bash
sha256sum build/collated/tipitaka-collated/s0301m.mul.xml
# e52c0ad0b5724ffc27089a9b9616419e0799def380113c3e1106209d276f8e88
```

That is the file made on 31 December 2026 on the development computer. It was not checked
that a new copy of the project, with the dictionary version above, gives the same file.

`sn1-full` is an older command that needs a separate, larger workspace that is
not included. Most people should use `regenerate`.

## The new style

`regenerate --all` makes it as its last step. To make it alone, from the published files:

```bash
python -m foureditions.apparatus.xml_notes_new_style --write
```

It reads the 61 published files and writes `build/collated/tipitaka-new_style/`. The
published files do not change, and neither does the Bᵉ text. What a note shows follows the
editor's introduction to the revised *Saṃyutta-nikāya IV* (Pali Text Society), pp. x–xii:

| Kind of data | In the new style |
|---|---|
| Another word, another grammatical form, added words | shown |
| `vīriya` / `viriya`, in any word | shown |
| Missing words | shown, as `absent` |
| An abbreviation where Bᵉ writes in full | shown, as «inserts …pe…»; not where the edition is known to print only dots (`. . .`) or «etc.» |
| Spelling (single or double consonants too), sandhi, word division | shown at its first occurrence in the file, beside another variant, where all the other editions agree against Bᵉ, or where the VRI's own note gives that very form from Sinhalese books or Burmese manuscripts |
| Nasals (`ṃ`, `ṅ`, `ñ`…) | not shown |
| Words that declare an abbreviation in the Paṭṭhāna (`saṅkhittaṃ`) | not shown |
| Readings marked unreliable | not shown |

In a note that stays, the `unknown` field says why an edition is not shown. A note with nothing
left to show is removed, and nothing marks its place: a word without a note does not prove
that the editions agree there. The published files keep everything.

Two limits. 3,707 readings (counted on 25 December) are always shown because the dictionary gives the two forms
different meanings; some of them may be only spellings. Three kinds are taken for spellings whatever the
dictionary says: `by` / `vy`, `kathina` / `kaṭhina`, and `-iya` / `-īya` after two syllables.
And «in full», that an edition writes out what Bᵉ abbreviates, is said only where the edition's text proves it: on 28 December, in 8,716
readings (2,652 of Cᵉ, 2,447 of Sᵉ, 2,047 of Kᵉ, 1,046 of Mᵉ, 524 of Eᵉ). The full XML had 1,346 more that are marked unreliable.

## What a note looks like

```xml
<note type="collation" n="10" concord="Be Ce Ke Ms Se" …>Eᵉ bhīyo
  <app lemma="bhiyyo" base-position="135" …>
    <rdg wit="Ee" reading="bhīyo" freq="46" at="SN I 9#74" …/>
  </app>
</note>
```

Bᵉ has `bhiyyo`. Eᵉ has `bhīyo`, at SN I page 9, and that word occurs 46 times in
Eᵉ. The other four editions agree with Bᵉ. The example is shortened.

A reading is written **as its edition prints it**, with its own word division and marks of abbreviation: `katam’ assa`, `-pe-`,
`viharati… tatra`. Where the program compared another form of it, that form is in `compared`. Most readings say where they
stand on the page: `line="12:6"` is line 12, word 6 (Sᵉ, Kᵉ, Eᵉ); `paragraph="4:28"` is for Cᵉ, whose text keeps no lines:
`calculated-line="38"` beside it is its printed line, worked out from the widths of the letters and right to within one line in 94 of 100 cases tried.
Most notes of a missing word say between which two words of the edition it would stand: `gap-words="adhigantuṃ ^ vā"`. What
could not be placed with the very same letters has no such field ([rules.md](docs/rules.md), §12). Other
fields are explained in [`docs/outputs.md`](docs/outputs.md) and
[`docs/glossary.md`](docs/glossary.md).

## How it works

1. **Find the place.** Each edition is read by its own numbers: paragraphs,
   pages, lines or segments.
2. **Make the spelling comparable.** Capitals, punctuation, nasals and similar
   differences are evened out for the comparison.
3. **Line up the words.** CollateX and the engine's own rules match the words.
4. **Write the notes.** Each difference gets its word, its place and its reading.
5. **Check again.** For the full XML, the program looks for each claim in the
   source texts. Claims it cannot support are taken out, and the files are made
   again until none is left.

Step 5 uses the same source texts. If a source text has an error, the check does
not find it.

More detail: [`docs/pipeline.md`](docs/pipeline.md) and
[`docs/rules.md`](docs/rules.md).

## What was checked

- All 61 files were made on 3 December 2026 with no engine errors. All are
  well-formed XML.
- They were made again on 4 December 2026, without errors, after a fix to the Mᵉ reader:
  it no longer counts bold marks as words. 50 files came out the same, byte for byte. The
  other 11 changed a little: 186,817 notes in all, 25 more. The changed readings were not
  checked one by one. The 186,792 notes of 3 December, which were those on the
  reader's site, were made before the fix.
- No word of the Bᵉ text changed when Cᵉ was updated.
- SN I was made twice and came out the same, byte for byte.
- A fresh clone made all 61 files without the network. This was done with the
  older Cᵉ text, and the clone matched the original run byte for byte.
- A reader, [Collated Tipiṭaka](https://collated-tipitaka.net), imported all the
  notes with none lost.
- The complete test suite was run on 4 December 2026: 438 passed, 5 were skipped, 1
  failed as expected.
- All 61 files were made again on 23 December 2026 with the compiled engine, without errors:
  280,717 notes. That day their last step, which adds what the editions not cited in a note
  read, was corrected and run again on them. The complete test suite was run on that code: 731
  passed, 6 were skipped, 1 failed as expected and 1 failed, on the XML of before the
  correction; on the corrected XML it passes.
- All 61 files were made again on 24 December 2026 with Cᵉ of 16 December, without errors: 280,833
  notes. The complete test suite was run on that code: 1,019 passed, 6 were skipped, 1 failed as
  expected.
- All 61 files were made again later that day with Eᵉ in the Yamaka, the Paṭṭhāna and the Cūḷaniddesa, without
  errors: 292,584 notes. The tests were run on that code: 1,233 passed and none failed. The new style was made
  again on 25 December with three new rules (vowels in contact, declared abbreviations, `vīriya` / `viriya`); of the tests, only those
  of the new style and some related ones were run on them.
- All 61 files, and the new style, were made again on 25 December 2026, without errors: 292,597 notes. 983 readings
  «in full in part» of Sᵉ, Kᵉ and Eᵉ became reliable, after the check was measured in them. The complete test
  suite was run on that code: 1,282 passed, 6 were skipped and 1 failed as expected.
- All 61 files, and the new style, were made again later that day with the PTS read from XML made on the fly, without
  errors: 292,591 notes. Compared note by note with the files before, 180 readings changed, most of them of the
  PTS in the Apadāna; they were not checked one by one. The complete test suite was run on that code: 1,339 passed,
  6 were skipped and 1 failed as expected.
- All 61 files, and the new style, were made again on 26 December 2026, without errors: 292,384 notes. Among
  what is new since the files before are the extended peyyālas of Cᵉ, its windows aligned book by book, and two repairs of the
  abbreviation marks. The notes of Cᵉ change in 645 text units; they were not checked one by one. The complete test
  suite was run on that code: 1,465 passed, 6 were skipped, 1 failed as expected and 2 failed, because they asked for a
  note of its own where the silence is now told in a longer note; the test was corrected and passes.
- All 61 files, and the new style, were made again later that day, without errors: 292,429 notes. About 15,200 more readings
  are given as reliable, nearly all by a new rule: a reading set aside is reliable if it gives, letter by letter, what the edition's
  text has there ([rules.md](docs/rules.md), §9). It did not reach Mᵉ then. Samples of what it lets in were read, not all of it.
  About 300 readings are no longer given as reliable, 240 of them labels of the Yamaka, which now count as headings. The complete
  test suite was run on that code: 1,486 passed, 6 were skipped and 1 failed as expected.
- All 61 files, and the new style, were made again on 27 December 2026, without errors: 292,940 notes. About 20,100 more readings
  are given as reliable and 24 are no longer. The rule of the day before now reaches Mᵉ, proves together readings that stand side by
  side, proves that an edition gives a passage in full, and reads what stands beside an abbreviation, the end of a text or a title
  ([rules.md](docs/rules.md), §9). Samples of what each change lets in were read before; these files were not read one by one. The
  complete test suite was run on that code: 1,515 passed, 6 were skipped and 1 failed as expected.
- The new style alone was made again later that day: 187,344 notes, 5,191 readings more and none less. It now shows a spelling of the
  PTS where all the other editions agree against it, once for each word and file, as the printed model does ([rules.md](docs/rules.md),
  §11). The complete test suite was run on that code: 1,526 passed, 6 were skipped and 1 failed as expected.
- All 61 files, and the new style, were made again later that day with the VRI and Cᵉ of 27 December, without errors: 291,273 notes.
  Stretches of the collation that had slipped are paired again, and an omission is not said where the edition prints the words
  ([rules.md](docs/rules.md), §5). Compared with the files before, 1,515 readings with a very different word are gone and 353 are
  new. Those 353 were read: 325 are right, 17 are wrong and 11 are in doubt. The other 19,021 readings of that kind, which
  were there before, were not read. The complete test suite was run on that code: 1,548 passed, 6 were skipped and 1 failed as expected.
- All 61 files, and the new style, were made again that evening, without errors: 292,293 notes. The texts are now compared directly once
  the notes are made, so a change of order is told whole (in the new style, «Cᵉ inverts») and a difference between neighbours that
  agree is no longer lost ([rules.md](docs/rules.md), §9 and §11). The Bᵉ text did not change. The new notes were not read one by one,
  and nothing was done yet about the 17 wrong and 11 doubtful readings above. The complete test suite was run on that code: 1,575 passed, 6 were
  skipped and 1 failed as expected.
- All 61 files, and the new style, were made again on 28 December, without errors: 291,812 notes. In the Paṭṭhāna, changes of order
  and differences no note told are now told; in the Vinaya, two neighbouring notes that together give the edition's text are
  proved together ([rules.md](docs/rules.md), §9). The new notes were not read one by one, and nothing was done yet about the 17 wrong and 11
  doubtful readings above. The complete test suite was run on that code: 1,590 passed, one of them after a fault in the count was
  corrected, 6 were skipped and 1 failed as expected. The count of what is missing was corrected again after that, and the tests that use it were repeated: all 97 passed.
- All 61 files, and the new style, were made once more on 28 December, without errors: 291,711 notes. Of the 17 wrong and 11 doubtful
  readings of 27 December, 24 were wrong and are corrected, one is wrong and shown only as unreliable, and three are right. Sᵉ's notes at the foot of the page
  that take several lines are no longer read as its text, and words the PTS cuts short (`dvem.`, `sam. vin.`, `aṭṭh. bhed.`) are no
  longer given as readings ([rules.md](docs/rules.md), §2 and §6). The notes changed in 80 text units; not every change was read. The complete test
  suite was run on that code: 1,616 passed, 6 were skipped and 1 failed as expected.
- All 61 files, and the new style, were made again later on 28 December, without errors: 291,308 notes. Before a reading is published it is
  now compared a last time with the edition's text, and 50 readings found false one by one are set aside by hand
  ([rules.md](docs/rules.md), §9). The headings of Mᵉ's editors are no longer given as readings. In all, 368 fewer
  readings are given as reliable; four volumes were made once more to take out the last 20 false ones. The Paṭṭhāna and
  Mᵉ were not part of that review, and about 1,170 omissions were not read. The complete test suite was run on that code: 1,601 passed,
  6 were skipped and 1 failed as expected. The count of what is missing was corrected after that, and the tests that use it were
  repeated: all 100 passed.
- All 61 files, and the new style, were made again that night, without errors: 291,405 notes. Each reading is now written as its edition
  prints it, with its line and word, and a unit's title has a note of its own ([rules.md](docs/rules.md), §8 and §12). The Bᵉ text did not
  change. A reading whose very words are not on its edition's pages is no longer reliable: the new style shows 491 readings fewer, net,
  of 310,848. Of the 310,357 it shows, 99.9% were found word for word in the edition's text by a second program; the
  other 337 were not confirmed, and not all were read. In the Paṭṭhāna, 39 readings of Sᵉ have no line. The complete test suite was run on that
  code: 1,665 passed, 6 were skipped, 1 failed as expected and 1 failed, on a note number that had changed; the test was corrected and passes.
- On 29 December one more step was run on those files, without making them again: 291,405 notes, 187,939 of them in the new style. Every reading
  still reliable, 426,481 in all, was looked for word for word in its edition's text, at its place, or on the pages of its unit
  if it has no place. The 70 not found there (66 of Eᵉ, 3 of Sᵉ, 1 of Cᵉ) are now marked unreliable, and the new style does not show them; it has
  310,288 readings. Of those of Eᵉ, 37 have no page to look at (Yamaka, Cūḷaniddesa), and several may be right. Omissions are not looked for.
  Also, 62 unreliable omissions told twice are told once. The Bᵉ text did not change. The complete test suite was run
  on that code and those files: 1,680 passed, 6 were skipped and 1 failed as expected.
- All 61 files, and the new style, were made again later on 29 December, without errors: 291,264 notes, 188,081 of them in the new style. In
  the files before, the program stopped reading Kᵉ or Sᵉ too early, or began too late, in some text units: in SN 1.5 it read the first stanza of
  Kᵉ and not the second. It now reads them whole in 326 units of Kᵉ, 125 of which it had not read at all, and in 90 of Sᵉ
  ([units.md](docs/units.md)). The new style has 311,763 readings, 1,475 more: 1,093 of Kᵉ, 272 of Sᵉ, 81 of Eᵉ, 26 of Cᵉ and 3 of Mᵉ. Of the omissions
  given as reliable, 67 of Kᵉ and 2 of Sᵉ in those units are gone. The new readings least like the word of Bᵉ, the new omissions, and 40 other new readings
  drawn at random were read, and 15 false ones were set aside by hand; the rest were not read one by one. In 61 places of Kᵉ and 40
  of Sᵉ the program could not tell which unit the lines belong to, and they are still not read. The Bᵉ text did not change. The complete
  test suite was run on that code before the files were made: 1,689 passed, 6 were skipped and 1 failed as expected.
- The new style alone was made again later on 29 December: 188,353 notes and 312,394 readings, 631 more and none less. It now also shows a
  spelling where the VRI's own note gives that very form from Sinhalese books (`sī.`) or Burmese manuscripts (`ka.`): `bahūpāyāsā` of Sᵉ and Kᵉ
  in MN 14. A program found the VRI's form beside each of the 631, and 25 drawn at random were read. Only the tests of the new style were run: 46 passed.
- All 61 files, and the new style, were made again at midday on 29 December, without errors: 297,474 notes, 192,489 of them in the new style. The
  only change in the full notes is that 399 text units that had none are now compared ([units.md](docs/units.md#rows-released-from-quarantine)): they
  have 6,210 notes, with 9,228 readings and omissions given as reliable. Three of them (AN 5.241, AN 6.141, AN 9.94) are compared and have no note.
  In the units compared before, no note of the full files changes. In the new style they lose 71 readings and gain one, because many
  spellings are shown only the first time in a volume, and that first time is now in one of the 399. The new style has 318,852 readings. Of the new
  ones, only samples and the suspicious ones were read, and 16 false ones were set aside by hand; how many are still wrong was not measured. The Bᵉ text did not change. The complete test
  suite was run on that code before the files were made: 1,704 passed, 6 were skipped, 1 failed as expected and 1 failed. The one that failed
  finds a place of the Paṭṭhāna (`abh03m11`, notes 581 and 582) where the omission of two words side by side by Cᵉ is told twice, as unreliable. The omission is real; the
  repetition is in these files too, and is not corrected yet.
- On the afternoon of 29 December 394 false readings were set aside in those files, without making them again, and the new style was cut from
  them again: 297,474 notes, 192,289 of them in the new style, which has 318,455 readings. In 353 the edition's own heading had been compared as if it were text
  (Kᵉ 105, Sᵉ 100, Cᵉ 88, Eᵉ 59, Mᵉ 1); in 41, all in the 399 units above, the edition had been compared with the text of the next or the previous
  sutta (Eᵉ 23, Kᵉ 10, Sᵉ 8). They were judged one by one by an AI model. In the full notes they are there, marked unreliable. Four spellings that the new
  style showed only beside one of them are gone too. In the 399 units the readings most like the word of Bᵉ, the omissions and the added words were not all read; in the
  rest, only headings were looked for. The Bᵉ text did not change. No test was run on this step.
- Later that afternoon 4,756 notes of «Eᵉ inserts …pe…» were set aside in the same way: 297,474 notes, 187,662 of them in the new style, which still has
  318,455 readings; it shows 7,820 abbreviations, 12,576 before. There the PTS prints no *peyyāla*, which is Pāli and part of the text, but its
  editor's own sign: dots (4,675) or «etc.» (81). 3,714 are in the Vinaya. A program found each sign in the text of the page, right after the word. In the full notes they are
  there, marked unreliable. Left as they were: 1,559 of Eᵉ whose exact place the notes do not give, which may be dots too; 24 where the sign is not
  right after the word; and 97 where no sign was found. Every note was compared with the one
  before, and no other changed. The Bᵉ text did not change. Only the 7 tests of the list were run. How complete the files are was measured before this step, not after it.
- After it, the same was done with the other editions: 131 more, all with only dots (Sᵉ 113, Mᵉ 17, Kᵉ 1), in 127 notes. The new style has 187,647 notes and
  shows 7,689 abbreviations; its 318,455 readings are the same. Left as they were: the places that the notes do not give exactly (Kᵉ 177, Sᵉ 70, Mᵉ 7) or
  that could not be read on the page (Kᵉ 17, Sᵉ 3), and 18 of Sᵉ and Kᵉ with neither a *peyyāla* nor those signs, most of them with a direction in Pāli
  (`vitthāretabbaṁ`). Every note was compared with the one before, and no other changed. The Bᵉ text did not change.
- The same afternoon, the readings and absences of Cᵉ that already said their paragraph also got their printed line, by calculation (`calculated-line`):
  112,855 in the full notes, 81,236 in the new style. 7,207 of Cᵉ in the new style have no exact place, and so no line. Nothing else in the files changed.
- Then 18 readings of Sᵉ were set aside: where the book splits a word at the end of a line, its digital text sometimes gives twice that word or the
  next (`Sᵉ inserts khattiyamahāsālepi`, SN 3.7), and the page has it once. The 28 places where only Sᵉ repeats at a line break were read on the scans: 10
  are printed so and stay. The new style has 187,630 notes and 318,436 readings. The repetitions inside a line, or shared by another edition, were not read.
- Last, 24 readings of Sᵉ in the *Sagāthāvagga* (SN 1–11) were set aside: errors of its digital text that the printed page does not have (`ḷahudukkhā`,
  SN 1.20), found by hand on the scans. In SN 2.26 and SN 4.7 the page has a reading of its own, `asitakhāyitasāyitā` and `sambūpadhīnaṃ parikkhayā`,
  which the notes do not give. The new style has 187,614 notes and 318,409 readings.
- On 31 December SN I alone was made again. 23 errors of the digital text of Sᵉ, in 24 places, each read on the scan, are now corrected when
  the text is read (`editorial/se/correcciones.json`), so Sᵉ is compared as its book prints it. In most of them it reads as Bᵉ and the reading is
  gone; SN 1.1 `nivayhāmi`, SN 4.7 `sabbūpadhīnaṃ parikkhayā`, SN 4.25 `gaṇasaṅghavārī`, SN 6.10 `kudhārī`, SN 8.8 `aḍḍhateḷasehi`
  and SN 11.10 `virocanaasurindo` are readings of the book. `avuso` of Eᵉ (SN 1.1), where the scan has `āvuso`, is corrected with the others of the PTS.
  `rati` (SN 5.7) and `asitakhāyita` (SN 2.26), which the book prints, are given again. There are 297,459 notes, 187,613 of them in the new style.
  How complete the files are was not measured again.
- The frequency table of Eᵉ was made again too: it was of 24 November and still counted letters and text of footnotes that are no longer read.
  `freq` and `concord-freq` were written again in the 61 files with the new tables. Those of Bᵉ, Cᵉ, Kᵉ and Mᵉ were made again the same day: that of Mᵉ still counted 17,738 letters `b`.
- DN 22: the page of Eᵉ (DN II 303) does print `pe` after `pīti-sambojjhaṅgaṃ`. It was in the list of places with only dots by error and leaves
  it, so 4,886 are left; the file of DN 14–23 was made again and the note says `Eᵉ Kᵉ Sᵉ insert …pe…`. The numbers of notes do not change.

## How much it finds

### How complete it is

Think of an ideal version of these files: the same rules, the same editorial choices, and every note that should be there.
That is 100%. The figures say how much of it is here now.

What the rules leave out on purpose (in the new style: spelling, sandhi, word division, nasals…) is not
counted. A real reading that is hidden because it is unreliable counts as missing. All 6,648 text units collated are
counted, not a sample, and each reading counts one (29 December 2026, before the last steps told above: the 4,887 abbreviations and 42 readings set aside).

**The 399 text units added that day** are counted here for the first time ([how they were chosen](docs/units.md#rows-released-from-quarantine)).
They are less complete than the rest: 91.3% in the new style and 97.0% in the full notes. Eᵉ (86.0%) and Mᵉ (81.2%, few readings) are the lowest in the new style.

**124 text units still have no notes at all**, 0.2% of the words: 59 in the Saṃyutta, 56 in the Aṅguttara and 9 in other books. No edition is
compared there: a text without notes is not a text without variants.

**The new style** should have 318,809 readings. It has 96.1% of them.

| Edition | It has | It lacks | Lacks: found, but hidden as unreliable | Lacks: not found |
|---|---|---|---|---|
| **All** | 96.1% | 3.9% | 2.3% | 1.7% |
| Sᵉ | 97.1% | 2.9% | 2.1% | 0.8% |
| Kᵉ | 97.5% | 2.5% | 1.7% | 0.8% |
| Cᵉ | 96.9% | 3.1% | 2.1% | 1.0% |
| Mᵉ | 96.3% | 3.7% | 1.6% | 2.1% |
| Eᵉ | 93.1% | 6.9% | 3.2% | 3.7% |

It lacks 2.9% of the places where an edition has other words, 6.0% of those where it lacks words, and
9.7% of those where it adds words. The least complete large books are the Dhātukathā with the Puggalapaññatti (it lacks 7.8%), the Paṭṭhāna
(6.0%) and the Saṃyutta (6.0%).

The first figures given on 27 December, 92.6% for the new style and 96.3% for the full notes, came from a count with three faults. It took
a place for told if a note told only a part of it, it missed some words added that a note does tell, and it took words cut short
(`uposatha` for `uposathakammaṃ`) for readings. With that count the files of 26 December lacked 9.9%, and the first ones of 27 December 7.4%.

The files published earlier that day were given as 92.5%. That count took for missing some things that are not owed: titles, the abbreviations
of an edition, words cut short in its text, and the same words joined or divided. It also counted a change of order more than once. Counted with
that correction, those files had 93.6%.

The files of the evening of 27 December were given as 94.4%, and the full notes as 96.8%. That count took for missing the titles of the
Paṭṭhāna, words cut short that it did not recognise, and differences that the notes tell with another cut. Counted as now, those files had
95.6% and 97.7%: nearly all of the rise since then is from the count, not from the files.

The files published in the morning of 28 December were given as 95.8%, and the full notes as 97.7%. That count took for missing the headings of
Mᵉ, the numbers of footnotes, and passages said twice that the notes do tell. Counted as now, those files had 96.3% and 98.1%:
all of the rise is from the count. The files of that evening had the same, with fewer false readings. Those of that night have 96.2% and 98.1%:
the new style lost readings that are not word for word in their edition, most of them part of a longer word, and some of those are true variants.

Those counts did not see the lines of Kᵉ and Sᵉ that the program was not reading (see [What was checked](#what-was-checked)): they were not taken for
missing. Kᵉ was given as 97.5% in the new style; of what it should have as counted now, it had about 96.2%. The lines still not read, in
61 places of Kᵉ and 40 of Sᵉ, are not counted as missing either.

The files of the morning of 29 December were given as 96.2% and 98.1%, without the 399 units. The same units have 96.2% and 98.1% now. The 394 false readings
set aside that day lower the new style by about 0.1 points: the count takes some 280 of their places for missing, and a false reading is not owed.

**The full notes** should have 474,379 readings. They have 98.0% of them, because they also show the unreliable ones.

| Edition | They have | Reliable | Marked unreliable | They lack |
|---|---|---|---|---|
| **All** | 98.0% | 96.6% | 1.5% | 2.0% |
| Sᵉ | 98.7% | 97.6% | 1.1% | 1.3% |
| Kᵉ | 99.0% | 98.0% | 1.0% | 1.0% |
| Cᵉ | 98.8% | 97.4% | 1.4% | 1.2% |
| Mᵉ | 97.7% | 96.2% | 1.4% | 2.3% |
| Eᵉ | 95.9% | 93.5% | 2.4% | 4.1% |

The count does not see the readings that the last steps mark unreliable, so «Reliable» is between 0.1 and 0.2 points too high here.

What these figures do not say:

- They do not say that a reading is right, only that there is a note in that place.
- They do not say that 4% of the text is wrong: they count the places where the editions differ, not all the words.
- A program decides what should be there. If it sets aside a real difference by mistake, more is missing than it says. It also errs
  the other way, and more often: see below.
- The editions are compared in their digital texts, not in the printed books.

**How far the count can be wrong.** All the text units are counted, so there is no error of sampling; the error is in what the program takes for
missing or for not owed. On 28 December places drawn at random were read against the digital texts of the editions:

| The count says | Read | Found |
|---|---|---|
| New style: missing | 60 | 23 are missing, 25 were not owed, 12 are in doubt |
| New style: not owed | 120 | 3 were owed |
| New style: there | 40 | all 40 have their note |
| Full notes: missing | 40 | 13 are missing, 23 were not owed, 4 are in doubt |
| Full notes: not owed | 80 | 2 were owed |

| | The count | Estimate | 95% interval |
|---|---|---|---|
| New style | 96.1% | 97.6% | 96.4–98.6% |
| Full notes | 98.0% | 98.8% | 97.7–99.4% |

The estimate counts half of the places in doubt; the interval goes from none of them to all. The places were judged once, by an AI model, not by a
philologist. They were drawn from the files of the evening of 28 December, and no new ones were read for the files made since, nor in the 399 units. Half of those not owed were read before the count was corrected. By edition and by book the error was not measured.

The program is `measure_completeness`, and its results are in `research/precision/completeness.json`.

### The technical figures

These two figures are an older way of measuring. They come from a sample of 60 text units per edition, with an interval of error, and places in short
units weigh more, so they are not the same as those above. There are two, because the published notes and the new style do not owe the same
things.

Both were measured on 26 December 2026, on the files made first that day, and not again on those published now: the notes and
the new style of that time, with Eᵉ in the Yamaka, the Paṭṭhāna and the Cūḷaniddesa. Since 14 December a
reading counts as reliable only by its own score and the verification rounds: the other ways in
(support of other editions, second chance, printed page, literal address…) are off
([rules.md](docs/rules.md)).

There are two samples. The figures in «Found» are of the newer one, of 25 December, drawn from the texts collated now. The sample of
23 December is the one to compare with the figures of the published notes given on 24 December: a
difference between the two samples is of the texts drawn, not of the program.

Titles, labels and closing formulas do not count, either as found or as missing: since 22 December
the notes do not give them as variants. The figures published before 23 December counted them, so they
cannot be compared with these.

**The new style: 80.6% (75.2–85.1%)**. What it leaves out on purpose (spelling, sandhi, word
division, nasals, declared abbreviations in the Paṭṭhāna) does not count, either as found or as missing. Readings left out because
they are unreliable do count as missing.

| Edition | Found | 95% interval | Sample of 23 December |
|---|---|---|---|
| All | 80.6% | 75.2–85.1% | 88.5% |
| Sᵉ | 88.3% | 84.3–91.3% | 88.8% |
| Kᵉ | 86.3% | 81.1–90.7% | 85.2% |
| Cᵉ | 83.7% | 78.7–88.7% | 82.6% |
| Eᵉ | 85.7% | 80.2–90.1% | 82.3% |
| Mᵉ | 82.2% | 67.8–93.3% | 91.3% |

Of what is missing, 60% is on a place where the collation has a note: a reading that the checks set aside, or
a spelling that tells only part of the difference. For the other 40% it made no note. The sample and the sorting rules are those of the second test
below, with the same limits.

The figures of the new style published before (85.4% on 24 December) were too low and cannot be compared with
these. The program read only the notes that style keeps, so it counted as missing some titles, some
spellings joined to other words and some places next to a note removed: one in four of those it called missing.
It was corrected on 25 December, and again later that day: a word missing or added beside a spelling was left
out of the count, and now it counts, which lowers the figure by one point (81.1% before). The figures of the
published notes did not change.

On 26 December the same texts were measured again, on the new files: 87.5% became 87.8% in the published notes, and
80.1% became 80.6% in the new style. Since that day Cᵉ is measured in the window the collation uses, and not in all the
text of its pages. In all the 6,001 units collated with Cᵉ, not in a sample, and counting each place once, whatever the
length of its unit, the published notes of Cᵉ went from 88.8% to 88.9%, and from 84.4% to 86.4% in the 175 units where the
figure changed. Those four are a little low, because Cᵉ was counted alone, and one spelling rule needs the other
editions: with them the new files give 89.0%.

**The published notes**, all of them, are the subject of the rest of this section. The two
figures should not be compared as better or worse.

In a sample of the real texts, the notes record with confidence **about 88% (84–91%)**
of what a perfect collation under the same rules would record: between 89% and 92%
depending on the edition. Readings marked unreliable count as missing, though many are right
(see below). About 99% of the notes tested were correct.

It was measured in two main ways:

| Test | Date | Share found | 95% interval |
|---|---|---|---|
| Texts with changes added on purpose (20 text units), without Mᵉ | 28 November 2026 | 73.9% | 68.6–76.8% |
| A sample of the real texts (60 text units per edition), all five editions, without titles | 26 December 2026 | 87.8% | 84.2–90.8% |

The second test, by edition:

| Edition | Found with confidence | 95% interval | Sample of 23 December | The same on 24 December |
|---|---|---|---|---|
| All | 87.8% | 84.2–90.8% | 91.8% | 90.7% |
| Sᵉ | 91.8% | 88.9–94.0% | 92.3% | 90.0% |
| Kᵉ | 90.9% | 87.3–94.1% | 91.5% | 90.4% |
| Cᵉ | 88.7% | 84.3–92.7% | 86.7% | 85.6% |
| Eᵉ | 89.1% | 84.5–92.5% | 87.0% | 86.6% |
| Mᵉ | 88.8% | 74.4–93.5% | 94.0% | 92.1% |

- The 88% is the second test, rounded. The first test was not repeated after
  28 November; the earlier summary, 76% (±5 points, not a calculated interval), combined
  both tests of that date. The 99% comes from the first test.
- Eᵉ in the three works collated on their own path, measured in all their units, not in a sample: Yamaka
  85.2%, Paṭṭhāna 84.4%, Cūḷaniddesa 89.8%; in the new style, 84.6%, 79.1% and 93.2%. Only the text
  that the PTS prints counts: what it abbreviates, and the places that touch a word it cuts short, do not.
  8 of the 60 units of Eᵉ in the new sample are of these works; in that of 23 December, none.
- In the second test a program sorts the places the notes miss by fixed rules: some
  should not be in the notes (headings, spellings declared identical, word division,
  abbreviations of the edition…), the rest are losses. Reading 45 places of Eᵉ it had
  declared not due showed 9 losses (20%), 8 of them readings the collation had set aside
  on that very place, taken by the program for a neighbouring note, a heading or the
  edge of the text. The program was corrected for that, which lowered every edition
  (Eᵉ from 87.4% to 80.9%, as the 45 places predicted). The other editions were not read
  in that way, so other errors of the sorting may remain.
- **Unreliable readings.** A place whose only reading is marked unreliable
  (`unreliable="true"`, listed bare after «‖»; 134,110 readings on 12 December, 23% of the XML's;
  111,241 on 13 December, 20%; 147,192 on 14 December, 26%;
  117,098 on 23 December, 22%; 117,888 on 24 December, 22%; 124,422 with the three works, 22%; 123,455 on 25 December, 22%; 123,019 on 26 December, 22%) counts as missing. On 11 December, 40 such places per edition were
  judged by an AI model, comparing the reading with what the edition prints there in an
  automatic alignment of its text, not with its pages. Right (half for partly right):
  Sᵉ 94%, Kᵉ 89%, Cᵉ 78%, Eᵉ 65%. Counting those, the share found was then about 88–96%
  depending on the edition, and 70–72% for Mᵉ, with titles counted; it was not repeated. That
  range takes as wrong also the doubtful ones and the
  omissions whose words do appear in the edition's text of the unit. That check is weak:
  for many omissions the alignment and the note agree only because both come from the
  same text; for Mᵉ (40 of 40 right, but 11 of its omitted words found in its text) it
  says little.
- Mᵉ starts from the VRI text (Bᵉ) and differs little from it, nearly always in spelling,
  so it adds few notes; with so few differences its percentage is less certain.
- A third check, against the Cᵉ and Bᵉ differences published by tipitaka.lk (nikāyas
  only), gave 66.9% on 28 November. It is a lower limit, because its list also holds
  differences that do not belong in the notes.
- The programs are in `src/foureditions/research/precision/` (`measure_*.py`); the
  results of the second test are in `research/precision/uncovered_sites.json`, and those of
  the new style in `research/precision/uncovered_sites.new_style.json`. Those that end in
  `.earlier_sample.json` are of the sample of 23 December.

## What was not checked

- Each reading, one by one. Some known errors in SN I are listed in
  [`docs/limitations.md`](docs/limitations.md).
- The fresh clone with the new Cᵉ text.
- Windows, macOS and other versions of Python.

## Limits

- The approved corrections to the Eᵉ text are applied. They are in
  [`editorial/`](editorial/).
- In the Yamaka, the Paṭṭhāna and the Cūḷaniddesa, Eᵉ is collated
  [on its own path](docs/rules.md#works-collated-on-their-own-path), and in the Paṭṭhāna so are
  the other editions. The general engine still reads no Eᵉ there: read
  [Where Eᵉ is out of scope](docs/rules.md#where-eᵉ-is-out-of-scope) before you measure
  or change anything about Eᵉ. The PTS abbreviates much there: what Eᵉ reads is known in 19% of the
  notes of the Paṭṭhāna, 57% of the Yamaka and 4% of the Cūḷaniddesa, against 95% elsewhere
  (24 December 2026). The notes of the Paṭṭhāna have new numbers; references to its
  old notes no longer hold.
- The page scans are not included.
- The XML files made here may differ slightly from the notes shown on the
  [Collated Tipiṭaka](https://collated-tipitaka.net) site, because the two may have been
  built at different times.
- The web reader, viewer and full review tools are not included. Some of their
  files remain in `src/foureditions/`.
- Many comments in the engine and some field names are in Spanish.

## Folders

| Folder | Content |
|---|---|
| `src/tipitaka_collation_engine/` | commands, downloads, reports and resource limits |
| `src/foureditions/` | the collation engine |
| `src/collatex/` | CollateX, which lines up the words |
| `src/sandhi_engine/` | splits joined Pāli words |
| `data/raw/` | texts of the six editions |
| `data/support/` | search index and other support data |
| `editorial/` | corrections and exceptions |
| `var/frecuencias/` | word counts of each edition |
| `tests/` | tests |
| `docs/` | full documentation; start at [`docs/index.md`](docs/index.md) |
| `build/` | results; not kept in Git |

## Licences

- **Code:** GPL-3.0-only, © 2026 Jorge Contreras. Parts made by others keep their
  own licences: CollateX is GPL-3.0 and RangeSet is CeCILL-C.
- **Sandhi splitter data:** CC BY-NC-SA 4.0.
- **Source texts:** each keeps its own licence.
- **Not for commercial use:** the Bᵉ (VRI) text, the XML files made from it and
  the sandhi splitter data. This limit does not apply to the GPL-3.0 code.

The full list is in [`NOTICE.md`](NOTICE.md).

## Cite and help

To cite the project, see [`CITATION.cff`](CITATION.cff). To help, see
[`CONTRIBUTING.md`](CONTRIBUTING.md).
