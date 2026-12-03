# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""Rows and variants of the collation, in C (`PLAN-cython-colacion.md`, phase 6).

- `windows(lemmas, readings, minimum)`: the windows of `collate.transposed` for one run of one
  witness. Each entry comes as two tuples of integer codes (one per canonical form); a window
  `[a, b)` is a transposition when its lemma codes and its reading codes are the same multiset in
  another order and number at least `minimum`. The Python version re-sorted both lists for every
  window; here the difference of the two multisets is kept as the window shrinks.
- `cells(column, words, Word, Text)`: `collate._cell` for the cells of one row of the table.
"""
from libc.stdlib cimport calloc, free, malloc


def windows(list lemmas, list readings, int minimum, int ncodes):
    """`[(a, b - 1), ...]` in run positions, chosen as `collate.transposed` chooses them: from
    each `a`, the longest window that qualifies, then on from its end; otherwise `a + 1`."""
    cdef int r = len(lemmas)
    cdef int *count = <int *>calloc(ncodes + 1, sizeof(int))
    if count == NULL:
        raise MemoryError('no hay memoria para las transposiciones')
    cdef int a, b, k, c, nonzero, total
    cdef tuple t
    cdef list out = []
    try:
        a = 0
        while a < r:
            # the window [a, r): differences lemma - reading per code
            nonzero = 0
            total = 0
            for k in range(a, r):
                t = <tuple>lemmas[k]
                total += len(t)
                for c in t:
                    count[c] += 1
                    if count[c] == 1:
                        nonzero += 1
                    elif count[c] == 0:
                        nonzero -= 1
                for c in <tuple>readings[k]:
                    count[c] -= 1
                    if count[c] == -1:
                        nonzero += 1
                    elif count[c] == 0:
                        nonzero -= 1
            found = -1
            b = r
            while b >= a + minimum:
                if nonzero == 0 and total >= minimum and _differ(lemmas, readings, a, b):
                    found = b
                    break
                # drop entry b - 1
                k = b - 1
                t = <tuple>lemmas[k]
                total -= len(t)
                for c in t:
                    count[c] -= 1
                    if count[c] == 0:
                        nonzero -= 1
                    elif count[c] == -1:
                        nonzero += 1
                for c in <tuple>readings[k]:
                    count[c] += 1
                    if count[c] == 0:
                        nonzero -= 1
                    elif count[c] == 1:
                        nonzero += 1
                b -= 1
            # clear what is left of the window
            for k in range(a, b):
                for c in <tuple>lemmas[k]:
                    count[c] = 0
                for c in <tuple>readings[k]:
                    count[c] = 0
            if found >= 0:
                out.append((a, found - 1))
                a = found
            else:
                a += 1
        return out
    finally:
        free(count)


cdef bint _differ(list lemmas, list readings, int a, int b):
    """`lemmas != lect` for the window: the concatenations differ as sequences."""
    cdef list x = [], y = []
    cdef int k
    for k in range(a, b):
        x.extend(<tuple>lemmas[k])
        y.extend(<tuple>readings[k])
    return x != y


def rows(list columns, list witnesses, dict words_of, Word, Text):
    """`[[collate._cell(c, words_of.get(w)) for c, w in zip(col, witnesses)] for col in
    columns]`: the text of each cell as a `Text` of `Word`s, each word carrying the origin of
    the witness word its token came from (the token's `w`). The same objects as the Python, made
    without running `Word.__new__`/`Text.__new__` frame by frame."""
    cdef list out = [], row, parts, ws
    cdef object col, cell, t, piece, k, words, src, w, o
    cdef Py_ssize_t j, nw = len(witnesses)
    new = str.__new__
    words_by_column = [words_of.get(x) for x in witnesses]
    for col in columns:
        row = []
        j = 0
        for cell in col:
            if j >= nw:
                break
            words = words_by_column[j]
            j += 1
            if not cell:
                row.append('')
                continue
            ws = []
            for t in cell:
                if type(t) is dict or isinstance(t, dict):
                    piece = (<dict>t).get('t', '').strip()
                    k = (<dict>t).get('w')
                else:
                    piece = str(t).strip()
                    k = None
                if not piece:
                    continue
                if words is not None and k is not None and k < len(words):
                    o = getattr(words[k], 'origin', ())
                else:
                    o = ()
                w = new(Word, piece)
                w.origin = tuple(o)
                ws.append(w)
            if ws:
                text = new(Text, ' '.join(ws))
            else:
                text = new(Text, '')
            text.words = tuple(ws)
            row.append(text)
        out.append(row)
    return out
