# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""Rows and variants of the collation, in C (`PLAN-cython-colacion.md`, phase 6).

- `windows(lemmas, readings, minimum)`: the windows of `collate.transposed` for one run of one
  witness. Each entry comes as two tuples of integer codes (one per canonical form); a window
  `[a, b)` is a transposition when its lemma codes and its reading codes are the same multiset in
  another order and number at least `minimum`. The Python version re-sorted both lists for every
  window; here the difference of the two multisets is kept as the window shrinks.
- `cells(column, words, Word, Text)`: `collate._cell` for the cells of one row of the table.
- `close_words(a, b, least)` and `weighted_pairs(...)`: the two loops of
  `collate._silence_at_own_mark` that grow with the product of the two texts.
"""
from libc.stdlib cimport calloc, free, malloc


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


def rows(list columns, list witnesses, dict words_of, Word, Text):
    """`[[collate._cell(c, words_of.get(w)) for c, w in zip(col, witnesses)] for col in
    columns]`: the text of each cell as a `Text` of `Word`s, each word carrying the origin of
    the witness word its token came from (the token's `w`). The same objects as the Python, made
    without running `Word.__new__`/`Text.__new__` frame by frame."""
    cdef list out = [], row, parts, ws
    cdef object col, cell, t, piece, k, words, src, w, o
    cdef Py_ssize_t j, nw = len(witnesses)
    new = str.__new__
    words_by_column = [words_of.get(x) for x in witnesses]
    for col in columns:
        row = []
        j = 0
        for cell in col:
            if j >= nw:
                break
            words = words_by_column[j]
            j += 1
            if not cell:
                row.append('')
                continue
            ws = []
            for t in cell:
                if type(t) is dict or isinstance(t, dict):
                    piece = (<dict>t).get('t', '').strip()
                    k = (<dict>t).get('w')
                else:
                    piece = str(t).strip()
                    k = None
                if not piece:
                    continue
                if words is not None and k is not None and k < len(words):
                    o = getattr(words[k], 'origin', ())
                else:
                    o = ()
                w = new(Word, piece)
                w.origin = tuple(o)
                ws.append(w)
            if ws:
                text = new(Text, ' '.join(ws))
            else:
                text = new(Text, '')
            text.words = tuple(ws)
            row.append(text)
        out.append(row)
    return out


def close_words(list a, list b, double least):
    """`[(i, k), ...]`: the words of `a` and `b`, all of over three letters, whose letters alone,
    in any order, already allow a likeness of `least`. `difflib`'s ratio is never above this
    bound (`quick_ratio`), so the pairs left out need not be measured."""
    cdef Py_ssize_t na = len(a), nb = len(b), i, k, c, ncod, common, la, lb
    cdef dict code = {}
    cdef str w
    cdef Py_UCS4 ch
    cdef list out = []
    cdef int *ca = NULL
    cdef int *cb = NULL
    for w in a:
        for ch in w:
            if ch not in code:
                code[ch] = len(code)
    for w in b:
        for ch in w:
            if ch not in code:
                code[ch] = len(code)
    ncod = len(code)
    if not (na and nb and ncod):
        return out
    try:
        ca = <int *> calloc(na * ncod, sizeof(int))
        cb = <int *> calloc(nb * ncod, sizeof(int))
        if ca == NULL or cb == NULL:
            raise MemoryError()
        for i in range(na):
            for ch in <str> a[i]:
                ca[i * ncod + <Py_ssize_t> code[ch]] += 1
        for k in range(nb):
            for ch in <str> b[k]:
                cb[k * ncod + <Py_ssize_t> code[ch]] += 1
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
        free(ca)
        free(cb)
    return out


def weighted_pairs(list base, list witness, set alike, list weights, double less, double opening):
    """`collate._weighted_pairs_py`, in C: the same pairs."""
    cdef Py_ssize_t n = len(base), m = len(witness), i, k, nb, nw, width = m + 1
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
    nb = max(base) + 1
    nw = max(witness) + 1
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
            b[i] = base[i]
            weight[i] = weights[i]
        for k in range(m):
            w[k] = witness[k]
        for i in range(nb * nw):
            score[i] = low
        for i, k in alike:
            score[i * nw + k] = less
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
