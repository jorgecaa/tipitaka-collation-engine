# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Exact anchor and word alignment algorithms extracted without rule changes."""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.anchors')

LOOK = 40

#: **The anchors in C** (`PLAN-cython-colacion.md`, phase 4): `_increasing`, `anchors`,
#: `_ngram_anchors`, `_walk` and `align` go through `accelerators.prep_fast` when it is
#: compiled; words are interned to integer codes per call (equal codes exactly when the words
#: are equal). `False`, or without the `.so`, the Python below (`*_py`).
PREP_IN_C = True
try:
    from foureditions.accelerators import prep_fast as _prep_fast
except ImportError:
    _prep_fast = None


def _increasing(pairs: list) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.increasing(list(pairs))
    return _increasing_py(pairs)


def anchors(base: list, witness: list) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.anchors(list(base), list(witness))
    return anchors_py(base, witness)


def _ngram_anchors(base: list, witness: list, n: int = 2) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.ngram_anchors(list(base), list(witness), n)
    return _ngram_anchors_py(base, witness, n)


def _walk(base: list, witness: list, desde_b=0, desde_t=0,
          hasta_b=None, hasta_t=None, excluded=None) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.walk(list(base), list(witness), desde_b, desde_t, hasta_b, hasta_t,
                               excluded, LOOK)
    return _walk_py(base, witness, desde_b, desde_t, hasta_b, hasta_t, excluded)


def align(base: list, witness: list) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.align(list(base), list(witness), LOOK)
    return align_py(base, witness)


def align_places(base: list, witness: list):
    """`align` as an array in C (`ints_fast.Ints`), -1 where there is no pair; `None` without the
    compiled code."""
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.align_places(list(base), list(witness), LOOK)
    return None


def _increasing_py(pairs: list) -> list:
    """From a list of anchors (position in the base, position in the witness)
    sorted by the base, the longest subsequence that also increases in the
    witness.

    It is needed because not every anchor is good: a word can be unique in both
    texts and still not be the same occurrence. Those false anchors
    appear out of order —they point backwards— and keeping the longest
    increasing chain discards them without having to know which they are.
    """
    import bisect
    if not pairs:
        return []
    colas, indices, previous = [], [], [-1] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        p = bisect.bisect_left(colas, j)
        previous[k] = indices[p - 1] if p else -1
        if p == len(colas):
            colas.append(j)
            indices.append(k)
        else:
            colas[p] = j
            indices[p] = k
    out, k = [], indices[-1]
    while k != -1:
        out.append(pairs[k])
        k = previous[k]
    return out[::-1]


def anchors_py(base: list, witness: list) -> list:
    """The anchor points between base and witness: the words that appear ONLY
    once in each.

    A word that occurs only once in both texts can hardly be
    paired wrongly, and it is just what the aligner lacks where it gets most lost:
    repetitive text produces none —that is why it drifts—, so the anchors
    fall in what does not repeat, which is what is reliable.
    """
    import collections
    cb, ct = collections.Counter(base), collections.Counter(witness)
    where = {w: i for i, w in enumerate(base) if cb[w] == 1}
    pairs = sorted((where[w], j) for j, w in enumerate(witness)
                   if ct[w] == 1 and w in where)
    return _increasing_py(pairs)


def _ngram_anchors_py(base: list, witness: list, n: int = 2) -> list:
    """The points where the two texts surely correspond.

    An n-gram that appears **only once in each text** can hardly be
    paired wrongly, and unlike the single word it stays distinctive
    inside a page window: measured, unique words leave 16 of 300
    pairs without any anchor —short units against large windows, where
    common words repeat and are disqualified— and bigrams, zero.

    And they find the correspondence **at any offset**: they do not assume
    that the unit starts where the window starts, which is what threw off
    everything else. Only the increasing chain is kept, which discards the
    false anchors without having to know which they are.
    """
    import collections as _c
    ga = [' '.join(base[i:i + n]) for i in range(len(base) - n + 1)]
    gb = [' '.join(witness[i:i + n]) for i in range(len(witness) - n + 1)]
    ca, cb = _c.Counter(ga), _c.Counter(gb)
    where = {g: i for i, g in enumerate(ga) if ca[g] == 1}
    return _increasing_py(sorted((where[g], j) for j, g in enumerate(gb)
                             if cb[g] == 1 and g in where))


def _walk_py(base: list, witness: list, desde_b=0, desde_t=0,
            hasta_b=None, hasta_t=None, excluded=None) -> list:
    """Walks the two texts with two pointers, deciding at each step.

    If the two words match, both advance. If not, the shortest
    resynchronisation is looked for —advance one or advance the other— and the one
    that arrives first is taken; if neither resynchronises within `LOOK`, they are taken as
    paired and it goes on, which is what a substitution does.

    Comparing with **exact equality** is not an oversight. Relaxing it with
    `rapidfuzz` and with `abugida`'s distance was tried, and it changes nothing: in the ten
    configurations measured the hit rate stays the same. Locally it does matter
    —`pathaviṃ` and `paṭhaviṃ` desynchronise—, but in real text there are so many
    identical stretches around that resynchronisation happens anyway.
    """
    i, j = desde_b, desde_t
    hb = len(base) if hasta_b is None else hasta_b
    ht = len(witness) if hasta_t is None else hasta_t
    if excluded is None:
        excluded = [None] * len(base)
    while i < hb and j < ht:
        if base[i] == witness[j]:
            excluded[i] = j
            i += 1
            j += 1
            continue
        jump = None
        for k in range(1, LOOK + 1):
            if i + k < hb and base[i + k] == witness[j]:
                jump = ('base', k)         # the witness lacks what is in between
                break
            if j + k < ht and base[i] == witness[j + k]:
                jump = ('testigo', k)      # the witness carries something extra
                break
        if jump is None:                   # neither resynchronises: substitution
            excluded[i] = j
            i += 1
            j += 1
        elif jump[0] == 'base':
            i += jump[1]
        else:
            j += jump[1]
    return excluded


def align_py(base: list, witness: list) -> list:
    """Pairs the two sequences word by word.

    Returns the position in `witness` of each word of `base`, or None where it
    has no pair. Two pieces that cover each other: the unique n-grams give
    the correspondence points whatever the offset, and
    between anchor and anchor the two-pointer machine walks short stretches, so
    that no drift accumulates.

    Measured against known truth —a fabricated witness that deletes 5 % of the
    words, changes the spelling of 10 % and adds 5 % surplus, which is more or
    less what separates two editions—: **it places 93 % of the
    words right**, against 84 % for `difflib`. And it withstands skew: with the
    witness shifted a hundred words it loses half a point.

    It replaced a dynamic programming with `abugida`'s distance as
    cost, banded, with a `rapidfuzz` sieve and three thresholds to calibrate.
    That one got as much right —93.7 % against 93.4 %— and took almost a second
    per unit where this is instantaneous. The precision did not come from the phonological
    cost but from having reliable anchor points.
    """
    if not base or not witness:
        return [None] * len(base)
    anchors_ = _ngram_anchors_py(base, witness)
    excluded = [None] * len(base)
    if not anchors_:
        return _walk_py(base, witness, excluded=excluded)
    spans = [(0, 0)] + anchors_ + [(len(base), len(witness))]
    for (b0, t0), (b1, t1) in zip(spans, spans[1:]):
        _walk_py(base, witness, b0, t0, b1, t1, excluded)
    for ib, it in anchors_:
        excluded[ib] = it
    return excluded

