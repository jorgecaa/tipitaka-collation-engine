# cython: language_level=3, boundscheck=False, wraparound=False
"""Python access to the kernels of simd.h, for tests and for Python callers
(`PLAN-cython-colacion.md`, phase 1). Arguments are int32 / uint64 buffers (array.array 'i' / 'Q',
memoryviews)."""
from libc.stdint cimport int32_t, uint64_t


def force(bint on):
    """1: AVX2 when the CPU has it; 0: scalar. Returns the mode in force."""
    return fe_simd_force(on)


def mode():
    return fe_simd_mode()


def prefix(const int32_t[:] a, const int32_t[:] b):
    cdef size_t n = min(a.shape[0], b.shape[0])
    if n == 0:
        return 0
    return fe_prefix_i32(&a[0], &b[0], n)


def find(const int32_t[:] a, int32_t x):
    if a.shape[0] == 0:
        return 0
    return fe_find_i32(&a[0], a.shape[0], x)


def count(const int32_t[:] a, int32_t x):
    if a.shape[0] == 0:
        return 0
    return fe_count_i32(&a[0], a.shape[0], x)


def popcount(const uint64_t[:] a):
    if a.shape[0] == 0:
        return 0
    return fe_popcount_u64(&a[0], a.shape[0])


def gather(const int32_t[:] table, const int32_t[:] a, int32_t[:] out, bint by_mode=False):
    """out[i] = table[a[i]]; every a[i] must be a valid index of table (checked). `by_mode`
    follows `force()` (to test the AVX2 variant); by default the scalar one, measured faster."""
    cdef Py_ssize_t i, n = a.shape[0]
    if out.shape[0] < n:
        raise ValueError('out es más corto que a')
    for i in range(n):
        if a[i] < 0 or a[i] >= table.shape[0]:
            raise IndexError(f'código {a[i]} fuera de la tabla ({table.shape[0]})')
    if n and by_mode:
        fe_gather_i32_mode(&table[0], &a[0], &out[0], n)
    elif n:
        fe_gather_i32(&table[0], &a[0], &out[0], n)
