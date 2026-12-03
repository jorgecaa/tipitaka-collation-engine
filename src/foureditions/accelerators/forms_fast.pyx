# cython: language_level=3, boundscheck=False, wraparound=False
"""The abbreviation forms of `peyyala` as automata (`PLAN-cython-colacion.md`, phase 3).

Each form of `peyyala._FORMS` / `_BOOK_FORMS` / `COUNT_FORM` has a spec (`peyyala._SPEC`) and a
matcher here that, at a position, gives the ends a match can have **in the order `re`'s
backtracking would try them**: `spans` takes the first (what `finditer` gives), `fullmatch` asks
whether the slice's length is among them (lookarounds then see the slice's edges, as
`re.fullmatch` on a slice does). Character classes are `re`'s in Unicode mode (`\\w` alnum or
`_`, `\\s`, `\\d` decimal). Case-insensitive pieces (the count, `(?i:…)`) use, for each letter, the
set of characters `re` itself accepts for it under IGNORECASE, computed once from `re` over every
code point — so they agree by construction.

Specs: ('ellipsis_pe',) ('ellipsis',) ('paren_ellipsis',) ('decl',) ('dotpe', words)
('dots',) ('word', words, no_hyphen_after) ('compound',) ('etc',) ('dashdash', words)
('bjt_hyphen',) ('count',)."""
import re as _re
import sys as _sys

from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH

cdef extern from "Python.h":
    bint Py_UNICODE_ISALNUM(Py_UCS4 ch)
    bint Py_UNICODE_ISDECIMAL(Py_UCS4 ch)
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)


cdef inline bint _W(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) or c == u'_'


cdef inline bint _L(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) and not Py_UNICODE_ISDECIMAL(c) and c != u'_'


cdef inline Py_ssize_t _ws(str s, Py_ssize_t j, Py_ssize_t n):
    while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(s, j)):
        j += 1
    return j


cdef inline Py_ssize_t _tabs(str s, Py_ssize_t j, Py_ssize_t n):
    cdef Py_UCS4 c
    while j < n:
        c = PyUnicode_READ_CHAR(s, j)
        if c != u' ' and c != u'\t':
            break
        j += 1
    return j


cdef inline bint _lit(str s, Py_ssize_t j, Py_ssize_t n, str w):
    cdef Py_ssize_t k, m = PyUnicode_GET_LENGTH(w)
    if j + m > n:
        return False
    for k in range(m):
        if PyUnicode_READ_CHAR(s, j + k) != PyUnicode_READ_CHAR(w, k):
            return False
    return True


# ------------------------------------------------ case-insensitive sets, from re itself
_ALL = None
_FOLD = {}


def _fold(str ch):
    """frozenset of the characters `re` matches for `ch` under IGNORECASE."""
    global _ALL
    f = _FOLD.get(ch)
    if f is None:
        if _ALL is None:
            _ALL = ''.join(chr(i) for i in range(_sys.maxunicode + 1)
                           if not 0xD800 <= i <= 0xDFFF)
        f = _FOLD[ch] = frozenset(_re.findall('(?i:' + _re.escape(ch) + ')', _ALL))
    return f


cdef bint _ci_lit(str s, Py_ssize_t j, Py_ssize_t n, tuple folds):
    """s[j:] starts with the case-insensitive word whose per-letter sets are `folds`."""
    cdef Py_ssize_t k, m = len(folds)
    if j + m > n:
        return False
    for k in range(m):
        if s[j + k] not in folds[k]:
            return False
    return True


# the count's numerals, in `_CountForm._NUM`'s order; `eka[ṃṁ]` as two literal variants
_NUMS = ('ekaṃ|ekaṁ', 'dve', 'tīṇi', 'cattāri', 'pañca', 'cha', 'satta', 'aṭṭha', 'nava', 'dasa',
         'ekādasa', 'dvādasa', 'terasa', 'cuddasa', 'pannarasa', 'soḷasa')
_NUM_FOLDS = None
_NOUN_FOLDS = None


cdef tuple _num_folds():
    global _NUM_FOLDS, _NOUN_FOLDS
    if _NUM_FOLDS is None:
        out = []
        for alt in _NUMS:
            variants = alt.split('|')
            if len(variants) == 2:                  # eka[ṃṁ]: last letter is the class
                a, b = variants[0], variants[1]
                out.append(tuple(_fold(c) for c in a[:len(a) - 1])
                           + (_fold(a[len(a) - 1]) | _fold(b[len(b) - 1]),))
            else:
                out.append(tuple(_fold(c) for c in alt))
        _NUM_FOLDS = tuple(out)
        _NOUN_FOLDS = (tuple(_fold(c) for c in 'mahābhū'), tuple(_fold(c) for c in 'khandh'))
    return _NUM_FOLDS


cdef Py_ssize_t _num_at(str s, Py_ssize_t j, Py_ssize_t n):
    """End of the numeral the alternation would match at j (first alternative that matches), or
    -1. `(?i:NUM)` alone; the caller adds the lookaheads."""
    cdef tuple f
    for f in _num_folds():
        if _ci_lit(s, j, n, f):
            return j + len(f)
    return -1


# ------------------------------------------------ matchers: ends at p, in backtracking order
cdef list _ends(tuple spec, str s, Py_ssize_t p, Py_ssize_t n):
    cdef str kind = spec[0]
    cdef Py_ssize_t j, q, r, e, x, m
    cdef Py_UCS4 c, prev
    cdef list out
    c = PyUnicode_READ_CHAR(s, p)
    prev = PyUnicode_READ_CHAR(s, p - 1) if p else 0
    if kind == 'ellipsis':
        return [p + 1] if c == u'…' else []
    if kind == 'ellipsis_pe':
        if c != u'…':
            return []
        j = _ws(s, p + 1, n)
        if not _lit(s, j, n, 'pe'):
            return []
        j = _ws(s, j + 2, n)
        return [j + 1] if j < n and PyUnicode_READ_CHAR(s, j) == u'…' else []
    if kind == 'paren_ellipsis':
        if c != u'(':
            return []
        j = _ws(s, p + 1, n)
        if not (j < n and PyUnicode_READ_CHAR(s, j) == u'…'):
            return []
        j = _ws(s, j + 1, n)
        return [j + 1] if j < n and PyUnicode_READ_CHAR(s, j) == u')' else []
    if kind == 'decl':
        # \([^()]{0,120}?(?:peyyāl|vitthār|gaṇitabb)[^()]{0,120}?\)
        if c != u'(':
            return []
        q = p + 1
        while q < n and PyUnicode_READ_CHAR(s, q) != u'(' and PyUnicode_READ_CHAR(s, q) != u')':
            q += 1
        if q >= n or PyUnicode_READ_CHAR(s, q) != u')':
            return []
        for x in range(p + 1, min(p + 1 + 120, q) + 1):
            for w in ('peyyāl', 'vitthār', 'gaṇitabb'):
                m = len(w)
                if x + m <= q and _lit(s, x, n, w) and q - (x + m) <= 120:
                    return [q + 1]
        return []
    if kind == 'dotpe':
        if c != u'.' or (p and _W(prev)):
            return []
        j = _ws(s, p + 1, n)
        for w in spec[1]:
            if _lit(s, j, n, w):
                j = _ws(s, j + 2, n)
                if j < n and PyUnicode_READ_CHAR(s, j) == u'.' and \
                        not (j + 1 < n and _W(PyUnicode_READ_CHAR(s, j + 1))):
                    return [j + 1]
                return []
        return []
    if kind == 'dots':
        if c != u'.':
            return []
        j = _ws(s, p + 1, n)
        if not (j < n and PyUnicode_READ_CHAR(s, j) == u'.'):
            return []
        out = [j + 1]
        while True:
            r = _ws(s, out[len(out) - 1], n)
            if r < n and PyUnicode_READ_CHAR(s, r) == u'.':
                out.append(r + 1)
            else:
                break
        out.reverse()
        return out
    if kind == 'word':
        if p and _W(prev):
            return []
        for w in spec[1]:
            if _lit(s, p, n, w):
                if p + 2 < n:
                    c = PyUnicode_READ_CHAR(s, p + 2)
                    if _W(c) or (spec[2] and c == u'-'):
                        return []
                return [p + 2]
        return []
    if kind == 'compound':
        # (?<![\w-])(?:la|pa|pe)\s*-\s*(?:pe|la|pa)(?![\w-])
        if p and (_W(prev) or prev == u'-'):
            return []
        if not (_lit(s, p, n, 'la') or _lit(s, p, n, 'pa') or _lit(s, p, n, 'pe')):
            return []
        j = _ws(s, p + 2, n)
        if not (j < n and PyUnicode_READ_CHAR(s, j) == u'-'):
            return []
        j = _ws(s, j + 1, n)
        if not (_lit(s, j, n, 'pe') or _lit(s, j, n, 'la') or _lit(s, j, n, 'pa')):
            return []
        if j + 2 < n:
            c = PyUnicode_READ_CHAR(s, j + 2)
            if _W(c) or c == u'-':
                return []
        return [j + 2]
    if kind == 'etc':
        # (?<![\w-])(?:\w+-\s*)?etc\b\.?
        if p and (_W(prev) or prev == u'-'):
            return []
        out = []
        q = p
        while q < n and _W(PyUnicode_READ_CHAR(s, q)):
            q += 1
        if q > p and q < n and PyUnicode_READ_CHAR(s, q) == u'-':
            r = _ws(s, q + 1, n)
            if _lit(s, r, n, 'etc') and not (r + 3 < n and _W(PyUnicode_READ_CHAR(s, r + 3))):
                if r + 3 < n and PyUnicode_READ_CHAR(s, r + 3) == u'.':
                    out.append(r + 4)
                out.append(r + 3)
        if _lit(s, p, n, 'etc') and not (p + 3 < n and _W(PyUnicode_READ_CHAR(s, p + 3))):
            if p + 3 < n and PyUnicode_READ_CHAR(s, p + 3) == u'.':
                out.append(p + 4)
            out.append(p + 3)
        return out
    if kind == 'dashdash':
        # (?<!-)--[ \t]*(?:words)[ \t]*--(?!-)
        if (p and prev == u'-') or not _lit(s, p, n, '--'):
            return []
        j = _tabs(s, p + 2, n)
        for w in spec[1]:
            if _lit(s, j, n, w):
                e = _tabs(s, j + len(w), n)
                if _lit(s, e, n, '--') and not (e + 2 < n and PyUnicode_READ_CHAR(s, e + 2) == u'-'):
                    return [e + 2]
                return []
        return []
    if kind == 'bjt_hyphen':
        if c == u'-' and p and _L(prev) and p + 1 < n and PyUnicode_READ_CHAR(s, p + 1) == u'.':
            return [p + 1]
        return []
    raise ValueError(f'forma desconocida: {spec!r}')


cdef tuple _count_at(str s, Py_ssize_t p, Py_ssize_t n):
    """`_CountForm._RX` at p: (start of the numeral, its end) or None.
    uppajj\\w*[ \\t]+\\w*paccayā[ \\t]*[:.,;–-]?[ \\t]*(?P<n>(?i:NUM))(?![^\\W\\d_])
    (?![ \\t]+(?i:mahābhū|khandh))"""
    cdef Py_ssize_t q, r, u, x, y, w, e, k
    if not _lit(s, p, n, 'uppajj'):
        return None
    q = p + 6
    while q < n and _W(PyUnicode_READ_CHAR(s, q)):
        q += 1
    r = _tabs(s, q, n)
    if r == q:
        return None
    u = r
    while u < n and _W(PyUnicode_READ_CHAR(s, u)):
        u += 1
    # \w*paccayā: the latest occurrence first (greedy \w*)
    x = u
    while x - 7 >= r:
        if _lit(s, x - 7, n, 'paccayā'):
            y = _tabs(s, x, n)
            if y < n and PyUnicode_READ_CHAR(s, y) in u':.,;–-':
                y += 1
            w = _tabs(s, y, n)
            e = _num_at(s, w, n)
            if e >= 0 and not (e < n and _L(PyUnicode_READ_CHAR(s, e))):
                k = _tabs(s, e, n)
                _num_folds()
                if not (k > e and (_ci_lit(s, k, n, _NOUN_FOLDS[0]) or _ci_lit(s, k, n, _NOUN_FOLDS[1]))):
                    return (w, e)
        x -= 1
    return None


def spans(tuple spec, str s):
    """What `finditer` gives for the form: list of (start, end)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(s), p = 0
    cdef list out = [], ends
    cdef tuple t
    if spec[0] == 'count':
        while p < n:
            t = _count_at(s, p, n)
            if t is not None:
                out.append(t)
                p = t[1]
            else:
                p += 1
        return out
    while p < n:
        ends = _ends(spec, s, p, n)
        if ends:
            out.append((p, ends[0]))
            p = ends[0]
        else:
            p += 1
    return out


def fullmatch(tuple spec, str s):
    """`rx.fullmatch(s)` for the form (the count: its numeral alone, `_CountForm._ONE`)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(s)
    if spec[0] == 'count':
        return n > 0 and _num_at(s, 0, n) == n
    if n == 0:
        return False
    return n in _ends(spec, s, 0, n)
