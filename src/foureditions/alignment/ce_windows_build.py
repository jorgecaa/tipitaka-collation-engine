# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Makes `data/units/ce-ventanas.json` (`ce_windows`; docs/PLAN-ventanas-ce.md).

The general rule finds a unit's window from its page in the table and from what the window shares with
the unit's own text; where two neighbours say the same, it has nothing to choose by. Here the order of
the whole book decides. For each book:

1. **The two rows of words.** Be, from its files, with where each unit starts and stops; Cᵉ, from all
   the sheets of the book, each word with its place, its paragraph and whether it is a title, a colophon
   or text (`layout_kinds.kinds`).
2. **The alignment** of one row with the other (`accelerators.books_fast`): the words alike are paired,
   the rare ones worth more than the common ones, and a title of Cᵉ with the unit that bears its name.
3. **The borders.** Between two units, the border falls after the last word of Cᵉ paired with the first
   one and before the first word paired with the second (`_border`). What Cᵉ has in between and Be has
   not goes by what it is: a colophon or an uddāna closes, a title opens (or closes, in the books that
   print it at the end), a section's title goes with the unit before only if the base has it there by the
   same name, and otherwise with none (`_own_titles`).
4. **The decisions by hand**: `editorial/cotejo/ce-ventanas-excepciones.json`, applied last, each with
   its reason. They survive a new generation.

Left out: the units in quarantine, and the works collated on their own path (`own_path`).

    python -m foureditions.alignment.ce_windows_build --write     # about 4 minutes
    python -m foureditions.alignment.ce_windows_build --check     # is the file what the sources give today?
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.ce_windows_build')

import argparse
import bisect
import collections
import difflib
import functools
import hashlib
import json
import math
import multiprocessing
import os
import re
import sys

import numpy as np

from foureditions.alignment import ce_windows, collate as co, own_path, pali_norm as pn
from foureditions.alignment.bounds import _run_form
from foureditions.config.runtime import project_path

DECISIONS = project_path('editorial', 'cotejo', 'ce-ventanas-excepciones.json')
WITHOUT_CE = ('Mil',)                    # books Cᵉ does not have
#: books whose closing titles `layout_kinds` tells apart as colophons: what is left as a title opens
TITLES_OPEN = ('Ja',)
#: a stretch of the alignment is solved whole up to this many cells (one byte each)
MOST_CELLS = 1.2e9
#: fixed points: stretches of at least LONG words, once in each book, one every EVERY words
LONG, EVERY = 20, 5000
ALIKE = .62                              # letters in common for two words to be a pair
GAP_OPEN, GAP_NEXT, UNLIKE = -1.2, -.004, -.6
NAMED = .7                               # a title bears a unit's name from this likeness on…
CLEARLY = .12                            # …when no neighbour's is nearly as like

# ─────────────────────────────────────────────── what a word or a title is, on `_run_form`
SECTION = re.compile(r'(vago|vaga|samyuta|nipato|panasako|panasaka|panasa|kando|kanda|bhanavaro|bhanavara|peyalo'
                     r'|khandhako|khandhaka|nikayo|bhago|pali|pannasa|vibhango|gananam?|sambudhasa|pitake|pitaka)$')
UDDANA = re.compile(r'^(tas?udana|udana|vagudana|tatrudana|tatudana|tesudana|tesamudana)')
VOLUME = re.compile(r'pitake$')          # «suttantapiṭake … dutiyo bhāgo»: a volume's front page
PLACE = re.compile(r'nidana$')           # «sāvatthinidānaṃ»
FINISHED = re.compile(r'(nithita|nithito|samata|samato)$')
THESE = ('ime', 'imehi', 'ima', 'imani', 'imesa')
ORDINAL = re.compile(r'^(pathama|dutiya|tatiya|catutha|pancama|chatha|satama|athama|navama|.*dasama|visatima'
                     r'|.*visatima|.*timsatima|.*satima)$')
_GENERIC = re.compile(r'(sutaniddeso|sutamhi|sutani|suta|therogatha|theragatha|therigatha|vimanavathu|vimana'
                      r'|petavathuvanana|petavathu|petivathu|vathu|sikhapada|budhavamso|jataka|therapadana'
                      r'|theriapadana|apadana|cariya|kathavanana|katha|niddeso|pucha|manavapucha)$')
_HOW_MANY = re.compile(r'(?<=suta)(dasaka|dvadasaka|panarasaka|navaka|athaka|chaka)$')
_HEADINGS = ('centre', 'subhead', 'title', 'chapter', 'nikaya', 'book')


@functools.lru_cache(1 << 16)
def name_of(title: str) -> str:
    """What names the unit in its title: «paṭhamasamādhisuttaṃ» → `samadhi`."""
    whole = _HOW_MANY.sub('', _run_form(''.join(re.findall(r'[^\W\d]+', title or ''))))
    name = _GENERIC.sub('', whole).replace('mulaka', '')
    if name.startswith('pathama') and len(name) > 10:
        name = name[7:]
    return name if len(name) >= 2 else whole


@functools.lru_cache(1 << 18)
def likeness(a: str, b: str) -> float:
    a, b = name_of(a), name_of(b)
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0


# ─────────────────────────────────────────────── 1. the two rows of words
class Rows:
    """A book in the two editions. `v`, `vkind`: the words of Be and the kind of their paragraph;
    `start`, `stop`: {unit index: its place in `v`}. `c`, `at`, `ckind`, `entry`: the words of Cᵉ,
    `(sheet, order)`, 'title' | 'colophon' | 'body', and the number of their paragraph in the book."""

    def __init__(self, book: str, units: list, index: list):
        self.book, self.units, self.index = book, units, index
        self.v, self.vkind, self.start, self.stop, self.lost = [], [], {}, {}, []
        self.c, self.at, self.ckind, self.entry, self.files = [], [], [], [], []
        self.opens = True
        self._be()
        self._ce()

    def title(self, i) -> str:
        return (self.units[i].get('title') or '') if i is not None else ''

    def _be(self) -> None:
        from foureditions.sources import vri
        read = {}
        for i in self.index:
            f = (self.units[i].get('cst') or {}).get('file')
            if not f or f in read:
                continue
            paragraphs, places = list(vri.paragraphs(f)), []
            for p in paragraphs:
                row = []
                for j, text in enumerate(p.blocks or ()):
                    row.append(len(self.v))
                    ws = co._for_collation(pn.normalize(text, 'vri')).split()
                    self.v += [str(w) for w in ws]
                    self.vkind += [p.kinds[j] if j < len(p.kinds or ()) else ''] * len(ws)
                places.append(row + [len(self.v)])
            read[f] = paragraphs, {id(p): k for k, p in enumerate(paragraphs)}, places
        for i in self.index:
            span = co._vri_span(self.units, i)
            if not span:
                self.lost.append(i)
                continue
            cst = self.units[i]['cst']
            paragraphs, order, places = read[cst['file']]
            near = next((order[id(x)] for x in span if id(x) in order), None)
            if near is None:
                near = order.get(id(vri.paragraph(cst['file'], cst['paragraph'], page=co._hint(cst), rango=True)), 0)
            a = _blocks_of(paragraphs, order, span[0], near)
            z = _blocks_of(paragraphs, order, span[-1],
                           order.get(id(span[-2]), near) + 1 if len(span) > 1 else near)
            if a is None or z is None:
                self.lost.append(i)
                continue
            self.start[i], self.stop[i] = places[a[0]][a[1]], places[z[0]][z[2]]

    def _ce(self) -> None:
        from foureditions.sources import bjt, layout_kinds
        named = list(dict.fromkeys(p[0] for i in self.index if (p := co._bjt_page(self.units[i]))))
        for f in named:                  # in the table's order; after each file, those no unit names
            self.files.append(f)
            for g in bjt.following(f):
                if g in named or g in self.files:
                    break
                self.files.append(g)
        n = -1
        for f in self.files:
            for page in bjt.pages(f):
                ref, before = f'{f}:{page.page_no}', None
                ws, kinds = ce_windows.words(ref), layout_kinds.kinds('Ce', ref)
                entries = [j for j, (_, _, w) in enumerate(layout_kinds.bjt_entries(f, page.page_no, True) or [])
                           for _ in w]
                if not len(ws) == len(kinds or ()) == len(entries):
                    raise ValueError(f'{ref}: {len(ws)} words, {len(kinds or ())} kinds, {len(entries)} in entries')
                for k, w in enumerate(ws):
                    for x in co._for_collation_of(w).split():
                        if entries[k] != before:
                            n, before = n + 1, entries[k]
                        self.c.append(str(x))
                        self.at.append((ref, k + 1))
                        self.ckind.append(str(kinds[k]).lower())
                        self.entry.append(n)
        self.of = {}                     # {paragraph: (its first word, the one after its last)}
        for j, e in enumerate(self.entry):
            self.of[e] = (self.of[e][0], j + 1) if e in self.of else (j, j + 1)


def _blocks_of(paragraphs: list, order: dict, piece, near: int):
    """`(paragraph, first block, block after the last)` of `piece`, which may be part of a paragraph."""
    k = order.get(id(piece))
    if k is not None:
        return k, 0, len(piece.blocks or ())
    best, n = None, len(piece.blocks)
    for k in range(max(0, near - 4), min(len(paragraphs), near + 5)):
        blocks = paragraphs[k].blocks or ()
        if paragraphs[k].number != piece.number:
            continue
        for j in range(len(blocks) - n + 1):
            if tuple(blocks[j:j + n]) == tuple(piece.blocks) and (best is None or abs(k - near) < abs(best[0] - near)):
                best = (k, j, j + n)
    return best


# ─────────────────────────────────────────────── 2. the alignment
def similar_py(a: list, b: list, least: float) -> list:
    """`books_fast.similar`, letter by letter in Python."""
    out = []
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            if not (4 <= len(x) <= 250 and 4 <= len(y) <= 250):
                continue
            row = list(range(len(y) + 1))
            for p, q in enumerate(x, 1):
                diagonal, row[0] = row[0], p
                for m, r in enumerate(y, 1):
                    diagonal, row[m] = row[m], min(diagonal + (q != r), row[m] + 1, row[m - 1] + 1)
            longer = max(len(x), len(y))
            if row[-1] <= (1 - least) * longer:
                out.append((i, j, 1.0 - row[-1] / longer))
    return out


def align_py(v, c, worth, sv, sc, bonus: float, gopen: float, gext: float, mis: float) -> list:
    """`books_fast.align`, cell by cell in Python (for texts of some words: the reference of its test)."""
    f = np.float32
    n, m, none = len(v), len(c), f(-1e18)
    go, ge, ms, bo = f(gopen), f(gext), f(mis), f(bonus)
    pm, px, py = [f(0)] + [none] * m, [none] * (m + 1), [none] + [go + ge * f(j) for j in range(1, m + 1)]
    trace = [[(0, 0, 0)] + [(0, 0, 2 if j > 1 else 0) for j in range(1, m + 1)]]
    for i in range(1, n + 1):
        cm, cx, cy = [none], [go + ge * f(i)], [none]
        row = [(0, 1 if i > 1 else 0, 0)]
        for j in range(1, m + 1):
            s = f(worth[v[i - 1], c[j - 1]])
            s = ms if s <= 0 else s
            if sc[j - 1] and bo > 0:
                if sv[i - 1] == 1 and sc[j - 1] in (1, 3):
                    s = (s if s > 0 else f(0)) + bo
                elif sv[i - 1] == 0 and sc[j - 1] < 3:
                    s = f(-1000)
            best, tm = pm[j - 1], 0
            if px[j - 1] > best:
                best, tm = px[j - 1], 1
            if py[j - 1] > best:
                best, tm = py[j - 1], 2
            cm.append(best + s)
            best, tx = pm[j] + go, 0
            if px[j] > best:
                best, tx = px[j], 1
            if py[j] + go > best:
                best, tx = py[j] + go, 2
            cx.append(best + ge)
            best, ty = cm[j - 1] + go, 0
            if cx[j - 1] + go > best:
                best, ty = cx[j - 1] + go, 1
            if cy[j - 1] >= best:
                best, ty = cy[j - 1], 2
            cy.append(best + ge)
            row.append((tm, tx, ty))
        trace.append(row)
        pm, px, py = cm, cx, cy
    t, best = 0, pm[m]
    if px[m] > best:
        t, best = 1, px[m]
    if py[m] > best:
        t = 2
    out, i, j = [], n, m
    while i > 0 and j > 0:
        cell = trace[i][j]
        if t == 0:
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif t == 1:
            i -= 1
        else:
            j -= 1
        t = cell[t]
    return out[::-1]


def _increasing(pairs: list) -> list:
    """The longest run of pairs that grows on both sides."""
    pairs = sorted(pairs)
    tails, ends, before = [], [], [-1] * len(pairs)
    for k, (_, b) in enumerate(pairs):
        p = bisect.bisect_left(tails, b)
        if p == len(tails):
            tails.append(b)
            ends.append(k)
        else:
            tails[p], ends[p] = b, k
        before[k] = ends[p - 1] if p else -1
    out, k = [], ends[-1] if ends else -1
    while k >= 0:
        out.append(pairs[k])
        k = before[k]
    return out[::-1]


def _anchors(v: list, c: list, n: int = 5) -> list:
    """The pairs of places from which `n` words are the same, once in each book, three in a row at least."""
    def once(ws):
        seen = {}
        for i in range(len(ws) - n + 1):
            g = tuple(ws[i:i + n])
            seen[g] = -1 if g in seen else i
        return {g: i for g, i in seen.items() if i >= 0}
    a, b = once(v), once(c)
    out, run = [], []
    for p in _increasing([(i, b[g]) for g, i in a.items() if g in b]) + [(-9, 9)]:
        if run and p[0] - run[-1][0] == p[1] - run[-1][1] > 0 and p[0] - run[-1][0] <= n:
            run.append(p)
        else:
            if len(run) >= 3:
                out += run
            run = [p]
    return out


def _fixed_points(v: list, c: list) -> list:
    """The middles of the long stretches the two books share, one every `EVERY` words."""
    runs = []
    for i, j in _anchors(v, c):
        if runs and i - runs[-1][1] <= 5 and i - j == runs[-1][0] - runs[-1][2]:
            runs[-1][1] = i
        else:
            runs.append([i, i, j])
    runs = [(s, e + 5 - s, j) for s, e, j in runs if e + 5 - s >= LONG]
    out, k, last = [], 0, 0
    while k < len(runs):
        group = [r for r in runs[k:k + 400] if last + EVERY * .5 <= r[0] <= last + EVERY * 1.5]
        if not group:
            k += 1
            if k < len(runs) and runs[k][0] > last + EVERY * 1.5:
                group = [runs[k]]
            else:
                continue
        s, n, j = max(group, key=lambda r: min(r[1], 60))
        out.append((s + n // 2, j + n // 2))
        last = s
        while k < len(runs) and runs[k][0] <= last:
            k += 1
    return out


def _titles(rows: Rows):
    """`(first word, one after the last)` of each paragraph of Cᵉ that is a title."""
    return [(a, z) for a, z in rows.of.values() if rows.ckind[a] == 'title']


def pairs(rows: Rows):
    """For each word of Be, the place of its pair in the row of Cᵉ, or −1. Sets `rows.opens`: whether this
    book's titles open their unit or close it, by whose name they bear in an alignment that ignores them."""
    first = _pairs(rows, 0.0)
    good = np.nonzero(first >= 0)[0]
    paired = first[good]
    spans = sorted((s, rows.stop[i], i) for i, s in rows.start.items() if rows.stop[i] > s)
    starts, votes = [s for s, _, _ in spans], [0, 0]
    for a, z in _titles(rows):
        if SECTION.search(_run_form(rows.c[z - 1])):
            continue
        k, k2 = int(np.searchsorted(paired, a)), int(np.searchsorted(paired, z))
        if not (0 < k and k2 < len(paired)):
            continue
        x, y = (spans[max(0, bisect.bisect_right(starts, int(good[q])) - 1)][2] for q in (k - 1, k2))
        if x == y:
            continue
        title = ''.join(rows.c[a:z])
        closes, opens = likeness(title, rows.title(x)), likeness(title, rows.title(y))
        votes[0] += opens >= NAMED and opens > closes + CLEARLY
        votes[1] += not (opens >= NAMED and opens > closes + CLEARLY) and closes >= NAMED and closes > opens + CLEARLY
    rows.opens = votes[0] > votes[1]
    if rows.opens:
        return _pairs(rows, 1.0)
    for s, _, i in spans:                # a title that closes is not that of the unit that begins
        if first[s] >= 0 and rows.ckind[first[s]] == 'title' and likeness(rows.c[first[s]], rows.title(i)) < NAMED:
            first[s] = -1
    return first


def _pairs(rows: Rows, bonus: float):
    from foureditions.accelerators import books_fast
    v = [_run_form(w) or '~' for w in rows.v]
    c = [_run_form(w) or '^' for w in rows.c]
    have = set(v)
    for j in range(len(c) - 1):          # a title Cᵉ writes in several words and Be in one
        if rows.ckind[j] in ('title', 'colophon') and c[j] != '^':
            for n in (4, 3, 2):
                if j + n <= len(c) and rows.entry[j] == rows.entry[j + n - 1]:
                    joined = _run_form(''.join(rows.c[j:j + n]))
                    if joined in have and len(joined) > 7:
                        c[j:j + n] = [joined] + ['^'] * (n - 1)
                        break
    code = {}
    vi, ci = ([code.setdefault(w, len(code)) for w in ws] for ws in (v, c))
    total, times = len(v) + len(c), collections.Counter(vi) + collections.Counter(ci)
    # what a word is worth: the rare ones up to 2, the commonest .25
    worth = [min(2.0, max(.25, math.log2(total / max(2, times[k])) / 7)) for k in range(len(code))]
    names = [w.encode() if w.isalpha() else b'' for w in code]
    sv, sc = np.zeros(len(v), np.int8), np.zeros(len(c), np.int8)
    for j, k in enumerate(rows.vkind):
        if k in ('subhead', 'chapter', 'title'):
            sv[j] = 2
    for q in rows.start.values():
        if q < len(v):
            sv[q] = 1
    for a, z in _titles(rows):
        last = _run_form(rows.c[z - 1])
        if not SECTION.search(last):
            sutta = re.search('suta(ni)?$', last) is not None
            sc[a] = 1 if sutta else 3
            if sutta:
                sc[a + 1:z] = 2
    # a unit's first word and a title's stand for the name in them, not for the word
    of_title, plain = {}, {}
    vb, cb = vi, ci
    if bonus:
        vb, cb, first = list(vi), list(ci), {}
        for i, q in rows.start.items():
            if rows.stop[i] > q and q not in first:
                first[q] = name_of(rows.title(i))

        def fresh(name, old):
            k = len(names)
            names.append(names[old])
            worth.append(worth[old])
            of_title[k] = name.encode() if name.isalpha() and name.isascii() else b''
            plain[k] = old
            return k
        for q, name in first.items():
            if name:
                vi[q] = fresh(name, vi[q])
        for a, z in _titles(rows):
            if sc[a] in (1, 3) and (name := name_of(''.join(rows.c[a:z]))):
                ci[a] = fresh(name, ci[a])
    worth = np.array(worth, np.float32)
    out = np.full(len(v), -1, np.int64)

    def solve(a, b, x, y):
        if a >= b or x >= y:
            return
        if (b - a) * (y - x) > MOST_CELLS:
            raise ValueError(f'{rows.book}: no fixed point in words {a}–{b}')
        uv, iv = np.unique(np.array(vi[a:b], np.int64), return_inverse=True)
        uc, ic = np.unique(np.array(ci[x:y], np.int64), return_inverse=True)
        value = np.zeros((len(uv), len(uc)), np.float32)
        for i, j, s in books_fast.similar([names[k] for k in uv], [names[k] for k in uc], ALIKE):
            value[i, j] = (s if s > .999 else 1.6 * s - .8) * min(worth[uv[i]], worth[uc[j]])
        where = {k: j for j, k in enumerate(uc)}
        for i, k in enumerate(uv):
            if k in where:
                value[i, where[k]] = worth[k]
        if of_title:
            tv = [(i, of_title[k]) for i, k in enumerate(uv) if k in of_title]
            tc = [(j, of_title[k]) for j, k in enumerate(uc) if k in of_title]
            for i, k in enumerate(uv):
                if k in of_title:        # the same word, a title here and text there
                    value[i, :] = 0
                    if plain[k] in where:
                        value[i, where[plain[k]]] = worth[plain[k]] * .5
            for r, q, s in books_fast.similar([n for _, n in tv], [n for _, n in tc], .5):
                (i, n1), (j, n2) = tv[r], tc[q]
                if min(len(n1), len(n2)) >= 8 and (n1.startswith(n2) or n2.startswith(n1)):
                    s = max(s, .93)
                value[i, j] = max(value[i, j], .3 + 20 * (2 * s - 1) ** 2)
        for i, j in books_fast.align(iv.astype(np.int32), ic.astype(np.int32), value, sv[a:b], sc[x:y],
                                     bonus, GAP_OPEN, GAP_NEXT, UNLIKE):
            if value[iv[i], ic[j]] > 0 or (bonus and sv[a + i] == 1 and sc[x + j] in (1, 3)):
                out[a + i] = x + j
    a = x = 0
    for i, j in _fixed_points(vb, cb):
        if i > a and j > x:
            solve(a, i, x, j)
            a, x = i, j
    solve(a, len(v), x, len(c))
    return out


# ─────────────────────────────────────────────── 3. the borders
def _without_closing(tail: list) -> list:
    """The words of Be without a pair at the end of a unit, less its ordinal and the uddāna Cᵉ has not."""
    for x, w in enumerate(tail):
        if UDDANA.match(_run_form(w)):
            tail = tail[:x]
            break
    while tail and ORDINAL.match(_run_form(tail[-1])):
        tail = tail[:-1]
    return tail


def _border(rows: Rows, lo: int, hi: int, tail: list, head: list, before: str, after: str) -> tuple:
    """`(first word of Cᵉ of what follows, how it was fixed)`. `lo`: the last word paired with the unit
    that ends, `before` its title; `hi`: the first paired with the one that begins, `after` its title;
    `tail`, `head`: the words of Be without a pair on either side of the border."""
    c, kind, entry, of = rows.c, rows.ckind, rows.entry, rows.of
    section = lambda q: bool(SECTION.search(_run_form(c[of[q][1] - 1])))
    of_kind = lambda q: kind[of[q][0]]
    is_uddana = lambda q: bool(UDDANA.match(_run_form(c[of[q][0]])))
    if kind[hi] in ('title', 'colophon'):
        while hi - 1 > lo and entry[hi - 1] == entry[hi]:
            hi -= 1
    if kind[hi] == 'colophon' or not rows.opens and kind[hi] == 'title':
        # what closes a unit may have been paired with the heading of the next: «vātaggajātakaṃ» / «kakkaṭakajātakaṃ»
        a, z = of[entry[hi]]
        own, other = (likeness(''.join(c[a:z]), t) for t in (before, after))
        if a > lo and (own > other + .05 and own >= NAMED or kind[hi] == 'colophon' and other < NAMED):
            while z < len(c) and (kind[z] == 'colophon' or is_uddana(entry[z])):
                z = of[entry[z]][1]
            return z, 'título propio al final'
    if hi == lo + 1:
        return hi, 'justo'
    if entry[lo] == entry[hi]:           # the two units in one paragraph
        if not head:
            return hi, 'mismo párrafo'
        if not tail:
            return lo + 1, 'mismo párrafo'
        return hi - min(hi - lo - 1, len(head)), 'mismo párrafo, repartido'
    a, z = lo + 1, hi                    # the rest of the one's paragraph, the beginning of the other's
    while a < hi and entry[a] == entry[lo]:
        a += 1
    while z > a and entry[z - 1] == entry[hi]:
        z -= 1
    if a == z:
        return z, 'párrafo'
    between = sorted(set(entry[a:z]))    # whole paragraphs
    for q in between:
        if of_kind(q) == 'title' and any(VOLUME.search(_run_form(t)) for t in c[of[q][0]:of[q][1]]):
            return of[q][0], 'portada'
    in_base = any(SECTION.search(_run_form(t)) for t in tail)   # the base ends the unit with a section's title
    named = []                           # each title, and which of the two units it names
    for x, q in enumerate(between):
        if of_kind(q) == 'title':
            own, other = (likeness(''.join(c[of[q][0]:of[q][1]]), t) for t in (before, after))
            named.append((x, 'before' if own >= NAMED and own > other + CLEARLY
                          else 'after' if other >= NAMED and other > own + CLEARLY else ''))
    if not rows.opens or any(who for _, who in named):
        theirs = [x for x, who in named if who == 'after']
        ours = [x for x, who in named if who == 'before']
        if theirs:
            n = theirs[0]
            while n > 0 and of_kind(between[n - 1]) == 'title' and section(between[n - 1]) and n - 1 not in ours:
                n -= 1
            if in_base and section(between[n]) and n < theirs[0]:
                n += 1
            return of[between[n]][0], 'título de la siguiente'
        if ours and rows.opens:          # its own title opens a unit: it goes on to the next title
            n = next((x for x, _ in named if x > ours[-1]), None)
            return (z if n is None else of[between[n]][0]), 'título propio'
        if not rows.opens:
            top = ours[-1] if ours else -1
            shut, one_more = any(of_kind(q) == 'colophon' for q in between[:top + 1]), in_base
            for x in range(top + 1, len(between)):
                q = between[x]
                if of_kind(q) == 'colophon' or is_uddana(q):
                    top, shut = x, True
                elif of_kind(q) == 'title':
                    if section(q):       # with the unit that ends only if the base has it there
                        if not (one_more and x == top + 1):
                            break
                        one_more = False
                    elif shut:           # what ends is closed: the title opens what follows
                        break
                    top = x
            if top >= 0:
                return of[between[top]][1], 'título al final'
    n = len(between)
    if in_base and len(_without_closing([t for t in tail if not SECTION.search(_run_form(t))])) <= 1 \
            and not any(who == 'before' for _, who in named):
        # Cᵉ opens a section with something Be has not: it goes with the section
        top = max((x for x, q in enumerate(between) if of_kind(q) == 'colophon' or is_uddana(q)), default=-1)
        x = next((x for x in range(top + 1, n) if of_kind(between[x]) == 'title'), None)
        if x is not None and section(between[x]) and any(of_kind(q) == 'body' for q in between[x:]):
            return of[between[x]][0], 'sección nueva'
    titled = kind[hi] == 'title'
    if not titled:
        t = [x for x, q in enumerate(between) if of_kind(q) == 'title' and not section(q)]
        if t and (head or len(between) - t[-1] <= 2):
            n, titled = t[-1], True
    if titled:
        while n > 0 and of_kind(between[n - 1]) == 'title' and section(between[n - 1]):
            n -= 1
        if in_base and n < len(between) and of_kind(between[n]) == 'title' and section(between[n]):
            n += 1
        return (of[between[n]][0] if n < len(between) else z), 'por el título'
    # no title in Cᵉ: the uddāna, the colophons and the sections close; text goes to whom Be says lacks it
    cut = a
    for q in between:
        s, e = of[q]
        word = _run_form(c[s])
        if of_kind(q) == 'title':
            if not (section(q) and in_base):
                break
            in_base = False
        elif not (of_kind(q) == 'colophon' or is_uddana(q)
                  or any(of_kind(r) in ('title', 'colophon') for r in between if r > q)):
            if PLACE.search(word) and e - s <= 2:
                break
            if not (word in THESE and s + 2 < e and c[s + 1] == 'kho' and c[s + 2] == 'bhikkhave'
                    or e - s <= 6 and FINISHED.search(_run_form(c[e - 1]))
                    or len(_without_closing(tail)) > len(head)):
                break
        cut = e
    return cut, 'sin título'


def _named_in_base(title: str, words: list) -> bool:
    """Whether one of the base's words is this title: «nissaggiya kaṇḍo» / «nissaggiyakaṇḍaṃ», not
    «pātivaggo» / «dutiyavaggo»."""
    def bare(form):
        return SECTION.sub('', form) or form
    a, section = bare(_run_form(title)), bool(SECTION.search(_run_form(title)))
    return any(difflib.SequenceMatcher(None, a, bare(_run_form(x)), autojunk=False).ratio() >= NAMED
               for k, w in enumerate(words) for x in (w, ''.join(words[k:k + 2]))
               if not section or SECTION.search(_run_form(x)))     # not a word of the text: «paṭipadā»


def _own_titles(rows: Rows, i: int, a: int, z: int) -> tuple:
    """`(a, z)` without the titles at the edges that are not the unit's (docs/PLAN-localizacion.md, rule 5):
    a section's title belongs to no unit unless the base prints it there, by the same name."""
    c, kind, of, entry = rows.c, rows.ckind, rows.of, rows.entry
    head, tail = rows.v[rows.start[i]:rows.start[i] + 12], rows.v[max(rows.start[i], rows.stop[i] - 6):rows.stop[i]]

    def section(x, y):
        return bool(SECTION.search(_run_form(c[y - 1])))
    leading, x = [], a
    while x < z and kind[x] == 'title':
        y = min(z, of[entry[x]][1])
        leading.append((x, y))
        x = y
    if any(not section(x, y) for x, y in leading):      # only before the unit's own title
        for x, y in leading:
            if not section(x, y) or c[x] == 'namo' or _named_in_base(''.join(c[x:y]), head):
                break
            a = y
    while z > a and kind[z - 1] == 'title':
        x = max(a, of[entry[z - 1]][0])
        title = ''.join(c[x:z])
        if x == a or _named_in_base(title, tail) or not section(x, z) \
                and (not rows.opens or likeness(title, rows.title(i)) >= NAMED):
            break
        z = x
    return a, z


def _first_word(rows: Rows, hi: int) -> int:
    """The first word of the book's first unit: its paragraph, and the titles before it."""
    while hi > 0 and rows.entry[hi - 1] == rows.entry[hi]:
        hi -= 1
    while hi > 0 and rows.ckind[hi - 1] == 'title':
        hi -= 1
    return hi


def borders(rows: Rows, paired, decisions: list = ()) -> dict:
    """`{unit index: [first word, one after the last, how, how]}` in the row of Cᵉ."""
    n, start, stop = len(rows.v), rows.start, rows.stop
    index = [i for i in rows.index if i in start and stop[i] > start[i]]
    edges = sorted({0, n} | {x for i in index for x in (start[i], stop[i])})
    paired = paired.copy()
    for x in edges:                      # a heading of Be half paired with running text fixes no border
        for near in (list(range(x - 1, max(-1, x - 12), -1)), list(range(x, min(n, x + 12)))):
            run = []
            for y in near:
                if str(rows.vkind[y]).lower() not in _HEADINGS:
                    break
                run.append(y)
            got = [y for y in run if paired[y] >= 0]
            if len(got) < .7 * len(run):
                for y in got:
                    if rows.ckind[paired[y]] == 'body':
                        paired[y] = -1
    good, at = np.nonzero(paired >= 0)[0], {}
    ends, begins = {}, {}
    for i in index:
        ends.setdefault(stop[i], i)
        begins.setdefault(start[i], i)
    for x in edges:
        k = int(np.searchsorted(good, x))
        if not k:
            at[x] = _first_word(rows, int(paired[good[0]])) if len(good) else len(rows.c), 'primera'
        elif k == len(good):
            at[x] = len(rows.c), 'última'
        else:
            u, v = int(good[k - 1]), int(good[k])
            at[x] = _border(rows, int(paired[u]), int(paired[v]), rows.v[u + 1:x], rows.v[x:v],
                            rows.title(ends.get(x)), rows.title(begins.get(x)))
    out = {i: [at[start[i]][0], at[stop[i]][0], at[start[i]][1], at[stop[i]][1]] for i in index}
    for i, (a, z, *how) in out.items():
        out[i] = [*(_own_titles(rows, i, a, z) if a < z else (a, z)), *how]
    where, by_id = {}, {rows.units[i]['id']: i for i in rows.index}
    for j, place in enumerate(rows.at):
        where.setdefault(place, j)
    for x in decisions:
        i = by_id.get(x['unidad'])
        if i is None:
            continue
        if 'sigue' in x:                 # the first word of Cᵉ of what follows the unit
            edge, cut = stop[i], where[tuple(x['sigue'])]
            for k in index:
                if stop[k] == edge:
                    out[k][1::2] = cut, 'leído'
                if start[k] == edge:
                    out[k][0::2] = cut, 'leído'
        else:                            # the unit alone, wherever Cᵉ prints it
            (r, k), last = x['desde'], where[tuple(x['hasta'])]
            while (r, k) not in where:   # a number the collation leaves out
                k += 1
            out[i] = [where[r, k], last + 1, 'leído', 'leído']
    return out


# ─────────────────────────────────────────────── the file
def books() -> dict:
    """`{name: the indices of its units}`. The two Apadānas are one book in Cᵉ."""
    out = {}
    for i, u in enumerate(co._units()):
        if u.get('book') not in WITHOUT_CE and not own_path.whole(u['id']):
            out.setdefault('Ap' if u.get('book') in ('Tha-ap', 'Thī-ap') else u.get('book'), []).append(i)
    return out


def decisions() -> list:
    with open(DECISIONS, encoding='utf-8') as fh:
        return json.load(fh)['excepciones']


def windows_of(book: str) -> tuple:
    """`(rows of the file, {what: how many}, the files of Cᵉ, the files of Be)` of a book."""
    units, index = co._units(), books()[book]
    rows = Rows(book, units, index)
    paired = pairs(rows)
    rows.opens = rows.opens or book in TITLES_OPEN
    read = decisions()
    cuts = borders(rows, paired, read)
    exact = {x['unidad']: x['desde'] for x in read if 'desde' in x}
    out, counts = [], collections.Counter(units=len(index))
    for i in index:
        if co.in_quarantine(units[i]):
            counts['in quarantine'] += 1
            continue
        a, z, *how = cuts.get(i, (0, 0))
        if a >= z:
            counts['without a window'] += 1
            continue
        (r0, k0), (r1, k1) = exact.get(units[i]['id'], rows.at[a]), rows.at[z - 1]
        row = {'unit': units[i]['id'], 'from': [r0, k0, ce_windows.control(r0, k0, True)],
               'to': [r1, k1, ce_windows.control(r1, k1, False)], 'words': z - a, 'how': how}
        f0, f1 = (rows.files.index(r.rsplit(':', 1)[0]) for r in (r0, r1))
        if f0 != f1:
            row['files'] = rows.files[f0:f1 + 1]
        out.append(row)
        counts['windows'] += 1
        counts.update(f'border: {h}' for h in how)
    return out, counts, rows.files, sorted({(units[i].get('cst') or {}).get('file') for i in index} - {None})


def build(processes: int = 3) -> dict:
    from foureditions.sources import bjt, ce_peyyala, vri
    names = list(books())
    # the longest books first; the result keeps the table's order
    order = sorted(names, key=lambda b: -(b in ('Vin', 'AN', 'SN', 'MN', 'DN', 'Yam')))
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        got = dict(zip(order, pool.imap(windows_of, order)))
    counts, ce, be, rows = collections.Counter(), set(), set(), []
    for b in names:
        rows += got[b][0]
        counts.update(got[b][1])
        ce.update(got[b][2])
        be.update(got[b][3])
    layers = project_path('revision-bjt')
    sources = {'Ce': ce_peyyala._sha([os.path.join(bjt.CORPUS, f'{f}.json') for f in ce]),
               'Ce, corrections': ce_peyyala._sha([os.path.join(layers, f) for f in os.listdir(layers)
                                                   if f.endswith('.json')]),
               'Be': ce_peyyala._sha([vri.file(f).path for f in be]),
               'decisions': hashlib.sha256(open(DECISIONS, 'rb').read()).hexdigest()}
    return {'made by': 'python -m foureditions.alignment.ce_windows_build --write', 'sources': sources,
            'totals': dict(sorted(counts.items())), 'windows': rows}


def dumps(table: dict) -> str:
    """The table with one window a line, so that a change is read in `git diff`."""
    head = json.dumps({k: v for k, v in table.items() if k != 'windows'}, ensure_ascii=False, indent=1)
    return f'{head[:-2]},\n "windows": [\n' \
        + ',\n'.join(json.dumps(x, ensure_ascii=False) for x in table['windows']) + '\n]}\n'


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument('--write', action='store_true')
    what.add_argument('--check', action='store_true')
    ap.add_argument('--processes', type=int, default=3)
    args = ap.parse_args(argv)
    table = build(args.processes)
    text = dumps(table)
    for k, v in table['totals'].items():
        print(f'{v:7,}  {k}')
    if args.write:
        with open(ce_windows.PATH, 'w', encoding='utf-8') as fh:
            fh.write(text)
        return 0
    try:
        with open(ce_windows.PATH, encoding='utf-8') as fh:
            same = fh.read() == text
    except OSError:
        same = False
    print('the file is what the sources give' if same else 'the file is NOT what the sources give today')
    return 0 if same else 1


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
