#!/usr/bin/env python3
"""relocaliza_bjt — the BJT locator of the Sutta Nipāta, from the edition's index.

    python3 relocaliza_bjt.py           # measures and reports, without writing
    python3 relocaliza_bjt.py --capa    # writes revision-bjt/localizaciones.json

Why it exists (Jorge, 2026-10-16): in the Sutta Nipāta the master table's `bjt_loc`
is wrong in every row. The first fourteen (Snp 1.1–2.2) point to the
Itivuttaka (`kn-iti`) and the rest are shifted several suttas (Snp 2.4, the
Maṅgalasutta, falls on `kn-snp:2`, which is the Uragasutta); Snp 2.3 has none.
Measured: the VRI's vocabulary matches the table's page between 0.00 and
0.15. The table is not touched: what is corrected goes in a separate layer, like the
Thai locations (`revision-se/localizaciones.json`), and
`build_foureditions.py` applies it.

**The site comes from the BJT's own index** (`bjt-tree.json`, through `enlace_bjt`), the
same that fixed the Aṅguttara and five books of the Khuddaka: `Snp v.s` is the leaf
`kn-snp-v-s`, **except in the fifth vagga, which the BJT numbers from 0** (the
Vatthugāthā is `kn-snp-5-0`): there `Snp 5.N` is `kn-snp-5-(N−1)`. Without that
shift the fifth vagga matched the VRI between 0.02 and 0.20; with it, between
0.67 and 0.94.

**Only what is checked against the text goes in**, with the quarantine bar
(0.5), measuring the share of the BJT sutta's vocabulary that is in the other text:

1. **against the Thai**, which has one span per sutta: it has to pass, and the
   neighbouring BJT leaves have to share less with it than the proposal;
2. **against the VRI**, when the row has a paragraph: it has to pass too.

The VRI alone is not enough: where the next sutta has no paragraph, the VRI's span
swallows it (Snp 3.2: 3,904 words in the VRI, 320 in the BJT) and the neighbouring leaf
also «passes». Measured with the control of sending each unit to its neighbour: against the
VRI 10 neighbours of 141 tests passed, exactly those ten; against the Thai, in
those ten the site shares 0.77–0.87 and the neighbour 0.01–0.18.

Snp 5.19 (Pārāyanānugītigāthā) has no leaf of its own: the BJT has a single
entry at the end of the vagga, `kn-snp-5-17`, which here goes to Snp 5.18
(Pārāyanatthutigāthā). Whether that entry covers both is not measured; 5.19 stays
without a site.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import datetime
import json
import os
import sys

ROOT = workspace_root()
LAYER = project_path('revision-bjt', 'localizaciones.json')
BAR = 0.5


def _sheet(unit_id: str):
    """The key of the BJT index leaf for `Snp v.s`, or None."""
    try:
        v, s = (int(x) for x in unit_id.split()[1].split('.'))
    except (IndexError, ValueError):
        return None
    return f'kn-snp-{v}-{s - 1 if v == 5 else s}'


def proposals() -> list:
    """One row per Sutta Nipāta unit: where the BJT index puts it, where
    the table had it and how it was checked."""
    from foureditions.alignment import collate as co
    from foureditions.alignment import bjt_link as eb
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import se as se
    sheets = dict(eb._sheets('kn-snp'))
    keys = list(sheets)
    us = co._units()

    def bjt_de(k):
        j = keys.index(k)
        return pn.normalize(eb.texto(sheets[k], sheets[keys[j + 1]] if j + 1 < len(keys)
                                     else None), 'bjt')

    out = []
    for i, u in enumerate(us):
        if u.get('book') != 'Snp':
            continue
        b = u.get('bjt') or {}
        row = {'id': u['id'], 'antes': f"{b['file']}:{b['page']}" if b.get('file') else None,
                'archivo': None, 'pagina': None, 'hoja': None,
                'comparte_se': None, 'comparte_vri': None, 'vecina_se': None}
        k = _sheet(u['id'])
        if k not in sheets:
            row['motivo'] = 'el índice del BJT no tiene hoja para esta unidad'
            out.append(row)
            continue
        n = sheets[k]
        row.update(archivo=n[2], pagina=n[3], hoja=k)
        t = bjt_de(k)
        location = u.get('se') or {}
        try:
            ts = pn.normalize(se.at(f"{location['file']}:{location['lines']}", keep_markup=False), 'se')
        except Exception:
            ts = ''
        if ts:
            row['comparte_se'] = round(pn.vocabulary_overlap(t, ts), 3)
            j = keys.index(k)
            neighboring = [keys[j + d] for d in (-1, 1)
                       if 0 <= j + d < len(keys) and keys[j + d].count('-') == 3]
            if neighboring:
                row['vecina_se'] = round(max(pn.vocabulary_overlap(bjt_de(v), ts) for v in neighboring), 3)
        tr = co._vri_span(us, i)
        if tr and u.get('cst', {}).get('paragraph'):
            row['comparte_vri'] = round(pn.vocabulary_overlap(
                t, pn.normalize(' '.join(x.text for x in tr), 'vri')), 3)
        if row['comparte_se'] is None:
            row['motivo'] = 'sin texto tailandés con que comprobarla'
        elif row['comparte_se'] < BAR:
            row['motivo'] = f"comparte {row['comparte_se']} con la tailandesa, bajo {BAR}"
        elif row['comparte_vri'] is not None and row['comparte_vri'] < BAR:
            row['motivo'] = f"comparte {row['comparte_vri']} con la VRI, bajo {BAR}"
        elif row['vecina_se'] is not None and row['vecina_se'] >= row['comparte_se']:
            row['motivo'] = 'una hoja vecina comparte con la tailandesa tanto o más'
        out.append(row)
    return out


def main(argv: list) -> int:
    rows = proposals()
    good = [f for f in rows if f['hoja'] and not f.get('motivo')]
    g = lambda x: '—' if x is None else f'{x:.2f}'
    print('unidad    tabla            → índice del BJT    tailandesa  VRI   hoja vecina')
    for f in rows:
        print(f"{f['id']:9} {str(f['antes']):16} → {str(f['archivo']) + ':' + str(f['pagina']):16}"
              f"  {g(f['comparte_se']):>8} {g(f['comparte_vri']):>5} {g(f['vecina_se']):>8}"
              f"  {f.get('motivo', '')}")
    print(f'{len(good)} de {len(rows)} unidades comprobadas (≥ {BAR})', file=sys.stderr)
    if '--capa' in argv:
        hecho = datetime.datetime.now().isoformat(timespec='seconds')
        os.makedirs(os.path.dirname(LAYER), exist_ok=True)
        with open(LAYER, 'w', encoding='utf-8') as fh:
            json.dump({
                'que_es': ('Localizaciones del BJT del Sutta Nipāta, desde el índice propio de '
                           'la edición (bjt-tree.json): la tabla maestra las tiene mal en todas '
                           'las filas. Solo las que comparten 0,5 o más con el texto tailandés '
                           'de la fila y con el de la VRI cuando tiene párrafo, y más que las '
                           'hojas vecinas con la tailandesa. '
                           'Hecho por `relocaliza_bjt.py --capa`.'),
                'hecho': hecho,
                'localizaciones': {f['id']: {k: f[k] for k in ('archivo', 'pagina', 'hoja', 'antes',
                                                               'comparte_se', 'comparte_vri',
                                                               'vecina_se')}
                                   for f in good},
                'sin_sitio': {f['id']: f.get('motivo', '') for f in rows if f not in good},
            }, fh, ensure_ascii=False, indent=1)
            fh.write('\n')
        print(LAYER, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
