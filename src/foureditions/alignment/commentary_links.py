"""The VRI commentaries' lemmata linked to the root text (Jorge, 2026-11-27: «necesito un documento
que vincule las palabras claves del vri a su entrada vri de comentario. usa el vri nightly»; the
key words are the bold spans of the commentary, the whole Tipiṭaka, a TSV in the repo).

    python -m foureditions.alignment.commentary_links [--escribe]

Without `--escribe` it prints the counts only. With it, it writes `OUT`: one row per bold span of
the 47 commentaries on the mūla (`vri.lemmata`; the two Visuddhimagga-mahāṭīkā files, `e0103n`
and `e0104n`, comment on no mūla file and are left out), with the commentary paragraph it stands
in and the place where its words are in the root text.

How a lemma is placed, and nothing more:

  1. The commentary's paragraph number (`<p n="2">`, `n="5-7"`; an unnumbered paragraph inherits
     the last) names the root passage it comments. A commentary and the root files it comments
     share a stem (`s0402a` → `s0402m1`…`m3`, `vin02a1`…`a4` → `vin02m1`…`m4`) and are walked as
     one stream each. Where a number names several passages (the Jātaka and the Apadāna restart
     their numbering), the first at or after the passage last chosen is taken: the commentary
     goes through the text in order.
  2. In that passage (with the following ones when the number is a range) its words are sought
     letter for letter, case and punctuation aside, in order after the previous lemma of the same
     paragraph; the last word may be cut where the commentary glues its `ti`
     (`<hi>eva</hi>nti` = `evaṃ`, `<hi>bhūta</hi>saddo`); before the commentary's `ti` its final
     long vowel may be the root's short one (the sandhi of `iti`: `viharatī`ti). Spaces do not
     count, nor the writings the project takes as one (`ṃ`/`ṅ`/`m`, `ñh`/`ṃh`, `ṃy`/`ññ`). A lemma
     written with `…pe…` is sought piece by piece.
  3. Not there: in the two passages before and after. Not there either: «no hallada».

Nothing is guessed: a lemma the commentary writes in another form than the root (a stem, another
inflection, a compound member) comes out «no hallada»; so do the bold spans that are not lemmata
(the opening verses, the names of other books). The unit is the row of `foureditions.tsv` whose
passage is the last at or before the root passage.
"""
from __future__ import annotations

import collections
import csv
import json
import os
import re
import sys

from foureditions.config.runtime import project_path
from foureditions.sources import vri

OUT = project_path('outputs', 'vri-comentario', 'lemas-del-comentario.tsv')
SUMMARY = project_path('outputs', 'vri-comentario', 'resumen.json')
#: commentaries on no mūla file (the Visuddhimagga-mahāṭīkā)
NOT_ON_THE_MULA = ('e0103n', 'e0104n')
NEIGHBOURS = 2           # passages before and after, where a lemma is sought next
#: the negative control (as pali-canon-claude measures its own): the same placement, with the
#: passage shifted this many passages on; what it finds there is found by chance
CONTROL = 7
#: letters a lemma must have to be sought outside its paragraph's neighbourhood: a shorter one
#: stands somewhere in any book (`me`, `ca`, `eva`), and finding it there says nothing
ELSEWHERE_FROM = 5
#: paragraphs that are titles or colophons: a bold span there is not a quotation of the root
HEADING_KINDS = frozenset({'book', 'nikaya', 'chapter', 'title', 'subhead', 'subsubhead', 'centre'})
CUT_FROM = 3             # letters a cut last word must keep to count as the root word's start

HEAD = ['comentario', 'libro del comentario', 'nº de lema', 'párrafo del comentario',
        'página del comentario (birmana)', 'lema', 'pegado detrás', 'texto raíz',
        'párrafo del texto raíz', 'página del texto raíz (birmana)', 'unidad',
        'palabras del párrafo', 'en el texto raíz', 'apariciones en el párrafo', 'estado']

STATES = {
    'own': 'en su párrafo',
    'neighbour': 'en un párrafo vecino',
    # what is not in its paragraph nor in the neighbouring ones (Jorge, 2026-11-27: «las que no
    # cubre al canon pali pueden ser hasta repetidas. la repetición ocurre, o el uso de negritas
    # con otro fin»), in this order:
    'heading': 'negrita de un título',
    'repeated': 'repetida: vinculada en otro lugar del comentario',
    'elsewhere': 'en otro sitio del mismo libro',
    'other-book': 'en otro libro del canon',
    'absent': 'no hallada',
    'no-number': 'sin número de párrafo',
    'no-passage': 'el texto raíz no tiene ese número',
    'no-letters': 'sin letras',
}

_SPLIT = re.compile(r'…\s*pe\s*…|…')


def letters(word: str) -> str:
    """A word reduced to its letters, lower case."""
    return ''.join(ch for ch in word.lower() if ch.isalpha())


def stem(name: str) -> str:
    """`s0402a` → `s0402`, `vin02a3` → `vin02`, `s0402m2` → `s0402`."""
    return re.sub(r'[am]\d*$', '', name)


def numbers(n: str) -> set:
    """The paragraph numbers a printed number covers: `5` → {5}, `5-7` → {5, 6, 7}."""
    m = re.fullmatch(r'(\d+)(?:-(\d+))?', (n or '').strip())
    if not m:
        return set()
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    return set(range(a, b + 1)) if b >= a and b - a < 2000 else {a}


def printed(p) -> str:
    """The number the VRI prints for a passage, without this project's subnumbering
    (`vri.NUMBER_BY_CHAPTER`: `2.1` → `1`; `vri.PART_BY_TITLE`: `16.1` → `16`, `0` → none)."""
    base = os.path.basename(p.file)
    if base in vri.NUMBER_BY_CHAPTER:
        return p.number.split('.')[-1]
    if base in vri.PART_BY_TITLE:
        n = p.number.split('.')[0]
        return '' if n == '0' else n
    return p.number


class Stream:
    """The root passages of a commentary's stem, in order, with their words."""

    def __init__(self, files):
        self.passages = [p for f in files for p in vri.paragraphs(f)]
        self.by_number = collections.defaultdict(list)
        for i, p in enumerate(self.passages):
            for x in numbers(printed(p)):
                self.by_number[x].append(i)
        self._words = {}

    def words(self, i):
        """`(tokens, letters)` of passage `i`: its words in common notation, and each reduced."""
        if i not in self._words:
            toks = self.passages[i].text.split()
            self._words[i] = (toks, [letters(t) for t in toks])
        return self._words[i]

    def candidates(self, n: str) -> list:
        return sorted({i for x in numbers(n) for i in self.by_number.get(x, ())})

    def _index(self):
        if not hasattr(self, '_text'):
            parts, self._starts = [], []
            at = 0
            for i in range(len(self.passages)):
                t = fold(''.join(self.words(i)[1]))
                self._starts.append(at)
                parts.append(t)
                at += len(t) + 1
            self._text = '\x00'.join(parts)
        return self._text, self._starts

    def elsewhere(self, pieces: list, quoted: bool, skip=()):
        """`(passage, (a, b, count))` of the first passage of the stream, outside `skip`, where
        `find` places the lemma; None. Passages are sought by the folded letters of the first
        piece (any of its last word's forms), and confirmed by `find`."""
        import bisect
        text, starts = self._index()
        head, last = pieces[0][:-1], pieces[0][-1]
        seen = set()
        for f in forms_of_last(last, quoted and len(pieces) == 1):
            needle = fold(''.join(head) + f)
            o = text.find(needle)
            while o != -1:
                i = bisect.bisect_right(starts, o) - 1
                if i not in seen and i not in skip:
                    seen.add(i)
                    got = find(pieces, self.words(i)[1], 0, quoted)
                    if got:
                        return i, got
                o = text.find(needle, starts[i + 1] if i + 1 < len(starts) else len(text))
        return None


#: the vowel a word ends in before the quotative `ti`, lengthened by the sandhi (`viharati` +
#: `iti` = `viharatī`ti), and the short one the root text writes
_LONG = {'ī': 'i', 'ū': 'u', 'ā': 'a'}


def forms_of_last(w: str, quoted: bool) -> tuple:
    """The forms the last word of a lemma may have in the root: as written, and, before the
    commentary's `ti`, with its final long vowel short (the sandhi of `iti`)."""
    if quoted and w[-1:] in _LONG:
        return (w, w[:-1] + _LONG[w[-1]])
    return (w,)


def fold(s: str) -> str:
    """Letters with the writings the project takes as one (`collate.same_reading`) made equal,
    every change one letter for one, so that offsets stay: the niggahīta and `ṅ` as `m`
    (`evaṃ hi`/`evañhi`, `saṃgha`/`saṅgha`, a final `m`), `ñh` as `mh`, `my` (`ṃy`) as `ññ`."""
    return s.replace('ṃ', 'm').replace('ṅ', 'm').replace('ñh', 'mh').replace('my', 'ññ')


def find(pieces: list, ls: list, start: int, quoted: bool = False):
    """`(first, last, count)`: the words of `ls` where `pieces` (lists of letter-words) stand,
    piece after piece, the first at or after word `start` (else the first anywhere); `count` is
    how many times the first piece stands. None when not there. `quoted`: the commentary glues
    `ti` after it.

    Letters are compared with the spaces taken out, so that where each text cuts its words does
    not count (`vuḍḍhamapacāyanti` = `vuḍḍha mapacāyanti`); a piece starts where a root word
    starts, and ends where one ends, or inside one when its last word keeps `CUT_FROM` letters
    (cut before the commentary's `ti`), or before the root's own glued `ti` (`meti`)."""
    text = fold(''.join(ls))
    starts, word_at = set(), []
    for k, w in enumerate(ls):
        starts.add(len(word_at))
        word_at.extend([k] * len(w))
    ends = {len(''.join(ls[:k + 1])) for k in range(len(ls))} if ls else set()

    def at(piece, offset, last_piece):
        """End offset of `piece` standing at `offset` (a word start), or None."""
        head = ''.join(piece[:-1])
        for f in forms_of_last(piece[-1], quoted and last_piece):
            whole = fold(head + f)
            if text.startswith(whole, offset):
                end = offset + len(whole)
                # or the root glues its own quotative there (`meti` = `me` + `ti`)
                if end in ends or len(f) >= CUT_FROM or (text.startswith('ti', end) and end + 2 in ends):
                    return end
        return None

    def whole(offset):
        end = at(pieces[0], offset, len(pieces) == 1)
        if end is None:
            return None
        for j, piece in enumerate(pieces[1:], 1):
            limit = min(len(text), end + 2000)
            got = None
            for o in range(end, limit):
                if o in starts:
                    got = at(piece, o, j == len(pieces) - 1)
                    if got is not None:
                        break
            if got is None:
                return None
            end = got
        return end

    first = fold(pieces[0][0])[:1]
    hits = [o for o in sorted(starts) if o < len(text) and text[o] == first
            and at(pieces[0], o, len(pieces) == 1) is not None]
    words = [word_at[o] for o in hits]
    order = [o for o, w in zip(hits, words) if w >= start] + [o for o, w in zip(hits, words) if w < start]
    for o in order:
        end = whole(o)
        if end is not None:
            return word_at[o], word_at[end - 1], len(hits)
    return None


def pieces_of(lemma: str) -> list:
    out = []
    for part in _SPLIT.split(lemma):
        ws = [w for w in (letters(x) for x in part.split()) if w]
        if ws:
            out.append(ws)
    return out


def units() -> dict:
    """`{(root file, passage number, Burmese page): unit id}` from `foureditions.tsv`."""
    out = {}
    with open(project_path('foureditions.tsv'), encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh, delimiter='\t'):
            ref = (r.get('cst_ref') or '').strip()
            if ':' not in ref or 'duplicada:' in (r.get('flags') or ''):
                continue
            f, _, num = ref.partition(':')
            try:
                p = vri.paragraph(f, num, (r.get('page_myanmar') or '').strip() or None)
            except vri.VRIError:
                continue
            if p is not None:
                out.setdefault((p.file, p.number, p.pages.get('M')), r['id'])
    return out


def _block(stream: Stream, first: int, wanted: set) -> list:
    """Passage `first` and the following ones of the same file a range number also covers."""
    block = [first]
    while (block[-1] + 1 < len(stream.passages)
           and numbers(printed(stream.passages[block[-1] + 1])) & wanted
           and stream.passages[block[-1] + 1].file == stream.passages[first].file):
        block.append(block[-1] + 1)
    return block


def _place(stream: Stream, block: list, lemmas: list) -> list:
    """For each `(pieces, quoted)` of one commentary paragraph, in order: `(passage, (a, b, count),
    state)` or None."""
    out, cursor = [], 0
    for pieces, quoted in lemmas:
        if not pieces:
            out.append(None)
            continue
        hit = None
        for k, i in enumerate(block):
            got = find(pieces, stream.words(i)[1], cursor if k == 0 else 0, quoted)
            if got:
                hit = (i, got, 'own')
                if k == 0:
                    cursor = got[1] + 1
                break
        if hit is None:
            lo = max(0, block[0] - NEIGHBOURS)
            hi = min(len(stream.passages), block[-1] + NEIGHBOURS + 1)
            for i in sorted(set(range(lo, hi)) - set(block), key=lambda i: abs(i - block[0])):
                got = find(pieces, stream.words(i)[1], 0, quoted)
                if got:
                    hit = (i, got, 'neighbour')
                    break
        out.append(hit)
    return out


def link(names: list, stream: Stream, unit_at: list, title: str, control=None):
    """The rows of one stem's commentaries (`names`, in order) against its root `stream`.

    Where a number names several passages (the Jātaka and the Apadāna restart their numbering),
    the one in which most of the paragraph's lemmata stand in it is taken; on a tie, the first at
    or after the passage last chosen (the commentary goes through the text in order)."""
    pointer = 0
    runs = []
    titles = {n: vri.commentary_title(n) for n in names}     # a group's files have their own
    for name in names:
        for lem in vri.lemmata(name):
            if not runs or runs[-1][0] != (name, lem.number):
                runs.append(((name, lem.number), []))
            runs[-1][1].append(lem)
    for (name, number), lems in runs:
        lemmas = [(pieces_of(l.text), letters(l.follows).startswith(('ti', 'nti'))) for l in lems]
        cs = stream.candidates(number) if number else []
        placed, block = [None] * len(lems), []
        if cs:
            wanted = numbers(number)
            tries = []
            for first in cs:
                blk = _block(stream, first, wanted)
                got = _place(stream, blk, lemmas)
                own = sum(1 for g in got if g and g[2] == 'own')
                tries.append((own, first >= pointer, -abs(first - pointer), first, blk, got))
            own, _, _, first, block, placed = max(tries, key=lambda t: t[:3])
            pointer = first
            shifted = [i + CONTROL for i in block if i + CONTROL < len(stream.passages)]
            if control is not None and shifted:
                for real, chance in zip(placed, _place(stream, shifted, lemmas)):
                    if real:
                        state = real[2]
                        control[f'{state}: vinculadas'] += 1
                        if chance:
                            control[f'{state}: el control también la halla'] += 1
        for lem, (pieces, quoted), hit in zip(lems, lemmas, placed):
            extra = [pieces, quoted, lem.kind, block]
            row = [name, titles.get(name) or title, lem.ordinal, lem.number or '', lem.pages.get('M', ''), lem.text,
                   lem.follows]
            if not number:
                yield row + [''] * 7 + [STATES['no-number']] + extra
            elif not block:
                yield row + [''] * 7 + [STATES['no-passage']] + extra
            elif not pieces:
                yield row + [''] * 7 + [STATES['no-letters']] + extra
            elif hit is None:
                p = stream.passages[block[0]]
                yield row + [p.file, p.number, p.pages.get('M', ''), unit_at[block[0]], '', '', '',
                             STATES['absent']] + extra
            else:
                i, (a, b, count), state = hit
                p = stream.passages[i]
                toks = stream.words(i)[0]
                yield row + [p.file, p.number, p.pages.get('M', ''), unit_at[i],
                             f'{a + 1}' if a == b else f'{a + 1}-{b + 1}', ' '.join(toks[a:b + 1]),
                             count, STATES[state]] + extra


def _found(stream: Stream, unit_at: list, i: int, got: tuple) -> list:
    """The root columns of a placed lemma: file, passage, page, unit, words, as written, count."""
    a, b, count = got
    p = stream.passages[i]
    toks = stream.words(i)[0]
    return [p.file, p.number, p.pages.get('M', ''), unit_at[i],
            f'{a + 1}' if a == b else f'{a + 1}-{b + 1}', ' '.join(toks[a:b + 1]), count]


def classify(rows: list, streams: dict, units_of: dict, stem_of: dict) -> None:
    """The lemmata not in their paragraph nor in the neighbouring ones, in order: a bold span in a
    title or colophon; one already linked elsewhere in the same commentary (`repeated`, with that
    place); one that stands elsewhere in the same root book; in another book of the canon. What is
    none of these stays «no hallada». Changes `rows` in place."""
    linked = collections.defaultdict(dict)
    for r in rows:
        if r[14] in (STATES['own'], STATES['neighbour']):
            linked[r[0]].setdefault(fold(''.join(sum(r[15], []))), r[7:14])
    order = list(streams)
    for r in rows:
        if r[14] != STATES['absent']:
            continue
        pieces, quoted, kind, block = r[15], r[16], r[17], r[18]
        key = fold(''.join(sum(pieces, [])))
        if kind in HEADING_KINDS:
            r[14] = STATES['heading']
        elif key in linked[r[0]]:
            r[7:14], r[14] = list(linked[r[0]][key]), STATES['repeated']
        elif len(key) >= ELSEWHERE_FROM:
            own = stem_of[r[0]]
            got = streams[own].elsewhere(pieces, quoted, set(block))
            if got:
                r[7:14], r[14] = _found(streams[own], units_of[own], *got), STATES['elsewhere']
                continue
            for other in order:
                if other == own:
                    continue
                got = streams[other].elsewhere(pieces, quoted)
                if got:
                    r[7:14], r[14] = _found(streams[other], units_of[other], *got), STATES['other-book']
                    break


def run(write: bool = False, only: tuple = ()) -> dict:
    roots = {}
    for f in vri.files():
        roots.setdefault(stem(f.name), []).append(f.name)
    groups = collections.OrderedDict()
    for c in vri.commentary_files():
        if c in NOT_ON_THE_MULA or (only and stem(c) not in only):
            continue
        groups.setdefault(stem(c), []).append(c)
    where = units()
    streams, units_of, stem_of = {}, {}, {}
    for s, files in roots.items():                       # every book of the canon, also uncommented
        streams[s] = Stream(files)
        unit_at, last, previous = [], '', None
        for p in streams[s].passages:
            if p.file != previous:                     # a unit does not run into the next file
                last, previous = '', p.file
            last = where.get((p.file, p.number, p.pages.get('M')), last)
            unit_at.append(last)
        units_of[s] = unit_at
    counts = collections.Counter()
    control = collections.defaultdict(collections.Counter)
    rows = []
    last_title = ''
    for s, names in groups.items():
        if s not in roots:
            counts['comentarios sin texto raíz'] += 1
            continue
        # `s0514a1`…`a3` carry no book title: the VRI goes on with the Jātaka-aṭṭhakathā there
        title = vri.commentary_title(names[0]) or last_title
        last_title = title
        for n in names:
            stem_of[n] = s
        rows.extend(link(names, streams[s], units_of[s], title, control[title]))
    classify(rows, streams, units_of, stem_of)
    by_book = collections.defaultdict(collections.Counter)
    for r in rows:
        counts[r[14]] += 1
        by_book[r[1]][r[14]] += 1

    def rate(c):
        return {state: f"{c[f'{state}: el control también la halla']} de {c[f'{state}: vinculadas']}"
                       + (f" ({c[f'{state}: el control también la halla'] / c[f'{state}: vinculadas']:.1%})"
                          if c[f'{state}: vinculadas'] else '')
                for state in ('own', 'neighbour')}
    total = sum(control.values(), collections.Counter())
    out = {'lemas': len(rows), 'por estado': dict(counts.most_common()),
           'control negativo (el mismo procedimiento, el pasaje 7 más adelante)': {
               'total': rate(total), 'por libro': {b: rate(c) for b, c in control.items()}},
           'por libro': {b: dict(c.most_common()) for b, c in by_book.items()},
           'comentarios': sum(len(v) for v in groups.values()),
           'fuera': list(NOT_ON_THE_MULA)}
    if write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, 'w', encoding='utf-8', newline='') as fh:
            w = csv.writer(fh, delimiter='\t', lineterminator='\n')
            w.writerow(HEAD)
            w.writerows(r[:len(HEAD)] for r in rows)
        with open(SUMMARY, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
        out['escrito'] = OUT
    return out


def _run_as_main():
    print(json.dumps(run('--escribe' in sys.argv[1:]), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    _run_as_main()
