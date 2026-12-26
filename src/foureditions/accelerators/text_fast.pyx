# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""The words and texts of the collation as C types (Jorge, 2026-12-26: «llevar las estructuras de
datos implicadas en todo el proceso de colación de Python a C-Cython»).

`Word` and `Text` are what `alignment/collate.py` had as classes over `str`: a word that knows
which word of which sheet it was read from, and a text that keeps its words. Same names, same
arguments, same equality and hash as their text. What changes is where the data is: the origin of
a word is two fields of its own C structure (the sheet and the number) and not a tuple with a
tuple inside, made for every word; it is given as a tuple only to whoever asks (`origin`). They
hold nothing that can point back to them, so the garbage collector does not follow them.

`table_rows` is the collation table from beginning to end: the texts, their tokens as arrays of
codes, CollateX's alignment (`collatex_fast.columns`) and the rows, without a `dict` per word."""
cimport cython
from cpython.object cimport PyObject, PyTypeObject
from cpython.unicode cimport PyUnicode_GET_LENGTH, PyUnicode_READ_CHAR
from libc.stdint cimport int32_t

from foureditions.accelerators.ids_fast cimport Ids
from foureditions.accelerators.ints_fast cimport Ints, ints_new
from foureditions.accelerators import collatex_fast

cdef extern from "Python.h":
    ctypedef PyObject *(*newfunc)(PyTypeObject *, PyObject *, PyObject *) except NULL
    ctypedef struct _Type "PyTypeObject":
        newfunc tp_new
    void PyType_Modified(PyTypeObject *)
    bint Py_UNICODE_ISALNUM(Py_UCS4 ch)
    bint Py_UNICODE_ISSPACE(Py_UCS4 ch)
    void cython_decref "Py_DECREF"(object o)
    void cython_incref "Py_INCREF"(object o)


# ------------------------------------------------------------------ a word
@cython.no_gc
cdef class Word(str):
    """A witness word that knows where it comes from: `origin` is the tuple of
    sheet addresses `(ref, ordinal)` it was read from —one for a word of the
    module, several when the preparation joined words, empty when no sheet
    word could be assigned (counted, never guessed). Equal and hashed as its
    text, so every comparison of the collation is unchanged."""

    @property
    def origin(self):
        return origin_c(self)

    @origin.setter
    def origin(self, value):
        _set_origin(self, tuple(value))

    def __reduce__(self):
        return (Word, (str(self), origin_c(self)))


cdef int _set_origin(Word w, tuple origin) except -1:
    cdef object one
    w.ref = None
    w.ordinal = 0
    w.more = None
    if len(origin) == 1:
        one = origin[0]
        if type(one) is tuple and len(<tuple>one) == 2 and (<tuple>one)[0] is not None \
                and type((<tuple>one)[1]) is int and 0 <= (<tuple>one)[1] < 2147483647:
            w.ref = (<tuple>one)[0]
            w.ordinal = (<tuple>one)[1]
            return 0
    if len(origin):
        w.more = origin
    return 0


cdef tuple origin_c(object w):
    """The origins of a word; none, when it is a plain `str`."""
    cdef Word x
    if isinstance(w, Word):
        x = <Word>w
        if x.ref is not None:
            return ((x.ref, x.ordinal),)
        return x.more if x.more is not None else ()
    return getattr(w, 'origin', ())


def origin_of(w):
    return origin_c(w)


# The `tp_new` Cython writes hands every argument to `str`, which would read the origin as an
# encoding. These take their own arguments and hand it only the text.
cdef newfunc _new_word_of_str = (<_Type *>Word).tp_new
cdef newfunc _new_text_of_str = (<_Type *>Text).tp_new


cdef Word word_new(object text):
    """`Word(text)`: without origin."""
    cdef tuple a = (text,)
    cdef PyObject *o = _new_word_of_str(<PyTypeObject *>Word, <PyObject *>a, NULL)
    cdef object w = <object>o
    cython_decref(w)
    return <Word>w


cdef Word word_like(object text, object source):
    """A word with that text and the origins of `source` (a word, or None)."""
    cdef Word w = word_new(text), s
    if source is None:
        return w
    if isinstance(source, Word):
        s = <Word>source
        w.ref = s.ref
        w.ordinal = s.ordinal
        w.more = s.more
    else:
        _set_origin(w, tuple(getattr(source, 'origin', ())))
    return w


def _word_args(text, origin=()):
    return text, origin


cdef PyObject *_word_tp_new(PyTypeObject *t, PyObject *args, PyObject *kwds) except NULL:
    cdef object text, origin, w
    if kwds is NULL and len(<tuple>args) == 2:
        text, origin = (<tuple>args)[0], (<tuple>args)[1]
    elif kwds is NULL and len(<tuple>args) == 1:
        text, origin = (<tuple>args)[0], ()
    elif kwds is NULL:
        text, origin = _word_args(*(<object>args))
    else:
        text, origin = _word_args(*(<object>args), **(<object>kwds))
    cdef tuple a = (text,)
    cdef PyObject *o = _new_word_of_str(t, <PyObject *>a, NULL)
    w = <object>o
    cython_decref(w)
    _set_origin(<Word>w, tuple(origin))
    cython_incref(w)
    return <PyObject *>w


# ------------------------------------------------------------------ a text
@cython.no_gc
cdef class Text(str):
    """A whitespace-joined text whose words keep their origins: `split()`
    without arguments returns the `Word` list it was built from. As a string
    it is exactly `' '.join(words)`, so nothing that reads it as text changes."""

    def split(self, sep=None, maxsplit=-1):
        if sep is None and maxsplit == -1:
            return list(self.words)
        return str.split(self, sep, maxsplit)

    def __reduce__(self):
        return (Text, (list(self.words),))


cdef Text text_new(list words):
    """A text of words that are already `Word` and not empty."""
    cdef tuple a = (' '.join(words),)
    cdef PyObject *o = _new_text_of_str(<PyTypeObject *>Text, <PyObject *>a, NULL)
    cdef object t = <object>o
    cython_decref(t)
    (<Text>t).words = tuple(words)
    return <Text>t


cdef list _as_words(object words):
    cdef list out = []
    for w in words:
        if isinstance(w, Word):
            if PyUnicode_GET_LENGTH(w):
                out.append(w)
        elif w != '':
            out.append(word_new(w))
    return out


def _text_args(words):
    return words


cdef PyObject *_text_tp_new(PyTypeObject *t, PyObject *args, PyObject *kwds) except NULL:
    cdef object words, x
    if kwds is NULL:
        words = _text_args(*(<object>args))
    else:
        words = _text_args(*(<object>args), **(<object>kwds))
    cdef list ws = _as_words(words)
    cdef tuple a = (' '.join(ws),)
    cdef PyObject *o = _new_text_of_str(t, <PyObject *>a, NULL)
    x = <object>o
    cython_decref(x)
    (<Text>x).words = tuple(ws)
    cython_incref(x)
    return <PyObject *>x


(<_Type *>Word).tp_new = _word_tp_new
(<_Type *>Text).tp_new = _text_tp_new
PyType_Modified(<PyTypeObject *>Word)
PyType_Modified(<PyTypeObject *>Text)


# ------------------------------------------------------------------ made of others
def wjoin(group, text=None):
    """One word made of several: the text (by default their concatenation)
    with the union of their origins, in order."""
    cdef Word w = word_new(''.join(group) if text is None else text)
    cdef list all_ = []
    for x in group:
        all_.extend(origin_c(x))
    _set_origin(w, tuple(all_))
    return w


def wsplit(text, source):
    """Pieces of `text` (space-separated), each carrying the whole origin of
    the word they were cut from."""
    cdef list out = []
    for x in text.split():
        out.append(word_like(x, source))
    return out


def tjoin(cells):
    """`' '.join(cells)` keeping the words' origins."""
    cdef list out = []
    for c in cells:
        if not c:
            continue
        if isinstance(c, Text):
            out.extend((<Text>c).words)
        else:
            out.extend(_as_words(c.split()))
    return text_new(out)


# ------------------------------------------------------------------ the table
cdef inline bint _w(Py_UCS4 c) noexcept:
    return Py_UNICODE_ISALNUM(c) or c == u'_'


cdef int _cut(str t, object source, list forms, list pieces) except -1:
    """CollateX's tokens of `t` (`\\w+\\s*|\\W+`): `forms`, without the space behind, which is
    what is compared; `pieces`, the word each one leaves in its cell, or None if it is only
    space."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(t), i = 0, j
    cdef str form, piece
    while i < n:
        j = i
        if _w(PyUnicode_READ_CHAR(t, i)):
            while j < n and _w(PyUnicode_READ_CHAR(t, j)):
                j += 1
            while j < n and Py_UNICODE_ISSPACE(PyUnicode_READ_CHAR(t, j)):
                j += 1
        else:
            while j < n and not _w(PyUnicode_READ_CHAR(t, j)):
                j += 1
        form = t[i:j].rstrip()
        piece = form.lstrip()
        forms.append(form)
        pieces.append(word_like(piece, source) if piece else None)
        i = j
    return 0


cdef bint _whole(str t) noexcept:
    """Is it one token: only letters, digits and `_`?"""
    cdef Py_ssize_t i, n = PyUnicode_GET_LENGTH(t)
    for i in range(n):
        if not _w(PyUnicode_READ_CHAR(t, i)):
            return False
    return n > 0


def table_rows(str base_txt not None, list texts not None):
    """The rows of the CollateX table of the base and those texts: per column, the cell of each
    one (`Text`, or `''` where it reads nothing). `None` when one of them has no words: what
    CollateX does then, it does itself."""
    cdef list every = [], pieces = [], forms, mine, rows, row, cells
    cdef Ints starts = ints_new(len(texts) + 1), lengths = ints_new(len(texts) + 1), s, col
    cdef Py_ssize_t k, i, j, n, W = len(texts) + 1, columns
    cdef object text, w, piece
    cdef str plain
    for k in range(W):
        forms, mine = [], []
        if k == 0:
            _cut(base_txt, None, forms, mine)
        else:
            text = texts[k - 1]
            for w in text.split():
                plain = str(w)
                if _whole(plain):
                    forms.append(plain)
                    mine.append(w if isinstance(w, Word) else word_new(plain))
                else:
                    _cut(plain + ' ', w, forms, mine)
        if not forms:
            return None
        starts.p[k] = <int32_t>len(every)
        lengths.p[k] = <int32_t>len(forms)
        every.extend(forms)
        every.append('$' + str(k))
        pieces.append(mine)
    every.pop()
    cdef Ids number = Ids()          # each token by the place of its text in alphabetical order
    n = len(every)
    s = ints_new(n)
    for i in range(n):
        s.p[i] = number.code(every[i])
    cdef Ints place = ints_new(number.many)
    i = 0
    for w in sorted(number.forms()):
        i += 1
        place.p[number.find(w)] = <int32_t>i
    for i in range(n):
        s.p[i] = place.p[s.p[i]]
    columns, cols = collatex_fast.columns(s, number.many, starts, lengths)
    rows = [[''] * W for _ in range(columns)]
    for k in range(W):
        col = cols[k]
        mine = pieces[k]
        n = col.n
        i = 0
        while i < n:
            j = i
            cells = []
            while j < n and col.p[j] == col.p[i]:
                piece = mine[j]
                if piece is not None:
                    cells.append(piece)
                j += 1
            row = rows[col.p[i]]
            row[k] = text_new(cells)
            i = j
    return rows
