# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""colony_fast -- the walk of the swarm, in C, over the integer codes of
`colony.Codes` (phase 5 of `PLAN-cython.md`, and the generation of
`PLAN-generacion.md`).

**What it replaces.** The three functions of `colony.py` that compare word by word while
the ants walk: `_code_agreement` (how many of the next WINDOW words coincide),
`_short_step` (the shortest resynchronisation while walking) and `_rejoin` (where the
ant returns after a stop). Measured (`PLAN-cython.md` §4ter): what costs is not the
comparison -- 132 ns --, it is the return to the interpreter between calls, so the three
live in the same compiled object and call one another in C, not in Python.

**And `_rejoin` does not enumerate: it generates** (Jorge, 2026-10-07: «el problema de
fondo no es el filtro, es que la generación es indiscriminada»; `PLAN-generacion.md`).
Instead of scoring every position of the base, it walks the ant's window and asks an
index -- built once per ant, here in CSR format: `base_start[code]` and
`base_positions[]` -- where each word and each junction appears. It is exact, not a
heuristic: the proof and the property test are in `colony._candidates` and in
`test_colmena.py`, and this is the same generation, in C.

**What it does NOT do**: decide anything that `colony.py` had not already decided.
`Walk` is the same arithmetic, with the same guards and the same ties (it keeps the
FIRST candidate that beats the best, never a later one that merely equals it, and the
candidates are traversed in ascending order so that this remains true); `colony.py`
continues to build the ants, keep the books (`Memory`, `Stop`, `sin_cerrar`) and decide
when to call. Without the compiled `.so`, or without requesting it
(`FOUREDITIONS_COLMENA=c`), everything runs exactly as it ran before this phase.

**The codes and the index are precomputed once per ant**, in `colony.encode`: one per
canonical form, one more for each junction of two consecutive words (`jb` for the base,
`jh` for the ant), and the inverse index of both (`indice_base`, `indice_juntas`).
Precomputing the WHOLE junctions, instead of only those that the lazy search touched,
does not change what compares equal: equality is decided by the canonical form, not by
the order in which a code was requested.
"""
from libc.stdlib cimport free, malloc, qsort


cdef int _cmp_int(const void *a, const void *b) noexcept nogil:
    return (<int *>a)[0] - (<int *>b)[0]


cdef class Walk:
    """The walk of one ant against the base, in integer arithmetic.

    It is built once per ant (`colony.encode`), with its codes, those of its
    junctions, and the inverse index of both already computed. Each method that
    `colony.py` calls is a C call from start to finish, with no reconversion of lists
    in between.
    """
    cdef int *cb
    cdef int *jb
    cdef int *ch
    cdef int *jh
    cdef unsigned char *initial
    cdef int len_base, len_jb, len_h, len_jh
    cdef bint abbreviates
    cdef int window, lookahead
    # The index, in CSR: `base_start[c]..base_start[c+1]` are the positions of
    # `base_positions` where the code `c` appears in the base (as a word); likewise for
    # `junction_start`/`junction_positions`, over `jb`. `vocab` is how many distinct
    # codes there are in all -- the size of `*_start`, one more than the maximum code --.
    cdef int vocab
    cdef int *base_start
    cdef int *base_positions
    cdef int *junction_start
    cdef int *junction_positions
    # The stamp avoids duplicates without traversing `len_base` to clear it on each
    # call: it is compared against `mark`, which grows once per rejoin.
    cdef int *stamp
    cdef int *candidates
    cdef int mark

    def __cinit__(self, list cb, list jb, list ch, list jh, bytes initial,
                  bint abbreviates, int window, int lookahead, int vocab):
        cdef int i, c
        self.len_base = len(cb)
        self.len_jb = len(jb)
        self.len_h = len(ch)
        self.len_jh = len(jh)
        self.abbreviates = abbreviates
        self.window = window
        self.lookahead = lookahead
        self.vocab = vocab
        self.mark = 0
        self.cb = <int *>malloc((self.len_base or 1) * sizeof(int))
        self.jb = <int *>malloc((self.len_jb or 1) * sizeof(int))
        self.ch = <int *>malloc((self.len_h or 1) * sizeof(int))
        self.jh = <int *>malloc((self.len_jh or 1) * sizeof(int))
        self.initial = <unsigned char *>malloc((self.len_h or 1) * sizeof(unsigned char))
        self.base_start = <int *>malloc((vocab + 1) * sizeof(int))
        self.base_positions = <int *>malloc((self.len_base or 1) * sizeof(int))
        self.junction_start = <int *>malloc((vocab + 1) * sizeof(int))
        self.junction_positions = <int *>malloc((self.len_jb or 1) * sizeof(int))
        self.stamp = <int *>malloc((self.len_base or 1) * sizeof(int))
        self.candidates = <int *>malloc((self.len_base or 1) * sizeof(int))
        if not (self.cb and self.jb and self.ch and self.jh and self.initial
                and self.base_start and self.base_positions
                and self.junction_start and self.junction_positions
                and self.stamp and self.candidates):
            self.__dealloc__()
            raise MemoryError('no hay memoria para el paseo de la colmena')
        for i in range(self.len_base):
            self.cb[i] = cb[i]
        for i in range(self.len_jb):
            self.jb[i] = jb[i]
        for i in range(self.len_h):
            self.ch[i] = ch[i]
            self.initial[i] = initial[i]
        for i in range(self.len_jh):
            self.jh[i] = jh[i]
        for i in range(self.len_base):
            self.stamp[i] = -1
        self._csr(self.cb, self.len_base, self.base_start, self.base_positions)
        self._csr(self.jb, self.len_jb, self.junction_start, self.junction_positions)

    cdef void _csr(self, int *codes, int n, int *start, int *positions) except *:
        """Builds the inverse index of `codes` (length `n`) in CSR format.

        Count per code, prefix sums, and filling in order: this way `positions`
        remains ascending within each code without having to sort afterwards.
        """
        cdef int i, c
        for c in range(self.vocab + 1):
            start[c] = 0
        for i in range(n):
            start[codes[i] + 1] += 1
        for c in range(1, self.vocab + 1):
            start[c] += start[c - 1]
        # `cursor` is temporary storage for the next free slot of each code -- one more
        # array, of the size of `vocab`.
        cdef int *cursor = <int *>malloc((self.vocab or 1) * sizeof(int))
        if not cursor:
            raise MemoryError('no hay memoria para el índice del paseo')
        for c in range(self.vocab):
            cursor[c] = start[c]
        for i in range(n):
            c = codes[i]
            positions[cursor[c]] = i
            cursor[c] += 1
        free(cursor)

    def __dealloc__(self):
        free(self.cb); free(self.jb); free(self.ch); free(self.jh)
        free(self.initial)
        free(self.base_start); free(self.base_positions)
        free(self.junction_start); free(self.junction_positions)
        free(self.stamp); free(self.candidates)

    cdef int _agreement(self, int b, int h):
        """How many of the next `window` words read the same, by code."""
        cdef int n = 0, k = 0, j = 0
        cdef int x, y
        while k < self.window:
            if b + k >= self.len_base or h + j >= self.len_h:
                break
            if self.abbreviates and self.initial[h + j]:
                j += 1                  # its initial counts neither for nor against
                continue
            x = self.cb[b + k]
            y = self.ch[h + j]
            if x == y:
                n += 1; k += 1; j += 1
            elif b + k + 1 < self.len_base and self.jb[b + k] == y:
                n += 1; k += 2; j += 1  # the base splits what the ant joins
            elif h + j + 1 < self.len_h and x == self.jh[h + j]:
                n += 1; k += 1; j += 2  # and the other way round
            else:
                k += 1; j += 1
        return n

    def agreement(self, int b, int h):
        """`colony._code_agreement`, in C."""
        return self._agreement(b, h)

    cdef bint _equal(self, int i, int j):
        return 0 <= i < self.len_base and 0 <= j < self.len_h and self.cb[i] == self.ch[j]

    def short_step(self, int b, int cursor, int limit):
        """`colony._short_step`, in C: `(advance of the base, advance of the ant)`."""
        cdef int bound = limit if limit < self.len_h else self.len_h
        cdef int d
        for d in range(1, self.lookahead + 1):
            if b + d < self.len_base and self._equal(b + d, cursor):
                if d <= 1 or (cursor + 1 < bound and self._equal(b + d + 1, cursor + 1)):
                    return (d, 0)
            if cursor + d < bound and self._equal(b, cursor + d):
                if d <= 1 or (b + 1 < self.len_base and self._equal(b + 1, cursor + d + 1)):
                    return (0, d)
        return (1, 1)

    cdef void _short(self, int b, int cursor, int limit, int *db, int *dh):
        cdef int bound = limit if limit < self.len_h else self.len_h
        cdef int d
        for d in range(1, self.lookahead + 1):
            if b + d < self.len_base and self._equal(b + d, cursor):
                if d <= 1 or (cursor + 1 < bound and self._equal(b + d + 1, cursor + 1)):
                    db[0] = d; dh[0] = 0
                    return
            if cursor + d < bound and self._equal(b, cursor + d):
                if d <= 1 or (b + 1 < self.len_base and self._equal(b + 1, cursor + d + 1)):
                    db[0] = 0; dh[0] = d
                    return
        db[0] = 1; dh[0] = 1

    def walk_to(self, int b, int cursor, int stop):
        """The walk up to `stop` (`colony.spans`, and `colony._end_in_short` with `stop` the end
        of the piece): both advance while they read the same, and a disagreement is passed by
        the shortest resynchronisation. Returns `(b, cursor)` where it stopped (phase 5 of
        `PLAN-cython-colacion.md`: the loop no longer goes back to Python at every word)."""
        cdef int db, dh
        while cursor < stop and b < self.len_base:
            if self.cb[b] == self.ch[cursor]:
                b += 1
                cursor += 1
                continue
            self._short(b, cursor, stop, &db, &dh)
            b += db
            cursor += dh
        return b, cursor

    cdef int _add(self, int b, int start, int *ncand):
        """One more candidate, if it falls within range and had not been seen already."""
        if start <= b < self.len_base and self.stamp[b] != self.mark:
            self.stamp[b] = self.mark
            self.candidates[ncand[0]] = b
            ncand[0] += 1
        return 0

    cdef int _generate(self, int h_pos, int start):
        """The candidates of the rejoin, generated from the index -- see
        `colony._candidates`, which holds the proof that this is exact.
        Returns how many there are; they are left in `self.candidates[0:n]`, ascending."""
        self.mark += 1
        cdef int ncand = 0
        cdef int s = 0, j = h_pos, k, idx, c
        while j < self.len_h:
            k = (j - h_pos) - s
            if k >= self.window:
                break
            if self.abbreviates and self.initial[j]:
                s += 1
                j += 1
                continue
            c = self.ch[j]                      # word j among the words of the base
            for idx in range(self.base_start[c], self.base_start[c + 1]):
                self._add(self.base_positions[idx] - k, start, &ncand)
            for idx in range(self.junction_start[c], self.junction_start[c + 1]):
                self._add(self.junction_positions[idx] - k, start, &ncand)
            if j < self.len_jh:
                c = self.jh[j]                  # junction j among the words of the base
                for idx in range(self.base_start[c], self.base_start[c + 1]):
                    self._add(self.base_positions[idx] - k, start, &ncand)
            j += 1
        qsort(self.candidates, ncand, sizeof(int), _cmp_int)
        return ncand

    def rejoin(self, int from_, int stop, int floor):
        """`colony._rejoin`, in C. `floor = -1` is its `None` (no floor of its own:
        it searches from `from_ + 1`)."""
        if stop >= self.len_h:
            return -1
        cdef int h_pos = stop
        while self.abbreviates and h_pos < self.len_h and self.initial[h_pos]:
            h_pos += 1                  # its initials are the anchor of nothing
        cdef int best = -1
        cdef int best_n = self._agreement(from_, h_pos)
        cdef int start = from_ + 1 if floor < 0 else floor
        cdef int n = self._generate(h_pos, start)
        cdef int i, b, points
        for i in range(n):
            b = self.candidates[i]
            if b == from_:
                continue                # staying put already scores above
            points = self._agreement(b, h_pos)
            if points > best_n:
                best = b
                best_n = points
        cdef int minimum = self.len_h - h_pos
        if minimum > 3:
            minimum = 3
        if minimum < 0:
            minimum = 0
        return best if (best_n >= minimum and best_n > 0) else -1


def encode(list base, list words, canonical):
    """`colony.encode`'s codes, in one C loop (`PLAN-cython-colacion.md`, phase 5).

    One code per canonical form (`canonical` is `collate.canonical_sandhi`), asked for by the
    text as is, in the original's order: the base's words, the ant's, the base's junctions,
    the ant's. Returns `(cb, ch, jb, jh, initial, por_texto, by_form)`, `initial` as bytes
    (`colony._is_initial`: one character, alphabetic)."""
    cdef dict por_texto = {}, by_form = {}
    cdef Py_ssize_t i, nb = len(base), nh = len(words)
    cdef list cb = [None] * nb, ch = [None] * nh
    cdef list jb = [None] * (nb - 1 if nb else 0), jh = [None] * (nh - 1 if nh else 0)
    cdef object t, c, f
    cdef bytearray initial = bytearray(nh)

    def code(t):
        c = por_texto.get(t)
        if c is None:
            f = canonical(t)
            c = by_form.get(f)
            if c is None:
                c = len(by_form)
                by_form[f] = c
            por_texto[t] = c
        return c

    for i in range(nb):
        cb[i] = code(base[i])
    for i in range(nh):
        t = words[i]
        ch[i] = code(t)
        if len(t) == 1 and t.isalpha():
            initial[i] = 1
    for i in range(nb - 1):
        jb[i] = code(base[i] + base[i + 1])
    for i in range(nh - 1):
        jh[i] = code(words[i] + words[i + 1])
    return cb, ch, jb, jh, bytes(initial), por_texto, by_form
