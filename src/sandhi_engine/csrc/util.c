/* util.c — sha256 y arena de bump. Sin dependencias externas. */
#include "internal.h"

/* ---------------------------------------------------------------- sha256 */

static const uint32_t SD_K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u,
    0x923f82a4u, 0xab1c5ed5u, 0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
    0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u, 0xe49b69c1u, 0xefbe4786u,
    0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u,
    0x06ca6351u, 0x14292967u, 0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
    0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u, 0xa2bfe8a1u, 0xa81a664bu,
    0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au,
    0x5b9cca4fu, 0x682e6ff3u, 0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
    0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u,
};

static uint32_t sd_rotr(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }

static void sd_sha_block(uint32_t h[8], const uint8_t *p) {
    uint32_t w[64];
    for (int i = 0; i < 16; i++)
        w[i] = ((uint32_t)p[4 * i] << 24) | ((uint32_t)p[4 * i + 1] << 16) |
               ((uint32_t)p[4 * i + 2] << 8) | (uint32_t)p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = sd_rotr(w[i - 15], 7) ^ sd_rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
        uint32_t s1 = sd_rotr(w[i - 2], 17) ^ sd_rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3];
    uint32_t e = h[4], f = h[5], g = h[6], hh = h[7];
    for (int i = 0; i < 64; i++) {
        uint32_t S1 = sd_rotr(e, 6) ^ sd_rotr(e, 11) ^ sd_rotr(e, 25);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t t1 = hh + S1 + ch + SD_K[i] + w[i];
        uint32_t S0 = sd_rotr(a, 2) ^ sd_rotr(a, 13) ^ sd_rotr(a, 22);
        uint32_t mj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = S0 + mj;
        hh = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d;
    h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
}

void sd_sha_init(sd_sha256 *s) {
    s->h[0] = 0x6a09e667u; s->h[1] = 0xbb67ae85u; s->h[2] = 0x3c6ef372u;
    s->h[3] = 0xa54ff53au; s->h[4] = 0x510e527fu; s->h[5] = 0x9b05688cu;
    s->h[6] = 0x1f83d9abu; s->h[7] = 0x5be0cd19u;
    s->len = 0;
    s->buflen = 0;
}

void sd_sha_update(sd_sha256 *s, const void *data, size_t n) {
    const uint8_t *p = (const uint8_t *)data;
    s->len += n;
    if (s->buflen) {
        size_t take = 64 - s->buflen;
        if (take > n) take = n;
        memcpy(s->buf + s->buflen, p, take);
        s->buflen += take;
        p += take;
        n -= take;
        if (s->buflen == 64) { sd_sha_block(s->h, s->buf); s->buflen = 0; }
    }
    while (n >= 64) { sd_sha_block(s->h, p); p += 64; n -= 64; }
    if (n) { memcpy(s->buf, p, n); s->buflen = n; }
}

void sd_sha_final(sd_sha256 *s, uint8_t out[32]) {
    uint64_t bits = s->len * 8;
    /* Con buflen >= 56 el relleno ocupa DOS bloques: pad tiene que ser 128. */
    uint8_t pad[128];
    size_t padlen;
    pad[0] = 0x80;
    padlen = (s->buflen < 56) ? (56 - s->buflen) : (120 - s->buflen);
    memset(pad + 1, 0, padlen - 1);
    for (int i = 0; i < 8; i++) pad[padlen + i] = (uint8_t)(bits >> (56 - 8 * i));
    /* sd_sha_update cuenta bytes: compensamos para no inflar s->len. */
    size_t antes = s->len;
    sd_sha_update(s, pad, padlen + 8);
    s->len = antes;
    for (int i = 0; i < 8; i++) {
        out[4 * i]     = (uint8_t)(s->h[i] >> 24);
        out[4 * i + 1] = (uint8_t)(s->h[i] >> 16);
        out[4 * i + 2] = (uint8_t)(s->h[i] >> 8);
        out[4 * i + 3] = (uint8_t)(s->h[i]);
    }
}

/* ----------------------------------------------------------------- arena */

void sd_arena_init(sd_arena *a, size_t chunk_size, size_t cap_max) {
    memset(a, 0, sizeof *a);
    a->chunk_size = chunk_size ? chunk_size : (size_t)64 << 10;
    a->cap_max = cap_max ? cap_max : (size_t)256 << 20;
}

void sd_arena_destroy(sd_arena *a) {
    sd_chunk *c = a->head;
    while (c) {
        sd_chunk *n = c->next;
        free(c);
        c = n;
    }
    a->head = NULL;
    a->total = 0;
}

void sd_arena_reset(sd_arena *a) {
    if (a->head) {
        sd_chunk *c = a->head->next;
        while (c) {
            sd_chunk *n = c->next;
            free(c);
            c = n;
        }
        a->head->next = NULL;
        a->head->used = 0;
        a->total = a->head->cap + sizeof(sd_chunk);
    } else {
        a->total = 0;
    }
    a->oom = 0;
}

static sd_chunk *sd_chunk_new(size_t cap) {
    sd_chunk *c = (sd_chunk *)malloc(sizeof(sd_chunk) + cap);
    if (!c) return NULL;
    c->next = NULL;
    c->cap = cap;
    c->used = 0;
    return c;
}

void *sd_arena_alloc(sd_arena *a, size_t n) {
    n = (n + 15u) & ~(size_t)15u;
    if (a->oom) return NULL;
    if (!a->head) {
        size_t cap = a->chunk_size > n ? a->chunk_size : n;
        sd_chunk *c = sd_chunk_new(cap);
        if (!c) { a->oom = 1; return NULL; }
        a->head = c;
        a->total = cap + sizeof(sd_chunk);
    }
    if (a->head->used + n > a->head->cap) {
        size_t cap = a->chunk_size > n ? a->chunk_size : n;
        if (a->total + cap + sizeof(sd_chunk) > a->cap_max) { a->oom = 1; return NULL; }
        sd_chunk *c = sd_chunk_new(cap);
        if (!c) { a->oom = 1; return NULL; }
        c->next = a->head;
        a->head = c;
        a->total += cap + sizeof(sd_chunk);
    }
    void *p = (uint8_t *)(a->head + 1) + a->head->used;
    a->head->used += n;
    return p;
}
