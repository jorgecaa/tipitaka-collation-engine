# A number for each word, in C (`Ids`), for the other accelerators to `cimport`.
from cpython.ref cimport PyObject
from libc.stdint cimport int32_t

cdef class Ids:
    cdef PyObject **kept         # the words, in order of first appearance; plain `str`
    cdef Py_hash_t *hashes
    cdef int32_t *slots          # number + 1, or 0
    cdef Py_ssize_t many, room, size
    cdef int32_t find(self, object w) except -2
    cdef int32_t code(self, object w) except -1
    cdef str form(self, Py_ssize_t k)
    cdef list forms(self)
