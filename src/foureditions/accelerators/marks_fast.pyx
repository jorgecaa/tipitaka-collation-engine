# cython: language_level=3, boundscheck=False, wraparound=False
"""`peyyala.marks` in C (`PLAN-cython-colacion.md`, phase 3, batch 2).

The forms are the module's own compiled patterns, run by CPython's `re` engine (C); what moves
here is what cost the time in Python: the occupied-site bookkeeping (a byte buffer instead of a
list of booleans and `any(busy[a:b])`), the trimming of an overlapping match to its free part, the
merge of marks only blanks separate, and the neighbouring words. Same order, same priorities,
same result (checked by input/output tests against `peyyala.marks`)."""
from cpython.mem cimport PyMem_Malloc, PyMem_Free
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH
from libc.string cimport memset

cdef extern from "Python.h":
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)


from foureditions.accelerators import forms_fast as _forms


def marks(str text, list forms, Mark, words, list specs=None):
    """`peyyala.marks` given the forms already chosen (`[(name, compiled), …]`), the `Mark`
    class, `peyyala._words` and, per form, its automaton spec (`peyyala.spec_of`; None runs the
    form's compiled pattern with `re`)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(text), a, b, k
    cdef unsigned char *busy = <unsigned char *>PyMem_Malloc(n + 1)
    cdef bint over
    cdef list crudas = [], merged = []
    if not busy:
        raise MemoryError()
    memset(busy, 0, n + 1)
    try:
        for fi, (name, rx) in enumerate(forms):
            spec = specs[fi] if specs is not None else None
            found = _forms.spans(spec, text) if spec is not None else \
                [m.span() for m in rx.finditer(text)]
            for a, b in found:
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
                    if a >= b or not (_forms.fullmatch(spec, text[a:b]) if spec is not None
                                      else rx.fullmatch(text[a:b])):
                        continue
                crudas.append((a, b, name))
                memset(busy + a, 1, b - a)
    finally:
        PyMem_Free(busy)
    crudas.sort()
    cdef Py_ssize_t pa, pb, i
    cdef bint blank
    for a, b, name in crudas:
        if merged:
            pa, pb, pn = merged[len(merged) - 1]
            blank = True
            for i in range(pb, a):
                if not Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(text, i)):
                    blank = False
                    break
            if blank:
                merged[len(merged) - 1] = (pa, b, pn if pn != 'puntos' else name)
                continue
        merged.append((a, b, name))
    return tuple(Mark(a, b, name, *words(text, a, b)) for a, b, name in merged)
