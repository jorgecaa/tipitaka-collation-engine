# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""`alignment.bounds.semiglobal_py` in C: same costs, same tie order, same result."""
from libc.stdlib cimport malloc, free, abs as cabs


def semiglobal(list h, list w, long guess):
    cdef long n = len(h), m = len(w), i, j, best, s, up, left, sub
    cdef long *H
    cdef long *W
    cdef long *prev
    cdef long *cur
    cdef long *start
    cdef long *cst
    cdef long *tmp
    if n == 0 or m == 0:
        return n, 0, 0
    H = <long *> malloc(n * sizeof(long))
    W = <long *> malloc(m * sizeof(long))
    prev = <long *> malloc((m + 1) * sizeof(long))
    cur = <long *> malloc((m + 1) * sizeof(long))
    start = <long *> malloc((m + 1) * sizeof(long))
    cst = <long *> malloc((m + 1) * sizeof(long))
    if not (H and W and prev and cur and start and cst):
        free(H); free(W); free(prev); free(cur); free(start); free(cst)
        raise MemoryError()
    try:
        for i in range(n):
            H[i] = h[i]
        for j in range(m):
            W[j] = w[j]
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
            cst[0] = 0
            tmp = prev; prev = cur; cur = tmp
            tmp = start; start = cst; cst = tmp
        bj = -1
        bc = 0
        bd = 0
        for j in range(1, m + 1):
            if bj < 0 or prev[j] < bc or (prev[j] == bc and cabs(start[j] - guess) < bd):
                bj = j
                bc = prev[j]
                bd = cabs(start[j] - guess)
        return bc, start[bj], bj
    finally:
        free(H); free(W); free(prev); free(cur); free(start); free(cst)
