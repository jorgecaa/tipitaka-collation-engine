# cython: language_level=3, boundscheck=False, wraparound=False
"""Sheets and words with origin as arrays of codes (`PLAN-cython-colacion.md`, phase 2).

`Sheets`: the sheets of one witness (`[(ref, text), …]`, as `collate._address_sheets` gives them)
as one array of word codes, with each word's sheet (index into the refs) and ordinal (1-based):
the «text with pages and addresses» of a source, in C buffers. `words(ref)` and `span(start,
end)` give what `collate`'s `sheet_words` dict and `_sheet_span` give.

`Words`: a witness text whose words keep their origin — the `collate.Word`/`collate.Text` pair
(phase B of PLAN-direccion-por-palabra.md) as arrays: one code per word and, per word, a range
into a pool of origins `(sheet, ordinal)`. `with_origins(window, sheets)` is `collate._with_origins`;
`to_text()` gives back the `collate.Text` (the frontier: strings exist again only there).

Nothing here decides: pairing a window with its sheets uses the same `sequences.blocks` over the
same equalities (codes are equal exactly when forms are)."""
from array import array

from libc.stdint cimport int32_t

from foureditions.accelerators.vocab_fast cimport (I32Buf, Vocab, i32buf_free, i32buf_push,
                                                   i32buf_reserve)


from foureditions.accelerators.text_fast cimport Word, text_new, word_new


cdef class Sheets:
    cdef readonly Vocab vocab
    cdef readonly list refs          # sheet index → ref, in the order given
    cdef dict ref_index
    cdef list uniq
    cdef I32Buf codes, sheet, ordinal, starts   # starts[k]: first word of sheet k; starts[n] = total

    def __cinit__(self, sheets, Vocab vocab):
        """Sheets in the order given. A ref may repeat (each occurrence is a sheet of its own in
        the concatenation, as `collate._with_origins` reads them); `words`/`span` follow a dict
        built from them, like `collate`'s `sheet_words`: refs in order of first appearance,
        each with its last occurrence."""
        cdef int32_t j
        self.vocab = vocab
        self.refs = []
        self.uniq = []
        self.ref_index = {}
        for ref, text in sheets or ():
            if ref not in self.ref_index:
                self.uniq.append(ref)
            self.ref_index[ref] = len(self.refs)       # last occurrence, as a dict keeps
            self.refs.append(ref)
            i32buf_push(&self.starts, <int32_t>self.codes.n)
            j = 0
            for w in text.split():
                j += 1
                i32buf_push(&self.codes, vocab.intern_c(w))
                i32buf_push(&self.sheet, <int32_t>(len(self.refs) - 1))
                i32buf_push(&self.ordinal, j)
        i32buf_push(&self.starts, <int32_t>self.codes.n)

    def __dealloc__(self):
        i32buf_free(&self.codes)
        i32buf_free(&self.sheet)
        i32buf_free(&self.ordinal)
        i32buf_free(&self.starts)

    def __len__(self):
        return self.codes.n

    def code_list(self):
        cdef size_t i
        return [self.codes.data[i] for i in range(self.codes.n)]

    def address(self, Py_ssize_t i):
        """(ref, ordinal) of word i of the concatenation."""
        return (self.refs[self.sheet.data[i]], self.ordinal.data[i])

    def words(self, ref):
        cdef int32_t k = self.ref_index[ref]
        cdef int32_t i
        return [self.vocab.ids.form(self.codes.data[i]) for i in range(self.starts.data[k], self.starts.data[k + 1])]

    def as_dict(self):
        """`{ref: text.split()}`, what `collate` builds as `sheet_words`."""
        return {r: self.words(r) for r in self.uniq}

    def span(self, start, end):
        """`collate._sheet_span` over these sheets (the dict view of `as_dict`): the words from
        `start` to `end` (1-based ordinals, inclusive), across sheets; `None` if it cannot be
        read."""
        if start[0] not in self.ref_index or end[0] not in self.ref_index:
            return None
        if start[0] == end[0]:
            return self.words(start[0])[start[1] - 1:end[1]] if start[1] <= end[1] else None
        a, b = self.uniq.index(start[0]), self.uniq.index(end[0])
        if a > b:
            return None
        out = list(self.words(start[0])[start[1] - 1:])
        for r in self.uniq[a + 1:b]:
            out.extend(self.words(r))
        out.extend(self.words(end[0])[:end[1]])
        return out


cdef class Words:
    cdef readonly Vocab vocab
    cdef readonly list refs
    cdef I32Buf codes, ostart, ocount, osheet, oordinal

    def __cinit__(self, Vocab vocab, list refs=None):
        self.vocab = vocab
        self.refs = refs if refs is not None else []

    def __dealloc__(self):
        i32buf_free(&self.codes)
        i32buf_free(&self.ostart)
        i32buf_free(&self.ocount)
        i32buf_free(&self.osheet)
        i32buf_free(&self.oordinal)

    cdef int _push(self, int32_t code, int32_t sheet, int32_t ordinal) except -1:
        """A word with one origin, or none when sheet < 0."""
        i32buf_push(&self.codes, code)
        i32buf_push(&self.ostart, <int32_t>self.osheet.n)
        if sheet < 0:
            i32buf_push(&self.ocount, 0)
        else:
            i32buf_push(&self.ocount, 1)
            i32buf_push(&self.osheet, sheet)
            i32buf_push(&self.oordinal, ordinal)
        return 0

    def __len__(self):
        return self.codes.n

    @staticmethod
    def with_origins(str window, Sheets sheets):
        """`collate._with_origins(window, sheets_e)`: the window's words paired with the sheets'
        words — equal lists one to one, otherwise by `sequences.blocks`; an unpaired window word
        gets no origin."""
        from foureditions.alignment import sequences
        cdef Vocab v = sheets.vocab
        cdef Words out = Words(v, sheets.refs)
        cdef list ws = window.split()
        cdef Py_ssize_t n = len(ws), i, k, a, b, m
        win = array('i', [v.intern_c(w) for w in ws])
        cdef int32_t[:] wc = win
        if sheets is None or not sheets.refs:
            for i in range(n):
                out._push(wc[i], -1, 0)
            return out
        cdef bint same = <Py_ssize_t>sheets.codes.n == n
        if same:
            for i in range(n):
                if sheets.codes.data[i] != wc[i]:
                    same = False
                    break
        if same:
            for i in range(n):
                out._push(wc[i], sheets.sheet.data[i], sheets.ordinal.data[i])
            return out
        src = array('i', bytes(4 * n))
        cdef int32_t[:] sv = src
        for i in range(n):
            sv[i] = -1
        for a, b, m in sequences.blocks(sheets.code_list(), list(win)):
            for k in range(m):
                sv[b + k] = <int32_t>(a + k)
        for i in range(n):
            if sv[i] >= 0:
                out._push(wc[i], sheets.sheet.data[sv[i]], sheets.ordinal.data[sv[i]])
            else:
                out._push(wc[i], -1, 0)
        return out

    @staticmethod
    def from_text(text, Vocab vocab):
        """A `collate.Text` (or any string) as `Words`; refs are interned in order of
        appearance."""
        cdef Words out = Words(vocab, [])
        cdef dict idx = {}
        cdef Py_ssize_t j
        for w in text.split():
            i32buf_push(&out.codes, vocab.intern_c(str(w)))
            i32buf_push(&out.ostart, <int32_t>out.osheet.n)
            origin = getattr(w, 'origin', ())
            i32buf_push(&out.ocount, <int32_t>len(origin))
            for ref, ordinal in origin:
                k = idx.get(ref)
                if k is None:
                    k = idx[ref] = len(out.refs)
                    out.refs.append(ref)
                i32buf_push(&out.osheet, <int32_t>k)
                i32buf_push(&out.oordinal, <int32_t>ordinal)
        return out

    def to_text(self):
        """The `collate.Text` these words stand for (the frontier)."""
        cdef list r = self.refs, out = []
        cdef size_t i
        cdef int32_t j
        cdef Word w
        for i in range(self.codes.n):
            w = word_new(self.vocab.ids.form(self.codes.data[i]))
            j = self.ostart.data[i]
            if self.ocount.data[i] == 1 and r[self.osheet.data[j]] is not None:
                w.ref = r[self.osheet.data[j]]
                w.ordinal = self.oordinal.data[j]
            elif self.ocount.data[i]:
                w.more = tuple([(r[self.osheet.data[j]], self.oordinal.data[j])
                                for j in range(self.ostart.data[i],
                                               self.ostart.data[i] + self.ocount.data[i])])
            out.append(w)
        return text_new(out)
