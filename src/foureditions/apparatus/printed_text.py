# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""printed_text — a reading set aside stands if, with the reliable ones beside it, it gives what the edition prints.

The base is rewritten around the note with what the witness's notes say, and the result is compared, letter by letter,
with the witness's own text at that place. The reading stands when nothing differs on the note and `MARGIN` letters on
each side (`collated.PRINTED_TEXT`).

What it shows is that the note tells the edition's digital text faithfully. A misprint of that text stands too, and the
rule says nothing of how well the words are paired inside the note.

Measured on the 23,317 places the new style owed and hid on 2026-12-26: 9,475 stand, of them 9,141 set aside for the
reasons the rule reaches. Of 1,843 false notes made with the readings of other places, 3 stand (0.2 %). Of 40 readings
drawn among those that stand and read one by one, none was false (up to 9 % could be, with 40).

The PTS of the Yamaka cuts most words short (`r.kh.`), and is compared paragraph by paragraph (`Paragraphs`): 236 of its
658 claims not proved stand. Of 6,528 false ones, 5 stand, and each is the edition's reading with another final nasal, or
better cut. Of 36 read one by one, none was false and 3 were badly shared out between two notes.

Two proofs were added the same day, for the readings hidden by mistake: `Printed.stands_together`, for those whose
neighbours are set aside too, and `Printed.stands_in_full`, for a passage the edition writes whole where the base
abbreviates. What was measured of each is in docs/rules.md, §9.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.printed_text')

import re

from foureditions.alignment import sequences

#: letters on each side of the note that must agree as well
MARGIN = 15
#: words of the base rewritten on each side of the note, to find its place in the witness
AROUND = 30
#: words of the witness read beyond the place that answers to those
BEYOND = 40
#: words of the base between two notes whose words may have been shared out badly
NEAR = 2

#: words of titles, labels, closings and countings: a reading that brings one, or takes one from the lemma, is left to
#: the rules on titles. Wide on purpose: it also keeps out readings with nothing wrong.
HEADING = re.compile(
    r'niṭṭhit|samatt[aoāṃ]|vagg[oaā]|nipāt|jātaka|sutta[ṃm]|uddān|nidāna|apadāna|mūlak|sikkhāpada|vār[oa]ṃ?$'
    r'|paṇṇāsak|dasama|navama|aṭṭhama|sattama|chaṭṭh|pañcama')
_NOT_A_LETTER = re.compile(r'[^a-zāīūṃṅñṇṭḍḷ0-9]')
_NASAL = re.compile(r'ṅ(?=[kg])|ñ(?=[cj])|ṇ(?=[ṭḍ])|n(?=[td])|m(?=[pb])')


def fold(text: str) -> str:
    """The letters of a text without its word divisions, the nasal before a consonant written in one way."""
    return _NASAL.sub('ṃ', _NOT_A_LETTER.sub('', text.lower().replace('ṁ', 'ṃ')))


def _alike(word: str) -> str:
    """A word as it is compared to find where the witness goes with the base."""
    word = word.lower().replace('ṁ', 'ṃ').replace('-', '').replace("'", '').replace('’', '').replace('ññ', 'ṃy')
    return re.sub(r'[mnṅ]$', 'ṃ', re.sub(r'ṃ([nm])', r'\1\1', word))


def window(text: str, sheets: dict, edition: str) -> tuple:
    """`(words, first, last)`: the words of a text of `collate.texts`, and which of them the collation compares: those
    between the borders of the unit's window (`collate._window_exception`), where it has one."""
    from foureditions.alignment import collate as co
    words = [w for token in str(text).split() for w in co._for_collation(token).split()]
    said = co._for_collation_words(co._with_origins(text, co._address_sheets(sheets, edition)))
    cut = co._window_exception(said, sheets, edition, {})
    if cut is None:
        return words, 0, len(words)
    said, cut = said.split(), cut.split()
    first = next((i for i, w in enumerate(said) if cut and w is cut[0]), None)
    last = first + len(cut) if cut else 0
    if first is None or [str(w) for w in said] != words or [str(w) for w in cut] != words[first:last]:
        raise ValueError(f'{(sheets or {}).get(co.UNIT_ID)}: the window of {edition} is not a run of its words')
    return words, first, last


def words_printed(texts: dict, sheets: dict, editions: dict) -> dict:
    """`{siglum: the words of its text the collation compares}`; `editions`: `{siglum: its key in the texts}`. An edition
    whose window cannot be placed is left out, and none of its readings stands."""
    from foureditions.alignment import collate as co
    out = {}
    for siglum, key in editions.items():
        text = texts.get(key)
        if not isinstance(text, str) or not text:
            continue
        if key == 'bjt':
            try:
                words, first, last = window(text, sheets, key)
            except ValueError:
                continue
            out[siglum] = words[first:last]
        else:
            out[siglum] = [w for token in str(text).split() for w in co._for_collation(token).split()]
    return out


class Paragraphs(list):
    """An edition collated paragraph by paragraph (`ee_apart`): `(first word of the base, the one after the last, the
    words printed for it, {which of them is cut short: how many letters it has})`."""


def paragraphs(unit: str, base: list) -> Paragraphs:
    """The PTS of a unit it abridges. A word cut short (`r.kh.`) is given as the word of the base it goes with, whose
    letters it has in their order; without one, it agrees with nothing."""
    from foureditions.alignment import ee_apart
    own, items = ee_apart.cells(unit, base)
    out = Paragraphs()
    for c in own:
        if len(c) == 4:
            its = items[c[2]:c[3]]
            words, short = ee_apart.words(base[c[0]:c[1]], its)
            out.append((c[0], c[1], [w.replace('°', '0') for w in words], {k: len(fold(its[k].word)) for k in short}))
    return out


def sections(unit: str, edition: str = 'pts') -> Paragraphs:
    """An edition of the Paṭṭhāna, section by section, by the steps of its own collation (`patthana_align`). A word cut
    short (`Naā 5`) is given as that of the base it goes with, and so is what the edition leaves out at a `…pe…`, of
    which it prints no letter; and a word the project takes for the same (`avyākata`) as the base has it."""
    from foureditions.alignment import patthana_align as pa, patthana_windows as pw
    out, at, siglum = Paragraphs(), 0, pa._engine().SIGLUM[edition]
    for s in pw.sections(unit):
        base = pw.text_of(s, 'vri').split()
        if 'ausente' in s[edition]:
            at += len(pa.prepare(base, 'vri').text)
            continue
        b, t, path = pa.align(base, list(pa.given(s, edition)[0]), edition)
        titles = pa.headings(s)
        words, short = [], {}
        for op in pa._printed(b, t, path, frozenset(k for k, raw in enumerate(b.raw) if raw in titles)):
            kind, p, q, u, v = op
            if kind in (pa.CUT_SHORT, pa.SKIPS):
                own = list(b.text[p:q])
                short.update((len(words) + k, 0) for k in range(len(own)))
                if kind == pa.CUT_SHORT and own:
                    short[len(words)] = len(fold(''.join(t.text[u:v])))
            elif kind == pa.SAME and pa._same(b, t, op, siglum):
                own = list(b.text[p:q])
            else:
                own = [w + '0' if k in t.cut else w for k, w in enumerate(t.text[u:v], u)]
            words += own
        out.append((at, at + len(b.text), words, short))
        at += len(b.text)
    return out


def of_a_title(lemma: str, reading: str) -> bool:
    """Whether what changes between lemma and reading has a word of a title, or the reading a digit."""
    return any(c.isdigit() for c in reading) or any(
        HEADING.search(w) for w in set(lemma.split()) ^ set(reading.split()))


def _differences(said: str, printed: str) -> tuple:
    """`(where in `said` it differs from `printed`, where in `printed` it begins, where it ends, the letter of `printed`
    each letter of `said` goes with)`: all of `said` against the stretch of `printed` most like it. An insertion counts
    where it falls between two letters."""
    import numpy as np
    n, m = len(said), len(printed)
    letters, at = np.array([ord(c) for c in printed]), np.arange(m + 1)
    table = np.zeros((n + 1, m + 1), np.int32)
    for i in range(1, n + 1):
        row = table[i - 1] + 1
        row[1:] = np.minimum(row[1:], table[i - 1, :-1] + (letters != ord(said[i - 1])))
        table[i] = np.minimum.accumulate(row - at) + at
    i, j = n, int(table[n].argmin())
    end, out, goes = j, [], [0] * n
    while i > 0:
        same = j > 0 and printed[j - 1] == said[i - 1]
        if j > 0 and table[i, j] == table[i - 1, j - 1] + (not same):
            if not same:
                out.append((i - 1, False))
            i, j = i - 1, j - 1
            goes[i] = j
        elif table[i, j] == table[i - 1, j] + 1:
            out.append((i - 1, False))
            i -= 1
        else:
            out.append((i, True))
            j -= 1
    return out, j, end, goes


def shared_out(base: list, start: int, end: int, reading: str, others: list) -> bool:
    """Whether the edition's words are shared out among this note and those near it (`NEAR` words of the base
    between two, at most) at the least cost: the letters each note changes, added up, are not more than those of
    the best pairing of the same words one by one."""
    from rapidfuzz.distance import Levenshtein
    chain = sorted([(start, end, reading)] + [o for o in others if o[1] <= start or o[0] >= end])
    i = j = chain.index((start, end, reading))
    while i > 0 and 0 <= chain[i][0] - chain[i - 1][1] <= NEAR and start - chain[i - 1][0] <= AROUND:
        i -= 1
    while j + 1 < len(chain) and 0 <= chain[j + 1][0] - chain[j][1] <= NEAR and chain[j + 1][1] - end <= AROUND:
        j += 1
    if i == j:
        return True
    cost, has, needs, at = 0, [], [], chain[i][0]
    for a, b, said in chain[i:j + 1]:
        own = [fold(w) for w in base[at:a]]
        lemma, new = [fold(w) for w in base[a:b]], [fold(w) for w in said.split()]
        cost += Levenshtein.distance(''.join(lemma), ''.join(new))
        has += own + lemma
        needs += own + new
        at = b
    row = [0]
    for w in needs:
        row.append(row[-1] + len(w))
    for x in has:
        new = [row[0] + len(x)]
        for k, w in enumerate(needs):
            new.append(min(row[k + 1] + len(x), new[k] + len(w), row[k] + Levenshtein.distance(x, w)))
        row = new
    return cost <= row[-1]


class Printed:
    """The text of a unit's witnesses against its base, to ask whether a reading stands."""

    def __init__(self, base: list, words: dict, short: dict | None = None):
        self.base, self.words, self.short = base, words, short or {}
        self._alike, self._runs = None, {}
        self._own = {s: [(a, b, Printed(base[a:b], {s: said}, cut)) for a, b, said, cut in w]
                     for s, w in words.items() if isinstance(w, Paragraphs)}

    def _seen(self, first: int, words: list) -> list:
        """How much of each letter of these words the edition prints: less than 1 in a word cut short."""
        out = []
        for k, w in enumerate(words, first):
            size = len(fold(w))
            out += [min(1.0, self.short[k] / max(1, size)) if k in self.short else 1.0] * size
        return out

    def _place(self, siglum: str, lo: int, hi: int) -> tuple:
        """The words of the witness that answer to the base words `[lo, hi)`."""
        runs = self._runs.get(siglum)
        if runs is None:
            if self._alike is None:
                self._alike = [_alike(w) for w in self.base]
            runs = self._runs[siglum] = [
                r for r in sequences.blocks(self._alike, [_alike(w) for w in self.words[siglum]]) if r[2]]
        first, last = 0, len(self.words[siglum])
        for a, b, size in runs:
            if a <= lo:
                first = b + min(lo - a, size)
            if a + size >= hi:
                last = b + max(hi - a, 0)
                break
        return first, max(first, last)

    def _part(self, siglum: str, start: int, end: int, others: list) -> tuple | None:
        """`(the paragraph that has the base words `[start, end)`, its first word, the `others` in it)`, of an
        edition compared by paragraphs; None if none has them."""
        for a, b, its in self._own[siglum]:
            if a <= start and end <= b:
                return its, a, [(x - a, y - a, said) for x, y, said in others if a <= x and y <= b]
        return None

    def _sides(self, start: int, end: int, others: list) -> tuple:
        """`(first word, the one after the last, the words before the note, those after it)`: `AROUND` words of the
        base on each side, with what the `others` say in them."""
        lo, hi = max(0, start - AROUND), min(len(self.base), end + AROUND)
        before, after, at = [], [], lo
        for a, b, said in sorted(others):
            if a >= at and b <= start:
                before += self.base[at:a] + [said]
                at = b
        before += self.base[at:start]
        at = end
        for a, b, said in sorted(others):
            if a >= at and b <= hi:
                after += self.base[at:a] + [said]
                at = b
        return lo, hi, before, after + self.base[at:hi]

    def stands_together(self, siglum: str, start: int, end: int, reading: str, others: list) -> bool:
        """`stands`, where some of the `others` are set aside too: they are proved together, for what the edition
        prints is given by all of them. Two things more are asked. The words are shared out among the notes at the
        least cost (`shared_out`); and the edition has not there the base's words as well, with the same others
        beside them, for then it is not known which of the two places is the note's."""
        if siglum in self._own:
            got = self._part(siglum, start, end, others)
            return got is not None and got[0].stands_together(siglum, start - got[1], end - got[1], reading, got[2])
        if not self.stands(siglum, start, end, reading, others) \
                or not shared_out(self.base, start, end, reading, others):
            return False
        lo, hi, before, after = self._sides(start, end, others)
        first, last = self._place(siglum, lo, hi)
        printed = fold(''.join(self.words[siglum][max(0, first - BEYOND):last + BEYOND]))
        left, right = ''.join(before), ''.join(after)
        kept = fold(left + ''.join(self.base[start:end]) + right)
        a = len(fold(left))
        b = a + len(fold(''.join(self.base[start:end])))
        return kept[max(0, a - MARGIN):b + MARGIN] not in printed

    def stands_in_full(self, siglum: str, start: int, end: int, reading: str, count: int, others: list) -> bool:
        """Whether the edition writes a passage of `count` words where the base, after the words `[start, end)`,
        abbreviates; `reading` is those words and the first of the passage. The edition has, letter by letter,
        `MARGIN` letters before the passage, its first words, and, `count` words after its beginning, `MARGIN`
        letters of what the base has after the mark."""
        if siglum in self._own:
            got = self._part(siglum, start, end, others)
            return got is not None and got[0].stands_in_full(siglum, start - got[1], end - got[1], reading, count,
                                                             got[2])
        words, marked = self.words.get(siglum), end - start
        said = reading.split()
        if not words or start < 0 or end > len(self.base) or not 0 < len(said) - marked <= count:
            return False
        lo, hi, before, after = self._sides(start, end, others)
        first, last = self._place(siglum, lo, hi)
        first, last = max(0, first - BEYOND), min(len(words), last + BEYOND + count)
        printed, at = fold(''.join(words[first:last])), {0: first}
        size = 0
        for k in range(first, last):
            size += len(fold(words[k]))
            at[size] = k + 1
        ends = {k: n for n, k in at.items()}
        left, head = fold(''.join(before) + ' '.join(said[:marked])), fold(' '.join(said[marked:]))
        right = fold(''.join(after))
        if len(left) < MARGIN or len(right) < MARGIN:
            return False
        left, right = left[-MARGIN:], right[:MARGIN]
        p = printed.find(left)
        while p >= 0:
            passage = at.get(p + MARGIN)
            if passage is not None and printed.startswith(head, p + MARGIN):
                upto = ends.get(passage + count)
                if upto is not None and printed.startswith(right, upto) and not self._cut(
                        words, first, p, p + MARGIN + len(head)) and not self._cut(words, first, upto, upto + MARGIN):
                    return True
            p = printed.find(left, p + 1)
        return False

    def _cut(self, words: list, first: int, a: int, b: int) -> bool:
        """Whether the letters `[a, b)`, counted from the word `first`, are of a word the edition cuts short."""
        size = 0
        for k in range(first, len(words) if self.short else 0):
            if size >= b:
                break
            size += len(fold(words[k]))
            if size > a and k in self.short:
                return True
        return False

    def stands(self, siglum: str, start: int, end: int, reading: str, others: list) -> bool:
        """Whether `reading` (empty: omitted) at the base words `[start, end)` gives, with the `others` of the witness,
        `(start, end, reading)`, what it prints. Not decided, and so no, where the unit's edge leaves less than
        `MARGIN` letters beside the note, unless the witness's text ends there as well."""
        if siglum in self._own:
            for a, b, its in self._own[siglum]:
                if a <= start and end <= b:
                    return its.stands(siglum, start - a, end - a, reading,
                                      [(x - a, y - a, said) for x, y, said in others if a <= x and y <= b])
            return False
        words = self.words.get(siglum)
        if not words or start < 0 or end > len(self.base):
            return False
        lo, hi = max(0, start - AROUND), min(len(self.base), end + AROUND)
        changes = [(start, end, reading)]
        for a, b, said in sorted(others):
            if a >= lo and b <= hi and not any(a < d and c < b for c, d, _ in changes):
                changes.append((a, b, said))
        before, after, at = [], [], lo
        side = before
        for a, b, said in sorted(changes, key=lambda x: x[:2]):
            side += self.base[at:a]
            if (a, b) == (start, end):
                side = after
            else:
                side.append(said)
            at = b
        side += self.base[at:hi]
        left, upto = fold(''.join(before)), fold(''.join(before) + reading)
        whole = fold(''.join(before) + reading + ''.join(after))
        first, last = self._place(siglum, lo, hi)
        first, last = max(0, first - BEYOND), last + BEYOND
        printed = fold(''.join(words[first:last]))
        low, high = len(left) - MARGIN, len(upto) + MARGIN
        if not whole or whole[max(0, low):high] not in printed:
            return False                        # quick: what must agree is not there at all
        differ, begins, ends, goes = _differences(whole, printed)
        if self.short:                          # the margin is of letters printed, not of those the base lends
            seen = self._seen(first, words[first:last])
            low, high = len(left), len(upto)
            for step in (-1, 1):
                got, i = 0.0, low - 1 if step < 0 else high
                while got < MARGIN - 1e-6 and 0 <= i < len(whole):
                    got, i = got + seen[goes[i]], i + step
                if got < MARGIN - 1e-6:         # the edge of the paragraph
                    i += step
                low, high = (i + 1, high) if step < 0 else (low, i)
        if any(low <= i < high or added and i == high for i, added in differ):
            return False
        if low < 0 and (first or begins):
            return False
        return high <= len(whole) or last >= len(words) and ends == len(printed)
