# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The unit table (`foureditions.json`), read once per process and shared (2026-11-24).

`collate` and the reviewer (`revision`) each kept their own parsed copy, ~30 MB apiece per
collating process (measured over 300 units). Both now take it from here; neither depends on the
other. The copy is kept per file and read again when the file changes on disk, so a caller that
drops its own reference (`collate._TABLE = None`) still gets a fresh table after a rebuild.

**Read-only**: every consumer holds the same object.

The locators of Kᵉ and Sᵉ that stop short of their unit are lengthened here, by the layer `EDGES`
(`alignment.edge_spans`, 2026-12-29): the file is not touched, and a row of the layer holds only
while the table has the locator it was made for.
"""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.config.unit_table')

import json
import os

from foureditions.config.runtime import project_path

EDGES = project_path('editorial', 'cotejo', 'tramos-bordes.json')
_CACHE: dict = {}


def edges() -> dict:
    """The layer: `{unit: {'ke' or 'se': {'antes', 'ahora', …}}}`."""
    if not os.path.exists(EDGES):
        return {}
    with open(EDGES, encoding='utf-8') as fh:
        return json.load(fh)


def lengthen(table: list, layer: dict) -> list:
    """`table` with the locators of `layer`, each only where the table has its `antes`."""
    for u in table if layer else ():
        for edition, cell in (layer.get(u.get('id')) or {}).items():
            row = u.get(edition) or {}
            if (f"{row.get('file')}:{row['lines']}" if row.get('lines') else '') != cell['antes']:
                continue
            name, _, lines = cell['ahora'].partition(':')
            u[edition] = {**row, 'file': name, 'lines': lines}
            if not cell['antes']:
                u[edition]['ref'] = cell['ref']
                u['flags'] = [f for f in u.get('flags') or () if f != edition + ':ausente']
    return table


def load(path, lengthened: bool = True) -> list:
    """The parsed table at `path`; the same object while the file is unchanged. `lengthened`:
    with the layer `EDGES`."""
    st = os.stat(path)
    layer = os.stat(EDGES) if lengthened and os.path.exists(EDGES) else None
    key = (os.path.realpath(path), st.st_mtime_ns, st.st_size,
           (layer.st_mtime_ns, layer.st_size) if layer else None)
    table = _CACHE.get(key)
    if table is None:
        with open(path, encoding='utf-8') as fh:
            table = json.load(fh)
        if layer:
            table = lengthen(table, edges())
        _CACHE.clear()
        _CACHE[key] = table
    return table
