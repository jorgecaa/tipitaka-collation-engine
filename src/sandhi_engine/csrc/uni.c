/* uni.c — UTF-8 ⇄ code-space, NFC mínima del alfabeto pali y limpieza del CLI.
 *
 * Code-space: 1 byte por runa (32 símbolos). Así `len()` de Python (runas) ==
 * número de bytes y los cortes del generador coinciden exactamente.
 *
 * La NFC que hace Python (`unicodedata.normalize("NFC", …)`) se replica con la
 * tabla de composición canónica de los 11 diacríticos pali + ṁ (U+1E41), que no
 * es pali pero `_clean` lo mapea a ṃ. Fuera de esos pares, un carácter
 * desconocido simplemente no es pali — igual que en Python.
 */
#include "internal.h"

const char *const SD_ALPHA = "abcdeghijklmnoprstuvyñāīūḍḥḷṃṅṇṭ";

/* Codepoints en el MISMO orden que los códigos (0..31). */
static const uint32_t SD_CP[SD_ALPHA_LEN] = {
    0x0061, 0x0062, 0x0063, 0x0064, 0x0065, 0x0067, 0x0068, 0x0069,
    0x006A, 0x006B, 0x006C, 0x006D, 0x006E, 0x006F, 0x0070, 0x0072,
    0x0073, 0x0074, 0x0075, 0x0076, 0x0079, 0x00F1, 0x0101, 0x012B,
    0x016B, 0x1E0D, 0x1E25, 0x1E37, 0x1E43, 0x1E45, 0x1E47, 0x1E6D,
};

#define SD_CP_MDOT_ABOVE 0x1E41u   /* ṁ (niggahita tailandesa) */
#define SD_CP_MDOT_ABOVE_UC 0x1E40u /* Ṁ */

typedef struct { uint32_t base, mark, comp; } sd_comp;

/* Composición canónica (NFC) de los pares que produce el alfabeto pali. */
static const sd_comp SD_COMP[] = {
    {0x0061, 0x0304, 0x0101},  /* a + macron  -> ā */
    {0x0069, 0x0304, 0x012B},  /* i + macron  -> ī */
    {0x0075, 0x0304, 0x016B},  /* u + macron  -> ū */
    {0x006E, 0x0303, 0x00F1},  /* n + tilde   -> ñ */
    {0x006E, 0x0307, 0x1E45},  /* n + dot ab. -> ṅ */
    {0x006E, 0x0323, 0x1E47},  /* n + dot bel -> ṇ */
    {0x0064, 0x0323, 0x1E0D},  /* d + dot bel -> ḍ */
    {0x0068, 0x0323, 0x1E25},  /* h + dot bel -> ḥ */
    {0x006C, 0x0323, 0x1E37},  /* l + dot bel -> ḷ */
    {0x006D, 0x0323, 0x1E43},  /* m + dot bel -> ṃ */
    {0x006D, 0x0307, 0x1E41},  /* m + dot ab. -> ṁ (¡no pali!) */
    {0x0074, 0x0323, 0x1E6D},  /* t + dot bel -> ṭ */
};

static int sd_code_of_cp(uint32_t cp) {
    if (cp < 128u) {
        switch (cp) {
        case 'a': return 0;  case 'b': return 1;  case 'c': return 2;
        case 'd': return 3;  case 'e': return 4;  case 'g': return 5;
        case 'h': return 6;  case 'i': return 7;  case 'j': return 8;
        case 'k': return 9;  case 'l': return 10; case 'm': return 11;
        case 'n': return 12; case 'o': return 13; case 'p': return 14;
        case 'r': return 15; case 's': return 16; case 't': return 17;
        case 'u': return 18; case 'v': return 19; case 'y': return 20;
        default: return -1;
        }
    }
    for (int i = 21; i < SD_ALPHA_LEN; i++)
        if (SD_CP[i] == cp) return i;
    return -1;
}

static uint32_t sd_compose(uint32_t base, uint32_t mark) {
    for (size_t i = 0; i < sizeof(SD_COMP) / sizeof(SD_COMP[0]); i++)
        if (SD_COMP[i].base == base && SD_COMP[i].mark == mark) return SD_COMP[i].comp;
    return 0;
}

uint32_t sd_utf8_get(const char *s, size_t n, size_t *used) {
    const uint8_t *p = (const uint8_t *)s;
    if (n == 0) { *used = 0; return 0xFFFFFFFFu; }
    uint8_t c = p[0];
    if (c < 0x80u) { *used = 1; return c; }
    if ((c & 0xE0u) == 0xC0u && n >= 2) {
        *used = 2;
        return ((uint32_t)(c & 0x1Fu) << 6) | (p[1] & 0x3Fu);
    }
    if ((c & 0xF0u) == 0xE0u && n >= 3) {
        *used = 3;
        return ((uint32_t)(c & 0x0Fu) << 12) | ((uint32_t)(p[1] & 0x3Fu) << 6) |
               (p[2] & 0x3Fu);
    }
    if ((c & 0xF8u) == 0xF0u && n >= 4) {
        *used = 4;
        return ((uint32_t)(c & 0x07u) << 18) | ((uint32_t)(p[1] & 0x3Fu) << 12) |
               ((uint32_t)(p[2] & 0x3Fu) << 6) | (p[3] & 0x3Fu);
    }
    *used = 1;
    return 0xFFFFFFFFu;   /* byte inválido */
}

int sd_utf8_put(uint32_t cp, char *out) {
    if (cp < 0x80u) { out[0] = (char)cp; return 1; }
    if (cp < 0x800u) {
        out[0] = (char)(0xC0u | (cp >> 6));
        out[1] = (char)(0x80u | (cp & 0x3Fu));
        return 2;
    }
    if (cp < 0x10000u) {
        out[0] = (char)(0xE0u | (cp >> 12));
        out[1] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
        out[2] = (char)(0x80u | (cp & 0x3Fu));
        return 3;
    }
    out[0] = (char)(0xF0u | (cp >> 18));
    out[1] = (char)(0x80u | ((cp >> 12) & 0x3Fu));
    out[2] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
    out[3] = (char)(0x80u | (cp & 0x3Fu));
    return 4;
}

/* Decodifica UTF-8 y aplica la composición NFC. Si `niggahita_a_ṃ` es 1,
 * ṁ (U+1E41) y Ṁ se mapean a ṃ — es lo que hace `_clean` con `.translate`. */
static int sd_to_cps(const char *s, size_t n, uint32_t *out, size_t outcap,
                     size_t *out_n, int niggahita_a_m) {
    size_t i = 0, k = 0;
    while (i < n) {
        size_t used = 0;
        uint32_t cp = sd_utf8_get(s + i, n - i, &used);
        if (cp == 0xFFFFFFFFu) return -1;
        i += used;
        /* ¿marca combinante que compone con el carácter anterior? */
        uint32_t comp = k ? sd_compose(out[k - 1], cp) : 0;
        if (comp) { out[k - 1] = comp; continue; }
        if (k >= outcap) return -2;
        out[k++] = cp;
    }
    if (niggahita_a_m)
        for (size_t j = 0; j < k; j++)
            if (out[j] == SD_CP_MDOT_ABOVE || out[j] == SD_CP_MDOT_ABOVE_UC)
                out[j] = 0x1E43u;   /* ṃ */
    *out_n = k;
    return 0;
}

/* `estricto=1`: sin composición NFC y sin mapear ṁ -> ṃ, es decir la semántica
 * de `RuleBaseSplitter.split` (Python NO normaliza: eso lo hace `_clean` antes).
 * Con componer aquí, una palabra NFD daba candidatos que Python no da. */
int sd_decode(const char *utf8, uint8_t *out, size_t outcap, size_t *out_n, int estricto) {
    uint32_t cps[SD_MAX_WORD * 2];
    size_t n = strlen(utf8), nc = 0;
    if (n > SD_MAX_WORD * 4) return -2;
    int r;
    if (estricto) {
        /* decodifica sin componer: un carácter desconocido no es pali */
        size_t i = 0;
        while (i < n) {
            size_t used = 0;
            uint32_t cp = sd_utf8_get(utf8 + i, n - i, &used);
            if (cp == 0xFFFFFFFFu) return -1;
            i += used;
            if (nc >= SD_MAX_WORD * 2) return -2;
            cps[nc++] = cp;
        }
        r = 0;
    } else {
        r = sd_to_cps(utf8, n, cps, SD_MAX_WORD * 2, &nc, 1);
    }
    if (r) return r;
    if (nc > outcap) return -2;
    for (size_t i = 0; i < nc; i++) {
        int c = sd_code_of_cp(cps[i]);
        if (c < 0) return -1;
        out[i] = (uint8_t)c;
    }
    *out_n = nc;
    return 0;
}

size_t sd_encode_len(const uint8_t *codes, size_t n) {
    size_t total = 0;
    for (size_t i = 0; i < n; i++) {
        uint32_t cp = SD_CP[codes[i]];
        total += (cp < 0x80u) ? 1u : (cp < 0x800u) ? 2u : 3u;
    }
    return total;
}

int sd_encode(const uint8_t *codes, size_t n, char *out, size_t outcap) {
    size_t k = 0;
    for (size_t i = 0; i < n; i++) {
        char tmp[4];
        int l = sd_utf8_put(SD_CP[codes[i]], tmp);
        if (k + (size_t)l >= outcap) return -1;
        memcpy(out + k, tmp, (size_t)l);
        k += (size_t)l;
    }
    out[k] = '\0';
    return (int)k;
}

/* -- limpieza (réplica de `cli._clean`) ---------------------------------- */

static int sd_is_space_cp(uint32_t cp) {
    return cp == 0x20u || (cp >= 0x09u && cp <= 0x0Du) || cp == 0x85u ||
           cp == 0xA0u || cp == 0x1680u || (cp >= 0x2000u && cp <= 0x200Au) ||
           cp == 0x2028u || cp == 0x2029u || cp == 0x202Fu || cp == 0x205Fu ||
           cp == 0x3000u;
}

static int sd_is_punct_cp(uint32_t cp) {
    switch (cp) {
    case '.': case ',': case ';': case ':': case '!': case '?':
    case '\'': case '"': case '(': case ')': case '[': case ']':
    case 0x201Cu: case 0x201Du: case 0x2018u: case 0x2019u:
        return 1;
    default:
        return 0;
    }
}

/* Devuelve el número de codepoints de la limpieza, -1 si UTF-8 inválido. */
static int sd_clean_cps(const char *tok, uint32_t *out, size_t outcap) {
    size_t n = strlen(tok), nc = 0;
    if (sd_to_cps(tok, n, out, outcap, &nc, 1)) return -1;
    size_t ini = 0, fin = nc;
    while (ini < fin && sd_is_space_cp(out[ini])) ini++;
    while (fin > ini && sd_is_space_cp(out[fin - 1])) fin--;
    while (ini < fin && sd_is_punct_cp(out[ini])) ini++;
    while (fin > ini && sd_is_punct_cp(out[fin - 1])) fin--;
    if (ini) memmove(out, out + ini, (fin - ini) * sizeof(uint32_t));
    return (int)(fin - ini);
}

int sandhi_is_pali(const char *word_utf8) {
    if (!word_utf8 || !*word_utf8) return 0;
    uint32_t cps[SD_MAX_WORD * 2];
    size_t nc = 0;
    if (sd_to_cps(word_utf8, strlen(word_utf8), cps, SD_MAX_WORD * 2, &nc, 0)) return 0;
    if (nc == 0 || nc > SD_MAX_WORD) return 0;
    for (size_t i = 0; i < nc; i++)
        if (sd_code_of_cp(cps[i]) < 0) return 0;
    return 1;
}

const char *sandhi_clean(sandhi_ws *ws, const char *token_utf8, sandhi_err *err) {
    if (!ws || !token_utf8) {
        if (err) { err->code = SANDHI_E_ARG; snprintf(err->msg, sizeof err->msg, "ws/token nulos"); }
        return NULL;
    }
    uint32_t cps[SD_MAX_WORD * 4];
    int nc = sd_clean_cps(token_utf8, cps, SD_MAX_WORD * 4);
    if (nc < 0) {
        if (err) { err->code = SANDHI_E_ARG; snprintf(err->msg, sizeof err->msg, "UTF-8 inválido"); }
        return NULL;
    }
    size_t need = 0;
    for (int i = 0; i < nc; i++) {
        uint32_t cp = cps[i];
        need += (cp < 0x80u) ? 1u : (cp < 0x800u) ? 2u : 3u;
    }
    char *out = (char *)sd_arena_alloc(&ws->out, need + 1);
    if (!out) {
        if (err) { err->code = SANDHI_E_ARENA; snprintf(err->msg, sizeof err->msg, "arena agotada"); }
        return NULL;
    }
    size_t k = 0;
    for (int i = 0; i < nc; i++) k += (size_t)sd_utf8_put(cps[i], out + k);
    out[k] = '\0';
    if (err) err->code = SANDHI_OK;
    return out;
}
