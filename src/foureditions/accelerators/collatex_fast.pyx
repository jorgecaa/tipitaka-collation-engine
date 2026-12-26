# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True
"""The Needleman-Wunsch table of the CollateX aligner, in C.

**What it replaces** (`PLAN-cython.md` §2): `EditGraphAligner.fill_needleman_wunsch_table`
and the backward trace that `align_matching_tokens` reads. Nothing else -- neither
tokenisation, nor the variant graph, nor the output -- because this is the only part of
the whole of CollateX that runs on our path (`collate(col, output='json')`, without
transpositions and without astar).

In Python that table consists of `Score` objects with their `parent`, and every match
query builds a `MatchCoordinate` in order to look it up in a dictionary: 21 million
queries and 31 million objects in two trials. Here there are two integer boards and a
`bytearray`, and the processor does the arithmetic.

**Ties are copied exactly**: `max(a, b, c, key=...)` returns the FIRST of the maxima,
so the preference is *diagonal > left > above* and it has to be respected. This is not
a matter of style: it changes which matches come out, and that is why the identity test
compares coordinates and not just the result.
"""
from libc.stdlib cimport calloc, free, malloc, qsort, realloc
from libc.string cimport memset

from foureditions.accelerators.ints_fast cimport Ints, ints_new

# The cell types, with the same names as `ScoreType` in the original.
cdef enum:
    EMPTY = 0
    MATCH = 1
    MISMATCH = 2
    ADDITION = 3
    DELETION = 4


def alignment_matches(int width, int height, matches):
    """The match cells of the trace, in the order of the `ScoreIterator`.

    `width` is the number of ranks of the variant graph and `height` the number of
    words of the witness plus one (the original numbers them from zero, with a row and a
    column of gaps). `matches` are the pairs `(y-1, x-1)` -- the keys of
    `MatchCube.matches` -- where the witness and the graph match.

    Returns `[(y, x), ...]`, walking the trace from the last cell backwards and
    **without including (0,0)**, which is how the iterator of the original walks it:
    this is the order on which `align_matching_tokens` depends to keep the first vertex
    of each word.
    """
    if width <= 0 or height <= 0:
        return []
    cdef long n = <long>width * height
    cdef unsigned char *match_bits = <unsigned char *>calloc(n // 8 + 1, 1)
    if not match_bits:
        raise MemoryError('no hay memoria para la tabla del alineador')
    # **The keys arrive ALREADY in the coordinates of the query**: the original asks
    # `has_match(y-1, x-1)`, and that looks up the key `(index=y-1, rank=x-1)`. Shifting
    # them once more -- which is what I did first -- moves the whole grid one square in
    # both directions and changes the trace. It was exposed by comparing the table cell
    # by cell against the original: 0 differences in the cells while the traces did not
    # coincide.
    #
    # **And they arrive packed into one integer** (`row << 20 | rank`), not as pairs of
    # objects: building those was half of the work of the `MatchCube` -- a `Match` and a
    # `MatchCoordinate` per cell, with its `__hash__` -- and here they are unpacked in C.
    cdef long long c
    cdef long y, x
    for c in matches:
        y = c >> 20
        x = c & 0xFFFFF
        if 0 <= y < height and 0 <= x < width:
            _set_bit(match_bits, y * width + x)
    return _trace(width, height, match_bits)


cdef inline bint _matches(const unsigned char *bits, long i) noexcept nogil:
    return (bits[i >> 3] >> (i & 7)) & 1


cdef inline void _set_bit(unsigned char *bits, long i) noexcept nogil:
    bits[i >> 3] |= <unsigned char>(1 << (i & 7))


# Where each cell comes from, in the two high bits of the cell's byte (the type goes in
# the low ones): the trace needs only that, because the predecessor is always one of the
# three neighbours.
cdef enum:
    FROM_DIAGONAL = 0
    FROM_LEFT = 1
    FROM_ABOVE = 2


cdef list _trace(int width, int height, unsigned char *match_bits):
    """The table and the trace, with the matches already marked (one bit per cell).
    **Frees `match_bits`.**

    **One byte per cell, not fourteen** (2026-11-01). The table kept per cell the score
    (4 bytes), the predecessor as two integers (8), the type (1) and whether it matches
    (1): in Paṭṭh I.3, 3.5 GB for a stretch of 13,000 words. But the score is only read
    from the row above and from the cell on the left -- two rows suffice --, the
    predecessor is always one of three neighbours -- two bits --, and matching is one
    bit. What remains is the type-and-origin byte, and one bit; the arithmetic and the
    ties are the same.
    """
    cdef long n = <long>width * height
    cdef int *above = <int *>malloc(width * sizeof(int))
    cdef int *row = <int *>malloc(width * sizeof(int))
    cdef unsigned char *cell = <unsigned char *>calloc(n, 1)
    if not above or not row or not cell:
        free(above); free(row); free(cell); free(match_bits)
        raise MemoryError('no hay memoria para la tabla del alineador')
    cdef long x, y, i
    cdef int *swap
    cdef int diag, left, up, best
    cdef unsigned char best_type, up_type, origin

    # (0,0) is empty and worth zero; the row of gaps consists of deletions from the left
    above[0] = 0
    for x in range(1, width):
        above[x] = above[x - 1] - 1
        cell[x] = DELETION | (FROM_LEFT << 6)
    for y in range(1, height):
        # the column of gaps: addition, from above
        row[0] = above[0] - 1
        cell[y * width] = ADDITION | (FROM_ABOVE << 6)
        for x in range(1, width):
            i = y * width + x
            # diagonal: matches or not
            if _matches(match_bits, (y - 1) * width + (x - 1)):
                diag = above[x - 1] + 1
                best_type = MATCH
            else:
                diag = above[x - 1] - 1
                best_type = MISMATCH
            best = diag
            origin = FROM_DIAGONAL
            # left: gap in the witness (deletion); strictly greater: the first one wins
            left = row[x - 1] - 1
            if left > best:
                best = left
                best_type = DELETION
                origin = FROM_LEFT
            # above: gap in the graph (addition), and only if the cell above matches; the
            # guard `y >= 2` and the type that looks at the diagonal again, as in the
            # original (see the history of those two traps in the fourteen-byte version,
            # in git)
            if y >= 2 and _matches(match_bits, (y - 2) * width + (x - 1)):
                if _matches(match_bits, (y - 1) * width + (x - 1)):
                    up = above[x] + 1
                    up_type = MATCH
                else:
                    up = above[x] - 1
                    up_type = MISMATCH
            else:
                up = above[x] - 1
                up_type = ADDITION
            if up > best:
                best = up
                best_type = up_type
                origin = FROM_ABOVE
            row[x] = best
            cell[i] = best_type | (origin << 6)
        swap = above
        above = row
        row = swap

    # the trace, backwards and without (0,0)
    cdef list out = []
    y = height - 1
    x = width - 1
    while not (x == 0 and y == 0):
        i = y * width + x
        if (cell[i] & 0x3F) == MATCH:
            out.append((y, x))
        origin = cell[i] >> 6
        if origin == FROM_DIAGONAL:
            y -= 1
            x -= 1
        elif origin == FROM_LEFT:
            x -= 1
        else:
            y -= 1
    free(above); free(row); free(cell); free(match_bits)
    return out


# ------------------------------------------------- the match cube, in C

#: Marks in `ranks` for a graph position that the original would not know how to
#: resolve: without a vertex (it raises), or with a vertex that the ranking does not know
#: (`KeyError`). These are errors that the original gives on reaching that position, and
#: so does this code -- not earlier.
NULL_VERTEX = -1000000
MISSING = -1000001


cdef int _compare(const void *a, const void *b) noexcept nogil:
    cdef long long x = (<long long *>a)[0], y = (<long long *>b)[0]
    return (x > y) - (x < y)


cdef class Cube:
    """The matches of the witness against the graph, **in the order of the original**.

    It is the same traversal as `cython_aligner.cube_init` -- each instance of the
    witness, each earlier instance of its block, each word -- and it keeps, as that
    function does, **the first** match of each `(row, rank)`: the order decides, because
    two vertices of the same rank can match the same word. What changes is where it is
    stored: three C arrays instead of three lists and a Python dictionary.

    Measured (2026-11-01): in Vibh I.1 the Python loop made 1,049 million turns for 10.9
    million distinct pairs -- 99 % repeated, because of overlapping blocks -- and took
    530 of its 563 s; in Paṭṭh I.3, 535 of 695 s and 1.2 GB per stretch. Here the
    repetition is discarded with a bitmap of `rows × columns`.

    - `keys[i]`: `row << 20 | rank`, in insertion order (what the table reads);
    - `positions[i]`: the graph position it came from (from it, the vertex);
    - per row, the ranks sorted with their `i`, to resolve a cell of the trace.
    """
    cdef long long *keys
    cdef int *positions
    cdef long long *by_row        # rank << 32 | i, sorted within each row
    cdef long *row_start          # rows + 1
    cdef public long n
    cdef public long rows

    def __cinit__(self):
        self.keys = NULL
        self.positions = NULL
        self.by_row = NULL
        self.row_start = NULL
        self.n = 0
        self.rows = 0

    def __dealloc__(self):
        free(self.keys); free(self.positions)
        free(self.by_row); free(self.row_start)

    def __init__(self, list instances, const int[::1] ranks, long start,
                 long rows, long columns):
        """`instances`: `(start of the witness, length, previous positions)` per
        instance of the witness and in its order; `ranks[p]`: the rank minus one of the
        vertex at graph position `p` (or `NULL_VERTEX`/`MISSING`); `rows`, `columns`:
        the size of the bitmap (words of the witness, ranks)."""
        cdef long bits = rows * columns
        cdef unsigned char *seen = <unsigned char *>calloc(bits // 8 + 1, 1)
        if not seen:
            raise MemoryError('no hay memoria para el mapa del cubo')
        cdef long cap = 1 << 16, n = 0
        cdef long long *keys = <long long *>malloc(cap * sizeof(long long))
        cdef int *pos = <int *>malloc(cap * sizeof(int))
        cdef long long *c2
        cdef int *p2
        cdef long instance_start, length, i, k, row, b, g
        cdef int rank
        cdef const int[::1] previous
        try:
            if not keys or not pos:
                raise MemoryError('no hay memoria para el cubo')
            for instance_start, length, previous in instances:
                for k in range(previous.shape[0]):
                    g = previous[k]
                    for i in range(length):
                        rank = ranks[g + i]
                        if rank < 0:
                            if rank == NULL_VERTEX:
                                raise Exception('vértice nulo en el cubo de emparejamientos')
                            if rank == MISSING:
                                raise KeyError(g + i)
                            continue            # the DP never asks for x = 0
                        row = instance_start + i - start
                        b = row * columns + rank
                        if seen[b >> 3] & (1 << (b & 7)):
                            continue
                        seen[b >> 3] |= (1 << (b & 7))
                        if n == cap:
                            cap *= 2
                            c2 = <long long *>realloc(keys, cap * sizeof(long long))
                            if not c2:
                                raise MemoryError('no hay memoria para el cubo')
                            keys = c2
                            p2 = <int *>realloc(pos, cap * sizeof(int))
                            if not p2:
                                raise MemoryError('no hay memoria para el cubo')
                            pos = p2
                        keys[n] = (row << 20) | rank
                        pos[n] = g + i
                        n += 1
        except BaseException:
            free(seen); free(keys); free(pos)
            raise
        free(seen)
        self.keys, self.positions, self.n, self.rows = keys, pos, n, rows
        # the index by row: count, accumulate, distribute and sort each row
        self.row_start = <long *>calloc(rows + 1, sizeof(long))
        self.by_row = <long long *>malloc((n if n else 1) * sizeof(long long))
        if not self.row_start or not self.by_row:
            raise MemoryError('no hay memoria para el índice del cubo')
        for i in range(n):
            self.row_start[(keys[i] >> 20) + 1] += 1
        for i in range(rows):
            self.row_start[i + 1] += self.row_start[i]
        cdef long *filled = <long *>calloc(rows if rows else 1, sizeof(long))
        if not filled:
            raise MemoryError('no hay memoria para el índice del cubo')
        for i in range(n):
            row = keys[i] >> 20
            self.by_row[self.row_start[row] + filled[row]] = \
                ((keys[i] & 0xFFFFF) << 32) | i
            filled[row] += 1
        free(filled)
        for i in range(rows):
            k = self.row_start[i + 1] - self.row_start[i]
            if k > 1:
                qsort(&self.by_row[self.row_start[i]], k, sizeof(long long), _compare)

    def __len__(self):
        return self.n

    def key(self, long i):
        return self.keys[i]

    def position(self, long i):
        return self.positions[i]

    def keys_as_list(self):
        """The keys in insertion order (for the tests: they take 8 bytes per pair here
        and about 40 in a list)."""
        return [self.keys[i] for i in range(self.n)]

    def search(self, long y, long x):
        """The `i` of the match at `(y, x)`, or -1 if there is none."""
        if y < 0 or y >= self.rows or x < 0:
            return -1
        cdef long lo = self.row_start[y], hi = self.row_start[y + 1], m
        cdef long long r
        while lo < hi:
            m = (lo + hi) >> 1
            r = self.by_row[m] >> 32
            if r < x:
                lo = m + 1
            elif r > x:
                hi = m
            else:
                return self.by_row[m] & 0xFFFFFFFF
        return -1


def cube_matches(int width, int height, Cube cube):
    """`alignment_matches`, reading the keys of the `Cube` without passing them to Python."""
    if width <= 0 or height <= 0:
        return []
    cdef long n = <long>width * height
    cdef unsigned char *match_bits = <unsigned char *>calloc(n // 8 + 1, 1)
    if not match_bits:
        raise MemoryError('no hay memoria para la tabla del alineador')
    cdef long i, y, x
    cdef long long c
    for i in range(cube.n):
        c = cube.keys[i]
        y = c >> 20
        x = c & 0xFFFFF
        if 0 <= y < height and 0 <= x < width:
            _set_bit(match_bits, y * width + x)
    return _trace(width, height, match_bits)


# ------------------------------------------- the whole collation, in C
#
# `PLAN-cython-colacion.md`, phase 5. `collate(col, output='json')` on our path — no
# transpositions, no astar, no near matching, segmentation on — reproduced on integer
# arrays: the token index (suffix array, LCP, LCP intervals and the block instances per
# witness), the variant graph (vertices, edges, ranks by longest path), the match cube,
# the table and its trace, the merge of each witness, the join of chains and the
# alignment table. What the original computes with `networkx`, `linsuffarr` and one
# Python object per token, vertex, edge, block instance and cell.
#
# Why each piece gives the same:
# - **Suffix array and LCP** are functions of the sequence: the suffix order is unique, and
#   a suffix that is a prefix of another sorts first, as in the original (padding zeros).
#   Prefix doubling with radix sort and Kasai, instead of DC3 and a pairwise LCP.
# - **LCP intervals and instances**: the original's stack walk and its loops, in its order.
# - **Ranks** are longest-path distances from the start vertex: any topological order gives
#   them. Columns of the table go by rank, so the order of vertices inside a rank does not
#   matter (a witness passes at most one vertex per rank).
# - **The cube** keeps the first match of each `(row, rank)` in the original's walk order.
# - **The join** merges exactly the maximal chains (a vertex with one out-edge into a vertex
#   with one in-edge, neither start nor end): joining never changes the degrees that decide
#   another join, so the queue order of the original does not change the result.

cdef extern from "time.h" nogil:
    ctypedef long clock_t
    clock_t clock()
    enum: CLOCKS_PER_SEC

#: Seconds spent in each stage of `collate_table` since the module was loaded (index, cube,
#: table and trace, merge and the rest); `stage_times()` reads them.
cdef double _STAGE[4]
#: How many witnesses needed the original's walk for their cube (`walks()`).
cdef long walked = 0


def walks():
    return walked


#: Tests only: every cube by the original's walk.
cdef bint _force_walk = False


def force_walk(bint flag):
    global _force_walk
    _force_walk = flag


def stage_times():
    return [_STAGE[i] for i in range(4)]


cdef void _suffix_array(const int *s, int n, int *sa, int *rank, int *tmp, int *cnt,
                        int maxv) noexcept nogil:
    """Suffix array of `s[0..n-1]` (values 1..maxv) by prefix doubling with radix sort."""
    cdef int i, k, r, m, a, b, c
    # initial order by the first symbol (counting sort)
    for i in range(maxv + 1):
        cnt[i] = 0
    for i in range(n):
        cnt[s[i]] += 1
    for i in range(1, maxv + 1):
        cnt[i] += cnt[i - 1]
    for i in range(n - 1, -1, -1):
        cnt[s[i]] -= 1
        sa[cnt[s[i]]] = i
    # ranks 1..m by the first symbol
    r = 1
    rank[sa[0]] = 1
    for i in range(1, n):
        if s[sa[i]] != s[sa[i - 1]]:
            r += 1
        rank[sa[i]] = r
    m = r
    k = 1
    while m < n:
        # order by the second key (rank of i+k, 0 beyond the end): the suffixes whose second
        # key is 0 first, in position order descending-irrelevant (all equal key 0)... they
        # are placed in increasing i, then the rest in the order of `sa` shifted back by k
        c = 0
        for i in range(n - k, n):
            tmp[c] = i
            c += 1
        for i in range(n):
            if sa[i] >= k:
                tmp[c] = sa[i] - k
                c += 1
        # stable counting sort by the first key
        for i in range(m + 1):
            cnt[i] = 0
        for i in range(n):
            cnt[rank[i]] += 1
        for i in range(1, m + 1):
            cnt[i] += cnt[i - 1]
        for i in range(n - 1, -1, -1):
            a = tmp[i]
            cnt[rank[a]] -= 1
            sa[cnt[rank[a]]] = a
        # new ranks
        tmp[sa[0]] = 1
        r = 1
        for i in range(1, n):
            a = sa[i - 1]
            b = sa[i]
            if rank[a] != rank[b] or \
                    (rank[a + k] if a + k < n else 0) != (rank[b + k] if b + k < n else 0):
                r += 1
            tmp[b] = r
        for i in range(n):
            rank[i] = tmp[i]
        m = r
        k <<= 1


cdef void _lcp(const int *s, int n, const int *sa, int *rank, int *lcp) noexcept nogil:
    """Kasai: `lcp[i]` = common prefix of the suffixes `sa[i-1]` and `sa[i]`; `lcp[0] = 0`."""
    cdef int i, j, h = 0
    for i in range(n):
        rank[sa[i]] = i
    for i in range(n):
        if rank[i] > 0:
            j = sa[rank[i] - 1]
            while i + h < n and j + h < n and s[i + h] == s[j + h]:
                h += 1
            lcp[rank[i]] = h
            if h > 0:
                h -= 1
        else:
            h = 0
    if n > 0:
        lcp[0] = 0


cdef struct Graph:
    int nv            # vertices so far (0 = start, 1 = end)
    int cap
    int deg           # slots per vertex in `out` and `inn` (the number of witnesses)
    int *out          # out[v * deg + k]
    int *nout
    int *inn
    int *nin
    int *rank
    int *order        # a topological order, for the ranks
    int *pending      # in-degrees left, for Kahn


cdef int _graph_init(Graph *g, int cap, int deg) noexcept nogil:
    g.nv = 2
    g.cap = cap
    g.deg = deg
    g.out = <int *>malloc(<size_t>cap * deg * sizeof(int))
    g.inn = <int *>malloc(<size_t>cap * deg * sizeof(int))
    g.nout = <int *>calloc(cap, sizeof(int))
    g.nin = <int *>calloc(cap, sizeof(int))
    g.rank = <int *>malloc(cap * sizeof(int))
    g.order = <int *>malloc(cap * sizeof(int))
    g.pending = <int *>malloc(cap * sizeof(int))
    if not (g.out and g.inn and g.nout and g.nin and g.rank and g.order and g.pending):
        return -1
    return 0


cdef void _graph_free(Graph *g) noexcept nogil:
    free(g.out); free(g.inn); free(g.nout); free(g.nin)
    free(g.rank); free(g.order); free(g.pending)


cdef int _connect(Graph *g, int u, int v) noexcept nogil:
    """`VariantGraph.connect`: one edge per pair. -1 if a vertex runs out of slots (it cannot:
    each witness passes a vertex once, so a vertex has at most one edge per witness)."""
    cdef int k
    for k in range(g.nout[u]):
        if g.out[u * g.deg + k] == v:
            return 0
    if g.nout[u] >= g.deg or g.nin[v] >= g.deg:
        return -1
    g.out[u * g.deg + g.nout[u]] = v
    g.nout[u] += 1
    g.inn[v * g.deg + g.nin[v]] = u
    g.nin[v] += 1
    return 0


cdef int _ranks(Graph *g) noexcept nogil:
    """Longest-path ranks from the start (`VariantGraphRanking.of`), and a topological order
    in `g.order`. Returns how many vertices were ordered (all of them, the graph being
    acyclic and every vertex reachable from the start)."""
    cdef int i, v, w, k, head = 0, tail = 0, r
    for v in range(g.nv):
        g.pending[v] = g.nin[v]
        g.rank[v] = 0
    for v in range(g.nv):
        if g.pending[v] == 0:
            g.order[tail] = v
            tail += 1
    while head < tail:
        v = g.order[head]
        head += 1
        r = g.rank[v] + 1
        for k in range(g.nout[v]):
            w = g.out[v * g.deg + k]
            if g.rank[w] < r:
                g.rank[w] = r
            g.pending[w] -= 1
            if g.pending[w] == 0:
                g.order[tail] = w
                tail += 1
    return tail


cdef struct Pos:
    long long key
    int value


cdef int _put(Pos *table, long size, long long key, int value) noexcept nogil:
    """Open addressing, `key >= 0`; keeps the FIRST value of each key. 1 if inserted."""
    cdef unsigned long long h = <unsigned long long>key * 0x9E3779B97F4A7C15ULL
    cdef long i = <long>(h >> 20) & (size - 1)
    while table[i].key >= 0:
        if table[i].key == key:
            return 0
        i = (i + 1) & (size - 1)
    table[i].key = key
    table[i].value = value
    return 1


cdef int _get(const Pos *table, long size, long long key) noexcept nogil:
    cdef unsigned long long h = <unsigned long long>key * 0x9E3779B97F4A7C15ULL
    cdef long i = <long>(h >> 20) & (size - 1)
    while table[i].key >= 0:
        if table[i].key == key:
            return table[i].value
        i = (i + 1) & (size - 1)
    return -1


def collate_table(const int[::1] s, int maxv, const int[::1] starts, const int[::1] lengths):
    """`columns` as lists: per witness, one entry per column, `None` where it has no token there,
    or the list of the indices (within the witness) of its tokens in that cell."""
    cdef int n, j
    cdef Ints col
    n, cols = columns(s, maxv, starts, lengths)
    out = []
    for col in cols:
        cells = [None] * n
        for j in range(col.n):
            if cells[col.p[j]] is None:
                cells[col.p[j]] = [j]
            else:
                cells[col.p[j]].append(j)
        out.append(cells)
    return out


def columns(const int[::1] s, int maxv, const int[::1] starts, const int[::1] lengths):
    global walked
    """The alignment table of `collate(col, output='json')`, as token indices.

    `s`: the token array of the original's `TokenIndex` as integer ids — each witness's
    tokens, then the marker `'$' + str(idx)`, the last marker left out — with ids 1..maxv
    numbering the token strings in their sorted order (so the suffix order is the
    original's). `starts[w]`, `lengths[w]`: where each witness's tokens are in `s`.

    Returns `(how many columns, per witness the column of each of its tokens)`, the second as
    arrays (`Ints`). A witness's tokens go forward through the columns, so those of one cell
    stand together.
    """
    cdef int n = s.shape[0]
    cdef int W = starts.shape[0]
    cdef int i, j, k, w, p, q, v, r, total = 0
    for w in range(W):
        if lengths[w] <= 0:
            raise ValueError('un testigo sin palabras')
        total += lengths[w]
    cdef int *sa = <int *>malloc((n if n else 1) * sizeof(int))
    cdef int *rk = <int *>malloc((n if n else 1) * sizeof(int))
    cdef int *tmp = <int *>malloc((n if n else 1) * sizeof(int))
    cdef int *lcp = <int *>malloc((n if n else 1) * sizeof(int))
    cdef int *cnt = <int *>malloc(((n if n > maxv else maxv) + 2) * sizeof(int))
    cdef int *owner = <int *>malloc((n if n else 1) * sizeof(int))
    cdef int *varr = <int *>malloc((n if n else 1) * sizeof(int))      # vertex_array
    # LCP intervals: start, end, length (at most n of them)
    cdef int *bs = <int *>malloc((n + 1) * sizeof(int))
    cdef int *be = <int *>malloc((n + 1) * sizeof(int))
    cdef int *bl = <int *>malloc((n + 1) * sizeof(int))
    cdef int *ss = <int *>malloc((n + 1) * sizeof(int))      # the open stack: start
    cdef int *sl = <int *>malloc((n + 1) * sizeof(int))      #                 length
    cdef Graph g
    g.out = NULL; g.inn = NULL; g.nout = NULL; g.nin = NULL
    g.rank = NULL; g.order = NULL; g.pending = NULL
    cdef int nb = 0, top = 0, prev, lv, a_start
    cdef long long *ikey = NULL      # instances per witness: block << 32 | start token
    cdef int *istart = NULL          # CSR offsets per witness
    cdef int *ifill = NULL
    cdef int ninst = 0
    cdef int *rng = NULL             # rank - 1 per graph position (earlier witnesses)
    cdef unsigned char *seen = NULL
    cdef unsigned char *bits = NULL
    cdef Pos *table = NULL
    cdef long tsize, nbits
    cdef int *aligned = NULL
    cdef unsigned char *vseen = NULL
    cdef int *head = NULL
    cdef int *crank = NULL
    cdef int inicio, rows, columns, width, height, nent, b, g0, ln, row, R
    cdef Ints place
    cdef long long *ekey = NULL
    cdef long long *e2
    cdef int *epos = NULL
    cdef int *p2
    cdef long ecap = 0
    cdef clock_t t0
    cdef int *bfirst = NULL
    cdef int *bcount = NULL
    cdef int *earl = NULL
    cdef int nearl = 0
    cdef int *occ_start = NULL
    cdef int *occ_fill = NULL
    cdef int *occ = NULL
    cdef int *mark = NULL
    cdef int *first = NULL
    cdef int walk, tok
    cdef list trace, out = [], cells
    try:
        if not (sa and rk and tmp and lcp and cnt and owner and varr and bs and be and bl
                and ss and sl):
            raise MemoryError('no hay memoria para el índice de palabras')
        t0 = clock()
        with nogil:
            if n > 0:
                _suffix_array(&s[0], n, sa, rk, tmp, cnt, maxv)
                _lcp(&s[0], n, sa, rk, lcp)
        # who owns each position (a marker, the witness before it; it is never an instance)
        for w in range(W):
            for p in range(starts[w], starts[w] + lengths[w]):
                owner[p] = w
            if starts[w] + lengths[w] < n:
                owner[starts[w] + lengths[w]] = w
        # `split_lcp_array_into_intervals`, as written
        prev = 0
        for i in range(n):
            lv = lcp[i]
            if lv > prev:
                ss[top] = i - 1
                sl[top] = lv
                top += 1
                prev = lv
            elif lv < prev:
                while top > 0 and sl[top - 1] > lv:
                    top -= 1
                    bs[nb] = ss[top]; be[nb] = i - 1; bl[nb] = sl[top]
                    nb += 1
                if lv > 0:
                    ss[top] = bs[nb - 1]
                    sl[top] = lv
                    top += 1
                prev = lv
        for k in range(top):
            if sl[k] > 0:
                bs[nb] = ss[k]; be[nb] = n - 1; bl[nb] = sl[k]
                nb += 1
        # `construct_witness_to_block_instances_map`: per witness, in block order and suffix
        # order inside each block
        istart = <int *>calloc(W + 1, sizeof(int))
        ifill = <int *>calloc(W + 1, sizeof(int))
        if not istart or not ifill:
            raise MemoryError('no hay memoria para las instancias')
        for b in range(nb):
            for i in range(bs[b], be[b] + 1):
                istart[owner[sa[i]] + 1] += 1
                ninst += 1
        for w in range(W):
            istart[w + 1] += istart[w]
        ikey = <long long *>malloc((ninst if ninst else 1) * sizeof(long long))
        if not ikey:
            raise MemoryError('no hay memoria para las instancias')
        for b in range(nb):
            for i in range(bs[b], be[b] + 1):
                w = owner[sa[i]]
                ikey[istart[w] + ifill[w]] = (<long long>b << 32) | sa[i]
                ifill[w] += 1

        _STAGE[0] += <double>(clock() - t0) / CLOCKS_PER_SEC
        if _graph_init(&g, total + 2, W) < 0:
            raise MemoryError('no hay memoria para el grafo de variantes')
        for p in range(n):
            varr[p] = -1
        bfirst = <int *>malloc((nb if nb else 1) * sizeof(int))
        bcount = <int *>malloc((nb if nb else 1) * sizeof(int))
        earl = <int *>malloc(((ninst if ninst else 1)) * sizeof(int))
        if not bfirst or not bcount or not earl:
            raise MemoryError('no hay memoria para el cubo')
        occ_start = <int *>malloc((maxv + 3) * sizeof(int))
        occ_fill = <int *>malloc((maxv + 3) * sizeof(int))
        occ = <int *>malloc((n if n else 1) * sizeof(int))
        mark = <int *>malloc((n + 3) * sizeof(int))
        first = <int *>malloc((n + 3) * sizeof(int))
        if not occ_start or not occ_fill or not occ or not mark or not first:
            raise MemoryError('no hay memoria para el cubo')
        aligned = <int *>malloc((n if n else 1) * sizeof(int))
        vseen = <unsigned char *>calloc(total + 2, 1)
        rng = <int *>malloc((n if n else 1) * sizeof(int))
        if not aligned or not vseen or not rng:
            raise MemoryError('no hay memoria para el alineador')

        for w in range(W):
            inicio = starts[w]
            ln = lengths[w]
            for j in range(ln):
                aligned[j] = -1
            if w > 0:
                _ranks(&g)
                width = g.rank[1]           # distinct ranks 0..R, less one
                height = ln + 1
                # rank - 1 of each earlier graph position
                columns = 0
                for p in range(inicio):
                    v = varr[p]
                    rng[p] = -1000000 if v < 0 else g.rank[v] - 1
                    if rng[p] + 1 > columns:
                        columns = rng[p] + 1
                rows = 0
                for k in range(istart[w], istart[w + 1]):
                    b = <int>(ikey[k] >> 32)
                    i = <int>(ikey[k] & 0xFFFFFFFF)
                    if i + bl[b] - inicio > rows:
                        rows = i + bl[b] - inicio
                for b in range(nb):
                    bfirst[b] = -1
                nearl = 0
                nbits = <long>rows * columns
                seen = <unsigned char *>calloc(nbits // 8 + 1, 1)
                bits = <unsigned char *>calloc(<long>width * height // 8 + 1, 1)
                tsize = 1024
                if seen == NULL or bits == NULL:
                    raise MemoryError('no hay memoria para el cubo')
                t0 = clock()
                # the cube: first match of each (row, rank), in the original's order; repeats
                # are discarded with the bitmap, and the first ones kept in two arrays
                nent = 0
                # **The pairs by an inverted index** (phase 5). The walk visits exactly every pair
                # (word of the witness, earlier position with the same word): equal words share
                # a prefix, so some LCP interval holds both. Its order decides only which vertex
                # a `(row, rank)` keeps when two different vertices of that rank carry the word;
                # when that happens — rarely — the walk itself runs, as the original's.
                walk = 1 if _force_walk else 0
                for i in range(maxv + 2):
                    occ_start[i] = 0
                for p in range(inicio):
                    occ_start[s[p] + 1] += 1
                for i in range(maxv + 1):
                    occ_start[i + 1] += occ_start[i]
                for i in range(maxv + 2):
                    occ_fill[i] = occ_start[i]
                for p in range(inicio):
                    occ[occ_fill[s[p]]] = p
                    occ_fill[s[p]] += 1
                for r in range(columns):
                    mark[r] = 0
                for j in range(ln if not walk else 0):
                    tok = s[inicio + j]
                    for i in range(occ_start[tok], occ_start[tok + 1]):
                        g0 = occ[i]
                        r = rng[g0]
                        if r < 0:
                            if r == -1000000:
                                walk = 1
                                break
                            continue
                        if mark[r] != j + 1:
                            mark[r] = j + 1
                            first[r] = g0
                            if nent == ecap:
                                ecap = ecap * 2 if ecap else 4096
                                e2 = <long long *>realloc(ekey, ecap * sizeof(long long))
                                if e2 == NULL:
                                    raise MemoryError('no hay memoria para el cubo')
                                ekey = e2
                                p2 = <int *>realloc(epos, ecap * sizeof(int))
                                if p2 == NULL:
                                    raise MemoryError('no hay memoria para el cubo')
                                epos = p2
                            ekey[nent] = (<long long>j << 32) | r
                            epos[nent] = g0
                            nent += 1
                            if j < height and r < width:
                                p = j * width + r
                                bits[p >> 3] |= (1 << (p & 7))
                        elif varr[first[r]] != varr[g0]:
                            walk = 1
                            break
                    if walk:
                        break
                if walk:
                    walked += 1
                    nent = 0
                    memset(bits, 0, <long>width * height // 8 + 1)
                    # per block, its earlier positions in suffix order, once (`cube_init_c` keeps
                    # them per block too): the walk then never visits this or later witnesses
                    for k in range(istart[w], istart[w + 1]):
                        b = <int>(ikey[k] >> 32)
                        if bfirst[b] < 0:
                            bfirst[b] = nearl
                            for i in range(bs[b], be[b] + 1):
                                if sa[i] < inicio:
                                    earl[nearl] = sa[i]
                                    nearl += 1
                            bcount[b] = nearl - bfirst[b]
                    for k in range(istart[w], istart[w + 1]):
                        b = <int>(ikey[k] >> 32)
                        q = <int>(ikey[k] & 0xFFFFFFFF)
                        for i in range(bfirst[b], bfirst[b] + bcount[b]):
                            g0 = earl[i]
                            if g0 + bl[b] > inicio:
                                raise ValueError('una instancia anterior pasa del testigo')
                            for j in range(bl[b]):
                                r = rng[g0 + j]
                                if r < 0:
                                    if r == -1000000:
                                        raise Exception('vértice nulo en el cubo de emparejamientos')
                                    continue
                                row = q + j - inicio
                                p = row * columns + r
                                if seen[p >> 3] & (1 << (p & 7)):
                                    continue
                                seen[p >> 3] |= (1 << (p & 7))
                                if nent == ecap:
                                    ecap = ecap * 2 if ecap else 4096
                                    e2 = <long long *>realloc(ekey, ecap * sizeof(long long))
                                    if e2 == NULL:
                                        raise MemoryError('no hay memoria para el cubo')
                                    ekey = e2
                                    p2 = <int *>realloc(epos, ecap * sizeof(int))
                                    if p2 == NULL:
                                        raise MemoryError('no hay memoria para el cubo')
                                    epos = p2
                                ekey[nent] = (<long long>row << 32) | r
                                epos[nent] = g0 + j
                                nent += 1
                                if row < height and r < width:
                                    p = row * width + r
                                    bits[p >> 3] |= (1 << (p & 7))
                free(seen)
                seen = NULL
                tsize = 16
                while tsize < 2 * nent + 2:
                    tsize <<= 1
                table = <Pos *>malloc(tsize * sizeof(Pos))
                if table == NULL:
                    raise MemoryError('no hay memoria para el cubo')
                for i in range(tsize):
                    table[i].key = -1
                for i in range(nent):
                    _put(table, tsize, ekey[i], epos[i])
                _STAGE[1] += <double>(clock() - t0) / CLOCKS_PER_SEC
                t0 = clock()
                trace = _trace(width, height, bits)     # frees `bits`
                bits = NULL
                for y, x in trace:
                    p = _get(table, tsize, (<long long>(y - 1) << 32) | (x - 1))
                    if p < 0:
                        continue
                    v = varr[p]
                    if not vseen[v]:
                        aligned[y - 1] = v          # a later cell of the same word overwrites
                        vseen[v] = 1
                free(table)
                table = NULL
                _STAGE[2] += <double>(clock() - t0) / CLOCKS_PER_SEC
                for k in range(g.nv):
                    vseen[k] = 0
            # merge
            prev = 0
            for j in range(ln):
                v = aligned[j]
                if v < 0:
                    v = g.nv
                    g.nv += 1
                if _connect(&g, prev, v) < 0:
                    raise ValueError('el grafo de variantes no admite la arista')
                varr[inicio + j] = v
                prev = v
            if _connect(&g, prev, 1) < 0:
                raise ValueError('el grafo de variantes no admite la arista')

        # join of the maximal chains, then the ranks of the joined graph
        _ranks(&g)
        head = <int *>malloc(g.nv * sizeof(int))
        crank = <int *>malloc(g.nv * sizeof(int))
        if not head or not crank:
            raise MemoryError('no hay memoria para la tabla')
        for k in range(g.nv):
            v = g.order[k]
            head[v] = v
            if v > 1 and g.nin[v] == 1:
                p = g.inn[v * g.deg]
                if p != 0 and g.nout[p] == 1:
                    head[v] = head[p]
            crank[v] = 0
        for k in range(g.nv):
            v = g.order[k]
            if head[v] != v:
                continue
            for j in range(g.nin[v]):
                p = head[g.inn[v * g.deg + j]]
                if crank[p] + 1 > crank[v]:
                    crank[v] = crank[p] + 1
        R = crank[1]
        for w in range(W):
            place = ints_new(lengths[w])
            for j in range(lengths[w]):
                place.p[j] = crank[head[varr[starts[w] + j]]] - 1
            out.append(place)
        return R - 1, out
    finally:
        free(sa); free(rk); free(tmp); free(lcp); free(cnt); free(owner); free(varr)
        free(bs); free(be); free(bl); free(ss); free(sl)
        free(istart); free(ifill); free(ikey); free(rng); free(seen); free(bits)
        free(table); free(aligned); free(vseen); free(head); free(crank)
        free(ekey); free(epos); free(bfirst); free(bcount); free(earl)
        free(occ_start); free(occ_fill); free(occ); free(mark); free(first)
        _graph_free(&g)
