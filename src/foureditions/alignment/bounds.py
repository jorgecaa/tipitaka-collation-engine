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


def letters(word: str) -> str:
    """The word's letters, lower case and without diacritics (`ā`→`a`, `ṃ`→`m`): edges are found
    across spelling, not decided by it."""
    t = unicodedata.normalize('NFD', str(word).lower()).encode('ascii', 'ignore').decode()
    return ''.join(c for c in t if 'a' <= c <= 'z')


def coded(words: list) -> tuple:
    """`(codes, owner)`: the letters of `words` as integers and, per letter, its word's index."""
    codes, owner = [], []
    for k, w in enumerate(words):
        for c in letters(w):
            codes.append(ord(c))
            owner.append(k)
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


def fewest(tries: list) -> tuple:
    """Of `(rate, skip, word)` tries, the one with the fewest words left out whose rate is within
    `SKIP_GAIN` of the best."""
    best = min(t[0] for t in tries)
    return min((t for t in tries if t[0] <= best + SKIP_GAIN), key=lambda t: (t[1], t[0]))


def _match(words: list, test: list, lo: int, hi: int, guess_w: int) -> tuple:
    """`(rate, first, last)`: `words` (as letters) aligned semi-globally against `test[lo:hi]`;
    `first`/`last` the witness words where the alignment begins and ends (inclusive), or
    `(1.0, None, None)` with nothing to align."""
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
    rate, skip, clear = fewest(tries)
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
    if whole is not None and whole[0] <= MAX_COST:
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
    while end > w1 + 1 and kind_of(test[end - 1], sig) == TITLE \
            and not (own and letters(test[end - 1]) == own) \
            and letters(test[end - 1]) not in tail:
        end -= 1
    # the words after the last anchor, up to `MAX_GAP` of them, are the unit's only up to a title
    # of the edition there: the unit after opens with it (SN 11.11, Cᵉ: «dutiya
    # devāsattavatapadasuttaṃ ekaṃ samayaṃ bhagavā», an opening the VRI abbreviates)
    for c in range(max(w1 + 1, end - MAX_GAP), end):
        if kind_of(test[c], sig) == TITLE and letters(test[c]) not in tail \
                and not (own and letters(test[c]) == own):
            end = c
            break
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
    for c in range(min(w0, start + MAX_GAP) - 1, start, -1):
        if kind_of(test[c], sig) == TITLE and kind_of(test[c - 1], sig) != TITLE:
            start = c
            break
    # the unit's title in another form just before the start, whatever its layout (Tha-ap 520,
    # Eᵉ: «…apadānaṃ samattaṃ ghosasaññaka», laid out in the colophon line before)
    if start > 0 and title and like_title(test[start - 1], title) and start <= w0 \
            and letters(test[start - 1]) not in theirs_end and letters(test[start - 1]) != theirs:
        start -= 1
    k = 0
    # a start on the unit's own title takes no title before it (Vin III.34, Cᵉ: the rule before
    # closes with «sattamasikkhāpadaṃ», laid out as a title)
    while start > 0 and k < TAKE_BACK and kind_of(test[start - 1], sig) == TITLE \
            and not (own and letters(test[start]) == own) \
            and letters(test[start - 1]) not in theirs_end \
            and letters(test[start - 1]) != theirs:
        start -= 1
        k += 1
    # the next unit's title in another form, last, is the next unit's (Tha-ap 520, Eᵉ:
    # «…apadānaṃ samattaṃ sabbaphaladāyaka»)
    if after and end - 1 > w1 and like_title(test[end - 1], after[0]) \
            and not (title and like_title(test[end - 1], title)) \
            and letters(test[end - 1]) not in tail:
        end -= 1
    # the unit's own title printed after its text is the unit's, whatever was aligned on it
    # (Thag 1.22, Cᵉ: «…gāthaṃ abhāsitthāti cittakattheragāthā», where the next unit's title,
    # «gosālattheragāthā», was aligned)
    if own and end < len(test) and letters(test[end]) == own \
            and kind_of(test[end], sig) in (TITLE, COLOPHON):
        end += 1
    k = 0
    while end < len(test) and k < TAKE_BACK and kind_of(test[end], sig) == COLOPHON \
            and letters(test[end]) not in theirs_start:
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
    for c in range(min(hi, len(test)) - 1, max(lo, 0) - 1, -1):
        if letters(test[c]) == own and kind_of(test[c], sig) == TITLE:
            return c
    return None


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

