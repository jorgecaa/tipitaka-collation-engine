# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""Preparation of the collation in C (`PLAN-cython-colacion.md`, phase 4).

Each function reproduces its Python counterpart in `alignment/collate.py` or
`alignment/anchors.py` exactly, with `re`'s Unicode classes (`\\w` alnum or `_`, `\\s`, `\\d`
decimal) and the same tie-breaking; the Python stays as oracle and the input/output tests
(`research/cython/io_capture.py`) compare them on the sample units."""
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH
from cpython.mem cimport PyMem_Malloc, PyMem_Free, PyMem_Realloc
from libc.stdint cimport int32_t, uint32_t, uint64_t
from libc.string cimport memset

cdef extern from "Python.h":
    bint Py_UNICODE_ISALNUM(Py_UCS4 ch)
    bint Py_UNICODE_ISDECIMAL(Py_UCS4 ch)
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)
    object PyUnicode_FromKindAndData(int kind, const void *buffer, Py_ssize_t size)
    int PyUnicode_4BYTE_KIND

from foureditions.accelerators.forms_fast import _fold


cdef inline bint _W(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) or c == u'_'


# ------------------------------------------------------------------ text buffer
cdef class _Buf:
    cdef Py_UCS4 *p
    cdef Py_ssize_t n, cap

    def __cinit__(self, Py_ssize_t cap):
        self.cap = cap + 16
        self.p = <Py_UCS4 *>PyMem_Malloc(self.cap * sizeof(Py_UCS4))
        if self.p is NULL:
            raise MemoryError()
        self.n = 0

    def __dealloc__(self):
        PyMem_Free(self.p)

    cdef inline void put(self, Py_UCS4 c):
        cdef Py_UCS4 *q
        if self.n == self.cap:
            q = <Py_UCS4 *>PyMem_Realloc(self.p, 2 * self.cap * sizeof(Py_UCS4))
            if q is NULL:
                raise MemoryError()
            self.p, self.cap = q, 2 * self.cap
        self.p[self.n] = c
        self.n += 1

    cdef str text(self):
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, self.p, self.n)


# ------------------------------------------------------------------ canonical_sandhi
NASALS = 'ṃṁmnñṅṇ'
CONSONANTS = 'kgcjṭḍtdpbmnñṅṇyrlḷvshṭṭ'
VOWELS = 'aāiīuūeo'


cdef inline bint _nasal(Py_UCS4 c) noexcept:
    return (c == u'ṃ' or c == u'ṁ' or c == u'm' or c == u'n' or c == u'ñ' or c == u'ṅ'
            or c == u'ṇ')


cdef inline bint _consonant(Py_UCS4 c) noexcept:
    return c in u'kgcjṭḍtdpbmnñṅṇyrlḷvsh'


cdef inline bint _vowel(Py_UCS4 c) noexcept:
    return c in u'aāiīuūeo'


def canonical_sandhi(t):
    """`collate.canonical_sandhi` (without its cache, which stays in Python)."""
    cdef str s = (t or '').lower()
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(s), i, m
    cdef Py_UCS4 c
    cdef Py_UCS4 *a
    cdef Py_UCS4 *b
    a = <Py_UCS4 *>PyMem_Malloc((n + 1) * sizeof(Py_UCS4))
    b = <Py_UCS4 *>PyMem_Malloc((n + 1) * sizeof(Py_UCS4))
    if a is NULL or b is NULL:
        PyMem_Free(a)
        PyMem_Free(b)
        raise MemoryError()
    try:
        # _FINAL then the spaces removed
        m = 0
        for i in range(n):
            c = PyUnicode_READ_CHAR(s, i)
            if Py_UNICODE_ISSPACE(c):
                continue
            if _nasal(c) and (i + 1 == n or Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(s, i + 1))):
                c = u'ṃ'
            a[m] = c
            m += 1
        # _BEFORE_CONSONANT, looking at the text before this pass
        for i in range(m):
            c = a[i]
            b[i] = u'ṃ' if _nasal(c) and i + 1 < m and _consonant(a[i + 1]) else c
        # _BEFORE_VOWEL
        for i in range(m):
            c = b[i]
            a[i] = u'm' if c == u'ṃ' and i + 1 < m and _vowel(b[i + 1]) else c
        # 'ṃñ' → 'ṃy'
        i = 0
        while i + 1 < m:
            if a[i] == u'ṃ' and a[i + 1] == u'ñ':
                a[i + 1] = u'y'
                i += 2
            else:
                i += 1
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, a, m)
    finally:
        PyMem_Free(a)
        PyMem_Free(b)


# ------------------------------------------------------------------ text for CollateX
# the characters `re.I` accepts for each Roman-numeral letter, from `re` itself
cdef Py_UCS4 _RL[7][8]
cdef int _RN[7]


cdef void _roman_init():
    cdef int k, j
    for k, ch in enumerate('mcdxliv'):
        cs = sorted(_fold(ch))
        _RN[k] = len(cs)
        for j in range(len(cs)):
            _RL[k][j] = ord(cs[j])


_roman_init()


cdef inline int _rclass(Py_UCS4 c) noexcept nogil:
    cdef int k, j
    for k in range(7):
        for j in range(_RN[k]):
            if _RL[k][j] == c:
                return k
    return -1


# letter indexes: m 0, c 1, d 2, x 3, l 4, i 5, v 6
cdef inline unsigned int _part(const int *cl, int L, unsigned int S, int one, int five, int ten) noexcept nogil:
    """Positions reachable after `(?:one ten|one five|five? one{0,3})` from the set S."""
    cdef unsigned int out = 0
    cdef int p, r, k
    for p in range(L + 1):
        if not (S >> p) & 1:
            continue
        if p + 1 < L and cl[p] == one and cl[p + 1] == ten:
            out |= 1u << (p + 2)
        if p + 1 < L and cl[p] == one and cl[p + 1] == five:
            out |= 1u << (p + 2)
        for r in range(2):
            if r == 1:
                if not (p < L and cl[p] == five):
                    break
            k = p + r
            out |= 1u << k
            while k - (p + r) < 3 and k < L and cl[k] == one:
                k += 1
                out |= 1u << k
    return out


cdef bint STRIP_ROMAN = True


def set_strip_roman(bint v):
    """`collate.ROMAN_ONLY_PTS`: when on, Roman-shaped words are left to `pali_norm`."""
    global STRIP_ROMAN
    STRIP_ROMAN = v


cdef bint _roman_token(const Py_UCS4 *t, int L) noexcept nogil:
    """`_ROMAN_NUMERAL` matches the whole token (2 to 15 letters)."""
    cdef int cl[16]
    cdef int k, p
    cdef unsigned int S
    if L < 2 or L > 15:
        return False
    for k in range(L):
        cl[k] = _rclass(t[k])
        if cl[k] < 0:
            return False
    S = 0
    for p in range(4):                               # m{0,3}
        if p > 0 and not (p <= L and cl[p - 1] == 0):
            break
        S |= 1u << p
    S = _part(cl, L, S, 1, 2, 0)
    S = _part(cl, L, S, 3, 4, 1)
    S = _part(cl, L, S, 5, 6, 3)
    return (S >> L) & 1


def for_collation_of(t):
    """`collate._for_collation_of` (a `Word` or `Text` is read as its text), in one pass:
    punctuation runs and abbreviation marks become spaces, then the whitespace-delimited tokens
    that are all digits or a Roman numeral of two letters or more are dropped, and the rest are
    joined by one space (what the four `re.sub` and the final collapse and strip give)."""
    cdef str u = str(t)
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(u), i = 0, m = 0, j, k, o = 0
    cdef Py_UCS4 c
    cdef Py_UCS4 *a = <Py_UCS4 *>PyMem_Malloc((n + 1) * sizeof(Py_UCS4))
    cdef Py_UCS4 *out = <Py_UCS4 *>PyMem_Malloc((n + 1) * sizeof(Py_UCS4))
    cdef bint digits
    if a is NULL or out is NULL:
        PyMem_Free(a); PyMem_Free(out)
        raise MemoryError()
    try:
        while i < n:
            c = PyUnicode_READ_CHAR(u, i)
            if c == u'…':
                if (i + 3 < n and PyUnicode_READ_CHAR(u, i + 1) == u'p' and PyUnicode_READ_CHAR(u, i + 2) == u'e'
                        and PyUnicode_READ_CHAR(u, i + 3) == u'…'):
                    i += 4
                else:
                    i += 1
                a[m] = u' '
                m += 1
            elif _W(c) or Py_UNICODE_ISSPACE(c):
                a[m] = c
                m += 1
                i += 1
            else:
                while i < n:
                    c = PyUnicode_READ_CHAR(u, i)
                    if _W(c) or Py_UNICODE_ISSPACE(c) or c == u'…':
                        break
                    i += 1
                a[m] = u' '
                m += 1
        i = 0
        while i < m:
            if Py_UNICODE_ISSPACE(a[i]):
                i += 1
                continue
            j = i
            digits = True
            while j < m and not Py_UNICODE_ISSPACE(a[j]):
                if not Py_UNICODE_ISDECIMAL(a[j]):
                    digits = False
                j += 1
            if not digits and not (STRIP_ROMAN and _roman_token(a + i, <int>(j - i) if j - i < 64 else 64)):
                if o:
                    out[o] = u' '
                    o += 1
                for k in range(i, j):
                    out[o] = a[k]
                    o += 1
            i = j
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, out, o)
    finally:
        PyMem_Free(a)
        PyMem_Free(out)


def abbreviate_after(t):
    """`collate.abbreviate_after`."""
    cdef str clean
    cdef Py_ssize_t n, i, k, e, s0, p
    cdef set out = set()
    cdef _Buf b
    cdef Py_UCS4 c
    # _PUNCTUATION.sub(' ', ·) alone
    clean = _punct_only(str(t or ''))
    n = PyUnicode_GET_LENGTH(clean)
    i = 0
    while i < n:
        if PyUnicode_READ_CHAR(clean, i) != u'…':
            i += 1
            continue
        s0 = i
        if (i + 3 < n and PyUnicode_READ_CHAR(clean, i + 1) == u'p' and PyUnicode_READ_CHAR(clean, i + 2) == u'e'
                and PyUnicode_READ_CHAR(clean, i + 3) == u'…'):
            i += 4
        else:
            i += 1
        # the last token of clean[:s0]
        e = s0
        while e > 0 and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(clean, e - 1)):
            e -= 1
        if e == 0:
            continue
        k = e
        while k > 0 and not Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(clean, k - 1)):
            k -= 1
        # _PEYYALA.sub('', token).strip()
        b = _Buf(e - k)
        p = k
        while p < e:
            c = PyUnicode_READ_CHAR(clean, p)
            if c == u'…':
                if (p + 3 < e and PyUnicode_READ_CHAR(clean, p + 1) == u'p'
                        and PyUnicode_READ_CHAR(clean, p + 2) == u'e' and PyUnicode_READ_CHAR(clean, p + 3) == u'…'):
                    p += 4
                else:
                    p += 1
                continue
            b.put(c)
            p += 1
        previa = b.text().strip()
        if previa:
            out.add(previa)
    return out


cdef str _punct_only(str t):
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0
    cdef _Buf b = _Buf(n)
    cdef Py_UCS4 c
    while i < n:
        c = PyUnicode_READ_CHAR(t, i)
        if not (_W(c) or Py_UNICODE_ISSPACE(c) or c == u'…'):
            while i < n:
                c = PyUnicode_READ_CHAR(t, i)
                if _W(c) or Py_UNICODE_ISSPACE(c) or c == u'…':
                    break
                i += 1
            b.put(u' ')
            continue
        b.put(c)
        i += 1
    return b.text()


def tokens(t):
    """`collate._tokens`: CollateX's `\\w+\\s*|\\W+` over each word plus a space."""
    cdef list out = []
    cdef Py_ssize_t k = 0, n, i, j
    cdef str w
    for x in t.split():
        w = x + ' '
        n = PyUnicode_GET_LENGTH(w)
        i = 0
        while i < n:
            j = i
            if _W(PyUnicode_READ_CHAR(w, i)):
                while j < n and _W(PyUnicode_READ_CHAR(w, j)):
                    j += 1
                while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(w, j)):
                    j += 1
            else:
                while j < n and not _W(PyUnicode_READ_CHAR(w, j)):
                    j += 1
            piece = w[i:j]
            out.append({'t': piece, 'n': piece.rstrip(), 'w': k})
            i = j
        k += 1
    return out


# ------------------------------------------------------------------ anchors
cdef int32_t *_codes(list words, dict vocab) except NULL:
    cdef Py_ssize_t n = len(words), i
    cdef int32_t *c = <int32_t *>PyMem_Malloc((n + 1) * sizeof(int32_t))
    if c is NULL:
        raise MemoryError()
    for i in range(n):
        w = words[i]
        v = vocab.get(w)
        if v is None:
            v = len(vocab)
            vocab[w] = v
        c[i] = v
    return c


cdef struct _Gram:
    Py_ssize_t a0, na, b0, nb
    uint64_t h
    bint used


cdef inline uint64_t _hash(const int32_t *c, Py_ssize_t n) noexcept nogil:
    cdef uint64_t h = 1469598103934665603ULL
    cdef Py_ssize_t k
    for k in range(n):
        h = (h ^ <uint64_t>(<uint32_t>c[k])) * 1099511628211ULL
        h ^= h >> 29
    return h


cdef inline bint _same(const int32_t *x, const int32_t *y, Py_ssize_t n) noexcept nogil:
    cdef Py_ssize_t k
    for k in range(n):
        if x[k] != y[k]:
            return False
    return True


cdef list _increasing_c(Py_ssize_t *pa, Py_ssize_t *pb, Py_ssize_t m):
    """`anchors._increasing` over pairs already sorted by base position."""
    cdef Py_ssize_t *tails = NULL
    cdef Py_ssize_t *idx = NULL
    cdef Py_ssize_t *prev = NULL
    cdef Py_ssize_t L = 0, k, lo, hi, mid
    cdef list out = []
    if m == 0:
        return out
    tails = <Py_ssize_t *>PyMem_Malloc(m * sizeof(Py_ssize_t))
    idx = <Py_ssize_t *>PyMem_Malloc(m * sizeof(Py_ssize_t))
    prev = <Py_ssize_t *>PyMem_Malloc(m * sizeof(Py_ssize_t))
    if tails is NULL or idx is NULL or prev is NULL:
        PyMem_Free(tails); PyMem_Free(idx); PyMem_Free(prev)
        raise MemoryError()
    try:
        for k in range(m):
            lo, hi = 0, L                       # bisect_left(tails, pb[k])
            while lo < hi:
                mid = (lo + hi) // 2
                if tails[mid] < pb[k]:
                    lo = mid + 1
                else:
                    hi = mid
            prev[k] = idx[lo - 1] if lo else -1
            tails[lo] = pb[k]
            idx[lo] = k
            if lo == L:
                L += 1
        k = idx[L - 1]
        while k != -1:
            out.append((pa[k], pb[k]))
            k = prev[k]
        out.reverse()
        return out
    finally:
        PyMem_Free(tails); PyMem_Free(idx); PyMem_Free(prev)


def increasing(list pairs):
    """`anchors._increasing` (pairs sorted by base position, as its callers give them)."""
    cdef Py_ssize_t m = len(pairs), k
    cdef Py_ssize_t *pa
    cdef Py_ssize_t *pb
    if not m:
        return []
    pa = <Py_ssize_t *>PyMem_Malloc(m * sizeof(Py_ssize_t))
    pb = <Py_ssize_t *>PyMem_Malloc(m * sizeof(Py_ssize_t))
    if pa is NULL or pb is NULL:
        PyMem_Free(pa); PyMem_Free(pb)
        raise MemoryError()
    try:
        for k in range(m):
            pa[k], pb[k] = pairs[k][0], pairs[k][1]
        return _increasing_c(pa, pb, m)
    finally:
        PyMem_Free(pa); PyMem_Free(pb)


cdef list _ngram_c(const int32_t *A, Py_ssize_t La, const int32_t *B, Py_ssize_t Lb, Py_ssize_t n):
    cdef Py_ssize_t ga = La - n + 1 if La >= n else 0
    cdef Py_ssize_t gb = Lb - n + 1 if Lb >= n else 0
    cdef Py_ssize_t size = 16, i, slot, m = 0
    cdef uint64_t h, mask
    cdef _Gram *T
    cdef Py_ssize_t *wit
    cdef Py_ssize_t *pa
    cdef Py_ssize_t *pb
    while size < 2 * (ga + gb) + 16:
        size *= 2
    mask = size - 1
    T = <_Gram *>PyMem_Malloc(size * sizeof(_Gram))
    wit = <Py_ssize_t *>PyMem_Malloc((ga + 1) * sizeof(Py_ssize_t))
    pa = <Py_ssize_t *>PyMem_Malloc((ga + 1) * sizeof(Py_ssize_t))
    pb = <Py_ssize_t *>PyMem_Malloc((ga + 1) * sizeof(Py_ssize_t))
    if T is NULL or wit is NULL or pa is NULL or pb is NULL:
        PyMem_Free(T); PyMem_Free(wit); PyMem_Free(pa); PyMem_Free(pb)
        raise MemoryError()
    try:
        memset(T, 0, size * sizeof(_Gram))
        for i in range(ga):
            h = _hash(A + i, n)
            slot = h & mask
            while T[slot].used and not (T[slot].h == h and T[slot].na and _same(A + T[slot].a0, A + i, n)):
                slot = (slot + 1) & mask
            if not T[slot].used:
                T[slot].used, T[slot].h, T[slot].a0 = True, h, i
            T[slot].na += 1
        for i in range(gb):
            h = _hash(B + i, n)
            slot = h & mask
            while T[slot].used and not (T[slot].h == h and (
                    (T[slot].na and _same(A + T[slot].a0, B + i, n))
                    or (not T[slot].na and _same(B + T[slot].b0, B + i, n)))):
                slot = (slot + 1) & mask
            if not T[slot].used:
                T[slot].used, T[slot].h = True, h
            if T[slot].nb == 0:
                T[slot].b0 = i
            T[slot].nb += 1
        for i in range(ga):
            wit[i] = -1
        for slot in range(size):
            if T[slot].used and T[slot].na == 1 and T[slot].nb == 1:
                wit[T[slot].a0] = T[slot].b0
        for i in range(ga):
            if wit[i] >= 0:
                pa[m], pb[m] = i, wit[i]
                m += 1
        return _increasing_c(pa, pb, m)
    finally:
        PyMem_Free(T); PyMem_Free(wit); PyMem_Free(pa); PyMem_Free(pb)


def ngram_anchors(list base, list witness, Py_ssize_t n=2):
    """`anchors._ngram_anchors`."""
    cdef dict vocab = {}
    cdef int32_t *A = _codes(base, vocab)
    cdef int32_t *B = NULL
    try:
        B = _codes(witness, vocab)
        return _ngram_c(A, len(base), B, len(witness), n)
    finally:
        PyMem_Free(A); PyMem_Free(B)


def anchors(list base, list witness):
    """`anchors.anchors`: unique single words, as unique 1-grams."""
    return ngram_anchors(base, witness, 1)


cdef void _walk_c(const int32_t *A, const int32_t *B, Py_ssize_t i, Py_ssize_t j,
                  Py_ssize_t hb, Py_ssize_t ht, Py_ssize_t *ex, Py_ssize_t look) noexcept nogil:
    cdef Py_ssize_t k, kind, step = 0
    while i < hb and j < ht:
        if A[i] == B[j]:
            ex[i] = j
            i += 1
            j += 1
            continue
        kind = 0
        for k in range(1, look + 1):
            if i + k < hb and A[i + k] == B[j]:
                kind, step = 1, k
                break
            if j + k < ht and A[i] == B[j + k]:
                kind, step = 2, k
                break
        if kind == 0:
            ex[i] = j
            i += 1
            j += 1
        elif kind == 1:
            i += step
        else:
            j += step


def walk(list base, list witness, Py_ssize_t desde_b=0, Py_ssize_t desde_t=0,
         hasta_b=None, hasta_t=None, excluded=None, Py_ssize_t look=40):
    """`anchors._walk` (writes into `excluded`, returns it)."""
    cdef dict vocab = {}
    cdef Py_ssize_t La = len(base), Lb = len(witness), i
    cdef Py_ssize_t hb = La if hasta_b is None else hasta_b
    cdef Py_ssize_t ht = Lb if hasta_t is None else hasta_t
    cdef int32_t *A = _codes(base, vocab)
    cdef int32_t *B = NULL
    cdef Py_ssize_t *ex = NULL
    if excluded is None:
        excluded = [None] * La
    try:
        B = _codes(witness, vocab)
        ex = <Py_ssize_t *>PyMem_Malloc((La + 1) * sizeof(Py_ssize_t))
        if ex is NULL:
            raise MemoryError()
        for i in range(La):
            ex[i] = -1
        _walk_c(A, B, desde_b, desde_t, hb, ht, ex, look)
        for i in range(La):
            if ex[i] >= 0:
                excluded[i] = ex[i]
        return excluded
    finally:
        PyMem_Free(A); PyMem_Free(B); PyMem_Free(ex)


def align(list base, list witness, Py_ssize_t look=40):
    """`anchors.align`."""
    cdef Py_ssize_t La = len(base), Lb = len(witness), i, k
    cdef dict vocab = {}
    cdef int32_t *A
    cdef int32_t *B = NULL
    cdef Py_ssize_t *ex = NULL
    cdef list anc, out
    cdef Py_ssize_t b0, t0, b1, t1
    if not base or not witness:
        return [None] * La
    A = _codes(base, vocab)
    try:
        B = _codes(witness, vocab)
        ex = <Py_ssize_t *>PyMem_Malloc((La + 1) * sizeof(Py_ssize_t))
        if ex is NULL:
            raise MemoryError()
        for i in range(La):
            ex[i] = -1
        anc = _ngram_c(A, La, B, Lb, 2)
        if not anc:
            _walk_c(A, B, 0, 0, La, Lb, ex, look)
        else:
            b0, t0 = 0, 0
            for k in range(len(anc) + 1):
                if k < len(anc):
                    b1, t1 = anc[k]
                else:
                    b1, t1 = La, Lb
                _walk_c(A, B, b0, t0, b1, t1, ex, look)
                b0, t0 = b1, t1
            for b1, t1 in anc:
                ex[b1] = t1
        out = [None] * La
        for i in range(La):
            if ex[i] >= 0:
                out[i] = ex[i]
        return out
    finally:
        PyMem_Free(A); PyMem_Free(B); PyMem_Free(ex)


def trim_window(base_txt, txt_witness, Py_ssize_t margin, Text):
    """`collate.trim_window`."""
    cdef list base = base_txt.split(), test = txt_witness.split()
    cdef list moorings = anchors(base, test)
    cdef Py_ssize_t b0, w0, b1, w1, desde, hasta
    if len(moorings) < 2:
        return txt_witness
    b0, w0 = moorings[0]
    b1, w1 = moorings[len(moorings) - 1]
    desde = max(0, w0 - b0 - margin)
    hasta = min(len(test), w1 + (len(base) - b1) + margin)
    return Text(test[desde:hasta])


# ------------------------------------------------------------------ joins (batch 2)
cdef class BaseIndex:
    """The indexes `collate._join_divisions` builds from the base, built once per base text
    (they depend only on it): the base forms, its separated 2- and 3-grams by concatenation,
    the same with junctions neutralised, the three phonological junctions, and the canonical and
    place-neutral forms `_undo_assimilation` asks for. Every container is built in the order the
    Python builds it (the same set iterated the same way), so ties resolve the same, except
    `forms_s`, which follows `collate.FORMS_S_MOST_FREQUENT`: the order a set is walked in
    changes with the hash seed."""
    cdef public object base
    cdef public set forms, ngrams, canonical, neutral
    cdef public dict separa, forms_s, split_s, vowel_fusion, nasal_vowel, geminate

    def __init__(self, base_txt, C):
        cdef list base_p
        cdef Py_ssize_t n, j, L
        cdef str w
        canon = C.canonical_sandhi
        self.base = base_txt
        self.forms = set(base_txt.split())
        base_p = base_txt.split()
        self.separa, self.ngrams = {}, set()
        L = len(base_p)
        for n in (2, 3):
            for j in range(L - n + 1):
                self.separa.setdefault(''.join(base_p[j:j + n]), ' '.join(base_p[j:j + n]))
                self.ngrams.add(' '.join(base_p[j:j + n]))
        if C.FORMS_S_MOST_FREQUENT:
            # `collate._forms_by_canonical`: the base's most frequent spelling, the first read
            # between equals; never the order a set is walked in, which changes with the seed
            cuenta = {}
            for x in base_p:
                cuenta[x] = cuenta.get(x, 0) + 1
            self.forms_s = {}
            for x in base_p:
                k = canon(x)
                if k not in self.forms_s or cuenta[x] > cuenta[self.forms_s[k]]:
                    self.forms_s[k] = x
        else:
            self.forms_s = {canon(x): x for x in self.forms}
        self.split_s = {canon(k): v for k, v in self.separa.items()}
        self.vowel_fusion, self.nasal_vowel, self.geminate = {}, {}, {}
        for x in self.forms:
            w = str(x)
            for j in range(1, len(w) - 1):
                if w[j] in 'aāiīuūeo':
                    self.vowel_fusion.setdefault((w[:j], w[j + 1:]), []).append(x)
                if w[j] in 'ṃṁm' and j + 1 < len(w) and w[j + 1] in 'aāiīuūeo':
                    self.nasal_vowel.setdefault((w[:j], w[j + 1:]), []).append(x)
                if w[j] == w[j + 1] and w[j] not in 'aāiīuūeo' and w[j - 1] in 'aāiīuūeo':
                    self.geminate[(w[:j], w[j + 1:])] = x
        self.canonical = {canon(x) for x in self.forms}
        wp = C._without_point
        self.neutral = {wp(x) for x in self.forms}


_INDEX = [None]


def base_index(base_txt, C):
    """The `BaseIndex` of `base_txt`, kept while the base is the same text."""
    cdef BaseIndex ix = _INDEX[0]
    if ix is None or ix.base != base_txt:
        ix = BaseIndex(base_txt, C)
        _INDEX[0] = ix
    return ix


cdef object _unique(list candidatas, Py_ssize_t j, tuple valid, results=None):
    if len(candidatas) == 1:
        return candidatas[0] if results is None or candidatas[0][j] in results else None
    good = [w for w in candidatas if w[j] in valid]
    return good[0] if len(good) == 1 else None


cdef object _join_phonological(BaseIndex ix, str a, str b, bint keep_fusion, dict clear,
                               dict results):
    cdef Py_UCS4 la, fb
    if not a or not b:
        return None
    la, fb = a[len(a) - 1], b[0]
    if la in u'aāiīuūeo' and fb in u'aāiīuūeo':
        eq = _unique(ix.vowel_fusion.get((a[:len(a) - 1], b[1:]), []), len(a) - 1, (a[len(a) - 1], b[0]),
                     results[a[len(a) - 1], b[0]])
        if eq:
            if keep_fusion and clear.get((a[len(a) - 1], b[0])) == eq[len(a) - 1]:
                return None
            return eq
    if la in u'ṃṁm' and fb in u'aāiīuūeo':
        eq = _unique(ix.nasal_vowel.get((a[:len(a) - 1], b), []), len(a) - 1, (a[len(a) - 1],))
        if eq:
            return eq
    if la in u'aāiīuūeo':
        eq = ix.geminate.get((a, b))
        if eq:
            return eq
    return None


def undo_assimilation(C, list words, forms, dict report, canonical=None, neutral=None):
    """`collate._undo_assimilation` (the canonical and neutral sets, when given, are the ones
    it computes from `forms`)."""
    if not words:
        return words
    canon, wp = C.canonical_sandhi, C._without_point
    Word, wjoin, origin_of = C.Word, C._wjoin, C.origin_of
    if canonical is None:
        canonical = {canon(x) for x in forms}
    if neutral is None:
        neutral = {wp(x) for x in forms}
    cdef list out = [], attempts
    cdef Py_ssize_t i = 0, n = 0, N = len(words), sobra
    cdef str body_, head
    while i < N:
        w = words[i]
        sig = words[i + 1] if i + 1 < N else ''
        attempts = []
        if sig:
            attempts.append((w, sig, 0))
        for tail in ('iti', 'ti'):
            if len(w) > len(tail) + 3 and w.endswith(tail):
                attempts.append((w[:len(w) - len(tail)], tail, len(tail)))
        done = False
        for body_o, tail, sobra in attempts:
            body_ = str(body_o)
            if not body_.endswith('mme') or body_o in forms:
                continue
            head = body_[:len(body_) - 3]
            if wp(canon(head + 'ṃ')) in neutral and canon('me' + tail) in canonical:
                out.append(Word(head + 'ṃ', origin_of(w)))
                out.append(wjoin((w,) if sobra else (w, sig), 'me' + tail))
                n += 1
                i += 2 if not sobra else 1
                done = True
                break
        if not done:
            out.append(w)
            i += 1
    if n:
        report['asimilaciones deshechas'] = report.get('asimilaciones deshechas', 0) + n
    return out


def join_elisions(C, list words, elisions, otras, dict report):
    """`collate._join_elisions`."""
    canon, a_letter, wjoin = C.canonical_sandhi, C.a_letter, C._wjoin
    cdef list out = [], group
    cdef Py_ssize_t i = 0, n, k, N = len(words)
    cdef bint ok
    while i < N:
        done = False
        for n in (3, 2):
            group = words[i:i + n]
            if len(group) != n:
                continue
            ok = True
            for k in range(n - 1):
                if (group[k], group[k + 1]) not in elisions:
                    ok = False
                    break
            if ok and (canon(''.join(group)) in otras or (n == 2 and a_letter(group[0]))):
                out.append(wjoin(group))
                report['elisiones impresas juntadas'] = report.get('elisiones impresas juntadas', 0) + 1
                i += n
                done = True
                break
        if not done:
            out.append(words[i])
            i += 1
    return out


def join_divisions(C, base_txt, txt_witness, dict report, elisions=frozenset(), otras=frozenset()):
    """`collate._join_divisions`."""
    cdef BaseIndex ix = base_index(base_txt, C)
    canon = C.canonical_sandhi
    wjoin, wsplit, by_sandhi = C._wjoin, C._wsplit, C._by_sandhi
    cdef bint keep_fusion = C.KEEP_FUSION, both = C.BOTH_DIVISIONS
    cdef dict clear = C._CLEAR_FUSION, results = C.JUNCTURE_RESULTS
    cdef set forms = ix.forms, ngrams = ix.ngrams
    cdef dict separa = ix.separa, forms_s = ix.forms_s, split_s = ix.split_s
    cdef list words = txt_witness.split(), out = []
    cdef set elididas = set()
    cdef Py_ssize_t i = 0, n, N
    if elisions:
        words = join_elisions(C, words, elisions, otras, report)
        elididas = set(words) - set(txt_witness.split())
    words = undo_assimilation(C, words, forms, report, ix.canonical, ix.neutral)
    loose_box = C._LOOSE
    if loose_box['base'] != base_txt:
        loose_box['base'], loose_box['r'] = base_txt, {}
    cdef dict loose = loose_box['r']
    N = len(words)
    while i < N:
        unido = None
        for n in (3, 2):
            if i + n > N:
                continue
            joined = ''.join(words[i:i + n])
            if both and ' '.join(words[i:i + n]) in ngrams:
                break
            if joined in forms:
                unido = joined
                break
            eq = forms_s.get(canon(joined))
            if eq:
                unido = eq
                break
            if n == 2:
                eq = _join_phonological(ix, str(words[i]), str(words[i + 1]), keep_fusion, clear, results)
                if eq:
                    unido = eq
                    break
        w = words[i]
        if unido:
            out.append(wjoin(words[i:i + n], unido))
            report['divisiones unidas'] = report.get('divisiones unidas', 0) + 1
            i += n
        elif w in separa and w not in forms:
            out.extend(wsplit(separa[w], w))
            report['divisiones unidas'] = report.get('divisiones unidas', 0) + 1
            i += 1
        elif w not in forms and split_s.get(canon(w)):
            out.extend(wsplit(split_s[canon(w)], w))
            report['junturas de sandhi'] = report.get('junturas de sandhi', 0) + 1
            i += 1
        else:
            suelto = '' if w in elididas else loose.get(w)
            if suelto is None:
                suelto = by_sandhi(w, forms, ngrams) or ''
                loose[w] = suelto
            if suelto:
                out.extend(wsplit(suelto, w))
                report['junturas de sandhi'] = report.get('junturas de sandhi', 0) + 1
            else:
                out.append(w)
            i += 1
    return C.Text(out)


def for_collation_words(C, t):
    """`collate._for_collation_words`."""
    Word, origin_of, fc = C.Word, C.origin_of, C._for_collation
    cdef list whole = fc(str(t)).split()
    cdef list pieces = [], plain
    for w in t.split():
        o = origin_of(w)
        for x in C._for_collation_of(w).split():
            pieces.append(Word(x, o))
    plain = [str(x) for x in pieces]
    if plain == whole:
        return C.Text(pieces)
    out = [Word(w) for w in whole]
    for a, b, n in C.sequences.blocks(plain, whole):
        for k in range(n):
            out[b + k] = Word(whole[b + k], pieces[a + k].origin)
    return C.Text(out)


# ------------------------------------------------------------------ blocks (batch 3)
def blocks_by_anchors(C, base_txt, dict prepared, bint always=False):
    """`collate._blocks_by_anchors`."""
    cdef list base = base_txt.split(), comunes, cuts, out
    cdef dict por_testigo, words, desde_t, segment
    cdef Py_ssize_t last, desde, b, hasta_t
    Text = C.Text
    if (len(base) < 2 * C.WORDS_PER_BLOCK and not always) or not prepared:
        return [(base_txt, dict(prepared))]
    por_testigo = {s: dict(anchors(base, t.split())) for s, t in prepared.items()}
    sets = [set(d) for d in por_testigo.values()]
    comunes = sorted(set.intersection(*sets)) if sets else []
    if not comunes:
        return [(base_txt, dict(prepared))]
    cuts, last = [], 0
    for b in comunes:
        if b - last >= C.WORDS_PER_BLOCK:
            cuts.append(b)
            last = b
    if not cuts:
        return [(base_txt, dict(prepared))]
    out, desde = [], 0
    words = {s: t.split() for s, t in prepared.items()}
    desde_t = {s: 0 for s in prepared}
    for b in cuts + [len(base)]:
        segment = {}
        for s in prepared:
            hasta_t = por_testigo[s][b] if b in por_testigo[s] else len(words[s])
            segment[s] = Text(words[s][desde_t[s]:hasta_t])
            desde_t[s] = hasta_t
        out.append((' '.join(base[desde:b]), segment))
        desde = b
    return out


def cuttable(list base, list witness, Py_ssize_t n=5):
    """`collate._cuttable`."""
    cdef dict m = {}, out
    cdef Py_ssize_t a, j, k
    cdef list ks
    for a, j in ngram_anchors(base, witness, n):
        for k in range(n):
            m.setdefault(a + k, j + k)
    out = {b: m[b] for b in m if b - 1 in m and m[b] == m[b - 1] + 1}
    ks = sorted(m)
    for k in range(len(ks) - 1):
        a, j = ks[k], ks[k + 1]
        if j - a > 1 and m[j] == m[a] + 1:
            for b in range(a + 1, j + 1):
                out.setdefault(b, m[j])
    return out


cdef inline Py_ssize_t _bisect_left(Py_ssize_t *x, Py_ssize_t n, Py_ssize_t v) noexcept nogil:
    cdef Py_ssize_t lo = 0, hi = n, mid
    while lo < hi:
        mid = (lo + hi) // 2
        if x[mid] < v:
            lo = mid + 1
        else:
            hi = mid
    return lo


cdef inline Py_ssize_t _bisect_right(Py_ssize_t *x, Py_ssize_t n, Py_ssize_t v) noexcept nogil:
    cdef Py_ssize_t lo = 0, hi = n, mid
    while lo < hi:
        mid = (lo + hi) // 2
        if v < x[mid]:
            hi = mid
        else:
            lo = mid + 1
    return lo


def cut_by_own_anchors(C, base_segment, dict segs):
    """`collate._cut_by_own_anchors`: the plan by dynamic programming in C (doubles added in the
    Python's order, so ties and the 1e-6 per block resolve the same)."""
    cdef list base = base_segment.split(), cand_l, bounds, out, own
    cdef Py_ssize_t L = len(base), W = len(segs), nc, qi, pi, s, p, q, k, lo, b, kk
    cdef Py_ssize_t limit = C.BLOCK_LIMIT, step = C._OWN_ANCHOR_STEP
    cdef dict words = {s_: t.split() for s_, t in segs.items()}
    cdef list names = list(words)
    cdef dict Cs = {s_: C._cuttable(base, words[s_]) for s_ in names}    # its own default n, as the Python
    cdef set cand = {0, L}
    cdef Py_ssize_t **K = NULL
    cdef Py_ssize_t **V = NULL
    cdef Py_ssize_t *nK = NULL
    cdef Py_ssize_t *lenw = NULL
    cdef Py_ssize_t *cv = NULL
    cdef double *best = NULL
    cdef Py_ssize_t *prev = NULL
    cdef double INF = float('inf'), v
    cdef Py_ssize_t cost, after, before, x
    cdef bint cp, cq
    Text, Unc = C.Text, C._Uncollated
    for s_ in names:
        c = Cs[s_]
        cand |= set(c) if len(c) < 5000 else {b_ for b_ in c if b_ % step == 0}
    cand_l = sorted(b_ for b_ in cand if 0 <= b_ <= L)
    nc = len(cand_l)
    K = <Py_ssize_t **>PyMem_Malloc((W + 1) * sizeof(Py_ssize_t *))
    V = <Py_ssize_t **>PyMem_Malloc((W + 1) * sizeof(Py_ssize_t *))
    nK = <Py_ssize_t *>PyMem_Malloc((W + 1) * sizeof(Py_ssize_t))
    lenw = <Py_ssize_t *>PyMem_Malloc((W + 1) * sizeof(Py_ssize_t))
    cv = <Py_ssize_t *>PyMem_Malloc((nc + 1) * sizeof(Py_ssize_t))
    best = <double *>PyMem_Malloc((nc + 1) * sizeof(double))
    prev = <Py_ssize_t *>PyMem_Malloc((nc + 1) * sizeof(Py_ssize_t))
    if K is NULL or V is NULL or nK is NULL or lenw is NULL or cv is NULL or best is NULL or prev is NULL:
        PyMem_Free(K); PyMem_Free(V); PyMem_Free(nK); PyMem_Free(lenw)
        PyMem_Free(cv); PyMem_Free(best); PyMem_Free(prev)
        raise MemoryError()
    for s in range(W):
        K[s] = NULL
        V[s] = NULL
    try:
        for s in range(W):
            c = Cs[names[s]]
            ks = sorted(c)
            nK[s] = len(ks)
            lenw[s] = len(words[names[s]])
            K[s] = <Py_ssize_t *>PyMem_Malloc((nK[s] + 1) * sizeof(Py_ssize_t))
            V[s] = <Py_ssize_t *>PyMem_Malloc((nK[s] + 1) * sizeof(Py_ssize_t))
            if K[s] is NULL or V[s] is NULL:
                raise MemoryError()
            for k in range(nK[s]):
                K[s][k] = ks[k]
                V[s][k] = c[ks[k]]
        for k in range(nc):
            cv[k] = cand_l[k]
            best[k] = INF
            prev[k] = -1
        best[0] = 0.0
        with nogil:
            for qi in range(1, nc):
                q = cv[qi]
                lo = _bisect_left(cv, nc, q - limit)
                for pi in range(lo, qi):
                    if best[pi] == INF:
                        continue
                    p = cv[pi]
                    cost = 0
                    for s in range(W):
                        # cut_at(s, p) and cut_at(s, q)
                        kk = _bisect_left(K[s], nK[s], p)
                        cp = p == 0 or p == L or (kk < nK[s] and K[s][kk] == p)
                        kk = _bisect_left(K[s], nK[s], q)
                        cq = q == 0 or q == L or (kk < nK[s] and K[s][kk] == q)
                        if cp and cq:
                            continue
                        if q == L:
                            after = lenw[s]
                        else:
                            kk = _bisect_left(K[s], nK[s], q)
                            after = V[s][kk] if kk < nK[s] else lenw[s]
                        if p == 0:
                            before = 0
                        else:
                            kk = _bisect_right(K[s], nK[s], p) - 1
                            before = V[s][kk] if kk >= 0 else 0
                        x = after - before
                        if x > 0:
                            cost += x
                    v = best[pi] + <double>cost + 1e-6
                    if v < best[qi]:
                        best[qi] = v
                        prev[qi] = pi
        if best[nc - 1] == INF:
            return []
        bounds = []
        k = nc - 1
        while k > 0:
            bounds.append(cv[k])
            k = prev[k]
        bounds = [0] + sorted(bounds)
    finally:
        for s in range(W):
            PyMem_Free(K[s]); PyMem_Free(V[s])
        PyMem_Free(K); PyMem_Free(V); PyMem_Free(nK); PyMem_Free(lenw)
        PyMem_Free(cv); PyMem_Free(best); PyMem_Free(prev)
    out = [(' '.join(base[bounds[k]:bounds[k + 1]]), {}) for k in range(len(bounds) - 1)]
    for s_, w in words.items():
        c = Cs[s_]
        own = [k for k, b in enumerate(bounds) if b == 0 or b == L or b in c]
        wp = {k: (0 if bounds[k] == 0 else len(w) if bounds[k] == L else c[bounds[k]]) for k in own}
        for k in range(len(own) - 1):
            k0, k1 = own[k], own[k + 1]
            if k1 == k0 + 1:
                out[k0][1][s_] = Text(w[wp[k0]:wp[k1]])
                continue
            for kk in range(k0, k1):
                u = Unc('')
                u.skipped = wp[k1] - wp[k0] if kk == k0 else 0
                out[kk][1][s_] = u
    return out


def without_blocker(C, base_segment, dict segs, Py_ssize_t n, bint aparte=False):
    """`collate._without_blocker`."""
    import itertools
    cdef list sigla = sorted(segs), chunks, out
    cdef Py_ssize_t k, j, mayor
    limit = C.BLOCK_LIMIT
    for k in range(1, len(sigla) + (1 if aparte else 0)):
        best = None
        for excluded_ in itertools.combinations(sigla, k):
            rest = {s: t for s, t in segs.items() if s not in excluded_}
            if not rest:
                best = (n, excluded_, [(base_segment, {})])
                break
            chunks = blocks_by_anchors(C, base_segment, rest, True)
            mayor = max(len(b.split()) for b, _ in chunks)
            if mayor <= limit and (best is None or mayor < best[0]):
                best = (mayor, excluded_, chunks)
        if best:
            _, excluded_, chunks = best
            out = []
            for j, (b, sg) in enumerate(chunks):
                sg = dict(sg)
                for s in excluded_:
                    x = C._Uncollated('')
                    x.skipped = len(segs[s].split()) if j == 0 else 0
                    sg[s] = x
                out.append((b, sg))
            return out
    if not aparte:
        out = C._cut_by_own_anchors(base_segment, segs)
        if out:
            return out
    raise C.TooBigBlock(
        f'un tramo de {n} palabras sin anclas para partirlo en trozos de '
        f'{limit} como mucho, ni apartando testigos')


def blocks(C, base_txt, dict prepared, bint aparte=False):
    """`collate.blocks`."""
    cdef list excluded = [], chunks
    cdef Py_ssize_t n
    limit = C.BLOCK_LIMIT
    for base_segment, segs in C._blocks_by_anchors(base_txt, prepared):
        n = len(base_segment.split())
        if n <= limit:
            excluded.append((base_segment, segs))
            continue
        chunks = C._blocks_by_anchors(base_segment, segs, always=True)
        if max(len(b.split()) for b, _ in chunks) <= limit:
            excluded.extend(chunks)
            continue
        excluded.extend(C._without_blocker(base_segment, segs, n, aparte))
    return excluded


# ------------------------------------------------------------------ marks and pages (batch 4)
cdef str _peyyala_sub(str t, str rep):
    """`_PEYYALA.sub(rep, t)`: `…pe…|…` left to right."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, k
    cdef _Buf b = _Buf(n + 8)
    cdef Py_ssize_t m = PyUnicode_GET_LENGTH(rep)
    while i < n:
        if PyUnicode_READ_CHAR(t, i) == u'…':
            if (i + 3 < n and PyUnicode_READ_CHAR(t, i + 1) == u'p' and PyUnicode_READ_CHAR(t, i + 2) == u'e'
                    and PyUnicode_READ_CHAR(t, i + 3) == u'…'):
                i += 4
            else:
                i += 1
            for k in range(m):
                b.put(PyUnicode_READ_CHAR(rep, k))
            continue
        b.put(PyUnicode_READ_CHAR(t, i))
        i += 1
    return b.text()


cdef list _peyyala_starts(str t):
    """Start offsets of `_PEYYALA.finditer(t)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0
    cdef list out = []
    while i < n:
        if PyUnicode_READ_CHAR(t, i) == u'…':
            out.append(i)
            if (i + 3 < n and PyUnicode_READ_CHAR(t, i + 1) == u'p' and PyUnicode_READ_CHAR(t, i + 2) == u'e'
                    and PyUnicode_READ_CHAR(t, i + 3) == u'…'):
                i += 4
            else:
                i += 1
            continue
        i += 1
    return out


def base_marks(C, t):
    """`collate.base_marks`."""
    fc = C._for_collation
    cdef set out = set()
    cdef Py_ssize_t count = 0
    cdef str tok
    for tok in _punct_only(str(t or '')).split():
        for s0 in _peyyala_starts(tok):
            out.add(count + len(fc(tok[:s0]).split()))
        count += len(fc(tok).split())
    return out


def text_with_marks(C, t, base_txt, otras=None):
    """`collate.text_with_marks`."""
    canon, fc = C.canonical_sandhi, C._for_collation
    elision = C._ELISIONS.get(t, frozenset()) if C.PRINTED_ELISION and t else frozenset()
    if elision and otras is None:
        otras = {canon(w) for w in fc(base_txt).split()}
    s = _peyyala_sub(_punct_only(str(t or '')), ' ' + C._SENTINEL + ' ')
    return C._join_divisions(base_txt, fc(s), {}, elision, otras or frozenset()).split()


def witness_marks(C, raw, base_txt, preparado):
    """`collate.witness_marks`."""
    cdef list sin = [], position = [], rec
    cdef dict a_rec
    cdef Py_ssize_t a, b, n, k
    sentinel = C._SENTINEL
    for w in C.text_with_marks(raw, base_txt):
        if w == sentinel:
            if sin and (not position or position[len(position) - 1] != len(sin)):
                position.append(len(sin))
        else:
            sin.append(w)
    rec = preparado.split()
    if not position or not rec:
        return []
    if sin == rec:
        return position
    a_rec = {}
    for a, b, n in C.sequences.blocks(sin, rec):
        for k in range(n):
            a_rec[a + k] = b + k
    return sorted({a_rec[m - 1] + 1 for m in position if m - 1 in a_rec})


def witness_braces(C, sheets_e, hojas_sin, preparado):
    """`collate.witness_braces`."""
    cdef list rec = preparado.split(), pairs, pal = [], mark = [], con, rest, m, out
    cdef Py_ssize_t a, b, n, k, a0, a1, b0, b1
    fc = C._for_collation
    if not sheets_e or not hojas_sin or not rec:
        return [False] * len(rec)
    if [r for r, _ in sheets_e] == [r for r, _ in hojas_sin]:
        pairs = [(t, s) for (_, t), (_, s) in zip(sheets_e, hojas_sin)]
    else:
        sin = dict(hojas_sin)
        pairs = [(t, sin.get(r, t)) for r, t in sheets_e]
    for text, texto_sin in pairs:
        con = fc(text).split()
        rest = fc(texto_sin).split()
        m = [True] * len(con)
        for a, b, n in C.sequences.blocks(con, rest):
            for k in range(n):
                m[a + k] = False
        pal.extend(con)
        mark.extend(m)
    out = [False] * len(rec)
    if not any(mark):
        return out
    for op, a0, a1, b0, b1 in C.sequences.opcodes(pal, rec):
        if op == 'equal':
            out[b0:b1] = mark[a0:a1]
        elif op == 'replace' and any(mark[a0:a1]):
            out[b0:b1] = [True] * (b1 - b0)
    return out


def witness_pages(C, sheets_e, preparado):
    """`collate.witness_pages`."""
    cdef list pal = [], pag = [], rec, out, w
    cdef Py_ssize_t a, b, n, k
    fc = C._for_collation
    for ref, text in sheets_e or ():
        w = fc(text).split()
        pal.extend(w)
        pag.extend([ref] * len(w))
    rec = preparado.split()
    if not pal or not rec:
        return []
    out = [None] * len(rec)
    for a, b, n in C.sequences.blocks(pal, rec):
        for k in range(n):
            out[b + k] = pag[a + k]
    ultima = None
    for k in range(len(out)):
        x = out[k]
        if x is None:
            out[k] = ultima
        else:
            ultima = x
    return out


cdef inline bint _letter(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) and not Py_UNICODE_ISDECIMAL(c) and c != u'_'


cdef list _printed_words(str t, bint with_point):
    """`_PRINTED_WORD.findall(t)` (with_point False) or `[(m.group(1), m.group(2))
    for m in _CUT_WORD.finditer(t)]` (True):
    `’?[^\\W\\d_](?:[^\\W\\d_]|’|-(?=[^\\W\\d_]))*’?` and, for the second, `([.°]?)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef list out = []
    cdef Py_UCS4 c
    while i < n:
        c = PyUnicode_READ_CHAR(t, i)
        if c == u'’' and i + 1 < n and _letter(PyUnicode_READ_CHAR(t, i + 1)):
            j = i + 2
        elif _letter(c):
            j = i + 1
        else:
            i += 1
            continue
        while j < n:
            c = PyUnicode_READ_CHAR(t, j)
            if _letter(c) or c == u'’' or (c == u'-' and j + 1 < n and _letter(PyUnicode_READ_CHAR(t, j + 1))):
                j += 1
            else:
                break
        if with_point:
            if j < n and (PyUnicode_READ_CHAR(t, j) == u'.' or PyUnicode_READ_CHAR(t, j) == u'°'):
                out.append((t[i:j], t[j]))
                j += 1
            else:
                out.append((t[i:j], ''))
        else:
            out.append(t[i:j])
        i = j
    return out


def printed_elisions(C, raw, libro=None):
    """`collate._printed_elisions`."""
    pn, fc = C.pn, C._for_collation
    cdef str impreso = pn.normalize(raw, 'pts', libro=libro, signs=True)
    cdef list pals = _printed_words(impreso, False), x, y
    cdef set pairs = set()
    cdef Py_ssize_t k
    for k in range(len(pals) - 1):
        a, b = pals[k], pals[k + 1]
        if a.endswith('’') or b.startswith('’'):
            x = fc(pn.for_comparison(a)).split()
            y = fc(pn.for_comparison(b)).split()
            if x and y:
                pairs.add((x[len(x) - 1], y[0]))
    return frozenset(pairs)


def printed_truncations(C, raw, libro=None):
    """`collate._printed_truncations`."""
    import collections
    from foureditions.alignment import truncations_source as ts
    pn, fc, a_letter = C.pn, C._for_collation, C.a_letter
    final = C._WORD_FINAL
    cdef str impreso = pn.normalize(raw, 'pts', libro=libro, signs=True)
    cut, whole = collections.Counter(), collections.Counter()
    cdef list ws
    for g1, g2 in _printed_words(impreso, True):
        ws = fc(pn.for_comparison(g1)).split()
        if not ws:
            continue
        whole.update(ws[:len(ws) - 1])
        w = ws[len(ws) - 1]
        if g2 and not g1.endswith('’') and len(w) > 1 and not a_letter(w) \
                and (g2 == '°' or w[len(w) - 1] not in final):
            cut[w] += 1
        else:
            whole[w] += 1
    out = set()
    for w, n in cut.items():
        d = ts.decision(libro, w)
        if d == 'abreviatura' or (not d and n > whole[w]):
            out.add(w)
    return frozenset(out)


def truncated(base, reading, cut):
    """`collate.truncated`."""
    cdef list ws = [w for w in (reading or '').split() if w in cut], b
    if not ws:
        return None
    b = (base or '').split()
    b.append(''.join(b))
    for w in ws:
        if not any(x.startswith(w) and x != w for x in b):
            return False
    return True
