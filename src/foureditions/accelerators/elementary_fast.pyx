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
