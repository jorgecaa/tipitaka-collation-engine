# cython: language_level=3, boundscheck=False, wraparound=False
"""`peyyala.marks` in C (`PLAN-cython-colacion.md`, phase 3, batch 2), and its record, `Mark`.

The forms are automata (`forms_fast`); a form without one is run by its own compiled pattern. The
occupied sites are a buffer of bytes and the marks found, an array of `(start, end, form)`: what
Python sees is only the tuple of `Mark` at the end (Jorge, 2026-12-26: «llevar las estructuras de
datos implicadas en todo el proceso de colación de Python a C-Cython»). Same order, same
priorities, same result as `peyyala._marks_py`."""
cimport cython
from cpython.mem cimport PyMem_Free, PyMem_Malloc
from cpython.unicode cimport PyUnicode_GET_LENGTH, PyUnicode_READ_CHAR
from libc.stdint cimport int32_t
from libc.stdlib cimport qsort
from libc.string cimport memset

from foureditions.accelerators.forms_fast cimport fullmatch_c, spans_c
from foureditions.accelerators.vocab_fast cimport I32Buf, i32buf_free, i32buf_push

cdef extern from "Python.h":
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)
    bint Py_UNICODE_ISALNUM(Py_UCS4 ch)
    bint Py_UNICODE_ISDECIMAL(Py_UCS4 ch)


@cython.dataclasses.dataclass(frozen=True)
cdef class Mark:
    """An abbreviation mark placed in the text (`peyyala.Mark`)."""
    start: cython.int
    fin: cython.int
    form: object
    before: object = ''            # the word preceding it
    after: object = ''             # the word following it

    def __str__(self):
        return f'{self.before} ⟨{self.form}⟩ {self.after}'.strip()


ctypedef struct Found:
    int32_t a, b, form


cdef int _by_place(const void *x, const void *y) noexcept nogil:
    cdef const Found *p = <const Found *>x
    cdef const Found *q = <const Found *>y
    if p.a != q.a:
        return -1 if p.a < q.a else 1
    return -1 if p.b < q.b else (1 if p.b > q.b else 0)


cdef inline bint _w(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) or c == u'_'


cdef inline bint _letter(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) and not Py_UNICODE_ISDECIMAL(c) and c != u'_'


cdef inline bint _in_word(Py_UCS4 c) noexcept:
    return _w(c) or c == u'’' or c == u"'"


#: how many characters are looked at on each side (`peyyala._WINDOW`)
cdef enum:
    WINDOW = 64


cdef str _word_before(str t, Py_ssize_t start):
    """`peyyala._WORD_BEFORE`: the last word before `start`, with only signs between them."""
    cdef Py_ssize_t low = start - WINDOW if start > WINDOW else 0, e = start, r, s, g
    while e > low and not _w(PyUnicode_READ_CHAR(t, e - 1)):
        e -= 1
    if e == low:
        return ''
    r = e
    while r > low and _in_word(PyUnicode_READ_CHAR(t, r - 1)):
        r -= 1
    s = r
    while s < e and not _letter(PyUnicode_READ_CHAR(t, s)):
        s += 1
    if s == e:
        return ''
    g = e
    while g < start and _in_word(PyUnicode_READ_CHAR(t, g)):
        g += 1
    return t[s:g]


cdef str _word_after(str t, Py_ssize_t end, Py_ssize_t n):
    """`peyyala._WORD_AFTER`: the first word after `end`, with only signs between them."""
    cdef Py_ssize_t high = end + WINDOW if end + WINDOW < n else n, s = end, g
    while s < high and not _w(PyUnicode_READ_CHAR(t, s)):
        s += 1
    if s == high or not _letter(PyUnicode_READ_CHAR(t, s)):
        return ''
    g = s
    while g < high and _in_word(PyUnicode_READ_CHAR(t, g)):
        g += 1
    return t[s:g]


def words(str text, Py_ssize_t start, Py_ssize_t end):
    """`peyyala._words`."""
    return _word_before(text, start), _word_after(text, end, PyUnicode_GET_LENGTH(text))


def marks(str text, list forms, list specs):
    """`peyyala.marks` given the forms already chosen (`[(name, compiled), …]`) and, per form,
    its automaton spec (`peyyala.spec_of`; None runs the form's compiled pattern with `re`)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(text), a, b, k, i, m = 0, room = 0, last
    cdef unsigned char *busy = <unsigned char *>PyMem_Malloc(n + 1)
    cdef Found *found = NULL
    cdef Found *more
    cdef I32Buf spans
    cdef int fi
    cdef bint over, blank
    cdef object rx, spec
    cdef list out = []
    memset(&spans, 0, sizeof(spans))
    if not busy:
        raise MemoryError()
    memset(busy, 0, n + 1)
    try:
        for fi in range(len(forms)):
            rx, spec = forms[fi][1], specs[fi]
            spans.n = 0
            if spec is not None:
                spans_c(spec, text, &spans)
            else:
                for x in rx.finditer(text):
                    i32buf_push(&spans, <int32_t>x.start())
                    i32buf_push(&spans, <int32_t>x.end())
            for i in range(0, <Py_ssize_t>spans.n, 2):
                a, b = spans.data[i], spans.data[i + 1]
                over = False
                for k in range(a, b):
                    if busy[k]:
                        over = True
                        break
                if over:
                    while a < b and (busy[a] or Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(text, a))):
                        a += 1
                    while b > a and (busy[b - 1] or Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(text, b - 1))):
                        b -= 1
                    if a >= b or not (fullmatch_c(spec, text[a:b]) if spec is not None
                                      else rx.fullmatch(text[a:b])):
                        continue
                if m == room:
                    room = room * 2 if room else 32
                    more = <Found *>PyMem_Malloc(room * sizeof(Found))
                    if more is NULL:
                        raise MemoryError()
                    for k in range(m):
                        more[k] = found[k]
                    PyMem_Free(found)
                    found = more
                found[m].a, found[m].b, found[m].form = <int32_t>a, <int32_t>b, fi
                m += 1
                memset(busy + a, 1, b - a)
        if not m:
            return ()
        qsort(found, m, sizeof(Found), _by_place)
        last = 0
        for i in range(1, m):
            blank = True
            for k in range(found[last].b, found[i].a):
                if not Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(text, k)):
                    blank = False
                    break
            if blank:                       # what only blanks separate is one mark
                found[last].b = found[i].b
                if forms[found[last].form][0] == 'puntos':
                    found[last].form = found[i].form
            else:
                last += 1
                found[last] = found[i]
        for i in range(last + 1):
            out.append(Mark(found[i].a, found[i].b, forms[found[i].form][0],
                            _word_before(text, found[i].a), _word_after(text, found[i].b, n)))
        return tuple(out)
    finally:
        PyMem_Free(busy)
        PyMem_Free(found)
        i32buf_free(&spans)
