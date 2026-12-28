"""What the sites the published XML does not cover are (step 1 of making the three coverage
measures converge; Jorge, 2026-11-28: «haz los tres pasos, empezando por el 1»).

`measure_coverage_bound` counts as a site every non-equal block between the base and a witness
(minus the declared identities) and as covered the sites a published claim touches.  Recall is
T / (T + (1 − p)·U), where U are the uncovered sites and p the share of them that are not
readings the XML should carry by its own written rules.  This classifies **every** uncovered
site of the same 60-unit PPS sample, mechanically, in this order (first that applies). Since
2026-12-06 each edition's figure uses its own 60 units, drawn from those that collate it
(`measure_coverage_bound.witness_frame`); the pooled figure keeps the common sample:

  grafía por regla        the form rule's spelling pairs, doubled consonant, `vya`/`bya`
                          (already out of S in `measure_coverage_bound`; listed, not counted)
  idéntica (lista)        `collate.same_reading`: identical by Jorge's list (word division,
                          `ṃy`/`ññ`, final `m`, separated `ti`…) — noise S should not hold
  sandhi (canónica…)      `collate.canonical_sandhi` equal: the niggahīta before a vowel, nasals
                          at word ends — what the collation undoes as sandhi before comparing
  rótulo o colofón        the base or the witness words are a heading, a colophon or a closing
                          ordinal (word patterns; `collated` sets these aside, «TITULOS_APARTE»
                          and the closing-ordinal rule)
  in full                 the witness carries words within 3 words of the base's abbreviation mark
                          (the XML writes no `in full`: no route demonstrates it)
  abreviación del testigo the witness prints an abbreviation mark at the site and lacks base
                          words (the XML writes one `inserts …pe…` at the mark, not one per site)
  borde de ventana        witness surplus within 10 base words of the unit's edge
  elisión                 `collated.is_elision` (the XML's elision rule)
  unión                   `collated.only_juncture` (the XML's union/division rule)
  nota vecina             a published claim of the same witness within 3 base words (difflib
                          and the collation cut the same difference at different words)
  apartada por el filtro  the collation composed a note of that witness there (the cached
                          record) and the XML's filters set it aside: a real loss of the filter
  sin nota compuesta      nothing above: the collation composed nothing of that witness there

The first nine are not losses of the XML under its rules; the last two are.  They are tried in
this order except that `elisión` and `unión` come before `in full`, and `apartada por el
filtro` before `rótulo o colofón`, `borde de ventana` and `nota vecina` (2026-12-11): a note composed on the site and set aside is a loss
whatever stands near it.

  dicha por sus notas…    with the edition's notes put into the base its text comes out: they tell the difference, cut
                          at other words (`told_another_way`, 2026-12-27; not in the Paṭṭhāna)

**In the Paṭṭhāna, what is left is counted another way** (`left_untold`, 2026-12-27). Its sentences are so alike that a
blocks' diff pairs the wrong ones; so the base with the notes of an edition put in is compared with its text, and the
fewest words that still differ are what is missing. It errs both ways, so its figure is no bound: some of what it lists
is an abbreviation or a spelling, and of 1,004 readings taken away where it sees a difference it charged 795; it took
119 for an abbreviation of the edition and 69 for the same words.

**Titles are no sites, covered or not** (Jorge, 2026-12-23). Since 2026-12-22 the XML does not
publish titles, labels and closings as variants (`collated.HEADINGS_NOT_VARIANTS`), and each one
set aside by that rule counted as a loss: Mᵉ, which writes the titles as bare stems, fell from
49.9 % to 17.9 % in the new style with its readings of the text untouched. Left out are the sites
whose base words are all headings of the VRI (`title_words`), and those a reading set aside as a
title touches (`title_reasons`); in the own count of the Paṭṭhāna, those such a reading has the words of
(`of_a_title`).  Weighted as the
coverage estimate (each site 1/words of its unit), 95 % intervals by a bootstrap over units.
Writes `var/investigacion/uncovered-sites.tsv` (every site, with its context) and
`research/precision/uncovered_sites.json`.  Named `measure_`: outside the collation
fingerprint.  Recollates nothing.

    python -m foureditions.research.precision.measure_uncovered_sites
    python -m foureditions.research.precision.measure_uncovered_sites --new-style

`--new-style` measures `build/collated/tipitaka-new_style` (`apparatus.xml_notes_new_style`) on its
own universe (Jorge, 2026-12-13: «también bajaría el universo de las lecturas»): a site whose two
sides differ only in what that style does not owe (`OUTSIDE`: spelling, sandhi, word division,
nasals; `kind_of`, the style's own rule) is no site, **covered or not**. Covered are the sites a
reading kept in that XML touches. A reading set aside as unverified stays a loss. It writes
`uncovered_sites.new_style.json` and `uncovered-sites.new_style.tsv`; its figure and the other are
shares of different universes.

    python -m foureditions.research.precision.measure_uncovered_sites --both --workers 3 --sample FILE

`--both` measures the two in one run, with one alignment of each text. `--sample FILE` measures also the
units of an earlier result (its `sample` and `samples`), to compare with it: the units drawn change when the
texts collated do. That result is written beside the other, as `.earlier_sample.json`.

**The PTS of the Paṭṭhāna, the Yamaka and the Cūḷaniddesa** (2026-12-25) is collated on its own path, and is
measured on it: each section or paragraph against what the PTS prints for it (`own_ee`). What it does not print
is no site, nor is a place that touches a word it cuts short: neither is owed a note, and neither counts,
covered or not. `ee_apart` has all their units, not a sample.

**Cᵉ is measured in its window** (Jorge, 2026-12-26): the words between the borders the collation uses
(`in_window`), not all those of its pages. Until that day a unit whose window had been put right was compared
with the text it had been taken away from.

**The new style is measured from all the notes, not from those it keeps** (Jorge, 2026-12-25). A site is first
classified as in the full XML; then it is left out, told or lost alike, if the site itself or every note on it is
of what the style does not owe (`outside`), and those notes account for all that differs there (`more_than`). Until that day only the notes kept were read: a title, a note next
to the site and a spelling joined to other words were lost sites if their note had been removed, one in four of
those counted, and the shares published for the new style were too low (78.0 % instead of 80.7 %).
"""
from __future__ import annotations

import bisect
import collections
import csv
import difflib
import functools
import itertools
import glob
import json
import os
import pickle
import random
import re
import sys

from foureditions.config.runtime import workspace_root
from foureditions.research.precision import measure_coverage_bound as cb

ROOT = workspace_root()
OUT_TSV = os.path.join(ROOT, 'var', 'investigacion', 'uncovered-sites.tsv')
OUT_JSON = os.path.join(ROOT, 'research', 'precision', 'uncovered_sites.json')
NOISE = ('idéntica (lista)', 'sandhi (canónica del cotejo)', 'rótulo o colofón', 'in full', 'abreviación del testigo',
         'borde de ventana', 'elisión', 'unión', 'nota vecina')
LOSS = ('apartada por el filtro', 'sin nota compuesta')
TOLD_ELSEWHERE = 'dicha por sus notas, con otro corte'
NEW_STYLE = 'tipitaka-new_style'
HEADING = re.compile(
    r'(niṭṭhit|suttaṃ$|suttanta[ṃ]?$|vaggo$|vaggassa|vaggaṃ$|uddān|pāḷi$|pāli$|^namo$|^tassa$'
    r'|sikkhāpad|kaṇḍaṃ$|kaṇḍo$|kathā$|nipāto$|paṇṇāsakaṃ$|saṃyuttaṃ$|pāḷiyā$|^bhagavato$|^arahato$'
    r'|^sammāsambuddhassa$|^paṭhamaṃ$|^dutiyaṃ$|^tatiyaṃ$|^catutthaṃ$|^pañcamaṃ$|^chaṭṭhaṃ$'
    r'|^sattamaṃ$|^aṭṭhamaṃ$|^navamaṃ$|^dasamaṃ$|ekādasamaṃ$|dvādasamaṃ$|samattaṃ$|samatto$)')
COLUMNS = ['unit', 'words', 'witness', 'i1', 'i2', 'base', 'reading', 'class', 'context']


def marks_map(text) -> tuple:
    """Collation words of a text and the word indices where an abbreviation mark stood.
    Counted token by token through `collate._for_collation`, checked equal to the whole."""
    from foureditions.alignment import collate as co
    words, marks = [], set()
    for tok in str(text).split():
        if '…' in tok:                   # after the word it is joined to (`kilese…pe…`): until 2026-12-27, before it
            marks.add(len(words) + len(co._for_collation(tok[:tok.index('…')]).split()))
        words.extend(co._for_collation(tok).split())
    return words, marks


def blocks(base: list, wit: list, edges: tuple = (True, True)) -> list:
    """As `measure_coverage_bound.sites`, with the witness coordinates. `edges`: whether each end is one of the
    unit, where words added are not compared."""
    cb_, cw = [cb.canon(x) for x in base], [cb.canon(x) for x in wit]
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, cb_, cw, autojunk=False).get_opcodes():
        if tag == 'equal' or tag == 'insert' and (edges[0] and i1 == 0 or edges[1] and i1 == len(base)):
            continue
        if cb.letters(cb_[i1:i2]) == cb.letters(cw[j1:j2]):
            continue
        out.append((i1, i2, j1, j2))
    return out


def _cut(words, short=frozenset()) -> list:
    """The PTS's words with those it cuts short as a mark, and `rūpiñ ca` joined, as the base divides."""
    out = []
    for k, w in enumerate(words):
        if k in short or '°' in w or '…' in w:
            out.append('…')
        elif w == 'ca' and out and out[-1].endswith('ñ'):
            out[-1] += 'ca'
        else:
            out.append(w)
    return out


def own_ee(uid: str, base: list) -> tuple:
    """`(words, marks, blocks)` of the PTS where it is collated on its own path: as `marks_map` and `blocks`,
    but each section or paragraph is compared with its own, and a place that touches a word cut short is
    left out."""
    from foureditions.alignment import ee_apart, own_path, patthana_align as pa, patthana_windows as pw
    cells, at = [], 0
    if own_path.whole(uid):
        for s in pw.sections(uid):
            end = at + len(marks_map(pw.text_of(s, 'vri'))[0])
            if 'ausente' not in s['pts']:
                cells.append((at, end, _cut(pa.given(s, 'pts')[0])))
            at = end
        if at != len(base):
            raise ValueError(f'{uid}: {at} words in its sections, {len(base)} collated')
    else:
        own, its = ee_apart.cells(uid, base)
        for c in own:
            if len(c) == 4:
                cells.append((c[0], c[1], _cut(*ee_apart.words(base[c[0]:c[1]], its[c[2]:c[3]]))))
    words, marks, out = [], set(), []
    for a, b, said in cells:
        ww, mm = marks_map(' '.join(said))
        if own_path.whole(uid):
            ww, mm = _divided(base[a:b], *_joined(base[a:b], ww, mm))
        k = len(words)
        for i1, i2, j1, j2 in blocks(base[a:b], ww, edges=(a == 0, b == len(base))):
            if not any(j1 <= m <= j2 for m in mm):
                out.append((a + i1, a + i2, k + j1, k + j2))
        marks |= {k + m for m in mm}
        words += ww
    return words, marks, out


def _tail_of_cut(base: list, words: list, marks: set, site: tuple) -> bool:
    """Whether what an edition has at a site is the end of the base's words there, after its mark: `…ṭṭhānaṃ` for
    `āhārasamuṭṭhānaṃ`, `bhāvanāya…hetukaṃ` for `bhāvanāya pahātabbahetukaṃ`."""
    from foureditions.alignment import patthana_milestones as pm
    a, b, c, d = site
    if not (a < b and c < d and c in marks):
        return False
    whole, said = pm.fold(''.join(base[a:b])), pm.fold(''.join(words[c:d]))
    return 2 < len(said) < len(whole) and whole.endswith(said)


def _joined(base: list, words: list, marks: set) -> tuple:
    """`(words, marks)` of an edition with those it writes apart (`na hetuyā`) as one word where `base` has them so
    (`nahetuyā`). Never across a mark."""
    from foureditions.alignment import patthana_milestones as pm
    known, out, at, i, inside = {pm.fold(w) for w in base}, [], {}, 0, frozenset(marks)
    while i < len(words):
        n = next((n for n in (4, 3, 2) if i + n <= len(words) and inside.isdisjoint(range(i + 1, i + n))
                  and pm.fold(''.join(words[i:i + n])) in known), 1)
        at.update((k, len(out)) for k in range(i, i + n))
        out.append(''.join(words[i:i + n]))
        i += n
    at[len(words)] = len(out)
    return out, {at[m] for m in marks}


def _divided(base: list, words: list, marks: set) -> tuple:
    """The other way: a word an edition writes as one (`sahetukocevanacahetu`) cut, in its own letters, where the base
    divides it (`sahetuko ceva na ca hetu`)."""
    from foureditions.alignment import patthana_milestones as pm
    single, runs = [pm.fold(w) for w in base], {}
    for n in range(2, 8):
        for i in range(len(base) - n + 1):
            runs.setdefault(''.join(single[i:i + n]), single[i:i + n])
    known, out, at = set(single), [], {}
    for k, w in enumerate(words):
        at[k], f = len(out), pm.fold(w)
        pieces, rest = [], w
        for x in runs[f][:-1] if len(f) > 5 and f not in known and f in runs else ():
            cut = next((c for c in range(1, len(rest)) if pm.fold(rest[:c]) == x and pm.fold(rest[:c + 1]) != x), None)
            if cut is None:
                pieces, rest = [], w
                break
            pieces.append(rest[:cut])
            rest = rest[cut:]
        out += [*pieces, rest]
    at[len(words)] = len(out)
    return out, {at[m] for m in marks}


#: (unit, edition) → the cells `own_sections` compared: `(first word of the base, end, first of the edition, end)`
_CELLS = {}


#: beyond these many words apart, or steps, `fewest_left` gives up, and the texts are paired as `blocks` does
APART, STEPS = 60, 400_000
#: what a word costs that the edition lacks, one it adds, and one for another. The first is the least: where the two are
#: as good, `dhammo` is what `āsavo nosavassa …pe…` leaves out, and `nosavassa` is not added
LACKED, ADDED, CHANGED = 2, 3, 4
#: a label of Mᵉ: bare stems (`saṅkhyāvāra suddha`, `hetvādi`), and no number
_LABEL = re.compile(r'(?!(?:nava|pañca|satta|aṭṭha|dasa|soḷasa|terasa|cuddasa|bārasa|dvādasa|ekādasa|vīsa|ca|na)$).*(?:[^āīūeoṃ]a|ādi|tyādi|tvādi)$')


def _plain(text: str) -> str:
    """Folded letters put together, with what meets at a join as inside a word: `…ānañ` + `ca`, `nissaya` + `atthi`."""
    return re.sub(r'(.)\1+', r'\1', re.sub(r'[ñṅṇnm](?=[kgcjṭḍtdpb]|$)', 'ṃ', text))


def letters_alike(lemma: str, reading: str) -> bool:
    from foureditions.alignment import patthana_milestones as pm
    one, two = (_plain(''.join(pm.fold(w) for w in x.split())) for x in (lemma, reading))
    return one == two


def fewest_left(made: list, its: list, marks: set, spare: list, witness: str = '', bmarks: set = frozenset()):
    """The differences `(a, b, c, d)` between the base with its notes and an edition, paired so that the fewest words
    differ; None if there are too many. Every word the edition prints has to be explained: it is the base's, whole or
    cut short beside a mark, or it is counted. Words of the base are free only where the edition prints a mark, or
    if they are not owed (`spare`: titles); of the edition, those that only declare an abbreviation (`saṅkhittaṃ`).
    `bmarks`: before which words the base prints a mark. Two words that only the folding makes alike count, if the new
    style owes what tells them apart. In Cᵉ a word may be cut short with no mark (`cut_short`), and so in any where
    the base abridges after it. By cost, the cheapest first: it goes only as far from the diagonal as the texts differ."""
    from foureditions.alignment import collate as co
    from foureditions.alignment import patthana_milestones as pm

    @functools.lru_cache(None)
    def key(w):
        k = pm.fold(cb.letters([w]))
        if witness == 'Ee':
            k = k.replace('vy', 'by').replace('ñoj', 'ṃyoj')
        return _plain(k)

    @functools.lru_cache(None)
    def alike(v, w):
        return v == w or outside(v, w, True) or co.same_reading(w, v, witness) or cb.spelling_by_rule(v, w, witness == 'Ee')
    x, y, n, m = [key(w) for w in made], [key(w) for w in its], len(made), len(its)
    declares = [outside('', w, True) for w in its]
    wide = m + 1
    came, done, costs, rows, cost = {0: None}, set(), {0: 0}, collections.defaultdict(list), 0
    rows[0] = [0]
    end = n * wide + m
    while rows:
        if not rows[cost]:
            del rows[cost]
            if not rows:
                break
            cost = min(rows)
            if cost > APART * ADDED:
                return None
        at = rows[cost].pop()
        if at in done:
            continue
        done.add(at)
        if at == end:
            break
        if len(done) > STEPS:
            return None
        i, j = divmod(at, wide)
        free, paid = [], []
        if i < n and j < m and x[i] == y[j] and alike(made[i], its[j]):
            free.append((i + 1, j + 1))
            if j not in marks and not spare[i]:      # nothing is cheaper than going on
                paid = None
        elif i < n and j < m:
            a, b, p, q = x[i], y[j], i + 1, j + 1
            while a != b:                # `hetu dhammo`, `hetudhammo`
                if len(a) < len(b) and b.startswith(a.rstrip('ṃ')) and p < n:
                    a, p = _plain(a + x[p]), p + 1
                elif len(b) < len(a) and a.startswith(b.rstrip('ṃ')) and q < m and q not in marks:
                    b, q = _plain(b + y[q]), q + 1
                else:
                    break
            if a == b and (p, q) != (i + 1, j + 1):
                free.append((p, q))
            stem = y[j]                  # `āsavaṃ` is no `āsavañca` cut short
            if stem and x[i] != y[j] and (x[i].startswith(stem) and (
                    j + 1 in marks or spare[i] or len(x[i]) - len(stem) > 2 < len(stem) and (witness == 'Ce' or i + 1 in bmarks))
                    or j in marks and len(y[j]) > 2 and x[i].endswith(y[j])):
                free.append((i + 1, j + 1))
            paid = [(CHANGED, i + 1, j + 1)]
        if paid is not None:
            if i < n:
                paid.append((0 if j in marks or spare[i] else LACKED, i + 1, j))
            if j < m:
                paid.append((0 if declares[j] else ADDED, i, j + 1))
        for more, p, q in [*((0, *x) for x in free), *(paid or ())]:
            k = p * wide + q
            if k not in done and cost + more < costs.get(k, cost + more + 1):
                costs[k], came[k] = cost + more, (at, more > 0)
                rows[cost + more].append(k)
    out, at = [], end
    while came[at]:
        before, pays = came[at]
        if pays:
            (a, c), (b, d) = divmod(before, wide), divmod(at, wide)
            if out and out[-1][0] == b and out[-1][2] == d:
                out[-1] = (a, out[-1][1], c, out[-1][3])
            else:
                out.append((a, b, c, d))
        at = before
    return out[::-1]


def left_untold(uid: str, witness: str, notes: list, base: list, words: list, marks: set, titles: list,
                bmarks: set = frozenset()) -> list:
    """What the notes of a witness leave untold in the Paṭṭhāna, **however the texts are paired**: the notes are applied to
    the base, cell by cell, and what comes out is compared with the edition (`fewest_left`): `(first word of the base,
    end, lemma, reading, what stands before, after, the same in the edition)`. In a formula said ten times a difference
    may be told on one of them and paired with another; and one inside a passage the edition abridges is a difference
    all the same. `notes`: `(first, end, reading)` of those the XML gives as reliable."""
    from foureditions.alignment.patthana_align import _REFERS as refers, _fold
    out, notes, ordered = [], sorted(notes, key=lambda x: x[:2]), sorted(marks)
    before = None                        # what is left at the end of a cell, if it goes on in the next
    starts = [x[0] for x in notes]
    for lo, hi, c, d in _CELLS.get((uid, witness), ()):
        made, whence, at = [], [], lo
        for a, b, reading in notes[bisect.bisect_left(starts, lo):bisect.bisect_left(starts, hi)]:
            if a < at:
                continue
            said = reading.lower().split()
            made += base[at:a] + said
            whence += [*range(at, a), *[a] * len(said)]
            at = b
        made += base[at:hi]
        whence += range(at, hi)
        its, mm = words[c:d], {m - c for m in ordered[bisect.bisect_left(ordered, c):bisect.bisect_right(ordered, d)]}
        if made == its:
            before = None
            continue
        spare = [q < len(titles) and titles[q] or outside(w, '', True) for q, w in zip(whence, made)]
        said_at = {k for k, q in enumerate(whence) if q in bmarks and (not k or whence[k - 1] != q)}
        sites = fewest_left(made, its, mm, spare, witness, said_at)
        sites, over = blocks(made, its, edges=(False, False)) if sites is None else sites, None
        for a, b, j1, j2 in sites:
            lem, rd = ' '.join(made[a:b]), ' '.join(its[j1:j2])
            if b == len(made) and j2 == len(its):
                over = (lem, rd, len(out))
            if before and a == 0 and j1 == 0:        # `kusalo hetu` | `dhammo`, `kusalo hetudhammo`: one difference, or none
                lem, rd, at = f'{before[0]} {lem}'.strip(), f'{before[1]} {rd}'.strip(), before[2]
                del out[at:]
                if letters_alike(lem, rd):
                    continue
            if j1 == j2 and any(j1 - 1 <= m <= j2 + 1 for m in mm) or outside(lem, rd, True) \
                    or not_due(made[a:b], its[j1:j2], [titles[q] if q < len(titles) else False for q in whence[a:b]], witness) \
                    or rd and (cut_short(made[a:b], its[j1:j2], witness == 'Ce') or _tail_of_cut(made, its, mm, (a, b, j1, j2))):
                continue
            where = whence[a] if a < len(whence) else hi
            if a == b and (witness == 'Ms' and all(map(_LABEL.match, its[j1:j2])) or 'bandhitab' in _fold(rd)
                           or refers.search(_fold(rd))):
                continue                 # a label; or `cakkaṃ (bandhitabbaṃ)`, which says that it abridges
            if a == b and (where in bmarks or j2 - j1 > 1 and {where - 1, where + 1} & bmarks):
                continue                 # the base abridges there
            if b > a and refers.search(_fold(rd)) and not refers.search(_fold(lem)):
                continue                 # the edition refers to another place (`itare pana dvepi vārā …`)
            shown = lambda f, g: ' '.join(('… ' if k in mm else '') + its[k] for k in range(max(0, f), min(len(its), g)))
            out.append((where, whence[b - 1] + 1 if b > a else where, lem, rd, ' '.join(made[max(0, a - 6):a]),
                        ' '.join(made[b:b + 6]), shown(j1 - 6, j1), shown(j2, j2 + 6)))
        before = over
    return out


def own_sections(uid: str, base: list, edition: str) -> tuple:
    """As `own_ee`, for the other editions in the Paṭṭhāna, which its own aligner collates. The book says the same hundreds
    of times, so the two texts are first cut where its structure says they are at the same place (the question and
    the condition: `patthana_milestones.cells`), and **compared here inside each cell**, not as the aligner does. The words an
    edition writes apart are taken as the base has them (Cᵉ `na hetuyā`), and those it cuts short (`na…pe…hetuko`,
    `atthi,`) as a mark."""
    from foureditions.alignment import patthana_align as pa, patthana_milestones as pm, patthana_windows as pw
    words, marks, out, at = [], set(), [], 0
    held = _CELLS[uid, next(w for w, e in cb.KEY.items() if e == edition)] = []
    for s in pw.sections(uid):
        own = pw.text_of(s, 'vri').split()
        mine = pa.prepare(own, 'vri')
        end = at + len(mine.text)
        if 'ausente' not in s[edition]:
            given = pa.given(s, edition)[0]
            said = pa.prepare(given, edition)
            x, y = pm.milestones(own, 'vri'), pm.milestones(given, edition)
            for i, i2, j, j2 in pm.cells(x, y, pm.pair(x, y), len(own), len(given)):
                a, b, c, d = pa._whole(mine, i), pa._whole(mine, i2), pa._whole(said, j), pa._whole(said, j2)
                cut = {k for k in said.cut if c <= k < d}
                for k in sorted(cut):               # `na purejāta°`: one word cut short, written as two
                    while k > c and said.text[k - 1] in ('na', 'no'):
                        k -= 1
                        cut.add(k)
                kept = [k for k in range(c, d) if k not in cut]
                mm = {bisect.bisect_left(kept, m) for m in said.marks | cut if c <= m <= d}
                here = base[at + a:at + b]
                ww, mm = _divided(here, *_joined(here, [said.text[k] for k in kept], mm))
                k = len(words)
                for i1, i2_, j1, j2_ in blocks(here, ww, edges=(at + a == 0, at + b == len(base))):
                    if edition == 'pts' and any(j1 <= m <= j2_ for m in mm):
                        continue                    # as in `own_ee`: what touches a word cut short
                    place = (at + a + i1, at + a + i2_, k + j1, k + j2_)
                    if out and out[-1][1] == place[0] and out[-1][3] == place[2]:       # one difference over two cells
                        place = (out[-1][0], place[1], out.pop()[2], place[3])
                    out.append(place)
                marks |= {k + m for m in mm}
                words += ww
                held.append((at + a, at + b, k, len(words)))
        at = end
    if at != len(base):
        raise ValueError(f'{uid}: {at} words in its sections, {len(base)} collated')
    return words, marks, out


class Spans:
    """Where the notes of a witness stand, `(first word, the one after the last, …)`, found by word."""

    def __init__(self, spans=()):
        self.at, self.starts, self.ends = (collections.defaultdict(list) for _ in range(3))
        for s in spans:
            self.starts[s[0]].append(s)
            self.ends[s[1]].append(s)
            for k in range(s[0], s[1]):
                self.at[k].append(s)

    def near(self, i1: int, i2: int, reach: int) -> bool:
        return any(k in self.at for k in range(i1 - reach, i2 + reach))

    def on(self, i1: int, i2: int) -> list:
        """Those that cover a site, as `measure_coverage_bound.covered` has it."""
        if i1 == i2:                        # insertion after base word i1-1
            return self.starts.get(i1, []) + self.ends.get(i1, [])
        return [s for k in range(i1, i2) for s in self.at.get(k, ())]


def outside(lemma: str, reading: str, patthana: bool = False) -> bool:
    """Whether the new style owes nothing for this site (`--new-style`). `patthana`: the unit is of the
    Paṭṭhāna, where a declared abbreviation is not shown."""
    from foureditions.apparatus import xml_notes_new_style as ns
    if patthana and reading:
        rest = ns.undeclared(lemma, reading)
        if rest is not None and (not rest or rest == lemma.lower()
                                 or lemma and ns.kind_of(lemma, rest) != ns.SUBSTANTIVE):
            return True
    return bool(lemma and reading) and ns.kind_of(lemma, reading) in (ns.SPELLING, ns.JOINING, ns.NASAL)


def kept_readings(xml_dir: str) -> dict:
    """`{unit|n: witnesses}` of the readings that the XML of `xml_dir` shows."""
    from foureditions.apparatus import unknown
    kept = {}
    for f in glob.glob(os.path.join(xml_dir, '*.mul.xml')):
        with open(f, encoding='utf-16', newline='') as fh:
            for m, a, unit in unknown.notes_of(fh.read()):
                kept[f"{unit}|{a.get('n')}"] = set(re.findall(r'<rdg wit="([^"]+)"', m.group(0)))
    return kept


def _text(x) -> str:
    """The reading in an entry of the sidecar or of the collation's record."""
    while isinstance(x, dict):
        x = x.get('lectura')
    return x if isinstance(x, str) else ''


def _whole(lemma: str, said: str, composed: str) -> str:
    """A published reading over the whole lemma. The XML writes a note on `atthipaccayena paccayo` ] `atthipaccayena` as
    `paccayo` ] absent, and the sidecar keeps that `''`: the words both have, before it or after, are given back."""
    own, mine, its = lemma.lower().split(), said.lower().split(), composed.lower().split()
    n = len(its) - len(mine)
    if n > 0 and any(its[:k] == own[:k] and its[k:k + len(mine)] == mine and its[k + len(mine):] == own[len(own) - n + k:]
                     for k in range(n, -1, -1)):
        return composed
    return said


_FILE_OF = {}


@functools.lru_cache(maxsize=4)
def _vri_file(name: str) -> tuple:
    from foureditions.apparatus import collated
    with open(collated._source(name), encoding='utf-16', newline='') as fh:
        raw = fh.read()
    return raw, collated.walk(raw, file=name)


def title_words(uid: str, base: list) -> list:
    """Per base word, whether the VRI's file has it in a heading or as its closing ordinal: what
    `collated.heading_claims` is given. All False when the unit is not placed in its file."""
    from foureditions.apparatus import collated
    if not _FILE_OF:
        _FILE_OF.update({u['id']: f for f in collated.nikaya_files() for u in collated.units_of(f)})
    none = [False] * len(base)
    from foureditions.alignment import own_path
    if own_path.second_file(uid) is not None:       # in two files: by the windows' own headings
        from foureditions.alignment import patthana_align as pa, patthana_windows as pw
        out = []
        for s in pw.sections(uid):
            heads = pa.headings(s)
            for k, w in enumerate(pw.text_of(s, 'vri').split()):
                out += [k in heads] * len(marks_map(w)[0])
        return out if len(out) == len(base) else none
    if uid not in _FILE_OF:
        return none
    raw, flow = _vri_file(_FILE_OF[uid])
    placed = collated.place(flow, base, 0, raw)
    if placed is None:
        return none
    for i, x in placed.items():
        none[i] = collated._in_title(raw, flow[x][2]) or bool(
            collated._ORDINAL_ONLY.match(base[i])
            and collated.closing_ordinal(raw, flow[x][2], base[i]))
    return none


def title_reasons(notes: list) -> dict:
    """`{witness: base positions}` of the readings set aside for being only a title or a label;
    `notes`: `(the note's entry of the sidecar, its first base word, the one after its last)`."""
    from foureditions.apparatus import collated
    out = {}
    for e, a, b in notes:
        for w, x in (e.get('apartan') or {}).items():
            why = (x or {}).get('por') or ''
            if why.startswith(collated.TITULO) or why == collated.MS_HEADING:
                out.setdefault(w, set()).update(range(a, b))
    return out


def only_title(i1: int, i2: int, titles: list, aside: set, is_covered: bool) -> bool:
    """Whether a site is one of titles alone, which the XML does not owe."""
    if i2 > i1 and all(titles[i1:i2]):
        return True
    return not is_covered and any(i in aside for i in (range(i1, i2) if i2 > i1 else (i1 - 1, i1)))


def of_a_title(lemma: str, reading: str, i1: int, i2: int, aside: list) -> bool:
    """Whether what is left untold is of titles alone: every note set aside there is for that, and one of them has
    these words. `aside`: `(first base word, the one after its last, lemma, reading, why)` of the witness. A text the
    edition has where the VRI has a title is owed."""
    from foureditions.apparatus import collated
    alone = {f'{collated.TITULO}: {x}' for x in (collated.HEADING_ONLY, collated.TITLE_ON_COLOPHON, 'colofón')}
    here = [x for x in aside if x[0] <= max(i2, i1 + 1) and x[1] >= i1]
    return bool(here) and all(x[4] in alone for x in here) and any(
        set(lemma.split()) <= set(x[2].split()) and set(reading.split()) <= set(x[3].split()) for x in here)


def in_window(text: str, sheets: dict, e: str = 'bjt') -> tuple:
    """`marks_map` of the words of `text` the collation compares: those between the borders of the unit's window
    (`collate._window_exception`), where it has one. `collate.texts` gives the pages where the unit is, with its
    neighbours, and in Cᵉ the first text of them may be of another sutta that says nearly the same (SN 47.16:
    Bāhiya's, for Uttiya's)."""
    from foureditions.apparatus import printed_text
    marks = marks_map(text)[1]
    words, first, last = printed_text.window(text, sheets, e)
    return words[first:last], {m - first for m in marks if first <= m <= last}


_NOTE_NUMBER = re.compile(r'^\d+(?=\D)|(?<=\D)\d+$')


def without_note_numbers(words: list) -> list:
    """The words without the number of a footnote joined to them (`bahu4`), which our source of Kᵉ and Sᵉ has kept."""
    return [_NOTE_NUMBER.sub('', w) if any(c.isdigit() for c in w) else w for w in words]


def ms_labels(sheets: dict, words: list) -> list:
    """Per word of the Mahāsaṅgīti's text, whether its editors wrote it as a heading or a closing; all False if the
    segments do not give those words."""
    from foureditions.sources import ms
    out, there = [], []
    for ref, text in sheets.get('ms') or ():
        sc, own = ms.file_of(ref.split(':')[0]), marks_map(text)[0]
        there += own
        out += [bool(sc and ms._labels(sc).get(ref, (0, False))[1])] * len(own)
    return out if there == words else [False] * len(words)


def but_labels(base: list, words: list, labels: list, sites: list) -> list:
    """The sites without those that are of headings of the Mahāsaṅgīti alone, which are no readings
    (`collate.HEADINGS_OFF_READINGS`): the words added are all of them, or the others are the base's."""
    out = []
    for i1, i2, j1, j2 in sites:
        rest = [words[k] for k in range(j1, j2) if not labels[k]]
        if len(rest) == j2 - j1 or (rest or i2 > i1) and \
                cb.letters(map(cb.canon, rest)) != cb.letters(map(cb.canon, base[i1:i2])):
            out.append((i1, i2, j1, j2))
    return out


def aligned(uid: str, folder: str, only: str = '') -> tuple:
    """What is compared of a unit, the same for the two styles: `(record, words of the base, its marks, whether
    they are those collated, {witness: (words, marks, blocks)})`."""
    from foureditions.alignment import collate as co, own_path
    _, acta = pickle.load(open(os.path.join(folder, re.sub(r'\W', '_', uid) + '.pkl'), 'rb'))
    base = acta['lema_base']
    U = co._units()
    sheets = {}
    txt = co.texts(U, co.locate(U, uid), {}, sheets=sheets)
    bw, bmarks = marks_map(txt['vri'])
    if bw != base:
        bmarks = set()          # coordinates do not match: no base marks (counted below)
    found = {}
    for w in acta.get('cotejados') or []:
        if only and w != only:
            continue
        if w == 'Ee' and own_path.covers(uid, 'Ee') and not own_path.whole(uid):
            if (got := own_ee(uid, base))[0]:
                found[w] = got
            continue
        if own_path.whole(uid):
            if (got := own_sections(uid, base, cb.KEY[w]))[0]:
                found[w] = got
            continue
        t = txt.get(cb.KEY.get(w))
        if t:
            ww, wmarks = in_window(t, sheets) if w == 'Ce' else marks_map(t)
            labels = ms_labels(sheets, ww) if w == 'Ms' else ()
            ww = without_note_numbers(ww)
            bl = blocks(base, ww)
            found[w] = (ww, wmarks, but_labels(base, ww, labels, bl) if any(labels) else bl)
    return acta, base, bmarks, bw == base, found


def more_than(notes: list, base: list, said: list, site: tuple, titles: list, patthana: bool = False) -> bool:
    """Whether a site differs in more than its `notes` say: the base with their readings in it is compared with
    the witness, and something is left that the new style owes. A spelling and a word missing beside it are one
    site, with a note of the spelling alone. Titles, and what the collation takes for the same reading or for a
    sandhi, are not differences."""
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated
    i1, i2, j1, j2 = site
    lo, hi = min([i1, *(x[0] for x in notes)]), max([i2, *(x[1] for x in notes)])
    words, is_title, at = [], [], lo
    for a, b, _, reading, *_ in sorted(notes, key=lambda x: x[:2]):
        if a < at:
            continue                                # two notes on the same words: the first
        words += base[at:a] + reading.lower().split()
        is_title += titles[at:a] + [False] * len(reading.split())
        at = b
    words += base[at:hi]
    is_title += titles[at:hi]
    there = said[max(0, j1 - (i1 - lo)):j2 + (hi - i2)]
    for a, b, c, d in blocks(words, there, edges=(False, False)):
        lemma, reading = ' '.join(w for w, t in zip(words[a:b], is_title[a:b]) if not t), ' '.join(there[c:d])
        if b > a and not lemma:                          # titles alone
            continue
        joined = co.canonical_sandhi(lemma), co.canonical_sandhi(reading)
        if not (lemma and reading) or not (
                outside(lemma, reading, patthana) or joined[0] == joined[1] or outside(*joined) or collated.is_elision(lemma, reading) or collated.only_juncture(lemma, reading)):
            return True
    return False


#: how a word cut short in the middle ends: not as those before a vowel do (`etad`, `tass'`, `yam`); but `sukk`,
#: `thull`, `samm`, `paṭiññ` are cut
_CUT_END = re.compile(r'(?:^|(.)(?!\1))[^aāiīuūeoṃṅñnmdry]$|(?:kk|ll|mm|ññ|ṃñ|ṃm)$')


_TWICE = re.compile(r'([^aāiīuūeo])\1')
#: words on each side of a site where nothing may be left, for it to be told by notes cut another way
BESIDE_TOLD = 3


@functools.lru_cache(maxsize=1 << 16)
def only_written(lemma: str, reading: str, witness: str, new_style: bool) -> bool:
    """Whether two texts differ only in what is no loss as a site either (`classify`): the division of the words
    (`lokoti`, `loko ti`), sandhi, spelling by rule; in the new style, all that it does not owe (`outside`)."""
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated
    if not lemma or not reading:
        return False
    a, b = ([cb.canon(w) for w in x.split()] for x in (lemma, reading))
    return cb.letters(a) == cb.letters(b) or co.same_reading(reading, lemma, witness) \
        or co.canonical_sandhi(reading) == co.canonical_sandhi(lemma) \
        or collated.is_elision(lemma, reading) or collated.only_juncture(lemma, reading) \
        or cb.spelling_by_rule(lemma, reading, witness == 'Ee') or new_style and outside(lemma, reading)


def told_another_way(notes: list, base: list, words: list, rows: list, witness: str = '', new_style: bool = False) -> set:
    """Which of `rows` (their places in the list) the notes tell already, paired with other words: the notes are put into
    the whole base, and where what comes out is the edition's text, `BESIDE_TOLD` words around too, nothing is missing.
    `notes`: `(first, end, reading)` of those shown. What is only written otherwise (`only_written`) is nothing missing:
    until 2026-12-28 it was, and in a passage said twice, paired with its other copy, one `loko ti` for `lokoti` made
    the whole passage a loss."""
    from rapidfuzz.distance import Indel
    from foureditions.apparatus import xml_notes_new_style as ns
    made, whence, at = [], [], 0
    for a, b, reading in sorted(notes, key=lambda x: x[:2]):
        if a < at:
            continue
        said = reading.lower().split()
        made += base[at:a] + said
        whence += [*range(at, a), *[a] * len(said)]
        at = b
    made += base[at:]
    whence += [*range(at, len(base)), len(base)]
    spans = []                                      # what differs, a word lacking and another added there as one
    for tag, i1, i2, j1, j2 in Indel.opcodes([ns._nasal(w) for w in made], [ns._nasal(w) for w in words]):
        if tag == 'equal':
            continue
        if spans and spans[-1][1] == i1 and spans[-1][3] == j1:
            spans[-1][1], spans[-1][3] = i2, j2
        else:
            spans.append([i1, i2, j1, j2])
    # stretches of the base where something is
    left = [(whence[i1], whence[i2 - 1] + 1 if i2 > i1 else whence[i1]) for i1, i2, _, _ in spans]
    starts, ends = [x[0] for x in left], list(itertools.accumulate((x[1] for x in left), max))
    return {k for k, r in enumerate(rows) if all(
        only_written(' '.join(made[spans[n][0]:spans[n][1]]), ' '.join(words[spans[n][2]:spans[n][3]]), witness, new_style)
        for n in range(bisect.bisect_left(ends, r['i1'] - BESIDE_TOLD), bisect.bisect_right(starts, r['i2'] + BESIDE_TOLD)))}


def cut_short(base: list, said: list, any_ending: bool = False) -> bool:
    """Whether what the witness has is the base's words cut short with no mark: `uposatha` for `uposathakammaṃ`,
    `adhipati pacca` for `adhipatipaccayena paccayo`, `āp` for `āpatti`. Every word, or two or three taken as one
    (`no gantho`), is one of the base's or its beginning, in their order, and one at least lacks three letters or more.
    `any_ending`: in the Paṭṭhāna Cᵉ cuts them anywhere; elsewhere what is cut ends in a consonant no word ends in
    (`_CUT_END`)."""
    from foureditions.apparatus import xml_notes_new_style as ns
    one = (lambda w: ns._nasal(w)) if any_ending else (lambda w: _TWICE.sub(r'\1', ns._nasal(w)))   # `pakkhap(p)aṭicchannaṃ`
    whole, said, written, k, cut, q = [one(w) for w in base], [one(w) for w in said], said, 0, False, 0
    while q < len(said):
        for take in (3, 2, 1):
            x = ''.join(said[q:q + take])
            stem = x[:-1] if any_ending and x.endswith('ṃ') else x
            ends = ns._nasal(''.join(written[q:q + take]))          # `tass` is no `tas`
            if q + take > len(said) or not stem:
                continue
            at = next((at for at in range(k, len(whole)) if whole[at] == x or len(whole[at]) - len(stem) > 2
                       and whole[at].startswith(stem) and (len(stem) > 2 if any_ending else _CUT_END.search(ends))), None)
            if at is not None:
                cut, k, q = cut or whole[at] != x, at + 1, q + take
                break
        else:
            return False
    return cut


#: words so short and so common that one of them alone is no abbreviation
_SMALL = frozenset('na ca vā va pi ti so sā te me no yo ye yā ko ke kā hi tu kho taṃ yaṃ kiṃ naṃ nu su tena yena'.split())


def by_initials(base: list, said: list) -> bool:
    """Whether what the edition has is the base's words by their first letters: `c u` for `cittassa upakkileso`, `pay dukk`
    for `payoge dukkaṭaṃ`, `a ā` for `atthāpatti`. As many words as the base, or the parts of one, in their order, each
    of four letters at most, with no word's ending (`caraṃ` for `carantaṃ` is a reading), and two or more short of the word
    it begins; one at least no word by itself."""
    from foureditions.apparatus import xml_notes_new_style as ns
    whole, said = [ns._nasal(w) for w in base], [ns._nasal(w) for w in said]
    if not whole or not said or any(len(w) > 4 or len(w) > 2 and w[-1] in 'aāiīuūeoṃ' for w in said) or all(w in _SMALL for w in said):
        return False
    if len(whole) == len(said):
        return all(w.startswith(x) and len(w) - len(x) > 1 for w, x in zip(whole, said))
    if len(whole) > 1:
        return False
    at = len(said[0]) if whole[0].startswith(said[0]) else -1
    for x in said[1:]:
        at = whole[0].find(x, at) + len(x) if at > 0 and whole[0].find(x, at) > 0 else -1
    return at > 0 and len(whole[0]) - sum(map(len, said)) > 3


def not_due(lemma: list, said: list, in_title: list, witness: str) -> str:
    """Why the new style owes no note for a site, by what the two texts have there; '' if it owes one (Jorge, 2026-12-27:
    «corrige el contador»). A title or a label, which it does not show, is taken away from both sides and the rest
    compared; a word our source of the PTS has cut (`qnullq`); initials; the same words joined or divided."""
    from foureditions.alignment import collate as co, left_out
    from foureditions.apparatus import printed_text
    if any('qnull' in w for w in said):
        return 'palabra truncada en la fuente'

    def named(w):
        return HEADING.search(w) or printed_text._TITLE_WORD.search(w)
    mine = [w for w, t in zip(lemma, in_title) if not t and not named(w)]
    its = [w for w in said if not named(w) and not (witness == 'Ms' and _MS_LABEL.search(w))]
    if (len(mine), len(its)) != (len(lemma), len(said)):
        if not mine and not its or mine and its and (
                outside(' '.join(mine), ' '.join(its)) or left_out.joined(' '.join(mine), ' '.join(its))
                or co.canonical_sandhi(' '.join(mine)) == co.canonical_sandhi(' '.join(its))):
            return 'título o rótulo'
    if by_initials(lemma, said):
        return 'abreviación del testigo'
    if lemma and said and _VIRIYA_OF(lemma) == _VIRIYA_OF(said) and left_out.joined(' '.join(lemma), ' '.join(said)):
        return 'mismas palabras, unidas o divididas'
    return ''


#: how the Mahāsaṅgīti names the pairs and threes of the Abhidhamma, which it prints as headings
_MS_LABEL = re.compile(r'(?:duka|tika|dukādi|tikādi|ttikādi|gocchaka|gocchakādi|niddeso?|vāra|vibhaṅga|bhājanīya)$')


def _VIRIYA_OF(words: list) -> list:
    return re.findall('v[iī]riy', ' '.join(words).lower())


def order_once(base: list, words: list, sites: list) -> list:
    """The sites with each change of order as one: a word that is lacking here and is there beside is one difference."""
    from foureditions.alignment import left_out
    a_, b_ = [left_out._plain(w) for w in base], [left_out._plain(w) for w in words]
    regions = left_out.orders(a_, b_, sites)
    if not regions:
        return sites
    return sorted(regions + [x for x in sites if not any(a <= x[0] and x[1] <= b and c <= x[2] and x[3] <= d
                                                         for a, b, c, d in regions)])


def unsaid(notes: list, base: list, said: list, site: tuple, titles: list, sites: list) -> list:
    """What `notes` leave untold of a site: the base with their readings in it is compared with the witness, and each
    stretch that still differs is given as a site, `(i1, i2, j1, j2)`. `notes`: those told on the site or up to three
    words from it, and at the end of each whether it gives a passage in full, of which it has the first words only;
    `sites`: all those of the witness, in order, to know where its words stand."""
    i1, i2, j1, j2 = site
    lo, hi = min([i1, *(x[0] for x in notes)]), max([i2, *(x[1] for x in notes)])
    wide = True
    while wide:                                     # a border inside another site goes to that site's
        wide = False
        for a, b, _, _ in sites:
            if a < lo < b:
                lo, wide = a, True
            if a < hi < b:
                hi, wide = b, True
    # counted from the site, whose place in the witness is known: words divided otherwise farther off are no site
    first = j1 - (i1 - lo) - sum((d - c) - (b - a) for a, b, c, d in sites if (a, b, c, d) != site and lo <= a and b <= i1 and d <= j1)
    last = j2 + (hi - i2) + sum((d - c) - (b - a) for a, b, c, d in sites if (a, b, c, d) != site and i2 <= a and b <= hi and c >= j2)
    first, last = max(first, 0), max(last, j2)
    words, whence, at = [], [], lo
    for a, b, _, reading, *_ in sorted(notes, key=lambda x: x[:2]):
        if a < at:
            continue                                # two notes on the same words: the first
        words += base[at:a] + reading.lower().split()
        whence += [*range(at, a), *[None] * len(reading.split())]
        at = b
    words += base[at:hi]
    whence += range(at, hi)
    out = []
    for a, b, c, d in blocks(words, said[first:last], edges=(False, False)):
        own = [k for k in whence[a:b] if k is not None]
        if b > a and not own or own and all(titles[k] for k in own):
            continue                                # the note's own words, or titles alone
        x = own[0] if own else next((k for k in whence[b:] if k is not None), hi)
        y = own[-1] + 1 if own else x
        if not own and any(n[1] == x and n[-1] is True and len(n) > 5 for n in notes):
            continue                                # the rest of a passage in full
        if x <= i2 and y >= i1:                     # what is outside the site is of another
            out.append((x, y, first + c, first + d))
    return out


def _span(note: dict) -> tuple:
    """The first base word of a note's lemma, and the one after its last."""
    return note['posicion'] - max(len((note.get('lema') or '').split()), 1), note['posicion']


def classify(uid: str, folder: str, notes: dict, kept: dict = None, data: tuple = None, told_sites: list = None,
             parts: bool = False) -> tuple:
    """The sites of a unit no note tells, each with its class, and those told of each witness. `notes`: all those
    of the full XML; `kept`: for the new style, the readings it shows (`kept_readings`). `told_sites` receives
    `(witness, words of the base, words of the witness)`, how many, of each site told.

    `parts` (Jorge, 2026-12-27: «corrige el contador»; for `measure_completeness`): a site a note touches is not taken
    for told whole. What its notes leave untold (`unsaid`) is classed as a site of its own; a word added is told by the
    note that has it inside its words; and words cut short with no mark (`cut_short`) are an abbreviation. A change of
    order is one site (`order_once`), and the new style is not charged with what it does not owe (`not_due`)."""
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated
    acta, base, bmarks, marks_ok, found = data or aligned(uid, folder)
    n = len(base)
    published, composed, entries, unshown = {}, {}, [], {}
    for k, e in notes.items():
        if k.rsplit('|', 1)[0] != uid:
            continue
        note = acta['notas'][e['k']]
        a, b = _span(note)
        entries.append((e, a, b))
        for w, x in e['lecturas'].items():
            said = _whole(note.get('lema') or '', _text(x), _text((note.get('testigos') or {}).get(w)))
            published.setdefault(w, []).append((a, b, note.get('lema') or '', said,
                                                kept is None or w in kept.get(k, ()),
                                                isinstance(x, dict) and x.get('clase') == 'in full'))
        for w, x in (e.get('apartan') or {}).items():
            unshown[e['k'], w] = _text((x or {}).get('que'))
    for k, note in enumerate(acta['notas']):
        for w, x in (note.get('testigos') or {}).items():
            composed.setdefault(w, []).append((*_span(note), note.get('lema') or '', unshown.get((k, w)) or _text(x)))
    titles, aside = [False] * n, {}
    if collated.HEADINGS_NOT_VARIANTS:
        titles, aside = title_words(uid, base), title_reasons(entries)
    readings = {}
    for w, (ww, _, bl) in found.items():
        if w in ('Se', 'Ee', 'Ce', 'Ke'):
            for i1, i2, j1, j2 in bl:
                readings.setdefault((i1, i2), {})[w] = ' '.join(ww[j1:j2]).lower()
    editions = [w for w in found if w in ('Se', 'Ee', 'Ce', 'Ke')]
    rows, counts, patthana = [], {}, uid.startswith('Paṭṭh')
    for w, (ww, wmarks, bl) in found.items():
        if parts:
            bl = order_once(base, ww, bl)
        pub, comp = Spans(published.get(w, ())), Spans(composed.get(w, ()))
        every = bl
        bl = [(i1, i2, j1, j2) for i1, i2, j1, j2 in bl
              if not only_title(i1, i2, titles, aside.get(w, ()), bool(pub.on(i1, i2)))]
        counts[w] = {'S': 0, 'T': 0}
        out = {x[:3] for x in published.get(w, ())}
        hidden = Spans([x for x in published.get(w, ()) if not x[4]] + [x for x in composed.get(w, ()) if x[:3] not in out])
        whole = len(bl)
        for at, (i1, i2, j1, j2) in enumerate(bl):          # `parts` adds to it, at the end, what is left untold
            left_over = at >= whole
            told, mine = ([], hidden) if left_over else (pub.on(i1, i2), comp)
            if parts and not left_over:
                if i1 == i2:                                # a word added inside the words of a note
                    told = told + [x for x in pub.at.get(i1, ()) if x[0] < i1]

                def says(x):
                    return x[4] or outside(x[2], x[3], patthana)
                said = {x for x in told if says(x)}
                if said:
                    beside = {x for k in range(i1 - 3, i2 + 3) for x in pub.at.get(k, ()) if says(x)}
                    left = unsaid(sorted(said | beside), base, ww, (i1, i2, j1, j2), titles, every)
                    shown = sorted(x for x in said if kept is None or not outside(x[2], x[3], patthana))
                    if shown and left != [(i1, i2, j1, j2)]:
                        # notes one after another tell one difference
                        shown = [x for k, x in enumerate(shown) if not k or x[0] > shown[k - 1][1]]
                        counts[w]['S'] += len(shown)
                        counts[w]['T'] += len(shown)
                        if told_sites is not None:
                            told_sites.extend([(w, i2 - i1, j2 - j1)] if len(shown) == 1 else
                                              [(w, len(x[2].split()), len(x[3].split())) for x in shown])
                    bl += left
                    continue
            if kept is not None:
                on = told or mine.on(i1, i2)
                if outside(' '.join(base[i1:i2]), ' '.join(ww[j1:j2]), patthana) or \
                        on and all(outside(x[2], x[3], patthana) for x in on) \
                        and not more_than(on, base, ww, (i1, i2, j1, j2), titles, patthana):
                    continue
                shown = [x for x in told if x[4] and not outside(x[2], x[3], patthana)]
            else:
                shown = told
            if kept is not None and parts and not shown and \
                    (why := not_due(base[i1:i2], ww[j1:j2], titles[i1:i2], w)):
                rows.append({'unit': uid, 'words': n, 'witness': w, 'i1': i1, 'i2': i2, 'base': ' '.join(base[i1:i2]),
                             'reading': ' '.join(ww[j1:j2]), 'class': f'no se debe: {why}', 'context': ''})
                continue
            counts[w]['S'] += 1
            if shown:
                counts[w]['T'] += 1
                if told_sites is not None:
                    told_sites.append((w, i2 - i1, j2 - j1))
                continue
            lem, rd = ' '.join(base[i1:i2]), ' '.join(ww[j1:j2])
            same = readings.get((i1, i2), {})
            cls = None
            if any(not outside(x[2], x[3], patthana) for x in told):       # owed by the new style, not shown
                cls = 'apartada por el filtro'
            elif parts and rd and (cut_short(base[i1:i2], ww[j1:j2], patthana and w == 'Ce')
                                   or patthana and _tail_of_cut(base, ww, wmarks, (i1, i2, j1, j2))):
                cls = 'abreviación del testigo'
            elif i2 - i1 == 1 and not (len(same) == len(editions) and len(set(same.values())) == 1) \
                    and cb.spelling_by_rule(base[i1], rd, w == 'Ee'):
                cls = 'grafía por regla'
            elif lem and rd and co.same_reading(rd, lem, w):
                cls = 'idéntica (lista)'
            elif lem and rd and co.canonical_sandhi(rd) == co.canonical_sandhi(lem):
                cls = 'sandhi (canónica del cotejo)'
            elif lem and rd and collated.is_elision(lem, rd):
                cls = 'elisión'
            elif lem and rd and collated.only_juncture(lem, rd):
                cls = 'unión'
            elif (j2 - j1) - (i2 - i1) >= 2 and any(abs(i1 - m) <= 3 or abs(i2 - m) <= 3 for m in bmarks) \
                    or parts and i1 == i2 and i1 in bmarks:      # `aparehipi` where the base has `…pe…`
                cls = 'in full'
            elif (i2 - i1) - (j2 - j1) >= 1 and any(j1 - 1 <= m <= j2 + 1 for m in wmarks):
                cls = 'abreviación del testigo'
            # a note composed on the site itself and set aside is a loss before any rule by
            # position (Jorge, 2026-12-11): in 45 Eᵉ sites judged by hand, 8 of the 9 losses
            # had been taken for a neighbouring note, a heading or the window's edge
            elif mine.near(i1, i2, 0) or (i1 == i2 and mine.near(i1, i1 + 1, 0)):
                cls = 'apartada por el filtro'
            elif any(HEADING.search(x) for x in base[i1:i2] + ww[j1:j2]) and \
                    (not rd or not lem or i2 - i1 <= 3 or j2 - j1 <= 3):
                cls = 'rótulo o colofón'
            elif (i1 < 10 or i2 > n - 10) and (j2 - j1) > (i2 - i1):
                cls = 'borde de ventana'
            elif not left_over and pub.near(i1, i2, 3):
                cls = 'nota vecina'
            else:
                cls = 'sin nota compuesta'
            ctx = ' '.join(base[max(0, i1 - 4):i1]) + ' [' + lem + '] ' + ' '.join(base[i2:i2 + 4])
            rows.append({'unit': uid, 'words': n, 'witness': w, 'i1': i1, 'i2': i2,
                         'base': lem, 'reading': rd, 'class': cls, 'context': ctx})
        if parts and not patthana:
            lost = [r for r in rows if r['witness'] == w and r['class'] in LOSS]
            said = [(x[0], x[1], x[3]) for x in published.get(w, ()) if not x[5] and (
                x[4] or outside(x[2], x[3], patthana))] if lost else []
            for k in told_another_way(said, base, ww, lost, w, kept is not None) if said else ():
                lost[k]['class'] = TOLD_ELSEWHERE
                counts[w]['S'] -= 1
        if parts and patthana and (uid, w) in _CELLS:
            said = [(a, b, _text((acta['notas'][e['k']].get('testigos') or {}).get(w))) for e, a, b in entries
                    if w in e['lecturas']]
            rows = [r for r in rows if r['witness'] != w or r['class'] not in LOSS]
            left = left_untold(uid, w, said, base, ww, wmarks, titles, bmarks)
            put_aside = [(a, b, acta['notas'][e['k']].get('lema') or '', _text(x.get('que')).lower(), x.get('por') or '')
                         for e, a, b in entries for v, x in (e.get('apartan') or {}).items() if v == w and x]
            for i1, i2, lem, rd, before, after, *its in left:
                titled = collated.HEADINGS_NOT_VARIANTS and of_a_title(lem, rd, i1, i2, put_aside)
                cls = 'no se debe: título o rótulo' if titled else LOSS[0] if hidden.near(i1, i2, 1) else LOSS[1]
                rows.append({'unit': uid, 'words': n, 'witness': w, 'i1': i1, 'i2': i2, 'base': lem, 'reading': rd,
                             'class': cls, 'context': f'{before} [{lem}] {after} || {its[0]} [{rd}] {its[1]}'})
            counts[w]['S'] = counts[w]['T'] + sum(r['witness'] == w and r['class'] in LOSS for r in rows)
    return rows, counts, marks_ok


def summarize(units: dict, sample: list) -> dict:
    """Weighted shares (each site 1/words of its unit, each unit as often as drawn)."""
    sums = {}
    for u in set(sample):
        d, cls = units[u], {}
        for r in d['rows']:
            if r['class'] != 'grafía por regla':
                cls[r['class']] = cls.get(r['class'], 0) + 1
        sums[u] = sum(c['T'] for c in d['counts'].values()) / d['words'], {k: v / d['words'] for k, v in cls.items()}

    def tally(us):
        T, cls = 0.0, {}
        for u in us:
            T += sums[u][0]
            for k, v in sums[u][1].items():
                cls[k] = cls.get(k, 0.0) + v
        Uw = sum(cls.values())
        p = sum(cls.get(c, 0.0) for c in NOISE) / Uw if Uw else 0.0
        recall = T / (T + (1 - p) * Uw) if T + Uw else 0.0
        return T, Uw, cls, p, recall
    T, Uw, cls, p, recall = tally(sample)
    a = cls.get('apartada por el filtro', 0.0)
    rnd = random.Random(cb.SEED)
    bs = sorted(tally([rnd.choice(sample) for _ in sample])[3:] for _ in range(2000))
    ps = sorted(x[0] for x in bs)
    rs = sorted(x[1] for x in bs)
    return {'p_noise': p, 'p_noise_95': [ps[49], ps[1949]],
            'recall': recall, 'recall_95': [rs[49], rs[1949]],
            # of the sample's sites with a reading of the witness, the share whose only one
            # was set aside: to set beside `xml_unreliable` (see `xml_readings`)
            'unreliable_site_share': a / (T + a) if T + a else 0.0,
            'shares': {k: v / Uw for k, v in sorted(cls.items(), key=lambda x: -x[1])}}


def xml_readings(xml: str = 'tipitaka-collated') -> dict:
    """Per witness, the published XML's readings: `{'reliable': n, 'unreliable': n}`.

    A check of the classification, not a part of the estimate (Jorge, 2026-12-11): if the
    sample's share of sites read only by an unreliable reading (`unreliable_site_share`)
    is far below the XML's share of unreliable readings, the classes by position may be
    hiding set-aside notes, as they did before 2026-12-11. Readings are not sites (a note
    may cover several sites, and an unreliable reading may stand where no note was due),
    so the two shares need not be equal."""
    rx = re.compile(r'<rdg wit="([^"]+)"([^>]*)>')
    out = {}
    for f in glob.glob(os.path.join(cb.PUBLISHED, xml, '*.mul.xml')):
        raw = open(f, 'rb').read()
        text = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8')
        for wits, rest in rx.findall(text):
            kind = 'unreliable' if 'unreliable="true"' in rest else 'reliable'
            for w in wits.split():
                d = out.setdefault(w, {'reliable': 0, 'unreliable': 0})
                d[kind] += 1
    return out


def _one(task: tuple) -> tuple:
    uid, folder, notes, kept, only = task
    data = aligned(uid, folder, only)
    return uid, only, {style: classify(uid, folder, notes, its, data) for style, its in kept.items()}


def share(T: int, rows: list) -> dict:
    """Of whole units, not of a sample: the places told, those lost, and the share told."""
    lost = {c: sum(r['class'] == c for r in rows) for c in LOSS}
    due = T + sum(lost.values())
    return {'told': T, 'lost': lost, 'recall': T / due if due else 0.0}


def main(argv=None):
    import multiprocessing
    from foureditions.alignment import own_path
    argv = sys.argv[1:] if argv is None else argv
    styles = (False, True) if '--both' in argv else ('--new-style' in argv,)
    workers = int(argv[argv.index('--workers') + 1]) if '--workers' in argv else 1
    folder, sidecar = cb.published()
    print(f'caché: {folder}\nnotas: {sidecar}', file=sys.stderr, flush=True)
    sizes = cb.frame(folder)
    # each edition on its own sample of the units that collate it (`cb.witness_frame`)
    drawn = {'': (cb.pps(sizes, 60, cb.SEED), {w: cb.pps(cb.witness_frame(folder, w), 60, cb.witness_seed(cb.SEED, w))
                                               for w in cb.KEY})}
    if '--sample' in argv:
        with open(argv[argv.index('--sample') + 1], encoding='utf-8') as fh:
            earlier = json.load(fh)
        drawn['.earlier_sample'] = earlier['sample'], earlier['samples']
    with open(sidecar, encoding='utf-8') as fh:
        every = json.load(fh)
    by_unit, shown = {}, {}
    for k, e in every.items():
        by_unit.setdefault(k.rsplit('|', 1)[0], {})[k] = e
    if True in styles:
        for k, wits in kept_readings(os.path.join(cb.PUBLISHED, NEW_STYLE)).items():
            shown.setdefault(k.rsplit('|', 1)[0], {})[k] = wits
    wanted = list(dict.fromkeys(u for sample, samples in drawn.values()
                                for u in sample + [u for s_ in samples.values() for u in s_]))
    apart = [u for u in cb.witness_frame(folder, 'Ee') if own_path.covers(u, 'Ee')]
    # the largest first: one left for the end would keep a single worker busy
    tasks = [(u, folder, by_unit.get(u, {}), {style: shown.get(u, {}) if style else None for style in styles}, only)
             for us, only in ((wanted, ''), (apart, 'Ee')) for u in us]
    tasks.sort(key=lambda x: -sizes[x[0]])
    got = {}
    with multiprocessing.get_context('fork').Pool(workers) as pool:
        for u, only, found in pool.imap_unordered(_one, tasks):
            got[u, only] = found
            print(f'{len(got)}/{len(tasks)} {u}', file=sys.stderr, flush=True)
    for style in styles:
        units = {u: {'words': sizes[u], 'rows': got[u, ''][style][0], 'counts': got[u, ''][style][1],
                     'marks_ok': got[u, ''][style][2]} for u in wanted}
        for name, (sample, samples) in drawn.items():
            tag = ('.new_style' if style else '') + name
            out_tsv, out_json = (re.sub(r'(\.\w+)$', tag + r'\1', x) for x in (OUT_TSV, OUT_JSON))
            res = result(units, sample, samples, NEW_STYLE if style else 'tipitaka-collated')
            res['ee_apart'] = {}
            for book in ('Yam', 'Paṭṭh', 'Nidd II'):
                its = [got[u, 'Ee'][style] for u in apart if u.startswith(book + ' ')]
                res['ee_apart'][book] = share(sum(c.get('Ee', {}).get('T', 0) for _, c, _ in its),
                                              [r for rows, _, _ in its for r in rows])
            os.makedirs(os.path.dirname(out_tsv), exist_ok=True)
            with open(out_tsv, 'w', newline='', encoding='utf-8') as fh:
                wr = csv.DictWriter(fh, COLUMNS, delimiter='\t')
                wr.writeheader()
                for u in dict.fromkeys(sample + [u for s_ in samples.values() for u in s_]):
                    wr.writerows(units[u]['rows'])
            os.makedirs(os.path.dirname(out_json), exist_ok=True)
            with open(out_json, 'w', encoding='utf-8') as fh:
                json.dump(res, fh, ensure_ascii=False, indent=1)
            print(out_json)
            print(json.dumps({k: res[k] for k in ('units_without_base_marks', 'all', 'by_witness', 'ee_apart')},
                             ensure_ascii=False, indent=1))


def result(units: dict, sample: list, samples: dict, xml_dir: str) -> dict:
    """What is written for a sample: `units` has at least its units."""
    mine = dict.fromkeys(sample + [u for s_ in samples.values() for u in s_])
    res = {'sample': sample, 'samples': samples,
           'units_without_base_marks': [u for u in mine if not units[u]['marks_ok']],
           'all': summarize(units, sample), 'by_witness': {}}
    for w in cb.KEY:
        if not samples[w]:
            continue
        sub = {u: {'words': d['words'], 'counts': {w: d['counts'][w]} if w in d['counts'] else {},
                   'rows': [r for r in d['rows'] if r['witness'] == w]} for u, d in units.items()}
        res['by_witness'][w] = summarize(sub, samples[w])
    xml = xml_readings(xml_dir)
    for w, d in res['by_witness'].items():
        x = xml.get(w) or {}
        n = x.get('reliable', 0) + x.get('unreliable', 0)
        d['xml_readings'] = x
        d['xml_unreliable'] = x.get('unreliable', 0) / n if n else 0.0
    tot = {k: sum(x.get(k, 0) for x in xml.values()) for k in ('reliable', 'unreliable')}
    res['all']['xml_readings'] = tot
    res['all']['xml_unreliable'] = tot['unreliable'] / max(1, sum(tot.values()))
    return res


if __name__ == '__main__':
    main()
