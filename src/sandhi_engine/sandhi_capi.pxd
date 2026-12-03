# sandhi_capi.pxd — contrato C de libsandhi para consumidores Cython.
#
# Uso desde otro proyecto Cython:
#
#     from sandhi_capi cimport sandhi_ctx, sandhi_ws, sandhi_result, sandhi_open, ...
#
#     ext = Extension("mio", sources=["mio.pyx", ...],
#                     include_dirs=[".../sandhisplitter/c/include"],
#                     libraries=["sandhi"],
#                     library_dirs=[".../sandhisplitter/c/build"])
#
# `sandhi_rank` está declarada `nogil`: se puede llamar con el GIL liberado.
#
# Reglas de vida (ver c/include/sandhi.h):
#   * `sandhi_ctx` es inmutable y compartible entre hilos;
#   * `sandhi_ws` NO: uno por hilo;
#   * los punteros de `sandhi_result` valen hasta la SIGUIENTE llamada sobre ese ws.

from libc.stddef cimport size_t

cdef extern from "sandhi.h":

    # -- códigos de error --
    enum sandhi_code:
        SANDHI_OK
        SANDHI_E_ARG
        SANDHI_E_IO
        SANDHI_E_FORMAT
        SANDHI_E_VERSION
        SANDHI_E_DB
        SANDHI_E_MEM
        SANDHI_E_ARENA
        SANDHI_E_TOO_LONG
        SANDHI_E_INTERNO
        SANDHI_E_NOIMPLEM

    cdef int SANDHI_MAX_WORD

    ctypedef struct sandhi_err:
        int code
        char msg[256]

    ctypedef struct sandhi_cand:
        const char *parts      # UTF-8, partes unidas por '\x1f'
        unsigned int n_parts
        unsigned int rule_weight
        float prob
        const char *lemma      # solo lo rellena sandhi_dic

    ctypedef struct sandhi_result:
        size_t n
        const sandhi_cand *cands

    ctypedef struct sandhi_ctx:
        pass

    ctypedef struct sandhi_ws:
        pass

    sandhi_ctx *sandhi_open(const char *dir, sandhi_err *err)
    void sandhi_close(sandhi_ctx *ctx)
    sandhi_ws *sandhi_ws_new(const sandhi_ctx *ctx, sandhi_err *err)
    void sandhi_ws_free(sandhi_ws *ws)

    const sandhi_result *sandhi_pool(sandhi_ws *ws, const char *word, sandhi_err *err)
    const sandhi_result *sandhi_rank(sandhi_ws *ws, const char *word, int k,
                                     sandhi_err *err) nogil
    const sandhi_result *sandhi_dpd(sandhi_ws *ws, const char *word, sandhi_err *err)
    const sandhi_result *sandhi_dic(sandhi_ws *ws, const char *word, sandhi_err *err)

    const char *sandhi_clean(sandhi_ws *ws, const char *token, sandhi_err *err)
    int sandhi_is_pali(const char *word)
    int sandhi_flexion_alargada(sandhi_ws *ws, const char *word, sandhi_err *err)
    const char **sandhi_reune_ti(sandhi_ws *ws, const char *const *toks, size_t n,
                                 size_t *out_n, sandhi_err *err)

    const char *sandhi_version()
    const char *sandhi_strerror(int code)
    const char *sandhi_manifest_field(const sandhi_ctx *ctx, const char *clave)
