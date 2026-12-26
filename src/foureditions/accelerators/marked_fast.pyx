# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""A witness text with its marks, and the small tables of `alignment.collate`, in C (Jorge,
2026-12-26). Each gives what its Python counterpart in `collate` gives:

- `Marked`: `_WithMarks`, with `_written_without_mark`, `_own_marks` and `_without_mark_at_site`
  over it;
- `ahead_similarity`: `_ahead_similarity`; `series`: the table of `_spelled_pairs`;
- `by_threes`: the weights `_silence_at_own_mark` gives the words of the base."""
from libc.math cimport INFINITY
from libc.stdint cimport int32_t
from libc.stdlib cimport calloc, free, malloc

from foureditions.accelerators.ids_fast cimport Ids
from foureditions.accelerators.ints_fast cimport Ints, ints_new


cdef Ints _known(Ids ids, list words):
    """The numbers of `words`, -1 for one that is not in the text."""
    cdef Py_ssize_t i, n = len(words)
    cdef Ints out = ints_new(n)
    for i in range(n):
        out.p[i] = ids.find(words[i])
    return out


cdef class Marked:
    """The words of a marked text as numbers, `mark` being the word that stands for a mark, and from
    each place the next where the same word stands."""
    cdef Ids ids
    cdef Ints t, after, first
    cdef int32_t mark

    def __init__(self, list words, canonical, mark):
        cdef Py_ssize_t i, n = len(words)
        self.ids = Ids()
        self.t = ints_new(n)
        for i in range(n):
            w = words[i]
            self.t.p[i] = self.ids.code(w if w == mark else canonical(w))
        self.mark = self.ids.find(mark)
        self.after, self.first = ints_new(n), ints_new(self.ids.many)
        for i in range(self.ids.many):
            self.first.p[i] = -1
        for i in range(n - 1, -1, -1):
            self.after.p[i] = self.first.p[self.t.p[i]]
            self.first.p[self.t.p[i]] = <int32_t> i

    def written_without_mark(self, list anchor, list passage):
        cdef Ints a = _known(self.ids, anchor), p = _known(self.ids, passage)
        cdef Py_ssize_t i, j, k, n = self.t.n
        cdef const int32_t *t = self.t.p
        if not a.n or a.p[0] < 0:
            return False
        i = self.first.p[a.p[0]]
        while i >= 0:
            if i + a.n <= n:
                k = 0
                while k < a.n and t[i + k] == a.p[k]:
                    k += 1
                if k == a.n:
                    j = i + a.n
                    k = 0
                    while k < p.n and j < n and t[j] == p.p[k]:
                        j += 1
                        k += 1
                    if k == p.n and (j >= n or t[j] != self.mark):
                        return True
            i = self.after.p[i]
        return False

    def own_marks(self, list said, Py_ssize_t before):
        """`said`: the words before the passage, `before` of them, and the passage."""
        cdef Ints c = _known(self.ids, said)
        cdef Py_ssize_t i, j, q, n = self.t.n
        cdef const int32_t *t = self.t.p
        cdef list marks, found = None
        if not c.n or c.p[0] < 0:
            return None
        i = self.first.p[c.p[0]]
        while i >= 0:
            j, q, marks = i, 0, []
            while j < n:
                if t[j] == self.mark:
                    if q >= before:
                        marks.append(q - before)
                elif q == c.n or t[j] != c.p[q]:
                    break
                else:
                    q += 1
                j += 1
            if q == c.n:
                if found is not None and found != marks:
                    return None
                found = marks
            i = self.after.p[i]
        return found

    def without_mark_at_site(self, list said, Py_ssize_t before):
        cdef Ints c = _known(self.ids, said)
        cdef Py_ssize_t i, j, q, n = self.t.n
        cdef const int32_t *t = self.t.p
        cdef bint mark
        if not c.n or c.p[0] < 0:
            return False
        i = self.first.p[c.p[0]]
        while i >= 0:
            j, q, mark = i, 0, False
            while q < c.n and j < n:
                if t[j] == self.mark:
                    if q == 0:
                        break
                    if q >= before:
                        mark = True
                    j += 1
                    continue
                if t[j] != c.p[q]:
                    break
                q += 1
                j += 1
            if q == c.n and not mark:
                return True
            i = self.after.p[i]
        return False


def ahead_similarity(list base, list witness, double gap):
    cdef Py_ssize_t n = len(base), m = len(witness), i, j, W = m + 1
    cdef Ids ids = Ids()
    cdef Ints a = ints_new(n), b = ints_new(m)
    cdef double v, best = -INFINITY
    cdef double *dp
    for i in range(n):
        a.p[i] = ids.code(base[n - 1 - i])
    for j in range(m):
        b.p[j] = ids.code(witness[m - 1 - j])
    dp = <double *> malloc((n + 1) * W * sizeof(double))
    if dp == NULL:
        raise MemoryError()
    for i in range((n + 1) * W):
        dp[i] = -INFINITY
    dp[0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            v = dp[i * W + j]
            if i < n and j < m:
                dp[(i + 1) * W + j + 1] = max(dp[(i + 1) * W + j + 1], v + (1.0 if a.p[i] == b.p[j] else 0.0))
            if i < n:
                dp[(i + 1) * W + j] = max(dp[(i + 1) * W + j], v - gap)
            if j < m:
                dp[i * W + j + 1] = max(dp[i * W + j + 1], v - gap)
    for j in range(m + 1):
        best = max(best, dp[n * W + j])
    free(dp)
    return best


def series(list x, list y):
    """The longest series, in order, of `(i, j)` with `x[i] == y[j]`."""
    cdef Py_ssize_t m = len(x), n = len(y), i, j, W = n + 1
    cdef Ids ids = Ids()
    cdef Ints a = ints_new(m), b = ints_new(n)
    cdef list pairs = []
    cdef int32_t *best
    for i in range(m):
        a.p[i] = ids.code(x[i])
    for j in range(n):
        b.p[j] = ids.code(y[j])
    best = <int32_t *> calloc((m + 1) * W, sizeof(int32_t))
    if best == NULL:
        raise MemoryError()
    try:
        for i in range(m - 1, -1, -1):
            for j in range(n - 1, -1, -1):
                best[i * W + j] = best[(i + 1) * W + j + 1] + 1 if a.p[i] == b.p[j] \
                    else max(best[(i + 1) * W + j], best[i * W + j + 1])
        i = j = 0
        while i < m and j < n:
            if a.p[i] == b.p[j]:
                pairs.append((i, j))
                i += 1
                j += 1
            elif best[(i + 1) * W + j] >= best[i * W + j + 1]:
                i += 1
            else:
                j += 1
        return pairs
    finally:
        free(best)


def by_threes(list base, double floor):
    """For each word, `floor` and one part of how many times it stands between the same two."""
    cdef Py_ssize_t i, n = len(base)
    cdef Ids ids = Ids()
    cdef Ints of = ints_new(n), times = ints_new(n)
    for i in range(n):
        times.p[i] = 0
    for i in range(n):
        of.p[i] = ids.code('\n'.join(base[max(0, i - 1):i + 2]))
        times.p[of.p[i]] += 1
    return [floor + 1.0 / times.p[of.p[i]] for i in range(n)]
