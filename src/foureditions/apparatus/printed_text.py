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
abbreviates. A third, for readings only, is for those beside an abbreviation or an edge: `Printed.stands_open`. What was
measured of each is in docs/rules.md, §9.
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
#: how much more than the least cost the notes may change, for their words to be well shared out, and where. Only in the
#: Vinaya: of 51 readings it let in elsewhere, in 1,300 units, some were badly paired (Ja 546, `negamā`)
OVER = 0.125
OVER_IN = ('Vin ',)
#: letters that must agree between the two sides, where one of them stops at an abbreviation or an edge (`stands_open`)
BOTH = 30
#: letters compared on each side, at most, to ask that
FAR = 60
#: with fewer letters than these on the side that stops, the reading must be like the lemma: `LIKE` of 100
BESIDE = 6
LIKE = 60
#: letters a reading beside an abbreviation may lack of its lemma; with more, some of the lemma is abbreviated there
SHORTER = 2

#: words of titles, labels, closings and countings: a reading that brings one, or takes one from the lemma, is left to
#: the rules on titles. Wide on purpose: it also keeps out readings with nothing wrong.
HEADING = re.compile(
    r'niṭṭhit|samatt[aoāṃ]|vagg[oaā]|nipāt|jātaka|sutta[ṃm]|uddān|nidāna|apadāna|mūlak|sikkhāpada|vār[oa]ṃ?$'
    r'|paṇṇāsak|dasama|navama|aṭṭhama|sattama|chaṭṭh|pañcama')
#: a word that names, numbers or closes a part of the text, besides those `collated._names` knows
_TITLE_WORD = re.compile(
    r'uddān|bhāṇavār|vagg(?:o|ā|assa)$|(?<!vi)nipāt(?:o|e|aṃ)$|paṇṇāsak|^niṭṭhit|^samatt[aoā]|peyyāl'
    r'|(?<!vi)saṃyutta(?:ṃ|ssa)$|(?:mūlak|bhājanīy)aṃ$|(?<!d)vār[oa]ṃ?$|kaṇḍ(?:aṃ|o)$'
    r'|(?:[drḷ]asam|īsatim|vīsam|tiṃsatim|tiṃsam|paññāsam)(?:aṃ|o|ā|a)$')
_NOT_A_LETTER = re.compile(r'[^a-zāīūṃṅñṇṭḍḷ0-9]')
_NASAL = re.compile(r'ṅ(?=[kg])|ñ(?=[cj])|ṇ(?=[ṭḍ])|n(?=[td])|m(?=[pb])')


_FINAL_NASAL = re.compile(r'[mnñṅ]$')
_CLOSES = re.compile(r'(?:ti|iti|nti|pi)$')
_PLAIN = str.maketrans('āīūṇḷṭḍṁ', 'aiunltdṃ')


def has_a_title(reading: str) -> bool:
    """Whether a word of it names a title, whatever its final nasal is (`diṭṭhisaṃyuttam`)."""
    return any(_TITLE_WORD.search(_FINAL_NASAL.sub('ṃ', w)) for w in reading.lower().split())


_PLAINLY = False


def fold(text: str) -> str:
    """The letters of a text without its word divisions, the nasal before a consonant written in one way; inside
    `plainly`, without what the editions write now one way now another as well."""
    text = _NASAL.sub('ṃ', _NOT_A_LETTER.sub('', text.lower().replace('ṁ', 'ṃ')))
    return _plain(text) if _PLAINLY else text


class plainly:
    """`with plainly():` compares the texts by `_plain` letters. The caller asks apart that the reading be the edition's,
    letter by letter (`Printed.prints`). For a `Printed` of its own: it keeps the letters it has once folded. A class,
    for what `contextlib` wraps is not compiled."""

    def __enter__(self):
        global _PLAINLY
        _PLAINLY = True

    def __exit__(self, *_):
        global _PLAINLY
        _PLAINLY = False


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


def marks_printed(texts: dict, sheets: dict, editions: dict, words: dict, base: list) -> dict:
    """`{siglum: before which of its words the edition prints an abbreviation mark}`, for the editions of `words`, and
    under `''` those of the base. Empty where the base's cannot be placed; an edition's own are left out likewise."""
    from foureditions.alignment import collate as co

    def places(text, first, size):
        out, n = set(), 0
        parts = co._PEYYALA.split(str(text))
        for k, part in enumerate(parts):
            n += len([w for token in part.split() for w in co._for_collation(token).split()])
            if k < len(parts) - 1:
                out.add(n - first)
        return out if size is None or n == size else None
    own = places(texts['vri'], 0, len(base))
    if own is None:
        return {}
    out = {'': own}
    for siglum, its in words.items():
        if isinstance(its, Paragraphs):
            continue
        key = editions[siglum]
        got = places(texts[key], window(texts[key], sheets, key)[1], None) if key == 'bjt' \
            else places(texts[key], 0, len(its))
        if got is not None:
            out[siglum] = got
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


def titles_alone(lemma: str, reading: str, names) -> bool:
    """Whether, the titles, closings and ordinals taken away, one of the two has no text left or both have the same.
    `names`: whether a word is one of those (`collated._names`)."""
    def text(words):
        words = [_FINAL_NASAL.sub('ṃ', w) for w in words.split()]
        return fold(''.join(w for w in words if not _TITLE_WORD.search(w) and not names(w)))
    a, b = text(lemma), text(reading)
    return not a or not b or a == b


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


def _plain(text: str) -> str:
    """Letters without what the editions write now one way now another: length, dots, doubling, nasals, `by`/`vy`."""
    text = text.lower().replace('by', 'vy').translate(_PLAIN)
    text = _FINAL_NASAL.sub('ṃ', re.sub(r'[ṅñnm](?=[^aeiou])', 'ṃ', text))
    return re.sub(r'([kgcjtdpbmnylrsvṃ])\1+', r'\1', text)


#: words around among which a word is taken for moved, not for omitted (`Printed.moves`)
MOVED = 7


def _in_whole_words(words: list, reading: str) -> bool:
    def one(w):
        return _FINAL_NASAL.sub('ṃ', w.lower().replace('ṁ', 'ṃ'))
    words, want = [_NASAL.sub('ṃ', one(w)) for w in words], _NASAL.sub('ṃ', ''.join(one(w) for w in reading.split()))
    if not want:
        return True
    for i in range(len(words)):
        got = ''
        for w in words[i:]:
            got = _NASAL.sub('ṃ', got + w)
            if len(got) >= len(want):
                break
        if got == want:
            return True
    return False


def shared_out(base: list, start: int, end: int, reading: str, others: list, over: float = 0.0) -> bool:
    """Whether the edition's words are shared out among this note and those near it (`NEAR` words of the base
    between two, at most) at the least cost: the letters each note changes, added up, are not more than those of
    the best pairing of the same words one by one.

    With `over`, that much more of it is let pass where no word is in another note's place (`_misplaced`): `na vācato`,
    `paṭhamapārājike` beside an omission costs more than its words one by one, and is what the edition has."""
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
    return cost <= row[-1] or cost <= row[-1] * (1 + over) and not _misplaced(
        [(base[a:b], said.split()) for a, b, said in chain[i:j + 1]])


def _misplaced(notes: list) -> bool:
    """Whether a word of a reading is like one of another note's lemma, more than any of its own, or is in the reading of
    another note too: `dhutatthāya` omitted, and `dhūtattāya` for `vīriyārambhāya` a few words on."""
    from rapidfuzz import fuzz
    lemmas, said = ([[_plain(w) for w in x[k]] for x in notes] for k in (0, 1))
    for k, words in enumerate(said):
        for w in words:
            own = max([fuzz.ratio(w, v) for v in lemmas[k]], default=0)
            if any(m != k and (own < 100 and w in said[m] or any(fuzz.ratio(w, v) >= max(LIKE, own + 0.01) for v in lemmas[m]))
                   for m in range(len(notes))):
                return True
    return False


class Printed:
    """The text of a unit's witnesses against its base, to ask whether a reading stands."""

    def __init__(self, base: list, words: dict, short: dict | None = None, marks: dict | None = None,
                 over: float = 0.0):
        self.over = over                # what `shared_out` lets pass
        self.base, self.words, self.short, self.marks = base, words, short or {}, marks or {}
        self._folded = {}
        self._alike, self._runs = None, {}
        self._own = {s: [(a, b, Printed(base[a:b], {s: said}, cut)) for a, b, said, cut in w]
                     for s, w in words.items() if isinstance(w, Paragraphs)}

    def anew(self) -> Printed:
        """The same texts with no letters kept, to be compared by others (`plainly`)."""
        other = Printed(self.base, self.words, self.short, self.marks, self.over)
        other._alike, other._runs = self._alike, self._runs
        return other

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
                or not shared_out(self.base, start, end, reading, others, self.over):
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

    def near(self, siglum: str, start: int, end: int, beyond: int) -> tuple | None:
        """The stretch of the edition's words that goes with the base words `[start, end)` and `beyond` more on each
        side; None where it is compared by parts."""
        if siglum in self._own or not self.words.get(siglum):
            return None
        first, last = self._place(siglum, max(0, start - beyond), min(len(self.base), end + beyond))
        return max(0, first - BEYOND), min(len(self.words[siglum]), last + BEYOND)

    def prints(self, siglum: str, start: int, end: int, reading: str) -> bool:
        """Whether whole words of the edition near the place are `reading`, letter by letter but for a final nasal."""
        if siglum in self._own:
            got = self._part(siglum, start, end, [])
            return got is not None and _in_whole_words(got[0].words[siglum], reading)
        near = self.near(siglum, start, end, 3)
        return near is not None and _in_whole_words(self.words[siglum][near[0]:near[1]], reading)

    def moves(self, siglum: str, start: int, end: int, reading: str) -> bool:
        """Whether a word that the note takes away stands in the edition a few words off: a change of order."""
        if siglum in self._own or not self.words.get(siglum):
            return False
        lemma, said = self.base[start:end], reading.split()
        if len(lemma) == len(said):
            return False
        first, last = self._place(siglum, max(0, start - MOVED), min(len(self.base), end + MOVED))
        there = [_plain(w) for w in self.words[siglum][max(0, first):last]]
        here = [_plain(w) for w in self.base[max(0, start - MOVED):end + MOVED]]
        gone = {_plain(w) for w in lemma} - {_plain(w) for w in said}
        return any(there.count(w) >= here.count(w) for w in gone)

    def _letters(self, siglum: str, nasals: bool) -> list:
        """The letters of each word of an edition (`''`: the base); with `nasals`, the final one in one way."""
        got = self._folded.get((siglum, nasals))
        if got is None:
            words = self.words[siglum] if siglum else self.base
            got = self._folded[siglum, nasals] = [fold(_FINAL_NASAL.sub('ṃ', w) if nasals else w) for w in words]
        return got

    def _said_from(self, at: int, step: int, others: list, stops: set, nasals: bool) -> tuple:
        """`(letters, why they stop, [(at which letter it begins, note)])`: what the base, with the `others`, says from
        the place `at` on (`step` 1) or back (-1, the letters backwards), up to `FAR` letters (`'whole'`), an
        abbreviation of the base or the unit's edge (`'edge'`), or one of the witness (`'mark'`)."""
        base, marks = self._letters('', nasals), self.marks['']
        by_place = {(o[0] if step > 0 else o[1]): o for o in others}
        out, leant = '', []
        while len(out) < FAR:
            if at in marks or at in stops or at >= len(base) and step > 0 or at <= 0 and step < 0:
                return out, 'mark' if at in stops else 'edge', leant
            note = by_place.get(at)
            if note is not None:
                leant.append((len(out), note))
                said = ''.join(fold(_FINAL_NASAL.sub('ṃ', w) if nasals else w) for w in note[2].split())
                at = note[1] if step > 0 else note[0]
            else:
                said = base[at if step > 0 else at - 1]
                at += step
            out += said if step > 0 else said[::-1]
        return out, 'whole', leant

    def _agree(self, siglum: str, at: int, step: int, wanted: str, stops: str, nasals: bool) -> tuple:
        """`(how many letters of `wanted` the edition has from its word `at` on, or back, why no more)`: `'whole'`, with
        `MARGIN` of them at least or all; `'mark'`, an abbreviation of the edition; `'edge'`, the end of either text or
        an abbreviation of the base; `''`, they differ. With all of them, it is why these stop (`stops`)."""
        words, marks, n = self._letters(siglum, nasals), self.marks[siglum], 0
        while n < len(wanted):
            if at in marks:
                return n, 'mark'
            if at >= len(words) and step > 0 or at <= 0 and step < 0:
                return n, 'edge'
            its = words[at if step > 0 else at - 1]
            for letter in its if step > 0 else reversed(its):
                if n >= len(wanted):
                    return n, stops
                if wanted[n] != letter:
                    return n, 'whole' if n >= MARGIN else ''
                n += 1
            at += step
        return n, 'mark' if not wanted and at in marks else stops

    def _like(self, start: int, end: int, reading: str, sides: tuple) -> bool:
        """Whether a reading beside an abbreviation or an edge may be the lemma's. With fewer than `BESIDE` letters
        there, it must be like it and not be a word the base has beside the note. And it is neither the lemma cut
        short, nor, close to the abbreviation, some of its words: the edition abbreviates the rest."""
        from rapidfuzz import fuzz
        lemma, its = _plain(''.join(self.base[start:end])), _plain(''.join(reading.split()))
        near = (self.base[max(0, start - 3):start], self.base[end:end + 3])
        fewer = len(reading.split()) < end - start
        for k, (n, why) in enumerate(sides):
            if why == 'mark' and len(its) < len(lemma) - SHORTER and (
                    lemma.startswith(its) or fewer and n < MARGIN):
                return False
            if why == 'whole' or n >= BESIDE:
                continue
            if fuzz.ratio(lemma, its) < LIKE or any(_plain(w) == its for w in near[k]):
                return False
            if why == 'mark' and len(its) < len(lemma) and (lemma.startswith(its) if k else lemma.endswith(its)):
                return False
        return True

    def _found_open(self, siglum: str, start: int, end: int, reading: str, left: tuple, right: tuple,
                    nasals: bool) -> tuple | None:
        """The most letters that agree on each side of `reading`, wherever the edition has it near the place."""
        words = self.words[siglum]
        letters, marks, sought = self._letters(siglum, False), self.marks[siglum], fold(''.join(reading.split()))
        first, last = self._place(siglum, max(0, start - AROUND), min(len(self.base), end + AROUND))
        first, last = max(0, first - BEYOND), min(len(words), last + BEYOND)
        best = None
        for i in range(first, last if sought else 0):
            if letters[i] and sought[:len(letters[i]) - 1] != letters[i][:-1]:
                continue
            j, has = i, ''
            while j < last and len(has) < len(sought) and not (j > i and j in marks):
                j += 1
                has = fold(''.join(words[i:j]))
            if has != sought:
                continue
            a, before = self._agree(siglum, i, -1, left[0], left[1], nasals)
            b, after = self._agree(siglum, j, 1, right[0], right[1], nasals)
            if not before or not after or before == after == 'whole' or a + b < BOTH \
                    or not self._like(start, end, reading, ((a, before), (b, after))):
                continue
            if after != 'whole' and not b and j < len(words) and j not in marks and _CLOSES.fullmatch(words[j]) \
                    and not reading.endswith('ti'):
                continue                        # «vadāmī | ti»: the edition's word goes on
            if best is None or a + b > sum(best):
                best = a, b
        return best

    def stands_open(self, siglum: str, start: int, end: int, reading: str, others: list, stops: list) -> list | None:
        """Whether a reading stands beside an abbreviation, of the base or the edition, or at the end of either text,
        where one side has not its `MARGIN` letters: what is lacking there the other gives, `BOTH` letters between
        the two. `stops`: the notes `(start, end, …)` where only the witness abbreviates. As in `stands_together`, the
        edition must not have there the base's words too, and the words be well shared out.

        It gives the `others` leant on, which the caller must know to be proved; None if it does not stand. Never of an
        omission: beside an abbreviation, a word not there is nearly always one abbreviated."""
        if not reading or siglum not in self.marks or '' not in self.marks or start < 0 or end > len(self.base):
            return None
        apart = [o for o in others if o[1] <= start or o[0] >= end]
        lemma = ' '.join(self.base[start:end])
        for nasals in (False, True):
            left = self._said_from(start, -1, apart, {b for _, b, _ in stops}, nasals)
            right = self._said_from(end, 1, apart, {a for a, _, _ in stops}, nasals)
            got = self._found_open(siglum, start, end, reading, left, right, nasals)
            if got is None:
                continue
            if self._found_open(siglum, start, end, lemma, left, right, nasals) is None \
                    and shared_out(self.base, start, end, reading, apart):
                return [o for side, n in ((left, got[0]), (right, got[1])) for begins, o in side[2] if begins < n]
        return None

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
