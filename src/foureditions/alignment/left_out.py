# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""left_out — what the two texts show and no note of the collation tells (Jorge, 2026-12-27: «Sí a todo, y anota también
los cambios de orden»).

The collation goes column by column, and says nothing on purpose in two cases where the edition does read otherwise:

- **a change of order**: one word comes out as missing here and as added there. Neither half is true, so both were
  withdrawn (`collate.transposed`, `_split_order`). The model book notes it («Ce inverts», pp. 98 and 325 of its text).
  Told whole it is true: `kulaputtassa dhammā ] dhammā kulaputtassa`;
- **words added up to five words from an abbreviation of the base** (`collate.NEAR_MARK`), or beside a silence.

Here the words of the base and of one witness are compared directly, once its notes are made, and a difference is told
only between neighbours that agree (`doubt`). What is told is a note like any other: its reliability is weighed later, by
its score or by the edition's text.

Two texts of repeated passages are easily paired one with another (MN 126, milk with butter). Hence the conditions: the
words beside it agree, the dozen beyond them are alike, and neither text has elsewhere what the other has here.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.left_out')

import re

from foureditions.alignment import sequences

ORDER_WORDS = 8         # the longest change of order told, in words
WORDS = 10              # the longest difference told
ORDER_BESIDE, BESIDE = 2, 3     # words that agree on each side
WIDE, LIKE = 12, 0.7    # how far around, and how much alike
STRANGE = 5             # so many words, none of them like one of the base's, are another passage's
MOVED = 7               # words around among which a word was moved, not added or omitted
#: No difference but the order is told in these books: the Paṭṭhāna is abbreviated on its own plan
ORDER_ONLY = ('Paṭṭh ',)
_NOT_A_WORD = re.compile(r'[ivxl]+|.|pe|pa|la|sa[ṅṃ]khittaṃ|.*(?:\d|qnull).*')
_ENDS = 'aāiīuūeoṃṅñnm'
#: Words of the editors, not of the text: the parts of the Yamaka's questions, and what a footnote leaves in the text
#: («pāṭhā dissanti», `readings are seen`; Ps 2.3, Sᵉ)
_EDITORS = re.compile(r'\b(?:paccanīka|anuloma)(?:puggal|okās)|\bpāṭh[āo] dissan?ti\b')
_V, _N = 'aāiīuūeo', 'ṃmnñṅṇ'


def _plain(word: str) -> str:
    from foureditions.apparatus import printed_text
    # `saññojana` is `saṃyojana`, for the collation as well
    return printed_text._plain(word.lower().replace('ṁ', 'ṃ').replace('ññ', 'ṃy'))


def differences(base: list, words: list) -> list:
    """`(a, b, c, d)`: the base's words `[a, b)` against the witness's `[c, d)`; both spelled plainly."""
    return [(a, b, c, d) for op, a, b, c, d in sequences.opcodes(base, words)
            if op != 'equal' and ''.join(base[a:b]) != ''.join(words[c:d])]


def orders(base: list, words: list, found: list) -> list:
    """The stretches that have the same words in another order, the least each, from the differences `found`."""
    out, i, n = [], 0, len(found)
    while i < n:
        hit = None
        for j in range(i, min(n, i + 5)):
            a, b, c, d = found[i][0], found[j][1], found[i][2], found[j][3]
            if b - a > ORDER_WORDS or d - c > ORDER_WORDS:
                break
            if b - a > 1 and b - a == d - c and sorted(base[a:b]) == sorted(words[c:d]) and base[a:b] != words[c:d]:
                hit = j
                break
        if hit is None:
            i += 1
            continue
        while base[a] == words[c]:
            a, c = a + 1, c + 1
        while base[b - 1] == words[d - 1]:
            b, d = b - 1, d - 1
        out.append((a, b, c, d))
        i = hit + 1
    return out


def _core(word: str) -> str:
    return re.sub(f'^[{_V}]', '', re.sub(f'[{_V}]?[ṃm]?$', '', word))


def joined(one: str, other: str) -> bool:
    """`na abhinandati` and `nābhinandati`: the same words joined or divided. Every word of the longer is there in the
    other, and only what a join changes is not the same; so `na karoti` is not `karoti`, nor `evampi`, `evaṃ`."""
    x, y = one.lower().replace('ṁ', 'ṃ').split(), other.lower().replace('ṁ', 'ṃ').split()
    if not x or not y:
        return False
    if _plain(''.join(x)) == _plain(''.join(y)):
        return True
    if len(x) < len(y):
        x, y = y, x
    if len(x) == len(y):
        return False
    core = [_core(w) for w in x]
    if not all(core):
        return False
    begins, ends = re.match(f'[{_V}]?', x[0])[0], re.search(f'[{_V}]?[ṃm]?$', x[-1])[0]
    text = _plain(''.join(y))
    vowel, nasal = '[aiueo]', '[ṃmnñṅ]'
    pattern = _plain(begins)
    for k, c in enumerate(core):
        # a nasal is spelled by what follows it, which a join changes
        # a consonant to join them only before a vowel: `etad avoca`, but not `cha disā`, `chadidisā`
        join = '' if not k else f'{vowel}{{0,2}}[ṃmnñṅyvdr]?{vowel}?' if x[k][0] in _V else f'{vowel}{{0,2}}{nasal}?'
        pattern += join + \
            re.sub('[ṃmnñṅ]', nasal, re.escape(re.sub(r'(.)\1', r'\1', _plain(c + 'a')[:-1])))
    return re.fullmatch(pattern + (re.sub('[ṃmnñṅ]', nasal, _plain('k' + ends)[1:]) if ends else ''), text) is not None


def _agree(one: list, other: list) -> int:
    n = 0
    while n < min(len(one), len(other)) and one[n] == other[n]:
        n += 1
    return n


def _within(few: list, many: str) -> bool:
    return f" {' '.join(few)} " in many


def doubt(base: list, words: list, texts: tuple, place: tuple, order: bool) -> str:
    """Why the difference at `place` is not told; '' if it is. `texts`: both, each as one string between spaces."""
    a, b, c, d = place
    if max(b - a, d - c) > WORDS:
        return 'larga'
    need = ORDER_BESIDE if order else BESIDE
    if _agree(base[max(0, a - need):a][::-1], words[max(0, c - need):c][::-1]) < need \
            or _agree(base[b:b + need], words[d:d + need]) < need:
        return 'vecinos distintos'
    for x, y in ((base[max(0, a - WIDE):a], words[max(0, c - WIDE):c]), (base[b:b + WIDE], words[d:d + WIDE])):
        if sequences.ratio(' '.join(x), ' '.join(y)) < LIKE:
            return 'contexto distinto'
    # an edition may have the two orders, each in its place (MN 65, Cᵉ): then only one of the two is found
    if (all if order else any)((_within(base[max(0, a - BESIDE):b + BESIDE], texts[1]),
                                _within(words[max(0, c - BESIDE):d + BESIDE], texts[0]))):
        return 'pasaje repetido'
    if order:
        return ''
    new, gone = set(words[c:d]) - set(base[a:b]), set(base[a:b]) - set(words[c:d])
    near, there = base[max(0, a - MOVED):a] + base[b:b + MOVED], words[max(0, c - MOVED):c] + words[d:d + MOVED]
    if any(near.count(w) > there.count(w) for w in new) or any(there.count(w) > near.count(w) for w in gone):
        return 'parte de un cambio de orden'
    return ''


def slides(words: list, start: int, end: int) -> tuple:
    """How far `[start, end)` may be moved and the rest still read the same. Of `laddhaṃ laddhaṃ` against `laddhaṃ` it is
    the first that is missing, or the second: one difference, not two."""
    lo, hi = start, end
    while start < end and lo > 0 and words[lo - 1] == words[lo - 1 + end - start]:
        lo -= 1
    while start < end and hi < len(words) and words[hi] == words[hi - end + start]:
        hi += 1
    return lo, hi


def cut_or_strange(lemma: list, reading: list) -> bool:
    """Whether what the witness has there is a number, a mark, a word it cuts short (`nis`), or another passage."""
    new, own = [w.lower() for w in reading if w not in lemma], [w.lower() for w in lemma]
    if any(w[-1] not in _ENDS and any(_plain(o).startswith(_plain(w)) and len(o) - len(w) > 2 for o in own) for w in new):
        return True                         # `saṃc sukk`, for `sañcetanikaṃ sukkavissaṭṭhiṃ`
    if lemma and len(reading) >= STRANGE and not any(sequences.ratio(o, w) >= 0.6 for o in own for w in new):
        return True                         # no word is like another: the text of another passage
    return any(_NOT_A_WORD.fullmatch(w) or len(w) < 4 and w[-1] not in _ENDS for w in new)


def no_reading(lemma: list, reading: list) -> bool:
    """`cut_or_strange`, or the same words joined or divided."""
    return cut_or_strange(lemma, reading) or bool(lemma and reading) and joined(' '.join(lemma), ' '.join(reading))


def left_out(base: list, words: list, base_marks, marks, notes: list, unit: str = '', label: bool = False,
             counts: dict = None) -> list:
    """What no note tells of one witness: `(a, b, c, d, whether it is a change of order)`. `base_marks`, `marks`: after
    which word each abbreviates. `notes`: the `(first, end)` its notes take of the base. `label`: words added are not
    told, for they are labels of its editors (Mᵉ)."""
    from foureditions.apparatus import printed_text
    plain, its = [_plain(w) for w in base], [_plain(w) for w in words]
    texts = tuple(f" {' '.join(x)} " for x in (plain, its))
    found = differences(plain, its)
    out, counts = [], {} if counts is None else counts

    def no(why):
        counts[why] = counts.get(why, 0) + 1

    def cut(place, beside):
        a, b, c, d = place
        return any(a - beside < m < b + beside for m in base_marks) or any(c - beside < m < d + beside for m in marks)

    def title(place):
        return printed_text.has_a_title(' '.join(base[place[0]:place[1]] + words[place[2]:place[3]]))
    for place in orders(plain, its, found):
        a, b = place[:2]
        why = 'junto a una marca' if cut(place, 0) else 'título' if title(place) \
            else 'otra nota lo cruza' if any(x < b and a < y and (x < a or y > b) for x, y in notes) \
            else doubt(plain, its, texts, place, True)
        if why:
            no(f'orden: {why}')
        else:
            out.append((*place, True))
    if unit.startswith(ORDER_ONLY):
        return out
    for place in found:
        a, b, c, d = place
        if any(x < b and a < y or a == b and x <= a <= y for x, y, *_ in out):
            continue
        first, last = slides(plain, a, b) if c == d else (a, b)
        if a == b:                              # words added hang from the word before them
            low, high = slides(its, c, d)
            first, last = max(0, a - (c - low) - 1), b + (high - d) + 1
        if any(x < last and first < y for x, y in notes):
            continue                                # told, or half told: its note stays as it is
        why = 'al borde' if not a or not c or b == len(base) else 'junto a una marca' if cut(place, 1) \
            else 'título' if title(place) \
            else 'rótulo' if label and a == b or _EDITORS.search(' '.join(base[a:b] + ['|'] + words[c:d]).lower()) \
            else 'no es lectura' if no_reading(base[a:b], words[c:d]) else doubt(plain, its, texts, place, False)
        if why:
            no(f'diferencia: {why}')
        else:
            out.append((*place, False))
    return sorted(out)


def paired(base: list, words: list, start: int, end: int, reading: str, near: tuple) -> bool:
    """Whether the two texts, compared directly, have at the base words `[start, end)` just what `reading` says, between
    neighbours that agree (`doubt`). `near`: the stretch of `words` where to look."""
    lo, hi = max(0, start - 5 * WIDE), min(len(base), end + 5 * WIDE)
    first, last = max(0, near[0]), min(len(words), near[1])
    plain, its = [_plain(w) for w in base[lo:hi]], [_plain(w) for w in words[first:last]]
    a, b = start - lo, end - lo
    said = reading.split()
    if a < end - start == 0 and said[:1] == base[start - 1:start]:
        said = said[1:]
    for place in differences(plain, its):
        x, y, c, d = place
        if y < a or x > b or x == y and not x == y == b and a < b:
            continue
        if (x, y) != (a, b):
            # words added hang from the word before them
            if not (x == y == b == a + 1 and said[:1] and _plain(said[0]) == plain[a]):
                return False
            said = said[1:]
        texts = tuple(f" {' '.join(map(_plain, t))} " for t in (base, words))
        return [w.lower() for w in words[first + c:first + d]] == [w.lower() for w in said] \
            and not no_reading(base[lo + x:lo + y], said) and not doubt(plain, its, texts, place, False)
    return False
