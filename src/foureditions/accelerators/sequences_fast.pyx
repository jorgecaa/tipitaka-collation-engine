# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""sequences_fast -- `difflib.SequenceMatcher.get_matching_blocks` in C.

**The same algorithm, the same tie-breaking** (2026-11-01; ~6 % of the whole collation
was `difflib`'s `find_longest_match`, pure Python): only for `isjunk=None`, which is how the
collation calls it, with `autojunk` or without. For each row `i` of `a`, the
positions `j` of `a[i]` in `b` are traversed in increasing order and the best block
changes only with a strictly greater length -- the earliest in `a`, and among those the
earliest in `b` --; then the extension towards the sides (without junk it extends
nothing that the search would not have found, but it is done in the same way as in the
original), the queue of subproblems, the sorting and the merging of contiguous blocks.
Element equality is Python's: elements are numbered over `b`, like `b2j`, by `ids_fast.Ids` when
they are texts and by a `dict` when they are not.

`sequences.py` is what uses it and what falls back to `difflib` if this `.so` is not
there.
"""
from cpython.unicode cimport PyUnicode_Check
from libc.stdlib cimport malloc, calloc, free

from foureditions.accelerators.ids_fast cimport Ids


def blocks(a, b, bint autojunk=False):
    """What `difflib.SequenceMatcher(None, a, b, autojunk=False)
    .get_matching_blocks()` would give, as a list of tuples `(i, j, n)` with the sentinel."""
    cdef Py_ssize_t la = len(a), lb = len(b)
    cdef Py_ssize_t i, j, k, t, ncod, n
    cdef int *ca = NULL
    cdef int *cb = NULL
    cdef int *count = NULL
    cdef int *start = NULL
    cdef int *pos = NULL
    cdef int *len0 = NULL
    cdef int *len1 = NULL
    cdef long *mark0 = NULL
    cdef long *mark1 = NULL
    cdef unsigned char *often = NULL
    cdef dict code = {}
    cdef Ids ids = None               # the numbers of the elements, when all of `b` are texts
    cdef bint texts = True
    for x in b:
        if not PyUnicode_Check(x):
            texts = False
            break
    try:
        ca = <int *> malloc((la + 1) * sizeof(int))
        cb = <int *> malloc((lb + 1) * sizeof(int))
        count = <int *> calloc(lb + 1, sizeof(int))
        start = <int *> calloc(lb + 1, sizeof(int))
        pos = <int *> malloc((lb + 1) * sizeof(int))
        len0 = <int *> calloc(lb + 1, sizeof(int))
        len1 = <int *> calloc(lb + 1, sizeof(int))
        often = <unsigned char *> calloc(lb + 1, 1)
        mark0 = <long *> calloc(lb + 1, sizeof(long))
        mark1 = <long *> calloc(lb + 1, sizeof(long))
        if not (ca and cb and count and start and pos and len0 and len1 and often
                and mark0 and mark1):
            raise MemoryError()
        if texts:
            ids = Ids()
            for j in range(lb):
                cb[j] = ids.code(b[j])
            for i in range(la):
                ca[i] = ids.find(a[i])
        else:
            for j in range(lb):
                x = b[j]
                k = code.get(x, -1)
                if k < 0:
                    k = len(code)
                    code[x] = k
                cb[j] = <int> k
            for i in range(la):
                ca[i] = code.get(a[i], -1)
        ncod = ids.many if texts else len(code)
        for j in range(lb):
            count[cb[j]] += 1
        # `autojunk`: what comes too often in a long `b` begins no block (it may still lengthen one)
        if autojunk and lb >= 200:
            for k in range(ncod):
                often[k] = count[k] > lb // 100 + 1
        # positions of each code in `b`, increasing (the `b2j` of the original)
        t = 0
        for k in range(ncod):
            start[k] = t
            t += count[k]
        start[ncod] = t
        for k in range(ncod):
            count[k] = start[k]
        for j in range(lb):
            pos[count[cb[j]]] = j
            count[cb[j]] += 1

        state = [0]           # the row counter, which advances between calls
        queue = [(0, la, 0, lb)]
        found = []
        while queue:
            alo, ahi, blo, bhi = queue.pop()
            x = _longest(ca, cb, often, start, pos, len0, len1, mark0, mark1,
                         alo, ahi, blo, bhi, state)
            i, j, k = x
            if k:
                found.append(x)
                if alo < i and blo < j:
                    queue.append((alo, i, blo, j))
                if i + k < ahi and j + k < bhi:
                    queue.append((i + k, ahi, j + k, bhi))
        found.sort()
        i1 = j1 = k1 = 0
        out = []
        for i2, j2, k2 in found:
            if i1 + k1 == i2 and j1 + k1 == j2:
                k1 += k2
            else:
                if k1:
                    out.append((i1, j1, k1))
                i1, j1, k1 = i2, j2, k2
        if k1:
            out.append((i1, j1, k1))
        out.append((la, lb, 0))
        return out
    finally:
        free(ca); free(cb); free(count); free(start); free(pos)
        free(len0); free(len1); free(mark0); free(mark1); free(often)


cdef tuple _longest(int *ca, int *cb, unsigned char *often, int *start, int *pos,
                    int *len0, int *len1, long *mark0, long *mark1,
                    Py_ssize_t alo, Py_ssize_t ahi, Py_ssize_t blo, Py_ssize_t bhi,
                    list state):
    """`find_longest_match(alo, ahi, blo, bhi)`. `lenN[j]` is what the original keeps in
    `j2len[j]`; it is valid only if `markN[j]` is the row in which it was written (so
    the dictionary of the previous row does not have to be emptied)."""
    cdef Py_ssize_t besti = alo, bestj = blo, bestsize = 0
    cdef Py_ssize_t i, j, p, k, c
    cdef long row = state[0] + 2         # no earlier mark is valid in this call
    cdef int *old_len = len0
    cdef int *new_len = len1
    cdef long *old_mark = mark0
    cdef long *new_mark = mark1
    cdef int *tl
    cdef long *tm
    for i in range(alo, ahi):
        c = ca[i]
        if c >= 0 and not often[c]:
            for p in range(start[c], start[c + 1]):
                j = pos[p]
                if j < blo:
                    continue
                if j >= bhi:
                    break
                if j > 0 and old_mark[j - 1] == row - 1:
                    k = old_len[j - 1] + 1
                else:
                    k = 1
                new_len[j] = <int> k
                new_mark[j] = row
                if k > bestsize:
                    besti = i - k + 1
                    bestj = j - k + 1
                    bestsize = k
        tl = old_len; old_len = new_len; new_len = tl
        tm = old_mark; old_mark = new_mark; new_mark = tm
        row += 1
    state[0] = row + 1
    while besti > alo and bestj > blo and ca[besti - 1] == cb[bestj - 1]:
        besti -= 1
        bestj -= 1
        bestsize += 1
    while (besti + bestsize < ahi and bestj + bestsize < bhi
           and ca[besti + bestsize] == cb[bestj + bestsize]):
        bestsize += 1
    return (besti, bestj, bestsize)
