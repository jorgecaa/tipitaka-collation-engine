/* gen.c — léxico, reglas y generador de candidatos (F_hondo).
 *
 * Transcripción LITERAL de `sandhi/rulebase.py`. Los tres sitios donde la
 * paridad se rompe si uno "mejora" el código (trampas R3/R4/R7 del plan):
 *
 *   1. Orden de `boundaries`: para x ascendente, primero el corte DIRECTO
 *      (peso 2), después las reglas del par (word[x], word[x+1]) en el orden
 *      del TSV.
 *   2. `_rank`: dedup por tupla de partes conservando la PRIMERA aparición;
 *      si más tarde aparece el mismo candidato con peso MENOR, se actualiza el
 *      peso pero NO la posición. Después orden estable por (weight, n_parts) y
 *      truncado a `beam`.
 *   3. `split`: se descartan los candidatos de una parte y se aplica `[:k]`
 *      (k=1024 en producción → no trunca; el pool ya está acotado por `beam`).
 *
 * El memo es por (subcadena, max_parts) y es PURA caché: no cambia resultados.
 * Todo lo que apunta a `ws->perm` es estable: el arena es por bloques enlazados
 * y nunca mueve una asignación (ver internal.h).
 */
#include "internal.h"

#define SD_DIRECT_WEIGHT 2
#define SD_POOL_K 1024

/* ------------------------------------------------------------------ léxico */

int sd_lex_build(sd_lexidx *ix, const sd_tbl *t, sandhi_err *err) {
    uint32_t cap = 1024;
    while ((uint64_t)cap * 2u < (uint64_t)t->n * 3u) cap <<= 1;
    ix->t = t;
    ix->mask = cap - 1;
    ix->slots = (uint32_t *)calloc(cap, sizeof(uint32_t));
    if (!ix->slots) {
        if (err) {
            err->code = SANDHI_E_MEM;
            snprintf(err->msg, sizeof err->msg, "sin memoria para el índice del lexicón");
        }
        return -1;
    }
    for (uint32_t i = 0; i < t->n; i++) {
        const uint8_t *k = t->kpool + t->koffs[i];
        size_t n = (size_t)(t->koffs[i + 1] - t->koffs[i]);
        uint32_t h = sd_hash(k, n) & ix->mask;
        while (ix->slots[h]) h = (h + 1) & ix->mask;
        ix->slots[h] = i + 1;
    }
    return 0;
}

void sd_lex_free(sd_lexidx *ix) {
    free(ix->slots);
    ix->slots = NULL;
    ix->mask = 0;
    ix->t = NULL;
}

int sd_lex_has(const sd_lexidx *ix, const uint8_t *k, size_t n) {
    if (!ix->slots || n == 0) return 0;
    uint32_t h = sd_hash(k, n) & ix->mask;
    for (;;) {
        uint32_t s = ix->slots[h];
        if (!s) return 0;
        uint32_t i = s - 1;
        uint32_t a = ix->t->koffs[i], b = ix->t->koffs[i + 1];
        if ((size_t)(b - a) == n && memcmp(ix->t->kpool + a, k, n) == 0) return 1;
        h = (h + 1) & ix->mask;
    }
}

/* El generador de Python mira `base | extra_lexicon`. */
int sd_lex_has_gen(const sd_ws *ws, const uint8_t *k, size_t n) {
    if (sd_lex_has(&ws->ctx->lexidx, k, n)) return 1;
    uint32_t idx;
    return ws->ctx->extra_t.n && sd_tbl_find(&ws->ctx->extra_t, k, n, &idx);
}

/* ------------------------------------------------------------------ reglas */

static uint32_t rd32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

int sd_rules_build(sd_rules *r, const sd_blob *b, sandhi_err *err) {
    memset(r, 0, sizeof *r);
    const uint8_t *p = b->payload;
    if (b->len < 4) return -1;
    uint32_t n = rd32(p);
    p += 4;
    if (n > 1024) {
        if (err) {
            err->code = SANDHI_E_FORMAT;
            snprintf(err->msg, sizeof err->msg, "rules.bin: %u reglas", n);
        }
        return -1;
    }
    /* pasada 1: conteo por par (el TSV no garantiza que un par sea contiguo) */
    uint32_t counts[SD_NCODES][SD_NCODES];
    memset(counts, 0, sizeof counts);
    const uint8_t *q = p;
    for (uint32_t i = 0; i < n; i++) {
        size_t off = (size_t)(q - b->payload);
        if (off + 10 > b->len) return -1;
        uint8_t cha = q[6], chb = q[7], l1 = q[8], l2 = q[9];
        if (cha >= SD_NCODES || chb >= SD_NCODES) return -1;
        if (off + 10 + l1 + l2 > b->len) return -1;
        counts[cha][chb]++;
        q += 10 + l1 + l2;
    }
    /* pasada 2: offsets por suma de prefijos, conservando el orden del archivo */
    uint32_t acc = 0;
    for (int a = 0; a < SD_NCODES; a++)
        for (int c = 0; c < SD_NCODES; c++) {
            r->idx[a][c].first = acc;
            r->idx[a][c].n = 0;
            acc += counts[a][c];
        }
    r->n_rules = n;
    q = p;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t index = rd32(q);
        uint16_t weight = (uint16_t)(q[4] | (q[5] << 8));
        uint8_t cha = q[6], chb = q[7], l1 = q[8], l2 = q[9];
        r->rules[i].index = index;
        r->rules[i].weight = weight;
        r->rules[i].cha = cha;
        r->rules[i].chb = chb;
        r->rules[i].ch1 = q + 10;
        r->rules[i].l1 = l1;
        r->rules[i].ch2 = q + 10 + l1;
        r->rules[i].l2 = l2;
        sd_rlist *rl = &r->idx[cha][chb];
        r->order[rl->first + rl->n] = (uint16_t)i;
        rl->n++;
        q += 10 + l1 + l2;
    }
    r->init = 1;
    return 0;
}

const sd_rlist *sd_rules_for(const sd_rules *r, uint8_t a, uint8_t b) {
    return &r->idx[a][b];
}

/* ------------------------------------------------------------------- memo */

static int memo_grow(sd_ws *ws, uint32_t cap) {
    uint32_t *slots = (uint32_t *)realloc(ws->memo_slots, (size_t)cap * sizeof(uint32_t));
    if (!slots) return -1;
    ws->memo_slots = slots;
    ws->memo_mask = cap - 1;
    memset(slots, 0, (size_t)cap * sizeof(uint32_t));
    for (uint32_t i = 0; i < ws->memo_n; i++) {
        uint32_t h = ws->memo[i].hash & ws->memo_mask;
        while (slots[h]) h = (h + 1) & ws->memo_mask;
        slots[h] = i + 1;
    }
    return 0;
}

static void memo_reset(sd_ws *ws) {
    ws->memo_n = 0;
    if (ws->memo_slots)
        memset(ws->memo_slots, 0, ((size_t)ws->memo_mask + 1) * sizeof(uint32_t));
}

static int memo_get(sd_ws *ws, const uint8_t *s, uint32_t n, int max_parts,
                    sd_clist *out) {
    if (!ws->memo_slots) return 0;
    uint32_t hash = sd_hash(s, n) ^ ((uint32_t)max_parts * 2654435761u);
    uint32_t h = hash & ws->memo_mask;
    for (;;) {
        uint32_t v = ws->memo_slots[h];
        if (!v) return 0;
        sd_memo_ent *e = &ws->memo[v - 1];
        if (e->hash == hash && e->max_parts == (uint16_t)max_parts && e->key_len == n &&
            memcmp(e->key, s, n) == 0) {
            *out = e->list;
            return 1;
        }
        h = (h + 1) & ws->memo_mask;
    }
}

static int memo_put(sd_ws *ws, const uint8_t *s, uint32_t n, int max_parts, sd_clist list) {
    if (!ws->memo_slots || ws->memo_n * 2u >= ws->memo_mask + 1u) {
        uint32_t cap = ws->memo_slots ? (ws->memo_mask + 1u) * 2u : 1024u;
        if (memo_grow(ws, cap)) return -1;
    }
    if (ws->memo_n == ws->memo_cap) {
        uint32_t cap = ws->memo_cap ? ws->memo_cap * 2u : 1024u;
        sd_memo_ent *e = (sd_memo_ent *)realloc(ws->memo, (size_t)cap * sizeof(sd_memo_ent));
        if (!e) return -1;
        ws->memo = e;
        ws->memo_cap = cap;
    }
    uint8_t *copy = (uint8_t *)sd_arena_alloc(&ws->scratch, n ? n : 1);
    if (!copy) return -1;
    memcpy(copy, s, n);
    uint32_t hash = sd_hash(s, n) ^ ((uint32_t)max_parts * 2654435761u);
    uint32_t h = hash & ws->memo_mask;
    while (ws->memo_slots[h]) h = (h + 1) & ws->memo_mask;
    ws->memo[ws->memo_n].key = copy;
    ws->memo[ws->memo_n].key_len = n;
    ws->memo[ws->memo_n].max_parts = (uint16_t)max_parts;
    ws->memo[ws->memo_n].hash = hash;
    ws->memo[ws->memo_n].list = list;
    ws->memo_slots[h] = ws->memo_n + 1;
    ws->memo_n++;
    return 0;
}

/* -------------------------------------------------------------- candidatos */

static int found_push(sd_ws *ws, int nivel, const sd_part *parts, uint16_t n_parts,
                      uint16_t weight) {
    if (ws->found_n[nivel] == ws->found_cap[nivel]) {
        uint32_t cap = ws->found_cap[nivel] ? ws->found_cap[nivel] * 2u : 256u;
        sd_cand *v = (sd_cand *)realloc(ws->found[nivel], (size_t)cap * sizeof(sd_cand));
        if (!v) return -1;
        ws->found[nivel] = v;
        ws->found_cap[nivel] = cap;
    }
    sd_part *dst = (sd_part *)sd_arena_alloc(&ws->perm, sizeof(sd_part) * n_parts);
    if (!dst) return -1;
    memcpy(dst, parts, sizeof(sd_part) * n_parts);
    uint32_t k = ws->found_n[nivel];
    ws->found[nivel][k].parts = dst;
    ws->found[nivel][k].n_parts = n_parts;
    ws->found[nivel][k].weight = weight;
    ws->found_n[nivel] = k + 1;
    return 0;
}

static int perm_copy(sd_ws *ws, const uint8_t *bytes, uint32_t n, const uint8_t **out) {
    uint8_t *dst = (uint8_t *)sd_arena_alloc(&ws->perm, n ? n : 1);
    if (!dst) return -1;
    memcpy(dst, bytes, n);
    *out = dst;
    return 0;
}

static int parts_equal(const sd_cand *a, const sd_cand *b) {
    if (a->n_parts != b->n_parts) return 0;
    for (uint16_t i = 0; i < a->n_parts; i++) {
        if (a->parts[i].len != b->parts[i].len) return 0;
        if (a->parts[i].len &&
            memcmp(a->parts[i].bytes, b->parts[i].bytes, a->parts[i].len))
            return 0;
    }
    return 1;
}

static uint32_t hash_parts(const sd_cand *c) {
    uint32_t h = 2166136261u ^ (uint32_t)c->n_parts;
    for (uint16_t i = 0; i < c->n_parts; i++) {
        h ^= c->parts[i].len;
        h *= 16777619u;
        const uint8_t *b = c->parts[i].bytes;
        for (uint16_t k = 0; k < c->parts[i].len; k++) { h ^= b[k]; h *= 16777619u; }
        h ^= SD_SEP;
        h *= 16777619u;
    }
    return h;
}

static int sortent_cmp(const void *A, const void *B) {
    const sd_sortent *a = (const sd_sortent *)A, *b = (const sd_sortent *)B;
    if (a->weight != b->weight) return a->weight < b->weight ? -1 : 1;
    if (a->n_parts != b->n_parts) return a->n_parts < b->n_parts ? -1 : 1;
    return a->idx < b->idx ? -1 : (a->idx > b->idx ? 1 : 0);
}

/* `_rank`: dedup (primera aparición, peso mínimo) + orden estable + beam. */
static int rank_found(sd_ws *ws, int nivel, sd_clist *out) {
    uint32_t nf = ws->found_n[nivel];
    uint32_t cap = 16;
    while (cap < nf * 2u + 8u) cap <<= 1;
    if (cap > ws->dedup_cap) {
        uint32_t *s = (uint32_t *)realloc(ws->dedup_slots, (size_t)cap * sizeof(uint32_t));
        if (!s) return -1;
        ws->dedup_slots = s;
        ws->dedup_cap = cap;
    }
    memset(ws->dedup_slots, 0, (size_t)cap * sizeof(uint32_t));
    uint32_t mask = cap - 1;

    if (nf > ws->uniq_cap) {
        sd_cand *u = (sd_cand *)realloc(ws->uniq, (size_t)nf * sizeof(sd_cand));
        if (!u) return -1;
        ws->uniq = u;
        ws->uniq_cap = nf;
    }
    uint32_t nu = 0;
    for (uint32_t i = 0; i < nf; i++) {
        sd_cand c = ws->found[nivel][i];
        uint32_t h = hash_parts(&c) & mask;
        for (;;) {
            uint32_t s = ws->dedup_slots[h];
            if (!s) {
                ws->dedup_slots[h] = nu + 1;
                ws->uniq[nu++] = c;
                break;
            }
            sd_cand *u = &ws->uniq[s - 1];
            if (parts_equal(u, &c)) {
                if (c.weight < u->weight) u->weight = c.weight;  /* NO cambia posición */
                break;
            }
            h = (h + 1) & mask;
        }
    }

    if (nu > ws->sort_cap) {
        sd_sortent *s = (sd_sortent *)realloc(ws->sort, (size_t)nu * sizeof(sd_sortent));
        if (!s) return -1;
        ws->sort = s;
        ws->sort_cap = nu;
    }
    for (uint32_t i = 0; i < nu; i++) {
        ws->sort[i].weight = ws->uniq[i].weight;
        ws->sort[i].n_parts = ws->uniq[i].n_parts;
        ws->sort[i].idx = i;   /* desempate = orden de inserción (sort estable de Python) */
    }
    /* Con nu == 0 `ws->sort` puede ser NULL y `qsort(NULL, 0, ...)` es UB
     * (glibc lo declara `nonnull`): lo encontró UBSan en C5. */
    if (nu > 1) qsort(ws->sort, nu, sizeof(sd_sortent), sortent_cmp);

    uint32_t beam = ws->ctx->gen_beam;
    uint32_t keep = nu < beam ? nu : beam;
    sd_cand *dst = (sd_cand *)sd_arena_alloc(&ws->perm, sizeof(sd_cand) * (keep ? keep : 1));
    if (!dst) return -1;
    for (uint32_t i = 0; i < keep; i++) dst[i] = ws->uniq[ws->sort[i].idx];
    out->v = dst;
    out->n = keep;
    return 0;
}

/* ------------------------------------------------------------- recursión */

static int decompose(sd_ws *ws, const uint8_t *s, uint32_t n, int max_parts,
                     int nivel, sd_clist *out);

/* Emite los candidatos de UNA frontera. `A` ya está en perm. */
static int emit_boundary(sd_ws *ws, int nivel, const sd_part *A, const uint8_t *rest,
                         uint32_t rest_len, uint16_t w, int max_parts) {
    if (A->len < ws->ctx->gen_min_part_len || rest_len < ws->ctx->gen_min_part_len)
        return 0;
    if (!sd_lex_has_gen(ws, A->bytes, A->len)) return 0;
    sd_clist tails;
    if (decompose(ws, rest, rest_len, max_parts - 1, nivel + 1, &tails)) return -1;
    for (uint32_t i = 0; i < tails.n; i++) {
        const sd_cand *t = &tails.v[i];
        uint16_t np = (uint16_t)(t->n_parts + 1);
        sd_part buf[SD_MAX_PARTS_HARD + 1];
        if (np > SD_MAX_PARTS_HARD) return -1;
        buf[0] = *A;
        memcpy(buf + 1, t->parts, sizeof(sd_part) * t->n_parts);
        if (found_push(ws, nivel, buf, np, (uint16_t)(w + t->weight))) return -1;
    }
    return 0;
}

static int decompose(sd_ws *ws, const uint8_t *s, uint32_t n, int max_parts,
                     int nivel, sd_clist *out) {
    if (memo_get(ws, s, n, max_parts, out)) return 0;
    if (nivel > SD_MAX_PARTS_HARD) return -1;
    ws->found_n[nivel] = 0;

    if (sd_lex_has_gen(ws, s, n)) {
        const uint8_t *copia;
        if (perm_copy(ws, s, n, &copia)) return -1;
        sd_part p = {copia, (uint16_t)n};
        if (found_push(ws, nivel, &p, 1, 0)) return -1;
    }

    if (max_parts >= 2) {
        for (uint32_t x = 0; x + 1 < n; x++) {
            /* 1. corte directo: A = s[:x+1], B = s[x+1:] */
            const uint8_t *acopia;
            if (perm_copy(ws, s, x + 1, &acopia)) return -1;
            sd_part A = {acopia, (uint16_t)(x + 1)};
            if (emit_boundary(ws, nivel, &A, s + x + 1, n - x - 1, SD_DIRECT_WEIGHT,
                              max_parts))
                return -1;
            /* 2. reglas del par, en el orden del archivo */
            const sd_rlist *rl = sd_rules_for(&ws->ctx->rules_v, s[x], s[x + 1]);
            for (uint32_t k = 0; k < rl->n; k++) {
                const sd_rule *r =
                    &ws->ctx->rules_v.rules[ws->ctx->rules_v.order[rl->first + k]];
                uint8_t bbuf[SD_MAX_WORD + 16];
                uint32_t an = x + r->l1, bn = (uint32_t)r->l2 + (n - x - 2);
                if (an > SD_MAX_WORD || bn > SD_MAX_WORD) return -1;
                /* A = s[:x] + ch1 */
                uint8_t abuf[SD_MAX_WORD + 16];
                memcpy(abuf, s, x);
                memcpy(abuf + x, r->ch1, r->l1);
                const uint8_t *afinal;
                if (perm_copy(ws, abuf, an, &afinal)) return -1;
                sd_part A2 = {afinal, (uint16_t)an};
                memcpy(bbuf, r->ch2, r->l2);
                memcpy(bbuf + r->l2, s + x + 2, n - x - 2);
                if (emit_boundary(ws, nivel, &A2, bbuf, bn, r->weight, max_parts))
                    return -1;
            }
        }
    }
    sd_clist ranked;
    if (rank_found(ws, nivel, &ranked)) return -1;
    if (memo_put(ws, s, n, max_parts, ranked)) return -1;
    *out = ranked;
    return 0;
}

int sd_gen_pool(sd_ws *ws, const uint8_t *word, uint32_t n, sd_clist *out) {
    memo_reset(ws);
    for (int i = 0; i <= SD_MAX_PARTS_HARD + 1; i++) ws->found_n[i] = 0;
    sd_clist all;
    if (decompose(ws, word, n, (int)ws->ctx->gen_max_parts, 0, &all)) {
        ws->err_code = SANDHI_E_ARENA;
        return -1;
    }
    uint32_t keep = 0;
    for (uint32_t i = 0; i < all.n && keep < SD_POOL_K; i++)
        if (all.v[i].n_parts > 1) keep++;
    sd_cand *dst = (sd_cand *)sd_arena_alloc(&ws->perm, sizeof(sd_cand) * (keep ? keep : 1));
    if (!dst) {
        ws->err_code = SANDHI_E_ARENA;
        return -1;
    }
    uint32_t j = 0;
    for (uint32_t i = 0; i < all.n && j < keep; i++)
        if (all.v[i].n_parts > 1) dst[j++] = all.v[i];
    out->v = dst;
    out->n = j;
    return 0;
}
