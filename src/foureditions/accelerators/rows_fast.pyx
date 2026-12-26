# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""Rows and variants of the collation, in C (`PLAN-cython-colacion.md`, phase 6). The rows themselves are made
by `text_fast.table_rows`.

- `windows(lemmas, readings, minimum)`: the windows of `collate.transposed` for one run of one
  witness. Each entry comes as two tuples of integer codes (one per canonical form); a window
  `[a, b)` is a transposition when its lemma codes and its reading codes are the same multiset in
  another order and number at least `minimum`. The Python version re-sorted both lists for every
  window; here the difference of the two multisets is kept as the window shrinks.
- `close_words(a, b, least)`, `weighted_pairs(...)` and `pairs_free_at_marks(...)`: the loops of
  `collate._silence_at_own_mark` and `_free_moved_words` that grow with the product of the two texts.
"""
from libc.stdint cimport int32_t
from libc.stdlib cimport calloc, free, malloc

from foureditions.accelerators.ids_fast cimport Ids
from foureditions.accelerators.ints_fast cimport Ints, ints_new


def windows(list lemmas, list readings, int minimum, int ncodes):
    """`[(a, b - 1), ...]` in run positions, chosen as `collate.transposed` chooses them: from
    each `a`, the longest window that qualifies, then on from its end; otherwise `a + 1`."""
    cdef int r = len(lemmas)
    cdef int *count = <int *>calloc(ncodes + 1, sizeof(int))
    if count == NULL:
        raise MemoryError('no hay memoria para las transposiciones')
    cdef int a, b, k, c, nonzero, total
    cdef tuple t
    cdef list out = []
    try:
        a = 0
        while a < r:
            # the window [a, r): differences lemma - reading per code
            nonzero = 0
            total = 0
            for k in range(a, r):
                t = <tuple>lemmas[k]
                total += len(t)
                for c in t:
                    count[c] += 1
                    if count[c] == 1:
                        nonzero += 1
                    elif count[c] == 0:
                        nonzero -= 1
                for c in <tuple>readings[k]:
                    count[c] -= 1
                    if count[c] == -1:
                        nonzero += 1
                    elif count[c] == 0:
                        nonzero -= 1
            found = -1
            b = r
            while b >= a + minimum:
                if nonzero == 0 and total >= minimum and _differ(lemmas, readings, a, b):
                    found = b
                    break
                # drop entry b - 1
                k = b - 1
                t = <tuple>lemmas[k]
                total -= len(t)
                for c in t:
                    count[c] -= 1
                    if count[c] == 0:
                        nonzero -= 1
                    elif count[c] == -1:
                        nonzero += 1
                for c in <tuple>readings[k]:
                    count[c] += 1
                    if count[c] == 0:
                        nonzero -= 1
                    elif count[c] == 1:
                        nonzero += 1
                b -= 1
            # clear what is left of the window
            for k in range(a, b):
                for c in <tuple>lemmas[k]:
                    count[c] = 0
                for c in <tuple>readings[k]:
                    count[c] = 0
            if found >= 0:
                out.append((a, found - 1))
                a = found
            else:
                a += 1
        return out
    finally:
        free(count)


cdef bint _differ(list lemmas, list readings, int a, int b):
    """`lemmas != lect` for the window: the concatenations differ as sequences."""
    cdef list x = [], y = []
    cdef int k
    for k in range(a, b):
        x.extend(<tuple>lemmas[k])
        y.extend(<tuple>readings[k])
    return x != y


cdef int _letter(Py_UCS4 *known, int *many, Py_UCS4 ch) noexcept:
    """The number of a letter among those of `known`, few; a new one if it was not there."""
    cdef int k
    for k in range(many[0]):
        if known[k] == ch:
            return k
    known[many[0]] = ch
    many[0] += 1
    return many[0] - 1


def alike_codes(list base, list witness, forms, alike, double least):
    """`collate._alike_codes_py`, in C: `(codes of the base, of the witness, pairs)`, the pairs of
    codes of different words that are alike one after another in one array. `forms`: the functions
    under which two words with one form are alike; `alike(b, w)`: what is asked of the rest, of
    those whose letters allow it (`close_words`)."""
    cdef Ids ids = Ids(), of
    cdef Py_ssize_t n = len(base), m = len(witness), i, k, nb, nd, many = 0
    cdef Ints b = ints_new(n), w = ints_new(m), form, out
    cdef unsigned char *there = NULL      # which words are of the witness
    cdef unsigned char *said = NULL       # base word × word: already alike
    cdef list of_b, of_w
    cdef Ints place
    for i in range(n):
        b.p[i] = ids.code(base[i])
    nb = ids.many                         # the words of the base have the first numbers
    for k in range(m):
        w.p[k] = ids.code(witness[k])
    nd = ids.many
    try:
        there = <unsigned char *> calloc(nd + 1, 1)
        said = <unsigned char *> calloc(nb * nd + 1, 1)
        if there == NULL or said == NULL:
            raise MemoryError()
        for k in range(m):
            there[w.p[k]] = 1
        for f in forms:
            of = Ids()
            form = ints_new(nd)
            for i in range(nd):
                form.p[i] = of.code(f(ids.form(i)))
            for i in range(nb):
                for k in range(nd):
                    if form.p[i] == form.p[k] and i != k and there[k]:
                        said[i * nd + k] = 1
        of_b = [ids.form(i) for i in range(nb)]
        of_w, place, i = [], ints_new(nd), 0
        for k in range(nd):
            if there[k]:
                place.p[i] = <int32_t> k
                of_w.append(ids.form(k))
                i += 1
        for i, k in close_words(of_b, of_w, least):
            k = place.p[k]
            if i != k and not said[i * nd + k] and alike(of_b[i], ids.form(k)):
                said[i * nd + k] = 1
        for i in range(nb * nd):
            many += said[i]
        out = ints_new(2 * many)
        many = 0
        for i in range(nb):
            for k in range(nd):
                if said[i * nd + k]:
                    out.p[many] = <int32_t> i
                    out.p[many + 1] = <int32_t> k
                    many += 2
        return b, w, out
    finally:
        free(there)
        free(said)


def close_words(list a, list b, double least):
    """`[(i, k), ...]`: the words of `a` and `b`, all of over three letters, whose letters alone,
    in any order, already allow a likeness of `least`. `difflib`'s ratio is never above this
    bound (`quick_ratio`), so the pairs left out need not be measured."""
    cdef Py_ssize_t na = len(a), nb = len(b), i, k, c, ncod, common, la, lb
    cdef Py_ssize_t letters = 0
    cdef str w
    cdef Py_UCS4 ch
    cdef Py_UCS4 *known = NULL
    cdef int many = 0
    cdef list out = []
    cdef int *ca = NULL
    cdef int *cb = NULL
    for w in a:
        letters += len(w)
    for w in b:
        letters += len(w)
    if not (na and nb and letters):
        return out
    try:
        known = <Py_UCS4 *> malloc(letters * sizeof(Py_UCS4))
        if known == NULL:
            raise MemoryError()
        for w in a:
            for ch in w:
                _letter(known, &many, ch)
        for w in b:
            for ch in w:
                _letter(known, &many, ch)
        ncod = many
        ca = <int *> calloc(na * ncod, sizeof(int))
        cb = <int *> calloc(nb * ncod, sizeof(int))
        if ca == NULL or cb == NULL:
            raise MemoryError()
        for i in range(na):
            for ch in <str> a[i]:
                ca[i * ncod + _letter(known, &many, ch)] += 1
        for k in range(nb):
            for ch in <str> b[k]:
                cb[k * ncod + _letter(known, &many, ch)] += 1
        for i in range(na):
            la = len(<str> a[i])
            if la <= 3:
                continue
            for k in range(nb):
                lb = len(<str> b[k])
                if lb <= 3 or 2.0 * (la if la < lb else lb) < least * (la + lb):
                    continue
                common = 0
                for c in range(ncod):
                    common += min(ca[i * ncod + c], cb[k * ncod + c])
                if 2.0 * common >= least * (la + lb):
                    out.append((i, k))
    finally:
        free(known)
        free(ca)
        free(cb)
    return out


def weighted_pairs(Ints base, Ints witness, Ints alike, list weights, double less, double opening):
    """`collate._weighted_pairs_py`, in C: the same pairs."""
    cdef Py_ssize_t n = base.n, m = witness.n, i, k, at_, nb = 0, nw = 0, width = m + 1
    cdef double low = -1e18, v, x, y, z, best
    cdef int s, q, u, r
    cdef unsigned char t
    cdef int *b = NULL
    cdef int *w = NULL
    cdef double *score = NULL
    cdef double *weight = NULL
    cdef double *room = NULL
    cdef unsigned char *came = NULL
    cdef double *P
    cdef double *X
    cdef double *Y
    cdef double *nP
    cdef double *nX
    cdef double *nY
    cdef double *swap
    cdef list pairs = []
    if not n or not m:
        return pairs
    for i in range(n):
        nb = max(nb, base.p[i] + 1)
    for k in range(m):
        nw = max(nw, witness.p[k] + 1)
    try:
        b = <int *> malloc(n * sizeof(int))
        w = <int *> malloc(m * sizeof(int))
        score = <double *> malloc(nb * nw * sizeof(double))
        weight = <double *> malloc(n * sizeof(double))
        room = <double *> malloc(6 * width * sizeof(double))
        came = <unsigned char *> calloc((n + 1) * width, 1)
        if not (b and w and score and weight and room and came):
            raise MemoryError()
        for i in range(n):
            b[i] = base.p[i]
            weight[i] = weights[i]
        for k in range(m):
            w[k] = witness.p[k]
        for i in range(nb * nw):
            score[i] = low
        for at_ in range(0, alike.n, 2):
            score[alike.p[at_] * nw + alike.p[at_ + 1]] = less
        # a word of both sides has the same code on both
        for i in range(min(nb, nw)):
            score[i * nw + i] = 1.0
        P, X, Y = room, room + width, room + 2 * width
        nP, nX, nY = room + 3 * width, room + 4 * width, room + 5 * width
        for k in range(width):
            P[k] = X[k] = low
            Y[k] = -opening if k else low
            came[k] = 32 if k else 0
        P[0] = 0.0
        for i in range(1, n + 1):
            for k in range(width):
                q = r = 0
                if k:
                    v = score[b[i - 1] * nw + w[k - 1]]
                    x, y, z = P[k - 1], X[k - 1], Y[k - 1]
                    q = 0 if x >= y and x >= z else (1 if y >= z else 2)
                    best = x if q == 0 else (y if q == 1 else z)
                    nP[k] = best + (low if v == low else v * weight[i - 1])
                    x, y, z = nP[k - 1] - opening, nX[k - 1] - opening, nY[k - 1]
                    r = 2 if z >= x and z >= y else (0 if x >= y else 1)
                    nY[k] = z if r == 2 else (x if r == 0 else y)
                else:
                    nP[0] = nY[0] = low
                x, y, z = P[k] - opening, X[k], Y[k] - opening
                u = 1 if y >= x and y >= z else (0 if x >= z else 2)
                nX[k] = y if u == 1 else (x if u == 0 else z)
                came[i * width + k] = q + 4 * u + 16 * r
            swap = P; P = nP; nP = swap
            swap = X; X = nX; nX = swap
            swap = Y; Y = nY; nY = swap
        s = 0 if P[m] >= X[m] and P[m] >= Y[m] else (1 if X[m] >= Y[m] else 2)
        i, k = n, m
        while i and k:
            t = came[i * width + k]
            if s == 0:
                pairs.append((i - 1, k - 1))
                s = t & 3
                i -= 1
                k -= 1
            elif s == 1:
                s = (t >> 2) & 3
                i -= 1
            else:
                s = (t >> 4) & 3
                k -= 1
    finally:
        free(b)
        free(w)
        free(score)
        free(weight)
        free(room)
        free(came)
    pairs.reverse()
    return pairs


def pairs_free_at_marks(Ints base, Ints witness, Ints alike, set marks):
    """`collate._pairs_free_at_marks_py`, in C: the same pairs. The words come as codes, `alike` as
    pairs of codes, one after another, of different words that are alike (`alike_codes`)."""
    cdef Py_ssize_t n = base.n, m = witness.n, i, k, at_, nb = 0, nw = 0, width = 3 * (m + 1), at
    cdef double low = float('-inf'), x, y, z, best
    cdef int s, q
    cdef bint free_
    cdef int *b = NULL
    cdef int *w = NULL
    cdef double *score = NULL
    cdef double *room = NULL
    cdef double *up
    cdef double *here
    cdef double *swap
    cdef unsigned char *came = NULL
    cdef list pairs = []
    if not n or not m:
        return pairs
    for i in range(n):
        nb = max(nb, base.p[i] + 1)
    for k in range(m):
        nw = max(nw, witness.p[k] + 1)
    try:
        b = <int *> malloc(n * sizeof(int))
        w = <int *> malloc(m * sizeof(int))
        score = <double *> malloc(nb * nw * sizeof(double))
        room = <double *> malloc(2 * width * sizeof(double))
        came = <unsigned char *> calloc((n + 1) * width, 1)
        if not (b and w and score and room and came):
            raise MemoryError()
        for i in range(n):
            b[i] = base.p[i]
        for k in range(m):
            w[k] = witness.p[k]
        for i in range(nb * nw):
            score[i] = low
        for at_ in range(0, alike.n, 2):
            score[alike.p[at_] * nw + alike.p[at_ + 1]] = 2.0
        for i in range(min(nb, nw)):            # a word of both sides has the same code on both
            score[i * nw + i] = 3.0
        up, here = room, room + width
        # states: 0 a pair, 1 base word alone, 2 witness word alone; on a tie, the first
        for i in range(n + 1):
            free_ = i in marks
            for k in range(m + 1):
                at = 3 * k
                here[at] = here[at + 1] = here[at + 2] = low
                if i and k and score[b[i - 1] * nw + w[k - 1]] != low:
                    x, y, z = up[at - 3], up[at - 2], up[at - 1]
                    q = 0 if x >= y and x >= z else (1 if y >= z else 2)
                    best = x if q == 0 else (y if q == 1 else z)
                    here[at] = best + score[b[i - 1] * nw + w[k - 1]]
                    came[i * width + at] = q
                if not i and not k:
                    here[0] = 0.0
                if i:
                    x, y, z = up[at] - 1.5, up[at + 1] - 0.5, up[at + 2] - 1.5
                    q = 0 if x >= y and x >= z else (1 if y >= z else 2)
                    here[at + 1] = x if q == 0 else (y if q == 1 else z)
                    came[i * width + at + 1] = q
                if k:
                    x = here[at - 3] - (0.5 if free_ else 1.5)
                    y = here[at - 2] - (0.5 if free_ else 1.5)
                    z = here[at - 1] - (0.0 if free_ else 0.5)
                    q = 0 if x >= y and x >= z else (1 if y >= z else 2)
                    here[at + 2] = x if q == 0 else (y if q == 1 else z)
                    came[i * width + at + 2] = q
            swap = up; up = here; here = swap
        at = 3 * m
        s = 0 if up[at] >= up[at + 1] and up[at] >= up[at + 2] else (1 if up[at + 1] >= up[at + 2] else 2)
        i, k = n, m
        while i or k:
            q = came[i * width + 3 * k + s]
            if s == 0:
                if not i or not k:
                    break
                i -= 1
                k -= 1
                pairs.append((i, k))
            elif s == 1:
                i -= 1
            else:
                k -= 1
            s = q
    finally:
        free(b)
        free(w)
        free(score)
        free(room)
        free(came)
    pairs.reverse()
    return pairs
