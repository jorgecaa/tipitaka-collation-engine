# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""secuencias — what the collation asks of `difflib.SequenceMatcher`, in C if possible.

`sequences_fast.blocks` gives the same as `get_matching_blocks()` with `isjunk=None`
and `autojunk=False` (2026-11-01; tested against `difflib` in `test_secuencias.py`). If
the `.so` is missing, or the call would ask for `autojunk` with a `b` of 200 elements or more
—where `difflib` sets aside the «popular» ones—, `difflib` is used as is.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.sequences')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import difflib

try:
    from foureditions.accelerators import sequences_fast as _fast
except ImportError:                      # not compiled: pure Python, same result
    _fast = None


def blocks(a, b, autojunk: bool = False) -> list:
    """`SequenceMatcher(None, a, b, autojunk=…).get_matching_blocks()`, as tuples."""
    if _fast is not None and (not autojunk or len(b) < 200):
        return _fast.blocks(a, b)
    return [tuple(m) for m in
            difflib.SequenceMatcher(None, a, b, autojunk=autojunk).get_matching_blocks()]


def opcodes(a, b, autojunk: bool = False) -> list:
    """`get_opcodes()`, with the same code as the original over `blocks`."""
    i = j = 0
    answer = []
    for ai, bj, size in blocks(a, b, autojunk):
        tag = ''
        if i < ai and j < bj:
            tag = 'replace'
        elif i < ai:
            tag = 'delete'
        elif j < bj:
            tag = 'insert'
        if tag:
            answer.append((tag, i, ai, j, bj))
        i, j = ai + size, bj + size
        if size:
            answer.append(('equal', ai, i, bj, j))
    return answer


def ratio(a, b, autojunk: bool = True) -> float:
    """`ratio()`: the default `autojunk` is `difflib`'s, true."""
    total = len(a) + len(b)
    if not total:
        return 1.0
    return 2.0 * sum(n for _, _, n in blocks(a, b, autojunk)) / total
