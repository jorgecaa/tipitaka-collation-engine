# cython: language_level=3, boundscheck=False, wraparound=False
"""Placement of the apparatus in the VRI XML, in C (`PLAN-cython-colacion.md`, phase 7).

- `joined(flow, raw)`: `collated._joined` —stream words rejoined across tags that split them—,
  with `re.fullmatch(r'[’”]*(?:<[^>]*>)+', raw[a:b])` as a scan of the raw text;
- `lemmas_that_fit(lemmas, raw)`: `collated._lemmas_that_fit` —lemmas whose fragment balances
  its tags (`collated._balanced`, the scan of `re.findall(r'<[^>]+>', …)`) and that are
  disjoint from or nested with each lemma already accepted—, the accepted spans kept in C
  arrays.
"""
from cpython.unicode cimport PyUnicode_READ_CHAR, PyUnicode_GET_LENGTH
from libc.stdlib cimport malloc, realloc, free


cdef bint _only_tags(str raw, Py_ssize_t a, Py_ssize_t b):
    """`re.fullmatch(r'[’”]*(?:<[^>]*>)+', raw[a:b] or '') is not None` (`collated._LABELS_ONLY`)."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(raw), pos, j
    if a < 0:
        a = 0
    if b > n:
        b = n
    while a < b and PyUnicode_READ_CHAR(raw, a) in (u'\u2019', u'\u201d'):
        a += 1
    if a >= b:
        return False
    pos = a
    while pos < b:
        if PyUnicode_READ_CHAR(raw, pos) != u'<':
            return False
        j = pos + 1
        while j < b and PyUnicode_READ_CHAR(raw, j) != u'>':
            j += 1
        if j >= b:
            return False
        pos = j + 1
    return True


def joined(list flow, raw):
    cdef list cs = [], pri = [], ult = []
    cdef Py_ssize_t i, k, n = len(flow)
    cdef bint has_raw = bool(raw)
    cdef object x, prev
    for i in range(n):
        x = flow[i]
        if has_raw and cs:
            prev = flow[i - 1]
            if x[1] != prev[1] and _only_tags(raw, prev[2], x[1]):
                k = len(cs) - 1
                cs[k] = cs[k] + x[0]
                ult[k] = i
                continue
        cs.append(x[0])
        pri.append(i)
        ult.append(i)
    return cs, pri, ult


cdef bint _balanced(str raw, Py_ssize_t a, Py_ssize_t b):
    """`collated._balanced(raw[a:b])`: tags as `re.findall(r'<[^>]+>', …)` finds them."""
    cdef Py_ssize_t n = PyUnicode_GET_LENGTH(raw), i, j
    cdef long deep = 0
    cdef Py_UCS4 c1
    if a < 0:
        a = 0
    if b > n:
        b = n
    i = a
    while i < b:
        if PyUnicode_READ_CHAR(raw, i) != u'<':
            i += 1
            continue
        j = i + 1
        while j < b and PyUnicode_READ_CHAR(raw, j) != u'>':
            j += 1
        if j >= b:
            break                  # no '>' left: no later '<' can make a tag either
        if j == i + 1:             # '<>' is not a tag
            i += 1
            continue
        c1 = PyUnicode_READ_CHAR(raw, i + 1)
        if PyUnicode_READ_CHAR(raw, j - 1) == u'/' or c1 == u'?' or c1 == u'!':
            pass
        elif c1 == u'/':
            deep -= 1
            if deep < 0:
                return False
        else:
            deep += 1
        i = j + 1
    return deep == 0


def lemmas_that_fit(list lemmas, str raw):
    cdef list out = []
    cdef Py_ssize_t cap = 64, m = 0, k
    cdef long *ini = <long *>malloc(cap * sizeof(long))
    cdef long *fin = <long *>malloc(cap * sizeof(long))
    cdef long *t1
    cdef long *t2
    cdef long a, b, mi, mf
    cdef object oa, ob
    cdef bint ok
    if ini == NULL or fin == NULL:
        free(ini); free(fin)
        raise MemoryError('no hay memoria para los lemas')
    try:
        for x in lemmas:
            oa, ob = x['ini'], x['fin']
            if oa is None or oa >= ob:
                continue
            a, b = oa, ob
            if not _balanced(raw, a, b):
                continue
            ok = True
            for k in range(m):
                mi, mf = ini[k], fin[k]
                if not (b <= mi or a >= mf or (a <= mi and mf <= b) or (mi <= a and b <= mf)):
                    ok = False
                    break
            if not ok:
                continue
            if m == cap:
                t1 = <long *>realloc(ini, 2 * cap * sizeof(long))
                if t1 == NULL:
                    raise MemoryError('no hay memoria para los lemas')
                ini = t1
                t2 = <long *>realloc(fin, 2 * cap * sizeof(long))
                if t2 == NULL:
                    raise MemoryError('no hay memoria para los lemas')
                fin = t2
                cap *= 2
            ini[m], fin[m] = a, b
            m += 1
            out.append(x)
        return out
    finally:
        free(ini); free(fin)


cdef list _all(str raw, str sub):
    cdef list out = []
    cdef Py_ssize_t k = raw.find(sub)
    while k >= 0:
        out.append(k)
        k = raw.find(sub, k + 1)
    return out


cdef Py_ssize_t _last(list xs, Py_ssize_t site, Py_ssize_t size):
    """`raw.rfind(sub, 0, site)` from the places of `sub`, of `size` letters."""
    cdef Py_ssize_t lo = 0, hi = len(xs), mid
    while lo < hi:
        mid = (lo + hi) // 2
        if <Py_ssize_t>xs[mid] + size <= site:
            lo = mid + 1
        else:
            hi = mid
    return <Py_ssize_t>xs[lo - 1] if lo else -1


cdef class Places:
    """Where the paragraphs and trailers of a file open and close: read once, asked per note.
    `rfind` from each note went back to the start of the file when it has no trailer."""
    cdef list opens, closes, paragraphs

    def __init__(self, str raw not None):
        self.opens, self.closes, self.paragraphs = \
            _all(raw, '<trailer'), _all(raw, '</trailer>'), _all(raw, '<p ')

    def in_trailer(self, Py_ssize_t site):
        cdef Py_ssize_t t = _last(self.opens, site, 8)
        return t >= 0 and _last(self.closes, site, 10) < t

    def paragraph(self, Py_ssize_t site):
        return _last(self.paragraphs, site, 3)


def walk(str raw not None, enumerator, parsed, bint signs, bint apostrophe, page_mark, ignored):
    """The loop of `collated.walk`: `(words, {(edition, page, words before): tag})`. The words
    between two page marks share one dict of pages: who moves a mark writes a new one."""
    cdef list out = []
    cdef dict pages = {}, sites = {}, known = {}, now = {}
    cdef Py_ssize_t n = len(raw), i = 0, j, a, b, k, end
    cdef long notes = 0
    cdef str s, w
    cdef object found, m
    while i < n:
        if raw[i] == u'<':
            j = raw.find(u'>', i + 1)
            if j == i + 1:                      # `<>` is no tag: the `>` opens a text
                i += 1
            elif j > 0:
                s = raw[i:j + 1]
                if s.startswith('<note'):
                    if not s.endswith('/>'):
                        notes += 1
                elif s.startswith('</note'):
                    notes -= 1
                else:
                    m = page_mark(s)
                    if m and not ignored(m.group(1), pages.get(m.group(1)), m.group(2)):
                        pages[m.group(1)] = m.group(2)
                        now = dict(pages)
                        sites[(m.group(1), m.group(2), len(out))] = i
                i = j + 1
                continue
            else:                               # no `>` left: no tag from here on
                i += 1
            if i >= n or raw[i] == u'<':
                continue
        end = raw.find(u'<', i)
        if end < 0:
            end = n
        if not notes:
            s = raw[i:end]
            if enumerator is not None:
                s = enumerator.sub(_blanks, s)
            k, b = 0, len(s)
            while k < b:
                if s[k].isspace():
                    k += 1
                    continue
                a = k
                while k < b and not s[k].isspace():
                    k += 1
                w = s[a:k]
                found = known.get(w)
                if found is None:
                    found = known[w] = parsed(w, signs, apostrophe)
                for c, e in found:
                    out.append((c, i + a, i + a + e, now))
        i = end
    return out, sites


def _blanks(m):
    return ' ' * len(m.group())
