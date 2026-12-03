#!/usr/bin/env python3
"""formas_validas — the forms Jorge has already accepted as good, shared by the reviews.

The opposite of `blacklist.txt` (Jorge, 2026-10-24: "if a word already comes out as
valid, it must not be considered an error in the future"). `formas-validas.json` keeps,
per form (lower case, as the note writes it), **where it comes from**: which review,
which case, which edition and page, which answer and when. A form is accepted
while it has at least one origin left; if the answer that put it changes, that
origin is removed.

Today it is fed by `revisa_ce_sola.py`: each word of the Cᵉ reading of a note
that Jorge answered «coincide» (the BJT scan prints that). Whoever reads it
takes it as one more dictionary.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import datetime
import json
import os
import re

ROOT = workspace_root()
PATH = project_path('formas-validas.json')
WHAT_IT_IS = ('Formas que Jorge ya dio por buenas en una revisión (lo contrario de '
          'blacklist.txt): por forma, los orígenes que la sostienen. La lee y escribe '
          '`formas_validas.py`.')


def _read() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding='utf-8') as fh:
        return json.load(fh).get('formas', {})


def forms() -> set:
    """The forms accepted today."""
    return {f for f, o in _read().items() if o}


def words(reading: str) -> list:
    return [w.lower() for w in re.findall(r'[^\W\d_]+', reading or '')]


def put(origin: str, reading: str, **data) -> None:
    """Each word of `lectura` becomes accepted by `origin` (a unique key of the
    case, e.g. `ce-sola:DN 1|22`). What `origin` accepted before and is no longer in
    `lectura` is removed from it."""
    _change(origin, set(words(reading)), data)


def remove(origin: str) -> None:
    """`origin` stops supporting any form."""
    _change(origin, set(), {})


def _change(origin: str, nuevas: set, data: dict) -> None:
    from foureditions.web import review_pts           # the shared writing: lock, backup and `fsync`
    todas = _read()
    # Nothing to remove and nothing to add (a «difiere» on a case that accepted
    # nothing): leave the file as it is. Rewriting it changes its date, and every
    # review page recomputes its list of cases on that date.
    if not nuevas and not any(x.get('origen') == origin for o in todas.values() for x in o):
        return
    for f in list(todas):
        todas[f] = [o for o in todas[f] if o.get('origen') != origin]
        if not todas[f]:
            del todas[f]
    date = datetime.datetime.now().isoformat(timespec='seconds')
    for f in sorted(nuevas):
        todas.setdefault(f, []).append({'origen': origin, **data, 'fecha': date})
    review_pts._write(PATH, {'que_es': WHAT_IT_IS, 'formas': dict(sorted(todas.items()))})
