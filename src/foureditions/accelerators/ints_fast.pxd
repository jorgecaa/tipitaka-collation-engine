# Sequences of codes (`Ints`) and the vocabulary that gives them (`Codebook`), for the other
# accelerators to `cimport`.
from libc.stdint cimport int32_t

cdef class Ints:
    cdef int32_t *p              # the numbers; NULL only when there are none
    cdef readonly Py_ssize_t n
    cdef object owner            # whose memory it is, in a view; None when it is its own
    cdef Py_ssize_t shape[1]
    cdef Py_ssize_t strides[1]
    cdef Ints view(self, Py_ssize_t a, Py_ssize_t b)

cdef Ints ints_new(Py_ssize_t n)
cdef Py_ssize_t ints_find(const int32_t *a, Py_ssize_t n, const int32_t *what, Py_ssize_t m,
                          Py_ssize_t start) noexcept nogil

from foureditions.accelerators.ids_fast cimport Ids

cdef class Codebook:
    cdef Ids ids
    cdef int32_t code(self, object w) except -1
    cdef Ints encode_c(self, list words)
