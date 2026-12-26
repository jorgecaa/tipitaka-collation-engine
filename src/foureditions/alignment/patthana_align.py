# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The Paṭṭhāna, collated cell by cell (docs/PLAN-patthana.md, phase 3).

`collate` sets one edition against the base over one section: `patthana_milestones` cuts both texts
at their fixed points, and within each cell `_path` aligns them word by word, exactly. Each edition is
collated alone. `variantes` does it for every section of a unit, from the windows already worked out
(`patthana_windows`), and gives the notes in the form of `collate.variantes`.

What a difference is, asked in this order (`_notes`):

1. a word cut short —with its `…pe…` (`hetu…pe….` for `hetupaccayena paccayo`), its hyphen or, of a
   condition, its stop (Cᵉ `atthi,`) or its `°`— is an abbreviation of the word it begins, or ends,
   and of what its formula leaves out just before it (`uppajjati`): no reading, no omission and no
   agreement;
2. so are the words of the base that stand where the edition has its `…pe…`;
3. and those beside words of the edition that send the reader elsewhere (`evaṃ vitthāretabbaṃ`),
   which the base does not have: nothing is said of what is referred to;
4. what is missing otherwise is an omission, unless the end of the section it touches is only an
   estimate;
5. all the rest is a reading. A compound against a phrase is one; word division is not.

Where the base has its own `…pe…`, what the edition writes there is its passage in full (`complete`).
A change of order is told as such, and not as two readings, only within a clause or a list
(`_out_of_order`): of two neighbouring formulas with their conditions exchanged each is a variant in
its place (decision D7).

**Eᵉ** comes as `patthana_pts` prepares it, and is asked more: nothing is said of the base on a word cut
short nor across a `…pe…`, be it reading, addition, omission or agreement (`_strict`).

The same pair of texts is aligned once (`_path` keeps it); every occurrence has its own note and page.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.patthana_align')

import functools
import re
from typing import NamedTuple

from foureditions.alignment import patthana_milestones as pm

EDITIONS = ('se', 'ke', 'pts', 'bjt', 'ms')     # Eᵉ only here: `collate.EE_OUT_OF_SCOPE` stands

# what an alignment costs, per word
OPEN, EXTEND = 1.0, 0.3                  # words that one of the two texts does not have
AT_MARK, IN_MARK = 0.05, 0.2             # the same, where the edition has its `…pe…`
IN_FULL = 0.25                           # and where the base has it, after the first
SPELT = 0.05                             # the same word but for length and doubling (`sekho`, `sekkho`)
OTHER, UNLIKE = 0.25, 1.35               # another word: `OTHER`, and up to `UNLIKE` more
CUT = 0.3                                # a word cut short for the whole one
LEFT = 0.1                               # and the `dhammo` or `dhammassa` before it, left out
BEGUN = 0.4                              # the beginning of a word for it, without a sign
JOINED = 0.01                            # each word more in a group divided otherwise
JOINED_ALIKE = 0.1                       # the same, when the group is not the same either
ALIKE = 0.7                              # how like two groups must be to be set together
GROUP, LONG = 5, 12                      # words at most in one side of a group, and against a compound
COMPOUND = 30                            # of so many letters (`avigatanissayapurejātaindriya…`)
SHORTENED = 3                            # words left out before a word cut short, of the same formula
NEARLY, LONG_WORD = 0.8, 8               # the same long word with another ending
NEAR = 7                                 # steps beside added words where a word may be one of them
# a change of order
MOVED, OVER = 2, 3                       # words moved, and words they go over, at most

_CUT_SIGN = re.compile(r'[°º]\W*$')
_HYPHEN = re.compile(r'\w[-–]\W*$')
_STOP = re.compile(r'\w[,.)]+$')         # after a condition's bare name (Cᵉ `atthi,`)
_CLIPPED = re.compile(r'(?:paca|samuṭha|^pure|(?:vathu|aramaṇa)pure)$')     # no word ends so (Cᵉ)
_DENIES = ('na', 'no')
_LEANS = (*_DENIES, 'neva', 'ne', 'va', 'vipāka')      # what no phrase ends in (Cᵉ `ne va vipāka na …`)
#: words that send the reader elsewhere
_REFERS = re.compile(r'saṃkhit|vithar|(?:gaṇ|gan|kat|bhaj|sajhay|nin)etab|katab|sadis|peyal|yojetab|nitab')
_ANSWER = re.compile(rf'(?:na|no|n)?(?:{pm._ALT})pacay(?:a|ena)$')
_COUNTED = re.compile(rf'(?:na|no|n)?(?:{"|".join(sorted(pm._LOCATIVE, key=lambda c: (-len(c), c)))})$')
_ARISES = frozenset(('upajati', 'upajaṃti'))
_DHAMMA = frozenset(('dhamo', 'dhama', 'dhamasa'))
_NUMBERS = frozenset(pm.fold(n) for n in pm.NUMBERS)
_SEVERAL = re.compile(rf'(?:(?:na|no)?(?:{pm._ALT})){{2,}}pacay')
SHARED = 3               # words added in a cell and missing in the next, for the two to be one


@functools.lru_cache(maxsize=1)
def _engine():
    from foureditions.alignment import collate
    return collate


@functools.lru_cache(maxsize=None)
def _key(text: str) -> str:
    """Letters that differ in no more than junction and division."""
    return _engine().canonical_sandhi(text)


@functools.lru_cache(maxsize=None)
def _fold(text: str) -> str:
    return pm.fold(text)


@functools.lru_cache(maxsize=None)
def _likeness(a: str, b: str) -> float:
    """1, the same letters but for length and doubling; 0, none in common."""
    a, b = _fold(a), _fold(b)
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    from rapidfuzz.distance import Levenshtein
    return 1 - Levenshtein.distance(a, b) / max(len(a), len(b))


@functools.lru_cache(maxsize=None)
def _other(a: str, b: str) -> float:
    """What it costs to set a word against another that is not the same."""
    like = _likeness(a, b)
    return SPELT if like == 1 else OTHER + UNLIKE * (1 - like)


# ─────────────────────────────────────────────── the words
class Words(NamedTuple):
    """A text ready to be collated."""
    text: tuple          # its words, without stops, numbers or marks
    raw: tuple           # the word of the text given that each comes from
    marks: frozenset     # how many of its words stand before each `…pe…`
    cut: frozenset       # the words cut short
    at: tuple            # per word of the text given, and one past them, its first word here


@functools.lru_cache(maxsize=None)
def _pieces(word: str) -> tuple:
    """`(words, marks after how many of them, whether the last before each is joined to it)`."""
    co = _engine()
    clean, words, marks, end = co._PUNCTUATION.sub(' ', word), [], [], 0
    for m in co._PEYYALA.finditer(clean):
        before = clean[end:m.start()]
        words += co._for_collation(before).split()
        marks.append((len(words), bool(before) and not before[-1].isspace()))
        end = m.end()
    words += co._for_collation(clean[end:]).split()
    return tuple(words), tuple(marks)


def _without_pe(words: tuple, marks: tuple) -> tuple:
    """`_pieces`, with the mark an edition prints without its dots (Sᵉ `cha.pe.`) as a mark. The
    base's own `pe` stays: it is one of its words, and has its number."""
    while 'pe' in words:
        k = words.index('pe')
        words, marks = words[:k] + words[k + 1:], (*((n - (n > k), j) for n, j in marks), (k, False))
    return words, tuple(sorted(marks))


def prepare(raw: list, edition: str) -> Words:
    text, origin, marks, cut, at = [], [], set(), set(), []
    for k, word in enumerate(raw):
        at.append(len(text))
        words, own = _pieces(word)
        if edition != 'vri' and 'pe' in words:
            words, own = _without_pe(words, own)
        if edition == 'bjt' and words == ('t',):       # a call to a note of the file (`t-18`)
            words = ()
        initial = pm._initials(raw, k) if edition == 'pts' else None
        if initial and initial[0] == 'count':          # `Naā 5`: `naārammaṇe`, cut short
            key = initial[1]
            words, own = ('na' * key.startswith('-') + re.sub('a$', '', key.lstrip('-')),), ()
        for n, joined in own:
            marks.add(len(text) + n)
            before = words[n - 1] if n else text[-1] if text else ''
            # `na …pe… hetuko`, of `nabhāvanāya …`; `hetu …pe…`
            if joined and n or before in _DENIES or before and pm._bare(before):
                cut.add(len(text) + n - 1)
        text += words
        origin += [k] * len(words)
        if words and (_CUT_SIGN.search(word) or initial or edition == 'bjt' and (
                _HYPHEN.search(word) or _STOP.search(word) and pm._bare(words[-1])
                or _CLIPPED.search(_fold(words[-1])))):
            cut.add(len(text) - 1)
            marks.add(len(text))
    return Words(tuple(text), tuple(origin), frozenset(marks), frozenset(cut), (*at, len(text)))


# ─────────────────────────────────────────────── one cell
#: a pair of the same words, a word cut short, another reading; words that only the base has, the same
#: at a `…pe…` of the edition; words that only the edition has, the same at a `…pe…` of the base
SAME, CUT_SHORT, READS, LACKS, SKIPS, ADDS, FULL = '=', '~', 'x', 'd', '…', 'i', '+'


def _groups(b: tuple, t: tuple, cut: frozenset, marks: frozenset) -> dict:
    """`(end in b, end in t)` → `[(words of b, words of t, cost, kind)]`: every pair but that of one
    word with another unlike word, which is always possible."""
    out, n, m = {}, len(b), len(t)
    most_b, most_t = (LONG if any(len(w) >= COMPOUND for w in z) else GROUP for z in (t, b))
    places: dict = {}
    for j in range(m):
        for k in range(1, min(most_t, m - j) + 1):
            places.setdefault(_key(' '.join(t[j:j + k])), []).append((j, k))
    for i in range(n):
        for k in range(1, min(most_b, n - i) + 1):
            for j, r in places.get(_key(' '.join(b[i:i + k])), ()):
                if k == 1 or r == 1 or k == r == 2:
                    out.setdefault((i + k, j + r), []).append((k, r, JOINED * (k + r - 2), SAME))
    fb, ft = [_fold(w) for w in b], [_fold(w) for w in t]
    formula = [(i, w) for i, w in enumerate(fb) if _ANSWER.match(w)]
    # a word cut short, alone or with those before it (`na hetu…pe….`)
    for j in cut:
        for r in range(1, min(3, j + 1) + 1):
            stem = _fold(''.join(t[j - r + 1:j + 1])) if r > 1 else ft[j]
            if len(stem) < 2:
                continue
            cost = CUT + JOINED * (r - 1)
            for i, whole in enumerate(fb):
                if len(whole) > len(stem) and whole.startswith(stem):
                    out.setdefault((i + 1, j + 1), []).append((1, r, cost, CUT_SHORT))
            for i, whole in formula:     # with what goes with it: `uppajjati hetupaccayā`, `… paccayo`
                if whole.startswith(stem):
                    first = i - (i > 0 and fb[i - 1] in _ARISES)
                    end = i + 1 + (i + 1 < n and fb[i + 1] == 'pacayo')
                    if end - first > 1:
                        out.setdefault((end, j + 1), []).append((end - first, r, cost, CUT_SHORT))
                    if first and fb[first - 1] in _DHAMMA:       # `arūpissa kamma…pe….`
                        out.setdefault((end, j + 1), []).append((end - first + 1, r, cost + LEFT, CUT_SHORT))
            for i, whole in enumerate(fb):   # a count with its number (Eᵉ `H 7`)
                if _COUNTED.match(whole) and whole.startswith(stem) and i + 1 < n and fb[i + 1] in _NUMBERS:
                    out.setdefault((i + 2, j + 1), []).append((2, r, cost, CUT_SHORT))
    # a condition with its `paccayo`, and the same alone with another ending (Cᵉ `indriyapaccayā`)
    alone = {}
    for j, w in enumerate(ft):
        if _ANSWER.match(w) and not (j + 1 < m and ft[j + 1] == 'pacayo'):
            alone.setdefault(w[:w.rindex('pacay')], []).append(j)
    for i, whole in formula if alone else ():
        if i + 1 < n and fb[i + 1] == 'pacayo':
            for j in alone.get(whole[:whole.rindex('pacay')], ()):
                out.setdefault((i + 2, j + 1), []).append((2, 1, OTHER + JOINED_ALIKE, READS))
    # and the end of a word after a mark inside it (`na…pe…hetuko` for `nabhāvanāya pahātabbahetuko`)
    for j in marks:
        stem = ft[j] if j < m and j - 1 in cut and t[j - 1] in _DENIES else ''
        for i, whole in enumerate(fb) if len(stem) > 3 else ():
            if len(whole) > len(stem) and whole.endswith(stem):
                out.setdefault((i + 1, j + 1), []).append((1, 1, CUT, CUT_SHORT))
    # the beginning of a word, with nothing that says it is cut (Cᵉ `paṭisandhi`): a reading
    begins: dict = {}
    for i, whole in enumerate(fb):
        begins.setdefault(whole, []).append(i)
    for j, stem in enumerate(ft):
        if (len(stem) > 3 or len(stem) == 3 and j + 1 in marks) and j not in cut:
            for whole, places in begins.items():
                if len(whole) > len(stem) and whole.startswith(stem):
                    for i in places:
                        out.setdefault((i + 1, j + 1), []).append((1, 1, BEGUN, READS))
    # a denial written apart (`na appamāṇo`) goes with its word, whatever the word is
    for one, two, turned in ((fb, ft, False), (ft, fb, True)):
        for j in range(len(two) - 1):
            if two[j] in _DENIES:
                for i, w in enumerate(one):
                    if len(w) > 4 and w.startswith(two[j]):
                        like = _likeness(w[2:], two[j + 1])
                        if like > 0.4:
                            end, shape = ((j + 2, i + 1), (2, 1)) if turned else ((i + 1, j + 2), (1, 2))
                            out.setdefault(end, []).append((*shape, OTHER + UNLIKE * (1 - like), READS))
    # one word against several that are nearly it (`nevācayagāmi…` for `neva ācayagāmi na …`)
    spots: dict = {}
    for one, several, turned, most in ((b, t, False, most_t), (t, b, True, most_b)):
        runs: dict = {}
        for size in range(2, most + 1):
            for j in range(len(several) - size + 1):
                runs.setdefault(several[j:j + size], []).append(j)
        for i, w in enumerate(one):
            spots.setdefault((turned, w), []).append(i)
        by_start: dict = {}
        for run in runs:
            by_start.setdefault(run[0][:1], []).append((run, sum(map(len, run))))
        for w in dict.fromkeys(one):
            near = by_start.get(w[:1], []) if len(w) > 5 else []
            if len(w) > 5:               # of two words, the same end is enough
                near = near + [(r, k) for s, rs in by_start.items() if s != w[:1]
                               for r, k in rs if len(r) == 2 and r[1][-2:] == w[-2:]]
            for run, letters in near:
                if abs(len(w) - letters) > 0.4 * len(w):
                    continue
                size, like = len(run), _likeness(w, ''.join(run))
                if like < ALIKE or like <= max(_likeness(w, ''.join(run[1:])), _likeness(w, ''.join(run[:-1]))):
                    continue
                cost = OTHER + UNLIKE * (1 - like) + JOINED_ALIKE * (size - 1)
                for i in spots[turned, w]:
                    for j in runs[run]:
                        end, shape = ((j + size, i + 1), (size, 1)) if turned else ((i + 1, j + size), (1, size))
                        out.setdefault(end, []).append((*shape, cost, READS))
    return out


#: from what state each of `_path`'s begins or goes on, and at what cost
_FROM = {1: ((0, OPEN), (3, OPEN), (4, OPEN), (1, EXTEND)), 2: ((0, AT_MARK), (3, OPEN), (2, IN_MARK)),
         3: ((0, OPEN), (1, OPEN), (2, OPEN), (3, EXTEND)), 4: ((0, AT_MARK), (1, OPEN), (4, IN_FULL))}


#: **The table of `_path` in one block of memory** (`accelerators.patthana_fast`; Jorge, 2026-12-26).
#: `False`, or without the `.so`, `_path_py`, which gives the same.
TABLES_IN_C = True
try:
    from foureditions.accelerators import patthana_fast as _fast
except ImportError:
    _fast = None


@functools.lru_cache(maxsize=200_000)
def _path(b: tuple, t: tuple, b_marks: frozenset, t_marks: frozenset, cut: frozenset) -> tuple:
    """The cheapest alignment of two texts (`_path_py`)."""
    if not TABLES_IN_C or _fast is None or b == t:
        return _path_py(b, t, b_marks, t_marks, cut)
    return _fast.path(b, t, b_marks, t_marks, _groups(b, t, cut, t_marks) if b and t else {}, _other,
                      (OPEN, EXTEND, AT_MARK, IN_MARK, IN_FULL), (SAME, READS, LACKS, SKIPS, ADDS, FULL))


def _path_py(b: tuple, t: tuple, b_marks: frozenset, t_marks: frozenset, cut: frozenset) -> tuple:
    """The cheapest alignment of two texts: `(kind, first, end, first, end)`, in order.

    At a `…pe…` the words that only the other text has cost little, right after a pair. **Not beside
    words that only this one has**: where the two texts abbreviate together, what follows would be
    left out of both."""
    if b == t:
        return tuple((SAME, k, k + 1, k, k + 1) for k in range(len(b)))
    n, m = len(b), len(t)
    far = float('inf')
    groups = _groups(b, t, cut, t_marks) if n and m else {}
    # the best cost of b[:i] with t[:j] ending in: 0 a pair, 1 words only of b, 2 the same at a mark
    # of t, 3 words only of t, 4 the same at a mark of b
    P, D, S, A, F = every = tuple([[far] * (m + 1) for _ in range(n + 1)] for _ in range(5))
    how = {}                             # (i, j) → the pair that ends there
    P[0][0] = 0.0
    column = {w: {k for k, x in enumerate(t) if x == w} for w in dict.fromkeys(b)}
    for i in range(n + 1):
        p, d, s, a, f = (x[i] for x in every)
        full = i in b_marks
        if i:
            p1, d1, s1, a1, f1 = (x[i - 1] for x in every)
            before = [min(x) for x in zip(p1, d1, s1, a1, f1)]
            w, equal = b[i - 1], column[b[i - 1]]
            unlike = {x: _other(w, x) for x in set(t)}
        for j in range(m + 1):
            if i:
                x, y = p1[j], a1[j]
                pa = x if x <= y else y
                y = f1[j]
                x = (pa if pa <= y else y) + OPEN
                y = d1[j] + EXTEND
                d[j] = x if x <= y else y
                if j in t_marks:
                    s[j] = min(p1[j] + AT_MARK, a1[j] + OPEN, s1[j] + IN_MARK)
                if j:
                    best, one = before[j - 1] + (0.0 if j - 1 in equal else unlike[t[j - 1]]), None
                    for g in groups.get((i, j), ()):
                        k, r, cost, _ = g
                        c = min(x[i - k][j - r] for x in every) + cost
                        if c < best - 1e-9:
                            best, one = c, g
                    p[j] = best
                    if one is not None:
                        how[i, j] = one
            if j:
                x, y = p[j - 1], d[j - 1]
                pd = x if x <= y else y
                y = s[j - 1]
                x = (pd if pd <= y else y) + OPEN
                y = a[j - 1] + EXTEND
                a[j] = x if x <= y else y
                if full:
                    f[j] = min(p[j - 1] + AT_MARK, d[j - 1] + OPEN, f[j - 1] + IN_FULL)

    def least(i, j, states):
        return min((every[k][i][j], k) for k in states)[1]
    out, i, j = [], n, m
    state = least(n, m, range(5))
    while i or j:
        if state == 0:
            k, r, cost, kind = how.get((i, j)) or (1, 1, 0, SAME if b[i - 1] == t[j - 1] else READS)
            out.append((kind, i - k, i, j - r, j))
            i, j = i - k, j - r
            state = least(i, j, range(5))
            continue
        a, c = (i - 1, j) if state < 3 else (i, j - 1)
        out.append(((LACKS, SKIPS, ADDS, FULL)[state - 1], a, i, c, j))
        state = min((every[k][a][c] + cost, k) for k, cost in _FROM[state])[1]
        i, j = a, c
    return tuple(out[::-1])


# ─────────────────────────────────────────────── one section
class Note(NamedTuple):
    first: int           # words of the base, from 0, and the one after the last
    end: int
    reading: str
    silence: str         # `om.` or `abbr.` where there is no reading
    start: int           # the words given of the edition that carry it, and the one after
    stop: int
    complete: bool = False       # the passage the base abbreviates
    marks: int = 0               # `…pe…` of its own in that passage


class Collated(NamedTuple):
    notes: list
    says: list           # per word of the base: `igual`, `otro`, `om.`, `abbr.` or `fuera`
    page_of: list        # per word of the base, the word given that answers to it, or None
    counts: dict


def _whole(z: Words, word: int) -> int:
    """Where the cell that begins at a word given begins here: not between a denial and what it denies
    (Cᵉ `na vipāka dhammadhammaṃ`, `neva vipāka…`)."""
    n = z.at[word]
    if n < len(z.text):
        while n and z.text[n - 1] in _LEANS and n - 1 not in z.cut and n not in z.marks:
            n -= 1
    return n


def align(base: list, other: list, edition: str) -> tuple:
    """The two texts prepared, and their alignment, cell by cell."""
    b, t = prepare(base, 'vri'), prepare(other, edition)
    x, y = pm.milestones(base, 'vri'), pm.milestones(other, edition)
    bounds = [(_whole(b, i), _whole(b, j), _whole(t, k), _whole(t, r))
              for i, j, k, r in pm.cells(x, y, pm.pair(x, y), len(base), len(other))]
    cells = [(z, _cell(b, t, z)) for z in bounds]
    if edition == 'pts':
        cells = _resettled(b, t, cells)
    return b, t, [step for _, path in cells for step in path]


def _cell(b: Words, t: Words, bounds: tuple) -> list:
    i, j, k, r = bounds
    # a mark at the edge of two cells belongs to the word before it
    own = [frozenset(n - a for n in z.marks if a < n <= e or n == a == 0)
           for z, a, e in ((b, i, j), (t, k, r))]
    cut = frozenset(n - k for n in t.cut if k <= n < r)
    return [(kind, p + i, q + i, u + k, v + k) for kind, p, q, u, v in
            _path(b.text[i:j], t.text[k:r], *own, cut)]


def _same(b: Words, t: Words, op: tuple, siglum: str) -> bool:
    _, p, q, u, v = op
    return _engine().same_reading(' '.join(t.text[u:v]), ' '.join(b.text[p:q]), siglum)


def _of_a_formula(words) -> bool:
    """Whether a condition, a count or its number is among them: each belongs to its answer (D7)."""
    return any(_ANSWER.match(f) or _COUNTED.match(f) or f in _NUMBERS for f in map(_fold, words))


def _out_of_order(b: Words, t: Words, blocks: list) -> set:
    """The blocks that are one change of order: a word or two of the base that the edition has
    `OVER` words before or after at most, or neighbouring words in another order. A list of
    conditions (`hetupaccayo, ārammaṇapaccayo`) is in it; the conditions of two formulas are not."""
    out: set = set()
    said = [(_key(' '.join(b.text[p:q])), _key(' '.join(t.text[u:v]))) for _, p, q, u, v in blocks]
    differs = [n for n, x in enumerate(blocks) if x[0] != SAME]
    for at, n in enumerate(differs):
        kind, p, q, u, v = blocks[n]
        if n in out or kind not in (LACKS, ADDS, READS) or _of_a_formula(b.text[p:q] + t.text[u:v]):
            continue
        run = [n]
        for r in differs[at + 1:]:
            kind, p2, q2, u2, v2 = blocks[r]
            last = blocks[run[-1]]
            if r in out or kind not in (LACKS, ADDS, READS) or p2 - last[2] > OVER \
                    or _of_a_formula(b.text[p2:q2] + t.text[u2:v2]):
                break
            run.append(r)
            mine, its = [said[k][0] for k in run if said[k][0]], [said[k][1] for k in run if said[k][1]]
            # words exchanged side by side; `dve khandhā dve khandhe` is two readings
            if all(blocks[k][0] == READS for k in run) and r - n == len(run) - 1 and sorted(mine) == sorted(its) \
                    or len(run) == 2 and {blocks[k][0] for k in run} == {LACKS, ADDS} and mine == its \
                    and max(q - p, v - u) <= MOVED:
                out.update(run)
                break
    return out


def _divided_apart(b: Words, t: Words, blocks: list) -> list:
    """`blocks`, with neighbouring readings that together are the same letters (`nahetu dhammo`, `na
    hetudhammo`, with a fixed point between them) made one, which is no variant."""
    out: list = []
    for x in blocks:
        out.append(x)
        for size in range(2, 1 + min(GROUP, len(out))):
            run = out[-size:]
            if any(y[0] not in (READS, SAME) for y in run) or run[0][0] == SAME or run[-1][0] == SAME:
                continue
            p, q, u, v = run[0][1], run[-1][2], run[0][3], run[-1][4]
            if _key(' '.join(b.text[p:q])) == _key(' '.join(t.text[u:v])):
                out[-size:] = [(SAME, p, q, u, v)]
                break
    return out


def _alike(w: str, x: str) -> bool:
    """The same word, or a long one with another ending (`tevīsakaṃ`, `tevīsaka`)."""
    return _fold(w) == _fold(x) or min(len(w), len(x)) > LONG_WORD and _likeness(w, x) >= NEARLY


def _where_printed(b: Words, t: Words, p: int, q: int, u: int, v: int) -> list:
    """The words of t[u:v] that are b[p:q], one for each and in order, with nothing among them but
    `(saṅkhittaṃ)`; or []. Of several places, the one with the base's words beside it; and so must be
    that of a number or a short word, which are everywhere, and of a single word in a long addition."""
    best, score = [], -1
    for s in range(u, v):
        at, k = [], s
        for w in b.text[p:q]:
            while at and k < v and t.text[k] == 'saṅkhittaṃ' != w:
                k += 1
            if k == v or not _alike(w, t.text[k]):
                break
            at.append(k)
            k += 1
        if len(at) < q - p:
            continue
        beside = (p > 0 and s > 0 and _alike(b.text[p - 1], t.text[s - 1])) \
            + (q < len(b.text) and k < len(t.text) and _alike(b.text[q], t.text[k]))
        common = all(len(w) < 5 or _fold(w) in _NUMBERS for w in b.text[p:q]) \
            or q - p == 1 and v - u > NEAR
        if beside > score and (beside or not common):
            best, score = at, beside
    return best


def _printed(b: Words, t: Words, path: list, titles: frozenset) -> list:
    """The path, without the changes and silences of words that the edition prints among those it adds
    beside them: `purejāta, pacchājāta, āhāra, indriya` for `purejāta, pacchājāta` adds two conditions
    at the end, and changes none. It is so aligned where the base has its `…pe…`, at which added words
    cost little. A title of the base after those words, set against one of them, is missing."""
    out: list = []
    for op in path:
        if out and op[0] == out[-1][0] and op[0] in (ADDS, FULL, LACKS, SKIPS):
            op = (op[0], out[-1][1], op[2], out[-1][3], op[4])       # a long addition is one step
            out.pop()
        out.append(op)
        again = True
        while again:
            again = False
            for size in range(2, 1 + min(NEAR, len(out))):
                run = out[-size:]
                kinds = {x[0] for x in run}
                if SAME in (run[0][0], run[-1][0]) or not kinds & {ADDS, FULL} \
                        or not kinds & {READS, SKIPS, LACKS} or CUT_SHORT in kinds \
                        or sum(x[2] - x[1] for x in run if x[0] == SAME) > OVER:
                    continue
                p, q, u, v = run[0][1], run[-1][2], run[0][3], run[-1][4]
                if any(u <= k < v for k in t.cut):
                    continue
                last = q
                while q > p + 1 and q - 1 in titles and p not in titles:
                    q -= 1
                at = _where_printed(b, t, p, q, u, v)
                if not at:
                    continue
                new, k = [], u
                for n, a in enumerate(at):
                    if a > k:
                        new.append((FULL if p + n in b.marks else ADDS, p + n, p + n, k, a))
                    w = b.text[p + n], t.text[a]
                    new.append((SAME if _key(w[0]) == _key(w[1]) else READS, p + n, p + n + 1, a, a + 1))
                    k = a + 1
                if v > k:
                    new.append((FULL if q in b.marks else ADDS, q, q, k, v))
                if last > q:
                    new.append((LACKS, q, last, v, v))
                out[-size:] = new
                break
    return out


def _untitled(titles: frozenset, blocks: list) -> list:
    """The blocks, with a title of the base at either end of an abbreviated passage as missing: a `…pe…`
    stands for the words of a formula, and not for the heading of the next."""
    out: list = []
    for x in blocks:
        kind, p, q, u, v = x
        if kind != SKIPS or not titles:
            out.append(x)
            continue
        a, z = p, q
        while a < q and a in titles:
            a += 1
        while z > a and z - 1 in titles:
            z -= 1
        out += [y for y in ((LACKS, p, a, u, u), (SKIPS, a, z, u, v), (LACKS, z, q, v, v)) if y[2] > y[1]]
    joined: list = []
    for x in out:
        if joined and x[0] == LACKS == joined[-1][0]:
            joined[-1] = (LACKS, joined[-1][1], x[2], joined[-1][3], x[4])
        else:
            joined.append(x)
    return joined


def _stem(b: Words, t: Words, op: tuple) -> bool:
    """Whether a reading is only a word cut short, though not of the base's word (`vipāka,` where it has
    `vipāke`; decision D1). A whole word before a mark (`nānākhaṇikā…pe….`) is not."""
    _, p, q, u, v = op
    said = t.text[u + (v - u > 1 and t.text[u] in _DENIES):v]
    return len(said) == 1 and v - 1 in t.cut and bool(pm._bare(said[0]) or _CLIPPED.search(_fold(said[0]))) \
        and _fold(''.join(t.text[u:v])) != _fold(''.join(b.text[p:q]))


def _strict(b: Words, t: Words, op: tuple) -> tuple:
    """A step of Eᵉ's alignment, with what it cannot say taken as an abbreviation: what rests on a word
    cut short, what goes across a `…pe…`, and what is missing beside one. None, words added beside one:
    they may be of what it stands for."""
    kind, p, q, u, v = op
    if kind == LACKS:
        # several words are missing beside a mark though a word stands between (`ca …pe…`)
        near = (u - 1, u, u + 1) if q - p > 2 else (u,)
        return (SKIPS, p, q, u, v) if any(k in t.marks for k in near) else op
    if kind in (ADDS, FULL):
        return None if any(k in t.cut for k in range(u, v)) or any(u <= k <= v for k in t.marks) else op
    if kind not in (SAME, READS):
        return op
    if any(k in t.cut for k in range(u, v)) or any(u < k < v for k in t.marks):
        return CUT_SHORT, p, q, u, v
    if kind == READS:
        mine, its = _fold(''.join(b.text[p:q])), _fold(''.join(t.text[u:v]))
        if v - u == 1 and _REFERS.search(its) and not _REFERS.search(mine):    # `(saṅkhittaṃ)` for its passage
            return SKIPS, p, q, u, v
        if 'pacay' in mine and (mine.startswith(its) and pm._bare(t.text[v - 1])      # `nahetu` in a list
                                or mine != its and _SEVERAL.match(its) and its.endswith(mine)):
            return CUT_SHORT, p, q, u, v
        if (u in t.marks or v in t.marks) and _likeness(mine, its) < 0.5:      # of another place
            return CUT_SHORT, p, q, u, v
    return op


def _resettled(b: Words, t: Words, cells: list) -> list:
    """The steps of each cell, `(bounds, path)`, with two neighbours made one where the same words are
    added in one and missing in the other (`dhammassa …pe… ahetukā indriyā … indriyapaccayena`: the
    answer the mark stands for was paired with the one after it)."""
    out: list = []

    def alone(path, z, kind, a):
        return [w for x in path if x[0] == kind for w in map(_fold, z.text[x[a]:x[a + 1]])]
    for bounds, path in cells:
        if out:
            (i, _, k, _), before = out[-1]
            j, r = bounds[1], bounds[3]
            if any(len(set(alone(x, t, ADDS, 3)) & set(alone(y, b, LACKS, 1))) >= SHARED
                   for x, y in ((before, path), (path, before))):
                new = _cell(b, t, (i, j, k, r))
                if _apart(new) < _apart(before) + _apart(path):
                    out[-1] = ((i, j, k, r), new)
                    continue
        out.append((bounds, path))
    return out


def _apart(path: list) -> int:
    """How many words of an alignment only one of the two texts has, but for those at a mark."""
    return sum(q - p + v - u for kind, p, q, u, v in path if kind in (LACKS, ADDS))


def _notes(b: Words, t: Words, path: list, siglum: str, ends: tuple, titles: frozenset) -> Collated:
    counts: dict = {}

    def count(what, n=1):
        counts[what] = counts.get(what, 0) + n
    says, page_of = [None] * len(b.text), [None] * len(b.text)
    # the words that only one of the two has, together
    blocks, alone = [], (LACKS, SKIPS, ADDS, FULL)
    for op in path:
        if blocks and op[0] in alone and blocks[-1][-1][0] in alone:
            blocks[-1].append(op)
        else:
            blocks.append([op])
    flat = []                            # (kind, first, end, first, end), as in the path
    for ops in blocks:
        runs = []                        # the block, each kind in one piece
        for op in ops:
            if runs and runs[-1][0] == op[0]:
                runs[-1] = (op[0], runs[-1][1], op[2], runs[-1][3], op[4])
            else:
                runs.append(op)
        kinds = {op[0] for op in runs}
        if LACKS in kinds and kinds & {ADDS, FULL} \
                and _REFERS.search(_fold(' '.join(t.text[ops[0][3]:ops[-1][4]]))):
            count('remite a otro lugar')
            runs = [(SKIPS, *op[1:]) if op[0] == LACKS else op for op in runs]
        elif kinds in ({LACKS, ADDS}, {LACKS, FULL}):    # one text for another
            runs = [(READS, ops[0][1], ops[-1][2], ops[0][3], ops[-1][4])]
        flat += runs
    for n in range(1, len(flat)):        # `dhammo hetu…pe….` for `dhammo uppajjati hetupaccayā`
        if flat[n][0] == CUT_SHORT and flat[n - 1][0] == LACKS and flat[n - 1][2] - flat[n - 1][1] <= SHORTENED:
            flat[n - 1] = (SKIPS, *flat[n - 1][1:])
    flat = [(CUT_SHORT, *x[1:]) if x[0] == READS and _stem(b, t, x) else x for x in _divided_apart(b, t, flat)]
    if siglum == 'Ee':
        said = [_strict(b, t, x) for x in flat]
        if None in said:
            count('añadido junto a una abreviatura', said.count(None))
        flat = [x for x in said if x]
    flat = _untitled(titles, flat)
    moved = _out_of_order(b, t, flat)
    if moved:
        count('cambio de orden', len(moved))
    notes, before, after = [], {}, {}
    for n, (kind, p, q, u, v) in enumerate(flat):
        if kind not in (ADDS, FULL) or n in moved:
            continue
        nexts = n + 1 < len(flat) and flat[n + 1][0] in (SAME, READS) and n + 1 not in moved
        w = v                            # a denial is of the word after it (`na kāmāvacaro`)
        while nexts and w > u and t.text[w - 1] in _DENIES and w not in t.marks:
            w -= 1
        if w < v:
            before[n + 1], v = (False, w, v), w
            if u == v:
                continue
        if n and flat[n - 1][0] in (SAME, READS) and n - 1 not in moved:
            # `(saṅkhittaṃ)` abbreviates too: it is not the passage
            whole = kind == FULL and set(t.text[u:v]) != {'saṅkhittaṃ'}
            if siglum == 'Ee' and _REFERS.search(_fold(' '.join(t.text[u:v]))):
                whole = False            # `(cakkaṃ bandhitabbaṃ)`
            after[n - 1] = (whole, u, v)
        elif nexts:
            before[n + 1] = (False, u, before.get(n + 1, (False, u, v))[2])
        else:
            count('añadido sin palabra al lado')
    run = None                           # an abbreviation goes on over the words after it
    for n, (kind, p, q, u, v) in enumerate(flat):
        if kind in (ADDS, FULL):
            continue
        code, note = 'otro', None
        if n in moved:
            pass
        elif kind in (CUT_SHORT, SKIPS):
            code = 'abbr.'
            if run and run.end == p:     # it goes on
                notes.pop()
                p = run.first
            note = Note(p, q, '', 'abbr.', u, v)
        elif kind == LACKS:
            if p == 0 and not ends[0] or q == len(b.text) and not ends[1]:
                code = 'fuera'
                count('silencio en un borde estimado')
            else:
                code, note = 'om.', Note(p, q, '', 'om.', u, v)
        else:
            same = kind == SAME and _same(b, t, (kind, p, q, u, v), siglum)
            code = 'igual' if same else 'otro'
            if n in before or n in after:
                code = 'otro'
                whole, first, last = after.get(n, (False, u, v))
                last = last if n in after else v
                first = before[n][1] if n in before else u
                note = Note(p, q, ' '.join(t.text[first:last]), '', first, last, whole,
                            sum(v <= k <= last for k in t.marks) if whole else 0)
            elif kind == READS:
                note = Note(p, q, ' '.join(t.text[u:v]), '', u, v)
            for k in range(p, q):
                page_of[k] = t.raw[min(v - 1, u + (k - p) * (v - u) // (q - p))]
        for k in range(p, q):
            says[k] = code
        if note:
            notes.append(note)
        run = note if note and note.silence == 'abbr.' else None
    out = []
    for x in notes:
        if x.reading:
            if _engine().sandhi_only(' '.join(b.text[x.first:x.end]), x.reading):
                count('solo unión o división')
                continue
            x = x._replace(start=t.raw[x.start], stop=t.raw[x.stop - 1] + 1)
        else:
            k = t.raw[x.start - 1] if x.start else 0
            x = x._replace(start=k, stop=k)
        out.append(x)
    return Collated(out, says, page_of, counts)


def collate(base: list, other: list, edition: str, siglum: str = '', ends: tuple = (True, True),
            titles: frozenset = frozenset()) -> Collated:
    """One edition against the base over one section. `base` and `other`: their words as the source
    gives them, with stops and marks. `ends`: whether each end of the edition's section is known,
    and not an estimate. `titles`: which words of `base` are of a heading (`headings`)."""
    b, t, path = align(base, other, edition)
    mine = frozenset(k for k, raw in enumerate(b.raw) if raw in titles)
    return _notes(b, t, _printed(b, t, path, mine), siglum, ends, mine)


# ─────────────────────────────────────────────── a unit, from the windows
class _Where(NamedTuple):
    """Where each word of an edition is, as the engine cites it."""
    sheet: list          # its page or segment
    number: list         # its number in it, from 1, as this reader counts
    of: dict             # sheet → its words here


@functools.lru_cache(maxsize=None)
def _where(edition: str) -> _Where:
    from foureditions.alignment import patthana_windows as pw
    st, sheet, number, seen, of = pw.stream(edition), [], [], {}, {}
    for k, (place, page, _, first) in enumerate(st.pieces):
        ref = place if edition == 'ms' else {'bjt': place.split(':')[0] + ':', 'ke': 'Kh '}.get(edition, '') + page
        for _ in range(first, st.end(k)):
            seen[ref] = seen.get(ref, 0) + 1
            of.setdefault(ref, []).append(len(sheet))
            sheet.append(ref)
            number.append(seen[ref])
    return _Where(sheet, number, of)


@functools.lru_cache(maxsize=1024)
def _in_sheet(edition: str, ref: str) -> dict:
    """The words of a sheet → their numbers in it, as the project counts them."""
    from foureditions.alignment import own_path, patthana_windows as pw
    ks, ws = _where(edition).of[ref], pw.stream(edition).words
    return dict(zip(ks, own_path.ordinals(_engine().SIGLUM[edition], ref, tuple(ws[k] for k in ks))))


def given(section: dict, edition: str) -> tuple:
    """The words of an edition's section, and for each its place in `patthana_windows.stream` and the
    one after it."""
    from foureditions.alignment import patthana_pts as pp, patthana_windows as pw
    first, end = pw.span(section, edition)
    words = pw.text_of(section, edition).split()         # checked against its control words
    if edition == 'pts':
        return tuple(pp.text(first, end))
    return words, range(first, end), range(first + 1, end + 1)


#: the kinds of paragraph of the VRI that are a heading
HEADINGS = frozenset(('book', 'nikaya', 'title', 'chapter', 'subhead', 'subsubhead'))


def headings(section: dict) -> frozenset:
    """Which words of the base's section, from 0, are of a heading."""
    from foureditions.alignment import patthana_windows as pw
    st, (first, end) = pw.stream('vri'), pw.span(section, 'vri')
    return frozenset(k - first for k in range(first, end) if st.pieces[st.piece(k)][2] in HEADINGS)


def _known_ends(sections: list, k: int, edition: str) -> tuple:
    """Whether each end of the edition's text for section `k` is a cut with something behind it."""
    after = next((s[edition] for s in sections[k + 1:] if 'ausente' not in s[edition]), None)
    return sections[k][edition]['origen'] != 'estimado', after is None or after['origen'] != 'estimado'


class OfEdition(NamedTuple):
    """One edition over a unit; the maps by word of the base, from 1, as `collate.variantes` keeps
    them."""
    variants: list
    agree: dict
    quiet: dict
    other: dict          # its text where it is not the base's
    counts: dict
    place: dict          # which of the edition's words (`patthana_windows.stream`) answers to it
    levels: list = []    # per note, `(first, last, routes that reach it)` by word of the base, from 1


def of_edition(unit: str, edition: str, proved: bool = False) -> OfEdition:
    """`proved`: whether each note is also asked how many routes reach it (`patthana_verify`)."""
    from foureditions.alignment import patthana_windows as pw
    from foureditions.verification import patthana_verify as ver
    co = _engine()
    siglum, sections, where = co.SIGLUM[edition], pw.sections(unit), _where(edition)
    variants, other, counts, place, shift = [], {}, {}, {}, 0
    agree, quiet = _engine()._per_word(), _engine()._per_word()
    levels: list = []
    for k, s in enumerate(sections):
        base = pw.text_of(s, 'vri').split()
        words = prepare(base, 'vri').text
        if 'ausente' in s[edition]:
            code = 'abbr.' if s[edition]['ausente'] == pw.ABBREVIATED else 'fuera'
            for p in range(shift + 1, shift + len(words) + 1):
                quiet[p] = {siglum: code}
            shift += len(words)
            continue
        said, first, after = given(s, edition)
        got = collate(base, said, edition, siglum, _known_ends(sections, k, edition), headings(s))
        for name, n in got.counts.items():
            counts[name] = counts.get(name, 0) + n
        for p, (code, at) in enumerate(zip(got.says, got.page_of), shift + 1):
            if at is not None:
                place[p] = first[at]
            if code == 'igual':
                agree[p] = {siglum: where.sheet[first[at]]}
            else:
                quiet[p] = {siglum: code}
        there = ver.Place(base, said, edition) if proved and got.notes else None
        for n in got.notes:
            if edition == 'pts' and n.silence == 'abbr.':        # R3, D4: it says nothing there
                quiet.update((shift + p, {siglum: 'abbr.'}) for p in range(n.first + 1, n.end + 1))
                continue
            if there:
                levels.append((shift + n.first + 1, shift + n.end, ver.level(there.routes(n), n.silence)))
            lemma, last = ' '.join(words[n.first:n.end]), shift + n.end
            # a table read by columns has its words apart
            here = (min(first[n.start:n.stop]), max(after[n.start:n.stop])) if n.reading else None
            cited = _address(edition, *here, n.reading) if n.reading else None
            address = {siglum: cited} if cited else None
            sheet = where.sheet[here[0] if here else first[n.start] if first else pw.span(s, edition)[0]]
            extent = {siglum: {'words': len(n.reading.split()) - (n.end - n.first),
                               'from': sheet, 'to': where.sheet[here[1] - 1],
                               **({'marks': n.marks} if n.marks else {})}} if n.complete else None
            variants.append(co.Variant(
                last, lemma, {siglum: n.reading}, {siglum: co._measure(lemma, n.reading)},
                (siglum,) if n.silence == 'abbr.' else (), page={siglum: sheet}, address=address,
                complete=(siglum,) if n.complete else (), partial=(siglum,) if n.marks else (),
                extent=extent))
            if n.reading:
                other[last, siglum] = (n.end - n.first, n.reading)
        shift += len(words)
    return OfEdition(variants, agree, quiet, other, counts, place, sorted(levels))


def _address(edition: str, first: int, end: int, reading: str) -> dict | None:
    """The address of a reading, and whether the sheet has it so (`collate._addresses`)."""
    from foureditions.alignment import own_path, patthana_windows as pw
    co, sheet = _engine(), _where(edition).sheet
    there = [x for w in pw.stream(edition).words[first:end] for x in co._for_collation(w).split()]
    check = 'literal' if [x.lower() for x in there] == reading.lower().split() else \
        'division' if ''.join(there).lower() == ''.join(reading.split()).lower() else 'transformed'
    spots = [(sheet[k], _in_sheet(edition, sheet[k])[k]) for k in (first, end - 1)]
    return own_path.address(*spots, check)


def variantes(unit: str, report: dict = None, editions: tuple = EDITIONS) -> list:
    """The notes of a unit of the Paṭṭhāna, as `collate.variantes` gives them: the editions collated
    apart, their notes joined, and what each has on every lemma (`concord`, `quiet`)."""
    from foureditions.alignment import own_path, patthana_windows as pw
    co, report = _engine(), {} if report is None else report
    base = [x for s in pw.sections(unit) for x in prepare(pw.text_of(s, 'vri').split(), 'vri').text]
    parts, levels, agree, quiet = {}, {}, co._per_word(), co._per_word()
    co._OTHER_TEXT.clear()
    co._SAME_TEXT.clear()
    collated = []
    for e in editions:
        if all('ausente' in s[e] for s in pw.sections(unit)):
            continue
        variants, same, says, other, counts, _, levels[co.SIGLUM[e]] = of_edition(unit, e, proved=True)
        parts[co.SIGLUM[e]] = variants
        collated.append(co.SIGLUM[e])
        co._merge_per_word(agree, same)
        co._merge_per_word(quiet, says)
        co._OTHER_TEXT.update(other)
        report[co.SIGLUM[e]] = counts
    ms = parts.pop(co.SIGLUM['ms'], [])
    out = co._junta_ms(co._join_apart(parts, base, report, agree=agree), ms)
    out = co._head_word_apart(out, report)
    return own_path.prove(co._with_concord(out, agree, quiet, collated, report), levels)
