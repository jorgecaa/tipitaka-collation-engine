# The collation's words and texts (`Word`, `Text`) as C types, for the other accelerators.
from libc.stdint cimport int32_t

cdef class Word(str):
    cdef object ref              # the sheet of its only origin; None when it has none, or several
    cdef int32_t ordinal         # and its number in that sheet
    cdef tuple more              # all its origins, when they are not one `(sheet, number)`

cdef class Text(str):
    cdef readonly tuple words

cdef Word word_new(object text)
cdef Word word_like(object text, object source)
cdef Text text_new(list words)
cdef tuple origin_c(object w)
