# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""The two tables of the Paṭṭhāna's own path, in C (Jorge, 2026-12-26: «llevar las estructuras de
datos implicadas en todo el proceso de colación de Python a C-Cython»).

- `path(...)`: `patthana_align._path`, the cheapest alignment of two texts with the states of a gap.
  What was five lists of lists of `float` is one block of memory; the groups of words that may go
  together (`patthana_align._groups`) come in as a `dict` and are laid out as an array.
- `between(...)`: `patthana_milestones._between`, the best pairs of two runs of milestones.

The sums are made in the same order as in Python, so that they give the same `float`."""
from libc.math cimport INFINITY
from libc.stdint cimport int32_t
from libc.stdlib cimport calloc, free, malloc


ctypedef struct Group:
    int32_t k, r
    double cost


cdef inline double _min(double x, double y) noexcept nogil:
    return x if x <= y else y


def path(tuple b, tuple t, b_marks, t_marks, dict groups, other, tuple costs, tuple kinds):
    """`patthana_align._path` for two texts that are not the same. `other(w, x)`: what it costs to
    set a word against another; `costs`: OPEN, EXTEND, AT_MARK, IN_MARK, IN_FULL; `kinds`: SAME,
    READS, LACKS, SKIPS, ADDS, FULL."""
    cdef double OPEN, EXTEND, AT_MARK, IN_MARK, IN_FULL
    OPEN, EXTEND, AT_MARK, IN_MARK, IN_FULL = costs
    cdef Py_ssize_t n = len(b), m = len(t), W = m + 1, i, j, k, g, ng = 0, size, a, c, nb, nt
    cdef int state, s, u
    cdef double best, v, x
    cdef dict code_b = {}, code_t = {}
    cdef list group_of = [], out = []
    cdef double *E = NULL             # the five states, one after another: P, D, S, A, F
    cdef double *P
    cdef double *D
    cdef double *S
    cdef double *A
    cdef double *F
    cdef double *unlike = NULL        # word of b × word of t, by what word it is
    cdef double *every[5]
    cdef int32_t *cb = NULL
    cdef int32_t *ct = NULL
    cdef int32_t *first = NULL        # the groups that end at (i, j): from first[] to first[] + many[]
    cdef int32_t *many = NULL
    cdef int32_t *how = NULL          # the group that ends there in the best path, or -1
    cdef unsigned char *mark_b = NULL
    cdef unsigned char *mark_t = NULL
    cdef Group *G = NULL
    size = (n + 1) * W
    for of in groups.values():
        ng += len(<list>of)
    for w in b:
        code_b.setdefault(w, len(code_b))
    for w in t:
        code_t.setdefault(w, len(code_t))
    nb, nt = len(code_b), len(code_t)
    try:
        E = <double *>malloc(5 * size * sizeof(double))
        unlike = <double *>malloc((nb * nt + 1) * sizeof(double))
        cb = <int32_t *>malloc((n + 1) * sizeof(int32_t))
        ct = <int32_t *>malloc((m + 1) * sizeof(int32_t))
        first = <int32_t *>calloc(size, sizeof(int32_t))
        many = <int32_t *>calloc(size, sizeof(int32_t))
        how = <int32_t *>malloc(size * sizeof(int32_t))
        mark_b = <unsigned char *>calloc(n + 1, 1)
        mark_t = <unsigned char *>calloc(m + 1, 1)
        G = <Group *>malloc((ng + 1) * sizeof(Group))
        if not (E and unlike and cb and ct and first and many and how and mark_b and mark_t and G):
            raise MemoryError()
        for i in range(n):
            cb[i] = code_b[b[i]]
        for j in range(m):
            ct[j] = code_t[t[j]]
        for w, i in code_b.items():
            for y, j in code_t.items():
                unlike[i * nt + j] = 0.0 if w == y else other(w, y)
        for i in range(n + 1):
            mark_b[i] = i in b_marks
        for j in range(m + 1):
            mark_t[j] = j in t_marks
        g = 0
        for (i, j), of in groups.items():
            if 0 <= i <= n and 0 <= j <= m:
                first[i * W + j] = <int32_t>g
                many[i * W + j] = <int32_t>len(<list>of)
            for one in <list>of:
                G[g].k, G[g].r, G[g].cost = one[0], one[1], one[2]
                group_of.append(one[3])
                g += 1
        for i in range(5 * size):
            E[i] = INFINITY
        for i in range(size):
            how[i] = -1
        for s in range(5):
            every[s] = E + s * size
        P, D, S, A, F = every[0], every[1], every[2], every[3], every[4]
        P[0] = 0.0
        for i in range(n + 1):
            for j in range(m + 1):
                a = i * W + j
                if i:
                    c = a - W
                    x = _min(_min(P[c], A[c]), F[c]) + OPEN
                    D[a] = _min(x, D[c] + EXTEND)
                    if mark_t[j]:
                        S[a] = _min(_min(P[c] + AT_MARK, A[c] + OPEN), S[c] + IN_MARK)
                    if j:
                        c -= 1
                        best = P[c]
                        for s in range(1, 5):
                            best = _min(best, every[s][c])
                        best += unlike[cb[i - 1] * nt + ct[j - 1]]
                        for g in range(first[a], first[a] + many[a]):
                            c = a - G[g].k * W - G[g].r
                            v = P[c]
                            for s in range(1, 5):
                                v = _min(v, every[s][c])
                            v += G[g].cost
                            if v < best - 1e-9:
                                best = v
                                how[a] = <int32_t>g
                        P[a] = best
                if j:
                    c = a - 1
                    x = _min(_min(P[c], D[c]), S[c]) + OPEN
                    A[a] = _min(x, A[c] + EXTEND)
                    if mark_b[i]:
                        F[a] = _min(_min(P[c] + AT_MARK, D[c] + OPEN), F[c] + IN_FULL)
        i, j = n, m
        state = _least(every, i * W + j)
        while i or j:
            if state == 0:
                g = how[i * W + j]
                if g >= 0:
                    k, a, kind = G[g].k, G[g].r, group_of[g]
                else:
                    k, a, kind = 1, 1, kinds[0] if b[i - 1] == t[j - 1] else kinds[1]
                out.append((kind, i - k, i, j - a, j))
                i -= k
                j -= a
                if i < 0 or j < 0:
                    raise ValueError('un camino que se sale de la tabla')
                state = _least(every, i * W + j)
                continue
            if state < 3:
                if not i:
                    raise ValueError('un camino que se sale de la tabla')
                out.append((kinds[1 + state], i - 1, i, j, j))
                i -= 1
            else:
                if not j:
                    raise ValueError('un camino que se sale de la tabla')
                out.append((kinds[1 + state], i, i, j - 1, j))
                j -= 1
            a = i * W + j
            # from what state it goes on (`patthana_align._FROM`); on a tie, the lowest
            if state == 1:
                state = _from(every, a, 0, OPEN, 1, EXTEND, 3, OPEN, 4, OPEN)
            elif state == 2:
                state = _from(every, a, 0, AT_MARK, 2, IN_MARK, 3, OPEN, -1, 0)
            elif state == 3:
                state = _from(every, a, 0, OPEN, 1, OPEN, 2, OPEN, 3, EXTEND)
            else:
                state = _from(every, a, 0, AT_MARK, 1, OPEN, 4, IN_FULL, -1, 0)
        out.reverse()
        return tuple(out)
    finally:
        free(E); free(unlike); free(cb); free(ct); free(first); free(many); free(how)
        free(mark_b); free(mark_t); free(G)


cdef int _least(double **every, Py_ssize_t a) noexcept nogil:
    cdef int s, out = 0
    for s in range(1, 5):
        if every[s][a] < every[out][a]:
            out = s
    return out


cdef int _from(double **every, Py_ssize_t a, int s0, double c0, int s1, double c1, int s2, double c2,
               int s3, double c3) noexcept nogil:
    cdef int out = s0
    cdef double best = every[s0][a] + c0
    if every[s1][a] + c1 < best:
        out, best = s1, every[s1][a] + c1
    if every[s2][a] + c2 < best:
        out, best = s2, every[s2][a] + c2
    if s3 >= 0 and every[s3][a] + c3 < best:
        out = s3
    return out


# ------------------------------------------------------------------ the milestones
cdef enum:
    FIELDS = 10                       # the numbers of a milestone (`patthana_milestones._codes`)


cdef double _worth(const int32_t *p, const int32_t *q, double same, double question) noexcept nogil:
    """`patthana_milestones._worth`."""
    cdef double s = 0
    cdef int k
    if p[0] != q[0]:
        return -99.0
    if p[1] == q[1] and (p[2] == q[2] or p[2] < 0 or q[2] < 0):
        s = same
    for k in range(3, 9):
        s += p[k] == q[k]
    if s and p[9] == q[9]:
        s += question
    return s if s > 1 else -99.0


def between(list b, list t, Py_ssize_t b0, Py_ssize_t b1, Py_ssize_t t0, Py_ssize_t t1,
            double alone, double same, double question):
    """`patthana_milestones._between`: the best pairs of b[b0:b1] with t[t0:t1], in order:
    `(i, j, margin)`."""
    cdef Py_ssize_t n = b1 - b0, m = t1 - t0, W = m + 1, i, j, k
    cdef double total, here, v, x, other, last, up
    cdef double *worth = NULL
    cdef double *front = NULL         # [i][j]: the best of the first i and j
    cdef double *back = NULL          # [i][j]: the best from i and j on
    cdef int32_t *p = NULL
    cdef int32_t *q = NULL
    cdef list out = []
    if n <= 0 or m <= 0:
        return out
    try:
        worth = <double *>malloc(n * m * sizeof(double))
        front = <double *>malloc((n + 1) * W * sizeof(double))
        back = <double *>malloc((n + 1) * W * sizeof(double))
        p = <int32_t *>malloc(n * FIELDS * sizeof(int32_t))
        q = <int32_t *>malloc(m * FIELDS * sizeof(int32_t))
        if not (worth and front and back and p and q):
            raise MemoryError()
        for i in range(n):
            of = <tuple>b[b0 + i]
            for k in range(FIELDS):
                p[i * FIELDS + k] = of[k]
        for j in range(m):
            of = <tuple>t[t0 + j]
            for k in range(FIELDS):
                q[j * FIELDS + k] = of[k]
        for i in range(n):
            for j in range(m):
                worth[i * m + j] = _worth(p + i * FIELDS, q + j * FIELDS, same, question)
        # `_best`, forwards and backwards
        for j in range(W):
            front[j] = -alone * j
            back[n * W + (m - j)] = -alone * j
        for i in range(n):
            last = front[i * W] - alone
            front[(i + 1) * W] = last
            for j in range(m):
                v = front[i * W + j] + worth[i * m + j]
                up = front[i * W + j + 1] - alone
                last -= alone
                if up > last:
                    last = up
                if v > last:
                    last = v
                front[(i + 1) * W + j + 1] = last
        for i in range(n - 1, -1, -1):
            last = back[(i + 1) * W + m] - alone
            back[i * W + m] = last
            for j in range(m - 1, -1, -1):
                v = back[(i + 1) * W + j + 1] + worth[i * m + j]
                up = back[(i + 1) * W + j] - alone
                last -= alone
                if up > last:
                    last = up
                if v > last:
                    last = v
                back[i * W + j] = last
        i = j = 0
        total = front[n * W + m]
        while i < n and j < m:
            here = front[i * W + j]
            v = worth[i * m + j]
            if v > -99 and here + v + back[(i + 1) * W + j + 1] >= total - 1e-9:
                other = front[i * W] + back[(i + 1) * W]
                for k in range(1, W):
                    x = front[i * W + k] + back[(i + 1) * W + k]
                    if x > other:
                        other = x
                other -= alone
                for k in range(m):
                    if k != j:
                        x = front[i * W + k] + worth[i * m + k] + back[(i + 1) * W + k + 1]
                        if x > other:
                            other = x
                out.append((b0 + i, t0 + j, total - other))
                i += 1
                j += 1
            elif here - alone + back[(i + 1) * W + j] >= total - 1e-9:
                i += 1
            else:
                j += 1
        return out
    finally:
        free(worth); free(front); free(back); free(p); free(q)
