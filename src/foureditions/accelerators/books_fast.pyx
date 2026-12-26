# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""Two whole books, word by word (`alignment.ce_windows_build`): the pairs of word forms that look
alike, and the best global alignment with affine gaps. `alignment.ce_windows_build.similar_py` and
`align_py` are the reference in Python: same costs, same tie order, same result."""
from libc.stdlib cimport malloc, free, calloc
from libc.string cimport memset


cdef inline int _edits(const unsigned char* a, int n, const unsigned char* b, int m, int* row) noexcept nogil:
    cdef int i, j, d, t, k
    for j in range(m + 1):
        row[j] = j
    for i in range(1, n + 1):
        d = row[0]
        row[0] = i
        for j in range(1, m + 1):
            t = row[j]
            k = d + (0 if a[i - 1] == b[j - 1] else 1)
            if t + 1 < k:
                k = t + 1
            if row[j - 1] + 1 < k:
                k = row[j - 1] + 1
            row[j] = k
            d = t
    return row[m]


def similar(list A, list B, double least):
    """`[(a, b, s)]`: the pairs of forms (bytes, a–z) with s = 1 − edits / letters of the longer ≥ `least`.
    Forms of fewer than 4 letters or more than 250 are left out."""
    cdef int i, j, k, la, lb, mx, dif, d
    cdef bytes x, y
    cdef int row[256]
    cdef int ca[26]
    cdef const unsigned char* pa
    cdef int nb = len(B)
    cdef int* L = <int*> malloc((nb + 1) * sizeof(int))
    cdef int* cnt = <int*> calloc((nb + 1) * 26, sizeof(int))
    cdef const unsigned char** P = <const unsigned char**> malloc((nb + 1) * sizeof(void*))
    if not (L and cnt and P):
        free(L); free(cnt); free(P)
        raise MemoryError()
    out = []
    try:
        for j in range(nb):
            y = B[j]
            L[j] = len(y)
            P[j] = y
            for i in range(L[j]):
                cnt[j * 26 + P[j][i] - 97] += 1
        for i in range(len(A)):
            x = A[i]
            la = len(x)
            pa = x
            if la < 4 or la > 250:
                continue
            memset(ca, 0, sizeof(ca))
            for j in range(la):
                ca[pa[j] - 97] += 1
            for j in range(nb):
                lb = L[j]
                if lb < 4 or lb > 250:
                    continue
                mx = la if la > lb else lb
                dif = la - lb if la > lb else lb - la
                if dif > (1 - least) * mx:
                    continue
                d = 0
                for k in range(26):
                    if ca[k] > cnt[j * 26 + k]:
                        d += ca[k] - cnt[j * 26 + k]
                if d > (1 - least) * mx:
                    continue
                d = _edits(pa, la, P[j], lb, row)
                if d <= (1 - least) * mx:
                    out.append((i, j, 1.0 - d / <double> mx))
    finally:
        free(L); free(cnt); free(P)
    return out


def align(int[::1] v, int[::1] c, float[:, ::1] worth, signed char[::1] sv, signed char[::1] sc,
          double bonus, double gopen, double gext, double mis):
    """`[(i, j)]`: the pairs of the best global alignment of `v` with `c`; `worth[v, c]` ≤ 0 costs `mis`.
    `sv`: 1 the first word of a unit, 2 a heading of the base; `sc`: 1 or 3 the first word of a title,
    2 the rest of it. With `bonus`, a title is worth it on a unit's first word."""
    cdef Py_ssize_t n = v.shape[0], m = c.shape[0], i, j, w = m + 1
    cdef float *M
    cdef float *X
    cdef float *Y
    cdef float *pM
    cdef float *pX
    cdef float *pY
    cdef float *tmp
    cdef float NEG = -1e18, s, best, a, b
    cdef float go = gopen, ge = gext, ms = mis, bo = bonus
    cdef unsigned char t
    cdef float* buf = <float*> malloc(6 * w * sizeof(float))
    cdef unsigned char* T = <unsigned char*> malloc((n + 1) * w)
    if not buf or not T:
        free(buf); free(T)
        raise MemoryError()
    pM = buf; pX = buf + w; pY = buf + 2 * w
    M = buf + 3 * w; X = buf + 4 * w; Y = buf + 5 * w
    out = []
    try:
        with nogil:
            pM[0] = 0; pX[0] = NEG; pY[0] = NEG; T[0] = 0
            for j in range(1, m + 1):
                pM[j] = NEG; pX[j] = NEG; pY[j] = go + ge * j
                T[j] = (2 if j > 1 else 0) << 4
            for i in range(1, n + 1):
                M[0] = NEG; Y[0] = NEG; X[0] = go + ge * i
                T[i * w] = (1 if i > 1 else 0) << 2
                for j in range(1, m + 1):
                    s = worth[v[i - 1], c[j - 1]]
                    if s <= 0:
                        s = ms
                    if sc[j - 1] and bo > 0:
                        if sv[i - 1] == 1 and (sc[j - 1] == 1 or sc[j - 1] == 3):
                            s = (s if s > 0 else 0) + bo
                        elif sv[i - 1] == 0 and sc[j - 1] < 3:
                            s = -1000
                    # a pair
                    best = pM[j - 1]; t = 0
                    if pX[j - 1] > best:
                        best = pX[j - 1]; t = 1
                    if pY[j - 1] > best:
                        best = pY[j - 1]; t = 2
                    M[j] = best + s
                    # a word of `v` alone
                    a = pM[j] + go; b = pX[j]
                    best = a
                    if b > best:
                        best = b; t |= 1 << 2
                    if pY[j] + go > best:
                        best = pY[j] + go; t = (t & 3) | (2 << 2)
                    X[j] = best + ge
                    # a word of `c` alone
                    a = M[j - 1] + go; b = Y[j - 1]
                    best = a
                    if X[j - 1] + go > best:
                        best = X[j - 1] + go; t |= 1 << 4
                    if b >= best:
                        best = b; t = (t & 15) | (2 << 4)
                    Y[j] = best + ge
                    T[i * w + j] = t
                tmp = pM; pM = M; M = tmp
                tmp = pX; pX = X; X = tmp
                tmp = pY; pY = Y; Y = tmp
        i = n; j = m
        t = 0; best = pM[m]
        if pX[m] > best:
            best = pX[m]; t = 1
        if pY[m] > best:
            t = 2
        while i > 0 and j > 0:
            if t == 0:
                out.append((i - 1, j - 1))
                t = T[i * w + j] & 3
                i -= 1; j -= 1
            elif t == 1:
                t = (T[i * w + j] >> 2) & 3
                i -= 1
            else:
                t = (T[i * w + j] >> 4) & 3
                j -= 1
        out.reverse()
        return out
    finally:
        free(buf); free(T)
