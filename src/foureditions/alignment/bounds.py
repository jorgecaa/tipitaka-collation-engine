# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Automatic unit bounds in a witness window (docs/PLAN-alineador-de-limites.md).

The units table points each edition at a page or a span of lines, and not always at the exact
place: page-cited windows (Eᵉ, Cᵉ) hold neighbouring units, and the recorte by anchors keeps a
fixed margin of `collate.ANCHOR_MARGIN` words on each side (phase 0, 2026-12-12: 0 of 613 Eᵉ texts
and 0 of 601 Cᵉ texts entered the collation with both edges exact). This module finds, around the
anchors, where the unit starts and ends in the witness:

1. the base's first (last) words, as letters, are aligned semi-globally against the witness
   around the first (last) anchor: all the base's letters, a free stretch of the witness; the
   start (end) is where the best alignment begins (ends), the one nearest the anchors on a tie;
2. a poor alignment (more than `MAX_COST` edits per base letter) keeps the edge the anchors give
   today (`collate.trim_window`), never an invented one;
3. the edition's own layout (`sources.layout_kinds`) fixes the edge where it can: the start does
   not keep a colophon of the previous unit, the end does not keep the next unit's title.

The dynamic programme runs in `accelerators.bounds_fast` when compiled; `semiglobal_py` is the
reference, and both give the same (`tests/test_bounds.py`).
"""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.bounds')

import collections
import functools
import re
import unicodedata

#: base words taken at each edge
EDGE_WORDS = 12
#: witness words searched before the start the anchors give (and after the end)
REACH = 60
#: witness words searched past the base edge's own length on the inner side
INNER = 20
#: edits per base letter above which the alignment is rejected
MAX_COST = 0.45

try:
    from foureditions.accelerators import bounds_fast as _fast
except ImportError:
    _fast = None
#: `False`, or without the `.so`, the Python reference
IN_C = True


#: words whose letters are kept: the same few thousand come back at every edge
KEPT_WORDS = 1 << 16


@functools.lru_cache(maxsize=KEPT_WORDS)
def _letters(word: str) -> str:
    t = unicodedata.normalize('NFD', word.lower()).encode('ascii', 'ignore').decode()
    return ''.join(c for c in t if 'a' <= c <= 'z')


def letters(word: str) -> str:
    """The word's letters, lower case and without diacritics (`ā`→`a`, `ṃ`→`m`): edges are found
    across spelling, not decided by it."""
    return _letters(str(word))                # `str`: a word with its origin is not kept with it


@functools.lru_cache(maxsize=KEPT_WORDS)
def _codes(word: str) -> tuple:
    return tuple(map(ord, _letters(word)))


@functools.lru_cache(maxsize=KEPT_WORDS)
def _run_form(word: str) -> str:
    return re.sub(r'(.)\1', r'\1', _letters(word)).rstrip('m')


def coded(words: list) -> tuple:
    """`(codes, owner)`: the letters of `words` as integers and, per letter, its word's index."""
    codes, owner = [], []
    for k, w in enumerate(words):
        c = _codes(str(w))
        codes += c
        owner += [k] * len(c)
    return codes, owner


def semiglobal_py(h: list, w: list, guess: int) -> tuple:
    """`(cost, start, end)`: every letter of `h` aligned against `w[start:end]`, edit cost 1 for a
    substitution, an insertion or a deletion, `w`'s ends free. On equal cost, the start nearest
    `guess`, then the smaller end."""
    n, m = len(h), len(w)
    if n == 0 or m == 0:
        return n, 0, 0
    prev = [0] * (m + 1)
    start = list(range(m + 1))
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        cst = [0] + [0] * m
        hi = h[i - 1]
        for j in range(1, m + 1):
            sub = prev[j - 1] + (0 if hi == w[j - 1] else 1)
            best, s = sub, start[j - 1]
            up = prev[j] + 1
            if up < best or (up == best and abs(start[j] - guess) < abs(s - guess)):
                best, s = up, start[j]
            left = cur[j - 1] + 1
            if left < best or (left == best and abs(cst[j - 1] - guess) < abs(s - guess)):
                best, s = left, cst[j - 1]
            cur[j], cst[j] = best, s
        cst[0] = 0
        prev, start = cur, cst
    best = None
    for j in range(1, m + 1):
        key = (prev[j], abs(start[j] - guess), j)
        if best is None or key < best[0]:
            best = (key, start[j], j)
    (cost, _, _), s, e = best
    return cost, s, e


def semiglobal(h: list, w: list, guess: int) -> tuple:
    if IN_C and _fast is not None:
        return _fast.semiglobal(h, w, guess)
    return semiglobal_py(h, w, guess)


#: base words that may be left out at an edge: a title or a closing ordinal the edition does not
#: print would otherwise be aligned against the neighbour's last (first) words (AN 3.112, Eᵉ:
#: «paṭhamanidānasuttaṃ» against «bhaddikā kālakiriyā ti»); the alignment with the lowest cost
#: per letter wins, the fewer left out on a tie, and the edition's own title or colophon is
#: taken back by its layout (`by_layout`)
SKIP = 2
#: most witness words between the end of the unit before and where the unit is surely: a
#: neighbour found farther back is a repeated formula, not its end (SN 22.30, Cᵉ)
MAX_GAP = 12


#: cost per letter under which the neighbour may be aligned inside the unit's edge words
INSIDE_COST = 0.2


#: a skip is taken only when it lowers the cost per letter by more than this: one edit in a word
#: the edition prints in another form does not make it a word to leave out (AN 3.112, Eᵉ:
#: «kālakiriyā ti» for «kālaṅkiriyāti»)
SKIP_GAIN = 0.05


def fewest(tries: list, near: int = None) -> tuple:
    """Of `(rate, skip, word)` tries, the one with the fewest words left out whose rate is within
    `SKIP_GAIN` of the best; with `near`, where the anchors put the edge, only among those of the
    place nearest it. The others are another passage, not the same with a word more (AN 7.81, Cᵉ:
    the closing «sattamaṃ», which the BJT does not print, aligned on «satthusāsana…» after the same
    ending in the next sutta)."""
    best = min(t[0] for t in tries)
    good = [t for t in tries if t[0] <= best + SKIP_GAIN]
    if near is not None:
        place = min(good, key=lambda t: abs(t[2] - near))[2]
        good = [t for t in good if abs(t[2] - place) <= SAME_PLACE]
    return min(good, key=lambda t: (t[1], t[0]))


#: words two tries of one edge may be apart and be the same place (`fewest`)
SAME_PLACE = 6


def _match(words: list, test: list, lo: int, hi: int, guess_w: int) -> tuple:
    """`(rate, first, last)`: `words` (as letters) aligned semi-globally against `test[lo:hi]`;
    `first`/`last` the witness words where the alignment begins and ends (inclusive), or
    `(1.0, None, None)` with nothing to align."""
    if IN_C and _fast is not None:
        return _fast.match([_letters(str(x)) for x in words], [_letters(str(x)) for x in test[lo:hi]], lo, guess_w)
    h, _ = coded(words)
    w, owner = coded(test[lo:hi])
    if not h or not w:
        return 1.0, None, None
    g = next((i for i, o in enumerate(owner) if o >= guess_w - lo), len(w))
    cost, s, e = semiglobal(h, w, g)
    if s >= len(owner) or e < 1:
        return 1.0, None, None
    return cost / len(h), lo + owner[s], lo + owner[e - 1]


def _edge(base: list, test: list, b0: int, w0: int, before: list) -> tuple:
    """`(word, how)`: the witness word where the unit starts, near the first anchor `(b0, w0)`.

    The best of the base's first words (all of them, or without the first `SKIP`) marks where the
    unit's text is surely in the witness (`clear`). The unit before (`before`, its last base
    words) is found just before it: what lies between its end and `clear` is the unit's (its
    title in another form, an opening the VRI abbreviates). Without the unit before, the
    alignment of all the first words decides, and the words left out are taken back when the
    witness has them in another form. `(None, how)` when nothing aligns well enough."""
    k = min(EDGE_WORDS, max(1, len(base) // 2))
    guess_w = max(0, w0 - b0)
    lo = max(0, guess_w - REACH)
    hi = min(len(test), max(w0 + 1, guess_w + k + INNER))
    tries = []
    for skip in range(0, min(SKIP, k - 3) + 1) if k > 3 else (0,):
        rate, first, _ = _match(base[skip:k], test, lo, hi, guess_w)
        if first is not None:
            tries.append((rate, skip, first))
    if not tries:
        return None, 'sin alineación'
    rate, skip, clear = fewest(tries, guess_w)
    if rate > MAX_COST:
        return None, 'rechazado'
    clear = min(clear, w0)
    if before:
        kb = min(EDGE_WORDS, len(before))
        rb, rt = [x[::-1] for x in before[-kb:][::-1]], [x[::-1] for x in test[::-1]]
        n = len(test)
        # the unit before ends at or before `clear`: searched backwards from there
        # ...or up to `SPLIT_MOST` words inside it, where the base's first words were aligned on
        # its last ones (`split_point` then cuts)
        at_r = n - clear
        lo_r = max(0, at_r - SPLIT_MOST)
        hi_r = min(n, at_r + kb + REACH)
        # its last words may be a closing ordinal or colophon the edition does not print, which
        # would be aligned against this unit's first word (AN 3.70, Eᵉ: «tīṇimāni»): as at this
        # edge, up to `SKIP` of them may be left out, the lowest cost per letter winning
        def neighbour(lo):
            found = []
            for sk in range(0, min(SKIP, kb - 3) + 1) if kb > 3 else (0,):
                r_, f_, _ = _match(rb[sk:], rt, lo, hi_r, at_r)
                if f_ is not None:
                    found.append((r_, sk, f_))
            return fewest(found) if found else (1.0, 0, None)
        prate, _, pfirst = neighbour(at_r)
        # inside the unit only when clearly better: a formula the unit repeats from the one
        # before (AN 10.57, Eᵉ: «dasayimā bhikkhave saññā bhāvitā…») aligns there as well
        # ...and only with the neighbour mostly outside, in the window (AN 10.57, Eᵉ: the window
        # opens on the unit; the one before, not there, «aligned» inside it at 0.23)
        if clear >= kb // 2:
            orate, _, ofirst = neighbour(lo_r)
            if ofirst is not None and n - ofirst > clear and orate <= INSIDE_COST \
                    and orate < prate - SKIP_GAIN:
                prate, pfirst = orate, ofirst
        if pfirst is not None and prate <= MAX_COST and clear - (n - pfirst) <= MAX_GAP:
            # `pfirst` (reversed) is the forward word that ends the unit before
            q = n - pfirst
            if q > clear:
                # both claim the words between: the cut that best explains both sides
                return split_point(before, base, test, clear, q), 'tras la unidad anterior'
            return min(q, clear), 'tras la unidad anterior'
    whole = next((t for t in tries if t[1] == 0), None)
    if whole is not None and whole[0] <= MAX_COST and abs(whole[2] - clear) <= SAME_PLACE:
        return min(whole[2], clear), 'todas las primeras palabras'
    return clear - taken_back(base[:skip], test[max(0, clear - 2 * skip):clear]), 'sin el título'


#: letters a word left out at an edge costs in `split_point` (a title or ordinal the edition does
#: not print): enough to break a tie, not to outweigh a word of text
SPLIT_SKIP_COST = 1
#: words `split_point` tries at most on each side
SPLIT_MOST = 8
#: edge words `split_point` may leave out on each side: the VRI ends a Milinda question with its
#: colophon and the next one's title (Mil 3.7.9: «uttarakurukādigamanapañho navamo
#: dīghaṭṭhipañho»), three words the PTS does not print
SPLIT_SKIP = 4


def _anchored(h: str, w: str) -> int:
    """Edits to turn `h` into a prefix of `w` (all of `h`, the start of `w`)."""
    if IN_C and _fast is not None:
        return _fast.anchored(str(h), str(w))
    prev = list(range(len(w) + 1))
    for i, ch in enumerate(h, 1):
        cur = [i] + [0] * len(w)
        for j, cw in enumerate(w, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ch != cw))
        prev = cur
    return min(prev)


def split_point(before: list, base: list, test: list, lo: int, hi: int) -> int:
    """The cut between the unit before and this one, among `lo..hi`, where the words of the
    witness both claim (the base's first words aligned on the neighbour's last ones: AN 5.95,
    Eᵉ, the closing «pañcamaṃ» on the next sutta's «pañcahi»; Mil 3.7.9, Eᵉ, the next title the
    VRI base ends with on «rājā āha bhante nāgasena»). Each cut costs the edits to read the
    neighbour's last words just before it and the base's first words just after it, up to
    `SPLIT_SKIP` words of each edge left out at `SPLIT_SKIP_COST`; the lowest wins, the nearer `lo`
    on a tie."""
    span = min(hi - lo, SPLIT_MOST)
    hi = lo + span
    m = span + SPLIT_SKIP + 2
    left = [letters(x) for x in before[-m:]]
    right = [letters(x) for x in base[:m]]
    best = None
    for c in range(lo, hi + 1):
        wl = ''.join(letters(x) for x in test[max(0, c - m - span):c])[::-1]
        wr = ''.join(letters(x) for x in test[c:c + m + span])
        cl = min(_anchored(''.join(left[:len(left) - k])[::-1], wl) + SPLIT_SKIP_COST * k
                 for k in range(0, min(SPLIT_SKIP, len(left) - 1) + 1))
        cr = min(_anchored(''.join(right[k:]), wr) + SPLIT_SKIP_COST * k
                 for k in range(0, min(SPLIT_SKIP, len(right) - 1) + 1))
        if best is None or cl + cr < best[0]:
            best = (cl + cr, c)
    return best[1]


def start_of(base: list, test: list, b0: int, w0: int, before: list = None) -> tuple:
    """`(word, how)`: the witness word where the unit starts (see `_edge`)."""
    return _edge(base, test, b0, w0, before or [])


def end_of(base: list, test: list, b1: int, w1: int, after: list = None) -> tuple:
    """`(word, how)`: the witness index where the unit ends (exclusive), near the last anchor
    `(b1, w1)`, by `_edge` on the reversed texts, with the unit after (`after`, its first base
    words) as the neighbour."""
    rev = lambda xs: [x[::-1] for x in xs[::-1]]
    word, how = _edge(rev(base), rev(test), len(base) - 1 - b1, len(test) - 1 - w1,
                      rev(after or []))
    if word is None:
        return None, how
    return max(len(test) - word, w1 + 1), how


#: edits per letter under which the witness words just before the start are the base words left
#: out, in another form (SN 1.2, Eᵉ: «nimokkho. sāvatthiyaṃ» for «nimokkhasuttaṃ
#: sāvatthinidānaṃ»), and are taken back
TAKE_COST = 0.5


def distance(a: str, b: str) -> int:
    """Edit distance between two letter strings."""
    if IN_C and _fast is not None:
        return _fast.distance(str(a), str(b))
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def taken_back(skipped: list, before: list) -> int:
    """How many of the witness words `before` (just before the start) are the base words
    `skipped` in another form: the suffix of `before` nearest them by letters, if under
    `TAKE_COST`; else 0."""
    want = ''.join(letters(x) for x in skipped)
    if not want:
        return 0
    best, n = None, 0
    for j in range(1, len(before) + 1):
        got = ''.join(letters(x) for x in before[-j:])
        if not got:
            continue
        r = distance(want, got) / max(len(want), len(got))
        if best is None or r < best:
            best, n = r, j
    return n if best is not None and best <= TAKE_COST else 0


#: **What a cut may not take** (2026-12-22, docs/PLAN-localizacion.md, phase 3). The edges are
#: found on a few words, and a formula the unit repeats passes for its end, or for its neighbour's
#: (SN 40.10, Cᵉ: 414 words; DN 7, Cᵉ: the whole sutta, whose story also closes DN 6). So what a
#: cut takes away is looked at: runs of three words of the base that what stays does not have as
#: many times as the base, and that what goes has more times than the units on that side would
#: account for (SN 45.69, Eᵉ: its passage comes back in a sutta further on, and what went held
#: both). From `OWN_RUNS` of them on, the text is the unit's and the cut is not made.
OWN_RUNS = 2
#: units on the side of the cut whose text may explain what goes: the witness window can hold
#: several (SN 47.23, Cᵉ; SN 14.39, Eᵉ); only as many as what goes is long enough to reach
OWN_NEIGHBOURS = 3
#: edits per letter under which what goes is the base's text going on where the rest breaks off
GOES_ON_COST = 0.1


def _runs(words: list) -> collections.Counter:
    """The runs of three words, counted; doubled letters, diacritics and a final nasal aside."""
    ws = [_run_form(str(w)) for w in words]
    return collections.Counter(zip(ws, ws[1:], ws[2:]))


def opening_back(base: list, test: list, start: int) -> int:
    """`start`, or up to `MAX_GAP` words before it where the witness has three words running of the
    base's opening that are not just after `start`: an opening the edition shares out among
    several units (AN 5.248, Eᵉ: «pañcime bhikkhave ādīnavā kāyaduccarite … ‖ vacīsucarite
    manoduccarite», one sentence for four suttas)."""
    opening = set(_runs(base[:SKIP + 3]))
    after = _runs(test[start:start + 2 * EDGE_WORDS])
    for c in range(start - 1, max(0, start - MAX_GAP) - 1, -1):
        if set(_runs(test[c:c + 3])) & opening - set(after):
            return c
    return start


def goes_on(base: list, gone: list, kept: list, neighbour: list) -> bool:
    """Whether `gone`, just after `kept`, is the base going on where `kept` breaks off, better
    than it is the unit after (`neighbour`): AN 10.199, Eᵉ, «…puggalo na sevitabbo ‖ dasahi
    bhikkhave dhammehi samannāgato puggalo sevitabbo», where the next sutta opens almost alike."""
    k = EDGE_WORDS
    if len(gone) < k or len(kept) < k:
        return False
    back = [w[::-1] for w in base[::-1]]
    rate, first, _ = _match([w[::-1] for w in kept[-k:][::-1]], back, 0, len(back), 0)
    if first is None or rate > INSIDE_COST or first < k:        # `first`: base words still to come
        return False
    rest = base[len(base) - first:]
    own = _match(gone[:k], rest, 0, k + SKIP, 0)[0]
    if own > GOES_ON_COST:
        return False
    theirs = min(_match(gone[s:k], neighbour, 0, 2 * k, 0)[0] for s in range(SKIP + 1))
    return own < theirs - SKIP_GAIN


def takes_own(base: list, gone: list, kept: list, neighbour, side: int) -> bool:
    """Whether a cut that leaves `kept` takes away, in `gone`, text of the unit (`OWN_RUNS`,
    `goes_on`). `side`: -1, `gone` lies before `kept`; 1, after. `neighbour(n)`: the base words of
    the unit `n` places away, asked for only when needed."""
    if len(gone) < 3:
        return False
    b, g, k = _runs(base), _runs(gone), _runs(kept)
    short = {r: n - k[r] for r, n in b.items() if n > k[r] and g[r]}
    if sum(min(n, g[r]) for r, n in short.items()) < OWN_RUNS:
        return False
    if sum((b & k).values()) < OWN_RUNS:    # what stays is not the unit (SN 22.131, Cᵉ: its title)
        return True
    if side > 0:
        if goes_on(base, gone, kept, list(neighbour(1))):
            return True
    else:
        rev = lambda ws: [w[::-1] for w in list(ws)[::-1]]
        if goes_on(rev(base), rev(gone), rev(kept), rev(neighbour(-1))):
            return True
    theirs, reached = collections.Counter(), 0
    for n in range(1, OWN_NEIGHBOURS + 1):
        if reached >= len(gone):            # what goes ends before that unit
            break
        words = neighbour(side * n)
        reached += len(words)
        theirs |= _runs(words)
        if sum(min(m, max(0, g[r] - theirs[r])) for r, m in short.items()) < OWN_RUNS:
            return False
    return True


def kind_of(word, sig: str):
    """The layout kind (`layout_kinds`) of a witness word by its origin, or None."""
    origin = getattr(word, 'origin', None)
    if not origin:
        return None
    ref, k = origin[0]
    from foureditions.sources import layout_kinds
    try:
        ks = layout_kinds.kinds(sig, ref)
    except Exception:
        return None
    return ks[k - 1] if ks and 1 <= k <= len(ks) else None


def common_run(a: str, b: str) -> int:
    """Length of the longest run of letters `a` and `b` share."""
    if IN_C and _fast is not None:
        return _fast.common_run(str(a), str(b))
    best, prev = 0, [0] * (len(b) + 1)
    for ca in a:
        cur = [0]
        for j, cb in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if ca == cb else 0)
        best = max(best, max(cur))
        prev = cur
    return best


#: letters a word must begin with in common with a title to be that title in another form (and
#: at least half the shorter of the two)
TITLE_RUN = 5


def like_title(word, title: str) -> bool:
    """Whether `word` is the title `title` in another form: both begin with the same
    `TITLE_RUN` letters or more, at least half the shorter of the two (not a shared ending:
    «kusajātakaṃ», «soṇanandajātakaṃ»)."""
    a, b = letters(word), letters(title)
    c = 0
    while c < min(len(a), len(b)) and a[c] == b[c]:
        c += 1
    return c >= TITLE_RUN and 2 * c >= min(len(a), len(b))


#: witness words an edge may take back by layout: the edition's own title before the start, its
#: colophon after the end
TAKE_BACK = 6
#: edits per letter under which a printed title or colophon is one the base closes with, in another
#: form («ekuddāniyo thero», «ekudāniyo thero»); an ordinal apart is another one («navamo vaggo»,
#: «dasamo vaggo»: 0.18)
CLOSING_RATE = 0.15
#: letters a title needs to be told from another by them
CLOSING_LETTERS = 6
#: words of a title or colophon compared as one: editions divide them their own way («gihī ssa
#: arahātikathā»)
CLOSING_WORDS = 4
#: letters a word of a title has in common with the unit's own title, beyond those it has with the
#: next one's, to be the unit's («samāpatti abhinīhāra kusala suttaṃ», SN 34.16, Cᵉ)
TITLE_OWN_MORE = 3
#: words that may stand between the edition's title and the text found: where the sutta was given
#: («hetu. sāvatthi. ‖ tatra voca», SN 22.18, Eᵉ)
PLACE_WORDS = 4
_PLACE = re.compile(r'(?:savatth|rajagah|vesali|kosambi|baranasi|kapilavatth|nalanda|campa|saket)\w*')
_PLACE_MORE = {'viharati', 'arame', 'jetavane', 'veluvane', 'nidanam', 'tatra', 'voca', 'tatravoca'}


#: the opening formula the place belongs to («tena samayena buddho bhagavā sāvatthiyaṃ viharati»)
_OPENING = {'tena', 'samayena', 'buddho', 'bhagava', 'evam', 'me', 'sutam', 'ekam', 'samayam'}
#: how a whole title ends, besides `layout_kinds._HEADING_WORD`: what precedes is a part of it
#: («dutiya | natumhāka | suttaṃ»)
_WHOLE = ('vagga', 'vaggo', 'thero', 'theri', 'varam', 'varo', 'bhango', 'kando', 'kandam', 'niddeso',
          'katha', 'pali', 'sikkhapadam', 'jataka', 'gatha', 'vimanam', 'bhanavaram')


def _whole_title(word) -> bool:
    from foureditions.sources.layout_kinds import _HEADING_WORD
    return letters(word).endswith(_WHOLE) or bool(_HEADING_WORD.search(str(word)))


#: what titles have in common, which tells none from another
_GENERIC = re.compile(r'(?:suttanta|sutta|vagga|vaggo|samyutta|vatthu|gatha|katha|sikkhapada|jataka|'
                      r'apadana|niddeso|vara|peyyala)(?:m|ni|o)?$')


def _name(word) -> str:
    """The letters of a title without the word that says what it heads («abhinīhārasuttaṃ»)."""
    return _GENERIC.sub('', letters(word))


def _ordinals(words) -> set:
    """The ordinals from the second on that open one of `words` («dutiyaakuppasuttaṃ»)."""
    return {m.group() for m in (re.match(r'dutiy|tatiy|catutth|pancam|chatth|sattam|attham|navam|dasam',
                                         letters(x)) for x in words) if m}


def _rate(a: str, b: str) -> float:
    return distance(a, b) / max(len(a), len(b), 1)


def _rate_up_to(a: str, b: str, limit: float) -> float:
    """`_rate`, or 1.0 where the letters alone, counted, put it over `limit`: each letter of one
    that the other lacks costs an edit."""
    if IN_C and _fast is not None:
        rate = _fast.rate_up_to(str(a), str(b), limit)
        if rate is not None:
            return rate
    ca, cb = collections.Counter(a), collections.Counter(b)
    least = max((ca - cb).total(), (cb - ca).total())
    return 1.0 if least > limit * max(len(a), len(b), 1) else _rate(a, b)


def _nearest(a: str, words: list, limit: float = CLOSING_RATE) -> float:
    """The rate of `a` against the nearest run of up to `CLOSING_WORDS` of `words`; any above
    `limit` where none is within it."""
    ws = [letters(x) for x in words]
    best = 1.0
    for i in range(len(ws)):
        for n in range(1, CLOSING_WORDS + 1):
            b = ''.join(ws[i:i + n])
            if i + n <= len(ws) and abs(len(a) - len(b)) <= CLOSING_RATE * max(len(a), len(b)):
                best = min(best, _rate_up_to(a, b, min(best, limit)))
    return best


def own_closing(test: list, c: int, sig: str, tail: list, after: list):
    """Where the titles and colophons the edition prints from `c` on stop being the unit's: past
    the last of them that is one of the words the base closes with (`tail`), and not better the
    next unit's opening (`after`); None when none is. When they run to the end of the witness they
    are all the unit's (MN 152, Eᵉ: «uparipaṇṇāsaṃ sammataṃ»)."""
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    r = c
    while r < len(test) and r - c < 2 * CLOSING_WORDS and kind_of(test[r], sig) in (TITLE, COLOPHON):
        r += 1
    nxt = list(after)[:CLOSING_WORDS]
    for b in range(r, c, -1):
        # a part of a title closes nothing («dutiya», for «dutiyaṃ», before «natumhāka suttaṃ»),
        # unless it is what the base ends with (Thī-ap 40, Cᵉ: «apadānapāḷi»)
        closes = _whole_title(test[b - 1]) or kind_of(test[b - 1], sig) == COLOPHON
        if not closes and b < r and (r < len(test) or 'namo' in {letters(x) for x in test[c:r]}):
            continue
        got = [''.join(letters(x) for x in test[a:b]) for a in range(max(c, b - CLOSING_WORDS), b)]
        got = [x for x in got if len(x) >= CLOSING_LETTERS]
        # read with any of the words before it, it may be the next unit's title (Vin I.33, Cᵉ:
        # «dutiya duṭṭhadosasikkhāpadaṃ»)
        rate = min((_nearest(x, tail if closes or r == len(test) else tail[-SKIP - 1:]) for x in got), default=1.0)
        # one without a heading word is known only by its letters (Vin I.39, Eᵉ: «ANIYATA, II»,
        # the next rule's, after «paṭhamo aniyato niṭṭhito»)
        if rate <= (CLOSING_RATE if closes or r == len(test) else CLOSING_RATE / 2) \
                and all(_nearest(x, nxt, rate) > rate for x in got):
            return r if r == len(test) else b
    return None


def own_title_run(test: list, c: int, sig: str, title: str, after: list):
    """Where the title the edition prints at `c` ends when it is the unit's own, in several words
    or another form: one of them shares more with `title` than with the next unit's (SN 34.16,
    Cᵉ: «samāpatti abhinīhāra kusala suttaṃ» for «samāpattimūlakaabhinīhārasuttaṃ»); else None."""
    from foureditions.sources.layout_kinds import TITLE
    own, nxt = _name(title), _name(after[0]) if after else ''
    if not own or not nxt:
        return None
    r, mine, theirs = c, 0, 0
    while r < len(test) and kind_of(test[r], sig) == TITLE:
        a = _name(test[r])
        x, y = common_run(a, own), common_run(a, nxt)
        if len(a) >= CLOSING_LETTERS and max(x, y) >= .6 * len(a):
            mine = max(mine, x - y)
            theirs = max(theirs, y - x)
        r += 1
        if _whole_title(test[r - 1]):
            break                       # what follows is another title (Snp 5.7, Cᵉ)
    # another ordinal is another sutta (AN 5.96, Cᵉ: «dutiyaakuppasuttaṃ», after «akuppasuttaṃ»)
    whole = r > c and _whole_title(test[r - 1]) and _ordinals(test[c:r]) <= _ordinals([title])
    return r if whole and mine >= TITLE_OWN_MORE and mine > theirs else None


def own_title_start(test: list, start: int, w0: int, sig: str, title: str, text: list = ()) -> int:
    """`start`, or the edition's own title when it is printed once in the witness and nothing
    says another unit opens or closes between: before `start`, no title nor colophon between
    (Vin VI.64, Cᵉ: 55 words the VRI abbreviates, before the first anchor); after it, no farther
    than the first anchor (AN 6.82, Cᵉ: the close of AN 6.81 before «dutiyanirayasuttaṃ»), nor past the words the base's `text` opens
    with (Kv I.156, Eᵉ: «tissopikathā» below two of its questions)."""
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    own = letters(title)
    if len(own) < CLOSING_LETTERS:
        return start
    at = [c for c in range(len(test)) if letters(test[c]) == own and kind_of(test[c], sig) == TITLE]
    if len(at) != 1:
        return start
    c = at[0]
    if start < c <= w0:
        # with the words of the same title before it (Vin II.75, Cᵉ: «dutiya rahonisajjasikkhāpadaṃ»)
        # and the vagga's title (`past_vagga`)
        while c > start and kind_of(test[c - 1], sig) == TITLE \
                and (not _whole_title(test[c - 1]) or 'vagg' in letters(test[c - 1])):
            c -= 1
        opens = set(_runs(list(text)[:SKIP + 3]))
        if len(opens & set(_runs(test[start:c]))) > 1 and not opens & set(_runs(test[c:c + EDGE_WORDS])):
            return start
        return c
    if c < start and not any(kind_of(test[x], sig) in (TITLE, COLOPHON) for x in range(c + 1, start)):
        return c
    return start


def place_before(test: list, start: int, sig: str, head: set, theirs: set, title: str = '') -> tuple:
    """`(start, closed)`: `start` moved back over the words that say where the sutta was given, and
    over the edition's title before them. Between the title and `start` the base's own opening words
    count too (SN 45.151, Eᵉ: «nāgo. himavantam ‖ bhikkhave pabbatarājaṃ»); without a title, only a
    place, and the formula it is in (AN 3.76, Cᵉ: «sāvatthinidānaṃ ‖ atha kho»). `closed`: the title
    there is the unit before's (`theirs`) or a vagga's, and is left (SN 45.172, Eᵉ: «oghavaggo
    aṭṭhamo. sāvatthinidānam ‖ ogho»). A `start` already on the unit's own title goes back only
    over a place after such a one (SN 22.124, Eᵉ: «sutavā. bārāṇasinidānaṃ ‖ kappo», the sutta
    before, abridged to its title)."""
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    titled = start < len(test) and kind_of(test[start], sig) == TITLE and len(letters(test[start])) > 3
    place, c = None, start - 1
    while c >= max(0, start - PLACE_WORDS):
        a, k = letters(test[c]), kind_of(test[c], sig)
        if k == TITLE:
            if c == start - 1:
                return start, False
            r, other = c, False
            while r >= 0 and kind_of(test[r], sig) == TITLE:
                x = letters(test[r])
                other = other or x in theirs or 'vagg' in x and not like_title(test[r], title)
                r -= 1
            if other and kind_of(test[c], sig) == TITLE and not titled \
                    and letters(test[c]) not in theirs and 'vagg' not in letters(test[c]) \
                    and not is_ordinal(letters(test[c])):
                return c, True              # the vagga's title, then the sutta's (SN 12.41, Eᵉ)
            if other:
                return (c + 1, True) if place is not None else (start, False)
            return (start, False) if titled else (r + 1, False)
        if k == COLOPHON or a in theirs or not (_PLACE.fullmatch(a) or a in _PLACE_MORE or a in head):
            break
        if _PLACE.fullmatch(a):
            place = c
        c -= 1
    if place is None or titled:
        return start, False
    while place > 0 and letters(test[place - 1]) in _OPENING and kind_of(test[place - 1], sig) \
            not in (TITLE, COLOPHON) and letters(test[place - 1]) not in theirs:
        place -= 1
    # («CULLAVAGGA Tena ‖ samayena», one line of capitals: Vin VII.41, Eᵉ)
    if place > 0 and letters(test[place]) == 'samayena' and letters(test[place - 1]) == 'tena':
        place -= 1
    return place, True


def past_vagga(test: list, start: int, w0: int, sig: str, title: str, before: list) -> int:
    """`start` after the vagga's title printed there, when it is one the base prints at the end of
    the unit before (`before`: SN 17.31, Eᵉ, «catuttho vaggo ‖ chindi»), and after its number
    (SN 12.41, Eᵉ: «gahapativaggo pañcamo ‖ pañcaverabhayā»). Named otherwise than in the base, no
    other unit would have it, and it stays (SN 4.11, Cᵉ: «rajjavaggo», «dutiyavaggo»)."""
    from foureditions.sources.layout_kinds import TITLE
    own = letters(title)
    for n in range(CLOSING_WORDS - 1, 0, -1):
        run = ''.join(letters(x) for x in test[start:start + n])
        if 'vagg' in run and start + n <= w0 \
                and all(kind_of(x, sig) == TITLE for x in test[start:start + n + 1]) \
                and _nearest(run, before[-4:]) <= CLOSING_RATE and _rate(run, own) > CLOSING_RATE:
            start += n
            break
    # (not «avijjāvaggo ‖ paṭhama samudayadhammasuttaṃ», SN 22.126, Cᵉ)
    if 0 < start < w0 and is_ordinal(letters(test[start])) and letters(test[start])[-1:] == 'o' \
            and 'vagg' in letters(test[start - 1]) \
            and all(kind_of(x, sig) == TITLE for x in test[start - 1:start + 2]):
        start += 1
    return start


#: words of the next unit's opening an end may have taken, and letters of it that must be read
#: there, the words after the end included, to know it
NEXT_WORDS = 10
NEXT_LETTERS = 12


def before_next(test: list, start: int, end: int, w1: int, base: list, after: list, sig: str) -> int:
    """`end` before the words of the next unit's opening it had taken: from them on, the witness
    reads as the next unit's text does (`after`, with its title or without it), or they are its
    first words exactly and what precedes them is the base's close; and the base does not close
    with them. They were aligned on what the base prints last and the edition does not (AN 5.79,
    Eᵉ: «navamaṃ» on «pañcimāni ‖ bhikkhave»). No word up to the anchor `w1` is given up, nor
    words of the base that what stays does not have, nor the unit's own title, printed last (Thag
    1.83, Cᵉ: «sīhattheragāthā», much like the next one's)."""
    from foureditions.sources.layout_kinds import TITLE
    own, nxt = letters(base[0]) if base else '', letters(after[0]) if after else ''
    if w1 >= end:                             # an anchor past the end was the neighbour's
        w1 = start
    tail = [letters(x) for x in base[-4:]]
    owed = None
    best = (CLOSING_RATE, end)
    for skip in range(0, 3):
        text = ''.join(letters(x) for x in list(after)[skip:skip + 2 * NEXT_WORDS])
        if len(text) < NEXT_LETTERS:
            continue
        for k in range(1, NEXT_WORDS + 1):
            c = end - k
            if c <= max(start, w1):
                break
            a = letters(test[c])
            if kind_of(test[c], sig) == TITLE and _rate(a, own) <= CLOSING_RATE and _rate(a, own) < _rate(a, nxt):
                break
            took = ''.join(letters(x) for x in test[c:end])
            if not took or _rate_up_to(took, text[:len(took)], CLOSING_RATE) > CLOSING_RATE:
                continue
            read = ''.join(letters(x) for x in test[c:end + 3])
            rate = _rate_up_to(read, text[:len(read)], CLOSING_RATE) if len(read) >= NEXT_LETTERS else 1.0
            closed = letters(test[c - 1])
            if rate > CLOSING_RATE and text.startswith(took) \
                    and any(_rate_up_to(closed, x, CLOSING_RATE) <= CLOSING_RATE for x in tail if x):
                rate = CLOSING_RATE / 2
            if rate >= best[0] or _nearest(took, base[-4:]) <= CLOSING_RATE:
                continue
            if owed is None:
                owed = _runs(base)
            kept = _runs(test[start:c])
            if any(owed[r] > kept[r] for r in _runs(test[max(start, c - 2):end])):
                continue
            best = (rate, c)
    return before_next_title(test, start, best[1], w1, base, after)


def before_next_title(test: list, start: int, end: int, w1: int, base: list, after: list) -> int:
    """`end` before the next unit's title, printed shortened or in several words (Tha-ap 13, Eᵉ:
    «samattaṃ ekatthambhika ‖ siddhatthassa»; SN 48.45, Cᵉ: «dutiya ‖ pubbārāmasuttaṃ»), with the
    place it may carry («kokāliko sāvatthi»). It is the next one's if the rest of the title or the
    next unit's text follows, or if this one's «samattaṃ» precedes."""
    if not base or not after:
        return end
    own, nxt = letters(base[0]), letters(after[0])
    if w1 >= end:
        w1 = start
    c = end - 1
    while c > max(start, w1) and _PLACE.fullmatch(letters(test[c])):
        c -= 1
    a = letters(test[c]) if c > max(start, w1) else ''
    if len(a) < CLOSING_LETTERS or not nxt.startswith(a[:-1]) or own.startswith(a[:-1]) \
            or any(letters(x).startswith(a[:-1]) for x in base[-NEXT_WORDS:]):
        return end
    if letters(test[c - 1]) == 'samattam' \
            or ''.join(letters(x) for x in test[c:end + 3]).startswith(nxt[:-1]):
        return c
    read = ''.join(letters(x) for x in test[end:end + 4])
    for skip in (1, 2, 3):
        text = ''.join(letters(x) for x in list(after)[skip:skip + NEXT_WORDS])
        if len(read) >= NEXT_LETTERS and _rate_up_to(read, text[:len(read)], CLOSING_RATE) <= CLOSING_RATE:
            return c
    return end


def is_ordinal(a: str) -> bool:
    return bool(re.fullmatch(r'(?:pathama|dutiya|tatiya|catuttha|pancama|chattha|sattama|atthama|'
                             r'navama|dasama|\w*dasama|\w*visatima)?(?:o|m|a|am)?'
                             r'|(?:patham|dutiy|tatiy|catutth|pancam|chatth|sattam|attham|navam|dasam)o', a))


def by_layout(test: list, start: int, end: int, sig: str, w0: int, w1: int,
              title: str = '', base_head: list = None, base_tail: list = None,
              before: list = (), after: list = ()) -> tuple:
    """The edges moved by the edition's layout: a colophon at the start belongs to the unit
    before, a title at the end to the unit after (unless it is the unit's own, `title`: an
    edition that prints its title after the text); the edition's own title just before the
    start, and its colophon just after the end, belong to the unit, up to a word of the
    neighbours' edges (`before`, `after`: Thag 1.22, Eᵉ, «nigrodho thero», the end of the thera
    before in the VRI too, laid out as a title)."""
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    own = letters(title)
    head = {letters(x) for x in (base_head or ())}
    tail = {letters(x) for x in (base_tail or ())}
    while start < w0 and kind_of(test[start], sig) == COLOPHON \
            and letters(test[start]) not in head:
        start += 1
    # ...nor the titles the unit closes with, in another form (Thag 1.68, Eᵉ: «ekuddāniyo thero»)
    closing, last = list(base_tail or ()), end
    while last > w1 + 1 and kind_of(test[last - 1], sig) in (TITLE, COLOPHON):
        last -= 1
    held = own_closing(test, last, sig, closing, after) if last < end else None
    held = min(held, end) if held is not None else 0
    while end > max(w1 + 1, held) and kind_of(test[end - 1], sig) == TITLE \
            and not (own and letters(test[end - 1]) == own) \
            and letters(test[end - 1]) not in tail:
        end -= 1
    # the words after the last anchor, up to `MAX_GAP` of them, are the unit's only up to a title
    # of the edition there: the unit after opens with it (SN 11.11, Cᵉ: «dutiya
    # devāsattavatapadasuttaṃ ekaṃ samayaṃ bhagavā», an opening the VRI abbreviates)
    c = max(w1 + 1, end - MAX_GAP)
    while c < end:
        if kind_of(test[c], sig) == TITLE and letters(test[c]) not in tail \
                and not (own and letters(test[c]) == own):
            mine = own_closing(test, c, sig, closing, after) or own_title_run(test, c, sig, title, after)
            if mine is None:
                end = c
                break
            c = mine
            continue
        c += 1
    # likewise the words before the first anchor, up to `MAX_GAP` of them, are the unit's only
    # from a title of the edition there on: it opens the unit (SN 43.15, Cᵉ: «…saraṇagāmiñca
    # maggaṃ anusāsanīti parāyaṇasuttāni parāyaṇañca vo bhikkhave»)
    # ...unless it is the title of the unit before, printed after its text (Thag 1.22, Cᵉ:
    # «…gāthaṃ abhāsitthāti nigrodhattheragāthā nīlā sugīvā»): the start goes after it
    theirs = letters(before[0]) if before else ''
    # the words the neighbours' text ends (begins) with, which no take-back crosses
    theirs_end = {letters(x) for x in before[-4:]} - {''}
    theirs_start = {letters(x) for x in after[:4]} - {''}
    for c in range(min(w0, start + MAX_GAP) - 1, start - 1, -1):
        if theirs and letters(test[c]) == theirs and kind_of(test[c], sig) == TITLE:
            start = c + 1
            break
    # ...nor past a title the unit opens with, or the base's first words: the later one is a line
    # inside it (SN 17.31, Eᵉ: «chindi. sāvatthi … ‖ lābhasakkārasiloko abhibhūto»; Thag 1.40, Eᵉ:
    # «sattiyā viya omaṭṭho … ‖ vaḍḍhamāno thero», the name printed after the verse)
    opening, left = set(_runs(list(base_head or ())[:SKIP + 3])), False
    for c in range(min(w0, start + MAX_GAP) - 1, start, -1):
        if kind_of(test[c], sig) == TITLE and kind_of(test[c - 1], sig) != TITLE:
            like = lambda i: common_run(letters(test[i]), own)
            n = start
            while n < c and kind_of(test[n], sig) == TITLE:
                n += 1
            # not the title the unit before closes with (Dhātuk I.12, Eᵉ), nor one a colophon
            # follows (Tha-ap 103, Cᵉ: «buddhavaggadasakaṃ paṭhamasatakaṃ samattaṃ»)
            theirs_too = _nearest(''.join(letters(x) for x in test[start:n + 1]), before[-4:]) \
                <= CLOSING_RATE or _nearest(''.join(letters(x) for x in test[start:n]), before[-4:]) \
                <= CLOSING_RATE or any(kind_of(x, sig) == COLOPHON for x in test[start:c])
            theirs_too = theirs_too and _rate(letters(test[start]), own) > CLOSING_RATE  # (Pv 17, Eᵉ)
            its = n > start and letters(test[start]) not in theirs_end and not theirs_too \
                and like(start) >= like(c) and 'namo' not in {letters(x) for x in test[start:c]}
            if not its and not opening & set(_runs(test[start:c])):
                start = c
                break
            # a vagga's title before it is left (SN 17.31, Eᵉ: «catuttho vaggo ‖ chindi»); alone,
            # the later title opens the unit (SN 15.1, Eᵉ)
            v = max((x + 1 for x in range(start, n) if re.search('vagg|samyutt', letters(test[x]))
                     and letters(test[x]) != own and letters(test[x]) not in head), default=start)
            while start < v < n and is_ordinal(letters(test[v])) and letters(test[v])[-1:] == 'o':
                v += 1
            if v > start:
                start, left = (v if v < n else c), True
            break
    # the unit's title in another form just before the start, whatever its layout (Tha-ap 520,
    # Eᵉ: «…apadānaṃ samattaṃ ghosasaññaka», laid out in the colophon line before)
    if start > 0 and title and like_title(test[start - 1], title) and start <= w0 \
            and letters(test[start - 1]) not in theirs_end and letters(test[start - 1]) != theirs:
        start -= 1
    start, closed = place_before(test, start, sig, head, theirs_end | {theirs}, title)
    k = TAKE_BACK if closed or left else 0
    # a start on the unit's own title takes no title before it (Vin III.34, Cᵉ: the rule before
    # closes with «sattamasikkhāpadaṃ», laid out as a title)
    while start > 0 and k < TAKE_BACK and kind_of(test[start - 1], sig) == TITLE \
            and not (own and letters(test[start]) == own) \
            and letters(test[start - 1]) not in theirs_end \
            and letters(test[start - 1]) != theirs:
        start -= 1
        k += 1
    start = past_vagga(test, start, w0, sig, title, before)
    # the next unit's title in another form, last, is the next unit's (Tha-ap 520, Eᵉ:
    # «…apadānaṃ samattaṃ sabbaphaladāyaka»)
    if after and end - 1 > w1 and like_title(test[end - 1], after[0]) \
            and not (title and like_title(test[end - 1], title)) \
            and letters(test[end - 1]) not in tail:
        end -= 1
    # the closing formula goes with its last word (Thag 1.47, Cᵉ: «āyasmā ujjayo thero gāthaṃ ‖
    # abhāsitthāti ujjayattheragāthā»: the VRI does not print it)
    if 0 < end < len(test) and letters(test[end]).startswith('abhasi') \
            and letters(test[end - 1]) in ('gatham', 'gathayo'):
        end += 1
    # the titles the base closes with, printed after the text
    if end < len(test) and kind_of(test[end], sig) in (TITLE, COLOPHON):
        end = own_closing(test, end, sig, closing, after) or end
    # the unit's own title printed after its text is the unit's, whatever was aligned on it
    # (Thag 1.22, Cᵉ: «…gāthaṃ abhāsitthāti cittakattheragāthā», where the next unit's title,
    # «gosālattheragāthā», was aligned)
    if own and end < len(test) and _rate(letters(test[end]), own) <= CLOSING_RATE \
            and (not after or _rate(letters(test[end]), own) < _rate(letters(test[end]), letters(after[0]))) \
            and kind_of(test[end], sig) in (TITLE, COLOPHON) \
            and (_whole_title(test[end]) or end + 1 == len(test) or kind_of(test[end + 1], sig) != TITLE):
        end += 1                    # not the first word of the next one (Vin VI.103, Cᵉ)
    k = 0
    while end < len(test) and k < TAKE_BACK and kind_of(test[end], sig) == COLOPHON \
            and letters(test[end]) not in theirs_start \
            and not (after and (end + 1 == len(test) or kind_of(test[end + 1], sig) != COLOPHON)
                     and not is_ordinal(letters(test[end])) and like_title(test[end], after[0])
                     and not like_title(test[end], title)):
        end += 1
        k += 1
    return start, end


def layout_edge(test: list, start: int, floor: int, sig: str) -> int:
    """Where the unit starts when its neighbour's text was not found: the edition's own title
    before `start` is taken, and the start goes back to just after the nearest colophon or
    title of the edition between `floor` and there; with none, to `floor` (the edge of today's
    recorte). Words of the edition are never dropped without a mark of its layout."""
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    j = start
    while j > floor and kind_of(test[j - 1], sig) == TITLE:
        j -= 1
    for c in range(j - 1, floor - 1, -1):
        k = kind_of(test[c], sig)
        if k == COLOPHON:
            return c + 1
        if k == TITLE:
            # a title found there opens the unit (its own, in another form), and comes with it
            while c > floor and kind_of(test[c - 1], sig) == TITLE:
                c -= 1
            return c
    return floor


def own_title_at(test: list, lo: int, hi: int, sig: str, title: str):
    """The witness word in `test[lo:hi]`, nearest `hi`, that the edition lays out as a title and
    whose letters are those of the unit's own title (the base's first word), or None (Vin III.34,
    Cᵉ: «aṭṭhamasikkhāpadaṃ», with an opening the BJT abbreviates, «sāvatthinidānaṃ»)."""
    from foureditions.sources.layout_kinds import TITLE
    own = letters(title)
    if not own:
        return None
    found = [c for c in range(max(lo, 0), min(hi, len(test))) if kind_of(test[c], sig) == TITLE]
    for c in reversed(found):
        if letters(test[c]) == own:
            return c
    # ...or in another spelling (Pv 17, Eᵉ: «maṭṭakuṇḍalīpetavatthu»), only if it is not as near
    # another title there
    near = [c for c in found if len(own) >= 2 * CLOSING_LETTERS and _rate(letters(test[c]), own) <= CLOSING_RATE / 2]
    return near[0] if len(near) == 1 else None


#: a stretch longer than this many times the base (plus `LONG_PLUS` words) has an anchor in a
#: neighbouring unit: the neighbour is then looked for inside it (SN 11.11, Cᵉ: the last anchor
#: falls in the sutta after, which repeats this one's text)
LONG_TIMES = 1.5
LONG_PLUS = 20


def inner_end(base: list, test: list, start: int, end: int, after: list, sig: str = ''):
    """Where the unit ends when the unit after (`after`, its first base words) opens inside
    `test[start:end]` and the base's last words end just before it; None otherwise. A title of
    the edition in the words between opens the unit after."""
    if not after or end - start <= LONG_TIMES * len(base) + LONG_PLUS:
        return None
    k = min(EDGE_WORDS, len(after))
    rate, p, _ = _match(after[:k], test, start + 1, end, start + 1)
    if p is None or rate > MAX_COST:
        return None
    f, how = end_of(base, test, len(base) - 1, p - 1, after)
    if f is None or how != 'tras la unidad anterior' or not (p <= f <= p + MAX_GAP):
        return None
    if sig:
        from foureditions.sources.layout_kinds import TITLE
        tail = {letters(x) for x in base[-EDGE_WORDS:]}
        for c in range(max(start + 1, f - MAX_GAP), f):
            if kind_of(test[c], sig) == TITLE and letters(test[c]) not in tail:
                return c
    return f


def inner_start(base: list, test: list, start: int, end: int, before: list):
    """`inner_end` at the start: where the unit begins when the unit before (`before`, its last
    base words) ends inside `test[start:end]` and the base's first words begin just after it."""
    if not before or end - start <= LONG_TIMES * len(base) + LONG_PLUS:
        return None
    k = min(EDGE_WORDS, len(before))
    rate, _, q = _match(before[-k:], test, start, end - 1, end - 1)
    if q is None or rate > MAX_COST:
        return None
    s, how = start_of(base, test, 0, q + 1, before)
    if s is None or how != 'tras la unidad anterior' or not (q + 1 - MAX_GAP <= s <= q + 1):
        return None
    return s


def layout_end(test: list, end: int, ceil: int, sig: str) -> int:
    """`layout_edge` at the end: the edition's own colophon after `end` is taken, and the end
    goes forward to just before the nearest title or colophon between there and `ceil`; with
    none, to `ceil`."""
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    j = end
    while j < ceil and kind_of(test[j], sig) == COLOPHON:
        j += 1
    for c in range(j, ceil):
        if kind_of(test[c], sig) in (COLOPHON, TITLE):
            return c
    return ceil


#: **Edges set by hand** (Jorge, 2026-12-12: «crea las excepciones … para que el algoritmo sepa
#: qué hacer específicamente en esos puntos»). Words of a neighbouring unit that the rules leave at
#: an edge, each read: `(unit, siglum) → {'start': words to drop at the start, 'end': words to
#: drop at the end}`. An exception applies only when the edge holds exactly those words (by
#: letters); otherwise it does nothing and is reported, so that a stale one is seen.
EXCEPTIONS = {
    # the PTS heads SN 11.12 «Devā (or …)»: its first word stays after «sappuriso itīti»
    ('SN 11.11', 'Ee'): {'end': ('devā',)},
    # «cattārimāni bhikkhave kammāni…» opens AN 4.235 in the PTS
    ('AN 4.234', 'Ee'): {'end': ('cattārimāni',)},
    # the last word of the BJT's summary verse of the vagga before
    ('AN 4.90', 'Ce'): {'start': ('samaṇamacala',)},
}


def by_exception(test: list, start: int, end: int, uid: str, sig: str) -> tuple:
    """`(start, end, how)`: the edges after `EXCEPTIONS`; `how` is None without an exception for
    the unit and edition, else 'aplicada' or 'sin efecto'."""
    rule = EXCEPTIONS.get((uid, sig))
    if not rule:
        return start, end, None
    how = 'aplicada'
    drop = [letters(x) for x in rule.get('start', ())]
    if drop:
        if [letters(x) for x in test[start:start + len(drop)]] == drop:
            start += len(drop)
        else:
            how = 'sin efecto'
    drop = [letters(x) for x in rule.get('end', ())]
    if drop:
        if [letters(x) for x in test[max(start, end - len(drop)):end]] == drop:
            end -= len(drop)
        else:
            how = 'sin efecto'
    return start, end, how

