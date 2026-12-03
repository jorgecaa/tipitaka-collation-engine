/* feat.c — los 23 rasgos del reranker (features v3), en el orden exacto de
 * `sandhi/features.py:FEATURE_NAMES`.
 *
 * Reglas de paridad (R5 del plan):
 *   - cada rasgo se calcula en double y se castea a float32, igual que
 *     `torch.tensor(extractor(...), dtype=torch.float32)`;
 *   - la normalización `(x - mean) / std` va en float32 y con división real
 *     (no multiplicación por el recíproco), que es lo que hace torch.
 *
 * Todo se calcula sobre code-space: `len()` de Python (runas) == bytes.
 */
#include <math.h>

#include "internal.h"

#define SD_NFEAT 23

void sd_lits_init(sd_lits *l) {
    size_t n;
    sd_decode("iti", l->iti, 3, &n, 1);
    sd_decode("api", l->api, 3, &n, 1);
    sd_decode("eva", l->eva, 3, &n, 1);
    sd_decode("iva", l->iva, 3, &n, 1);
    sd_decode("ca", l->ca, 2, &n, 1);
    sd_decode("pana", l->pana, 4, &n, 1);
    sd_decode("ṃ", l->nasal, 1, &n, 1);
    sd_decode("ṃva", l->mva, 3, &n, 1);
}

static int parte_igual(const sd_part *p, const uint8_t *lit, size_t n) {
    return p->len == n && memcmp(p->bytes, lit, n) == 0;
}

/* ¿`sub` aparece dentro de `s`? (substrings de Python, sin regex) */
static int contiene(const uint8_t *s, size_t n, const uint8_t *sub, size_t m) {
    if (m > n) return 0;
    for (size_t i = 0; i + m <= n; i++)
        if (memcmp(s + i, sub, m) == 0) return 1;
    return 0;
}

static uint32_t tabla_u32(const sd_tbl *t, const uint8_t *k, size_t n) {
    uint32_t idx;
    if (!t || !t->n || !sd_tbl_find(t, k, n, &idx)) return 0;
    return t->vals[idx];
}

/* bigram: clave = a + 0xFF + b (mismo formato que el exportador) */
static uint32_t bigram(const sd_tbl *t, const uint8_t *a, size_t an,
                       const uint8_t *b, size_t bn) {
    uint8_t buf[2 * SD_MAX_WORD + 2];
    if (an + bn + 1 > sizeof buf) return 0;
    memcpy(buf, a, an);
    buf[an] = (uint8_t)SD_SEP;
    memcpy(buf + an + 1, b, bn);
    return tabla_u32(t, buf, an + bn + 1);
}

static double log1p_pos(double x) { return log1p(x > 0.0 ? x : 0.0); }

void sd_features(const sd_ws *ws, const uint8_t *word, uint32_t wn,
                 const sd_cand *c, const sd_lits *L, float out[SD_NFEAT]) {
    const sandhi_ctx *ctx = ws->ctx;
    const uint16_t n = c->n_parts;
    const sd_part *p = c->parts;

    uint32_t len_min = 0xFFFFFFFFu, len_max = 0, len_sum = 0;
    uint32_t f_min = 0xFFFFFFFFu, f_zero = 0;
    uint64_t f_sum = 0;
    for (uint16_t i = 0; i < n; i++) {
        uint32_t l = p[i].len;
        if (l < len_min) len_min = l;
        if (l > len_max) len_max = l;
        len_sum += l;
        uint32_t f = tabla_u32(&ctx->fr_any, p[i].bytes, p[i].len);
        if (f < f_min) f_min = f;
        if (f == 0) f_zero++;
        f_sum += f;
    }

    /* v2: Geiger §66 — `ṃva` en la superficie exige `iva`, no `eva` */
    double nasal_eva = 0.0, nasal_iva = 0.0;
    int hay_mva = contiene(word, wn, L->mva, 3);
    for (uint16_t i = 0; i + 1 < n; i++) {
        if (p[i].len < 1 || p[i].bytes[p[i].len - 1] != L->nasal[0]) continue;
        int es_eva = parte_igual(&p[i + 1], L->eva, 3);
        int es_iva = parte_igual(&p[i + 1], L->iva, 3);
        if (!es_eva && !es_iva) continue;
        int cond = hay_mva;
        if (!cond && p[i].len > 1) {
            /* (último char de parts[i][:-1]) + "ṃva" dentro de la palabra */
            uint8_t buf[4];
            buf[0] = p[i].bytes[p[i].len - 2];
            memcpy(buf + 1, L->mva, 3);
            cond = contiene(word, wn, buf, 4);
        }
        if (cond) {
            if (es_eva) nasal_eva = 1.0;
            else nasal_iva = 1.0;
        }
    }

    uint32_t n_part = 0;
    for (uint16_t i = 0; i < n; i++) {
        if (parte_igual(&p[i], L->iti, 3) || parte_igual(&p[i], L->api, 3) ||
            parte_igual(&p[i], L->eva, 3) || parte_igual(&p[i], L->iva, 3) ||
            parte_igual(&p[i], L->ca, 2) || parte_igual(&p[i], L->pana, 4))
            n_part++;
    }

    int todas_lex = 1;
    for (uint16_t i = 0; i < n; i++)
        if (!sd_lex_has(&ctx->lexidx, p[i].bytes, p[i].len)) { todas_lex = 0; break; }

    /* --- rasgos del corpus (v3) --- */
    uint32_t cf_min = 0xFFFFFFFFu, cf_zero = 0;
    uint64_t cf_sum = 0;
    for (uint16_t i = 0; i < n; i++) {
        uint32_t f = tabla_u32(&ctx->co_uni, p[i].bytes, p[i].len);
        if (f < cf_min) cf_min = f;
        if (f == 0) cf_zero++;
        cf_sum += f;
    }
    double ctx_prev = 0.0, ctx_next = 0.0;
    {
        uint32_t idx;
        if (ctx->co_ctx.n && sd_tbl_find(&ctx->co_ctx, word, wn, &idx)) {
            const uint8_t *v = ctx->co_ctx.vpool + ctx->co_ctx.voffs[idx];
            size_t vlen = (size_t)(ctx->co_ctx.voffs[idx + 1] - ctx->co_ctx.voffs[idx]);
            const uint8_t *sep = (const uint8_t *)memchr(v, SD_SEP, vlen);
            size_t pn = sep ? (size_t)(sep - v) : vlen;
            const uint8_t *nx = sep ? sep + 1 : v + vlen;
            size_t nn = vlen - pn - (sep ? 1 : 0);
            if (pn) ctx_prev = log1p_pos(bigram(&ctx->co_big, v, pn, p[0].bytes, p[0].len));
            if (nn) ctx_next = log1p_pos(bigram(&ctx->co_big, p[n - 1].bytes, p[n - 1].len, nx, nn));
        }
    }

    out[0] = (n == 1) ? 1.0f : 0.0f;
    out[1] = (float)n;
    out[2] = (float)c->weight;
    out[3] = (float)len_min;
    out[4] = (float)((double)len_sum / n);
    out[5] = sd_lex_has(&ctx->lexidx, word, wn) ? 1.0f : 0.0f;
    out[6] = todas_lex ? 1.0f : 0.0f;
    out[7] = (float)log1p_pos((double)tabla_u32(&ctx->fr_first, p[0].bytes, p[0].len));
    out[8] = (float)log1p_pos((double)tabla_u32(&ctx->fr_last, p[n - 1].bytes, p[n - 1].len));
    out[9] = (float)log1p_pos((double)f_min);
    out[10] = (float)log1p_pos((double)f_sum / n);
    out[11] = (float)((double)f_zero / n);
    out[12] = (float)((double)len_max / (len_min > 1 ? len_min : 1));
    out[13] = (float)nasal_eva;
    out[14] = (float)nasal_iva;
    out[15] = (float)n_part;
    out[16] = parte_igual(&p[n - 1], L->iti, 3) ? 1.0f : 0.0f;
    out[17] = (float)((double)c->weight / (n > 1 ? n - 1 : 1));
    out[18] = (float)log1p_pos((double)cf_sum / n);
    out[19] = (float)log1p_pos((double)cf_min);
    out[20] = (float)((double)cf_zero / n);
    out[21] = (float)ctx_prev;
    out[22] = (float)ctx_next;
}
