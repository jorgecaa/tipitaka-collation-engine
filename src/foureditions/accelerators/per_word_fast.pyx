# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""What each witness has at each word of the base, as one array (Jorge, 2026-12-26: «llevar las
estructuras de datos implicadas en todo el proceso de colación de Python a C-Cython»).

`collate.variantes` keeps two maps per unit: who reads the base there and on which page (`agree`),
and what the others have (`quiet`). They were a `dict` of `dict`, one for every word of the unit.
`PerWord` is a table of one row per word and one column per siglum; a cell is what it held, or
nothing. Whoever read or wrote the `dict` still can: `m.get(p)`, `m.setdefault(p, {})[t] = x`,
`for p, row in m.items()`; a row (`AtWord`) is a window on the table, not a copy. The words come in
ascending order, and the sigla of a row in the order in which they first came into the table."""
cimport cython
from cpython.mem cimport PyMem_Free, PyMem_Realloc
from cpython.object cimport PyObject
from cpython.ref cimport Py_INCREF, Py_XDECREF
from libc.string cimport memset

cdef object _MISSING = object()


cdef class PerWord:
    cdef PyObject **cell              # rows × WIDTH; NULL where there is nothing
    cdef unsigned char *here          # is there a row for this word, even an empty one?
    cdef Py_ssize_t room, count, width
    cdef dict column                  # siglum → its column
    cdef list sigla

    def __cinit__(self, Py_ssize_t words=0):
        self.column = {}
        self.sigla = []
        self.width = 8
        self._grow(words + 1)

    def __dealloc__(self):
        cdef Py_ssize_t i
        for i in range(self.room * self.width):
            Py_XDECREF(self.cell[i])
        PyMem_Free(self.cell)
        PyMem_Free(self.here)

    cdef int _grow(self, Py_ssize_t rows) except -1:
        cdef Py_ssize_t n = self.room * 2 if self.room * 2 > rows else rows
        cdef PyObject **cell
        cdef unsigned char *here
        if n < 64:
            n = 64
        cell = <PyObject **>PyMem_Realloc(self.cell, n * self.width * sizeof(PyObject *))
        if cell is NULL:
            raise MemoryError()
        self.cell = cell
        here = <unsigned char *>PyMem_Realloc(self.here, n)
        if here is NULL:
            raise MemoryError()
        self.here = here
        memset(cell + self.room * self.width, 0, (n - self.room) * self.width * sizeof(PyObject *))
        memset(here + self.room, 0, n - self.room)
        self.room = n
        return 0

    cdef int _widen(self) except -1:
        cdef Py_ssize_t w = self.width * 2, i, k
        cdef PyObject **cell = <PyObject **>PyMem_Realloc(NULL, self.room * w * sizeof(PyObject *))
        if cell is NULL:
            raise MemoryError()
        memset(cell, 0, self.room * w * sizeof(PyObject *))
        for i in range(self.room):
            for k in range(self.width):
                cell[i * w + k] = self.cell[i * self.width + k]
        PyMem_Free(self.cell)
        self.cell = cell
        self.width = w
        return 0

    cdef Py_ssize_t _column(self, object t, bint make) except -2:
        cdef object k = self.column.get(t)
        if k is not None:
            return k
        if not make:
            return -1
        if len(self.sigla) == self.width:
            self._widen()
        k = self.column[t] = len(self.sigla)
        self.sigla.append(t)
        return k

    cdef int _row(self, Py_ssize_t p) except -1:
        """That there be a row for the word `p`."""
        if p < 0:
            raise IndexError(p)
        if p >= self.room:
            self._grow(p + 1)
        if not self.here[p]:
            self.here[p] = 1
            self.count += 1
        return 0

    cdef int _put(self, Py_ssize_t p, Py_ssize_t k, object x) except -1:
        cdef PyObject **at = self.cell + p * self.width + k
        cdef PyObject *old = at[0]
        Py_INCREF(x)
        at[0] = <PyObject *>x
        Py_XDECREF(old)
        return 0

    cdef inline bint _has(self, object p):
        return isinstance(p, int) and 0 <= p < self.room and self.here[<Py_ssize_t>p]

    # -------------------------------------------------- as the `dict` it was
    def __len__(self):
        return self.count

    def __contains__(self, p):
        return self._has(p)

    def __iter__(self):
        cdef Py_ssize_t p
        for p in range(self.room):
            if self.here[p]:
                yield p

    def keys(self):
        return list(self)

    def values(self):
        return [AtWord(self, p) for p in self]

    def items(self):
        return [(p, AtWord(self, p)) for p in self]

    def __getitem__(self, p):
        if not self._has(p):
            raise KeyError(p)
        return AtWord(self, p)

    def get(self, p, default=None):
        return AtWord(self, p) if self._has(p) else default

    def __setitem__(self, Py_ssize_t p, row):
        cdef Py_ssize_t k
        self._row(p)
        for k in range(len(self.sigla)):
            Py_XDECREF(self.cell[p * self.width + k])
            self.cell[p * self.width + k] = NULL
        AtWord(self, p).update(row)

    def setdefault(self, Py_ssize_t p, row):
        if not self._has(p):
            self._row(p)
            if row:
                AtWord(self, p).update(row)
        return AtWord(self, p)

    def update(self, rows):
        for p, row in (rows.items() if hasattr(rows, 'items') else rows):
            self[p] = row

    def __eq__(self, other):
        return self.as_dict() == (other.as_dict() if isinstance(other, PerWord) else other)

    __hash__ = None

    def as_dict(self):
        return {p: AtWord(self, p).as_dict() for p in self}

    def __reduce__(self):
        return (_again, (self.as_dict(),))

    def __repr__(self):
        return repr(self.as_dict())

    # -------------------------------------------------- whole stretches
    def fill(self, Py_ssize_t first, Py_ssize_t last, t, x):
        """`self.setdefault(p, {})[t] = x` for every `p` from `first` to `last`."""
        cdef Py_ssize_t p, k = self._column(t, True)
        for p in range(first, last + 1):
            self._row(p)
            self._put(p, k, x)

    def merge(self, other):
        """`self.setdefault(p, {}).update(row)` for every row of `other` (another table, or a
        `dict` of `dict`)."""
        cdef PerWord o
        cdef Py_ssize_t p, k, n
        cdef PyObject *x
        cdef list to
        if not isinstance(other, PerWord):
            for p, row in other.items():
                self._row(p)
                AtWord(self, p).update(row)
            return
        o = other
        n = len(o.sigla)
        to = [self._column(t, True) for t in o.sigla]
        for p in range(o.room):
            if o.here[p]:
                self._row(p)
                for k in range(n):
                    x = o.cell[p * o.width + k]
                    if x is not NULL:
                        self._put(p, to[k], <object>x)

    def on_all(self, Py_ssize_t first, Py_ssize_t last):
        """The sigla that have something at every word from `first` to `last`, as a set."""
        cdef Py_ssize_t p, k
        cdef set out = set()
        if first < 0 or last >= self.room or first > last:
            return out
        for k in range(len(self.sigla)):
            for p in range(first, last + 1):
                if self.cell[p * self.width + k] is NULL:
                    break
            else:
                out.add(self.sigla[k])
        return out

    def row_of(self, Py_ssize_t first, Py_ssize_t words, list sigla, dict pages, dict at_row):
        """A row of the table where `sigla` read the base: at each of its `words` words, from
        `first` on, the page of the word of each witness that answers to it (`pages`: siglum →
        (page of each of its words, its first word here, how many)), or else that of the row
        (`at_row`)."""
        cdef Py_ssize_t i, j, k, a, n
        cdef object t, l, x, whole
        for i in range(words):
            self._row(first + i)
        for t in sigla:
            k = self._column(t, True)
            l, a, n = pages.get(t, (None, 0, 0))
            whole = at_row.get(t)
            for i in range(words):
                x = None
                j = a + (i * n) // words if n else a - 1
                if l and 0 <= j < len(l):
                    x = l[j]
                self._put(first + i, k, x if x else whole)


def _again(rows):
    cdef PerWord m = PerWord()
    m.update(rows)
    return m


cdef class AtWord:
    """The row of a word: what each witness has there."""
    cdef PerWord m
    cdef Py_ssize_t p

    def __cinit__(self, PerWord m not None, Py_ssize_t p):
        self.m = m
        self.p = p

    cdef object _at(self, object t):
        cdef Py_ssize_t k = self.m._column(t, False)
        cdef PyObject *x
        if k < 0:
            return _MISSING
        x = self.m.cell[self.p * self.m.width + k]
        return _MISSING if x is NULL else <object>x

    def get(self, t, default=None):
        x = self._at(t)
        return default if x is _MISSING else x

    def __getitem__(self, t):
        x = self._at(t)
        if x is _MISSING:
            raise KeyError(t)
        return x

    def __setitem__(self, t, x):
        cdef Py_ssize_t k = self.m._column(t, True)
        self.m._put(self.p, k, x)

    def __contains__(self, t):
        return self._at(t) is not _MISSING

    def pop(self, t, *default):
        cdef Py_ssize_t k
        x = self._at(t)
        if x is _MISSING:
            if default:
                return default[0]
            raise KeyError(t)
        k = self.p * self.m.width + self.m._column(t, False)
        self.m.cell[k] = NULL
        Py_XDECREF(<PyObject *>x)
        return x

    def setdefault(self, t, x=None):
        y = self._at(t)
        if y is _MISSING:
            self[t] = y = x
        return y

    def update(self, row):
        for t, x in (row.items() if hasattr(row, 'items') else row):
            self[t] = x

    def keys(self):
        return [t for t in self.m.sigla if self._at(t) is not _MISSING]

    def items(self):
        return [(t, self._at(t)) for t in self.keys()]

    def values(self):
        return [self._at(t) for t in self.keys()]

    def __iter__(self):
        return iter(self.keys())

    def __len__(self):
        return len(self.keys())

    def __bool__(self):
        cdef Py_ssize_t k
        for k in range(len(self.m.sigla)):
            if self.m.cell[self.p * self.m.width + k] is not NULL:
                return True
        return False

    def as_dict(self):
        return dict(self.items())

    def __eq__(self, other):
        return self.as_dict() == (other.as_dict() if isinstance(other, AtWord) else other)

    __hash__ = None

    def __repr__(self):
        return repr(self.as_dict())
