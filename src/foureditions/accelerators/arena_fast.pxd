# Arena of memory per unit (PLAN-cython-colacion.md, phase 1): blocks reserved with PyMem_Malloc,
# handed out aligned, freed all together. `cimport` it from other Cython modules.
from libc.stdint cimport int32_t

cdef struct _Block:
    char *data
    size_t size
    size_t used

cdef class Arena:
    cdef _Block *blocks
    cdef size_t nblocks, cap, block_size, requested
    cdef void *alloc(self, size_t n, size_t align) except NULL
    cdef int32_t *alloc_i32(self, size_t n) except NULL
    cdef void _free_all(self)
