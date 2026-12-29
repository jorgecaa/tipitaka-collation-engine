# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The exact place of every reading and of every absence, in the finished XML (Jorge, 2026-12-28).

A reading already says its words on the edition's page (`at="AN I 116#66"`). An absence said
nothing: AN 3.19 has «adhigataṃ» four times, Eᵉ lacks the last one only, and a reader who looks
for the word on the page finds another. Two things are added to the `<rdg>`:

`gap="AN I 116#98^99"`, `gap-words="adhigantuṃ ^ vā"`
    on an absence: the two words of the edition between which the lemma would stand. Written only
    where the edition's page has those two words side by side; never a guess.
`line="19:1^2"`, `line="12:6"`, `line="12:6-13:1"`
    the line and the word on that line, for the editions whose text keeps its lines (Eᵉ, Sᵉ, Kᵉ).
    Cᵉ has none: `paragraph="2:15"`, the paragraph and the word in it. Mᵉ is cited by its segment.
    Counted on the page as a reader sees it, with the editor's instructions («(repeat from …)»).

Before that, each reading is written as its edition prints it (`raw_form`; the form the collation
compared stays in `compared`), and one whose words are not in the edition's pages is no longer
reliable. The last word is of `confirmed`: whatever was decided before, a reading that the edition's own
text does not have at its place is marked unreliable, and so the new style, cut after this, has none.

It reads the notes, the base and the editions' pages; the base, the lemmas and what is said of each
edition do not change (`_bare`). It runs last (`unknown.run`), and may be run over an XML already made."""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.word_place')

import bisect
import collections
import functools
import html
import json
import multiprocessing
import os
import re
import sys

from foureditions.alignment import collate as co, sequences
from foureditions.apparatus import raw_form

#: the readings in the form of their edition (`raw_form`). `False`: in the form compared, as before
AS_PRINTED = True
#: a reading is reliable only if the edition's own text has it, letter by letter, at its address; without an address,
#: on a page of the unit (`confirmed`). `False`: without this last check
CONFIRMED = True
SHEET_OF = {'Ee': 'pts', 'Ce': 'bjt', 'Se': 'se', 'Ke': 'ke', 'Ms': 'ms'}
_UNIT = re.compile(r'<note type="collation-unit"[^>]*? unit="([^"]*)"')
_NOTE = re.compile(r'<note type="collation" .*?</note>', re.S)
_APP = re.compile(r'<app lemma="([^"]*)" base-position="(\d+)"')
_AFTER = re.compile(r'<app after="[^"]*" base-position="(\d+)"')
_RDG = re.compile(r'<rdg [^>]*?/>')
_ATTR = re.compile(r'([\w-]+)=(?:"([^"]*)"|\'([^\']*)\')')
_OURS = re.compile(r' (?:gap|gap-words|line|paragraph)="[^"]*"')
_AT = re.compile(r'(.*?)#(\d+)(?:-(\d+)|\.\.(.*)#(\d+))?$')


@functools.lru_cache(maxsize=1 << 17)
def _letters(w: str) -> str:
    """The word without punctuation, digits or capitals; «ṁ» is how some sources write «ṃ»."""
    return ''.join(c for c in w.lower().replace('ṁ', 'ṃ') if c.isalpha())


@functools.lru_cache(maxsize=1 << 17)
def _compared(w: str) -> tuple:
    """The letters of each word the collation makes of a word of the sheet."""
    return tuple(x for x in map(_letters, co._for_collation(w).split()) if x)


@functools.lru_cache(maxsize=1)
def _rows() -> dict:
    """Unit → its row, for the ids that are of one row only."""
    ids = [u.get('id') for u in co._units()]
    twice = {x for x, n in collections.Counter(ids).items() if n > 1}
    return {x: i for i, x in enumerate(ids) if x not in twice}


# ------------------------------------------------------------------ the page as a reader sees it
def _shown_lines(sig: str, ref: str) -> list:
    """The lines (Cᵉ: the paragraphs) of the page `ref`; `[]` without them."""
    if sig == 'Ee':
        from foureditions.sources import pts
        book, n = ref.split('/', 1)[0].rsplit(' ', 1)
        p = pts.page(book, int(n), laid_out=True)
        return pts.clean(p.text, sin_llaves=True).split('\n') if p else []
    if sig == 'Se':
        from foureditions.sources import se
        vol, n = ref.rsplit(':', 1)
        p = se.page(int(vol), int(n))
        return [se.clean(x) for x in p.body_lines] if p else []
    if sig == 'Ke':
        from foureditions.sources import ke
        return list(ke.page_lines(ref))
    if sig == 'Ce':
        from foureditions.sources import bjt
        f, n = ref.rsplit(':', 1)
        p = bjt.page(f, int(n))
        return bjt.clean(p.crudo).split('\n') if p else []
    return []


@functools.lru_cache(maxsize=1024)
def _places(sig: str, ref: str, words: tuple) -> list:
    """For each of the sheet's `words`, `(line, word on the line)` of its first and of its last
    letter on the page shown, or None. The two are the same page; a word counts only with the very
    same letters, whole or broken at a line end."""
    try:
        lines = [x for x in _shown_lines(sig, ref) if x.strip()]
    except Exception:            # a page this module cannot read: no line, never a guess
        lines = []
    tokens, where = [], []
    for i, line in enumerate(lines, 1):
        k = 0
        for tok in line.split():
            t = _letters(tok)
            if t:
                k += 1
                tokens.append(t)
                where.append((i, k, tok))
    # the words whole first; what is left between two of them, by its letters
    mine = [_letters(w) for w in words]
    out = [None] * len(words)
    i0 = j0 = 0
    for i, j, n in sequences.blocks(mine, tokens):
        a, b = ''.join(mine[i0:i]), ''.join(tokens[j0:j])
        if a and a == b:
            at = [q for q in range(j0, j) for _ in tokens[q]]
            c = 0
            for q in range(i0, i):
                if mine[q]:
                    out[q] = (where[at[c]][:2], where[at[c + len(mine[q]) - 1]][:2])
                    c += len(mine[q])
        for q in range(n):
            if mine[i + q]:
                out[i + q] = (where[j + q][:2],) * 2
        i0, j0 = i + n, j + n
    return out


def _span(first: tuple, last: tuple) -> str:
    """`12:6`, `12:6-8`, `12:6-13:1`."""
    (a, b), (c, d) = first, last
    return f'{a}:{b}' if (a, b) == (c, d) else f'{a}:{b}-{d}' if a == c else f'{a}:{b}-{c}:{d}'


# ------------------------------------------------------------------ the edition's text in the unit
def _sheet(sig: str, ref: str) -> tuple:
    """The words of the page `ref`, numbered as every `at` and `raw` of the XML; `()` without it."""
    from foureditions.sources import raw_map
    try:
        got = raw_map.sheet(sig, ref)
    except Exception:            # a segment cited by its range (`sn43.35`): no page of its own to read
        got = None
    return tuple(got[0]) if got else ()


class _Edition:
    """An edition's words in a unit, by their addresses, against the base with its notes."""

    def __init__(self, sig: str, sheets: list):
        self.sig = sig
        self.sheets = {}
        for ref, text in sheets:
            if ref not in self.sheets:
                self.sheets[ref] = _sheet(sig, ref) or tuple(text.split())
        self.words, self.at, self.index, self.run, self.raw, self.told_runs = [], [], {}, None, None, {}
        for ref, words in self.sheets.items():
            for k, w in enumerate(words, 1):
                for x in _compared(w):
                    self.index.setdefault((ref, k), len(self.words))
                    self.words.append(x)
                    self.at.append((ref, k))

    def expected(self, base: list, claims: list) -> tuple:
        """The words the notes give the edition, `cut` (a base word → where it is among them) and
        the anchors `(word given, word of the edition)` of the readings with an address."""
        given, cut, anchors, last = [], [0] * (len(base) + 1), [], 0
        told_at = self.told_at = {}          # a claim → its words among those given
        for start, end, reading, at in sorted(claims, key=lambda c: (c[0], -c[1])):
            if start < last or end > len(base):
                continue
            for i in range(last, start):
                cut[i] = len(given)
                given.append(base[i])
            m = _AT.match(at or '')
            here = self.index.get((m.group(1), int(m.group(2)))) if m else None
            there = self.index.get((m.group(4) or m.group(1), int(m.group(5) or m.group(3) or m.group(2)))) if m else None
            words = [x for x in map(_letters, reading.split()) if x]
            if here is not None and there is not None and here <= there:
                # the address was proved when the note was made: the edition's words are those
                words = self.words[here:there + 1]
                anchors.append((len(given), here))
            told_at[start, end, reading] = len(given), len(given) + len(words)
            for i in range(start, end):
                cut[i] = len(given)
            given += words
            last = end
        for i in range(last, len(base)):
            cut[i] = len(given)
            given.append(base[i])
        cut[len(base)] = len(given)
        return given, cut, anchors

    def pair(self, base: list, claims: list) -> tuple:
        """`(cut, to, given)`: `to[i]`, the edition's word that is the given word `i`, or None. **Only
        the exact word counts** (Jorge, 2026-12-28: «no hacemos equivalencias aquí. solo vale la
        palabra EXACTA»): neither another spelling nor the same letters divided otherwise."""
        given, cut, anchors = self.expected(base, claims)
        # the longest run of anchors in the same order in both texts
        tails, back, prev = [], [], []
        for n, (_, b) in enumerate(anchors):
            k = bisect.bisect_left([anchors[t][1] for t in tails], b)
            prev.append(tails[k - 1] if k else None)
            tails[k:k + 1] = [n]
        n = tails[-1] if tails else None
        while n is not None:
            back.append(anchors[n])
            n = prev[n]
        to = [None] * len(given)
        stops = [(0, 0)] + back[::-1] + [(len(given), len(self.words))]
        for (a, b), (c, d) in zip(stops, stops[1:]):
            for i, j, n in sequences.blocks(given[a:c], self.words[b:d]):
                i, j = i + a, j + b
                for q in range(n):
                    to[i + q] = j + q
        return cut, to, given


NEAR = 12               # base words looked at on each side of an absence for one the page has
_ABBREVIATES = {'pe', 'pa', 'la', 'gha', 'peyyālo', 'peyyālaṃ'}


def _gap(ed: _Edition, cut: list, to: list, given: list, start: int, told) -> dict:
    """The attributes of an absence whose lemma starts at base word `start`; `{}` where the page
    does not have, side by side or with its «…pe…» alone between them, the nearest word known on
    each side, and another word of the passage beyond."""
    j = cut[start]
    # the nearest word known on each side: with nothing between the two on the page, the base's words
    # between them, the lemma among them, are not there
    i = next((i for i in range(j - 1, max(-1, j - 1 - NEAR), -1) if to[i] is not None), None)
    k = next((k for k in range(j, min(len(to), j + NEAR)) if to[k] is not None), None)
    if i is None and k is None or i is None and j > 0 or k is None and j < len(to):
        told['sin sitio: falta una vecina o las dos'] += 1
        return {}
    left = to[i] if i is not None else to[k] - 1
    right = to[k] if k is not None else left + 1
    between = range(left + 1, right)
    if right <= left or len(between) > 2 or any(ed.words[q] not in _ABBREVIATES for q in between):
        told['sin sitio: la página tiene otras palabras entre las dos vecinas' if right > left
             else 'sin sitio: las dos vecinas son la misma palabra o van al revés'] += 1
        return {}
    beyond = [i is not None and i > 0 and to[i - 1] == left - 1,
              k is not None and k + 1 < len(to) and to[k + 1] == right + 1]
    if not any(beyond):
        told['sin sitio: solo coincide una palabra a cada lado'] += 1
        return {}
    told['con sitio'] += 1
    return _written(ed, left, right, told)


def _mark(ed: _Edition, cut: list, to: list, given: list, start: int, told) -> dict:
    """The attributes of an abbreviation of the edition's own (`inserts …pe…`), after base word
    `start`: its mark, between the word before and the word after. Only where the page has the mark
    right after the word."""
    i = cut[start] - 1
    if i < 0 or to[i] is None:
        told['marca sin sitio: falta la palabra de delante'] += 1
        return {}
    left = right = to[i]
    while right + 1 < len(ed.words) and right - left < 3:
        right += 1
        if ed.words[right] not in _ABBREVIATES:
            break
    if right - left < 2 and not _skips_a_mark(ed, left, right):
        told['marca sin sitio: la página no la tiene tras esa palabra'] += 1
        return {}
    told['marca con sitio'] += 1
    return _written(ed, left, right, told)


def _skips_a_mark(ed: _Edition, left: int, right: int) -> bool:
    """Is there, between two words of the edition in a row, a mark `_for_collation` leaves out?"""
    (r1, o1), (r2, o2) = ed.at[left], ed.at[right]
    between = ed.sheets[r1][o1:o2 - 1] if r1 == r2 else ed.sheets[r1][o1:] + ed.sheets[r2][:o2 - 1]
    return any(_letters(w) in _ABBREVIATES for w in between[:3])


def _printed(ed: _Edition, at: tuple) -> str:
    """The word at that address as the edition's text has it (`raw`), or as its sheet has it."""
    from foureditions.sources import raw_map
    try:
        raw = raw_map.raw_span(ed.sig, at, at)
    except Exception:        # a segment cited by its range (`sn43.35`): no page of its own to read
        raw = None
    return raw or ed.sheets[at[0]][at[1] - 1]


def _written(ed: _Edition, left: int, right: int, told) -> dict:
    """`gap`, `gap-words` and the line, between the words `left` and `right` of the edition."""
    if left < 0 or right >= len(ed.at):
        told['al borde de las páginas leídas'] += 1
        return {}
    a, b = ed.at[left], ed.at[right]
    out = {'gap': f'{a[0]}#{a[1]}^{b[1]}' if a[0] == b[0] else f'{a[0]}#{a[1]}^{b[0]}#{b[1]}',
           'gap-words': f'{_printed(ed, a)} ^ {_printed(ed, b)}'}
    if ed.sig != 'Ms':
        p = _places(ed.sig, a[0], ed.sheets[a[0]])[a[1] - 1]
        q = _places(ed.sig, b[0], ed.sheets[b[0]])[b[1] - 1]
        if p and q:
            (l1, w1), (l2, w2) = p[1], q[0]
            out['paragraph' if ed.sig == 'Ce' else 'line'] = \
                f'{l1}:{w1}^{w2}' if a[0] == b[0] and l1 == l2 else f'{l1}:{w1}^{l2}:{w2}'
            told['con línea'] += 1
    return out


def _line(ed: _Edition, at: str, told) -> dict:
    """The line of a reading with an address."""
    m = _AT.match(at)
    if not m or ed.sig == 'Ms':
        return {}
    r1, o1 = m.group(1), int(m.group(2))
    r2, o2 = m.group(4) or r1, int(m.group(5) or m.group(3) or o1)
    for ref in (r1, r2):
        if ref not in ed.sheets:
            ed.sheets[ref] = _sheet(ed.sig, ref)
    if not ed.sheets[r1] or not ed.sheets[r2] or o1 > len(ed.sheets[r1]) or o2 > len(ed.sheets[r2]):
        told['lectura sin línea: su página no se puede leer'] += 1
        return {}
    p, q = _places(ed.sig, r1, ed.sheets[r1])[o1 - 1], _places(ed.sig, r2, ed.sheets[r2])[o2 - 1]
    if not p or not q:
        told['lectura sin línea: la palabra no se halla en la página'] += 1
        return {}
    told['lectura con línea'] += 1
    return {'paragraph' if ed.sig == 'Ce' else 'line': _span(p[0], q[1])}


def _claims(notes: list) -> dict:
    """edition → `[(first base word, end, reading, at)]`, of the notes' `<rdg>`."""
    out = collections.defaultdict(list)
    for note in notes:
        app = _APP.search(note)
        if not app:
            continue
        lemma, end = html.unescape(app.group(1)).split(), int(app.group(2))
        for r in _RDG.findall(note):
            a = {k: html.unescape(x or y) for k, x, y in _ATTR.findall(r)}
            start, stop = _extent(lemma, end, a.get('for'))
            out[a['wit']].append((start, stop, a.get('compared') or a.get('reading') or '', a.get('at')))
    return out


def _extent(lemma: list, end: int, wide) -> tuple:
    """The base words a reading answers to: the lemma's, or those of `for`, which holds it."""
    start, wide = end - len(lemma), (wide or '').split()
    for k in range(len(wide) - len(lemma) + 1) if lemma else ():
        if wide[k:k + len(lemma)] == lemma:
            return max(0, start - k), end + len(wide) - len(lemma) - k
    return start, end


def _with(rdg: str, new: dict) -> str:
    return rdg[:-2] + ''.join(f' {k}="{html.escape(v, quote=True)}"' for k, v in new.items()) + '/>' if new else rdg


# ------------------------------------------------------------------ the reading as it is printed
def _raw(ed: _Edition, i: int, j: int) -> str:
    """The edition's text from its word `i` to its word `j`, as `raw`, sheet by sheet, with the marks it
    prints between them (`. pe .`); '' where the first or the last has no form of its own."""
    from foureditions.sources import raw_map
    out, k = [], i
    try:
        while k <= j:
            ref, n = ed.at[k]
            m = k
            while m < j and ed.at[m + 1][0] == ref:
                m += 1
            words, tokens, token_of = raw_map.sheet(ed.sig, ref)
            a, b = (n - 1 if k == i else 0), (ed.at[m][1] if m == j else len(words))
            its = [t for t in token_of[a:b] if t is not None]
            if not its or k == i and token_of[a] is None or m == j and token_of[b - 1] is None \
                    or a and token_of[a - 1] in its or b < len(words) and token_of[b] in its:
                return ''
            out += tokens[min(its) if k == i else 0:max(its) + 1 if m == j else len(tokens)]
            k = m + 1
    except Exception:
        return ''
    return ' '.join(out)


def _form(ed: _Edition, i: int, j: int, alike) -> str:
    """The form of the edition's words `i` to `j`: from its raw text, or word by word where that has something else
    in between that the sheet leaves out (a number, a declaration in brackets)."""
    words = ' '.join(ed.words[i:j + 1])
    form = raw_form.printed(_raw(ed, i, j), ed.sig)
    return form if form and alike(form) == alike(words) else raw_form.printed(words, ed.sig)


def _addressed(ed: _Edition, at: str):
    """The words `(first, last)` of an address, or None."""
    m = _AT.match(at or '')
    if not m:
        return None
    first = ed.index.get((m.group(1), int(m.group(2))))
    last = ed.index.get((m.group(4) or m.group(1), int(m.group(5) or m.group(3) or m.group(2))))
    return (first, last) if first is not None and last is not None and first <= last else None


def _at(first: tuple, last: tuple) -> str:
    return f'{first[0]}#{first[1]}..{last[0]}#{last[1]}' if first[0] != last[0] else \
        f'{first[0]}#{first[1]}' if first == last else f'{first[0]}#{first[1]}-{last[1]}'


def _found(ed: _Edition, claim: tuple, paired: tuple, alike):
    """`(first, last)`, the edition's words of a reading without an address: those between its two
    neighbours, if they are `alike`; else None."""
    cut, to, given = paired
    where = ed.told_at.get(claim[:3])
    if not where:
        return None
    a, b = where
    left = to[a - 1] if a else None
    right = to[b] if b < len(to) else None
    if left is None or right is None or not left < right - 1:
        return None
    first, last = left + 1, right - 1
    while first < last and ed.words[first] in _ABBREVIATES:
        first += 1
    while last > first and ed.words[last] in _ABBREVIATES:
        last -= 1
    said = [w for w in ed.words[first:last + 1] if w not in _ABBREVIATES]
    return (first, last) if alike(''.join(said)) == alike(claim[2]) else None


def _anywhere(ed: _Edition, reading: str, alike) -> list:
    """`[(first, last)]`, every place of the unit's pages whose words are `alike` to the reading, from
    the start of a word to the end of one, the edition's marks aside."""
    starts, ends, text = _run(ed, alike)
    want, out = ''.join(map(alike, reading.split())), []
    i = text.find(want) if want else -1
    while i >= 0:
        if i in starts and i + len(want) in ends:
            out.append((starts[i], ends[i + len(want)]))
        i = text.find(want, i + 1)
    return out


def _run(ed: _Edition, alike) -> tuple:
    """`(where each word starts, where it ends, the letters)` of the unit's pages in one run, once."""
    if ed.run is None:
        ed.run = {}
    if alike not in ed.run:
        starts, ends, text, n = {}, {}, [], 0
        for k, w in enumerate(ed.words):
            if w in _ABBREVIATES:
                continue
            w = alike(w)
            starts[n] = k
            text.append(w)
            n += len(w)
            ends[n] = k
        ed.run[alike] = starts, ends, ''.join(text)
    return ed.run[alike]


def _as_printed(rdg: str, a: dict, claim: tuple, ed: _Edition, paired, lemma: str, told, shown: str = '') -> tuple:
    """`(rdg, form, out)`: the `<rdg>` with the reading as printed, that form, and whether the
    reading is not in the edition and no longer reliable. `shown`: what the note shows of it."""
    said, sig, full = a.get('compared') or a['reading'], ed.sig, a.get('full')
    raw, form, spot, how, new = a.get('raw') or '', '', None, '', {}
    here = _addressed(ed, a.get('at'))
    if here:
        whole = _raw(ed, *here)
        if whole and whole != raw and raw_form.nasals_aside(raw_form.printed(whole, sig)) == raw_form.nasals_aside(said):
            raw = new['raw'] = whole
        raw = raw or ' '.join(ed.words[here[0]:here[1] + 1])
    for alike in (raw_form.letters, raw_form.nasals_aside):
        if raw:
            form, how = raw_form.printed(raw, sig), 'forma: la de su dirección'
            if alike(form) == alike(said):
                break
            form = _start_of(form, said, alike) if full else ''
            if form:
                break
        if not ed.words:
            form = ''
            continue
        spot = _found(ed, claim, paired(), alike)
        how = 'forma: hallada en su sitio' if spot else 'forma: la única con que está en sus páginas'
        spots = [spot] if spot else _anywhere(ed, said, alike)
        forms = {_form(ed, i, j, alike) for i, j in spots}
        forms = {f for f in forms if alike(f) == alike(said)}
        if forms:
            if len(forms) > 1:
                how = 'forma: está en sus páginas de varias maneras'
            part = shown.strip('-')          # the note shows the form of the page it cites
            form = min(forms, key=lambda f: (not (part and part in raw_form.plain(f)), f != said, -len(f.split()), f))
            if here:                          # the address told only a part of the reading
                around = [x for x in spots if x[0] <= here[0] and here[1] <= x[1]]
                spot = around[0] if len(around) == 1 else None
            break
    if not form and full and ed.words:                     # a passage told in full is shown cut: its last word, whole
        form = _whole_words(ed, said)
        how = 'forma: pasaje entero, con su última palabra completa'
    if not form and ed.words and _in_the_raw_text(ed, said):
        form, how = said, 'forma: en el texto crudo de sus páginas'
    if not form:
        if not ed.words:
            told['forma: sin páginas que leer'] += 1
            return rdg, None, False
        want = ''.join(map(raw_form.nasals_aside, said.split()))
        why = 'es parte de una palabra de la edición' if want in _run(ed, raw_form.nasals_aside)[2] \
            else 'no está en las páginas de la edición'
        told[f'fuera: {why}'] += 1
        if 'unreliable' not in a:
            told[f'fuera, era fiable: {why}'] += 1
        return rdg, None, True
    told[how] += 1
    if alike is raw_form.nasals_aside:
        told['forma: solo la nasal era otra'] += 1
        if raw_form.plain(form) == lemma and not full:
            told['fuera: la edición imprime lo mismo que la VRI'] += 1
            return rdg, None, True
    if spot and (not here or how != 'forma: la de su dirección'):
        i, j = spot
        if here:
            told['direcciones completadas'] += 1
        new.update({'at': _at(ed.at[i], ed.at[j]),
                    'at-check': 'literal' if ed.words[i:j + 1] == [_letters(w) for w in said.split()] else 'division'})
        raw = _raw(ed, i, j)
        if raw:
            new['raw'] = raw
    if raw_form.plain(form) != a['reading']:
        rdg = _without(rdg, 'reading', raw_form.plain(form))
        if not a.get('compared'):
            new['compared'] = said
        told['lecturas que cambian de forma'] += 1
    for name in [n for n in new if n in a]:
        rdg = _without(rdg, name, new.pop(name))
    return _with(rdg, new), form, False


def _whole_words(ed: _Edition, said: str) -> str:
    """The words of the edition that begin as `said`, up to the end of the last; '' without them."""
    starts, ends, text = _run(ed, raw_form.letters)
    want = ''.join(map(raw_form.letters, said.split()))
    i = text.find(want) if want else -1
    while i >= 0:
        if i in starts:
            last = ends[min(e for e in ends if e >= i + len(want))]
            return raw_form.printed(_raw(ed, starts[i], last) or ' '.join(ed.words[starts[i]:last + 1]), ed.sig)
        i = text.find(want, i + 1)
    return ''


def _in_the_raw_text(ed: _Edition, said: str) -> bool:
    """Whether the pages print these very words, one after another: the sheet leaves some out (`cha`, the
    count of the Paṭṭhāna after `hetupaccayā:`)."""
    from foureditions.sources import raw_map
    if ed.raw is None:
        ed.raw = []
        for ref in dict.fromkeys(r for r, _ in ed.at):
            try:
                got = raw_map.sheet(ed.sig, ref)
            except Exception:
                got = None
            ed.raw.append(' ' + raw_form.printed(' '.join(got[1]), ed.sig) + ' ' if got else '')
    return any(f' {said.strip()} ' in x for x in ed.raw)


BESIDE = 4             # words of the edition's text looked at on each side of an address


def _runs(ed: _Edition, ref: str) -> tuple:
    """`(the runs of letters of the page's text, the first of each printed word, the printed word of each word of
    the sheet)`; the sheet's own words where there is no other text."""
    if ref not in ed.told_runs:
        from foureditions.sources import raw_map
        try:
            got = raw_map.sheet(ed.sig, ref)
        except Exception:        # a segment cited by its range: no page of its own to read
            got = None
        words = ed.sheets.get(ref) or ()
        tokens, token_of = (got[1], got[2]) if got else (words, range(len(words)))
        out, first, inside = [], [], _bracketed(tokens)
        if ed.sig == 'Ce' and got:           # who speaks, in the Kathāvatthu (`Sa.`, `Pa. Pu:`): not of the text
            text = {t for t in token_of if t is not None}
            inside.update((k, False) for k, t in enumerate(tokens)
                          if k not in text and k not in inside and re.search(r'[.:]$', t) and len(t) < 9)
        for k, t in enumerate(tokens):
            first.append(len(out))
            if inside.get(k) is None and k in inside:                   # the PTS's page: never of the text
                continue
            cut = re.search(r'[(\[]', t).start() if k in inside and inside[k] else 0       # `dukkhā(PTS. M I, 186)`
            out += [(w, mark, False) for w, mark in raw_form.runs(t[:cut], ed.sig)]
            out += [(w, mark, k in inside) for w, mark in raw_form.runs(t[cut:], ed.sig)]
        ed.told_runs[ref] = out, first + [len(out)], token_of
    return ed.told_runs[ref]


BRACKETS = 12           # words in brackets at most: a reference, a speaker; more is text


def _bracketed(tokens: list) -> dict:
    """The printed words between brackets, what stands between two words of the text (`[devatā:]`, `(mudu)`): True for
    the one that opens them, else False; None in a reference to the PTS (`(PTS. Pat (Dkp), 7)`)."""
    out, start, depth = {}, None, 0
    for k, t in enumerate(tokens):
        if start is not None and k - start >= BRACKETS:
            start, depth = None, 0
        opened = t.count('(') + t.count('[')
        if opened and start is None:
            start = k
        depth = max(0, depth + opened - t.count(')') - t.count(']')) if start is not None else 0
        if start is not None and not depth:
            pts = tokens[start].lower().lstrip('([').startswith('pts')
            out.update((q, None if pts else q == start) for q in range(start, k + 1))
            start = None
    return out


def _has(runs: list, form: str) -> bool:
    """Whether `runs` have the letters of `form` one after another, from the start of a run to the end of one: with
    the marks in both, or without them in both; with what stands in brackets, or without it."""
    for marks, brackets in ((True, True), (False, True), (True, False), (False, False)):
        mine = [w for t in form.split() for w, mark in raw_form.runs(t, '') if marks or not mark]
        want = ''.join(mine)
        text, starts, ends, n = [], set(), set(), 0
        for w, mark, inside in runs:
            if (marks or not mark) and (brackets or not inside):
                starts.add(n)
                text.append(w)
                n += len(w)
                ends.add(n)
        text = ''.join(text)
        i = text.find(want) if want else -1
        while i >= 0:
            if i in starts and i + len(want) in ends:
                return True
            i = text.find(want, i + 1)
    return False


def confirmed(ed: _Edition, form: str, at: str) -> str:
    """Where the edition's own text has the reading, letter by letter: `place`, at its address; `page`, elsewhere on
    the pages of its address; `unit`, without an address, on a page of the unit; '' nowhere. It reads the text as
    the source has it, and not the words the collation made of it."""
    m, here = _AT.match(at or ''), _addressed(ed, at)
    if here:
        first_, last_ = ed.at[here[0]], ed.at[here[1]]
        refs = list(dict.fromkeys(r for r, _ in ed.at[here[0]:here[1] + 1]))
    elif m:                                  # the pages of the unit are not at hand: those of the address
        first_, last_ = (m.group(1), int(m.group(2))), (m.group(4) or m.group(1), int(m.group(5) or m.group(3) or m.group(2)))
        refs = list(dict.fromkeys((first_[0], last_[0])))
    else:
        refs = list(dict.fromkeys(r for r, _ in ed.at))
    pages = [_runs(ed, r) for r in refs]
    here = bool(m and all(p[0] for p in pages) and first_[1] <= len(pages[0][2]) and last_[1] <= len(pages[-1][2]))
    if here:
        near = []
        for n, (runs, first, token_of) in enumerate(pages):
            a, b = 0, len(first) - 1
            if n == 0:
                t = token_of[first_[1] - 1]
                a = max(0, t - BESIDE) if t is not None else 0
            if n == len(pages) - 1:
                t = token_of[last_[1] - 1]
                b = min(b, t + 1 + BESIDE) if t is not None else b
            near += runs[first[a]:first[b]]
        if _has(near, form):
            return 'place'
    return ('page' if here else 'unit') if _has([x for runs, _, _ in pages for x in runs], form) else ''


def _without(rdg: str, name: str, value: str) -> str:
    """`rdg` with the attribute `name` changed to `value`."""
    return re.sub(rf' {name}=("[^"]*"|\'[^\']*\')', lambda m: f' {name}="{html.escape(value, quote=True)}"', rdg, count=1)


def _start_of(form: str, said: str, alike) -> str:
    """The start of `form` with the letters of `said`: a passage told in full is shown cut."""
    want = alike(said)
    if not alike(form).startswith(want):
        return ''
    words = form.split(' ')
    for k in range(1, len(words) + 1):
        if alike(words[k - 1]) and alike(' '.join(words[:k])) == want:
            return ' '.join(words[:k])
    return ''


def _note_as_printed(note: str, editions: dict, paired_of, told: dict) -> str:
    """A note with its readings as printed, in the `<rdg>` and in the visible text."""
    from foureditions.apparatus import unknown
    app = _APP.search(note)
    forms, out = {}, set()
    i, j = note.index('>') + 1, note.index('<app')
    cited = html.unescape(note[i:j]).split(unknown.VISIBLE_MARK)[0].rstrip()
    shown = raw_form.shown(cited)

    def rdg(m):
        a = {k: html.unescape(x or y) for k, x, y in _ATTR.findall(m.group(0))}
        s = a.get('wit')
        ed = editions.get(s)
        if ed is None or not a.get('reading'):
            return m.group(0)
        lemma, end = (html.unescape(app.group(1)).split(), int(app.group(2))) if app else ([], 0)
        claim = (*_extent(lemma, end, a.get('for')), a.get('compared') or a['reading'])
        new, form, gone = _as_printed(m.group(0), a, claim, ed, lambda: paired_of(s), a.get('for') or ' '.join(lemma),
                                      told.setdefault(s, collections.Counter()),
                                      '' if 'unreliable' in a or 'set-aside' in a else shown.get(s, ''))
        cited_ = 'unreliable' not in a and 'set-aside' not in a
        if CONFIRMED and cited_ and not gone:
            b = {k: html.unescape(x or y) for k, x, y in _ATTR.findall(new)}
            where = confirmed(ed, b['reading'], b.get('at')) if ed.words or b.get('at') else ''
            told[s]['confirmada: ' + (where or 'no')] += 1
            gone = where not in ('place', 'unit')
        if form and cited_:
            forms.setdefault(s, []).append(form)
        if gone and cited_:
            out.add(s)
            told[s]['fuera: era fiable'] += 1
            new = _with(new, {'unreliable': 'true'})
        return new
    changed = _RDG.sub(rdg, note)
    new = raw_form.rewrite(cited, forms, out, told.setdefault('texto visible', collections.Counter()))
    if changed == note and new == cited:
        return note
    i, j = changed.index('>') + 1, changed.index('<app')
    opening, rest, cited = changed[:i], changed[j:], new
    if out:
        for name in ('agree3', 'agree2'):
            opening = re.sub(rf'( {name}=")([^"]*)"', lambda m: m.group(1) + ' '.join(
                w for w in m.group(2).split() if w not in out) + '"', opening)
    body = html.escape(cited, quote=False) + rest
    unreliable = ''.join(r for r in _RDG.findall(rest) if unknown.UNRELIABLE_RDG.fullmatch(r))
    return opening + (unknown.with_visible(body, unreliable) if unreliable else body)


def place_unit(unit: str, text: str, told: dict) -> str:
    """`text`, the XML of a unit, with its readings as printed and the places of its readings and
    absences. `told`: edition → `Counter`."""
    text = _RDG.sub(lambda m: _OURS.sub('', m.group(0)), text)
    if '<rdg ' not in text:
        return text
    units, sheets = co._units(), {}
    row = _rows().get(unit)
    got = co.texts(units, co.locate(units, unit) if row is None else row, {}, sheets=sheets)
    base = [_letters(w) for w in co._for_collation(got.get('vri') or '').split()]
    claims = _claims(_NOTE.findall(text))
    editions, unread, paired = {}, {}, {}
    for s in SHEET_OF:
        if f'wit="{s}"' not in text:
            continue
        claims.setdefault(s, [])
        pages = co._address_sheets(sheets, SHEET_OF.get(s, ''))
        if pages:
            editions[s] = _Edition(s, pages)
        else:                                 # no page to read; the note keeps its raw text
            unread[s] = _Edition(s, [])

    def paired_of(s):
        if s not in paired:
            paired[s] = editions[s].pair(base, claims[s])
        return paired[s]
    if AS_PRINTED:
        text = _NOTE.sub(lambda m: _note_as_printed(m.group(0), {**unread, **editions}, paired_of, told), text)
        claims = _claims(_NOTE.findall(text))
        for s in editions:
            claims.setdefault(s, [])
        paired.clear()

    def put(note):
        app = _APP.search(note.group(0))
        after = None if app else _AFTER.search(note.group(0))

        def rdg(m):
            a = {k: html.unescape(x or y) for k, x, y in _ATTR.findall(m.group(0))}
            s, new = a.get('wit'), {}
            ed = editions.get(s)
            if ed is None:
                return m.group(0)
            count = told.setdefault(s, collections.Counter())
            if a.get('at'):
                new = _line(ed, a['at'], count)
            elif a.get('silence') and (app or after):
                paired_of(s)
                if after:
                    if int(after.group(1)) < len(paired[s][0]):
                        new = _mark(ed, *paired[s], int(after.group(1)), count)
                    return _with(m.group(0), new)
                lemma = html.unescape(app.group(1)).split()
                start, _ = _extent(lemma, int(app.group(2)), a.get('for'))
                if start < len(paired[s][0]):
                    new = _gap(ed, *paired[s], start, count)
            return _with(m.group(0), new)
        return _RDG.sub(rdg, note.group(0))
    return _NOTE.sub(put, text)


def place(raw: str, told: dict) -> str:
    """A file's XML with the places. A unit that fails stays as it was, and is counted."""
    starts = [m.start() for m in _UNIT.finditer(raw)] + [len(raw)]
    out = [raw[:starts[0]]]
    for a, b in zip(starts, starts[1:]):
        unit = html.unescape(_UNIT.match(raw, a).group(1))
        try:
            out.append(place_unit(unit, raw[a:b], told))
        except Exception as e:
            told.setdefault('errores', collections.Counter())[f'{unit}: {type(e).__name__}: {e}'[:160]] += 1
            out.append(raw[a:b])
    return ''.join(out)


def _bare(text: str) -> str:
    """The XML without what this module writes: in each note, only its number, its lemma and, of each
    reading, its edition and the form compared."""
    def note(m):
        said = []
        for r in _RDG.findall(m.group(0)):
            a = {k: html.unescape(x or y) for k, x, y in _ATTR.findall(r)}
            said.append((a.get('wit'), a.get('silence'), a.get('compared') or a.get('reading')))
        app = re.search(r'<app\b[^>]*>', m.group(0))
        return repr((re.search(r' n="(\d+)"', m.group(0)).group(1), app and app.group(0), said))
    return _NOTE.sub(note, text)


def _file(path: str) -> dict:
    """One file, written back only if nothing but the places changed."""
    with open(path, encoding='utf-16', newline='') as fh:
        old = fh.read()
    told = {}
    new = place(old, told)
    if _bare(new) != _bare(old):
        raise RuntimeError(f'{path}: marking the places changed something else')
    if new != old:
        with open(path + '.place.tmp', 'w', encoding='utf-16', newline='') as fh:
            fh.write(new)
        os.replace(path + '.place.tmp', path)
    return told


def prepare() -> None:
    """What every process needs, read once before they part: the table of units and that of the Mahāsaṅgīti."""
    from foureditions.sources import ms_books
    _rows()
    ms_books.table()


def run(folder: str = None) -> dict:
    """The places over every file of `folder` (the normal XML; the new style is cut from it)."""
    from foureditions.apparatus import unknown, xml_notes
    from foureditions.config import runtime
    folder = folder or xml_notes.XML
    paths = sorted((os.path.join(folder, n) for n in unknown._files(folder)), key=os.path.getsize, reverse=True)
    out = {}
    prepare()
    with multiprocessing.get_context('fork').Pool(runtime.workers(), maxtasksperchild=4) as pool:
        for told in pool.imap_unordered(_file, paths, chunksize=1):
            for k, c in told.items():
                out.setdefault(k, collections.Counter()).update(c)
    return {k: dict(sorted(c.items())) for k, c in sorted(out.items())}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or not os.path.isdir(argv[0]):
        print('python3 -m foureditions.apparatus.word_place FOLDER    # rewrites its XML files')
        return 2
    print(json.dumps(run(argv[0]), ensure_ascii=False, indent=1))
    return 0


def _run_as_main():
    sys.exit(main())


if __name__ == '__main__':
    _run_as_main()
