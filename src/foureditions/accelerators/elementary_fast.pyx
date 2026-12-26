# cython: language_level=3, boundscheck=False, wraparound=False
"""elementary_fast -- wrapper of the NASM routines of `elementary.asm`.

`remove(t, c)` is `t.replace(c, '')` for a one-character `c`: it reads the text in the
width in which CPython stores it (1, 2 or 4 bytes) and lets
`PyUnicode_FromKindAndData` choose the width of the result, which may be smaller if the
removed character was the only wide one.
"""
from cpython.unicode cimport PyUnicode_KIND, PyUnicode_DATA, PyUnicode_GET_LENGTH
from libc.stdlib cimport malloc, free

cdef extern from "Python.h":
    object PyUnicode_FromKindAndData(int kind, const void *buffer, Py_ssize_t size)

cdef extern:
    Py_ssize_t remove_u8(void *dst, const void *src, Py_ssize_t n, Py_ssize_t c) nogil
    Py_ssize_t remove_u16(void *dst, const void *src, Py_ssize_t n, Py_ssize_t c) nogil
    Py_ssize_t remove_u32(void *dst, const void *src, Py_ssize_t n, Py_ssize_t c) nogil


def remove(str t, Py_ssize_t c):
    """`t` without any occurrence of the character with code `c`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), m
    cdef int k = PyUnicode_KIND(t)
    cdef void *buf = malloc(n * k + 4)
    if buf == NULL:
        raise MemoryError()
    try:
        if k == 1:
            m = remove_u8(buf, PyUnicode_DATA(t), n, c)
        elif k == 2:
            m = remove_u16(buf, PyUnicode_DATA(t), n, c)
        else:
            m = remove_u32(buf, PyUnicode_DATA(t), n, c)
        if m == n:
            return t                     # nothing to remove: the same object, like replace
        return PyUnicode_FromKindAndData(k, buf, m)
    finally:
        free(buf)


cdef extern from "Python.h":
    Py_UCS4 PyUnicode_READ(int kind, void *data, Py_ssize_t index)
    int PyUnicode_4BYTE_KIND


cdef inline bint _is_letter(Py_UCS4 c) noexcept:
    """`[^\\W\\d_]` of `re`: ASCII by arithmetic, the rest by Python's tables."""
    if <unsigned int>c < 128:
        return (97 <= <unsigned int>c <= 122) or (65 <= <unsigned int>c <= 90)
    return c.isalnum() and not c.isdecimal()


def only_letters(str t not None):
    """`re.sub(r'[\\W\\d_]+', '', t)`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, m
    cdef int k = PyUnicode_KIND(t)
    cdef void *data = PyUnicode_DATA(t)
    cdef Py_UCS4 *buf
    cdef Py_UCS4 c
    while i < n and _is_letter(PyUnicode_READ(k, data, i)):
        i += 1
    if i == n:
        return t                         # all letters, as nearly always
    buf = <Py_UCS4 *>malloc((n + 1) * sizeof(Py_UCS4))
    if buf == NULL:
        raise MemoryError()
    try:
        for m in range(i):
            buf[m] = PyUnicode_READ(k, data, m)
        m = i
        while i < n:
            c = PyUnicode_READ(k, data, i)
            if _is_letter(c):
                buf[m] = c
                m += 1
            i += 1
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, buf, m)
    finally:
        free(buf)


def apparatus_key(str key not None):
    """Where the edition's name ends in `<edition>-vl<number>` (`re.fullmatch(r'[a-z]+-vl\\d*')`),
    or 0 if the key is no edition's apparatus."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(key), i = 0, name
    cdef int k = PyUnicode_KIND(key)
    cdef void *data = PyUnicode_DATA(key)
    while i < n and 97 <= <unsigned int>PyUnicode_READ(k, data, i) <= 122:
        i += 1
    if i == 0 or i + 3 > n or PyUnicode_READ(k, data, i) != u'-' or PyUnicode_READ(k, data, i + 1) != u'v' \
            or PyUnicode_READ(k, data, i + 2) != u'l':
        return 0
    name = i
    i += 3
    while i < n:
        if not PyUnicode_READ(k, data, i).isdecimal():
            return 0
        i += 1
    return name


cdef const char *_entity(Py_UCS4 c, bint attribute, Py_ssize_t *size) noexcept:
    size[0] = 1
    if c == u'&':
        size[0] = 5
        return b'&amp;'
    if c == u'>':
        size[0] = 4
        return b'&gt;'
    if c == u'<':
        size[0] = 4
        return b'&lt;'
    if attribute:
        if c == u'\n':
            size[0] = 5
            return b'&#10;'
        if c == u'\r':
            size[0] = 5
            return b'&#13;'
        if c == u'\t':
            size[0] = 4
            return b'&#9;'
    return NULL


cdef str _escaped(str t, bint attribute):
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i, m = 0, size = 0, j
    cdef int k = PyUnicode_KIND(t)
    cdef void *data = PyUnicode_DATA(t)
    cdef const char *with_
    cdef Py_UCS4 *buf
    for i in range(n):
        if _entity(PyUnicode_READ(k, data, i), attribute, &size) != NULL:
            break
    else:
        return t
    buf = <Py_UCS4 *>malloc((5 * n + 1) * sizeof(Py_UCS4))
    if buf == NULL:
        raise MemoryError()
    try:
        for i in range(n):
            with_ = _entity(PyUnicode_READ(k, data, i), attribute, &size)
            if with_ == NULL:
                buf[m] = PyUnicode_READ(k, data, i)
                m += 1
            else:
                for j in range(size):
                    buf[m] = <Py_UCS4>with_[j]
                    m += 1
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, buf, m)
    finally:
        free(buf)


def escape(str t not None):
    """`xml.sax.saxutils.escape`."""
    return _escaped(t, False)


def quoteattr(str t not None):
    """`xml.sax.saxutils.quoteattr`."""
    cdef str s = _escaped(t, True)
    if u'"' not in s:
        return '"' + s + '"'
    if u"'" in s:
        return '"' + s.replace('"', '&quot;') + '"'
    return "'" + s + "'"


def is_number(str t not None):
    """`re.fullmatch(r'\\d+-?', t) is not None`."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0
    cdef int k = PyUnicode_KIND(t)
    cdef void *data = PyUnicode_DATA(t)
    while i < n and PyUnicode_READ(k, data, i).isdecimal():
        i += 1
    return i > 0 and (i == n or (i == n - 1 and PyUnicode_READ(k, data, i) == u'-'))
