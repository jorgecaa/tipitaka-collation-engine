# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""elementales — elementary operations on text, in NASM if compiled.

`remove(t, c)` = `t.replace(c, '')` with `c` of one character (`elementary.asm`,
2026-11-01). Measured against `str.replace`, identical: 130 ns against 152 ns on a phrase
of one to three words, 3.3 µs against 9.0 µs on 3,000 characters. Without the `.so`, it is
`str.replace`.

The rest is what the filter rounds asked of `re`, `xml.sax.saxutils` and `html` for each note and
witness, millions of times (2026-12-26); each has its Python reference, used without the `.so`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.elementary')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import html
import re
from xml.sax import saxutils

try:
    from foureditions.accelerators import elementary_fast as _fast
except ImportError:                      # not compiled: the same, in Python
    _fast = None


def remove(t: str, c: str) -> str:
    """The text without any occurrence of the character `c`."""
    if _fast is not None and len(c) == 1 and type(t) is str:
        return _fast.remove(t, ord(c))
    return t.replace(c, '')


_NOT_LETTERS = re.compile(r'[\W\d_]+')
_NUMBER = re.compile(r'\d+-?')
_APPARATUS_KEY = re.compile(r'([a-z]+)-vl\d*')


def only_letters(t: str) -> str:
    """The text's letters, without punctuation, spaces or digits."""
    return _fast.only_letters(t) if _fast is not None and type(t) is str else _NOT_LETTERS.sub('', t)


def apparatus_key(key: str) -> int:
    """The length of the edition's name in the key of its apparatus (`pts-vl2`: 3); 0 for any other."""
    if _fast is not None and type(key) is str:
        return _fast.apparatus_key(key)
    m = _APPARATUS_KEY.fullmatch(key)
    return m.end(1) if m else 0


def is_number(t: str) -> bool:
    """Is the word a number, with or without the hyphen after it (`12`, `12-`)?"""
    return _fast.is_number(t) if _fast is not None and type(t) is str else _NUMBER.fullmatch(t) is not None


def escape(t: str) -> str:
    return _fast.escape(t) if _fast is not None and type(t) is str else saxutils.escape(t)


def quoteattr(t: str) -> str:
    return _fast.quoteattr(t) if _fast is not None and type(t) is str else saxutils.quoteattr(t)


def unescape(t: str) -> str:
    return html.unescape(t) if '&' in t else t
