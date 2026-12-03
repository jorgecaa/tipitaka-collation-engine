/* simd.h — integer kernels of the collation, scalar and AVX2 (PLAN-cython-colacion.md, phase 1).
 *
 * Every kernel has a scalar version and, where it pays, an AVX2 version compiled in the same file
 * with __attribute__((target("avx2"))); the version is chosen at run time (fe_simd_init), so the
 * module works on a CPU without AVX2 and gives the same result there. fe_simd_force(0) forces the
 * scalar path (tests compare both). Everything is integer arithmetic: results are bit-identical.
 */
#ifndef FE_SIMD_H
#define FE_SIMD_H
#include <stddef.h>
#include <stdint.h>
#include <immintrin.h>

static int fe_avx2 = -1;          /* -1 not yet decided; 0 scalar; 1 AVX2 */
static int fe_avx2_available = 0;

static inline void fe_simd_init(void) {
    __builtin_cpu_init();
    fe_avx2_available = __builtin_cpu_supports("avx2") && __builtin_cpu_supports("bmi2")
                        && __builtin_cpu_supports("popcnt");
    fe_avx2 = fe_avx2_available;
}
/* 1: use AVX2 when available; 0: scalar. Returns the mode in force. */
static inline int fe_simd_force(int on) {
    if (fe_avx2 < 0) fe_simd_init();
    fe_avx2 = on && fe_avx2_available;
    return fe_avx2;
}
static inline int fe_simd_mode(void) { if (fe_avx2 < 0) fe_simd_init(); return fe_avx2; }

/* ---- length of the common prefix of two int32 arrays (first mismatch, or n) ---- */
static inline size_t fe_prefix_i32_scalar(const int32_t *a, const int32_t *b, size_t n) {
    size_t i = 0;
    while (i < n && a[i] == b[i]) i++;
    return i;
}
__attribute__((target("avx2,bmi")))
static size_t fe_prefix_i32_avx2(const int32_t *a, const int32_t *b, size_t n) {
    size_t i = 0;
    for (; i + 8 <= n; i += 8) {
        __m256i x = _mm256_loadu_si256((const __m256i *)(a + i));
        __m256i y = _mm256_loadu_si256((const __m256i *)(b + i));
        unsigned m = (unsigned)_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(x, y)));
        if (m != 0xFFu) return i + (size_t)_tzcnt_u32(~m & 0xFFu);
    }
    return i + fe_prefix_i32_scalar(a + i, b + i, n - i);
}
static inline size_t fe_prefix_i32(const int32_t *a, const int32_t *b, size_t n) {
    return fe_simd_mode() ? fe_prefix_i32_avx2(a, b, n) : fe_prefix_i32_scalar(a, b, n);
}

/* ---- first index of value x in an int32 array, or n ---- */
static inline size_t fe_find_i32_scalar(const int32_t *a, size_t n, int32_t x) {
    for (size_t i = 0; i < n; i++) if (a[i] == x) return i;
    return n;
}
__attribute__((target("avx2,bmi")))
static size_t fe_find_i32_avx2(const int32_t *a, size_t n, int32_t x) {
    __m256i v = _mm256_set1_epi32(x);
    size_t i = 0;
    for (; i + 8 <= n; i += 8) {
        __m256i y = _mm256_loadu_si256((const __m256i *)(a + i));
        unsigned m = (unsigned)_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(y, v)));
        if (m) return i + (size_t)_tzcnt_u32(m);
    }
    size_t r = fe_find_i32_scalar(a + i, n - i, x);
    return i + r;
}
static inline size_t fe_find_i32(const int32_t *a, size_t n, int32_t x) {
    return fe_simd_mode() ? fe_find_i32_avx2(a, n, x) : fe_find_i32_scalar(a, n, x);
}

/* ---- number of elements equal to x ---- */
static inline size_t fe_count_i32_scalar(const int32_t *a, size_t n, int32_t x) {
    size_t c = 0;
    for (size_t i = 0; i < n; i++) c += (a[i] == x);
    return c;
}
__attribute__((target("avx2,popcnt")))
static size_t fe_count_i32_avx2(const int32_t *a, size_t n, int32_t x) {
    __m256i v = _mm256_set1_epi32(x);
    size_t i = 0, c = 0;
    for (; i + 8 <= n; i += 8) {
        __m256i y = _mm256_loadu_si256((const __m256i *)(a + i));
        c += (size_t)__builtin_popcount(
            (unsigned)_mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpeq_epi32(y, v))));
    }
    return c + fe_count_i32_scalar(a + i, n - i, x);
}
static inline size_t fe_count_i32(const int32_t *a, size_t n, int32_t x) {
    return fe_simd_mode() ? fe_count_i32_avx2(a, n, x) : fe_count_i32_scalar(a, n, x);
}

/* ---- set bits in a uint64 bitmap ---- */
static inline size_t fe_popcount_u64_scalar(const uint64_t *a, size_t n) {
    size_t c = 0;
    for (size_t i = 0; i < n; i++) {
        uint64_t w = a[i];
        while (w) { w &= w - 1; c++; }
    }
    return c;
}
__attribute__((target("popcnt")))
static size_t fe_popcount_u64_hw(const uint64_t *a, size_t n) {
    size_t c = 0;
    for (size_t i = 0; i < n; i++) c += (size_t)__builtin_popcountll(a[i]);
    return c;
}
static inline size_t fe_popcount_u64(const uint64_t *a, size_t n) {
    return fe_simd_mode() ? fe_popcount_u64_hw(a, n) : fe_popcount_u64_scalar(a, n);
}

/* ---- element-wise map through a table: out[i] = table[a[i]] (codes → derived codes) ---- */
static inline void fe_gather_i32_scalar(const int32_t *table, const int32_t *a, int32_t *out,
                                        size_t n) {
    for (size_t i = 0; i < n; i++) out[i] = table[a[i]];
}
__attribute__((target("avx2")))
static void fe_gather_i32_avx2(const int32_t *table, const int32_t *a, int32_t *out, size_t n) {
    size_t i = 0;
    for (; i + 8 <= n; i += 8) {
        __m256i idx = _mm256_loadu_si256((const __m256i *)(a + i));
        _mm256_storeu_si256((__m256i *)(out + i), _mm256_i32gather_epi32((const int *)table, idx, 4));
    }
    fe_gather_i32_scalar(table, a + i, out + i, n - i);
}
/* Scalar in both modes: measured 2026-11-22 on 2^20 codes, scalar 1,266 µs, AVX2 gather
 * 1,792 µs (the gather instruction is slow on this CPU). fe_gather_i32_avx2 stays for re-measuring. */
static inline void fe_gather_i32(const int32_t *table, const int32_t *a, int32_t *out, size_t n) {
    fe_gather_i32_scalar(table, a, out, n);
}
/* used only so the AVX2 variant is compiled and tested */
static inline void fe_gather_i32_mode(const int32_t *table, const int32_t *a, int32_t *out,
                                      size_t n) {
    if (fe_simd_mode()) fe_gather_i32_avx2(table, a, out, n);
    else fe_gather_i32_scalar(table, a, out, n);
}
#endif
