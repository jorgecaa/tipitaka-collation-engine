#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""referencias_dop — taxonomy of the DoP's references and their locus here.

The DoP cites by PTS volume/page/line (`AN I 211,35`), by verse in the
Th/Thī (`Th 49`, `Thī 386`) or by cross-reference (`ad Pv 143`, `et passim`). Here they are
parsed and the `foureditions` unit containing the locus is looked up: the page
for the four nikāyas, the verse for the Th/Thī.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.dop_references')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os
import re

ROOT = workspace_root()
UNITS = project_path('foureditions.json')

ROMAN_NUMERAL = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5}
BOOK = {'Dīgha Nikāya': 'dn', 'Majjhima Nikāya': 'mn', 'Samyutta Nikāya': 'sn',
         'Aṅguttara Nikāya': 'an', 'Theragāthā': 'thag', 'Therīgāthā': 'thig'}
LETTER = {'dn': 'DN', 'mn': 'MN', 'sn': 'SN', 'an': 'AN', 'thag': 'Th', 'thig': 'Thī'}


def _units() -> list:
    with open(UNITS, encoding='utf-8') as fh:
        return json.load(fh)


def parse_ref(work: str, ref: str) -> list:
    """The references of a work: `[{tipo, libro, volumen, pagina, linea,
    linea_fin, verso, verso_fin, texto}]` (empty if not understood)."""
    ref = (ref or '').strip()
    book = BOOK.get(work)
    out = []
    # Th / Thī: verse or range of verses
    m = re.match(r'^(Th|Thī)\s+(\d+)(?:\s*-\s*(\d+))?$', ref)
    if m or (book in ('thag', 'thig') and re.fullmatch(r'\d+(?:\s*-\s*\d+)?', ref)):
        if m:
            book = 'thag' if m.group(1) == 'Th' else 'thig'
            a, b = int(m.group(2)), int(m.group(3) or m.group(2))
        else:
            a, b = (int(x) for x in ref.split('-')) if '-' in ref else (int(ref), int(ref))
        return [{'tipo': 'verso', 'libro': book, 'verso': a, 'verso_fin': b,
                 'texto': ref}]
    # DN/MN/SN/AN: volume and one or several pages/lines
    m = re.match(r'^(DN|MN|SN|AN)\s+([IVX]+)\s+(.*)$', ref)
    if m:
        book = {'DN': 'dn', 'MN': 'mn', 'SN': 'sn', 'AN': 'an'}[m.group(1)]
        vol, rest = ROMAN_NUMERAL[m.group(2)], m.group(3)
    elif book in ('dn', 'mn', 'sn', 'an'):
        m = re.match(r'^([IVX]+)\s+(.*)$', ref)
        if not m:
            return []
        vol, rest = ROMAN_NUMERAL[m.group(1)], m.group(2)
    else:
        # work with its own abbreviation (commentaries, Jātaka, etc.): page/line
        for mm in re.finditer(r'(\d+)\s*,\s*(\d+)(?:\s*-\s*(\d+))?', ref):
            out.append({'tipo': 'pagina', 'libro': None, 'volumen': None,
                        'pagina': int(mm.group(1)), 'linea': int(mm.group(2)),
                        'linea_fin': int(mm.group(3)) if mm.group(3) else None,
                        'texto': ref})
        return out
    for mm in re.finditer(r'(\d+)\s*,\s*(\d+)(?:\s*-\s*(\d+))?', rest):
        out.append({'tipo': 'pagina', 'libro': book, 'volumen': vol,
                    'pagina': int(mm.group(1)), 'linea': int(mm.group(2)),
                    'linea_fin': int(mm.group(3)) if mm.group(3) else None,
                    'texto': ref})
    return out


def _pages(unit) -> dict:
    return (((unit.get('cst') or {}).get('pages') or {}).get('pts') or {})


def unit_for(ref: dict, units=None) -> list:
    """The `foureditions` units that contain the reference."""
    us = units if units is not None else _units()
    book = ref.get('libro')
    if not book:
        return []
    if ref['tipo'] == 'verso':
        a, b = ref['verso'], ref['verso_fin']
        out = []
        for u in us:
            if u.get('book') != ('Thag' if book == 'thag' else 'Thig'):
                continue
            r = (u.get('pts') or {}).get('ref', '')
            m = re.match(r'^(Th|Thī)\s+(\d+)(?:\s*-\s*(\d+))?$', r)
            if not m:
                continue
            x, y = int(m.group(2)), int(m.group(3) or m.group(2))
            if x <= b and a <= y:
                out.append(u)
        return out
    # page: the unit whose start page is the largest <= the DoP's page
    candidates = [u for u in us if u.get('book') == LETTER[book]
             and _pages(u).get('volume') == ref['volumen']
             and (_pages(u).get('page') or 0) <= ref['pagina']]
    if not candidates:
        return []
    candidates.sort(key=lambda u: (_pages(u).get('page') or 0,
                              (u.get('pts') or {}).get('ref', '')))
    return [candidates[-1]]


def normalize(t: str) -> str:
    import unicodedata
    return unicodedata.normalize('NFC', (t or '')).lower()


def matches(reading: str, forma: str) -> bool:
    """The reading and the form match: exactly, or the reading starts with the
    form (sandhi/ending) when the form is long or ends in `-`/`°`."""
    a = normalize(reading).replace('-', '').replace(' ', '').replace('°', '')
    b = normalize(forma).replace('-', '').replace(' ', '').replace('°', '')
    if not b:
        return False
    if a == b:
        return True
    if forma.rstrip().endswith(('-', '°')) and a.startswith(b):
        return True
    if len(b) >= 6 and a.startswith(b):
        return True
    return False


def search(text: str, forms: list):
    """`(forma, contexto)` of the first form found in the text, or None."""
    t = normalize(text)
    for f in forms:
        for m in re.finditer(r'[^\W\d_]+', t):
            if matches(m.group(0), f):
                start = max(0, m.start() - 90)
                return f, t[start:m.end() + 90].replace('\n', ' ')
    return None
