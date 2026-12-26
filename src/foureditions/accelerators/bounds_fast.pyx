# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""`alignment.bounds.semiglobal_py` in C: same costs, same tie order, same result.

`match` is `alignment.bounds._match` whole: the letters of the words and the word each belongs to go
into C arrays, without a Python list of numbers in between."""
from libc.stdlib cimport malloc, free, abs as cabs


cdef int _semiglobal(const long *H, long n, const long *W, long m, long guess, long *out) except -1:
    """`out`: cost, start and end. `n` and `m` are not 0."""
    cdef long i, j, best, s, up, left, sub, bj = -1, bc = 0, bd = 0
    cdef long *room = <long *> malloc(4 * (m + 1) * sizeof(long))
    cdef long *prev = room
    cdef long *cur = room + (m + 1)
    cdef long *start = room + 2 * (m + 1)
    cdef long *cst = room + 3 * (m + 1)
    cdef long *tmp
    if room == NULL:
        raise MemoryError()
    for j in range(m + 1):
        prev[j] = 0
        start[j] = j
    for i in range(1, n + 1):
        cur[0] = i
        cst[0] = 0
        for j in range(1, m + 1):
            sub = prev[j - 1] + (0 if H[i - 1] == W[j - 1] else 1)
            best = sub
            s = start[j - 1]
            up = prev[j] + 1
            if up < best or (up == best and cabs(start[j] - guess) < cabs(s - guess)):
                best = up
                s = start[j]
            left = cur[j - 1] + 1
            if left < best or (left == best and cabs(cst[j - 1] - guess) < cabs(s - guess)):
                best = left
                s = cst[j - 1]
            cur[j] = best
            cst[j] = s
        tmp = prev; prev = cur; cur = tmp
        tmp = start; start = cst; cst = tmp
    for j in range(1, m + 1):
        if bj < 0 or prev[j] < bc or (prev[j] == bc and cabs(start[j] - guess) < bd):
            bj = j
            bc = prev[j]
            bd = cabs(start[j] - guess)
    out[0], out[1], out[2] = bc, start[bj], bj
    free(room)
    return 0


def semiglobal(list h, list w, long guess):
    cdef long n = len(h), m = len(w), i
    cdef long out[3]
    cdef long *H
    if n == 0 or m == 0:
        return n, 0, 0
    H = <long *> malloc((n + m) * sizeof(long))
    if H == NULL:
        raise MemoryError()
    try:
        for i in range(n):
            H[i] = h[i]
        for i in range(m):
            H[n + i] = w[i]
        _semiglobal(H, n, H + n, m, guess, out)
        return out[0], out[1], out[2]
    finally:
        free(H)


def match(list words, list test, long lo, long guess_w):
    """`alignment.bounds._match`: `words` and `test` (the witness words from `lo` on), each as its
    letters."""
    cdef long n = 0, m = 0, k = 0, i, g
    cdef long out[3]
    cdef long *H
    cdef long *W
    cdef long *owner
    cdef str w
    cdef Py_UCS4 c
    for w in words:
        n += len(w)
    for w in test:
        m += len(w)
    if n == 0 or m == 0:
        return 1.0, None, None
    H = <long *> malloc((n + 2 * m) * sizeof(long))
    if H == NULL:
        raise MemoryError()
    W, owner = H + n, H + n + m
    try:
        for w in words:
            for c in w:
                H[k] = <long> c
                k += 1
        k, i, g = 0, 0, m
        for w in test:
            if g == m and i >= guess_w - lo and len(w):
                g = k
            for c in w:
                W[k] = <long> c
                owner[k] = i
                k += 1
            i += 1
        _semiglobal(H, n, W, m, g, out)
        if out[1] >= m or out[2] < 1:
            return 1.0, None, None
        return out[0] / <double> n, lo + owner[out[1]], lo + owner[out[2] - 1]
    finally:
        free(H)


# ------------------------------------------------------------------ letters against letters
cdef int _table(str a, str b, int what) except -1:
    """What the small tables of `alignment.bounds` and `bounds_settle` say of two texts, row by row:
    0 the edit distance, 1 the edits from `a` to a beginning of `b`, 2 the longest run of letters in
    common, 3 the letters of `a` that are in `b` in the same order."""
    cdef Py_ssize_t n = len(a), m = len(b), i, j
    cdef int best = 0, v
    cdef bint edits = what < 2
    cdef Py_UCS4 ca
    cdef Py_UCS4 *w = <Py_UCS4 *> malloc((m + 1) * sizeof(Py_UCS4))
    cdef int *room = <int *> malloc(2 * (m + 1) * sizeof(int))
    cdef int *prev = room
    cdef int *cur = room + m + 1
    cdef int *tmp
    if w == NULL or room == NULL:
        free(w); free(room)
        raise MemoryError()
    for j in range(m):
        w[j] = b[j]
    for j in range(m + 1):
        prev[j] = <int> j if edits else 0
    for i in range(n):
        ca = a[i]
        cur[0] = <int> i + 1 if edits else 0
        for j in range(1, m + 1):
            if edits:
                v = prev[j - 1] + (ca != w[j - 1])
                v = min(v, min(prev[j], cur[j - 1]) + 1)
            elif ca == w[j - 1]:
                v = prev[j - 1] + 1
            else:
                v = 0 if what == 2 else max(prev[j], cur[j - 1])
            cur[j] = v
            if what == 2 and v > best:
                best = v
        tmp = prev; prev = cur; cur = tmp
    if what == 1:
        best = prev[0]
        for j in range(1, m + 1):
            best = min(best, prev[j])
    elif what != 2:
        best = prev[m]
    free(w); free(room)
    return best


def distance(str a, str b):
    return _table(a, b, 0)


def anchored(str h, str w):
    return _table(h, w, 1)


def common_run(str a, str b):
    return _table(a, b, 2)


def in_order(str a, str b):
    return _table(a, b, 3)


def rate_up_to(str a, str b, double limit):
    """`alignment.bounds._rate_up_to`; the letters are of `a` to `z` (`bounds.letters`)."""
    cdef int left[128]
    cdef int more = 0, less = 0, k
    cdef Py_UCS4 c
    cdef Py_ssize_t longest = max(len(a), len(b), 1)
    for k in range(128):
        left[k] = 0
    for c in a:
        if c > 127:
            return None
        left[<int> c] += 1
    for c in b:
        if c > 127:
            return None
        left[<int> c] -= 1
    for k in range(128):
        if left[k] > 0:
            more += left[k]
        else:
            less -= left[k]
    if max(more, less) > limit * longest:
        return 1.0
    return _table(a, b, 0) / <double> longest
