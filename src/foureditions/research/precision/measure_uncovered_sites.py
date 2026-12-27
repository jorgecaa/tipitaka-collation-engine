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

**Titles are no sites, covered or not** (Jorge, 2026-12-23). Since 2026-12-22 the XML does not
publish titles, labels and closings as variants (`collated.HEADINGS_NOT_VARIANTS`), and each one
set aside by that rule counted as a loss: Mᵉ, which writes the titles as bare stems, fell from
49.9 % to 17.9 % in the new style with its readings of the text untouched. Left out are the sites
whose base words are all headings of the VRI (`title_words`), and those a reading set aside as a
title touches (`title_reasons`).  Weighted as the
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

import collections
import csv
import difflib
import functools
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
        if '…' in tok:
            marks.add(len(words))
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
        k = len(words)
        for i1, i2, j1, j2 in blocks(base[a:b], ww, edges=(a == 0, b == len(base))):
            if not any(j1 <= m <= j2 for m in mm):
                out.append((a + i1, a + i2, k + j1, k + j2))
        marks |= {k + m for m in mm}
        words += ww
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


def in_window(text: str, sheets: dict, e: str = 'bjt') -> tuple:
    """`marks_map` of the words of `text` the collation compares: those between the borders of the unit's window
    (`collate._window_exception`), where it has one. `collate.texts` gives the pages where the unit is, with its
    neighbours, and in Cᵉ the first text of them may be of another sutta that says nearly the same (SN 47.16:
    Bāhiya's, for Uttiya's)."""
    from foureditions.apparatus import printed_text
    marks = marks_map(text)[1]
    words, first, last = printed_text.window(text, sheets, e)
    return words[first:last], {m - first for m in marks if first <= m <= last}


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
        if w == 'Ee' and own_path.covers(uid, 'Ee'):
            if (got := own_ee(uid, base))[0]:
                found[w] = got
            continue
        t = txt.get(cb.KEY.get(w))
        if t:
            ww, wmarks = in_window(t, sheets) if w == 'Ce' else marks_map(t)
            found[w] = (ww, wmarks, blocks(base, ww))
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


#: how a word cut short in the middle ends: not as those before a vowel do (`etad`, `tass'`, `yam`)
_CUT_END = re.compile(r'(?:^|(.)(?!\1))[^aāiīuūeoṃṅñnmdry]$')


def cut_short(base: list, said: list, any_ending: bool = False) -> bool:
    """Whether what the witness has is the base's words cut short with no mark: `uposatha` for `uposathakammaṃ`,
    `adhipati pacca` for `adhipatipaccayena paccayo`, `āp` for `āpatti`. Every word, or two or three taken as one
    (`no gantho`), is one of the base's or its beginning, in their order, and one at least lacks three letters or more.
    `any_ending`: in the Paṭṭhāna Cᵉ cuts them anywhere; elsewhere what is cut ends in a consonant no word ends in
    (`_CUT_END`)."""
    from foureditions.apparatus import xml_notes_new_style as ns
    whole, said, k, cut, q = [ns._nasal(w) for w in base], [ns._nasal(w) for w in said], 0, False, 0
    while q < len(said):
        for take in (3, 2, 1):
            x = ''.join(said[q:q + take])
            stem = x[:-1] if any_ending and x.endswith('ṃ') else x
            if q + take > len(said) or not stem:
                continue
            at = next((at for at in range(k, len(whole)) if whole[at] == x or len(whole[at]) - len(stem) > 2
                       and whole[at].startswith(stem) and (len(stem) > 2 if any_ending else _CUT_END.search(stem))), None)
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
            published.setdefault(w, []).append((a, b, note.get('lema') or '', _text(x),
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
            elif parts and rd and cut_short(base[i1:i2], ww[j1:j2], patthana and w == 'Ce'):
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
            elif (j2 - j1) - (i2 - i1) >= 2 and any(abs(i1 - m) <= 3 or abs(i2 - m) <= 3 for m in bmarks):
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
