# cython: language_level=3, boundscheck=False, wraparound=False
"""Arena of memory per unit (`PLAN-cython-colacion.md`, phase 1, §3.3).

A unit's buffers come from here: large blocks reserved with `PyMem_Malloc` (default 1 MiB; a
request larger than a block gets a block of its own), handed out aligned (32 bytes by default, the
width of an AVX2 register) and never freed one by one. `reset()` keeps the first block and frees
the rest; deallocation frees everything. No `malloc` inside the loops of the collation.

Reallocation follows the pattern of Cython's documentation: the new pointer replaces the old one
only if `PyMem_Realloc` succeeds."""
from cpython.mem cimport PyMem_Malloc, PyMem_Realloc, PyMem_Free
from libc.stdint cimport int32_t, uintptr_t
from libc.string cimport memset


cdef class Arena:

    def __cinit__(self, size_t block_size=1 << 20):
        if block_size < 64:
            raise ValueError('bloque demasiado pequeño')
        self.block_size = block_size
        self.cap = 8
        self.nblocks = 0
        self.requested = 0
        self.blocks = <_Block *>PyMem_Malloc(self.cap * sizeof(_Block))
        if not self.blocks:
            raise MemoryError()

    cdef void *alloc(self, size_t n, size_t align) except NULL:
        """`n` bytes aligned to `align` (a power of two), zeroed."""
        cdef _Block *b
        cdef size_t start, size
        cdef _Block *grown
        if align == 0 or (align & (align - 1)):
            raise ValueError('la alineación debe ser una potencia de dos')
        if n == 0:
            n = 1
        if self.nblocks:
            b = &self.blocks[self.nblocks - 1]
            start = ((<uintptr_t>b.data + b.used + align - 1) & ~(<uintptr_t>align - 1)) \
                - <uintptr_t>b.data
            if start + n <= b.size:
                b.used = start + n
                self.requested += n
                memset(b.data + start, 0, n)
                return b.data + start
        if self.nblocks == self.cap:
            grown = <_Block *>PyMem_Realloc(self.blocks, 2 * self.cap * sizeof(_Block))
            if not grown:
                raise MemoryError()
            self.blocks = grown
            self.cap *= 2
        size = self.block_size if n + align <= self.block_size else n + align
        b = &self.blocks[self.nblocks]
        b.data = <char *>PyMem_Malloc(size)
        if not b.data:
            raise MemoryError()
        b.size = size
        self.nblocks += 1
        start = ((<uintptr_t>b.data + align - 1) & ~(<uintptr_t>align - 1)) - <uintptr_t>b.data
        b.used = start + n
        self.requested += n
        memset(b.data + start, 0, n)
        return b.data + start

    cdef int32_t *alloc_i32(self, size_t n) except NULL:
        return <int32_t *>self.alloc(n * sizeof(int32_t), 32)

    cdef void _free_all(self):
        cdef size_t i
        for i in range(self.nblocks):
            PyMem_Free(self.blocks[i].data)
        self.nblocks = 0
        self.requested = 0

    def reset(self):
        """Free every block but the first, which is kept for the next unit."""
        cdef size_t i
        for i in range(1, self.nblocks):
            PyMem_Free(self.blocks[i].data)
        if self.nblocks:
            self.blocks[0].used = 0
            self.nblocks = 1
        self.requested = 0

    def __dealloc__(self):
        if self.blocks:
            self._free_all()
            PyMem_Free(self.blocks)
            self.blocks = NULL

    @property
    def reserved(self):
        """Bytes reserved from the system (sum of block sizes)."""
        cdef size_t i, t = 0
        for i in range(self.nblocks):
            t += self.blocks[i].size
        return t

    @property
    def requested_bytes(self):
        return self.requested

    @property
    def nblocks_(self):
        return self.nblocks

    # ---- for tests: exercise allocation from Python ----
    def check(self, sizes, size_t align=32):
        """Allocate one buffer per size, fill each with its own index, then read every buffer
        back: True if nothing overlapped and every pointer is aligned."""
        cdef list ptrs = []
        cdef size_t k, j, n
        cdef unsigned char *p
        for k, n in enumerate(sizes):
            p = <unsigned char *>self.alloc(n, align)
            if (<uintptr_t>p) % align:
                return False
            for j in range(n):
                if p[j] != 0:
                    return False
                p[j] = <unsigned char>(k & 0xFF)
            ptrs.append((<uintptr_t>p, n, k))
        for addr, n, k in ptrs:
            p = <unsigned char *><uintptr_t>addr
            for j in range(n):
                if p[j] != (k & 0xFF):
                    return False
        return True
