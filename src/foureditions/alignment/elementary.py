# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""elementales — elementary operations on text, in NASM if compiled.

`remove(t, c)` = `t.replace(c, '')` with `c` of one character (`elementary.asm`,
2026-11-01). Measured against `str.replace`, identical: 130 ns against 152 ns on a phrase
of one to three words, 3.3 µs against 9.0 µs on 3,000 characters. Without the `.so`, it is
`str.replace`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.elementary')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

try:
    from foureditions.accelerators import elementary_fast as _fast
except ImportError:                      # not compiled: the same, in Python
    _fast = None


def remove(t: str, c: str) -> str:
    """The text without any occurrence of the character `c`."""
    if _fast is not None and len(c) == 1 and type(t) is str:
        return _fast.remove(t, ord(c))
    return t.replace(c, '')
