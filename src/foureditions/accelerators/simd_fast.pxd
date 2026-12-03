# Declarations of simd.h for other Cython modules: `from foureditions.accelerators.simd_fast cimport …`
from libc.stdint cimport int32_t, uint64_t

cdef extern from "simd.h" nogil:
    int fe_simd_force(int on)
    int fe_simd_mode()
    size_t fe_prefix_i32(const int32_t *a, const int32_t *b, size_t n)
    size_t fe_find_i32(const int32_t *a, size_t n, int32_t x)
    size_t fe_count_i32(const int32_t *a, size_t n, int32_t x)
    size_t fe_popcount_u64(const uint64_t *a, size_t n)
    void fe_gather_i32(const int32_t *table, const int32_t *a, int32_t *out, size_t n)
    void fe_gather_i32_mode(const int32_t *table, const int32_t *a, int32_t *out, size_t n)
