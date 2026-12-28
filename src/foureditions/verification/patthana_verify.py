# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Whether a note of the Paṭṭhāna can be reconstructed **at its place** (docs/PLAN-patthana.md, phase 5).

`verify` looks for a claim on the page it cites. Here the page has the same formula many times, so
that finding it shows nothing: each route must reach the place, by a way of its own.

    letras    in the edition's words of the note's cell (between the formulas that `patthana_milestones`
              pairs), the reading stands between the base's neighbours, and the base's own words do not
    orden     the section is aligned again, word by word and without milestones; what the edition
              has between the lemma's nearest neighbours is the reading
    sitio     the words the note cites are the reading, and there the question asked is that of the
              base, and so is the formula before or after; or both formulas are, where it leaves the question out

In the Paṭṭhāna there is a fourth, `vecinas` (2026-12-27): where the note cites the edition, the `CLOSE` letters before
the reading and those after it are the base's, one by one, with no abbreviation between them, or are like them as
`letras` compares them (one twin of 31,673 passes; of 30 read, 28 right and two at a doubtful place). It counts only beside
`orden`, which is what tells a formula from its twin.

**They are not independent**: the three read the same normalised text, and `letras` shares the
milestones with the collation. `orden` and `sitio` do not use the pairs. Two that agree demonstrate a
note, as in the rest of the canon (`verify.verdict`); of a `…pe…`, which says no words, one of them must
be `orden`: the other two find it beside any formula of its kind. A passage the base abbreviates (`in full`) has
no route: it is not demonstrated, as there.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.patthana_verify')

import functools

from foureditions.alignment import patthana_align as pa
from foureditions.alignment import patthana_milestones as pm

ROUTES = ('letras', 'orden', 'sitio', 'vecinas')
CLOSE = 14               # letters that must be the same on each side of the reading, for `vecinas`
CLOSE_TOLD = 8           # the same, with the other notes of the edition put in the base (`know`)
NEEDED = 2
PAD = 2                  # words over the edges of a cell where the neighbours may be
NEIGHBOURS = 4           # words from the lemma where an aligned one is looked for
NEIGHBOURS_FAR = 8       # in the Paṭṭhāna, where Cᵉ cuts short most of a formula: no twin more, no false one more
SPARE = 5                # letters of a reading that may do with one neighbour
EDGE = '¦'               # before the first word and after the last
BESIDE, ALIKE = 10, 0.75     # letters compared on each side, and how alike they must be


@functools.lru_cache(maxsize=None)
def _letters(text: str) -> str:
    from foureditions.verification import verify
    return verify._letters_py(text)


def _join(words) -> str:
    return ''.join(map(_letters, words))


class Place:
    """A section of the base and of an edition, ready to ask about its notes."""

    #: `ee_apart.Place` makes one without `__init__`: in its works neither the fourth route nor `know`
    near, made, whence = False, None, None

    def __init__(self, base: list, other: list, edition: str, near: bool = False):
        self.near = near                 # whether `vecinas` counts: in the Paṭṭhāna
        self.made = self.whence = None   # the base with the notes of the edition (`know`)
        self.b, self.t = pa.prepare(base, 'vri'), pa.prepare(other, edition)
        self.fb = [pa._fold(w) for w in self.b.text]
        self.ft = [pa._fold(w) for w in self.t.text]
        self.x, self.y = pm.milestones(base, 'vri'), pm.milestones(other, edition)
        self.lines = [self._line(z) for z in (self.fb, self.ft)]
        self.asks = pm._questions(self.x, self.y)
        self.cells = [(self.b.at[i], self.b.at[j], self.t.at[k], self.t.at[r]) for i, j, k, r in
                      pm.cells(self.x, self.y, pm.pair(self.x, self.y), len(base), len(other))]

    @functools.cached_property
    def order(self) -> dict:
        """Word of the base → word of the edition, by the fewest changes."""
        from rapidfuzz.distance import Levenshtein
        out = {-1: -1, len(self.fb): len(self.ft)}
        for tag, i, j, k, _ in Levenshtein.opcodes(self.fb, self.ft):
            if tag == 'equal':
                out.update((i + n, k + n) for n in range(j - i))
        return out

    @functools.cached_property
    def _where(self) -> tuple:
        """Per text, the milestones by the word prepared where each begins and ends."""
        return tuple([(z.at[m.first], z.at[m.last], self.asks.get(m.key, m.key), m.kind) for m in marked.marks]
                     for z, marked in ((self.b, self.x), (self.t, self.y)))

    @staticmethod
    def _line(folded: list) -> tuple:
        """The letters of a text run together between two edges, and where each word begins in them."""
        at, n = [], len(EDGE)
        for w in folded:
            at.append(n)
            n += len(w)
        return EDGE + ''.join(folded) + EDGE, (*at, n)

    def _beside(self, i: int, k: int, after: bool) -> bool:
        """Whether the letters before word `i` of the base are those before word `k` of the edition, or
        those after: words divided or joined otherwise (`hetudhammo`) and other endings are the same."""
        from rapidfuzz import fuzz
        if not 0 <= k <= len(self.ft):
            return False
        said = []
        for (line, at), n in zip(self.lines, (i, k)):
            said.append(line[at[n]:at[n] + BESIDE] if after else line[max(0, at[n] - BESIDE):at[n]])
        return said[0] == said[1] or EDGE not in (said[0][:1], said[1][:1]) \
            and fuzz.ratio(*said) >= 100 * ALIKE

    # ─────────────────────────────────────────── the three routes
    def letras(self, a: int, b: int, reading: str, silence: str) -> bool:
        own = [c for c in self.cells if c[0] < b and a < c[1]] or [c for c in self.cells if c[0] <= a <= c[1]]
        if not own:
            return False
        low, high = max(0, own[0][2] - PAD), min(len(self.ft), own[-1][3] + PAD)

        def framed(what: str) -> list:
            """The places of words with these letters: the neighbours that are the base's."""
            out = []
            for i in range(low, high):
                said, j = '', i
                while j < high and len(said) < len(what):
                    said += _letters(self.t.text[j])
                    j += 1
                if said == what and j > i:
                    out.append((self._beside(a, i, False), self._beside(b, j, True)))
            return out
        lemma = _join(self.b.text[a:b])
        if silence == 'abbr.':
            return any(self._beside(a, k, False) or self._beside(b, k, True)
                       or k - 1 in self.t.cut and self._beside(a, k - 1, False)
                       for k in self.t.marks if low <= k <= high)
        if (True, True) in framed(lemma):
            return False
        if not reading:
            return any(self._beside(a, i, False) and self._beside(b, i, True) for i in range(low, high + 1))
        there = framed(_letters(reading))
        return (True, True) in there or len(there) == 1 and there[0][1] and len(_letters(reading)) >= SPARE

    def orden(self, a: int, b: int, reading: str, silence: str) -> bool:
        from rapidfuzz import fuzz
        far = NEIGHBOURS_FAR if self.near else NEIGHBOURS
        order = self.order
        left = next((i for i in range(a - 1, a - 2 - far, -1) if i in order), None)
        right = next((i for i in range(b, b + 1 + far) if i in order), None)
        if left is None or right is None:
            return False
        k, r = order[left] + 1, order[right]
        if silence == 'abbr.':
            return any(k <= m <= r for m in self.t.marks) or any(k <= c < r for c in self.t.cut)
        has, said = _join(self.t.text[k:r]), _letters(reading)
        pre, lemma, post = (_join(self.b.text[i:j]) for i, j in ((left + 1, a), (a, b), (b, right)))
        if has == pre + said + post:
            return True
        if has == pre + lemma + post:
            return False
        closer = fuzz.ratio(has, pre + said + post) > fuzz.ratio(has, pre + lemma + post)
        return closer and (said in has if said else not lemma or lemma not in has)

    def _around(self, text: int, a: int, b: int) -> tuple:
        """`(question in force, formula before, formula after)`; None where there is none."""
        marks = self._where[text]
        asked = next((m[2] for m in reversed(marks) if m[3] == 'question' and m[0] <= a), None)
        before = next((m[2] for m in reversed(marks) if m[1] <= a), None)
        return asked, before, next((m[2] for m in marks if m[0] >= b), None)

    def sitio(self, a: int, b: int, reading: str, silence: str, start: int, stop: int) -> bool:
        """`start`, `stop`: the words given of the edition that the note cites."""
        if reading:
            k, r = self.t.at[start], self.t.at[stop]
            if _letters(reading) not in _join(self.t.text[k:r]):
                return False
        else:                            # a silence cites the word before it
            k = self.t.at[start + 1] if start < len(self.t.at) - 1 else len(self.t.text)
            if silence != 'abbr.':
                near = [i for i in (k - 1, k, k + 1) if self._beside(a, i, False) and self._beside(b, i, True)]
                if not near:
                    return False
                k = near[0]
            r = k
        mine, its = self._around(0, a, b), self._around(1, k, r)
        return sum(x == y for x, y in zip(mine, its)) >= 2

    def vecinas(self, a: int, b: int, reading: str, silence: str, start: int, stop: int, alike: bool = True) -> bool:
        """`alike`: whether neighbours that are like the base's do."""
        if silence == 'abbr.' or _letters(reading) == _join(self.b.text[a:b]):
            return False
        if reading:
            k, r = self.t.at[start], self.t.at[stop]
            if _join(self.t.text[k:r]) != _letters(reading):
                return False
            places = ((k, r),)
        else:
            k = self.t.at[start + 1] if start < len(self.t.at) - 1 else len(self.t.text)
            places = tuple((i, i) for i in (k, k - 1, k + 1) if 0 <= i <= len(self.t.text))
        before, after = _join(self.b.text[max(0, a - CLOSE):a])[-CLOSE:], _join(self.b.text[b:b + CLOSE])[:CLOSE]
        if alike and any(self._beside(a, k, False) and self._beside(b, r, True) for k, r in places):
            return True
        if len(before) < CLOSE or len(after) < CLOSE:
            return False
        for k, r in places:
            if not _join(self.t.text[max(0, k - CLOSE):k]).endswith(before) \
                    or not _join(self.t.text[r:r + CLOSE]).startswith(after):
                continue
            low, high = k, r                 # the words that hold those letters
            while low and len(_join(self.t.text[low:k])) < CLOSE:
                low -= 1
            while high < len(self.t.text) and len(_join(self.t.text[r:high])) < CLOSE:
                high += 1
            if not any(low < m < high for m in self.t.marks) and not any(low <= c < high for c in self.t.cut):
                return True
        return False

    def know(self, notes: list) -> None:
        """The notes of the edition: a neighbour that varies too is compared as its own note says it."""
        made, whence, at = [], [], 0
        for n in sorted(notes, key=lambda n: (n.first, n.end)):
            if n.first < at:
                continue
            for w in range(at, n.first):
                whence.append(len(made))
                made.append(self.b.text[w])
            whence += [len(made)] * (n.end - n.first)
            made += [EDGE] if n.silence == 'abbr.' else n.reading.split()
            at = n.end
        for w in range(at, len(self.b.text)):
            whence.append(len(made))
            made.append(self.b.text[w])
        self.made, self.whence = made, [*whence, len(made)]

    def _side(self, i: int, k: int, after: bool) -> tuple:
        """`(letters that agree, whether both texts end there)` beside word `i` of the base with its notes and word `k` of
        the edition. Both end at an abbreviation, or with the section."""
        marks, cut, last = self.t.marks, self.t.cut, len(self.t.text)
        mine, its, j, r = [], [], i, k
        while (j < len(self.made) if after else j > 0) and len(mine) < CLOSE:
            w = self.made[j if after else j - 1]
            if w == EDGE:
                break
            mine.append(w)
            j += 1 if after else -1
        ended = j == (len(self.made) if after else 0) or len(mine) < CLOSE
        while (r < last if after else r > 0) and len(its) < CLOSE and r not in marks and (r if after else r - 1) not in cut:
            its.append(self.t.text[r if after else r - 1])
            r += 1 if after else -1
        closed = len(its) < CLOSE
        x, y = (_join(v if after else v[::-1]) for v in (mine, its))
        if not after:
            x, y = x[::-1], y[::-1]
        n = next((q for q, (c, d) in enumerate(zip(x, y)) if c != d), min(len(x), len(y)))
        return n, ended and closed and x == y

    def told(self, a: int, b: int, reading: str, silence: str, start: int, stop: int) -> bool:
        """`vecinas`, with the other notes in the base; one side may be short where an abbreviation of both ends it."""
        if self.made is None or silence == 'abbr.' or _letters(reading) == _join(self.b.text[a:b]):
            return False
        if reading:
            k, r = self.t.at[start], self.t.at[stop]
            if _join(self.t.text[k:r]) != _letters(reading):
                return False
            places = ((k, r),)
        else:
            k = self.t.at[start + 1] if start < len(self.t.at) - 1 else len(self.t.text)
            places = tuple((i, i) for i in (k, k - 1, k + 1) if 0 <= i <= len(self.t.text))
        for k, r in places:
            (n, short), (m, brief) = self._side(self.whence[a], k, False), self._side(self.whence[b], r, True)
            if min(n, m) >= CLOSE_TOLD or short and m >= CLOSE or brief and n >= CLOSE:
                return True
        return False

    def routes(self, note) -> tuple:
        """The routes that carry a note of `patthana_align.collate`."""
        claim = (note.first, note.end, note.reading, note.silence)
        if note.complete:                # a passage in full: only the letters on both sides, one by one, and in order
            stands = self.near and note.reading and self.orden(*claim) \
                and (self.vecinas(*claim, note.start, note.stop, alike=False) or self.told(*claim, note.start, note.stop))
            return ('orden', 'vecinas') if stands else ()
        ordered = self.orden(*claim)
        # with `sitio` it would not do: a formula has twins, with the same letters around (bench: 6,269 of 31,673 moved)
        says = self.letras(*claim), ordered, self.sitio(*claim, note.start, note.stop), \
            self.near and ordered and (self.vecinas(*claim, note.start, note.stop) or self.told(*claim, note.start, note.stop))
        return tuple(r for r, yes in zip(ROUTES, says) if yes)


def level(routes, silence: str) -> int:
    """How many routes carry a note; `NEEDED` demonstrate it. `routes`: the names of those that do."""
    return min(len(routes), NEEDED - 1) if silence == 'abbr.' and 'orden' not in routes else len(routes)


def kind(lemma: str, note) -> str:
    """The class of a note, as `collated._kind` names it."""
    if not note.reading:
        return 'inserts …pe…' if note.silence == 'abbr.' else 'omisión'
    if note.complete:
        return 'in full'
    return 'adición (inserts X)' if note.reading.startswith(lemma + ' ') else 'lectura'
