/* model.c — forward del reranker (`mode=feat`) y softmax.
 *
 * El checkpoint de producción es `mode="feat"`: 3 lineales (23→64→64→1) más
 * ReLU. Nada de CNN: el encoder de caracteres se descartó en WS4. Del
 * checkpoint solo se usa `head` (y `mean`/`std`), así que el "modelo" son
 * 5.761 float32 — no hace falta torch.
 *
 * Precisión (R5): la normalización es float32 con división real y el forward
 * acumula en float32 en el orden de `x[i]` ascendente. torch usa GEMM de BLAS,
 * que puede reasociar la suma: las diferencias son de últimos bits y la
 * verificación las mide en vez de suponerlas.
 *
 * El formato asume IEEE-754 float32 little-endian (x86-64, AArch64).
 */
#include <math.h>

#include "internal.h"

int sd_model_parse(sd_model *m, const sd_blob *b) {
    memset(m, 0, sizeof *m);
    if (b->len < 8) return -1;
    m->in_dim = (uint32_t)b->payload[0] | ((uint32_t)b->payload[1] << 8) |
                ((uint32_t)b->payload[2] << 16) | ((uint32_t)b->payload[3] << 24);
    m->hidden = (uint32_t)b->payload[4] | ((uint32_t)b->payload[5] << 8) |
                ((uint32_t)b->payload[6] << 16) | ((uint32_t)b->payload[7] << 24);
    if (m->in_dim != SD_NFEAT || m->hidden == 0 || m->hidden > SD_HIDDEN_MAX) return -1;
    const float *f = (const float *)(const void *)(b->payload + 8);
    size_t nfl = (size_t)m->hidden * m->in_dim + m->hidden +
                 (size_t)m->hidden * m->hidden + m->hidden + m->hidden + 1 +
                 2u * m->in_dim;
    if (8u + nfl * sizeof(float) > b->len) return -1;
    m->W1 = f; f += (size_t)m->hidden * m->in_dim;
    m->b1 = f; f += m->hidden;
    m->W2 = f; f += (size_t)m->hidden * m->hidden;
    m->b2 = f; f += m->hidden;
    m->W3 = f; f += m->hidden;
    m->b3 = f; f += 1;
    m->mean = f; f += m->in_dim;
    m->std = f;
    return 0;
}

void sd_normaliza(const sd_model *m, float x[SD_NFEAT]) {
    for (uint32_t i = 0; i < m->in_dim; i++) x[i] = (x[i] - m->mean[i]) / m->std[i];
}

float sd_model_logit(const sd_model *m, const float *x) {
    float h1[SD_HIDDEN_MAX], h2[SD_HIDDEN_MAX];
    for (uint32_t j = 0; j < m->hidden; j++) {
        const float *w = m->W1 + (size_t)j * m->in_dim;
        float acc = m->b1[j];
        for (uint32_t i = 0; i < m->in_dim; i++) acc += w[i] * x[i];
        h1[j] = acc > 0.0f ? acc : 0.0f;
    }
    for (uint32_t j = 0; j < m->hidden; j++) {
        const float *w = m->W2 + (size_t)j * m->hidden;
        float acc = m->b2[j];
        for (uint32_t i = 0; i < m->hidden; i++) acc += w[i] * h1[i];
        h2[j] = acc > 0.0f ? acc : 0.0f;
    }
    float logit = m->b3[0];
    for (uint32_t j = 0; j < m->hidden; j++) logit += m->W3[j] * h2[j];
    return logit;
}

/* softmax de torch: restar el máximo, exp, dividir por la suma */
void sd_softmax(const float *z, size_t n, float *out) {
    if (n == 0) return;
    float mx = z[0];
    for (size_t i = 1; i < n; i++) if (z[i] > mx) mx = z[i];
    float suma = 0.0f;
    for (size_t i = 0; i < n; i++) {
        out[i] = expf(z[i] - mx);
        suma += out[i];
    }
    for (size_t i = 0; i < n; i++) out[i] /= suma;
}
