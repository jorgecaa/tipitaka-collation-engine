/* art.c — mmap de artefactos, tablas empaquetadas y manifiesto. */
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#include "internal.h"

static const uint8_t SD_MAGIC[8] = {'S', 'N', 'D', 'H', 'A', 'R', 'T', '\0'};

static uint32_t rd_u32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}
static uint64_t rd_u64(const uint8_t *p) {
    return (uint64_t)rd_u32(p) | ((uint64_t)rd_u32(p + 4) << 32);
}

static void set_err(sandhi_err *err, int code, const char *msg) {
    if (!err) return;
    err->code = code;
    snprintf(err->msg, sizeof err->msg, "%s", msg);
}

/* Para mensajes con un nombre de fichero: se recorta a mano en vez de usar un
 * formato variable (así `-Wformat-nonliteral` no tiene nada que objetar). */
static void set_err_path(sandhi_err *err, int code, const char *prefijo, const char *ruta) {
    char buf[256];
    snprintf(buf, sizeof buf, "%s%.180s", prefijo, ruta ? ruta : "");
    set_err(err, code, buf);
}

int sd_blob_open(sd_blob *b, const char *path, uint32_t kind_esperado, sandhi_err *err) {
    memset(b, 0, sizeof *b);
    b->fd = -1;
    int fd = open(path, O_RDONLY);
    if (fd < 0) { set_err_path(err, SANDHI_E_IO, "no se pudo abrir ", path); return -1; }
    struct stat st;
    if (fstat(fd, &st) != 0 || st.st_size < 64) {
        close(fd);
        set_err_path(err, SANDHI_E_FORMAT, "artefacto vacío o truncado: ", path);
        return -1;
    }
    void *map = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    if (map == MAP_FAILED) {
        close(fd);
        set_err_path(err, SANDHI_E_IO, "mmap falló: ", path);
        return -1;
    }
    const uint8_t *m = (const uint8_t *)map;
    if (memcmp(m, SD_MAGIC, 8) != 0) {
        munmap(map, (size_t)st.st_size); close(fd);
        set_err_path(err, SANDHI_E_FORMAT, "magic inválido: ", path);
        return -1;
    }
    b->fd = fd;
    b->map = m;
    b->maplen = (size_t)st.st_size;
    b->format = rd_u32(m + 8);
    b->kind = rd_u32(m + 12);
    b->count = rd_u64(m + 16);
    uint64_t plen = rd_u64(m + 24);
    memcpy(b->sha, m + 32, 32);
    b->payload = m + 64;
    b->len = (size_t)st.st_size - 64;
    if (b->format != SANDHI_FORMAT_VERSION) {
        sd_blob_close(b);
        set_err_path(err, SANDHI_E_VERSION, "format_version distinto en ", path);
        return -1;
    }
    if (kind_esperado && b->kind != kind_esperado) {
        sd_blob_close(b);
        set_err_path(err, SANDHI_E_FORMAT, "kind inesperado en ", path);
        return -1;
    }
    if (plen != b->len) {
        sd_blob_close(b);
        set_err_path(err, SANDHI_E_FORMAT, "payload_len no cuadra en ", path);
        return -1;
    }
    return 0;
}

void sd_blob_close(sd_blob *b) {
    if (b->map) munmap((void *)b->map, b->maplen);
    if (b->fd >= 0) close(b->fd);
    memset(b, 0, sizeof *b);
    b->fd = -1;
}

int sd_tbl_parse(sd_tbl *t, const sd_blob *b, size_t offset) {
    memset(t, 0, sizeof *t);
    if (offset + 12 > b->len) return -1;
    const uint8_t *p = b->payload + offset;
    t->n = rd_u32(p);
    t->pool_len = rd_u32(p + 4);
    t->vkind = rd_u32(p + 8);
    size_t kend = 12 + 4 * ((size_t)t->n + 1) + t->pool_len;
    if (offset + kend > b->len) return -1;
    t->koffs = (const uint32_t *)(const void *)(p + 12);
    t->kpool = p + 12 + 4 * ((size_t)t->n + 1);
    size_t vstart = (kend + 3u) & ~(size_t)3u;   /* el exportador alinea a 4 */
    if (t->vkind == 1) {
        if (offset + vstart + 4 * (size_t)t->n > b->len) return -1;
        t->vals = (const uint32_t *)(const void *)(p + vstart);
    } else if (t->vkind == 2) {
        if (offset + vstart + 4 > b->len) return -1;
        uint32_t vpool_len = rd_u32(p + vstart);
        t->voffs = (const uint32_t *)(const void *)(p + vstart + 4);
        t->vpool = p + vstart + 4 + 4 * ((size_t)t->n + 1);
        if (offset + vstart + 4 + 4 * ((size_t)t->n + 1) + vpool_len > b->len) return -1;
    }
    return 0;
}

size_t sd_tbl_size(const sd_blob *b, size_t offset) {
    if (offset + 12 > b->len) return 0;
    const uint8_t *p = b->payload + offset;
    uint32_t n = rd_u32(p), pool_len = rd_u32(p + 4), vkind = rd_u32(p + 8);
    size_t kend = 12 + 4 * ((size_t)n + 1) + pool_len;
    size_t vstart = (kend + 3u) & ~(size_t)3u;
    size_t total = vstart;
    if (vkind == 1) total += 4 * (size_t)n;
    else if (vkind == 2 && offset + vstart + 4 <= b->len)
        total += 4 + 4 * ((size_t)n + 1) + rd_u32(p + vstart);
    return (total + 3u) & ~(size_t)3u;
}

int sd_tbl_find(const sd_tbl *t, const uint8_t *k, size_t n, uint32_t *idx_out) {
    uint32_t lo = 0, hi = t->n;
    while (lo < hi) {
        uint32_t mid = lo + (hi - lo) / 2;
        uint32_t a = t->koffs[mid], b = t->koffs[mid + 1];
        size_t len = (size_t)(b - a);
        size_t m = len < n ? len : n;
        int c = m ? memcmp(t->kpool + a, k, m) : 0;
        if (c == 0) c = (len < n) ? -1 : (len > n) ? 1 : 0;
        if (c == 0) { if (idx_out) *idx_out = mid; return 1; }
        if (c < 0) lo = mid + 1; else hi = mid;
    }
    return 0;
}

/* ----------------------------------------------------------- manifiesto */

int sd_manifest_load(char *dst, size_t dstlen, const char *dir, sandhi_err *err) {
    char path[1200];
    snprintf(path, sizeof path, "%s/manifest.txt", dir);
    FILE *fh = fopen(path, "rb");
    if (!fh) { set_err_path(err, SANDHI_E_DB, "falta ", path); return -1; }
    size_t got = fread(dst, 1, dstlen - 1, fh);
    fclose(fh);
    dst[got] = '\0';
    return 0;
}

static int linea_igual(const char *p, const char *fin, const char *clave, size_t klen) {
    return (size_t)(fin - p) > klen && p[klen] == '=' && memcmp(p, clave, klen) == 0;
}

int sd_manifest_str(const char *manifest, const char *clave, char *out, size_t outlen) {
    size_t klen = strlen(clave);
    for (const char *p = manifest; *p;) {
        const char *fin = strchr(p, '\n');
        if (!fin) fin = p + strlen(p);
        if (*p != '#' && linea_igual(p, fin, clave, klen)) {
            size_t n = (size_t)(fin - p) - klen - 1;
            if (n >= outlen) n = outlen - 1;
            memcpy(out, p + klen + 1, n);
            out[n] = '\0';
            while (n && (out[n - 1] == '\r' || out[n - 1] == ' ')) out[--n] = '\0';
            return 0;
        }
        p = (*fin) ? fin + 1 : fin;
    }
    return -1;
}

long sd_manifest_int(const char *manifest, const char *clave, long def) {
    char buf[64];
    if (sd_manifest_str(manifest, clave, buf, sizeof buf) != 0) return def;
    char *fin = NULL;
    long v = strtol(buf, &fin, 10);
    return (fin && fin != buf) ? v : def;
}
