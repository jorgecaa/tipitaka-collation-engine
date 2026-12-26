# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""Sequences of whole numbers in C, and the vocabulary that turns words into them.

`Ints` is what the collation used to keep in a Python `list` of `int`: the codes of a text, the
place each word answers to. The numbers stand one after another in memory (`int32_t`), a slice is
a **view** (no copy: it holds on to whose memory it is), and another accelerator that `cimport`s
the type reads `x.p[i]` without going back to Python. Read from Python it behaves as a sequence:
`len`, index, slice, `in`, `for`, `==` with any other sequence, the buffer protocol, `pickle`.
**-1 is «none»**: `ints[i]` gives the number as it is; `places()` gives the list with `None`.

`Codebook` gives each form a number, in order of first appearance: two words have the same code
exactly when they are the same text. It keeps plain `str`, never a `Word`, so that it holds no
origins alive."""
from cpython.buffer cimport PyBUF_FORMAT, PyBUF_ND, PyBUF_STRIDES, PyBUF_WRITABLE
from cpython.mem cimport PyMem_Free, PyMem_Malloc
from libc.stdint cimport int32_t
from libc.string cimport memcmp, memcpy


cdef Ints ints_new(Py_ssize_t n):
    """`n` numbers of its own, not set to anything yet."""
    cdef Ints x = Ints.__new__(Ints)
    if n > 0:
        x.p = <int32_t *>PyMem_Malloc(n * sizeof(int32_t))
        if x.p is NULL:
            raise MemoryError()
        x.n = n
    return x


cdef Py_ssize_t ints_find(const int32_t *a, Py_ssize_t n, const int32_t *what, Py_ssize_t m,
                          Py_ssize_t start) noexcept nogil:
    """The first place from `start` where `what` stands whole in `a`; -1 if it does not."""
    cdef Py_ssize_t i
    cdef int32_t first
    if m <= 0:
        return start if start <= n else -1
    first = what[0]
    for i in range(start, n - m + 1):
        if a[i] == first and memcmp(a + i, what, m * sizeof(int32_t)) == 0:
            return i
    return -1


cdef class Ints:

    def __cinit__(self, numbers=None):
        cdef Py_ssize_t i, n
        self.p = NULL
        self.n = 0
        self.owner = None
        if numbers is None:
            return
        numbers = list(numbers)
        n = len(numbers)
        if n:
            self.p = <int32_t *>PyMem_Malloc(n * sizeof(int32_t))
            if self.p is NULL:
                raise MemoryError()
            self.n = n
            for i in range(n):
                self.p[i] = numbers[i]

    def __dealloc__(self):
        if self.owner is None:
            PyMem_Free(self.p)

    cdef Ints view(self, Py_ssize_t a, Py_ssize_t b):
        """The numbers from `a` to `b`, without copying them (both already within bounds)."""
        cdef Ints x = Ints.__new__(Ints)
        if b > a:
            x.p = self.p + a
            x.n = b - a
            x.owner = self if self.owner is None else self.owner
        return x

    def __len__(self):
        return self.n

    def __getitem__(self, i):
        cdef Py_ssize_t k, a, b, step
        if isinstance(i, slice):
            a, b, step = i.indices(self.n)
            if step == 1:
                return self.view(a, b)
            return Ints([self.p[k] for k in range(a, b, step)])
        k = i
        if k < 0:
            k += self.n
        if k < 0 or k >= self.n:
            raise IndexError('fuera de la secuencia')
        return self.p[k]

    def __iter__(self):
        cdef Py_ssize_t i
        for i in range(self.n):
            yield self.p[i]

    def __contains__(self, x):
        cdef Py_ssize_t i
        for i in range(self.n):
            if self.p[i] == x:
                return True
        return False

    def __eq__(self, other):
        cdef Ints o
        if isinstance(other, Ints):
            o = other
            return self.n == o.n and (self.n == 0 or memcmp(self.p, o.p, self.n * sizeof(int32_t)) == 0)
        if isinstance(other, (list, tuple)):
            return self.tolist() == list(other)
        return NotImplemented

    __hash__ = None

    def tolist(self):
        cdef Py_ssize_t i
        return [self.p[i] for i in range(self.n)]

    def places(self):
        """The list with `None` where there is none (-1)."""
        cdef Py_ssize_t i
        return [self.p[i] if self.p[i] >= 0 else None for i in range(self.n)]

    def find(self, Ints what, Py_ssize_t start=0):
        """The first place from `start` where `what` stands whole; -1 if it does not."""
        return ints_find(self.p, self.n, what.p, what.n, start)

    def __repr__(self):
        return f'Ints({self.tolist()!r})'

    def __reduce__(self):
        return (Ints, (self.tolist(),))

    def __getbuffer__(self, Py_buffer *buffer, int flags):
        self.shape[0] = self.n
        self.strides[0] = sizeof(int32_t)
        buffer.buf = <char *>self.p
        buffer.obj = self
        buffer.len = self.n * sizeof(int32_t)
        buffer.itemsize = sizeof(int32_t)
        buffer.readonly = 0
        buffer.ndim = 1
        buffer.format = NULL
        if flags & PyBUF_FORMAT:
            buffer.format = 'i'
        buffer.shape = self.shape if flags & PyBUF_ND else NULL
        buffer.strides = self.strides if (flags & PyBUF_STRIDES) == PyBUF_STRIDES else NULL
        buffer.suboffsets = NULL
        buffer.internal = NULL


cdef class Codebook:

    def __cinit__(self):
        self.ids = Ids()

    cdef int32_t code(self, object w) except -1:
        return self.ids.code(w)

    cdef Ints encode_c(self, list words):
        cdef Py_ssize_t i, n = len(words)
        cdef Ints out = ints_new(n)
        for i in range(n):
            out.p[i] = self.ids.code(words[i])
        return out

    def encode(self, words):
        """The codes of `words`; new forms are given one."""
        return self.encode_c(list(words))

    def known(self, words):
        """The codes of `words`, or `None` if one of them has none: it stands in no text coded
        with this vocabulary."""
        cdef list ws = list(words)
        cdef Py_ssize_t i, n = len(ws)
        cdef Ints out = ints_new(n)
        cdef int32_t c
        for i in range(n):
            c = self.ids.find(ws[i])
            if c < 0:
                return None
            out.p[i] = c
        return out

    def decode(self, Ints codes):
        cdef Py_ssize_t i
        return [self.ids.form(codes.p[i]) for i in range(codes.n)]

    def form(self, int32_t c):
        return self.ids.form(c)

    def __len__(self):
        return self.ids.many
