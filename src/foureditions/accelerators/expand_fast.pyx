# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""The expansion's search for a written passage, in C (`PLAN-cython-colacion.md`, phase 5).

- `index_of(where, what, start)`: `expansion._index`, the first position from `start` where the
  word list `what` stands whole in `where` (or -1). The Python version sliced and compared a
  list at every position.
- `words(text)`: `expansion._words` without the lowering — the runs of `[^\\W\\d_]+` (a
  character that is alphanumeric, not a decimal digit and not `_`, as `re` decides it).
- `Fts`: the two queries of `index.search` and `index.neighbors` through SQLite's own C API,
  on a read-only connection to the same database; the same statements, the same library.
"""
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH, PyUnicode_Substring
from libc.stdint cimport int64_t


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

    def __cinit__(self, str path):
        self.db = NULL
        self.q_search = NULL
        self.q_neighbors = NULL
        cdef bytes p = path.encode('utf-8')
        if sqlite3_open_v2(p, &self.db, SQLITE_OPEN_READONLY, NULL) != SQLITE_OK:
            msg = sqlite3_errmsg(self.db).decode() if self.db else 'sin memoria'
            raise RuntimeError(f'no se abre el índice FTS5: {msg}')
        if sqlite3_prepare_v2(self.db,
                b'SELECT rowid, cita, texto FROM trozos WHERE edicion=? AND '
                b'trozos MATCH ? LIMIT ?', -1, &self.q_search, NULL) != SQLITE_OK or \
           sqlite3_prepare_v2(self.db,
                b'SELECT texto FROM trozos WHERE rowid BETWEEN ? AND ? AND edicion=? '
                b'ORDER BY rowid', -1, &self.q_neighbors, NULL) != SQLITE_OK:
            raise RuntimeError(sqlite3_errmsg(self.db).decode())

    def __dealloc__(self):
        sqlite3_finalize(self.q_search)
        sqlite3_finalize(self.q_neighbors)
        if self.db != NULL:
            sqlite3_close_v2(self.db)

    def search(self, str edicion, str escaped, long limit):
        """`index.search`'s query: rows `(rowid, cita, texto)`; `[]` when the MATCH
        expression is refused (where `sqlite3` raises `OperationalError`)."""
        cdef bytes e = edicion.encode('utf-8'), q = escaped.encode('utf-8')
        cdef sqlite3_stmt *st = self.q_search
        cdef list out = []
        cdef int rc, first = 1
        sqlite3_bind_text(st, 1, e, len(e), SQLITE_TRANSIENT)
        sqlite3_bind_text(st, 2, q, len(q), SQLITE_TRANSIENT)
        sqlite3_bind_int64(st, 3, limit)
        try:
            while True:
                rc = sqlite3_step(st)
                if rc == SQLITE_ROW:
                    out.append((_value(st, 0), _value(st, 1), _value(st, 2)))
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
