# cython: language_level=3, boundscheck=False, wraparound=False, initializedcheck=False
"""signals_fast — what `verification.corruption.review` and `sources.layout_kinds.is_colophon` look
for, in one pass over the letters.

Both are called on every text read, and their regular expressions tried each letter in turn. Here the
expressions run only where they can match; the patterns stay in the `.py`, which is the reference.
"""
from cpython.unicode cimport Py_UNICODE_ISALNUM, Py_UNICODE_ISDECIMAL


cdef inline bint _letter(Py_UCS4 c) noexcept:
    """`[^\\W\\d_]` of the `re` module."""
    return Py_UNICODE_ISALNUM(c) and not Py_UNICODE_ISDECIMAL(c)


cdef inline bint _roman(Py_UCS4 c) noexcept:
    # 0x130 and 0x131, the Turkish i's, match `i` when case is ignored
    return c in (u'i', u'v', u'x', u'l', u'c', u'd', u'm', u'I', u'V', u'X', u'L', u'C', u'D', u'M', 0x130, 0x131)


def signals(str text not None):
    """`(first letters of the words made only of Roman numerals' letters, two or more, whether it has a
    character that opens an edition's mark, whether it has a digit, how many of f w q x z)`"""
    cdef Py_ssize_t k = 0, n = len(text), a
    cdef Py_UCS4 c
    cdef bint mark = False, digit = False, only
    cdef Py_ssize_t foreign = 0
    cdef list words = []
    while k < n:
        c = text[k]
        if _letter(c):
            a, only = k, True
            while k < n:
                c = text[k]
                if not _letter(c):
                    break
                if only and not _roman(c):
                    only = False
                if c in (u'f', u'w', u'q', u'x', u'z', u'F', u'W', u'Q', u'X', u'Z'):
                    foreign += 1
                k += 1
            if only and k - a > 1:
                words.append(a)
            continue
        if c in (u'\u2551', u'\u21b4', u'*', u'#', u'_', u'~', u'{', u'['):
            mark = True
        elif Py_UNICODE_ISDECIMAL(c):
            digit = True
        k += 1
    return words, mark, digit, foreign


def last_word(str text not None):
    """Where the last word with a letter begins, or -1: a closing is looked for from there on."""
    cdef Py_ssize_t k = len(text), j
    cdef Py_UCS4 c
    while k > 0:
        c = text[k - 1]
        if (Py_UNICODE_ISALNUM(c) and not Py_UNICODE_ISDECIMAL(c)) or c == u'_':
            break
        k -= 1
    if k == 0:
        return -1
    j = k
    while j > 0:
        c = text[j - 1]
        if not (Py_UNICODE_ISALNUM(c) or c == u'_'):
            break
        j -= 1
    return j
