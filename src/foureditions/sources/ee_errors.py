#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""ee_errores — the erroneous readings of Ee pointed out by the Dictionary of Pāli (Cone).

`ee-errores.json` (built by `construye_ee_err.py` from `Ee.err.txt`)
has **all** the entries, each work with its volume key. Here is the
filter for the flow: `for_volumes()` keeps only the works of the volumes
we have active today —the books with XML in `tipitaka-collated`—; what is not
active is not used, but it is not deleted from the JSON. These lists **do not go
through the 4-1**: the 4-1 belongs to the personal blacklist.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.ee_errors')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os

ROOT = workspace_root()
PATH = project_path('ee-errores.json')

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
