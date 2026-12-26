#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""se_errores — the erroneous readings of Se pointed out by the Dictionary of Pāli (Cone).

`se-errores.json` (built by `construye_se_err.py` from `Se.err.txt`)
has **all** the entries, each work with its volume key; entries 4
and 8 are split by sub-entry. `for_volumes()` keeps only the works of
the volumes we have active today.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.se_errors')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os

ROOT = workspace_root()
PATH = project_path('se-errores.json')

#: the books that have XML today. The flow can pass its own list.
ACTIVE = ('dn', 'mn', 'sn', 'an', 'snp', 'thag', 'thig')


def load() -> list:
    """All the entries of the JSON, unfiltered."""
    with open(PATH, encoding='utf-8') as fh:
        return json.load(fh)['entradas']


def for_volumes(active=ACTIVE) -> list:
    """The entries with some work in `activos`, and only those works."""
    out = []
    for e in load():
        works = [o for o in e['obras'] if o.get('volumen') in active]
        if works:
            out.append({**e, 'obras': works})
    return out
