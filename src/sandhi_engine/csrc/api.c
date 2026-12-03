/* api.c — API pública: apertura de artefactos, workspace, pool y utilidades. */
#include "internal.h"

static void set_err(sandhi_err *err, int code, const char *msg) {
    if (!err) return;
    err->code = code;
    snprintf(err->msg, sizeof err->msg, "%s", msg);
}

const char *sandhi_version(void) { return SANDHI_VERSION; }

const char *sandhi_strerror(int code) {
    switch (code) {
    case SANDHI_OK: return "ok";
    case SANDHI_E_ARG: return "argumento inválido";
    case SANDHI_E_IO: return "error de E/S";
    case SANDHI_E_FORMAT: return "artefacto corrupto";
    case SANDHI_E_VERSION: return "versión de artefacto incompatible";
    case SANDHI_E_DB: return "falta un artefacto";
    case SANDHI_E_MEM: return "sin memoria";
    case SANDHI_E_ARENA: return "arena agotada";
    case SANDHI_E_TOO_LONG: return "palabra demasiado larga";
    case SANDHI_E_INTERNO: return "error interno";
    case SANDHI_E_NOIMPLEM: return "no implementado en esta etapa";
    default: return "código desconocido";
    }
}

/* ------------------------------------------------------------------ open */

sandhi_ctx *sandhi_open(const char *dir, sandhi_err *err) {
    if (!dir) { set_err(err, SANDHI_E_ARG, "dir nulo"); return NULL; }
    sandhi_ctx *c = (sandhi_ctx *)calloc(1, sizeof *c);
    if (!c) { set_err(err, SANDHI_E_MEM, "sin memoria para sandhi_ctx"); return NULL; }
    snprintf(c->dir, sizeof c->dir, "%s", dir);
    c->arena_perm_cap = (size_t)256 << 20;
    c->arena_scratch_cap = (size_t)256 << 20;

    char path[1400];
    snprintf(path, sizeof path, "%s/manifest.txt", dir);
    if (sd_manifest_load(c->manifest, sizeof c->manifest, dir, err)) goto fail;

    /* Guardas de versión (mismo invariante que el CLI Python). */
    char v[64];
    if (sd_manifest_str(c->manifest, "features_version", v, sizeof v) == 0 &&
        strcmp(v, SANDHI_FEATURES_VERSION) != 0) {
        char msg[160];
        snprintf(msg, sizeof msg,
                 "features_version del artefacto '%s' != código '%s': reexporta",
                 v, SANDHI_FEATURES_VERSION);
        set_err(err, SANDHI_E_VERSION, msg);
        goto fail;
    }
    if (sd_manifest_str(c->manifest, "mode", v, sizeof v) == 0 && strcmp(v, "feat") != 0) {
        char msg[160];
        snprintf(msg, sizeof msg, "mode='%s' no soportado por el motor C (solo 'feat')", v);
        set_err(err, SANDHI_E_VERSION, msg);
        goto fail;
    }
    c->gen_beam = (uint32_t)sd_manifest_int(c->manifest, "gen_beam", 96);
    c->gen_max_parts = (uint32_t)sd_manifest_int(c->manifest, "gen_max_parts", 8);
    c->gen_max_candidates = (uint32_t)sd_manifest_int(c->manifest, "gen_max_candidates", 128);
    c->gen_min_part_len = (uint32_t)sd_manifest_int(c->manifest, "gen_min_part_len", 1);
    if (c->gen_beam == 0 || c->gen_beam > SD_BEAM_HARD ||
        c->gen_max_parts == 0 || c->gen_max_parts > SD_MAX_PARTS_HARD) {
        set_err(err, SANDHI_E_FORMAT, "parámetros del generador fuera de rango en el manifiesto");
        goto fail;
    }

#define SD_OPEN(campo, nombre, kind, obligatorio)                                    \
    do {                                                                             \
        snprintf(path, sizeof path, "%s/%s", dir, nombre);                           \
        if (sd_blob_open(&c->campo, path, kind, err) != 0) {                         \
            if (obligatorio) goto fail;                                              \
            if (err) err->code = SANDHI_OK;                                          \
        }                                                                            \
    } while (0)

    SD_OPEN(lex, "lexicon.bin", SD_K_LEXICON, 1);
    SD_OPEN(extra, "extra.bin", SD_K_EXTRA, 0);
    SD_OPEN(rules, "rules.bin", SD_K_RULES, 1);
    SD_OPEN(freqs, "freqs.bin", SD_K_FREQS, 0);
    SD_OPEN(corpus, "corpus.bin", SD_K_CORPUS, 0);
    SD_OPEN(model, "model.bin", SD_K_MODEL, 0);
    SD_OPEN(dpd_decon, "dpd_decon.bin", SD_K_DPD_DECON, 0);
    SD_OPEN(dpd_dic, "dpd_dic.bin", SD_K_DPD_DIC, 0);
#undef SD_OPEN

    if (sd_tbl_parse(&c->lex_t, &c->lex, 0) != 0) {
        set_err(err, SANDHI_E_FORMAT, "lexicon.bin: tabla ilegible");
        goto fail;
    }
    if (sd_lex_build(&c->lexidx, &c->lex_t, err) != 0) goto fail;
    if (c->extra.len && sd_tbl_parse(&c->extra_t, &c->extra, 0) != 0)
        c->extra_t.n = 0;
    if (sd_rules_build(&c->rules_v, &c->rules, err) != 0) {
        set_err(err, SANDHI_E_FORMAT, "rules.bin: tabla ilegible");
        goto fail;
    }
    if (c->freqs.len) {
        size_t off = 4;   /* u32 n_tablas */
        if (sd_tbl_parse(&c->fr_first, &c->freqs, off)) goto freqs_mal;
        off += sd_tbl_size(&c->freqs, off);
        if (sd_tbl_parse(&c->fr_last, &c->freqs, off)) goto freqs_mal;
        off += sd_tbl_size(&c->freqs, off);
        if (sd_tbl_parse(&c->fr_any, &c->freqs, off)) goto freqs_mal;
    }
    if (c->corpus.len) {
        size_t off = 0;
        if (sd_tbl_parse(&c->co_uni, &c->corpus, off)) goto corpus_mal;
        off += sd_tbl_size(&c->corpus, off);
        if (sd_tbl_parse(&c->co_big, &c->corpus, off)) goto corpus_mal;
        off += sd_tbl_size(&c->corpus, off);
        if (sd_tbl_parse(&c->co_ctx, &c->corpus, off)) goto corpus_mal;
    }
    if (c->model.len && sd_model_parse(&c->modelo, &c->model) != 0) {
        set_err(err, SANDHI_E_FORMAT, "model.bin: pesos ilegibles");
        goto fail;
    }
    if (c->dpd_decon.len && sd_tbl_parse(&c->dpd_decon_t, &c->dpd_decon, 0))
        c->dpd_decon_t.n = 0;
    if (c->dpd_dic.len && sd_tbl_parse(&c->dpd_dic_t, &c->dpd_dic, 0))
        c->dpd_dic_t.n = 0;
    return c;

freqs_mal:
    set_err(err, SANDHI_E_FORMAT, "freqs.bin: tablas ilegibles");
    goto fail;
corpus_mal:
    set_err(err, SANDHI_E_FORMAT, "corpus.bin: tablas ilegibles");
fail:
    sandhi_close(c);
    return NULL;
}

void sandhi_close(sandhi_ctx *c) {
    if (!c) return;
    sd_lex_free(&c->lexidx);
    sd_blob_close(&c->lex);
    sd_blob_close(&c->extra);
    sd_blob_close(&c->rules);
    sd_blob_close(&c->freqs);
    sd_blob_close(&c->corpus);
    sd_blob_close(&c->model);
    sd_blob_close(&c->dpd_decon);
    sd_blob_close(&c->dpd_dic);
    free(c);
}

const char *sandhi_manifest_field(const sandhi_ctx *c, const char *clave) {
    static _Thread_local char buf[256];
    if (!c || !clave) return NULL;
    return sd_manifest_str(c->manifest, clave, buf, sizeof buf) == 0 ? buf : NULL;
}

/* -------------------------------------------------------------- workspace */

sandhi_ws *sandhi_ws_new(const sandhi_ctx *ctx, sandhi_err *err) {
    if (!ctx) { set_err(err, SANDHI_E_ARG, "ctx nulo"); return NULL; }
    sandhi_ws *ws = (sandhi_ws *)calloc(1, sizeof *ws);
    if (!ws) { set_err(err, SANDHI_E_MEM, "sin memoria para sandhi_ws"); return NULL; }
    ws->ctx = ctx;
    sd_arena_init(&ws->perm, 128u << 10, ctx->arena_perm_cap);
    sd_arena_init(&ws->scratch, 64u << 10, ctx->arena_scratch_cap);
    sd_arena_init(&ws->out, 8u << 10, (size_t)32 << 20);
    if (ws->perm.oom || ws->scratch.oom || ws->out.oom) {
        sandhi_ws_free(ws);
        set_err(err, SANDHI_E_MEM, "sin memoria para las arenas");
        return NULL;
    }
    return ws;
}

void sandhi_ws_free(sandhi_ws *ws) {
    if (!ws) return;
    sd_arena_destroy(&ws->perm);
    sd_arena_destroy(&ws->scratch);
    sd_arena_destroy(&ws->out);
    free(ws->memo);
    free(ws->memo_slots);
    for (int i = 0; i <= SD_MAX_PARTS_HARD + 1; i++) free(ws->found[i]);
    free(ws->uniq);
    free(ws->dedup_slots);
    free(ws->sort);
    free(ws);
}

static int perm_copy(sd_ws *ws, const uint8_t *bytes, uint32_t n, const uint8_t **out) {
    uint8_t *dst = (uint8_t *)sd_arena_alloc(&ws->perm, n ? n : 1);
    if (!dst) return -1;
    memcpy(dst, bytes, n);
    *out = dst;
    return 0;
}

static void ws_reset(sandhi_ws *ws) {
    sd_arena_reset(&ws->perm);
    sd_arena_reset(&ws->scratch);
    sd_arena_reset(&ws->out);
    ws->res.n = 0;
    ws->res.cands = NULL;
    for (int i = 0; i <= SD_MAX_PARTS_HARD + 1; i++) ws->found_n[i] = 0;
    ws->err_code = SANDHI_OK;
}

/* Cadena UTF-8 con las partes unidas por 0x1F (formato de `sandhi_cand.parts`). */
static const char *parts_utf8(sd_ws *ws, const sd_cand *c) {
    size_t need = 1;
    for (uint16_t i = 0; i < c->n_parts; i++)
        need += sd_encode_len(c->parts[i].bytes, c->parts[i].len) + 1;
    char *s = (char *)sd_arena_alloc(&ws->out, need);
    if (!s) return NULL;
    size_t k = 0;
    for (uint16_t i = 0; i < c->n_parts; i++) {
        if (i) s[k++] = (char)SD_OUT_SEP;
        int r = sd_encode(c->parts[i].bytes, c->parts[i].len, s + k, need - k);
        if (r < 0) return NULL;
        k += (size_t)r;
    }
    s[k] = '\0';
    return s;
}

static const sandhi_result *materializa(sandhi_ws *ws, const sd_clist *clist) {
    sandhi_cand *out = (sandhi_cand *)sd_arena_alloc(
        &ws->out, sizeof(sandhi_cand) * (clist->n ? clist->n : 1));
    if (!out) return NULL;
    for (uint32_t i = 0; i < clist->n; i++) {
        const char *s = parts_utf8(ws, &clist->v[i]);
        if (!s) return NULL;
        out[i].parts = s;
        out[i].n_parts = clist->v[i].n_parts;
        out[i].rule_weight = clist->v[i].weight;
        out[i].prob = 0.0f;
    }
    ws->res.n = clist->n;
    ws->res.cands = out;
    return &ws->res;
}

const sandhi_result *sandhi_pool(sandhi_ws *ws, const char *word_utf8, sandhi_err *err) {
    if (!ws || !word_utf8) { set_err(err, SANDHI_E_ARG, "ws/word nulos"); return NULL; }
    ws_reset(ws);
    size_t n = 0;
    int r = sd_decode(word_utf8, ws->word, SD_MAX_WORD, &n, 1);
    if (r == -2) { set_err(err, SANDHI_E_TOO_LONG, "palabra de más de 512 runas"); return NULL; }
    if (r == -1 || n == 0) {
        /* Carácter fuera del alfabeto: toda parte de un candidato tiene que
         * estar en el lexicón, y el lexicón solo tiene formas pali; además
         * ninguna regla puede sustituir ese carácter (todas las ch_a/ch_b del
         * TSV son pali). Luego el pool es VACÍO, no un error — es lo que hace
         * Python (`gen.split("kodhasamaṅgī")` devuelve []). Para distinguir el
         * caso, usa `sandhi_is_pali`. */
        ws->res.n = 0;
        ws->res.cands = NULL;
        if (err) err->code = SANDHI_OK;
        return &ws->res;
    }
    ws->word_n = (uint32_t)n;

    sd_clist pool;
    if (sd_gen_pool(ws, ws->word, (uint32_t)n, &pool)) {
        set_err(err, ws->err_code ? ws->err_code : SANDHI_E_INTERNO,
                ws->perm.oom || ws->scratch.oom ? "arena agotada en el generador"
                                                : "fallo interno del generador");
        return NULL;
    }
    const sandhi_result *res = materializa(ws, &pool);
    if (!res) { set_err(err, SANDHI_E_ARENA, "arena de salida agotada"); return NULL; }
    if (err) err->code = SANDHI_OK;
    return res;
}

/* Un solo candidato: el caso de Python `cands = [((word,), 0)]`, que es lo que
 * sale cuando la palabra no es pali (o está vacía). El softmax de un elemento
 * es exactamente 1.0, así que no hacen falta rasgos ni modelo. */
static const sandhi_result *resultado_simple(sandhi_ws *ws, const char *word_utf8) {
    size_t l = strlen(word_utf8);
    char *s = (char *)sd_arena_alloc(&ws->out, l + 1);
    if (!s) return NULL;
    memcpy(s, word_utf8, l + 1);
    sandhi_cand *c = (sandhi_cand *)sd_arena_alloc(&ws->out, sizeof(sandhi_cand));
    if (!c) return NULL;
    c[0].parts = s;
    c[0].n_parts = 1;
    c[0].rule_weight = 0;
    c[0].prob = 1.0f;
    ws->res.n = 1;
    ws->res.cands = c;
    return &ws->res;
}

typedef struct { float prob; uint32_t idx; } sd_pidx;

/* (-prob, índice): el desempate estable que torch.argsort no garantiza. */
static int pidx_cmp(const void *A, const void *B) {
    const sd_pidx *a = (const sd_pidx *)A, *b = (const sd_pidx *)B;
    if (a->prob != b->prob) return a->prob > b->prob ? -1 : 1;
    return a->idx < b->idx ? -1 : (a->idx > b->idx ? 1 : 0);
}

const sandhi_result *sandhi_rank(sandhi_ws *ws, const char *word_utf8, int k,
                                 sandhi_err *err) {
    if (!ws || !word_utf8) { set_err(err, SANDHI_E_ARG, "ws/word nulos"); return NULL; }
    ws_reset(ws);
    const sandhi_ctx *ctx = ws->ctx;
    size_t n = 0;
    int r = sd_decode(word_utf8, ws->word, SD_MAX_WORD, &n, 1);
    if (r == -2) { set_err(err, SANDHI_E_TOO_LONG, "palabra de más de 512 runas"); return NULL; }
    if (r == -1 || n == 0) {
        const sandhi_result *res = resultado_simple(ws, word_utf8);
        if (!res) { set_err(err, SANDHI_E_ARENA, "arena de salida agotada"); return NULL; }
        if (err) err->code = SANDHI_OK;
        return res;
    }
    if (!ctx->modelo.hidden) {
        set_err(err, SANDHI_E_DB, "model.bin no cargado: no se puede rankear");
        return NULL;
    }

    sd_clist pool;
    if (sd_gen_pool(ws, ws->word, (uint32_t)n, &pool)) {
        set_err(err, SANDHI_E_ARENA, "arena agotada en el generador");
        return NULL;
    }
    /* Python: cands = pool + [((word,), 0)] — el ∅ SIEMPRE va al final, y eso
     * fija el orden de la suma del softmax. */
    uint32_t nc = pool.n + 1;
    sd_cand *cands = (sd_cand *)sd_arena_alloc(&ws->scratch, sizeof(sd_cand) * nc);
    float *probs = (float *)sd_arena_alloc(&ws->scratch, sizeof(float) * nc);
    sd_pidx *ord = (sd_pidx *)sd_arena_alloc(&ws->scratch, sizeof(sd_pidx) * nc);
    if (!cands || !probs || !ord) {
        set_err(err, SANDHI_E_ARENA, "arena agotada en el ranking");
        return NULL;
    }
    if (pool.n) memcpy(cands, pool.v, sizeof(sd_cand) * pool.n);
    const uint8_t *copia;
    if (perm_copy(ws, ws->word, (uint32_t)n, &copia)) {
        set_err(err, SANDHI_E_ARENA, "arena agotada");
        return NULL;
    }
    sd_part *pp = (sd_part *)sd_arena_alloc(&ws->perm, sizeof(sd_part));
    if (!pp) { set_err(err, SANDHI_E_ARENA, "arena agotada"); return NULL; }
    pp->bytes = copia;
    pp->len = (uint16_t)n;
    cands[pool.n].parts = pp;
    cands[pool.n].n_parts = 1;
    cands[pool.n].weight = 0;

    sd_lits L;
    sd_lits_init(&L);
    float x[SD_NFEAT];
    for (uint32_t i = 0; i < nc; i++) {
        sd_features(ws, ws->word, (uint32_t)n, &cands[i], &L, x);
        sd_normaliza(&ctx->modelo, x);
        probs[i] = sd_model_logit(&ctx->modelo, x);
    }
    sd_softmax(probs, nc, probs);

    for (uint32_t i = 0; i < nc; i++) { ord[i].prob = probs[i]; ord[i].idx = i; }
    qsort(ord, nc, sizeof(sd_pidx), pidx_cmp);
    uint32_t keep = (k <= 0 || (uint32_t)k > nc) ? nc : (uint32_t)k;
    sandhi_cand *out = (sandhi_cand *)sd_arena_alloc(&ws->out, sizeof(sandhi_cand) * keep);
    if (!out) { set_err(err, SANDHI_E_ARENA, "arena de salida agotada"); return NULL; }
    for (uint32_t i = 0; i < keep; i++) {
        const sd_cand *c = &cands[ord[i].idx];
        const char *ps = parts_utf8(ws, c);
        if (!ps) { set_err(err, SANDHI_E_ARENA, "arena de salida agotada"); return NULL; }
        out[i].parts = ps;
        out[i].n_parts = c->n_parts;
        out[i].rule_weight = c->weight;
        out[i].prob = probs[ord[i].idx];
    }
    ws->res.n = keep;
    ws->res.cands = out;
    if (err) err->code = SANDHI_OK;
    return &ws->res;
}

/* ------------------------------------------------- capas de diccionario -- */

/* "a + b + c" -> partes unidas por 0x1F. Verificado sobre los 2.058.093
 * alternativas y las 221.772 constructions: `" + ".join(s.split(" + ")) == s`
 * en el 100 % de los casos, así que partir y recomponer no cambia nada. */
static const char *constr_a_partes(sd_ws *ws, const char *s, size_t n, uint32_t *np) {
    uint32_t cuenta = 1;
    for (size_t i = 0; i + 3 <= n; i++)
        if (s[i] == ' ' && s[i + 1] == '+' && s[i + 2] == ' ') cuenta++;
    char *out = (char *)sd_arena_alloc(&ws->out, n + 1);
    if (!out) return NULL;
    size_t k = 0;
    for (size_t i = 0; i < n; i++) {
        if (i + 3 <= n && s[i] == ' ' && s[i + 1] == '+' && s[i + 2] == ' ') {
            out[k++] = (char)SD_OUT_SEP;
            i += 2;
        } else {
            out[k++] = s[i];
        }
    }
    out[k] = '\0';
    *np = cuenta;
    return out;
}

/* Recorre una tabla por clave UTF-8 y materializa cada valor como candidato.
 *
 * OJO con los separadores (los fija el exportador y NO son el mismo):
 *   dpd_decon.bin: alternativas unidas por 0x1F   -> sep_entrada = 0x1F
 *   dpd_dic.bin  : entradas unidas por 0x1E, y      dentro de cada una,
 *                  `lemma 0x1F construction`         -> sep_entrada = 0x1E
 */
static const sandhi_result *capa(sd_ws *ws, const sd_tbl *t, const char *word,
                                 int con_lemma, uint8_t sep_entrada, sandhi_err *err) {
    ws_reset(ws);
    uint32_t idx;
    if (!t->n || !sd_tbl_find(t, (const uint8_t *)word, strlen(word), &idx)) {
        if (err) err->code = SANDHI_OK;
        return &ws->res;                      /* n = 0 */
    }
    const uint8_t *v = t->vpool + t->voffs[idx];
    size_t vl = (size_t)(t->voffs[idx + 1] - t->voffs[idx]);
    /* contar entradas: 1 por valor separadas por 0x1E */
    uint32_t n = 1;
    for (size_t i = 0; i < vl; i++) if (v[i] == sep_entrada) n++;
    sandhi_cand *out = (sandhi_cand *)sd_arena_alloc(&ws->out, sizeof(sandhi_cand) * n);
    if (!out) { set_err(err, SANDHI_E_ARENA, "arena de salida agotada"); return NULL; }
    size_t ini = 0;
    uint32_t k = 0;
    for (size_t i = 0; i <= vl && k < n; i++) {
        if (i == vl || v[i] == sep_entrada) {
            const char *ent = (const char *)v + ini;
            size_t len = i - ini;
            const char *lemma = NULL;
            const char *constr = ent;
            if (con_lemma) {
                const char *sep = (const char *)memchr(ent, 0x1F, len);
                if (!sep) { ini = i + 1; continue; }
                lemma = (const char *)sd_arena_alloc(&ws->out, (size_t)(sep - ent) + 1);
                if (!lemma) { set_err(err, SANDHI_E_ARENA, "arena agotada"); return NULL; }
                memcpy((char *)lemma, ent, (size_t)(sep - ent));
                ((char *)lemma)[sep - ent] = '\0';
                constr = sep + 1;
                len -= (size_t)(constr - ent);
            }
            const char *parts = constr_a_partes(ws, constr, len, &out[k].n_parts);
            if (!parts) { set_err(err, SANDHI_E_ARENA, "arena agotada"); return NULL; }
            out[k].parts = parts;
            out[k].rule_weight = 0;
            out[k].prob = 0.0f;
            out[k].lemma = lemma;
            k++;
            ini = i + 1;
        }
    }
    ws->res.n = k;
    ws->res.cands = out;
    if (err) err->code = SANDHI_OK;
    return &ws->res;
}

const sandhi_result *sandhi_dpd(sandhi_ws *ws, const char *word_utf8, sandhi_err *err) {
    if (!ws || !word_utf8) { set_err(err, SANDHI_E_ARG, "ws/word nulos"); return NULL; }
    return capa(ws, &ws->ctx->dpd_decon_t, word_utf8, 0, 0x1F, err);
}

const sandhi_result *sandhi_dic(sandhi_ws *ws, const char *word_utf8, sandhi_err *err) {
    if (!ws || !word_utf8) { set_err(err, SANDHI_E_ARG, "ws/word nulos"); return NULL; }
    return capa(ws, &ws->ctx->dpd_dic_t, word_utf8, 1, 0x1E, err);
}

/* ------------------------------------------------------------- utilidades */

int sandhi_flexion_alargada(sandhi_ws *ws, const char *word_utf8, sandhi_err *err) {
    if (!ws || !word_utf8) { set_err(err, SANDHI_E_ARG, "ws/word nulos"); return 0; }
    size_t n = 0;
    int r = sd_decode(word_utf8, ws->word, SD_MAX_WORD, &n, 1);
    if (r || n == 0) return 0;
    uint8_t ult = ws->word[n - 1], breve;
    switch (ult) {
    case 22: breve = 0; break;   /* ā -> a */
    case 23: breve = 7; break;   /* ī -> i */
    case 24: breve = 18; break;  /* ū -> u */
    default: return 0;
    }
    if (sd_lex_has(&ws->ctx->lexidx, ws->word, n)) return 0;
    ws->word[n - 1] = breve;
    int hit = sd_lex_has(&ws->ctx->lexidx, ws->word, n);
    ws->word[n - 1] = ult;
    (void)err;
    return hit;
}

const char **sandhi_reune_ti(sandhi_ws *ws, const char *const *toks, size_t n,
                             size_t *out_n, sandhi_err *err) {
    if (!ws || (!toks && n)) { set_err(err, SANDHI_E_ARG, "ws/toks nulos"); return NULL; }
    sd_arena_reset(&ws->out);
    const char **out = (const char **)sd_arena_alloc(&ws->out, sizeof(char *) * (n ? n : 1));
    if (!out) { set_err(err, SANDHI_E_ARENA, "arena de salida agotada"); return NULL; }
    size_t m = 0;
    for (size_t i = 0; i < n; i++) {
        if (toks[i] && strcmp(toks[i], "ti") == 0 && m > 0) {
            size_t l = strlen(out[m - 1]);
            char *s = (char *)sd_arena_alloc(&ws->out, l + 3);
            if (!s) { set_err(err, SANDHI_E_ARENA, "arena de salida agotada"); return NULL; }
            memcpy(s, out[m - 1], l);
            memcpy(s + l, "ti", 3);
            out[m - 1] = s;
        } else {
            out[m++] = toks[i];
        }
    }
    *out_n = m;
    if (err) err->code = SANDHI_OK;
    return out;
}
