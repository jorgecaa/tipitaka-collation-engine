/* internal.h — tripas del motor. No es API pública. */
#ifndef SD_INTERNAL_H
#define SD_INTERNAL_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sandhi.h"

/* alias cortos para las tripas (declarados antes de usarse) */
typedef sandhi_ws  sd_ws;
typedef sandhi_ctx sd_ctx;

#define SD_MAX_PARTS_HARD 16
#define SD_BEAM_HARD      4096
#define SD_NCODES         32
#define SD_MAX_WORD       SANDHI_MAX_WORD
#define SD_SEP            0xFFu   /* separador interno en code-space */
#define SD_OUT_SEP        0x1Fu   /* separador de partes en la salida UTF-8 */
#define SD_ALPHA_LEN      32

/* ---------------------------------------------------------------- sha256 */
typedef struct {
    uint32_t h[8];
    uint64_t len;
    uint8_t  buf[64];
    size_t   buflen;
} sd_sha256;

void sd_sha_init(sd_sha256 *s);
void sd_sha_update(sd_sha256 *s, const void *data, size_t n);
void sd_sha_final(sd_sha256 *s, uint8_t out[32]);

/* ----------------------------------------------------------------- arena
 *
 * Arena por BLOQUES enlazados: las asignaciones NUNCA se mueven.
 * La primera versión usaba `realloc` y produjo un use-after-realloc (los
 * punteros a partes y a claves del memo se invalidaban al crecer). Con bloques
 * estables, todo el código puede usar punteros y no offsets.
 */
typedef struct sd_chunk {
    struct sd_chunk *next;
    size_t           cap;
    size_t           used;
} sd_chunk;

typedef struct {
    sd_chunk *head;        /* bloque actual */
    size_t    chunk_size;
    size_t    cap_max;
    size_t    total;
    int       oom;
} sd_arena;

void  sd_arena_init(sd_arena *a, size_t chunk_size, size_t cap_max);
void  sd_arena_reset(sd_arena *a);      /* libera todo menos el primer bloque */
void *sd_arena_alloc(sd_arena *a, size_t n);
void  sd_arena_destroy(sd_arena *a);

/* ------------------------------------------------------- artefactos mmap */
typedef struct {
    int            fd;
    const uint8_t *map;
    size_t         maplen;
    const uint8_t *payload;
    size_t         len;
    uint32_t       kind;
    uint32_t       format;
    uint64_t       count;
    uint8_t        sha[32];
} sd_blob;

int  sd_blob_open(sd_blob *b, const char *path, uint32_t kind_esperado, sandhi_err *err);
void sd_blob_close(sd_blob *b);

/* manifiesto: texto `clave=valor`, una por línea */
int  sd_manifest_load(char *dst, size_t dstlen, const char *dir, sandhi_err *err);
int  sd_manifest_str(const char *manifest, const char *clave, char *out, size_t outlen);
long sd_manifest_int(const char *manifest, const char *clave, long def);

/* Tabla empaquetada por `pack_table` del exportador:
 *   u32 n · u32 pool_len · u32 vkind · u32 koffs[n+1] · u8 kpool[pool_len]
 *   vkind 1: u32 vals[n] · vkind 2: u32 vpool_len · u32 voffs[n+1] · u8 vpool[] */
typedef struct {
    uint32_t n, pool_len, vkind;
    const uint32_t *koffs;
    const uint8_t  *kpool;
    const uint32_t *vals;
    const uint32_t *voffs;
    const uint8_t  *vpool;
} sd_tbl;

int  sd_tbl_parse(sd_tbl *t, const sd_blob *b, size_t offset);
size_t sd_tbl_size(const sd_blob *b, size_t offset);
/* Búsqueda binaria por clave (las tablas vienen ordenadas por bytes). */
int  sd_tbl_find(const sd_tbl *t, const uint8_t *k, size_t n, uint32_t *idx_out);

/* ------------------------------------------------------------ code-space */
extern const char *const SD_ALPHA;   /* los 32 símbolos, en orden de código */

int      sd_decode(const char *utf8, uint8_t *out, size_t outcap, size_t *out_n,
                   int estricto);
int      sd_encode(const uint8_t *codes, size_t n, char *out, size_t outcap);
size_t   sd_encode_len(const uint8_t *codes, size_t n);
uint32_t sd_utf8_get(const char *s, size_t n, size_t *used);
int      sd_utf8_put(uint32_t cp, char *out);

/* ---------------------------------------------------------------- léxico */
typedef struct {
    const sd_tbl *t;
    uint32_t     *slots;   /* idx+1; 0 = vacío */
    uint32_t      mask;
} sd_lexidx;

int  sd_lex_build(sd_lexidx *ix, const sd_tbl *t, sandhi_err *err);
void sd_lex_free(sd_lexidx *ix);
int  sd_lex_has(const sd_lexidx *ix, const uint8_t *k, size_t n);
/* El generador usa base | extra (consonantes de enlace); los rasgos y
 * `flexion_alargada` usan SOLO la base, como Python. */
int  sd_lex_has_gen(const sd_ws *ws, const uint8_t *k, size_t n);

/* ---------------------------------------------------------------- reglas */
typedef struct {
    uint32_t       index;
    uint16_t       weight;
    uint8_t        cha, chb;
    const uint8_t *ch1;
    uint8_t        l1;
    const uint8_t *ch2;
    uint8_t        l2;
} sd_rule;

typedef struct { uint32_t first, n; } sd_rlist;

typedef struct {
    sd_rule rules[1024];
    uint16_t order[1024];   /* orden por par (no se asume contigüidad en el TSV) */
    uint32_t n_rules;
    sd_rlist idx[SD_NCODES][SD_NCODES];
    int      init;
} sd_rules;

int  sd_rules_build(sd_rules *r, const sd_blob *b, sandhi_err *err);
const sd_rlist *sd_rules_for(const sd_rules *r, uint8_t a, uint8_t b);

/* ------------------------------------------------------------ candidatos
 * Punta a memoria del arena permanente, que nunca se mueve (§ arena). */
typedef struct { const uint8_t *bytes; uint16_t len; } sd_part;
typedef struct { const sd_part *parts; uint16_t n_parts, weight; } sd_cand;
typedef struct { const sd_cand *v; uint32_t n; } sd_clist;
typedef struct { uint16_t weight, n_parts; uint32_t idx; } sd_sortent;

typedef struct {
    const uint8_t *key;
    uint32_t       key_len;
    uint16_t       max_parts;   /* R7: la clave de Python es (palabra, max_parts) */
    uint32_t       hash;
    sd_clist       list;
} sd_memo_ent;

/* kinds de artefacto (los escribe tools/export_c_artifacts.py) */
enum { SD_K_MODEL = 1, SD_K_LEXICON = 2, SD_K_RULES = 3, SD_K_FREQS = 4,
       SD_K_CORPUS = 5, SD_K_DPD_DECON = 6, SD_K_DPD_DIC = 7, SD_K_EXTRA = 8 };

/* ---------------------------------------------------------------- modelo */
#define SD_NFEAT      23
#define SD_HIDDEN_MAX 256

typedef struct {
    uint32_t     in_dim, hidden;
    const float *W1, *b1, *W2, *b2, *W3, *b3, *mean, *std;
} sd_model;

typedef struct {
    uint8_t iti[3], api[3], eva[3], iva[3], ca[2], pana[4], nasal[1], mva[3];
} sd_lits;

int   sd_model_parse(sd_model *m, const sd_blob *b);
void  sd_normaliza(const sd_model *m, float x[SD_NFEAT]);
float sd_model_logit(const sd_model *m, const float *x);
void  sd_softmax(const float *z, size_t n, float *out);

void  sd_lits_init(sd_lits *l);
void  sd_features(const sd_ws *ws, const uint8_t *word, uint32_t wn,
                  const sd_cand *c, const sd_lits *l, float out[SD_NFEAT]);

/* ------------------------------------------------------------- ctx y ws */
#define SD_MANIFEST_MAX 8192

struct sandhi_ctx {
    char    dir[1024];
    sd_blob lex, rules, freqs, corpus, dpd_decon, dpd_dic, model, extra;
    sd_tbl  extra_t;
    sd_tbl  dpd_decon_t, dpd_dic_t;
    sd_tbl  lex_t, rules_t_unused, fr_first, fr_last, fr_any,
            co_uni, co_big, co_ctx;
    sd_lexidx lexidx;
    sd_rules  rules_v;
    sd_model  modelo;
    uint32_t  gen_beam, gen_max_parts, gen_max_candidates, gen_min_part_len;
    size_t    arena_perm_cap, arena_scratch_cap;
    char      manifest[SD_MANIFEST_MAX];
};

struct sandhi_ws {
    const sandhi_ctx *ctx;
    sd_arena perm;      /* resultados y bytes de partes (sobrevive a la llamada) */
    sd_arena scratch;   /* memo: claves de subproblemas                            */
    sd_arena out;       /* sandhi_cand[] + cadenas UTF-8 del resultado             */
    uint8_t  word[SD_MAX_WORD];
    uint32_t word_n;
    sandhi_result res;
    char     err[256];
    int      err_code;

    /* memo (subcadena, max_parts) -> lista rankeada. Pura caché. */
    sd_memo_ent *memo;
    uint32_t    *memo_slots;
    uint32_t     memo_n, memo_cap, memo_mask;
    /* Una lista `found` POR NIVEL de recursión: cada `_decompose` de Python
     * tiene la suya, y compartir una sola borraba lo acumulado por el padre. */
    sd_cand     *found[SD_MAX_PARTS_HARD + 2];
    uint32_t     found_n[SD_MAX_PARTS_HARD + 2];
    uint32_t     found_cap[SD_MAX_PARTS_HARD + 2];
    sd_cand     *uniq;
    uint32_t     uniq_cap;
    uint32_t    *dedup_slots;
    uint32_t     dedup_cap;
    sd_sortent  *sort;
    uint32_t     sort_cap;
};

/* gen.c */
int sd_gen_pool(sandhi_ws *ws, const uint8_t *word, uint32_t n, sd_clist *out);

/* hash FNV-1a de 32 bits */
static inline uint32_t sd_hash(const void *p, size_t n) {
    const uint8_t *b = (const uint8_t *)p;
    uint32_t h = 2166136261u;
    for (size_t i = 0; i < n; i++) { h ^= b[i]; h *= 16777619u; }
    return h;
}

#endif /* SD_INTERNAL_H */
