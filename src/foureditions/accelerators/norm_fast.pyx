# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""`pali_norm` in C, batch 1 (`PLAN-cython-colacion.md`, phase 3): `for_comparison` and
`_common`, character scanners instead of regular expressions, with the exact character classes
of `re` in Unicode mode as CPython's `sre` defines them:

    \\w  = Py_UNICODE_ISALNUM or '_'      \\d = Py_UNICODE_ISDECIMAL     \\s = Py_UNICODE_ISSPACE
    [^\\W\\d_] (a «letter» below) = \\w and not \\d and not '_'
    re.I on ASCII i / t / n: i ↔ I, İ, ı (Python's documented extra matches); t ↔ T; n ↔ N

Square brackets (`_without_brackets`) stay in Python and are called only when the text has a
`[` (its pattern cannot match otherwise). Every function here is checked against `pali_norm`
by input/output tests (`research/cython/io_capture.py`)."""
from cpython.mem cimport PyMem_Malloc, PyMem_Free
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH

from foureditions.accelerators.ids_fast cimport Ids

cdef extern from "Python.h":
    object PyUnicode_FromKindAndData(int kind, const void *buffer, Py_ssize_t size)
    bint Py_UNICODE_ISALNUM(Py_UCS4 ch)
    bint Py_UNICODE_ISALPHA(Py_UCS4 ch)
    bint Py_UNICODE_ISDECIMAL(Py_UCS4 ch)
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)
    int PyUnicode_4BYTE_KIND


cdef inline bint _letter(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) and not Py_UNICODE_ISDECIMAL(c) and c != u'_'


cdef inline bint _vowel(Py_UCS4 c) noexcept:
    # _INITIAL_VOWELS = set('aāiīuūeoAĀIĪUŪEO')
    return c in u'aāiīuūeoAĀIĪUŪEO'


cdef inline bint _apos(Py_UCS4 c) noexcept:
    return c in u"'’‘ʼʻ`´′"


cdef inline bint _skip(Py_UCS4 c) noexcept:
    # _SKIP = [\s\d{}║,.;:!?*()\[\]"“”\-]
    return Py_UNICODE_ISSPACE(c) or Py_UNICODE_ISDECIMAL(c) or c in u'{}║,.;:!?*()[]"“”-'


cdef inline bint _ci_i(Py_UCS4 c) noexcept:
    return c == u'i' or c == u'I' or c == u'İ' or c == u'ı'


cdef inline bint _ci_t(Py_UCS4 c) noexcept:
    return c == u't' or c == u'T'


cdef inline bint _ci_n(Py_UCS4 c) noexcept:
    return c == u'n' or c == u'N'


cdef inline bint _not_letter_at(str t, Py_ssize_t i, Py_ssize_t n):
    """(?![^\\W\\d_]) at position i."""
    return i >= n or not _letter(PyUnicode_READ_CHAR(t, i))


cdef bint _iti_at(str t, Py_ssize_t i, Py_ssize_t n):
    """_FOLLOWED_BY_ITI_S.match(t[i:]): `iti(?![^\\W\\d_])`, re.I."""
    return (i + 3 <= n and _ci_i(PyUnicode_READ_CHAR(t, i)) and _ci_t(PyUnicode_READ_CHAR(t, i + 1))
            and _ci_i(PyUnicode_READ_CHAR(t, i + 2)) and _not_letter_at(t, i + 3, n))


cdef bint _after_quote(str t, Py_ssize_t i, Py_ssize_t n):
    """_AFTER_QUOTE.match(t[i:]): `\\s*(?:n?ti|iti[^\\W\\d_]*)(?![^\\W\\d_])`, re.I."""
    cdef Py_ssize_t j
    while i < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, i)):
        i += 1
    # n?ti
    j = i
    if j < n and _ci_n(PyUnicode_READ_CHAR(t, j)):
        if (j + 3 <= n and _ci_t(PyUnicode_READ_CHAR(t, j + 1)) and _ci_i(PyUnicode_READ_CHAR(t, j + 2))
                and _not_letter_at(t, j + 3, n)):
            return True
    if (j + 2 <= n and _ci_t(PyUnicode_READ_CHAR(t, j)) and _ci_i(PyUnicode_READ_CHAR(t, j + 1))
            and _not_letter_at(t, j + 2, n)):
        return True
    # iti[^\W\d_]*  — the greedy run always ends before a non-letter
    return (j + 3 <= n and _ci_i(PyUnicode_READ_CHAR(t, j)) and _ci_t(PyUnicode_READ_CHAR(t, j + 1))
            and _ci_i(PyUnicode_READ_CHAR(t, j + 2)))


cdef bint _is_elision(Py_UCS4 sign, Py_UCS4 before, str t, Py_ssize_t r, Py_ssize_t n):
    """`pali_norm._is_elision` for a one-character sign; the rest of the text starts at r."""
    cdef bint glued, letter
    cdef Py_ssize_t k
    cdef Py_UCS4 c0
    glued = r < n and not Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, r)) \
        and Py_UNICODE_ISALPHA(PyUnicode_READ_CHAR(t, r))
    k = r
    while k < n and _skip(PyUnicode_READ_CHAR(t, k)):
        k += 1
    letter = Py_UNICODE_ISALPHA(before)
    if letter and not _vowel(before) and before != u'ṃ' and before != u'ṁ':
        if (before == u'm' or before == u'n' or before == u'ñ' or before == u'ṅ') \
                and _iti_at(t, k, n):
            return False
        return k < n and _vowel(PyUnicode_READ_CHAR(t, k))
    if _after_quote(t, r, n):
        return False
    if sign == u'‘':
        return letter and glued
    if letter and glued:
        return True
    return glued and sign == u"'"


cdef class _Buf:
    cdef Py_UCS4 *d
    cdef Py_ssize_t n, cap

    def __cinit__(self, Py_ssize_t cap):
        self.cap = cap if cap > 0 else 1
        self.n = 0
        self.d = <Py_UCS4 *>PyMem_Malloc(self.cap * sizeof(Py_UCS4))
        if not self.d:
            raise MemoryError()

    def __dealloc__(self):
        PyMem_Free(self.d)

    cdef inline void put(self, Py_UCS4 c) noexcept:
        self.d[self.n] = c       # callers never write more than the capacity they asked for
        self.n += 1

    cdef str text(self):
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, self.d, self.n)


def apostrophes(str t):
    """`pali_norm._apostrophes`: each run of apostrophes/single quotation marks out, or `’`
    when it is a one-character elision sign."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef _Buf b = _Buf(n)
    cdef Py_UCS4 c, before
    while i < n:
        c = PyUnicode_READ_CHAR(t, i)
        if not _apos(c):
            b.put(c)
            i += 1
            continue
        j = i
        while j < n and _apos(PyUnicode_READ_CHAR(t, j)):
            j += 1
        before = PyUnicode_READ_CHAR(t, i - 1) if i else u' '
        if j - i == 1 and _is_elision(c, before, t, j, n):
            b.put(u'’')
        i = j
    return b.text()


def for_comparison(str t):
    """`pali_norm.for_comparison`: no `’`; a hyphen between two letters out (both looked at in
    the text without `’`); `ṃ` before `k`/`g` → `ṅ` (after the hyphens go)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i, m = 0
    cdef _Buf a = _Buf(n), b
    cdef Py_UCS4 c
    for i in range(n):
        c = PyUnicode_READ_CHAR(t, i)
        if c != u'’':
            a.put(c)
    m = a.n
    b = _Buf(m)
    for i in range(m):
        c = a.d[i]
        if c == u'-' and 0 < i < m - 1 and _letter(a.d[i - 1]) and _letter(a.d[i + 1]):
            continue
        b.put(c)
    for i in range(b.n - 1):
        if b.d[i] == u'ṃ' and (b.d[i + 1] == u'k' or b.d[i + 1] == u'g'):
            b.d[i] = u'ṅ'
    return b.text()


def common(str t, str edicion, bint signs, without_brackets):
    """`pali_norm._common(t, edicion)` with the module switch `SIGNS` passed as `signs` and
    `_without_brackets` passed in (called only when the text has a `[`)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i, m
    cdef _Buf a = _Buf(n), b
    cdef Py_UCS4 c
    cdef bint space
    # niggahīta, then the nasal before a glued velar
    for i in range(n):
        c = PyUnicode_READ_CHAR(t, i)
        if c == u'ṁ':
            c = u'ṃ'
        elif c == u'Ṁ':
            c = u'Ṃ'
        a.put(c)
    for i in range(a.n - 1):
        if a.d[i] == u'ṃ' and (a.d[i + 1] == u'k' or a.d[i + 1] == u'g'):
            a.d[i] = u'ṅ'
    s = a.text()
    if signs:
        s = apostrophes(s)
        m = PyUnicode_GET_LENGTH(s)
        b = _Buf(m)
        for i in range(m):
            c = PyUnicode_READ_CHAR(s, i)
            if c != u'“' and c != u'”':
                b.put(c)
    else:
        m = PyUnicode_GET_LENGTH(s)
        b = _Buf(m)
        for i in range(m):
            c = PyUnicode_READ_CHAR(s, i)
            if c != u'‘' and c != u'’' and c != u'“' and c != u'”':
                b.put(c)
    s = b.text()
    if u'[' in s:
        s = without_brackets(s, edicion)
    # dashes → space; runs of whitespace → one space; strip
    m = PyUnicode_GET_LENGTH(s)
    b = _Buf(m)
    space = False
    for i in range(m):
        c = PyUnicode_READ_CHAR(s, i)
        if c == u'–' or c == u'—' or Py_UNICODE_ISSPACE(c):
            space = True
            continue
        if space and b.n:
            b.put(u' ')
        space = False
        b.put(c)
    return b.text()


def letter_words(str t, Py_ssize_t min_len=1):
    """`[w for w in re.findall(r'[^\\W\\d_]+', t) if len(w) >= min_len]`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef list out = []
    while i < n:
        if not _letter(PyUnicode_READ_CHAR(t, i)):
            i += 1
            continue
        j = i
        while j < n and _letter(PyUnicode_READ_CHAR(t, j)):
            j += 1
        if j - i >= min_len:
            out.append(t[i:j])
        i = j
    return out


def vocabulary_overlap(a, b, Py_ssize_t min_len=4):
    """`pali_norm.vocabulary_overlap`: share of the first's vocabulary (letter runs of at least
    `min_len`) present in the second's; 0.0 if either has none."""
    cdef Ids x = Ids(), y = Ids()
    cdef Py_ssize_t k, both = 0
    for w in letter_words(a or '', min_len):
        x.code(w)
    if not x.many:
        return 0.0
    for w in letter_words(b or '', min_len):
        y.code(w)
    if not y.many:
        return 0.0
    for k in range(x.many):
        both += y.find(x.form(k)) >= 0
    return <double>both / <double>x.many


# ------------------------------------------------------------ batch 4: the editions' own marks
# Each scanner reproduces one pattern of `pali_norm` with `re.sub` semantics: matches are found
# left to right without overlapping, lookarounds look at the ORIGINAL text, unmatched text is
# copied as is. For every pattern here the greedy match is the only one backtracking could
# give (what follows each greedy run can never start with what the run consumes), which is
# what makes a direct scanner exact; the tests compare each against its `re` pattern.

cdef inline bint _dec(str t, Py_ssize_t i, Py_ssize_t n):
    return 0 <= i < n and Py_UNICODE_ISDECIMAL(PyUnicode_READ_CHAR(t, i))


cdef inline bint _let(str t, Py_ssize_t i, Py_ssize_t n):
    return 0 <= i < n and _letter(PyUnicode_READ_CHAR(t, i))


cdef inline bint _wordc(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) or c == u'_'


def pe_split_vri(str t):
    """`_PE_SPLIT_VRI.sub('…pe…', t)`: `…pe\\.(?:\\s*…)?`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef list out = []
    cdef Py_ssize_t last = 0
    while i + 4 <= n:
        if (PyUnicode_READ_CHAR(t, i) == u'…' and PyUnicode_READ_CHAR(t, i + 1) == u'p'
                and PyUnicode_READ_CHAR(t, i + 2) == u'e' and PyUnicode_READ_CHAR(t, i + 3) == u'.'):
            j = i + 4
            while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
                j += 1
            end = j + 1 if j < n and PyUnicode_READ_CHAR(t, j) == u'…' else i + 4
            out.append(t[last:i])
            out.append(u'…pe…')
            last = i = end
        else:
            i += 1
    out.append(t[last:])
    return ''.join(out)


def bjt_pre(str t):
    """`_BRACES.sub('', _BJT_JUMP.sub(' ', _BJT_MARKS.sub('', t)))`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef _Buf b = _Buf(n)
    cdef Py_UCS4 c, d
    while i < n:
        c = PyUnicode_READ_CHAR(t, i)
        if i + 1 < n:
            d = PyUnicode_READ_CHAR(t, i + 1)
            if c == d and (c == u'*' or c == u'#' or c == u'_' or c == u'~'):
                i += 2
                continue
        b.put(u' ' if c == u'↴' else c)
        i += 1
    s = b.text()
    n = PyUnicode_GET_LENGTH(s)
    b = _Buf(n)
    i = 0
    while i < n:
        c = PyUnicode_READ_CHAR(s, i)
        if c == u'{':
            j = i + 1
            while j < n and PyUnicode_READ_CHAR(s, j) != u'}':
                j += 1
            if j < n:
                i = j + 1
                continue
        b.put(c)
        i += 1
    return b.text()


cdef inline bint _az(Py_UCS4 c) noexcept:
    return u'a' <= c <= u'z'


cdef inline bint _ivxl(Py_UCS4 c) noexcept:
    return c == u'i' or c == u'v' or c == u'x' or c == u'l'


cdef Py_ssize_t _ref_se_at(str t, Py_ssize_t i, Py_ssize_t n):
    """End of a `_REF_SE` match starting at i, or -1:
    `\\(pts\\.\\s*[a-z]+(?:\\s*\\([a-z]+\\))?(?:\\s+[ivxl]+)?,\\s*\\d+\\)`."""
    cdef Py_ssize_t j, k, g
    if not (i + 5 <= n and PyUnicode_READ_CHAR(t, i) == u'(' and PyUnicode_READ_CHAR(t, i + 1) == u'p'
            and PyUnicode_READ_CHAR(t, i + 2) == u't' and PyUnicode_READ_CHAR(t, i + 3) == u's'
            and PyUnicode_READ_CHAR(t, i + 4) == u'.'):
        return -1
    j = i + 5
    while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
        j += 1
    k = j
    while k < n and _az(PyUnicode_READ_CHAR(t, k)):
        k += 1
    if k == j:
        return -1
    j = k
    # (?:\s*\([a-z]+\))?
    g = j
    while g < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, g)):
        g += 1
    if g < n and PyUnicode_READ_CHAR(t, g) == u'(':
        k = g + 1
        while k < n and _az(PyUnicode_READ_CHAR(t, k)):
            k += 1
        if k > g + 1 and k < n and PyUnicode_READ_CHAR(t, k) == u')':
            j = k + 1
    # (?:\s+[ivxl]+)?
    g = j
    while g < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, g)):
        g += 1
    if g > j:
        k = g
        while k < n and _ivxl(PyUnicode_READ_CHAR(t, k)):
            k += 1
        if k > g:
            j = k
    if not (j < n and PyUnicode_READ_CHAR(t, j) == u','):
        return -1
    j += 1
    while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
        j += 1
    k = j
    while k < n and Py_UNICODE_ISDECIMAL(PyUnicode_READ_CHAR(t, k)):
        k += 1
    if k == j or not (k < n and PyUnicode_READ_CHAR(t, k) == u')'):
        return -1
    return k + 1


def ref_se(str t):
    """`_REF_SE.sub(' ', t)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, e, last = 0
    cdef list out = []
    while i < n:
        if PyUnicode_READ_CHAR(t, i) == u'(':
            e = _ref_se_at(t, i, n)
            if e >= 0:
                out.append(t[last:i])
                out.append(u' ')
                last = i = e
                continue
        i += 1
    out.append(t[last:])
    return ''.join(out)


def se_call(str t):
    """`_SE_CALL.sub(' ', t)`: `(?:(?<=\\s)|^)(\\d+(?:-\\d+)*)-(?!\\d)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j, k, last = 0, best
    cdef list out = []
    cdef list ends
    while i < n:
        if (i == 0 or Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, i - 1))) and _dec(t, i, n):
            ends = []
            j = i
            while j < n and _dec(t, j, n):
                j += 1
            ends.append(j)
            while j < n and PyUnicode_READ_CHAR(t, j) == u'-' and _dec(t, j + 1, n):
                k = j + 1
                while k < n and _dec(t, k, n):
                    k += 1
                ends.append(k)
                j = k
            best = -1
            for k in reversed(ends):
                if k < n and PyUnicode_READ_CHAR(t, k) == u'-' and not _dec(t, k + 1, n):
                    best = k + 1
                    break
            if best >= 0:
                out.append(t[last:i])
                out.append(u' ')
                last = i = best
                continue
        i += 1
    out.append(t[last:])
    return ''.join(out)


def pts_note_ahead(str t):
    """`_PTS_NOTE_AHEAD.sub('', t)`: `(?<![\\w\\d\\[(])\\d{1,2}(?=[^\\W\\d_])`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0
    cdef _Buf b = _Buf(n)
    cdef Py_UCS4 p
    while i < n:
        if _dec(t, i, n):
            p = PyUnicode_READ_CHAR(t, i - 1) if i else u' '
            if not (i and (_wordc(p) or p == u'[' or p == u'(')):
                if _dec(t, i + 1, n) and _let(t, i + 2, n):
                    i += 2
                    continue
                if _let(t, i + 1, n):
                    i += 1
                    continue
        b.put(PyUnicode_READ_CHAR(t, i))
        i += 1
    return b.text()


cdef inline bint _quote(Py_UCS4 c) noexcept:
    return c in u'’\'‘"”“'


def pts_note(str t):
    """`_PTS_NOTE.sub(r'\\1', t)`: `(?<=[^\\W\\d_])([’'‘"”“]?)\\d+`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef _Buf b = _Buf(n)
    cdef Py_UCS4 c
    while i < n:
        c = PyUnicode_READ_CHAR(t, i)
        if i and _letter(PyUnicode_READ_CHAR(t, i - 1)):
            if _quote(c) and _dec(t, i + 1, n):
                j = i + 1
                while _dec(t, j, n):
                    j += 1
                b.put(c)
                i = j
                continue
            if Py_UNICODE_ISDECIMAL(c):
                j = i
                while _dec(t, j, n):
                    j += 1
                i = j
                continue
        b.put(c)
        i += 1
    return b.text()


def pts_hyphen(str t, lexicon):
    """`_PTS_HYPHEN.sub(_line_break_hyphen, t)` with `SIGNS` on:
    `([^\\W\\d_])-[\\s║]*(?=[^\\W\\d_])`. Inside the line (nothing between hyphen and letter) the
    hyphen stays; at a line's end it is joined unless the PTS lexicon writes that juncture more
    with a hyphen. `lexicon` is `pali_norm._pts_lexicon` (called only when needed)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j, k, last = 0
    cdef list out = []
    cdef object pairs = None, words = None
    while i < n:
        if (_letter(PyUnicode_READ_CHAR(t, i)) and i + 1 < n
                and PyUnicode_READ_CHAR(t, i + 1) == u'-'):
            j = i + 2
            while j < n and (Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j))
                             or PyUnicode_READ_CHAR(t, j) == u'║'):
                j += 1
            if _let(t, j, n):
                out.append(t[last:i + 1])
                if j > i + 2:
                    k = i
                    while k > 0 and _letter(PyUnicode_READ_CHAR(t, k - 1)):
                        k -= 1
                    a = t[k:i + 1].lower()
                    k = j
                    while k < n and _letter(PyUnicode_READ_CHAR(t, k)):
                        k += 1
                    bb = t[j:k].lower()
                    if pairs is None:
                        pairs, words = lexicon()
                    if pairs[(a, bb)] > words[a + bb]:
                        out.append(u'-')
                else:
                    out.append(u'-')
                last = i = j
                continue
        i += 1
    out.append(t[last:])
    return ''.join(out)


def already_marked_split(str t):
    """`_ALREADY_MARKED.split(t)` with its group: `(…\\s*pe\\s*…)` → [text, mark, text, …]."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j, last = 0
    cdef list out = []
    while i < n:
        if PyUnicode_READ_CHAR(t, i) == u'…':
            j = i + 1
            while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
                j += 1
            if (j + 1 < n and PyUnicode_READ_CHAR(t, j) == u'p'
                    and PyUnicode_READ_CHAR(t, j + 1) == u'e'):
                j += 2
                while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
                    j += 1
                if j < n and PyUnicode_READ_CHAR(t, j) == u'…':
                    out.append(t[last:i])
                    out.append(t[i:j + 1])
                    last = i = j + 1
                    continue
        i += 1
    out.append(t[last:])
    return out


def mark(str t, str edicion, libro, marks_of):
    """`pali_norm._mark`: each abbreviation mark in the target notation, leaving what is
    already `…pe…` untouched. `marks_of` is `peyyala.marks`."""
    cdef list parts = already_marked_split(t), chunks
    cdef Py_ssize_t k, desde
    if len(parts) > 1:
        return ''.join(u'…pe…' if k % 2 else mark(p, edicion, libro, marks_of)
                       for k, p in enumerate(parts))
    ms = marks_of(t, edicion, libro)
    if not ms:
        return t
    chunks, desde = [], 0
    for m in ms:
        chunks.append(t[desde:m.start])
        chunks.append(u'…pe…')
        desde = m.fin
    chunks.append(t[desde:])
    return ''.join(chunks)


# ------------------------------------------------------------ the editor's square brackets
from foureditions.accelerators.forms_fast import _fold

_INSTRUCTION_WORDS = ('kātabb', 'vitthāret', 'vitthārit', 'peyyāl', 'niṭṭhit', 'uddān', 'daṭṭhabb')
_REFERENCE_WORDS = ('text', 'as', 'in', 'the', 'see', 'same', 'similar', 'suttas', 'sutta', 'of',
                    'repeated', 'preceding', 'ante', 'follow', 'nikāya')
_UPPER = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZĀĪŪṂṆÑṬḌḶṄ')
_CI = {}


cdef tuple _ci(str w):
    t = _CI.get(w)
    if t is None:
        t = _CI[w] = tuple(_fold(c) for c in w)
    return t


cdef bint _ci_at(str s, Py_ssize_t j, Py_ssize_t n, str w):
    cdef tuple f = _ci(w)
    cdef Py_ssize_t k, m = len(f)
    if j + m > n:
        return False
    for k in range(m):
        if s[j + k] not in f[k]:
            return False
    return True


cdef inline bint _wb(str s, Py_ssize_t i, Py_ssize_t n):
    """\\w at i (False outside the text)."""
    return 0 <= i < n and _wordc(PyUnicode_READ_CHAR(s, i))


cdef bint _instruction(str c):
    """`_INSTRUCTION.search(c)` (re.I)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(c), j
    for j in range(n):
        for w in _INSTRUCTION_WORDS:
            if _ci_at(c, j, n, w):
                return True
    return False


cdef bint _bjt_subtitle(str c):
    """`_BJT_SUBTITLE.fullmatch(c)`: `\\s*\\d+\\.\\s*\\S+\\s*`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(c), j = 0, k
    while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(c, j)):
        j += 1
    k = j
    while k < n and Py_UNICODE_ISDECIMAL(PyUnicode_READ_CHAR(c, k)):
        k += 1
    if k == j or not (k < n and PyUnicode_READ_CHAR(c, k) == u'.'):
        return False
    j = k + 1
    while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(c, j)):
        j += 1
    k = j
    while k < n and not Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(c, k)):
        k += 1
    if k == j:
        return False
    while k < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(c, k)):
        k += 1
    return k == n


cdef bint _pts_reference(str c):
    """`_PTS_REFERENCE.search(c)` (re.I): `§`, `\\b[ivxl]{1,7}\\.` or one of the editor's English
    words between word boundaries (`exac\\w*` included)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(c), j, k
    cdef tuple iv = (_fold('i') | _fold('v') | _fold('x') | _fold('l'),)
    for j in range(n):
        if PyUnicode_READ_CHAR(c, j) == u'§':
            return True
        if _wb(c, j - 1, n):
            continue                    # every alternative below starts at a word boundary
        k = j
        while k < n and c[k] in iv[0]:
            k += 1
        if 0 < k - j <= 7 and k < n and PyUnicode_READ_CHAR(c, k) == u'.':
            return True
        for w in _REFERENCE_WORDS:
            if _ci_at(c, j, n, w) and not _wb(c, j + len(w), n):
                return True
        if _ci_at(c, j, n, 'exac'):
            return True
    return False


cdef bint _uppercase_run(str c):
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(c), j, run = 0
    for j in range(n):
        if c[j] in _UPPER:
            run += 1
            if run >= 4:
                return True
        else:
            run = 0
    return False


def is_added(str c, str edicion):
    """`pali_norm._is_added`."""
    if _instruction(c):
        return True
    if edicion == 'bjt':
        return (c.rstrip().endswith(':') and len(c.split()) <= 2) or _bjt_subtitle(c)
    if edicion == 'pts':
        return _pts_reference(c) or _uppercase_run(c)
    return False


def without_brackets(str t, str edicion):
    """`pali_norm._without_brackets`: `\\[([^\\[\\]]{0,1200})\\]`, each bracket out with what it
    carries (keeping its abbreviation marks) when it holds no letter outside them or is the
    editor's addition; otherwise only the signs go."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, q, last = 0
    cdef list out = [], parts
    while i < n:
        if PyUnicode_READ_CHAR(t, i) == u'[':
            q = i + 1
            while q < n and PyUnicode_READ_CHAR(t, q) != u'[' and PyUnicode_READ_CHAR(t, q) != u']':
                q += 1
            if q < n and PyUnicode_READ_CHAR(t, q) == u']' and q - i - 1 <= 1200:
                c = t[i + 1:q]
                parts = already_marked_split(c)
                marks = parts[1::2]
                rest = ''.join(parts[0::2])
                out.append(t[last:i])
                if not letter_words(rest, 1) or is_added(c, edicion):
                    out.append(' ' + ' '.join(marks) + ' ')
                else:
                    out.append(c)
                last = i = q + 1
                continue
        i += 1
    out.append(t[last:])
    return ''.join(out)


# ------------------------------------------------------------ the PTS with SIGNS off
cdef inline bint _cls_mid(Py_UCS4 c) noexcept:
    # (?:[\s,.;:!?*()\[\]\"“”‘\-]|\d)
    return Py_UNICODE_ISSPACE(c) or Py_UNICODE_ISDECIMAL(c) or c in u',.;:!?*()[]"“”‘-'


cdef bint _iti0(str t, Py_ssize_t i, Py_ssize_t n):
    return _iti_at(t, i, n)


cdef bint _ti0(str t, Py_ssize_t i, Py_ssize_t n):
    """`n?ti(?![^\\W\\d_])` (re.I) at i."""
    if i < n and _ci_n(PyUnicode_READ_CHAR(t, i)):
        if (i + 3 <= n and _ci_t(PyUnicode_READ_CHAR(t, i + 1)) and _ci_i(PyUnicode_READ_CHAR(t, i + 2))
                and _not_letter_at(t, i + 3, n)):
            return True
    return (i + 2 <= n and _ci_t(PyUnicode_READ_CHAR(t, i)) and _ci_i(PyUnicode_READ_CHAR(t, i + 1))
            and _not_letter_at(t, i + 2, n))


cdef inline bint _all(str s, int what):
    """what: 0 all whitespace, 1 all whitespace or digits, 2 all digits (empty → True)."""
    cdef Py_UCS4 c
    for c in s:
        if what == 0 and not Py_UNICODE_ISSPACE(c):
            return False
        if what == 1 and not (Py_UNICODE_ISSPACE(c) or Py_UNICODE_ISDECIMAL(c)):
            return False
        if what == 2 and not Py_UNICODE_ISDECIMAL(c):
            return False
    return True


def pts_apostrophe(str t):
    """`pali_norm._pts_apostrophe` (the PTS's elision joined by its site, `SIGNS` off), then
    `_APOSTROPHE_BEFORE_DIGIT.sub(r'\\1', ·)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), p = 0, a, k, m0, d, last = 0
    cdef list out = []
    cdef Py_UCS4 letter, ap, sig
    cdef bint ok, blank
    while p < n:
        letter = PyUnicode_READ_CHAR(t, p)
        if not _letter(letter):
            p += 1
            continue
        a = p + 1
        while a < n and a - p - 1 < 4 and Py_UNICODE_ISDECIMAL(PyUnicode_READ_CHAR(t, a)):
            a += 1
        if a - p - 1 > 3 or not (a < n and PyUnicode_READ_CHAR(t, a) in u"'’"):
            p += 1
            continue
        ap = PyUnicode_READ_CHAR(t, a)
        m0 = a + 1
        while m0 < n and m0 - a - 1 < 3 and Py_UNICODE_ISDECIMAL(PyUnicode_READ_CHAR(t, m0)):
            m0 += 1
        k = m0
        ok = False
        while k < n:
            if _letter(PyUnicode_READ_CHAR(t, k)):
                ok = True
                break
            if not _cls_mid(PyUnicode_READ_CHAR(t, k)):
                break
            k += 1
        if not ok:
            p += 1
            continue
        figures = t[p + 1:a]
        middle = t[m0:k]
        sig = PyUnicode_READ_CHAR(t, k)
        whole = t[p:k]
        blank = any(Py_UNICODE_ISSPACE(c) for c in middle)
        if (letter == u'ṃ' or letter == u'ṁ') and ap == u"'" and blank and _all(middle, 0):
            r = t[p] + figures + ' '
        elif _vowel(letter) or letter == u'ṃ' or letter == u'ṁ':
            if ap != u"'" or _iti0(t, k, n):
                r = whole
            elif _ti0(t, k, n) and _all(middle, 1):
                r = t[p]
            elif _all(middle, 2):
                r = t[p]
            else:
                r = whole
        elif ap == u"'" and _ti0(t, k, n) and _all(middle, 1):
            r = t[p]
        elif not _vowel(sig):
            r = whole
        elif (letter == u'm' or letter == u'n' or letter == u'ñ' or letter == u'ṅ') and _iti0(t, k, n):
            r = whole
        elif u'{' in middle or u'}' in middle:
            r = whole
        elif ap == u'’' and middle and not any(Py_UNICODE_ISSPACE(c) or c == u'-' for c in middle):
            r = whole
        else:
            r = t[p]
        out.append(t[last:p])
        out.append(r)
        last = p = k
    out.append(t[last:])
    return apostrophe_before_digit(''.join(out))


def apostrophe_before_digit(str t):
    """`_APOSTROPHE_BEFORE_DIGIT.sub(r'\\1', t)`: `([^\\W\\d_]\\d{0,3})'(?=\\d)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), p = 0, d
    cdef _Buf b = _Buf(n)
    while p < n:
        if _letter(PyUnicode_READ_CHAR(t, p)):
            d = p + 1
            while d < n and Py_UNICODE_ISDECIMAL(PyUnicode_READ_CHAR(t, d)):
                d += 1
            if d - p - 1 <= 3 and d < n and PyUnicode_READ_CHAR(t, d) == u"'" and _dec(t, d + 1, n):
                while p < d:
                    b.put(PyUnicode_READ_CHAR(t, p))
                    p += 1
                p = d + 1
                continue
        b.put(PyUnicode_READ_CHAR(t, p))
        p += 1
    return b.text()


def note_after_apostrophe(str t):
    """`_NOTE_AFTER_APOSTROPHE.sub(r'\\1\\2', t)`: `(\\w)'\\d{1,3}\\s*([^\\W\\d_])`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), p = 0, d, j
    cdef _Buf b = _Buf(n)
    while p < n:
        if _wordc(PyUnicode_READ_CHAR(t, p)) and p + 1 < n and PyUnicode_READ_CHAR(t, p + 1) == u"'":
            d = p + 2
            while d < n and Py_UNICODE_ISDECIMAL(PyUnicode_READ_CHAR(t, d)):
                d += 1
            if 1 <= d - p - 2 <= 3:
                j = d
                while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
                    j += 1
                if _let(t, j, n):
                    b.put(PyUnicode_READ_CHAR(t, p))
                    b.put(PyUnicode_READ_CHAR(t, j))
                    p = j + 1
                    continue
        b.put(PyUnicode_READ_CHAR(t, p))
        p += 1
    return b.text()


def citation_after_niggahita(str t):
    """`_CITATION_AFTER_NIGGAHITA.sub(r'\\1 ', t)`: `([ṃṁ])'\\s+`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), p = 0, j
    cdef _Buf b = _Buf(n + 1)
    cdef Py_UCS4 c
    while p < n:
        c = PyUnicode_READ_CHAR(t, p)
        if (c == u'ṃ' or c == u'ṁ') and p + 2 < n and PyUnicode_READ_CHAR(t, p + 1) == u"'" \
                and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, p + 2)):
            j = p + 2
            while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
                j += 1
            b.put(c)
            b.put(u' ')
            p = j
            continue
        b.put(c)
        p += 1
    return b.text()


def elision(str t):
    """`_ELISION.sub(r'\\1\\2', t)`: `(\\w)'\\s*(\\w)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), p = 0, j
    cdef _Buf b = _Buf(n)
    while p < n:
        if _wordc(PyUnicode_READ_CHAR(t, p)) and p + 1 < n and PyUnicode_READ_CHAR(t, p + 1) == u"'":
            j = p + 2
            while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
                j += 1
            if _wb(t, j, n):
                b.put(PyUnicode_READ_CHAR(t, p))
                b.put(PyUnicode_READ_CHAR(t, j))
                p = j + 1
                continue
        b.put(PyUnicode_READ_CHAR(t, p))
        p += 1
    return b.text()


def pts_hyphen_join(str t):
    """`_PTS_HYPHEN.sub(r'\\1', t)` (`SIGNS` off: splitting and compound hyphens rejoined)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef _Buf b = _Buf(n)
    while i < n:
        if _letter(PyUnicode_READ_CHAR(t, i)) and i + 1 < n and PyUnicode_READ_CHAR(t, i + 1) == u'-':
            j = i + 2
            while j < n and (Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j))
                             or PyUnicode_READ_CHAR(t, j) == u'║'):
                j += 1
            if _let(t, j, n):
                b.put(PyUnicode_READ_CHAR(t, i))
                i = j
                continue
        b.put(PyUnicode_READ_CHAR(t, i))
        i += 1
    return b.text()


# ------------------------------------------------------------ readings and documents
def lectura(text, str source, libro, normalize):
    """`pali_norm.lectura`: '' only for an empty reading; a reading that normalises to nothing
    raises (an empty reading would assert the witness does not carry it)."""
    if not (text or '').strip():
        return ''
    t = normalize(text, source, libro=libro)
    if not t.strip():
        raise ValueError(
            f'la lectura {text!r} de {source!r} se queda vacía al normalizar: '
            f'imprimirla así diría que el testigo no la trae, que es lo '
            f'contrario de lo que la nota declara')
    return t


def overlap_long(a, b):
    """`Document.overlap`'s measure: words longer than three letters."""
    cdef set x = set(letter_words(a or '', 4)), y
    if not x:
        return 0.0
    y = set(letter_words(b or '', 4))
    if not y:
        return 0.0
    return <double>len(x & y) / <double>len(x)


# ------------------------------------------------------------ the PTS lexicon, one page
def pts_hyphen_nul(str t):
    """`_PTS_HYPHEN.sub('\\x00', t)`: letter, hyphen and what follows it, one NUL."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef _Buf b = _Buf(n)
    while i < n:
        if _letter(PyUnicode_READ_CHAR(t, i)) and i + 1 < n and PyUnicode_READ_CHAR(t, i + 1) == u'-':
            j = i + 2
            while j < n and (Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j))
                             or PyUnicode_READ_CHAR(t, j) == u'║'):
                j += 1
            if _let(t, j, n):
                b.put(u'\x00')
                i = j
                continue
        b.put(PyUnicode_READ_CHAR(t, i))
        i += 1
    return b.text()


def lexicon_page(str text, pairs, words):
    """One page of `pali_norm._compute_pts_lexicon` (braces already removed): the words
    `[^\\W\\d_][^\\s]*` without a NUL; their letter runs, lowered, counted in `words`, and the
    consecutive pairs of those written with a hyphen in `pairs` — in the order `Counter.update`
    counts them."""
    cdef str t = pts_hyphen_nul(text), w
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j, k
    cdef list chunks
    cdef Py_ssize_t c
    while i < n:
        if not _letter(PyUnicode_READ_CHAR(t, i)):
            i += 1
            continue
        j = i
        while j < n and not Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
            j += 1
        w = t[i:j]
        i = j
        if u'\x00' in w:
            continue
        chunks = [x.lower() for x in letter_words(w, 1)]
        if u'-' in w:
            for c in range(len(chunks) - 1):
                key = (chunks[c], chunks[c + 1])
                pairs[key] = pairs.get(key, 0) + 1
        for x in chunks:
            words[x] = words.get(x, 0) + 1
