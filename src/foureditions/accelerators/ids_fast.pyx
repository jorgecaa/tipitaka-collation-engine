# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""A number for each word, in order of first appearance, in C (Jorge, 2026-12-26: «llevar las
estructuras de datos implicadas en todo el proceso de colación de Python a C-Cython»).

`Ids` is what a `dict` from `str` to `int` was in the vocabularies of the collation (`Codebook`,
`Vocab`, the codes of the anchors, of the blocks and of the table): one array of words and one of
places, without an `int` of Python for each number. Two words have the same number when they are
equal as `str`; a `text_fast.Word` counts as its letters, and what is kept is the plain text."""
from cpython.mem cimport PyMem_Free, PyMem_Malloc, PyMem_Realloc
from cpython.object cimport PyObject_Hash
from cpython.ref cimport Py_INCREF, Py_DECREF, PyObject
from cpython.unicode cimport PyUnicode_Check, PyUnicode_CheckExact, PyUnicode_GET_LENGTH
from libc.stdint cimport int32_t
from libc.string cimport memcmp, memset

cdef extern from "Python.h":
    int PyUnicode_KIND(object o)
    void *PyUnicode_DATA(object o)


cdef inline bint _equal(object a, object b) noexcept:
    cdef Py_ssize_t n
    if a is b:
        return True
    n = PyUnicode_GET_LENGTH(a)
    return n == PyUnicode_GET_LENGTH(b) and PyUnicode_KIND(a) == PyUnicode_KIND(b) and \
        memcmp(PyUnicode_DATA(a), PyUnicode_DATA(b), n * PyUnicode_KIND(a)) == 0


cdef class Ids:

    def __dealloc__(self):
        cdef Py_ssize_t k
        for k in range(self.many):
            Py_DECREF(<object>self.kept[k])
        PyMem_Free(self.kept)
        PyMem_Free(self.hashes)
        PyMem_Free(self.slots)

    cdef int32_t find(self, object w) except -2:
        """The number of `w`, or -1."""
        cdef Py_hash_t h
        cdef Py_ssize_t slot
        cdef int32_t k
        if self.many == 0 or not PyUnicode_Check(w):
            return -1
        h = PyObject_Hash(w)
        slot = <Py_ssize_t>(<size_t>h & <size_t>(self.size - 1))
        while self.slots[slot]:
            k = self.slots[slot] - 1
            if self.hashes[k] == h and _equal(<object>self.kept[k], w):
                return k
            slot = (slot + 1) & (self.size - 1)
        return -1

    cdef int32_t code(self, object w) except -1:
        """The number of `w`; a new one, the next, if it had none."""
        cdef int32_t k = self.find(w)
        cdef Py_ssize_t slot, size, i
        cdef PyObject **kept
        cdef Py_hash_t *hashes
        cdef int32_t *slots
        if k >= 0:
            return k
        if not PyUnicode_Check(w):
            raise TypeError('solo se numeran textos')
        if self.many >= 1 << 29:
            raise OverflowError('vocabulario lleno')
        if self.many == self.room:
            size = 2 * self.room + 32
            kept = <PyObject **>PyMem_Realloc(self.kept, size * sizeof(PyObject *))
            if kept is NULL:
                raise MemoryError()
            self.kept = kept
            hashes = <Py_hash_t *>PyMem_Realloc(self.hashes, size * sizeof(Py_hash_t))
            if hashes is NULL:
                raise MemoryError()
            self.hashes, self.room = hashes, size
        if 2 * (self.many + 1) > self.size:
            size = 4 * self.size if self.size else 128
            slots = <int32_t *>PyMem_Malloc(size * sizeof(int32_t))
            if slots is NULL:
                raise MemoryError()
            memset(slots, 0, size * sizeof(int32_t))
            for i in range(self.many):
                slot = <Py_ssize_t>(<size_t>self.hashes[i] & <size_t>(size - 1))
                while slots[slot]:
                    slot = (slot + 1) & (size - 1)
                slots[slot] = <int32_t>(i + 1)
            PyMem_Free(self.slots)
            self.slots, self.size = slots, size
        plain = w if PyUnicode_CheckExact(w) else str(w)
        if not PyUnicode_CheckExact(plain):
            plain = ''.join([plain])
        k = <int32_t>self.many
        self.hashes[k] = PyObject_Hash(w)
        Py_INCREF(plain)
        self.kept[k] = <PyObject *>plain
        slot = <Py_ssize_t>(<size_t>self.hashes[k] & <size_t>(self.size - 1))
        while self.slots[slot]:
            slot = (slot + 1) & (self.size - 1)
        self.slots[slot] = k + 1
        self.many += 1
        return k

    cdef str form(self, Py_ssize_t k):
        if k < 0 or k >= self.many:
            raise IndexError(k)
        return <str><object>self.kept[k]

    cdef list forms(self):
        cdef Py_ssize_t k
        return [<object>self.kept[k] for k in range(self.many)]

    def __len__(self):
        return self.many

    def __contains__(self, w):
        return self.find(w) >= 0

    def number(self, w):
        """The number of `w`, a new one if it had none."""
        return self.code(w)

    def words(self):
        return self.forms()
