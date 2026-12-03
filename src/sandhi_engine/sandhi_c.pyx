# csandhi.pyx — envoltorio Cython de libsandhi (módulo `sandhi_c`).
#
# Es la VÍA B del plan (`import sandhi_c`): cómoda, copia los resultados a
# objetos Python. La VÍA A (link-time, cero copias) es `sandhi_capi.pxd`, que
# este mismo módulo usa: sirve de ejemplo trabajado.
#
# Uso:
#     from sandhi_c import Sandhi
#     s = Sandhi("models/csandhi-v1")
#     s.rank("cakkhundriya", k=3)     # [(('cakkhundriya',), 0.997), ...]
#
# Hilos: un `Sandhi` = un `sandhi_ws`, así que NO es compartible entre hilos.
# Crea uno por hilo (el `ctx` interno sí se comparte: ver `Sandhi.comparte_ws`).

# cython: language_level=3
# cython: boundscheck=False
# cython: wraparound=False

from libc.stddef cimport size_t
from libc.stdlib cimport free, malloc
from libc.string cimport memcpy, strlen
from cpython.pythread cimport PyThread_get_thread_ident

from sandhi_capi cimport (
    SANDHI_OK,
    sandhi_cand,
    sandhi_clean,
    sandhi_close,
    sandhi_ctx,
    sandhi_dic,
    sandhi_dpd,
    sandhi_err,
    sandhi_flexion_alargada,
    sandhi_is_pali,
    sandhi_manifest_field,
    sandhi_open,
    sandhi_pool,
    sandhi_rank,
    sandhi_result,
    sandhi_reune_ti,
    sandhi_strerror,
    sandhi_version,
    sandhi_ws,
    sandhi_ws_free,
    sandhi_ws_new,
)


class SandhiError(Exception):
    """Error del motor C: lleva el código y el mensaje original."""

    def __init__(self, codigo: int, mensaje: str):
        self.codigo = codigo
        self.mensaje = mensaje
        super().__init__(f"[{codigo}] {mensaje}")


cdef inline str _texto(const char *p):
    if p == NULL:
        return ""
    return (<bytes>p).decode("utf-8")


cdef inline str _mensaje(sandhi_err *e):
    return _texto(e.msg)


cdef inline tuple _partes(const char *parts):
    """'a\\x1fb' -> ('a', 'b'); el 0x1F nunca aparece dentro de UTF-8 válido."""
    return tuple((<bytes>parts).decode("utf-8").split("\x1f"))


cdef class Sandhi:
    """Motor de segmentación.

    **Un `Sandhi` por hilo.** Un `sandhi_ws` es un arena que cada llamada
    reinicia: compartirlo entre hilos no da resultados raros, da corrupción de
    memoria. Para no dejar eso en silencio, cada instancia recuerda el hilo que
    la creó y las llamadas desde otro hilo lanzan `SandhiError`; usa `clon()`
    para darle uno a cada hilo (los clones COMPARTEN el `ctx`, que es inmutable
    y está mapeado, así que no se duplica nada).
    """

    cdef sandhi_ctx *_ctx
    cdef sandhi_ws *_ws
    cdef bint _dueno          # ¿esta instancia abrió el ctx?
    cdef long _hilo           # hilo que la creó
    cdef object _padre        # mantiene vivo al dueño del ctx

    def __cinit__(self, str directorio=None):
        cdef bytes d
        cdef sandhi_err err
        self._ctx = NULL
        self._ws = NULL
        self._dueno = False
        self._padre = None
        self._hilo = PyThread_get_thread_ident()
        if directorio is None:
            return          # instancia creada por `clon()`: aún sin ctx ni ws
        d = directorio.encode("utf-8")
        err.code = SANDHI_OK
        err.msg[0] = 0
        self._ctx = sandhi_open(<const char *>d, &err)
        if self._ctx == NULL:
            raise SandhiError(err.code, _mensaje(&err))
        self._dueno = True
        self._ws = sandhi_ws_new(self._ctx, &err)
        if self._ws == NULL:
            sandhi_close(self._ctx)
            self._ctx = NULL
            self._dueno = False
            raise SandhiError(err.code, _mensaje(&err))

    def clon(self):
        """Otro `Sandhi` para OTRO hilo: comparte el `ctx` y trae su propio `ws`."""
        cdef Sandhi otro = Sandhi.__new__(Sandhi)
        cdef sandhi_err err
        otro._ctx = self._ctx
        otro._dueno = False
        otro._padre = self if self._dueno else self._padre
        otro._hilo = PyThread_get_thread_ident()
        err.code = SANDHI_OK
        err.msg[0] = 0
        otro._ws = sandhi_ws_new(self._ctx, &err)
        if otro._ws == NULL:
            raise SandhiError(err.code, _mensaje(&err))
        return otro

    def __dealloc__(self):
        if self._ws != NULL:
            sandhi_ws_free(self._ws)
            self._ws = NULL
        if self._dueno and self._ctx != NULL:
            sandhi_close(self._ctx)
            self._ctx = NULL

    cdef int _verifica_hilo(self) except -1:
        if PyThread_get_thread_ident() != self._hilo:
            raise SandhiError(0, "este Sandhi se creó en otro hilo: usa clon() "
                                 "(un sandhi_ws por hilo)")
        return 0

    # -- inferencia ------------------------------------------------------

    def rank(self, str palabra, int k=5):
        """[(partes, probabilidad)] ordenados de más a menos probable.

        `k <= 0` devuelve todos los candidatos (el pool está acotado por el beam).
        """
        self._verifica_hilo()
        cdef bytes w = palabra.encode("utf-8")
        cdef const char *cw = w
        cdef const sandhi_result *r
        cdef sandhi_err err
        cdef size_t i
        cdef list out = []
        err.code = SANDHI_OK
        err.msg[0] = 0
        with nogil:
            r = sandhi_rank(self._ws, cw, k, &err)
        if r == NULL:
            raise SandhiError(err.code, _mensaje(&err))
        for i in range(r.n):
            out.append((_partes(r.cands[i].parts), r.cands[i].prob))
        return out

    def pool(self, str palabra):
        """Candidatos del generador SIN el ∅: [(partes, peso)] en orden de Python."""
        self._verifica_hilo()
        cdef bytes w = palabra.encode("utf-8")
        cdef const sandhi_result *r
        cdef sandhi_err err
        cdef size_t i
        cdef list out = []
        err.code = SANDHI_OK
        err.msg[0] = 0
        r = sandhi_pool(self._ws, <const char *>w, &err)
        if r == NULL:
            raise SandhiError(err.code, _mensaje(&err))
        for i in range(r.n):
            out.append((_partes(r.cands[i].parts), r.cands[i].rule_weight))
        return out

    # -- capas de diccionario (no pasan por el modelo) --------------------

    def dpd(self, str palabra):
        """Alternativas precomputadas de DPD (`lookup.deconstructor`)."""
        return self._capa(False, palabra)

    def dic(self, str palabra):
        """Descomposiciones curadas (`dpd_headwords.construction`): [(partes, lemma)]."""
        return self._capa(True, palabra)

    cdef _capa(self, bint con_lemma, str palabra):
        self._verifica_hilo()
        cdef bytes w = palabra.encode("utf-8")
        cdef const sandhi_result *r
        cdef sandhi_err err
        cdef size_t i
        cdef list out = []
        err.code = SANDHI_OK
        err.msg[0] = 0
        if con_lemma:
            r = sandhi_dic(self._ws, <const char *>w, &err)
        else:
            r = sandhi_dpd(self._ws, <const char *>w, &err)
        if r == NULL:
            raise SandhiError(err.code, _mensaje(&err))
        for i in range(r.n):
            if con_lemma:
                out.append((_partes(r.cands[i].parts), _texto(r.cands[i].lemma)))
            else:
                out.append((_partes(r.cands[i].parts), None))
        return out

    # -- utilidades ------------------------------------------------------

    def clean(self, str token):
        """NFC mínima + strip + `ṁ`→`ṃ`, igual que `cli._clean`."""
        self._verifica_hilo()
        cdef bytes t = token.encode("utf-8")
        cdef const char *r
        cdef sandhi_err err
        err.code = SANDHI_OK
        err.msg[0] = 0
        r = sandhi_clean(self._ws, <const char *>t, &err)
        if r == NULL:
            raise SandhiError(err.code, _mensaje(&err))
        return _texto(r)

    def is_pali(self, str palabra):
        cdef bytes w = palabra.encode("utf-8")
        return bool(sandhi_is_pali(<const char *>w))

    def flexion_alargada(self, str palabra):
        self._verifica_hilo()
        cdef bytes w = palabra.encode("utf-8")
        cdef sandhi_err err
        err.code = SANDHI_OK
        err.msg[0] = 0
        return bool(sandhi_flexion_alargada(self._ws, <const char *>w, &err))

    def reune_ti(self, list tokens):
        """Reúne el enclítico `ti` con el token anterior (corrección de Jorge)."""
        self._verifica_hilo()
        cdef size_t n = len(tokens), m = 0, i
        cdef const char **ptrs = <const char **>malloc(sizeof(char *) * (n if n else 1))
        cdef bytes b
        cdef list retenidos = []
        cdef const char **res
        cdef sandhi_err err
        cdef list out = []
        if ptrs == NULL:
            raise MemoryError()
        try:
            for i in range(n):
                b = str(tokens[i]).encode("utf-8")
                retenidos.append(b)          # mantiene vivo el bytes
                ptrs[i] = <const char *>b
            err.code = SANDHI_OK
            err.msg[0] = 0
            res = sandhi_reune_ti(self._ws, ptrs, n, &m, &err)
            if res == NULL:
                raise SandhiError(err.code, _mensaje(&err))
            for i in range(m):
                out.append(_texto(res[i]))
        finally:
            free(ptrs)
        return out

    # -- introspección ---------------------------------------------------

    @property
    def version(self):
        return _texto(sandhi_version())

    def manifiesto(self, str clave):
        cdef bytes k = clave.encode("utf-8")
        return _texto(sandhi_manifest_field(self._ctx, <const char *>k))


def version():
    """Versión del motor C."""
    return _texto(sandhi_version())


def strerror(int codigo):
    return _texto(sandhi_strerror(codigo))
