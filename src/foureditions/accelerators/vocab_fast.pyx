# cython: language_level=3, boundscheck=False, wraparound=False
"""Vocabulary of codes (`PLAN-cython-colacion.md`, phase 1, §3.1).

Every normalised form the collation handles gets one `int32` code, given in order of first
appearance (so codes are deterministic for a deterministic input). A **table** is a function of a
form computed once per code (`register(name, func)`: e.g. the canonical sandhi form, the letters
for comparison); `map(name, codes)` gives the code of `func(form)` for every code, by a table
lookup (`fe_gather_i32`, AVX2 when available). Tables fill lazily up to the codes asked for; a
derived form is interned like any other.

Strings live only here and at the frontier of the collation; inside it texts are arrays of codes.
Buffers are `PyMem_Malloc`/`PyMem_Realloc` (pointer replaced only on success)."""
from array import array

from cpython.mem cimport PyMem_Malloc, PyMem_Realloc, PyMem_Free
from libc.stdint cimport int32_t
from libc.string cimport memcpy

from foureditions.accelerators.simd_fast cimport fe_gather_i32


cdef int i32buf_reserve(I32Buf *b, size_t cap) except -1:
    cdef int32_t *p
    if cap <= b.cap:
        return 0
    if cap < 2 * b.cap:
        cap = 2 * b.cap
    if cap < 16:
        cap = 16
    p = <int32_t *>PyMem_Realloc(b.data, cap * sizeof(int32_t))
    if not p:
        raise MemoryError()
    b.data = p
    b.cap = cap
    return 0


cdef int i32buf_push(I32Buf *b, int32_t x) except -1:
    if b.n == b.cap:
        i32buf_reserve(b, b.n + 1)
    b.data[b.n] = x
    b.n += 1
    return 0


cdef void i32buf_free(I32Buf *b) noexcept:
    PyMem_Free(b.data)
    b.data = NULL
    b.n = b.cap = 0


cdef class Table:

    def __cinit__(self, func):
        self.func = func
        self.buf.data = NULL
        self.buf.n = self.buf.cap = 0

    def __dealloc__(self):
        i32buf_free(&self.buf)


cdef class Vocab:

    def __cinit__(self):
        self.index = {}
        self.forms = []
        self.tables = {}

    cdef int32_t intern_c(self, str s) except -1:
        cdef object c = self.index.get(s)
        if c is not None:
            return <int32_t>c
        if len(self.forms) >= 2147483647:
            raise OverflowError('vocabulario lleno')
        c = len(self.forms)
        self.index[s] = c
        self.forms.append(s)
        return <int32_t>c

    def intern(self, str s):
        return self.intern_c(s)

    def code_of(self, str s):
        """The code of `s`, or -1 if it was never interned (does not intern)."""
        return self.index.get(s, -1)

    def form(self, int32_t code):
        return self.forms[code]

    def encode(self, words):
        """array('i') of the codes of `words`, interning new forms."""
        out = array('i')
        for w in words:
            out.append(self.intern_c(w))
        return out

    def decode(self, codes):
        cdef list f = self.forms
        return [f[c] for c in codes]

    def __len__(self):
        return len(self.forms)

    def __contains__(self, str s):
        return s in self.index

    def register(self, str name, func):
        """A derived table: code → code of `func(form)`. Re-registering a name raises (a table
        computed with one function must not be read as another's)."""
        if name in self.tables:
            raise KeyError(f'la tabla {name!r} ya existe')
        self.tables[name] = Table(func)

    cdef Table _filled(self, str name, size_t upto):
        """The table, computed at least for codes < upto."""
        cdef Table t = self.tables[name]
        cdef size_t i
        cdef int32_t v
        if t.buf.n < upto:
            i32buf_reserve(&t.buf, upto)
            i = t.buf.n
            while i < upto:
                # func may intern new forms (they get codes ≥ len before): only codes < upto
                # are filled now
                v = self.intern_c(t.func(self.forms[i]))
                t.buf.data[i] = v
                i += 1
                t.buf.n = i
        return t

    def map(self, str name, codes):
        """array('i'): for each code, the code of `func(form)`."""
        cdef const int32_t[:] a
        cdef int32_t[:] o
        cdef Py_ssize_t k, n
        cdef int32_t mx = -1
        if not isinstance(codes, array) or codes.typecode != 'i':
            codes = array('i', codes)
        a = codes
        n = a.shape[0]
        out = array('i', bytes(4 * n))
        if n == 0:
            return out
        for k in range(n):
            if a[k] < 0 or a[k] >= <int32_t>len(self.forms):
                raise IndexError(f'código {a[k]} fuera del vocabulario')
            if a[k] > mx:
                mx = a[k]
        cdef Table t = self._filled(name, <size_t>mx + 1)
        o = out
        fe_gather_i32(t.buf.data, &a[0], &o[0], n)
        return out

    def table(self, str name):
        """A copy of the table as computed for every current code."""
        cdef Table t = self._filled(name, len(self.forms))
        out = array('i', bytes(4 * t.buf.n))
        cdef int32_t[:] o = out
        if t.buf.n:
            memcpy(&o[0], t.buf.data, t.buf.n * sizeof(int32_t))
        return out
