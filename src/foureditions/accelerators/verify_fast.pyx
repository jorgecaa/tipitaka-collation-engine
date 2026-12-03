# cython: language_level=3, boundscheck=False, wraparound=False
"""The verification's letter string in C (`PLAN-cython-colacion.md`, phase 8).

`letters(text)` is `verify._letters`:

    _nasal(re.sub(r'[\\W\\d_]+', '', re.sub(r'…\\s*pe\\s*…|…', ' ', text).lower()))

done as three scans of the string with the same character classes as `re`: `\\s` is
`str.isspace`, a letter (`[^\\W\\d_]`) is `str.isalnum` and not `str.isdecimal`, and the nasal
before a consonant becomes `ṃ` with the lookahead read on the unreplaced string, as `re.sub`
reads it. `lower()` is Python's own, on the whole string, so that a letter whose lowercase is
longer behaves as in the original.
"""
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH

cdef Py_UCS4 ELLIPSIS = 0x2026


cdef inline bint _nasal_char(Py_UCS4 c):
    return (c == u'ṃ' or c == u'ṁ' or c == u'm' or c == u'n' or c == u'ñ' or c == u'ṅ'
            or c == u'ṇ')


cdef inline bint _consonant(Py_UCS4 c):
    return (c == u'k' or c == u'g' or c == u'c' or c == u'j' or c == u'ṭ' or c == u'ḍ'
            or c == u't' or c == u'd' or c == u'p' or c == u'b' or c == u'm' or c == u'n'
            or c == u'ñ' or c == u'ṅ' or c == u'ṇ' or c == u'y' or c == u'r' or c == u'l'
            or c == u'ḷ' or c == u'v' or c == u's' or c == u'h')


cdef extern from "Python.h":
    object PyUnicode_FromKindAndData(int kind, const void *buffer, Py_ssize_t size)
    int PyUnicode_4BYTE_KIND
    int PyUnicode_KIND(object)
    void *PyUnicode_DATA(object)
    Py_UCS4 PyUnicode_READ(int kind, void *data, Py_ssize_t index)


cdef inline Py_UCS4 _lower_letter(Py_UCS4 c):
    """The lowercase of `c` if it is a letter of `[^\\W\\d_]` after lowering, else 0.
    ASCII by arithmetic; the rest by Python's own tables."""
    if <unsigned int>c < 128:
        if 65 <= <unsigned int>c <= 90:
            return <Py_UCS4>(<unsigned int>c + 32)
        if 97 <= <unsigned int>c <= 122:
            return c
        return 0
    c = c.lower()
    if c.isalnum() and not c.isdecimal():
        return c
    return 0

from libc.stdlib cimport malloc, free


def letters(str text):
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(text), i, j, k, m = 0, end
    cdef Py_UCS4 c
    cdef bint special = False
    cdef Py_UCS4 *buf
    cdef int kind = PyUnicode_KIND(text)
    cdef void *data = PyUnicode_DATA(text)
    for i in range(n):
        c = PyUnicode_READ(kind, data, i)
        if c == 0x0130 or c == 0x03A3:
            special = True
            break
    if special:
        # the two letters whose full lowercase is not the simple one: Python's `lower()`
        return _letters_special(text)
    buf = <Py_UCS4 *>malloc((n + 1) * sizeof(Py_UCS4))
    if buf == NULL:
        raise MemoryError('no hay memoria para las letras')
    try:
        i = 0
        while i < n:
            c = PyUnicode_READ(kind, data, i)
            if c == ELLIPSIS:
                # `…\s*pe\s*…` or `…`: a space, which the letter filter then drops
                end = i + 1
                j = i + 1
                while j < n and (<Py_UCS4>PyUnicode_READ(kind, data, j)).isspace():
                    j += 1
                if (j + 1 < n and PyUnicode_READ(kind, data, j) == u'p'
                        and PyUnicode_READ(kind, data, j + 1) == u'e'):
                    k = j + 2
                    while k < n and (<Py_UCS4>PyUnicode_READ(kind, data, k)).isspace():
                        k += 1
                    if k < n and PyUnicode_READ(kind, data, k) == ELLIPSIS:
                        end = k + 1
                i = end
                continue
            c = _lower_letter(c)
            if c:
                buf[m] = c
                m += 1
            i += 1
        for i in range(m - 1):        # in place: the lookahead reads the next, unreplaced
            if _nasal_char(buf[i]) and _consonant(buf[i + 1]):
                buf[i] = u'ṃ'
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, buf, m)
    finally:
        free(buf)


cdef str _letters_special(str text):
    cdef Py_ssize_t n, i, j, k, start = 0, end
    cdef Py_UCS4 c
    cdef list parts = []
    n = PyUnicode_GET_LENGTH(text)
    i = 0
    while i < n:
        if PyUnicode_READ_CHAR(text, i) != ELLIPSIS:
            i += 1
            continue
        end = i + 1
        j = i + 1
        while j < n and (<Py_UCS4>PyUnicode_READ_CHAR(text, j)).isspace():
            j += 1
        if (j + 1 < n and PyUnicode_READ_CHAR(text, j) == u'p'
                and PyUnicode_READ_CHAR(text, j + 1) == u'e'):
            k = j + 2
            while k < n and (<Py_UCS4>PyUnicode_READ_CHAR(text, k)).isspace():
                k += 1
            if k < n and PyUnicode_READ_CHAR(text, k) == ELLIPSIS:
                end = k + 1
        parts.append(text[start:i])
        parts.append(' ')
        start = end
        i = end
    parts.append(text[start:])
    text = ''.join(parts).lower()
    cdef list kept = [ch for ch in text if ch.isalnum() and not ch.isdecimal()]
    n = len(kept)
    for i in range(n - 1):
        if _nasal_char(kept[i]) and _consonant(kept[i + 1]):
            kept[i] = u'ṃ'
    return ''.join(kept)
