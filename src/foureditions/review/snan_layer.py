#!/usr/bin/env python3
"""capa_snan — the Thai span of Saṃyutta and Aṅguttara rows that lacked it.

    python3 capa_snan.py           # writes revision-snan/enlaces.json
    python3 capa_snan.py --mide    # prints the table of what was measured, without writing

2026-10-31, in the autonomous verification of the Sutta Piṭaka's alignment (Jorge: "you have my
permission to … make corrections in the code"). Of the SN and AN rows in quarantine, 431
carry no Thai span (`se_loc`) and cannot pass the bar by construction. Here only
the narrowest class is touched: **a lone row between two neighbours that do carry a span in the same
Thai file**, so that the lines between the two spans cannot belong to another row of the
table. The proposed span is those lines, and it is accepted only if:

- it shares with the row's VRI passage (the same text the bar measures,
  `build_foureditions._texto_vri`) at least half the vocabulary, with the same measure as
  `_casan` (words of more than 3 letters);
- and it shares **more** than each control: the previous neighbour's span, the next one's, and the
  same number of lines shifted backward and forward.

The quarantine bar is not touched: the layer gives a span; whether the row passes or not is decided by
`build_foureditions._verificada` as for all. Gaps of several rows, empty ones and those that
do not carry the text stay as they are (they are counted in `--mide`). `build_foureditions.py` applies the
layer (step 6u) only where the table carries no span.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import csv
import datetime
import json
import os
import re
import sys

from foureditions.sources import se as se
from foureditions.sources import vri as vri

ROOT = workspace_root()
OUTPUT = project_path('revision-snan', 'enlaces.json')
TABLE = project_path('foureditions.tsv')
BOOKS = ('SN', 'AN')
BAR = 0.5
_LOCATION = re.compile(r'(.+\.txt):(\d+)-(\d+)$')


def _vocabulary(t: str) -> set:
    """The vocabulary `build_foureditions._casan` compares with (words of more than 3 letters)."""
    t = re.sub(r'[^\w\s]', ' ', (t or '').replace('ṁ', 'ṃ').lower())
    return {w for w in t.split() if len(w) > 3}


def _shared_fraction(a: str, b: str) -> float:
    A, B = _vocabulary(a), _vocabulary(b)
    return round(len(A & B) / len(A), 2) if len(A) >= 5 and len(B) >= 5 else 0.0


def _location(r):
    m = _LOCATION.match(r['se_loc'] or '')
    return (m.group(1), int(m.group(2)), int(m.group(3))) if m else None


def _vri_text(r):
    f, _, n = r['cst_ref'].partition(':')
    if not n:
        return None
    try:
        p = vri.paragraph(f, n, page=r['page_myanmar'] or None)
    except vri.VRIError:
        return None
    return p.text if p else None


def _at(fich, a, b):
    return se.at(f'{fich}:{a}-{b}') if a <= b else ''


def candidates():
    """Each SN/AN row in quarantine without a span, with its class and, if it is a gap of its own, what was measured."""
    rows = list(csv.DictReader(open(TABLE, encoding='utf-8'), delimiter='\t'))
    # the table carries applied, after this one (step 6u), the layers of `busca_snan`: `busqueda.json`
    # (6v, fills rows without a span) and `tramos.json` (6w, corrects spans, also those of this layer:
    # SN 14.1). They are undone in reverse order, to measure over the table this layer saw; otherwise, when
    # regenerating it, it dropped the rows that 6w changed and measured the gaps with the neighbours already corrected
    # and before that, the last one: `sn45.json` (6y, the Gaṅgāpeyyāla and the vaggas that follow it)
    from foureditions.review import sn45_layer
    rows = sn45_layer._undone(rows)
    for name, deshaz in (('tramos.json', lambda r, d: d['se_antes']), ('busqueda.json', lambda r, d: '')):
        path = os.path.join(os.path.dirname(OUTPUT), name)
        if not os.path.exists(path):
            continue
        later_layer = json.load(open(path, encoding='utf-8'))['filas']
        for r in rows:
            d = later_layer.get(r['id'])
            if d and r['se_loc'] == d['se_loc']:
                r['se_loc'] = deshaz(r, d)
                if not r['se_loc'] and 'quarantine' not in r['flags'].split('; '):
                    r['flags'] = '; '.join([*r['flags'].split('; '), 'quarantine'])
    # what this layer put counts again as «without span and in quarantine»: otherwise, when regenerating it
    # after applying it its rows would disappear from it
    if os.path.exists(OUTPUT):
        previa = json.load(open(OUTPUT, encoding='utf-8'))['filas']
        for r in rows:
            if r['id'] in previa and r['se_loc'] == previa[r['id']]['se_loc']:
                r['se_loc'] = ''
                r['flags'] = '; '.join([*r['flags'].split('; '), 'quarantine'])
    for i, r in enumerate(rows):
        if r['book'] not in BOOKS or 'quarantine' not in r['flags'].split('; ') or r['se_loc']:
            continue
        d = {'id': r['id']}
        jp = next((j for j in range(i - 1, -1, -1) if _location(rows[j])), None)
        jn = next((j for j in range(i + 1, len(rows)) if _location(rows[j])), None)
        t = _vri_text(r)
        if t is None:
            yield {**d, 'clase': 'sin texto de la VRI'}; continue
        if jp is None or jn is None or _location(rows[jp])[0] != _location(rows[jn])[0]:
            yield {**d, 'clase': 'vecinas en otro fichero'}; continue
        (f, _, a), (_, b, _) = _location(rows[jp]), _location(rows[jn])
        a, b = a + 1, b - 1
        if b < a:
            yield {**d, 'clase': 'hueco vacío'}; continue
        if jn - jp - 1 > 1:
            yield {**d, 'clase': f'hueco de {jn - jp - 1} filas'}; continue
        n = b - a + 1
        propia = _shared_fraction(t, _at(f, a, b))
        control = {'vecina anterior': _shared_fraction(t, se.at(rows[jp]['se_loc'])),
               'vecina siguiente': _shared_fraction(t, se.at(rows[jn]['se_loc'])),
               'desplazado atrás': _shared_fraction(t, _at(f, max(1, a - n), a - 1)),
               'desplazado delante': _shared_fraction(t, _at(f, b + 1, b + n))}
        ok = propia >= BAR and propia > max(control.values())
        yield {**d, 'clase': 'hueco propio, ' + ('pasa' if ok else 'no pasa'),
               'se_loc': f'{f}:{a}-{b}', 'propia': propia, 'controles': control,
               'vecinas': [rows[jp]['id'], rows[jn]['id']]}


def layer() -> dict:
    rows = {c['id']: {'se_loc': c['se_loc'], 'propia': c['propia'], 'controles': c['controles'],
                       'vecinas': c['vecinas']}
             for c in candidates() if c['clase'] == 'hueco propio, pasa'}
    return {'fecha': datetime.date.today().isoformat(),
            'regla': 'una fila sola entre dos vecinas con tramo tailandés en el mismo fichero; '
                     f'comparte ≥ {BAR} y más que las dos vecinas y que el hueco desplazado',
            'filas': rows}


if __name__ == '__main__':
    if '--mide' in sys.argv:
        from collections import Counter
        cs = list(candidates())
        for (lb, k), n in sorted(Counter((c['id'].split()[0], c['clase']) for c in cs).items()):
            print(f'{lb}  {k:28} {n}')
        for c in cs:
            if c['clase'].startswith('hueco propio'):
                print(c['id'], c['se_loc'], c['propia'], c['controles'])
        sys.exit()
    c = layer()
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w', encoding='utf-8') as fh:
        json.dump(c, fh, ensure_ascii=False, indent=1)
    print(len(c['filas']), 'filas →', OUTPUT)
