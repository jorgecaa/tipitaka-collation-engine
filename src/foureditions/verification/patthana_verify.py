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

ROUTES = ('letras', 'orden', 'sitio')
NEEDED = 2
PAD = 2                  # words over the edges of a cell where the neighbours may be
NEIGHBOURS = 4           # words from the lemma where an aligned one is looked for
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

    def __init__(self, base: list, other: list, edition: str):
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
        order = self.order
        left = next((i for i in range(a - 1, a - 2 - NEIGHBOURS, -1) if i in order), None)
        right = next((i for i in range(b, b + 1 + NEIGHBOURS) if i in order), None)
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

    def routes(self, note) -> tuple:
        """The routes that carry a note of `patthana_align.collate`."""
        if note.complete:
            return ()
        claim = (note.first, note.end, note.reading, note.silence)
        says = self.letras(*claim), self.orden(*claim), self.sitio(*claim, note.start, note.stop)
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
