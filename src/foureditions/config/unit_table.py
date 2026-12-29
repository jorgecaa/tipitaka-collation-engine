# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The unit table (`foureditions.json`), read once per process and shared (2026-11-24).

`collate` and the reviewer (`revision`) each kept their own parsed copy, ~30 MB apiece per
collating process (measured over 300 units). Both now take it from here; neither depends on the
other. The copy is kept per file and read again when the file changes on disk, so a caller that
drops its own reference (`collate._TABLE = None`) still gets a fresh table after a rebuild.

**Read-only**: every consumer holds the same object.

The locators of Kᵉ and Sᵉ that stop short of their unit are lengthened here, by the layer `EDGES`
(`alignment.edge_spans`, 2026-12-29): the file is not touched, and a row of the layer holds only
while the table has the locator it was made for. Before it, the layer `RELEASED`
(`alignment.quarantine_release`, 2026-12-29) takes out of quarantine the rows that can be collated.
"""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.config.unit_table')

import json
import os

from foureditions.config.runtime import project_path

EDGES = project_path('editorial', 'cotejo', 'tramos-bordes.json')
RELEASED = project_path('editorial', 'cotejo', 'cuarentena-liberada.json')
#: what a row says of having been in quarantine: it is collated, but it does not bound its neighbours' windows
#: (`collate.passed_over`)
RELEASED_FLAG = 'quarantine-released'
_CACHE: dict = {}


def _read(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def edges() -> dict:
    """The layer: `{unit: {'ke' or 'se': {'antes', 'ahora', …}}}`."""
    return _read(EDGES)


def released_rows() -> dict:
    """The layer: `{unit: {'comparte': {…}, 'sin': {'ke', 'se' or 'pts': {'antes', 'por'}}}}`."""
    return _read(RELEASED)


def _locator(u: dict, edition: str) -> str:
    row = u.get(edition) or {}
    if edition == 'pts':
        return row.get('ref') or ''
    return f"{row.get('file')}:{row['lines']}" if row.get('lines') else ''


def release(table: list, layer: dict) -> list:
    """`table` with the rows of `layer` out of quarantine and without the locators it leaves aside, each only where
    the table still has both."""
    for u in table if layer else ():
        row, flags = layer.get(u.get('id')), u.get('flags') or ()
        if row is None or 'quarantine' not in flags or any(
                _locator(u, e) != cell['antes'] for e, cell in row['sin'].items()):
            continue
        for edition in row['sin']:
            del u[edition]
        # `ke:ausente` said only that the table has no Cambodian locator, not that the edition lacks the unit
        u['flags'] = [f for f in flags if f not in ('quarantine', 'ke:ausente')] + [RELEASED_FLAG]
    return table


def lengthen(table: list, layer: dict) -> list:
    """`table` with the locators of `layer`, each only where the table has its `antes`."""
    for u in table if layer else ():
        for edition, cell in (layer.get(u.get('id')) or {}).items():
            row = u.get(edition) or {}
            if _locator(u, edition) != cell['antes']:
                continue
            name, _, lines = cell['ahora'].partition(':')
            u[edition] = {**row, 'file': name, 'lines': lines}
            if not cell['antes']:
                u[edition]['ref'] = cell['ref']
                u['flags'] = [f for f in u.get('flags') or () if f != edition + ':ausente']
    return table


def _stamp(path: str):
    if not path or not os.path.exists(path):
        return None
    st = os.stat(path)
    return st.st_mtime_ns, st.st_size


def load(path, lengthened: bool = True) -> list:
    """The parsed table at `path`; the same object while the file is unchanged. `lengthened`:
    with the layer `EDGES`. The layer `RELEASED` always holds."""
    longer, out = _stamp(EDGES) if lengthened else None, _stamp(RELEASED)
    key = (os.path.realpath(path), _stamp(path), longer, out)
    table = _CACHE.get(key)
    if table is None:
        with open(path, encoding='utf-8') as fh:
            table = json.load(fh)
        if out:
            table = release(table, released_rows())
        if longer:
            table = lengthen(table, edges())
        _CACHE.clear()
        _CACHE[key] = table
    return table
