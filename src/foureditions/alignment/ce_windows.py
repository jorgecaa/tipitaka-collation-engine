# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The windows of Cᵉ, already worked out (docs/PLAN-ventanas-ce.md): where each unit of the base begins
and ends in the Sinhala edition.

`data/units/ce-ventanas.json` holds one row a unit, made by `ce_windows_build` from the two editions
aligned word by word, book by book. This module only reads it. A place is a sheet of Cᵉ and the order
of a word in it (from 1, among the words of the sheet as the collation normalises it), as in
`collate.WINDOW_EXCEPTIONS`; beside each go the words that stand there.

A row whose words are no longer in their place —a correction of Cᵉ moved them— is not used: that unit
keeps the window of the general rule, and the collation counts it (`STALE`). No border is guessed here.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.ce_windows')

import functools
import json
import os

from foureditions.config.runtime import workspace_root

PATH = os.path.join(workspace_root(), 'data', 'units', 'ce-ventanas.json')
#: words kept beside each place, to know that it still is what it was
CONTROL = 3
STALE = 'Ce: ventana preparada que ya no casa con la hoja'


@functools.lru_cache(maxsize=2)
def _rows(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return {x['unit']: x for x in json.load(fh)['windows']}


@functools.lru_cache(maxsize=512)
def words(ref: str) -> tuple:
    """The words of the sheet `file:page`, as the collation's addresses count them."""
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import layout_kinds
    file, page = ref.rsplit(':', 1)
    return tuple(pn.normalize(layout_kinds.bjt_text(file, int(page), True), 'bjt').split())


def control(ref: str, order: int, first: bool) -> str:
    """The words of a sheet from a window's first word on, or up to its last."""
    ws = words(ref)
    return ' '.join(ws[order - 1:order - 1 + CONTROL] if first else ws[max(0, order - CONTROL):order])


@functools.lru_cache(maxsize=None)
def _row(unit: str, path: str):
    """`(row or None, whether there was one that no longer holds)`"""
    x = _rows(path).get(unit)
    if x is None:
        return None, False
    try:
        holds = control(*x['from'][:2], True) == x['from'][2] and control(*x['to'][:2], False) == x['to'][2]
    except (KeyError, ValueError, AttributeError, TypeError):   # a sheet that is not there
        holds = False
    return (x, False) if holds else (None, True)


def bounds(unit: str):
    """`((sheet, word), (sheet, word))` of the unit's first and last words in Cᵉ, or None."""
    x = _row(unit, PATH)[0]
    return (tuple(x['from'][:2]), tuple(x['to'][:2])) if x else None


def stale(unit: str) -> bool:
    return _row(unit, PATH)[1]


def sheets(unit: str):
    """`[(file, page)]` the unit's window goes through, in reading order, or None."""
    from foureditions.sources import bjt
    x = _row(unit, PATH)[0]
    if not x:
        return None
    (f0, n0), (f1, n1) = ((r.rsplit(':', 1)[0], int(r.rsplit(':', 1)[1])) for r in (x['from'][0], x['to'][0]))
    files = x.get('files') or [f0]
    return [(f, p.page_no) for f in files for p in bjt.pages(f)
            if (f != f0 or p.page_no >= n0) and (f != f1 or p.page_no <= n1)]
