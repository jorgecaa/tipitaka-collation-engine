# Vocabulary of codes (PLAN-cython-colacion.md, phase 1): form → int32, and derived tables.
from libc.stdint cimport int32_t
from foureditions.accelerators.ids_fast cimport Ids

cdef struct I32Buf:
    int32_t *data
    size_t n
    size_t cap

cdef int i32buf_reserve(I32Buf *b, size_t cap) except -1
cdef int i32buf_push(I32Buf *b, int32_t x) except -1
cdef void i32buf_free(I32Buf *b) noexcept

cdef class Table:
    cdef object func
    cdef I32Buf buf

cdef class Vocab:
    cdef Ids ids
    cdef dict tables
    cdef int32_t intern_c(self, str s) except -1
    cdef Table _filled(self, str name, size_t upto)
