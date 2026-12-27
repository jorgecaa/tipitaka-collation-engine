# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""Preparation of the collation in C (`PLAN-cython-colacion.md`, phase 4).

Each function reproduces its Python counterpart in `alignment/collate.py` or
`alignment/anchors.py` exactly, with `re`'s Unicode classes (`\\w` alnum or `_`, `\\s`, `\\d`
decimal) and the same tie-breaking; the Python stays as oracle and the input/output tests
(`research/cython/io_capture.py`) compare them on the sample units."""
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH
from cpython.mem cimport PyMem_Malloc, PyMem_Free, PyMem_Realloc
from libc.stdint cimport int32_t, uint32_t, uint64_t
from libc.string cimport memcmp, memcpy, memset

cdef extern from "Python.h":
    bint Py_UNICODE_ISALNUM(Py_UCS4 ch)
    bint Py_UNICODE_ISDECIMAL(Py_UCS4 ch)
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)
    Py_UCS4 Py_UNICODE_TOLOWER(Py_UCS4 ch)
    object PyUnicode_FromKindAndData(int kind, const void *buffer, Py_ssize_t size)
    int PyUnicode_4BYTE_KIND

from foureditions.accelerators.forms_fast import _fold
from foureditions.accelerators.ids_fast cimport Ids
from foureditions.accelerators.ints_fast cimport Codebook, Ints, ints_new
from foureditions.accelerators.text_fast cimport text_new, word_like, word_new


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


cdef Py_ssize_t _canonical_c(const Py_UCS4 *s, Py_ssize_t n, Py_UCS4 *a, Py_UCS4 *b) noexcept:
    """The canonical form of the lower-case letters `s`, left in `a`; `b` is room for as many."""
    cdef Py_ssize_t i, m = 0
    cdef Py_UCS4 c
    # _FINAL then the spaces removed
    for i in range(n):
        c = s[i]
        if Py_UNICODE_ISSPACE(c):
            continue
        if _nasal(c) and (i + 1 == n or Py_UNICODE_ISSPACE(s[i + 1])):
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
    return m


def canonical_sandhi(t):
    """`collate.canonical_sandhi` (without its cache, which stays in Python)."""
    cdef str s = (t or '').lower()
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(s), i, m
    cdef Py_UCS4 *a = <Py_UCS4 *>PyMem_Malloc(3 * (n + 1) * sizeof(Py_UCS4))
    if a is NULL:
        raise MemoryError()
    try:
        for i in range(n):
            a[2 * (n + 1) + i] = PyUnicode_READ_CHAR(s, i)
        m = _canonical_c(a + 2 * (n + 1), n, a, a + n + 1)
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, a, m)
    finally:
        PyMem_Free(a)


# ------------------------------------------------------------------ a dictionary by letters
cdef struct _Key:
    Py_ssize_t at                     # where its letters begin in `text`
    uint64_t h
    int32_t n, value


cdef class Letters:
    """Letters being put together, to be looked up without making a `str` of them."""
    cdef Py_UCS4 *p
    cdef Py_ssize_t n, room

    def __dealloc__(self):
        PyMem_Free(self.p)

    cdef int reserve(self, Py_ssize_t n) except -1:
        cdef Py_UCS4 *q
        if n > self.room:
            q = <Py_UCS4 *>PyMem_Realloc(self.p, (2 * n + 32) * sizeof(Py_UCS4))
            if q is NULL:
                raise MemoryError()
            self.p, self.room = q, 2 * n + 32
        return 0

    cdef int add(self, object w, Py_ssize_t a, Py_ssize_t b) except -1:
        """The letters of `w` from `a` to `b`."""
        cdef Py_ssize_t k
        self.reserve(self.n + b - a + 1)
        for k in range(a, b):
            self.p[self.n] = PyUnicode_READ_CHAR(w, k)
            self.n += 1
        return 0

    cdef int put(self, Py_UCS4 c) except -1:
        self.reserve(self.n + 1)
        self.p[self.n] = c
        self.n += 1
        return 0

    cdef int words(self, list ws, Py_ssize_t i, Py_ssize_t n, bint spaced) except -1:
        """Those of `ws[i:i + n]`, one after another, with a space between them or not."""
        cdef Py_ssize_t k
        self.n = 0
        for k in range(i, i + n):
            if spaced and k > i:
                self.put(u' ')
            self.add(ws[k], 0, PyUnicode_GET_LENGTH(ws[k]))
        return 0

    cdef int canonical(self, Letters said, Letters room) except -1:
        """The canonical form of `said` (`canonical_sandhi`)."""
        cdef Py_ssize_t k
        for k in range(said.n):
            if Py_UNICODE_TOLOWER(said.p[k]) != said.p[k]:
                low = PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, said.p, said.n).lower()
                said.n = 0
                said.add(low, 0, PyUnicode_GET_LENGTH(low))
                break
        self.reserve(said.n + 1)
        room.reserve(said.n + 1)
        self.n = _canonical_c(said.p, said.n, self.p, room.p)
        return 0


cdef class Spelt:
    """From letters to a number, in C: what a `dict` with a `str` for key would be, but asked with
    the letters where they are. Keys keep the order they came in."""
    cdef Py_UCS4 *text                # the letters of every key, one after another
    cdef Py_ssize_t used, room
    cdef _Key *keys
    cdef Py_ssize_t many, keys_room
    cdef int32_t *slots               # key + 1, or 0
    cdef Py_ssize_t size

    def __dealloc__(self):
        PyMem_Free(self.text)
        PyMem_Free(self.keys)
        PyMem_Free(self.slots)

    cdef uint64_t _h(self, const Py_UCS4 *s, Py_ssize_t n) noexcept:
        cdef uint64_t h = 1469598103934665603ULL
        cdef Py_ssize_t k
        for k in range(n):
            h = (h ^ <uint64_t>s[k]) * 1099511628211ULL
        return h ^ (h >> 29)

    cdef Py_ssize_t find(self, const Py_UCS4 *s, Py_ssize_t n) noexcept:
        """Which key it is, or -1."""
        cdef uint64_t h
        cdef Py_ssize_t slot, k
        if self.many == 0:
            return -1
        h = self._h(s, n)
        slot = <Py_ssize_t>(h & <uint64_t>(self.size - 1))
        while self.slots[slot]:
            k = self.slots[slot] - 1
            if self.keys[k].h == h and self.keys[k].n == n and \
                    memcmp(self.text + self.keys[k].at, s, n * sizeof(Py_UCS4)) == 0:
                return k
            slot = (slot + 1) & (self.size - 1)
        return -1

    cdef int32_t get(self, const Py_UCS4 *s, Py_ssize_t n) noexcept:
        """Its number, or -1."""
        cdef Py_ssize_t k = self.find(s, n)
        return self.keys[k].value if k >= 0 else -1

    cdef bint put(self, const Py_UCS4 *s, Py_ssize_t n, int32_t value, bint over) except -1:
        """Whether it is new. One there already takes the new number only if `over`."""
        cdef Py_ssize_t k = self.find(s, n), slot, size
        cdef _Key *keys
        cdef Py_UCS4 *text
        cdef int32_t *slots
        if k >= 0:
            if over:
                self.keys[k].value = value
            return False
        if self.many == self.keys_room:
            size = 2 * self.keys_room + 64
            keys = <_Key *>PyMem_Realloc(self.keys, size * sizeof(_Key))
            if keys is NULL:
                raise MemoryError()
            self.keys, self.keys_room = keys, size
        if self.used + n > self.room:
            size = 2 * (self.used + n) + 256
            text = <Py_UCS4 *>PyMem_Realloc(self.text, size * sizeof(Py_UCS4))
            if text is NULL:
                raise MemoryError()
            self.text, self.room = text, size
        if 2 * (self.many + 1) > self.size:
            size = 4 * self.size if self.size else 256
            slots = <int32_t *>PyMem_Malloc(size * sizeof(int32_t))
            if slots is NULL:
                raise MemoryError()
            memset(slots, 0, size * sizeof(int32_t))
            for k in range(self.many):
                slot = <Py_ssize_t>(self.keys[k].h & <uint64_t>(size - 1))
                while slots[slot]:
                    slot = (slot + 1) & (size - 1)
                slots[slot] = <int32_t>(k + 1)
            PyMem_Free(self.slots)
            self.slots, self.size = slots, size
        k = self.many
        memcpy(self.text + self.used, s, n * sizeof(Py_UCS4))
        self.keys[k].at, self.keys[k].n, self.keys[k].value = self.used, <int32_t>n, value
        self.keys[k].h = self._h(s, n)
        self.used += n
        slot = <Py_ssize_t>(self.keys[k].h & <uint64_t>(self.size - 1))
        while self.slots[slot]:
            slot = (slot + 1) & (self.size - 1)
        self.slots[slot] = <int32_t>(k + 1)
        self.many += 1
        return True

    def __contains__(self, w):
        cdef Letters said
        if not isinstance(w, str):
            return False
        said = Letters()
        said.add(w, 0, PyUnicode_GET_LENGTH(w))
        return self.find(said.p, said.n) >= 0

    def __len__(self):
        return self.many

    def __iter__(self):
        cdef Py_ssize_t k
        for k in range(self.many):
            yield PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, self.text + self.keys[k].at, self.keys[k].n)


# ------------------------------------------------------------------ is it the same reading
cdef inline Py_UCS4 _homorganic(Py_UCS4 c) noexcept:
    """The nasal of the class of `c` (`collate._HOMORGANIC`), or 0."""
    if c in u'kgṅ':
        return u'ṅ'
    if c in u'cjñ':
        return u'ñ'
    if c in u'ṭḍṇ':
        return u'ṇ'
    if c in u'tdn':
        return u'n'
    if c in u'pbm':
        return u'm'
    return 0


cdef int _identical_c(Letters out, str t, bint ee) except -1:
    """`collate._identical_key` of the lower-case text `t`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i, m
    cdef Py_UCS4 c, h
    out.n = 0
    out.reserve(n + 1)
    for i in range(n):
        c = PyUnicode_READ_CHAR(t, i)
        if Py_UNICODE_ISSPACE(c):
            continue
        if (c == u'm' or ee and c == u'n') and \
                (i + 1 == n or Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, i + 1))):
            c = u'ṃ'                  # at the end of a word
        out.p[out.n] = c
        out.n += 1
    m = out.n
    if ee:
        for i in range(m - 1):
            if out.p[i] == u'ṅ' and (out.p[i + 1] == u's' or out.p[i + 1] == u'h'):
                out.p[i] = u'ṃ'
    i = 0
    while i + 1 < m:
        if out.p[i] == u'ñ' and out.p[i + 1] == u'ñ':
            out.p[i], out.p[i + 1] = u'ṃ', u'y'
            i += 2
        else:
            i += 1
    for i in range(m - 1):
        if out.p[i] == u'ñ' and out.p[i + 1] == u'h':
            out.p[i] = u'ṃ'
    for i in range(m - 1):
        if out.p[i] == u'ṃ':
            h = _homorganic(out.p[i + 1])
            if h:
                out.p[i] = h
    return 0


def identical_key(text, bint ee):
    """`collate._identical_key`; `ee`: whether the text is of the PTS."""
    cdef Letters out = Letters()
    _identical_c(out, str(text).lower(), ee)
    return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, out.p, out.n)


cdef bint _same_letters(str a, str b) noexcept:
    """The same letters, wherever the spaces are?"""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(a), m = PyUnicode_GET_LENGTH(b), i = 0, j = 0
    while True:
        while i < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(a, i)):
            i += 1
        while j < m and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(b, j)):
            j += 1
        if i == n or j == m:
            return i == n and j == m
        if PyUnicode_READ_CHAR(a, i) != PyUnicode_READ_CHAR(b, j):
            return False
        i += 1
        j += 1


def same_reading(witness, base, bint ee):
    """`collate.same_reading`, on the letters and without a text for each step."""
    cdef str w = str(witness).lower(), b = str(base).lower()
    cdef Letters x, y
    if w == b or _same_letters(w, b):
        return True
    x, y = Letters(), Letters()
    _identical_c(x, w, ee)
    _identical_c(y, b, False)
    return x.n == y.n and memcmp(x.p, y.p, x.n * sizeof(Py_UCS4)) == 0


def spelling(word):
    """`collate._spelling`."""
    cdef str t = (word or '').lower()
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i, m = 0
    cdef Py_UCS4 c
    cdef Letters out = Letters()
    out.reserve(n + 1)
    for i in range(n):
        c = PyUnicode_READ_CHAR(t, i)
        if c == u'ā':
            c = u'a'
        elif c == u'ī':
            c = u'i'
        elif c == u'ū':
            c = u'u'
        elif c == u'ṃ' or c == u'ṁ':
            c = u'm'
        elif c == u'ñ' or c == u'ṅ' or c == u'ṇ':
            c = u'n'
        elif c == u'ṭ':
            c = u't'
        elif c == u'ḍ':
            c = u'd'
        elif c == u'v':
            c = u'b'
        out.p[i] = c
    for i in range(n - 1):
        if out.p[i] == u'm' and out.p[i + 1] in u'kgcjtdnylhs':
            out.p[i] = u'n'
    for i in range(n - 1):
        if out.p[i] == u'n' and out.p[i + 1] in u'pbm':
            out.p[i] = u'm'
    for i in range(n):
        if m and out.p[m - 1] == out.p[i] and out.p[i] != u'\n':
            continue
        out.p[m] = out.p[i]
        m += 1
    return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, out.p, m)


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
cdef int32_t *_codes(list words, Ids vocab) except NULL:
    cdef Py_ssize_t n = len(words), i
    cdef int32_t *c = <int32_t *>PyMem_Malloc((n + 1) * sizeof(int32_t))
    if c is NULL:
        raise MemoryError()
    for i in range(n):
        c[i] = vocab.code(words[i])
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
    cdef Ids vocab = Ids()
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
    cdef Ids vocab = Ids()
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


cdef Ints _align_c(const int32_t *A, Py_ssize_t La, const int32_t *B, Py_ssize_t Lb, Py_ssize_t look):
    """`anchors.align` over codes: for each word of the base, its place in the witness, or -1."""
    cdef Ints out = ints_new(La)
    cdef Py_ssize_t *ex = NULL
    cdef Py_ssize_t i, k, b0, t0, b1, t1
    cdef list anc
    if La == 0:
        return out
    if Lb == 0:
        for i in range(La):
            out.p[i] = -1
        return out
    ex = <Py_ssize_t *>PyMem_Malloc((La + 1) * sizeof(Py_ssize_t))
    if ex is NULL:
        raise MemoryError()
    try:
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
        for i in range(La):
            out.p[i] = <int32_t>ex[i]
        return out
    finally:
        PyMem_Free(ex)


def align_codes(Ints base, Ints witness, Py_ssize_t look=40):
    """`anchors.align` of two texts already in codes of one vocabulary, as `Ints` (-1: no pair)."""
    return _align_c(base.p, base.n, witness.p, witness.n, look)


def align_places(list base, list witness, Py_ssize_t look=40):
    """`anchors.align` as `Ints` (-1: no pair)."""
    cdef Codebook book = Codebook()
    cdef Ints A = book.encode_c(base), B = book.encode_c(witness)
    return _align_c(A.p, A.n, B.p, B.n, look)


def align(list base, list witness, Py_ssize_t look=40):
    """`anchors.align`."""
    return align_places(base, witness, look).places()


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
    """What `collate._join_divisions` asks of the base, built once per base text (it depends only on
    it): its words, its 2- and 3-grams joined and apart, and both by canonical form. Each is a table
    from letters to a place in the base (`Spelt`). Ties resolve as in Python: the first joined
    n-gram, the last by canonical form, and for a word by canonical form what
    `collate.FORMS_S_MOST_FREQUENT` says: the order a set is walked in changes with the hash seed.

    The three junctions (`_join_phonological`) need no index: they ask `spelt` for the few words
    that would do, letter by letter."""
    cdef public object base
    cdef public set forms
    cdef public list words            # of the base, in order
    cdef public Spelt spelt           # word → its first place
    cdef public Spelt by_canonical    # canonical form of a word → place of the word that stands for it
    cdef public Spelt ngrams          # n-gram with its spaces
    cdef public Spelt separa          # n-gram joined → 4 × its place + its words
    cdef public Spelt split_s         # the same, by canonical form
    cdef object _neutral

    def __init__(self, base_txt, C):
        cdef list base_p = base_txt.split()
        cdef Py_ssize_t n, j, k, L = len(base_p)
        cdef Letters said = Letters(), form = Letters(), room = Letters()
        cdef int32_t *times = <int32_t *>PyMem_Malloc((L + 1) * sizeof(int32_t))
        cdef int32_t *first = <int32_t *>PyMem_Malloc((L + 1) * sizeof(int32_t))
        cdef int32_t held
        if times is NULL or first is NULL:
            PyMem_Free(times)
            PyMem_Free(first)
            raise MemoryError()
        self.base, self.words, self.forms, self._neutral = base_txt, base_p, set(base_p), None
        self.spelt, self.by_canonical = Spelt(), Spelt()
        self.ngrams, self.separa, self.split_s = Spelt(), Spelt(), Spelt()
        try:
            for n in (2, 3):
                for j in range(L - n + 1):
                    said.words(base_p, j, n, True)
                    self.ngrams.put(said.p, said.n, 0, False)
                    said.words(base_p, j, n, False)
                    if self.separa.put(said.p, said.n, <int32_t>(4 * j + n), False):
                        form.canonical(said, room)
                        self.split_s.put(form.p, form.n, <int32_t>(4 * j + n), True)
            for j in range(L):
                times[j] = 0
                said.words(base_p, j, 1, False)
                self.spelt.put(said.p, said.n, <int32_t>j, False)
                first[j] = self.spelt.get(said.p, said.n)
                times[first[j]] += 1
            if C.FORMS_S_MOST_FREQUENT:
                # `collate._forms_by_canonical`: the base's most frequent spelling, the first read
                # between equals; never the order a set is walked in, which changes with the seed
                for j in range(L):
                    if first[j] != j:
                        continue
                    said.words(base_p, j, 1, False)
                    form.canonical(said, room)
                    held = self.by_canonical.get(form.p, form.n)
                    if held < 0 or times[j] > times[held]:
                        self.by_canonical.put(form.p, form.n, <int32_t>j, True)
            else:
                for x in self.forms:
                    said.n = 0
                    said.add(x, 0, PyUnicode_GET_LENGTH(x))
                    held = self.spelt.get(said.p, said.n)
                    form.canonical(said, room)
                    self.by_canonical.put(form.p, form.n, held, True)
        finally:
            PyMem_Free(times)
            PyMem_Free(first)

    cdef str apart(self, int32_t value):
        """The n-gram of `separa` or `split_s`, with its spaces."""
        return ' '.join(self.words[value // 4:value // 4 + value % 4])

    def neutral(self, C):
        """The words without the points of the retroflexes; few texts ask it."""
        if self._neutral is None:
            wp = C._without_point
            self._neutral = {wp(x) for x in self.forms}
        return self._neutral


_INDEX = [None]


def base_index(base_txt, C):
    """The `BaseIndex` of `base_txt`, kept while the base is the same text."""
    cdef BaseIndex ix = _INDEX[0]
    if ix is None or ix.base != base_txt:
        ix = BaseIndex(base_txt, C)
        _INDEX[0] = ix
    return ix


cdef object _join_phonological(BaseIndex ix, object a, object b, bint keep_fusion, dict clear,
                               dict results, Letters said):
    """The word of the base that `a` and `b` make by one of the three junctions, or None. Of several
    that differ only in the letter of the junction, the one that has a letter of the witness there; a
    word alone must have one that the junction can leave (`collate._join_divisions_py`)."""
    cdef Py_ssize_t la_ = PyUnicode_GET_LENGTH(a), lb = PyUnicode_GET_LENGTH(b), at = la_ - 1
    cdef Py_UCS4 la, fb, c, one = 0, good_one = 0
    cdef int32_t place, only = -1, good = -1
    cdef int many = 0, goods = 0
    if la_ == 0 or lb == 0:
        return None
    la, fb = PyUnicode_READ_CHAR(a, la_ - 1), PyUnicode_READ_CHAR(b, 0)
    if _vowel(la) and _vowel(fb):
        can = results[a[la_ - 1], b[0]]
        if la_ > 1 and lb > 1:
            said.n = 0
            said.add(a, 0, la_)
            said.add(b, 1, lb)
            for c in u'aāiīuūeo':
                said.p[at] = c
                place = ix.spelt.get(said.p, said.n)
                if place >= 0:
                    many += 1
                    one, only = c, place
                    if c == la or c == fb:
                        goods += 1
                        good_one, good = c, place
            if many == 1:
                good_one, good, goods = one, only, 1 if one in can else 0
            if goods == 1:
                if keep_fusion and clear.get((a[la_ - 1], b[0])) == good_one:
                    return None
                return ix.words[good]
    if (la == u'ṃ' or la == u'ṁ' or la == u'm') and _vowel(fb) and la_ > 1:
        said.n = 0
        said.add(a, 0, la_)
        said.add(b, 0, lb)
        many, only, good = 0, -1, -1
        for c in u'ṃṁm':
            said.p[at] = c
            place = ix.spelt.get(said.p, said.n)
            if place >= 0:
                many += 1
                only = place
                if c == la:
                    good = place
        if many == 1:
            return ix.words[only]
        if good >= 0:
            return ix.words[good]
    if _vowel(la) and not _vowel(fb):
        said.n = 0
        said.add(a, 0, la_)
        said.put(fb)
        said.add(b, 0, lb)
        place = ix.spelt.get(said.p, said.n)
        if place >= 0:
            return ix.words[place]
    return None


def undo_assimilation(C, list words, forms, dict report, BaseIndex ix=None):
    """`collate._undo_assimilation` (`ix`, when given, has the canonical and neutral
    forms it computes from `forms`)."""
    if not words:
        return words
    canon, wp = C.canonical_sandhi, C._without_point
    Word, wjoin, origin_of = C.Word, C._wjoin, C.origin_of
    canonical = neutral = None        # asked for only by a word in `…mme`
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
            if canonical is None:
                canonical = {canon(x) for x in forms} if ix is None else ix.by_canonical
                neutral = {wp(x) for x in forms} if ix is None else ix.neutral(C)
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
    wjoin, wsplit, by_sandhi = C._wjoin, C._wsplit, C._by_sandhi
    cdef bint keep_fusion = C.KEEP_FUSION, both = C.BOTH_DIVISIONS
    cdef dict clear = C._CLEAR_FUSION, results = C.JUNCTURE_RESULTS
    cdef set forms = ix.forms
    cdef list words = txt_witness.split(), out = []
    cdef set elididas = set()
    cdef Py_ssize_t i = 0, n, N
    cdef Letters said = Letters(), form = Letters(), room = Letters()
    cdef int32_t place
    if elisions:
        words = join_elisions(C, words, elisions, otras, report)
        elididas = set(words) - set(txt_witness.split())
    words = undo_assimilation(C, words, forms, report, ix)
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
            if both:
                said.words(words, i, n, True)
                if ix.ngrams.find(said.p, said.n) >= 0:
                    break
            said.words(words, i, n, False)
            place = ix.spelt.get(said.p, said.n)
            if place < 0:
                form.canonical(said, room)
                place = ix.by_canonical.get(form.p, form.n)
            if place >= 0:
                unido = ix.words[place]
                break
            if n == 2:
                unido = _join_phonological(ix, words[i], words[i + 1], keep_fusion, clear, results, said)
                if unido:
                    break
        w = words[i]
        if unido:
            out.append(wjoin(words[i:i + n], unido))
            report['divisiones unidas'] = report.get('divisiones unidas', 0) + 1
            i += n
            continue
        if w not in forms:
            said.words(words, i, 1, False)
            place = ix.separa.get(said.p, said.n)
            if place >= 0:
                out.extend(wsplit(ix.apart(place), w))
                report['divisiones unidas'] = report.get('divisiones unidas', 0) + 1
                i += 1
                continue
            form.canonical(said, room)
            place = ix.split_s.get(form.p, form.n)
            if place >= 0:
                out.extend(wsplit(ix.apart(place), w))
                report['junturas de sandhi'] = report.get('junturas de sandhi', 0) + 1
                i += 1
                continue
        suelto = '' if w in elididas else loose.get(w)
        if suelto is None:
            suelto = by_sandhi(w, forms, ix.ngrams) or ''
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
    fc, of = C._for_collation, C._for_collation_of
    cdef list whole = fc(str(t)).split()
    cdef list pieces = [], out
    cdef Py_ssize_t a, b, n, k
    cdef bint same
    for w in t.split():
        for x in of(w).split():
            pieces.append(word_like(x, w))
    same = len(pieces) == len(whole)
    if same:
        for k in range(len(whole)):
            if pieces[k] != whole[k]:
                same = False
                break
    if same:
        return text_new(pieces)
    out = [word_new(w) for w in whole]
    for a, b, n in C.sequences.blocks([str(x) for x in pieces], whole):
        for k in range(n):
            out[b + k] = word_like(whole[b + k], pieces[a + k])
    return text_new(out)


# ------------------------------------------------------------------ blocks (batch 3)
def blocks_by_anchors(C, base_txt, dict prepared, bint always=False):
    """`collate._blocks_by_anchors`."""
    cdef list base = base_txt.split(), comunes, cuts, out
    cdef dict por_testigo, words, desde_t, segment
    cdef Py_ssize_t last, desde, b, hasta_t
    Text = C.Text
    if (len(base) < 2 * C.WORDS_PER_BLOCK and not always) or not prepared:
        return [(base_txt, dict(prepared))]
    por_testigo = {}
    for s, t in prepared.items():
        words_s = t.split()
        por_testigo[s] = dict(C._uncrossed(base, words_s, anchors(base, words_s)))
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
    if aparte and C.LONG_SPAN and len(sigla) == 1:
        out = C._cut_by_passages(base_segment, sigla[0], segs[sigla[0]])
        if max(len(b.split()) for b, _ in out) <= limit:
            return out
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
