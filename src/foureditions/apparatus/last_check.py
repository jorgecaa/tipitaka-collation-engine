# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""last_check — **the last check of a unit's notes** (Jorge, 28 December 2026: «necesitamos detectar agresivamente las lecturas
falsas que pasen a nuevo estilo»). Once every rule has spoken, the base with the notes of an edition is set against
the text of that edition. It only sets aside, never lets in. A note goes when

1. **with the notes beside it, it changes nothing** (`cancelling`): one adds `vedanā`, the next gives `khandho` for
   `vedanākkhandho`, and together they are the base again;
2. **without it the edition is better explained** (`worse`), in every stretch asked, short and long: a word told twice,
   in its own note and in the one of a change of order. Alone, or with the notes next to it;
3. **the edition prints the phrase as it is without it** (`printed`): the PTS's page of SN 22.14 has SN 22.12 as well,
   and the note took its words from there, but «vedanā anattā saññā anattā» stands on that page too;
4. **the words it adds hold the opening of a sutta** (`crossing`), of this one again or of one beside: the note ran on
   into the next («…ti. cattārome bhikkhave jhāyī», SN 34.2, Eᵉ).

Absences side by side are asked together however many they are (`chained`): six of SN 35.33 (Cᵉ), all printed.

Letters are compared without length, dots, doubling or kind of nasal: what only these change is not judged.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.last_check')

import bisect
import functools
import re

from rapidfuzz.distance import Levenshtein

_NASALS = re.compile('[ṃṁŋṅñṇnm]+')
_DOUBLED = re.compile(r'([^aiueo])\1+')
_PLAIN = str.maketrans('āīūṭḍḷ', 'aiutdl')
_NOT_LETTER = re.compile(r'[^\w]')
#: letters a stretch has to have, to say where a place of the base is in the edition
ANCHORS = (18, 30, 50)
#: how far from the note such a stretch is looked for, in letters
FAR = 60
#: words on each side of the note in the stretches compared; 0, the nearest that can be placed
WIDTHS = (0, 12, 25, 45, 80)
#: letters of the longest stretch compared
LONGEST = 6000
#: notes side by side that are asked together
TOGETHER = 3
#: words between the first and the last of the notes that cancel out
SPAN = 120
#: how much longer than the unit an edition's text is when it has others beside it: the place then proves nothing
WITH_OTHERS = 1.25
#: letters of the edition, at most, that the base with the other notes leaves unexplained in the nearest stretch
LEFT_OVER = 2
#: letters on each side of the note in the phrase looked for, and both together at least
BESIDE, BOTH = 20, 30
#: words between one absence of a chain and the next, the most absences asked together, and the letters they need
LINK, CHAIN, ENOUGH = 12, 8, 8
#: an opening: its letters at least, its words at most, and how many words before it may be the title
OPENING, OPENING_WORDS, TITLE_WORDS = 22, 8, 4
#: what stands before the first words of a sutta: its title, its number, where it was given
_BEFORE_IT_OPENS = re.compile(r'sutt|nidān|sāvatth|vagg|peyyāl|dasakaṃ|'
                              r'^(?:paṭham|dutiy|tatiy|catutth|pañcam|chaṭṭh|sattam|aṭṭham|navam|dasam)')
#: words a note adds at least to be asked whether it crosses into another sutta, and words of the base before it
ADDED, WELL_IN = 4, 6
#: words of the base between a note that crosses and the one that goes on
NEXT = 1

@functools.lru_cache(maxsize=1 << 17)
def letters(word: str, long_vowels: bool = False) -> str:
    w = _NASALS.sub('ṃ', _NOT_LETTER.sub('', word.lower()).replace('ññ', 'ṃ').replace('ṃy', 'ṃ'))
    return _DOUBLED.sub(r'\1', w if long_vowels else w.translate(_PLAIN))

def joined(words) -> tuple:
    """`(the letters of the words, where each word begins)`, with one letter for two alike at a join."""
    out, at, n, last = [], [0], 0, ''
    for w in words:
        f = letters(w)
        if f and f[0] == last and last not in 'aiueo':
            f = f[1:]
        if f:
            last = f[-1]
        out.append(f)
        n += len(f)
        at.append(n)
    return ''.join(out), at

def _places(part: str, text: str, most: int = 200) -> list:
    found, i = [], text.find(part)
    while i >= 0 and len(found) <= most:
        found.append(i)
        i = text.find(part, i + 1)
    return found

@functools.lru_cache(maxsize=4)
def _beside(unit: str) -> str:
    """The letters of the base of the units before and after."""
    from foureditions.alignment import collate as co
    return ' '.join(joined(co._neighbour_words(unit, step))[0] for step in (-3, -2, -1, 1, 2, 3)) if unit else ''


def opening(words) -> str:
    """The letters of the first words of a sutta, without its title; empty if they are too few, or the opening of all."""
    i = 0
    while i < min(TITLE_WORDS, len(words)) and _BEFORE_IT_OPENS.search(words[i]):
        i += 1
    n, found = i, ''
    while n < min(len(words), i + OPENING_WORDS) and len(found) < OPENING:
        n += 1
        found = joined(words[i:n])[0]
    return found if len(found) >= OPENING and not found.startswith(joined(['evaṃ', 'me', 'sutaṃ'])[0]) else ''


@functools.lru_cache(maxsize=4)
def _openings_beside(unit: str) -> tuple:
    """The openings of the two units before and the two after."""
    from foureditions.alignment import collate as co
    return tuple(filter(None, (opening(co._neighbour_words(unit, step)) for step in (-2, -1, 1, 2)))) if unit else ()


class Check:
    """A unit's base and the text of one edition. A claim is `(first word of the base, the one after its last, the
    words of the edition, its key)`."""

    def __init__(self, base: list, words: list, claims: list, unit: str = ''):
        self.base = base
        self.claims = sorted(claims, key=lambda c: (c[0], c[1]))
        self.mine, self.at = joined(base)
        self.its, self.unit = joined(words)[0], unit
        self.all = self._told(0, len(base), self._apart(self.claims))[0]
        self.others = len(self.its) >= WITH_OTHERS * len(self.mine)
        self._seen, self._anchors = {}, {}

    @staticmethod
    def _apart(claims: list) -> list:
        """The claims, without those on words another has already."""
        out, end = [], -1
        for c in claims:
            if c[0] >= end:
                out.append(c)
                end = c[1]
        return out

    def _told(self, first: int, last: int, claims: list) -> tuple:
        out, i = [], first
        for a, b, said, *_ in claims:
            if a < i or b > last:
                continue
            out += self.base[i:a] + list(said)
            i = b
        return joined(out + self.base[i:last])

    def _same(self, part: str, p: int):
        """Where the edition has what the base has at `p`: once in both, or as many times in both and in order."""
        got = self._seen.get(part)
        if got is None:
            got = self._seen[part] = (_places(part, self.mine), _places(part, self.its))
        here, there = got
        if len(here) != len(there) or len(here) > 200:
            return None
        i = bisect.bisect_left(here, p)
        return (there[i], len(here) == 1) if i < len(here) and here[i] == p else None

    def anchor(self, i: int, before: bool):
        """The nearest stretch before, or after, the word `i` that settles its place: `(word, letter)`."""
        if (i, before) in self._anchors:
            return self._anchors[i, before]
        found = second = None
        j, start = i, self.at[i]
        while 0 <= j <= len(self.base) and abs(self.at[j] - start) <= FAR and not found:
            p = self.at[j]
            for k in ANCHORS:
                part = self.mine[p - k:p] if before and p >= k else '' if before else self.mine[p:p + k]
                if len(part) < k:
                    break
                got = self._same(part, p - k if before else p)
                if got:
                    here = (j, got[0] + k if before else got[0])
                    if got[1]:
                        found = here
                        break
                    second = second or here
                elif not self._seen[part][1]:
                    break
            j += -1 if before else 1
        self._anchors[i, before] = found = found or second
        return found

    def stretch(self, a: int, b: int, width: int):
        """`(first word, last word, the letters of the edition there)`: a word more on each side, for a letter
        may be shared at the join."""
        i, j = max(0, a - width), min(len(self.base), b + width)
        left = self.anchor(i, True) if i else None
        right = self.anchor(j, False) if j < len(self.base) else None
        if (i or not width) and not left or (j < len(self.base) or not width) and not right:
            return None
        left, right = left or (0, 0), right or (len(self.base), len(self.its))
        if not 0 <= right[1] - left[1] <= LONGEST:
            return None
        lo, hi = max(0, left[0] - 1), min(len(self.base), right[0] + 1)
        return lo, hi, self.its[max(0, left[1] - self.at[left[0]] + self.at[lo]):
                                right[1] + self.at[hi] - self.at[right[0]]]

    def _whole(self, group: list, others: list, width: int):
        """The stretch around these claims, with the ones beside them whole: what one tells may be shared out with the
        next («catūha ca pañcāha» and «pakkhadasānaṃ», Vin VI.89)."""
        a, b = group[0][0], group[-1][1]
        for c in reversed(others):
            if c[0] < a <= c[1] + 2:
                a = c[0]
        for c in others:
            if c[0] - 2 <= b < c[1]:
                b = c[1]
        return self.stretch(a, b, width)

    def worse(self, group: list, others: list) -> list | None:
        """In each stretch, how far the edition is from the base with all the claims and without `group`; None if
        in one of them it is not farther with it."""
        out = []
        for width in WIDTHS:
            got = self._whole(group, others, width)
            if got is None:
                continue
            lo, hi, there = got
            near = [c for c in others if c[1] > lo - 1 and c[0] < hi + 1]
            without = self._told(lo, hi, self._apart(near))[0]
            told = self._told(lo, hi, self._apart(sorted(near + group, key=lambda c: (c[0], c[1]))))[0]
            less = Levenshtein.distance(without, there, score_cutoff=None if out else LEFT_OVER)
            if not out and less > LEFT_OVER:
                return None
            far = Levenshtein.distance(told, there)
            if far <= less:
                return None
            out.append((width, far, less, len(there)))
        return out or None

    def printed(self, claim, claims: list, short: bool = False) -> bool:
        """Whether the edition has, at the place of the claim, the phrase as the base has it, or as it is with the
        notes beside it, and not the phrase the claim makes. Only a phrase that the base has once: of a formula it may
        be another time. Where its text has the units beside as well the place is not known, and the claim has to be
        what one of those, and not this one, has in the base. `short`: with half the letters on each side."""
        a, b = claim[0], claim[1]
        beside, both = (BESIDE // 2, BOTH // 2) if short else (BESIDE, BOTH)
        if self.mine.count(self.mine[max(0, self.at[a] - beside):self.at[b] + beside]) != 1:
            return False
        lo, hi, before, after = self._near(claim, claims)
        said = self._said(claim, claims, beside)
        if self.others:
            if said in self.mine or said not in _beside(self.unit):
                return False
            there = self.its
        else:
            where = self.stretch(a, b, 12)
            if where is None or said in where[2]:
                return False
            there = where[2]
        for left, right in (((), ()), (before, after)) if before or after else (((), ()),):
            text, first, last = self._around(lo, a, b, hi, left, [], right)
            start, end = max(0, first - beside), min(len(text), last + beside)
            part = text[start:end]
            if first - start + end - last >= both and part in there and part not in self.all:
                return self.others or not self.nearer(claim, claims)
        return False

    def nearer(self, claim, claims: list) -> bool:
        """Whether the claim brings the base nearer to the edition, in the nearest stretch or in the next."""
        for width in WIDTHS[:2]:
            others = [c for c in claims if c is not claim]
            got = self._whole([claim], others, width)
            if got:
                far, less = self._distances([claim], others, got)
                if far < less:
                    return True
        return False

    def _distances(self, group: list, others: list, stretch: tuple) -> tuple:
        lo, hi, there = stretch
        near = [c for c in others if c[1] > lo - 1 and c[0] < hi + 1]
        told = self._told(lo, hi, self._apart(sorted(near + group, key=lambda c: (c[0], c[1]))))[0]
        return Levenshtein.distance(told, there), Levenshtein.distance(self._told(lo, hi, self._apart(near))[0], there)

    def _near(self, claim, claims: list) -> tuple:
        lo, hi = max(0, claim[0] - BESIDE), min(len(self.base), claim[1] + BESIDE)
        return (lo, hi, [c for c in claims if lo <= c[0] and c[1] <= claim[0] and c is not claim],
                [c for c in claims if claim[1] <= c[0] and c[1] <= hi and c is not claim])

    def _said(self, claim, claims: list, beside: int) -> str:
        """The phrase the claim makes, with `beside` letters on each side."""
        lo, hi, before, after = self._near(claim, claims)
        text, first, last = self._around(lo, claim[0], claim[1], hi, before, [claim], after)
        return text[max(0, first - beside):last + beside]

    def _around(self, lo: int, a: int, b: int, hi: int, before, claim, after) -> tuple:
        """`(the letters of the base words `[lo, hi)` with these notes, where the words `[a, b)` begin, and end)`."""
        return (self._told(lo, hi, [*before, *claim, *after])[0], len(self._told(lo, a, before)[0]),
                len(self._told(lo, b, [*before, *claim])[0]))

    def spelling(self, claim) -> bool:
        return joined(self.base[claim[0]:claim[1]])[0] == joined(claim[2])[0]

    def cancelling(self) -> list:
        """`[(keys, whether a long vowel is all they change)]`: the claims that together are the base."""
        real, out, i = [c for c in self._apart(self.claims) if not self.spelling(c)], [], 0
        while i < len(real):
            for m in range(2, TOGETHER + 1):
                group = real[i:i + m]
                if len(group) < m or group[-1][1] - group[0][0] > SPAN:
                    break
                said, k = [], group[0][0]
                for a, b, words, *_ in group:
                    said += self.base[k:a] + list(words)
                    k = b
                mine = self.base[group[0][0]:group[-1][1]]
                if letters(''.join(mine)) == letters(''.join(said)):
                    out.append(([c[3] for c in group],
                                letters(''.join(mine), True) != letters(''.join(said), True)))
                    i += m - 1
                    break
            i += 1
        return out

    def chained(self, left: list) -> dict:
        """`{key: (how far in each stretch, how many together)}`: absences side by side whose words the edition has. With
        them the stretch is farther by half their letters at least, and what is left unexplained without them has to be
        the less the smaller that gain is: an edition that abbreviates there as well proves nothing (MN 25, Cᵉ)."""
        out, i = {}, 0
        while i < len(left):
            j = i
            if not left[i][2]:
                while j + 1 < len(left) and not left[j + 1][2] and left[j + 1][0] - left[j][1] <= LINK:
                    j += 1
            for size, first in ((m, f) for m in range(min(j - i + 1, CHAIN), 1, -1) for f in range(i, j - m + 2)):
                group = left[first:first + size]
                how = self._without(group, left[:first] + left[first + size:])
                if how:
                    out.update((c[3], (how, size)) for c in group)
                    break
            i = j + 1
        return out

    def _without(self, group: list, others: list) -> list | None:
        size, how = sum(self.at[c[1]] - self.at[c[0]] for c in group), []
        if size < ENOUGH:
            return None
        for width in WIDTHS:
            got = self._whole(group, others, width)
            if got is None:
                continue
            far, less = self._distances(group, others, got)
            if far - less < size / 2 or not how and 2 * less * size > (far - less) * len(got[2]):
                return None
            how.append((width, far, less, len(got[2])))
        return how or None

    def crossing(self) -> list:
        """The keys of the notes whose added words hold the opening of this sutta or of one beside, which the base has
        only where this one opens, and of those beside them that add as much."""
        long = [c for c in self.claims if c[0] > WELL_IN and len(c[2]) - (c[1] - c[0]) >= ADDED]
        if not long:
            return []
        own = opening(self.base) if not re.search(r'\d-\d', self.unit) else ''       # suttas 20 to 27 in one unit
        openings = [x for x in _openings_beside(self.unit) if x not in self.mine]
        openings += [own] if own and self.mine.count(own) == 1 else []
        out = [c for c in long if (said := joined(c[2])[0]) and
               any(x in said and x not in self.mine[self.at[c[0]]:self.at[c[1]]] for x in openings)]
        # what the note beside goes on with is of that sutta too (AN 6.5, SN 34.19, Eᵉ)
        for way in (1, -1):
            for c in long[::way]:
                if c not in out and any(0 <= (c[0] - x[1] if way > 0 else x[0] - c[1]) <= NEXT for x in out):
                    out.append(c)
        return [c[3] for c in out]

    def false(self) -> tuple:
        """`({key: (how far in each stretch, how many notes together)}, the claims that cancel out)`."""
        cancel = self.cancelling()
        gone = {k for keys, _ in cancel for k in keys}
        left = [c for c in self._apart(self.claims) if c[3] not in gone]
        out, i = {}, 0
        for c in left:
            if not self.spelling(c) and self.printed(c, left):
                out[c[3]] = (None, 0)
        if out and self.others:
            for c in left:
                if c[3] not in out and not self.spelling(c) and self.printed(c, left, True):
                    out[c[3]] = (None, 0)
        left = [c for c in left if c[3] not in out]
        while i < len(left):
            best = None if self.spelling(left[i]) or self.others and self._said(left[i], left, BESIDE) in self.its \
                else self._worst(left, i)
            if best is None:
                i += 1
                continue
            group, how = best
            group = [c for c in group if not self.spelling(c) and (self.others or not self.nearer(c, left))]
            if not group:
                i += 1
                continue
            for c in group:
                out[c[3]] = (how, len(group))
            left = [c for c in left if c[3] not in out]
            i = max(0, i - TOGETHER)
        out.update(self.chained(left))
        return out, cancel

    def _worst(self, left: list, i: int):
        """The fewest notes with the one at `i` without which the edition is better explained in every stretch."""
        for m in range(1, TOGETHER + 1):
            best = None
            for first in range(max(0, i - m + 1), i + 1):
                group = left[first:first + m]
                if len(group) < m or group[-1][1] - group[0][0] > SPAN:
                    continue
                how = self.worse(group, left[:first] + left[first + m:])
                if how and (best is None or how[0][2] < best[1][0][2]):
                    best = group, how
            if best:
                return self._least(*best, left)
        return None

    def _least(self, group: list, how: list, left: list) -> tuple:
        """Of these notes, those that are too many: one that explains the edition as well as without it stays."""
        for c in list(group):
            fewer = [x for x in group if x is not c]
            got = self.worse(fewer, [x for x in left if x not in fewer]) if fewer else None
            if got and got[0][2] <= how[0][2]:
                group, how = fewer, got
        return group, how
