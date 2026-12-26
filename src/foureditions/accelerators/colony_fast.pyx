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

**The codes and the index are arrays from the start** (Jorge, 2026-12-26: «llevar las estructuras
de datos implicadas en todo el proceso de colación de Python a C-Cython»). `Ground` is the base,
once per unit and shared by its ants: the exact code of each word, that of its canonical form,
that of each junction of two consecutive words, and the inverse index of both. `Walk` is an ant
on that ground: its own words and junctions in the same codes. `spans` and `by_chunks` are the two
walks whole, and what they leave noted (`Memory`, `Stop`, `Ant`) are records of this module; no
list of numbers is made on the way.
Precomputing the WHOLE junctions, instead of only those that the lazy search touched,
does not change what compares equal: equality is decided by the canonical form, not by
the order in which a code was requested.
"""
cimport cython
from libc.stdint cimport int32_t
from libc.stdlib cimport free, malloc, qsort, realloc

from foureditions.accelerators.ids_fast cimport Ids
from foureditions.accelerators.ints_fast cimport Codebook, Ints, ints_new
from foureditions.accelerators.prep_fast import align_codes


# ------------------------------------------------------------------ what an ant brings back
@cython.dataclasses.dataclass(frozen=True)
cdef class Memory:
    """A peyyāla the ant has already passed, with everything it knows of it (`colony.Memory`)."""
    stop: cython.int                  # where it stopped, in its own words
    desde: cython.int                 # first word of the base it does not print
    hasta: cython.int                 # last
    referencia: object = ''           # where it was on stopping (its page, its leaf)
    brought: cython.int = 0           # its own words read so far
    derive: cython.int = 0            # path integration: base walked − its own

    @property
    def skipped(self):
        return self.hasta - self.desde + 1

    def __str__(self):
        where = f' [{self.referencia}]' if self.referencia else ''
        return f'{self.desde}-{self.hasta} ({self.skipped} palabras){where}'


@cython.dataclasses.dataclass(frozen=True)
cdef class Stop:
    """A mark the ant passed and the swarm could NOT close (`colony.Stop`)."""
    stop: cython.int
    cause: object
    referencia: object = ''
    base: cython.int = -1             # where the BASE cursor stayed, or -1

    def __str__(self):
        where = f' [{self.referencia}]' if self.referencia else ''
        near = f' (base {self.base})' if self.base >= 0 else ''
        return f'palabra {self.stop}{where}{near}: {self.cause}'


cdef class Ant:
    """An edition walking its text, with its stops noted (`colony.Ant`, which says what each
    thing is). The stops and the sheet of each word are arrays; the citations, one per sheet."""
    cdef readonly object edicion
    cdef readonly list words
    cdef readonly Ints stops
    cdef readonly bint abbreviate_by_initials, carries_surplus
    cdef Ints sheet                   # per word, its citation in `cites`
    cdef readonly list cites
    cdef readonly list memory, unclosed
    cdef public int entry
    cdef object walk                  # its last walk
    cdef readonly object ground       # and the ground it was on (`Ground`), or None
    cdef public object _codes         # what `colony.encode` keeps, when it walks in Python

    def __init__(self, edicion, words, stops=(), abbreviate_by_initials=False,
                 carries_surplus=False, referencias=()):
        cdef Py_ssize_t i
        cdef dict at = {}
        cdef list each = list(referencias)
        self.edicion = edicion
        self.words = words if type(words) is list else list(words)
        self.stops = stops if isinstance(stops, Ints) else Ints(stops)
        self.abbreviate_by_initials = abbreviate_by_initials
        self.carries_surplus = carries_surplus
        self.cites = []
        self.sheet = ints_new(len(each))
        for i in range(len(each)):
            k = at.get(each[i])
            if k is None:
                k = at[each[i]] = len(self.cites)
                self.cites.append(each[i])
            self.sheet.p[i] = k
        self.memory = []
        self.unclosed = []
        self.entry = 0

    @property
    def referencias(self):
        """Its citation, word by word."""
        return [self.cites[k] for k in self.sheet]

    cpdef object donde(self, Py_ssize_t i):
        """Which of its pages or passages its word `i` falls on."""
        cdef Py_ssize_t n = self.sheet.n
        if not n:
            return ''
        if i > n - 1:
            i = n - 1
        elif i < 0:
            i += n
        return self.cites[self.sheet.p[i]]

    def __len__(self):
        return len(self.words)

    def __str__(self):
        return f'{self.edicion}: {len(self.words)} palabras, {len(self.stops)} paradas'


cdef int _cmp_int(const void *a, const void *b) noexcept nogil:
    return (<int *>a)[0] - (<int *>b)[0]


cdef int _csr(const int32_t *codes, Py_ssize_t n, Py_ssize_t vocab, int **start,
              int **positions) except -1:
    """The inverse index of `codes` in CSR: the places of the code `c` are
    `positions[start[c]:start[c + 1]]`, ascending. Count per code, prefix sums, fill in order."""
    cdef Py_ssize_t i
    cdef int32_t c
    cdef int *cursor = <int *>malloc((vocab + 1) * sizeof(int))
    start[0] = <int *>malloc((vocab + 1) * sizeof(int))
    positions[0] = <int *>malloc((n if n else 1) * sizeof(int))
    if not (cursor and start[0] and positions[0]):
        free(cursor)
        raise MemoryError('no hay memoria para el índice del paseo')
    for i in range(vocab + 1):
        start[0][i] = 0
    for i in range(n):
        start[0][codes[i] + 1] += 1
    for i in range(1, vocab + 1):
        start[0][i] += start[0][i - 1]
    for i in range(vocab):
        cursor[i] = start[0][i]
    for i in range(n):
        c = codes[i]
        positions[0][cursor[c]] = <int>i
        cursor[c] += 1
    free(cursor)
    return 0


cdef class Ground:
    """The base the ants of a unit walk, once for all of them.

    Two numberings: the **exact** code of a word (`Codebook`: same text, same code), which is what
    `collate.align` compares, and that of its **canonical form** (`collate.canonical_sandhi`), which
    is what the walk compares. The second is asked for by the exact one, so a word is canonised
    once in the unit however many times it stands in it."""
    cdef readonly list words
    cdef object canonical
    cdef Codebook book
    cdef Ids by_form, of_text         # canonical forms; texts asked for, and in `form_of` their form
    cdef int32_t *form_of
    cdef Py_ssize_t form_room
    cdef Ints x, c, j                 # each word: exact, canonical; and the junction with the next
    cdef int vocab                    # how many canonical codes the base has: the index ends there
    cdef int *start
    cdef int *positions
    cdef int *junction_start
    cdef int *junction_positions

    def __cinit__(self, list words not None, canonical):
        self.words = words
        self.canonical = canonical
        self.book = Codebook()
        self.by_form = Ids()
        self.of_text = Ids()
        self.x, self.c, self.j = self.code(words)
        self.vocab = <int>self.by_form.many
        _csr(self.c.p, self.c.n, self.vocab, &self.start, &self.positions)
        _csr(self.j.p, self.j.n, self.vocab, &self.junction_start, &self.junction_positions)

    def __dealloc__(self):
        free(self.form_of)
        free(self.start); free(self.positions)
        free(self.junction_start); free(self.junction_positions)

    cdef int32_t _of(self, str t) except -1:
        cdef int32_t k = self.of_text.find(t), c
        cdef int32_t *more
        if k >= 0:
            return self.form_of[k]
        c = self.by_form.code(self.canonical(t))
        if self.of_text.many == self.form_room:
            more = <int32_t *>realloc(self.form_of, (2 * self.form_room + 64) * sizeof(int32_t))
            if more == NULL:
                raise MemoryError()
            self.form_of, self.form_room = more, 2 * self.form_room + 64
        self.form_of[self.of_text.code(t)] = c
        return c

    cdef tuple code(self, list words):
        """The exact codes of `words`, the canonical ones, and those of their junctions."""
        cdef Py_ssize_t i, n = len(words)
        cdef Ints x = self.book.encode_c(words), c = ints_new(n), j = ints_new(n - 1 if n else 0)
        cdef Ids forms = self.book.ids
        for i in range(n):
            c.p[i] = self._of(forms.form(x.p[i]))
        for i in range(n - 1):
            j.p[i] = self._of(forms.form(x.p[i]) + forms.form(x.p[i + 1]))
        return x, c, j


cdef class Walk:
    """The walk of one ant against the base, in integer arithmetic: the arrays of the ground, those
    of the ant, and what the rejoin needs to not try a place twice."""
    cdef readonly Ground ground
    cdef readonly Ints x                # the exact codes of the ant's words
    cdef Ints _c, _j
    cdef const int32_t *cb
    cdef const int32_t *jb
    cdef const int32_t *ch
    cdef const int32_t *jh
    cdef unsigned char *initial
    cdef int len_base, len_h, len_jh
    cdef bint abbreviates
    cdef int window, lookahead
    # The stamp avoids duplicates without traversing `len_base` to clear it on each
    # call: it is compared against `mark`, which grows once per rejoin.
    cdef int *stamp
    cdef int *candidates
    cdef int mark

    def __cinit__(self, Ground ground not None, list words not None, bint abbreviates, int window,
                  int lookahead):
        cdef Py_ssize_t i
        cdef object w
        self.ground = ground
        self.x, self._c, self._j = ground.code(words)
        self.cb, self.jb = ground.c.p, ground.j.p
        self.ch, self.jh = self._c.p, self._j.p
        self.len_base = <int>ground.c.n
        self.len_h = <int>self._c.n
        self.len_jh = <int>self._j.n
        self.abbreviates = abbreviates
        self.window = window
        self.lookahead = lookahead
        self.mark = 0
        self.initial = <unsigned char *>malloc((self.len_h or 1) * sizeof(unsigned char))
        self.stamp = <int *>malloc((self.len_base or 1) * sizeof(int))
        self.candidates = <int *>malloc((self.len_base or 1) * sizeof(int))
        if not (self.initial and self.stamp and self.candidates):
            raise MemoryError('no hay memoria para el paseo de la colmena')
        for i in range(self.len_h):
            w = words[i]
            self.initial[i] = len(w) == 1 and w.isalpha()       # `colony._is_initial`
        for i in range(self.len_base):
            self.stamp[i] = -1

    def __dealloc__(self):
        free(self.initial); free(self.stamp); free(self.candidates)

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

    cdef void _to(self, int *b, int *cursor, int stop):
        """The walk up to `stop`: both advance while they read the same, and a disagreement is
        passed by the shortest resynchronisation. `b` and `cursor` are left where it stopped."""
        cdef int db, dh
        while cursor[0] < stop and b[0] < self.len_base:
            if self.cb[b[0]] == self.ch[cursor[0]]:
                b[0] += 1
                cursor[0] += 1
                continue
            self._short(b[0], cursor[0], stop, &db, &dh)
            b[0] += db
            cursor[0] += dh

    def walk_to(self, int b, int cursor, int stop):
        """`_to`, for `colony.spans` and `colony._end_in_short`: `(b, cursor)` where it stopped."""
        self._to(&b, &cursor, stop)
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
        cdef Ground g = self.ground
        while j < self.len_h:
            k = (j - h_pos) - s
            if k >= self.window:
                break
            if self.abbreviates and self.initial[j]:
                s += 1
                j += 1
                continue
            c = self.ch[j]                      # word j among the words of the base
            if c < g.vocab:                     # (a code past them stands nowhere in the base)
                for idx in range(g.start[c], g.start[c + 1]):
                    self._add(g.positions[idx] - k, start, &ncand)
                for idx in range(g.junction_start[c], g.junction_start[c + 1]):
                    self._add(g.junction_positions[idx] - k, start, &ncand)
            if j < self.len_jh:
                c = self.jh[j]                  # junction j among the words of the base
                if c < g.vocab:
                    for idx in range(g.start[c], g.start[c + 1]):
                        self._add(g.positions[idx] - k, start, &ncand)
            j += 1
        qsort(self.candidates, ncand, sizeof(int), _cmp_int)
        return ncand

    def rejoin(self, int from_, int stop, int floor):
        return self._rejoin(from_, stop, floor)

    cdef int _rejoin(self, int from_, int stop, int floor):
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


    cdef int _enters(self):
        """`colony.enters`: at which of its words it enters the unit."""
        cdef int best = 0, best_n = 0, k, n
        for k in range(self.len_h):
            n = self._agreement(0, k)
            if n > best_n:
                best, best_n = k, n
        return best if best_n > 2 else 0


def walk_of(Ant h not None, Ground ground not None, int window, int lookahead):
    """The walk of `h` on that ground: the one it already has, if it is the same."""
    if h.ground is not ground:
        h.walk = Walk(ground, h.words, h.abbreviate_by_initials, window, lookahead)
        h.ground = ground
    return h.walk


def spans(Ant h not None, Walk w not None):
    """`colony.spans` for one ant: the spans of the base it skips, walking. Each branch is
    explained there; the marks it cannot close stay in `h.unclosed`, the others in `h.memory`."""
    cdef list marks = []
    cdef int b = 0, floor = 0, cursor = 0, stop, back, still, minimum
    cdef Py_ssize_t k
    h.memory.clear()
    h.unclosed.clear()
    if not h.stops.n or not w.len_h:
        return marks
    if h.carries_surplus and w.len_base:
        cursor = w._enters()
    h.entry = cursor
    for k in range(h.stops.n):
        stop = h.stops.p[k]
        if stop < cursor:
            h.unclosed.append(Stop(stop, 'marca de la unidad vecina' if stop < h.entry
                                   else 'queda en terreno ya cruzado', h.donde(stop), b))
            continue
        w._to(&b, &cursor, stop)
        if cursor < stop:
            h.unclosed.append(Stop(stop, 'se acaba la base', h.donde(stop), b))
            break
        back = w._rejoin(b, stop, floor)
        if 0 <= back < b:
            h.unclosed.append(Stop(stop, 'el reencuentro queda detrás: se recoloca',
                                   h.donde(stop), b))
            b, cursor = back, stop
            continue
        if back <= b:                       # not established, or right where it is
            still = w._agreement(b, stop)
            minimum = min(3, w.len_h - stop)
            h.unclosed.append(Stop(stop, 'la base abrevia lo mismo' if still >= minimum and still
                                   else 'no se sabe dónde vuelve', h.donde(stop), b))
            cursor = stop
            continue
        marks.append((b, back - 1))
        h.memory.append(Memory(stop, b, back - 1, h.donde(stop), stop, b - stop))
        floor = b
        b, cursor = back, stop
    return marks


#: `colony.NEIGHBORHOOD`
cdef enum:
    NEAR = 6


def by_chunks(Ant h not None, Walk w not None):
    """`colony.by_chunks`: the spans of an ant without walking, each piece between two marks
    placed against what is left of the base. `[(stop, first, last), …]`."""
    cdef list out = []
    cdef Ints pair, base = w.ground.x, sites = ints_new(w.len_base)
    cdef int start = 0, end, b0 = 0, before = -1, first, last, back, cursor
    cdef bint known = False                 # is `before`, the end of the last piece placed, known?
    cdef Py_ssize_t k, i, n
    for k in range(h.stops.n + 1):
        end = h.stops.p[k] if k < h.stops.n else w.len_h
        if end <= start or b0 >= w.len_base:
            known = False
            start = end
            continue
        pair = align_codes(base.view(b0, base.n), w.x.view(start, end))
        n = 0
        for i in range(pair.n):
            if pair.p[i] >= 0:
                sites.p[n] = <int32_t>(b0 + i)
                n += 1
        first = last = -1
        if n:
            # the first place that opens a run of three, and the same from the end (`_anchor`)
            first, last = sites.p[0], sites.p[n - 1]
            for i in range(n - 2):
                if sites.p[i + 2] - sites.p[i] <= NEAR:
                    first = sites.p[i]
                    break
            for i in range(n - 1, 1, -1):
                if sites.p[i] - sites.p[i - 2] <= NEAR:
                    last = sites.p[i]
                    break
        if known:
            back = w._rejoin(before, start, -1)
            if back > before and (first < 0 or back < first):
                first = last = back
                cursor = start
                w._to(&last, &cursor, end)
                last -= 1
        if first < 0:
            known = False
            start = end
            continue
        if known and first > before + 1:
            out.append((start, before + 1, first - 1))
        before, b0, known = last, last + 1, True
        start = end
    return out
