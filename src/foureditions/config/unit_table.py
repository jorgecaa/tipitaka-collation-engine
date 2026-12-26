# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The unit table (`foureditions.json`), read once per process and shared (2026-11-24).

`collate` and the reviewer (`revision`) each kept their own parsed copy, ~30 MB apiece per
collating process (measured over 300 units). Both now take it from here; neither depends on the
other. The copy is kept per file and read again when the file changes on disk, so a caller that
drops its own reference (`collate._TABLE = None`) still gets a fresh table after a rebuild.

**Read-only**: every consumer holds the same object.
"""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.config.unit_table')

import json
import os

_CACHE: dict = {}


def load(path) -> list:
    """The parsed table at `path`; the same object while the file is unchanged."""
    st = os.stat(path)
    key = (os.path.realpath(path), st.st_mtime_ns, st.st_size)
    table = _CACHE.get(key)
    if table is None:
        with open(path, encoding='utf-8') as fh:
            table = json.load(fh)
        _CACHE.clear()
        _CACHE[key] = table
    return table
