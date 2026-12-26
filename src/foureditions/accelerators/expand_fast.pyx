# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""The expansion's search for a written passage, in C (`PLAN-cython-colacion.md`, phase 5).

- `index_of(where, what, start)`: `expansion._index`, the first position from `start` where the
  word list `what` stands whole in `where` (or -1). The Python version sliced and compared a
  list at every position.
- `words(text)`: `expansion._words` without the lowering — the runs of `[^\\W\\d_]+` (a
  character that is alphanumeric, not a decimal digit and not `_`, as `re` decides it).
- `Fts`: the two queries of `index.search` and `index.neighbors` through SQLite's own C API,
  on a read-only connection to the same database; the same statements, the same library.
- the expansion's data: `Zone` (a stretch brought from elsewhere), `Written` (the text as it is
  written), `Library` (the pages searched, as codes) and `stretches` (where they fall).
"""
from cpython.mem cimport PyMem_Free, PyMem_Malloc, PyMem_Realloc
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH, PyUnicode_Substring
from libc.stdint cimport int32_t, int64_t

from foureditions.accelerators.ints_fast cimport Codebook, Ints, ints_find

cdef extern from "Python.h":
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)
    object PyUnicode_FromKindAndData(int kind, const void *buffer, Py_ssize_t size)
    int PyUnicode_4BYTE_KIND


def index_of(list where, list what, Py_ssize_t start=0):
    cdef Py_ssize_t n = len(what), m = len(where), i, k
    cdef object first
    if n == 0:
        return start if start <= m else -1
    first = what[0]
    for i in range(start, m - n + 1):
        if where[i] != first:
            continue
        for k in range(1, n):
            if where[i + k] != what[k]:
                break
        else:
            return i
    return -1


cdef inline bint _letter(Py_UCS4 c):
    # `[^\W\d_]`: alphanumeric (what `re` calls \w, less `_`) and not a decimal digit
    if c < 128:
        return (c >= 97 and c <= 122) or (c >= 65 and c <= 90)
    return (<object>c).isalnum() and not (<object>c).isdecimal()


def words(str t):
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef list out = []
    while i < n:
        if not _letter(PyUnicode_READ_CHAR(t, i)):
            i += 1
            continue
        j = i + 1
        while j < n and _letter(PyUnicode_READ_CHAR(t, j)):
            j += 1
        out.append(PyUnicode_Substring(t, i, j))
        i = j
    return out


cdef extern from "sqlite3.h" nogil:
    ctypedef struct sqlite3
    ctypedef struct sqlite3_stmt
    int SQLITE_OK, SQLITE_ROW, SQLITE_DONE, SQLITE_ERROR, SQLITE_OPEN_READONLY
    int SQLITE_INTEGER, SQLITE_FLOAT, SQLITE_TEXT, SQLITE_NULL
    int sqlite3_open_v2(const char *filename, sqlite3 **db, int flags, const char *vfs)
    int sqlite3_close_v2(sqlite3 *db)
    int sqlite3_prepare_v2(sqlite3 *db, const char *sql, int n, sqlite3_stmt **st,
                           const char **tail)
    int sqlite3_bind_text(sqlite3_stmt *st, int i, const char *t, int n, void *d)
    int sqlite3_bind_int64(sqlite3_stmt *st, int i, int64_t v)
    int sqlite3_step(sqlite3_stmt *st)
    int sqlite3_reset(sqlite3_stmt *st)
    int sqlite3_clear_bindings(sqlite3_stmt *st)
    int sqlite3_finalize(sqlite3_stmt *st)
    int sqlite3_column_type(sqlite3_stmt *st, int i)
    int64_t sqlite3_column_int64(sqlite3_stmt *st, int i)
    double sqlite3_column_double(sqlite3_stmt *st, int i)
    const unsigned char *sqlite3_column_text(sqlite3_stmt *st, int i)
    int sqlite3_column_bytes(sqlite3_stmt *st, int i)
    const char *sqlite3_errmsg(sqlite3 *db)
    void *SQLITE_TRANSIENT


cdef object _value(sqlite3_stmt *st, int i):
    """A column as Python's `sqlite3` gives it."""
    cdef int t = sqlite3_column_type(st, i)
    if t == SQLITE_INTEGER:
        return sqlite3_column_int64(st, i)
    if t == SQLITE_NULL:
        return None
    if t == SQLITE_FLOAT:
        return sqlite3_column_double(st, i)
    cdef const unsigned char *p = sqlite3_column_text(st, i)
    return (<const char *>p)[:sqlite3_column_bytes(st, i)].decode('utf-8')


cdef class Fts:
    cdef sqlite3 *db
    cdef sqlite3_stmt *q_search
    cdef sqlite3_stmt *q_neighbors
    cdef sqlite3_stmt *q_places

    def __cinit__(self, str path):
        self.db = NULL
        self.q_search = NULL
        self.q_neighbors = NULL
        self.q_places = NULL
        cdef bytes p = path.encode('utf-8')
        if sqlite3_open_v2(p, &self.db, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK:
            msg = sqlite3_errmsg(self.db).decode() if self.db else 'sin memoria'
            raise RuntimeError(f'no se abre el índice FTS5: {msg}')
        if sqlite3_prepare_v2(self.db,
                b'SELECT rowid, cita, texto FROM trozos WHERE edicion=? AND '
                b'trozos MATCH ? LIMIT ?', -1, &self.q_search, NULL) != SQLITE_OK or \
           sqlite3_prepare_v2(self.db,
                b'SELECT texto FROM trozos WHERE rowid BETWEEN ? AND ? AND edicion=? '
                b'ORDER BY rowid', -1, &self.q_neighbors, NULL) != SQLITE_OK or \
           sqlite3_prepare_v2(self.db,
                b'SELECT rowid, cita FROM trozos WHERE edicion=? AND '
                b'trozos MATCH ? LIMIT ?', -1, &self.q_places, NULL) != SQLITE_OK:
            raise RuntimeError(sqlite3_errmsg(self.db).decode())

    def __dealloc__(self):
        sqlite3_finalize(self.q_search)
        sqlite3_finalize(self.q_neighbors)
        sqlite3_finalize(self.q_places)
        if self.db != NULL:
            sqlite3_close_v2(self.db)

    def search(self, str edicion, str escaped, long limit):
        """`index.search`'s query: rows `(rowid, cita, texto)`; `[]` when the MATCH
        expression is refused (where `sqlite3` raises `OperationalError`)."""
        return self._rows(self.q_search, edicion, escaped, limit, True)

    def places(self, str edicion, str escaped, long limit):
        """The same rows, in the same order, without the text: `(rowid, cita)`."""
        return self._rows(self.q_places, edicion, escaped, limit, False)

    cdef list _rows(self, sqlite3_stmt *st, str edicion, str escaped, long limit, bint text):
        cdef bytes e = edicion.encode('utf-8'), q = escaped.encode('utf-8')
        cdef list out = []
        cdef int rc, first = 1
        sqlite3_bind_text(st, 1, e, len(e), SQLITE_TRANSIENT)
        sqlite3_bind_text(st, 2, q, len(q), SQLITE_TRANSIENT)
        sqlite3_bind_int64(st, 3, limit)
        try:
            while True:
                rc = sqlite3_step(st)
                if rc == SQLITE_ROW:
                    out.append((_value(st, 0), _value(st, 1), _value(st, 2)) if text
                               else (_value(st, 0), _value(st, 1)))
                    first = 0
                elif rc == SQLITE_DONE:
                    return out
                elif first and rc == SQLITE_ERROR:
                    return []
                else:
                    raise RuntimeError(sqlite3_errmsg(self.db).decode())
        finally:
            sqlite3_reset(st)
            sqlite3_clear_bindings(st)

    def neighbors(self, str edicion, int64_t a, int64_t b):
        cdef bytes e = edicion.encode('utf-8')
        cdef sqlite3_stmt *st = self.q_neighbors
        cdef list out = []
        cdef int rc
        sqlite3_bind_int64(st, 1, a)
        sqlite3_bind_int64(st, 2, b)
        sqlite3_bind_text(st, 3, e, len(e), SQLITE_TRANSIENT)
        try:
            while True:
                rc = sqlite3_step(st)
                if rc == SQLITE_ROW:
                    out.append(_value(st, 0))
                elif rc == SQLITE_DONE:
                    return out
                else:
                    raise RuntimeError(sqlite3_errmsg(self.db).decode())
        finally:
            sqlite3_reset(st)
            sqlite3_clear_bindings(st)


# ------------------------------------------------------------------ the expansion's own data
cdef class Zone:
    """`expansion.Zone`: a stretch of text that is NOT printed there, from word `desde` to word
    `hasta` of the expanded text, brought from `source`."""
    cdef readonly int32_t desde, hasta
    cdef readonly object source

    def __cinit__(self, int32_t desde, int32_t hasta, source):
        self.desde = desde
        self.hasta = hasta
        self.source = source

    def __eq__(self, other):
        if not isinstance(other, Zone):
            return NotImplemented
        return (self.desde == (<Zone>other).desde and self.hasta == (<Zone>other).hasta
                and self.source == (<Zone>other).source)

    def __hash__(self):
        return hash((self.desde, self.hasta, self.source))

    def __repr__(self):
        return f'Zone(desde={self.desde}, hasta={self.hasta}, source={self.source!r})'

    def __str__(self):
        return f'{self.desde}-{self.hasta} ← {self.source}'

    def __reduce__(self):
        return (Zone, (self.desde, self.hasta, self.source))


cdef class Written:
    """The text `expansion.expand` writes piece by piece, in one C buffer: each run of white space
    is one space, none at the ends, and `words` says at any moment how many words there are. The
    Python joined and split all that was written at every mark."""
    cdef Py_UCS4 *p
    cdef Py_ssize_t n, cap
    cdef readonly Py_ssize_t words
    cdef bint within              # is the last character written part of a word?

    def __cinit__(self, Py_ssize_t room=256):
        self.cap = room if room > 16 else 16
        self.p = <Py_UCS4 *>PyMem_Malloc(self.cap * sizeof(Py_UCS4))
        if self.p is NULL:
            raise MemoryError()
        self.n = self.words = 0
        self.within = False

    def __dealloc__(self):
        PyMem_Free(self.p)

    def add(self, str t not None, Py_ssize_t a=0, Py_ssize_t b=-1):
        """The characters of `t` from `a` to `b` (to its end when -1)."""
        cdef Py_ssize_t size = PyUnicode_GET_LENGTH(t), i, need
        cdef Py_UCS4 c
        cdef Py_UCS4 *q
        if b < 0 or b > size:
            b = size
        need = self.n + 2 * (b - a) + 1
        if need > self.cap:
            if need < 2 * self.cap:
                need = 2 * self.cap
            q = <Py_UCS4 *>PyMem_Realloc(self.p, need * sizeof(Py_UCS4))
            if q is NULL:
                raise MemoryError()
            self.p = q
            self.cap = need
        for i in range(a, b):
            c = PyUnicode_READ_CHAR(t, i)
            if Py_UNICODE_ISSPACE(c):
                self.within = False
                continue
            if not self.within:
                if self.words:
                    self.p[self.n] = u' '
                    self.n += 1
                self.words += 1
                self.within = True
            self.p[self.n] = c
            self.n += 1

    def cut(self):
        """What comes next begins a word of its own."""
        self.within = False

    def text(self):
        return PyUnicode_FromKindAndData(PyUnicode_4BYTE_KIND, self.p, self.n)


cdef class Library:
    """The pages of the canon the expansion searches, as codes: each passage once, `int32_t` after
    `int32_t`, with one vocabulary for all. When there are more than `most` passages, or the
    vocabulary passes `forms` words, everything is let go and it starts again."""
    cdef Codebook book
    cdef dict kept
    cdef Py_ssize_t most, forms

    def __cinit__(self, Py_ssize_t most=8192, Py_ssize_t forms=400000):
        self.book = Codebook()
        self.kept = {}
        self.most = most
        self.forms = forms

    def passage(self, key, bring):
        """The codes of the words of `bring()`, asked for only the first time."""
        cdef object got = self.kept.get(key)
        if got is None:
            text = bring()
            if len(self.kept) >= self.most or len(self.book) >= self.forms:
                self.book = Codebook()
                self.kept = {}
            got = self.book.encode_c(words((text or '').lower()))
            self.kept[key] = got
        return got

    def between(self, Ints page, list key, list tails, Py_ssize_t limit):
        """What `expansion.search_passage` does with a find: the words after `key` up to the first
        of `tails` (`(shifted, three words)`) that appears no more than `limit` words from it.
        `None` when it cannot be cut so, or there is nothing between."""
        cdef Ints k = self.book.known(key), t
        cdef Py_ssize_t at, startup, j, end = -1, shifted
        if k is None:
            return None
        at = ints_find(page.p, page.n, k.p, k.n, 0)
        if at < 0:
            return None
        startup = at + k.n
        for shifted, tail in tails:
            t = self.book.known(tail)
            if t is None:
                continue
            j = ints_find(page.p, page.n, t.p, t.n, startup)
            if 0 <= j and j - at <= limit:
                end = j - shifted if j - shifted > startup else startup
                break
        if end < 0:
            return None
        return self.book.decode(page.view(startup, end))


def stretches(list zones, Ints places):
    """`expansion.spans_in_base`'s last step: where the words of each zone fall in the base, from
    the first to the last, of the zones with three or more words that fall in it; sorted, each
    once."""
    cdef Zone z
    cdef Py_ssize_t i, top
    cdef int32_t low, high, x
    cdef int found
    cdef set out = set()
    for z in zones:
        top = z.hasta + 1
        if top > places.n:
            top = places.n
        found = low = high = 0
        for i in range(z.desde, top):
            x = places.p[i]
            if x < 0:
                continue
            if found == 0:
                low = high = x
            elif x < low:
                low = x
            elif x > high:
                high = x
            found += 1
        if found >= 3:
            out.add((low, high))
    return sorted(out)


cdef class Expansion:
    """`expansion.Expansion`: the text with its peyyāla opened, and which part is borrowed."""
    cdef public object texto
    cdef public list zones
    cdef public Py_ssize_t unopened          # marks not expanded, including the nested ones
    cdef public Py_ssize_t own_unopened      # only those of the text that was asked to be expanded

    def __init__(self, texto, zones=None, Py_ssize_t unopened=0, Py_ssize_t own_unopened=0):
        self.texto = texto
        self.zones = [] if zones is None else zones
        self.unopened = unopened
        self.own_unopened = own_unopened

    def is_borrowed(self, Py_ssize_t i):
        """Does word `i` of the expanded text come from elsewhere?"""
        cdef Zone z
        for z in self.zones:
            if z.desde <= i <= z.hasta:
                return True
        return False

    @property
    def words(self):
        return self.texto.split()

    def __eq__(self, other):
        if not isinstance(other, Expansion):
            return NotImplemented
        return ((self.texto, self.zones, self.unopened, self.own_unopened)
                == (other.texto, other.zones, other.unopened, other.own_unopened))

    __hash__ = None

    def __str__(self):
        return (f'{len(self.words)} palabras, {len(self.zones)} zonas '
                f'prestadas, {self.unopened} marcas sin abrir')

    def __reduce__(self):
        return (Expansion, (self.texto, self.zones, self.unopened, self.own_unopened))
