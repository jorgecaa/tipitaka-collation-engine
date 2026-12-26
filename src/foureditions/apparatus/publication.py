# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Atomic publication helpers, independent of the collation engine."""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.publication')

import os
import shutil

def _publish(new: str, old: str) -> None:
    """Puts `nuevo` in the place of `viejo` at once: `os.replace` if they are on the same
    filesystem; if not (RAM and disk), copies beside `viejo` and renames."""
    try:
        os.replace(new, old)
    except OSError as e:
        import errno
        if e.errno != errno.EXDEV:
            raise
        tmp = old + f'.{os.getpid()}.nuevo'
        shutil.copy2(new, tmp)
        os.replace(tmp, old)
        os.remove(new)


def _publish_copy(origin: str, target: str) -> None:
    tmp = target + f'.{os.getpid()}.nuevo'
    shutil.copy2(origin, tmp)
    os.replace(tmp, target)

