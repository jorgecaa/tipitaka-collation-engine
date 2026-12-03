/* sandhi.h — motor C de segmentación de sandhi pali (Fase C1).
 *
 * Contrato público. Sin dependencias: solo libc/libm. Sin I/O, sin estado
 * global, sin `exit()`; todo por códigos de retorno.
 *
 * REGLAS DE VIDA (el 90 % de los bugs posibles están aquí):
 *   1. `sandhi_ctx` es inmutable y compartible entre hilos. No se libera
 *      mientras haya `sandhi_ws` vivos que lo referencien.
 *   2. `sandhi_ws` NO es compartible entre hilos: es una arena por hilo.
 *   3. Los punteros devueltos por `sandhi_pool`/`sandhi_clean`/... apuntan a la
 *      arena del `ws` y son válidos **hasta la siguiente llamada sobre ese ws**.
 *
 * El C no limpia la entrada por su cuenta: `sandhi_pool` espera una palabra YA
 * limpia (`sandhi_clean`), exactamente como `cli.rank` en Python.
 */
#ifndef SANDHI_H
#define SANDHI_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SANDHI_VERSION          "0.1.0-c4"
#define SANDHI_FEATURES_VERSION "v3"   /* debe coincidir con features.py */
#define SANDHI_FORMAT_VERSION   1

typedef struct sandhi_ctx sandhi_ctx;   /* inmutable, compartible */
typedef struct sandhi_ws  sandhi_ws;    /* arena, un hilo por ws   */

enum sandhi_code {
    SANDHI_OK = 0,
    SANDHI_E_ARG = 1,       /* argumento inválido (puntero nulo, k negativo...) */
    SANDHI_E_IO = 2,        /* no se pudo abrir/mapear un artefacto */
    SANDHI_E_FORMAT = 3,    /* artefacto corrupto o de otro `kind` */
    SANDHI_E_VERSION = 4,   /* features_version / format_version distintos */
    SANDHI_E_DB = 5,        /* falta un artefacto requerido */
    SANDHI_E_MEM = 6,       /* sin memoria */
    SANDHI_E_ARENA = 7,     /* arena agotada (palabra patológica) */
    SANDHI_E_TOO_LONG = 8,  /* palabra de más de SANDHI_MAX_WORD runas */
    SANDHI_E_INTERNO = 9,
    SANDHI_E_NOIMPLEM = 10  /* función de una etapa posterior (C2+) */
};

#define SANDHI_MAX_WORD 512

typedef struct {
    int  code;
    char msg[256];
} sandhi_err;

/* Un candidato. `parts` es UTF-8 con las partes unidas por '\x1f' (0x1F, que
 * nunca aparece dentro de UTF-8 válido). `prob` solo se rellena en `rank` (C2). */
typedef struct {
    const char *parts;
    uint32_t    n_parts;
    uint32_t    rule_weight;
    float       prob;
    const char *lemma;      /* SOLO lo rellena `sandhi_dic`; NULL en el resto */
} sandhi_cand;

typedef struct {
    size_t            n;
    const sandhi_cand *cands;   /* orden de Python: (weight, n_parts) estable */
} sandhi_result;

/* -- ciclo de vida ------------------------------------------------------- */

sandhi_ctx *sandhi_open(const char *dir, sandhi_err *err);
void        sandhi_close(sandhi_ctx *ctx);
sandhi_ws  *sandhi_ws_new(const sandhi_ctx *ctx, sandhi_err *err);
void        sandhi_ws_free(sandhi_ws *ws);

/* -- inferencia ---------------------------------------------------------- */

/* Pool del generador SIN el candidato ∅, en el orden exacto de
 * `RuleBaseSplitter.split(word, k=1024)` — el objeto de la paridad C1. */
const sandhi_result *sandhi_pool(sandhi_ws *ws, const char *word_utf8, sandhi_err *err);

/* Ranking completo (pool + ∅, softmax del reranker). Etapa C2. */
const sandhi_result *sandhi_rank(sandhi_ws *ws, const char *word_utf8, int k,
                                 sandhi_err *err);

/* Capas de diccionario (NO pasan por el modelo). Devuelven las alternativas
 * precomputadas de DPD: `dpd:` = `lookup.deconstructor`, `dic:` =
 * `dpd_headwords.construction` ya filtrada. Punteros válidos hasta la siguiente
 * llamada sobre el mismo `ws`. */
const sandhi_result *sandhi_dpd(sandhi_ws *ws, const char *word_utf8, sandhi_err *err);
const sandhi_result *sandhi_dic(sandhi_ws *ws, const char *word_utf8, sandhi_err *err);

/* -- utilidades (réplica del preprocesado del CLI Python) ---------------- */

/* NFC mínima del alfabeto pali + strip de espacios y del set de puntuación
 * del CLI + `ṁ`→`ṃ`. Devuelve "" si la entrada queda vacía. */
const char *sandhi_clean(sandhi_ws *ws, const char *token_utf8, sandhi_err *err);

/* 1 si todos los caracteres están en el alfabeto pali romano (32 símbolos). */
int sandhi_is_pali(const char *word_utf8);

/* Aviso morfológico (vocal final larga ante `ti`). NO toca el ranking. */
int sandhi_flexion_alargada(sandhi_ws *ws, const char *word_utf8, sandhi_err *err);

/* Reúne el enclítico `ti` con el token anterior (corrección de Jorge). */
const char **sandhi_reune_ti(sandhi_ws *ws, const char *const *toks, size_t n,
                             size_t *out_n, sandhi_err *err);

/* -- introspección ------------------------------------------------------- */

const char *sandhi_version(void);
const char *sandhi_strerror(int code);
const char *sandhi_manifest_field(const sandhi_ctx *ctx, const char *clave);

#ifdef __cplusplus
}
#endif
#endif /* SANDHI_H */
