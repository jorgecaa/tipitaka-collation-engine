# The abbreviation forms as automata, for `marks_fast`.
from foureditions.accelerators.vocab_fast cimport I32Buf

cdef int spans_c(tuple spec, str s, I32Buf *found) except -1
cdef bint fullmatch_c(tuple spec, str s) except -1
