# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""in_full — does Cᵉ's page bear out that it writes a passage where the VRI abbreviates?

docs/PLAN-peyyalas-ce.md, phase 4 (S4; 2026-12-23). `verify` has no method for `in full`: looking
only for the text before the mark, a note moved three words still passed in 44 %. Three routes
here, each on other evidence, and all three are asked for (`demonstrated`). With two, 20 of 720
notes moved three words passed (2.8 %, over the bar of 2.5 %); with three, none (Jorge, 2026-12-23):

    start    the VRI's words before its mark are followed at once by the beginning of the passage
    order    with the VRI and the page aligned word by word, the page has text over between the
             marked word and the next one, about as much as the note says
    resume   as far from the beginning of the passage as the note says, the page goes on with the
             words the VRI has after its mark

The page is read here, from the edition's file and with `verify`'s words and letters, not with the
collation's. `verify` asks them of `in full in part` in Cᵉ (`verify.IN_PART`; Jorge, 2026-12-24), and
still answers NO to every other `in full` that the edition's text did not prove (`collated.PRINTED_IN_FULL`).

A claim is a dict: `before` and `after`, the VRI's words on each side of the mark, with
`verify.MARK` where the VRI abbreviates; `start`, the first words of the passage; `words`, how many
it has; `from` and `to`, the pages (`dn-1-3:282`).
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.in_full')

import functools

from foureditions.verification import verify as ve

ROUTES = ('start', 'order', 'resume')
NEEDED = 3
SIDE = 3                # words of the VRI on each side of its mark
ALIKE = 0.85            # their likeness on the page, letter by letter
NEIGHBOURS = 4          # words from the mark within which an aligned one is looked for
SPAN = 150              # words of the VRI aligned with the pages, on each side
SPARE, SHARE = 2, 0.1   # how far the length may be from the one the note says: words, and part


@functools.lru_cache(maxsize=64)
def page_words(file: str, first: int, last: int) -> tuple:
    """The words of those pages of Cᵉ and one more on each side, as letters; the set of the places
    with an abbreviation mark, `n` for one before word `n`; all the letters in a row, and where
    each word begins there."""
    from foureditions.sources import bjt
    return words_of(bjt.text(file, first - 1, last + 1))


def words_of(text: str) -> tuple:
    """What `page_words` gives, of any text."""
    out, marks, previous = [], set(), 0
    for m in ve._TXT_MARK.finditer(text):
        out += _as_letters(text[previous:m.start()])
        marks.add(len(out))
        previous = m.end()
    out += _as_letters(text[previous:])
    at = [0]
    for w in out:
        at.append(at[-1] + len(w))
    return tuple(out), frozenset(marks), ''.join(out), tuple(at)


def _as_letters(text: str) -> list:
    return [x for x in (ve.letters(w) for w in ve.words(text)) if x]


def _beside(words: list, count: int, last: bool) -> str:
    """The letters of up to `count` words next to the mark, stopping at the VRI's next one: beyond
    it the editions need not go on alike."""
    out = []
    for w in reversed(words) if last else words:
        if w == ve.MARK or len(out) == count:
            break
        out.append(w)
    return ''.join(out[::-1] if last else out)


def _is(row: str, a: int, text: str) -> bool:
    """Does `text` stand at letter `a`? Letter by letter, however the edition divides the words."""
    return a >= 0 and bool(text) and ve._similarity(row[a:a + len(text)], text) >= ALIKE


def _slack(words: int) -> int:
    return int(max(SPARE, SHARE * words))


def _order(before: list, after: list, T: tuple, words: int):
    """The place of the VRI's mark on the page by the alignment, if text is over there, about as
    much as the note says; or None."""
    left = [w for w in before if w != ve.MARK][-SPAN:]
    right = [w for w in after if w != ve.MARK][:SPAN]
    placed, n = ve._mapping(tuple(left + right), T), len(left)
    a = next((i for i in range(n - 1, max(-1, n - 1 - NEIGHBOURS), -1) if i in placed), None)
    b = next((i for i in range(n, min(n + len(right), n + NEIGHBOURS)) if i in placed), None)
    if a is None or b is None:
        return None
    over = placed[b] - placed[a] - (b - a)
    return placed[a] + n - a if over > 0 and abs(over - words) <= _slack(words) else None


def routes(claim: dict, page: tuple = None) -> dict:
    """`{route: does it bear the claim out?}` **at one place of the page**, the one where the
    passage begins and most routes hold: a formula repeated on the page must not lend its
    beginning to one route and its end to another. All False without pages, or where the passage
    does not begin anywhere, or begins after a mark of the edition's own. `page` (`words_of`): the text to
    read instead of the pages the claim names."""
    none = dict.fromkeys(ROUTES, False)
    (file, first), (to_file, last) = (str(claim.get(k) or '').rpartition(':')[::2]
                                      for k in ('from', 'to'))
    if page is None:
        if not file or file != to_file or not (first.isdigit() and last.isdigit()):
            return none
        page = page_words(file, int(first), int(last))
    T, marks, row, at = page
    left, right = _beside(claim['before'], SIDE, True), _beside(claim['after'], SIDE, False)
    start, words, best = ''.join(claim['start']), claim['words'], none
    mark = _order(claim['before'], claim['after'], T, words)
    for i in range(len(T)):
        if i in marks or not _is(row, at[i], start):
            continue
        ends = range(max(i + 1, i + words - _slack(words)),
                     min(len(T), i + words + _slack(words) + 1))
        here = {'start': _is(row, at[i] - len(left), left), 'order': mark == i,
                'resume': any(_is(row, at[e], right) for e in ends)}
        if sum(here.values()) > sum(best.values()):
            best = here
    return best


def demonstrated(claim: dict, page: tuple = None) -> bool:
    return sum(routes(claim, page).values()) >= NEEDED


def moved(claim: dict, by: int) -> dict | None:
    """The same claim with the VRI's mark `by` words further on (or back): what the control asks,
    and should not pass. None where the text does not reach."""
    before, after = list(claim['before']), list(claim['after'])
    for _ in range(abs(by)):
        source, target = (after, before) if by > 0 else (before, after)
        while source:
            w = source.pop(0) if by > 0 else source.pop()
            target.append(w) if by > 0 else target.insert(0, w)
            if w != ve.MARK:
                break
        else:
            return None
    return {**claim, 'before': before, 'after': after}
