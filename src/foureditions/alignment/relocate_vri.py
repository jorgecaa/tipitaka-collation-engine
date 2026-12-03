#!/usr/bin/env python3
"""relocaliza_vri — which VRI paragraph a badly linked row really corresponds to.

    python3 relocaliza_vri.py         # writes revision-vri/candidatas.json and summarises it

Why it exists (Jorge, 2026-10-15): the master table gives some rows another's VRI
paragraph —«AN 8.10» read as «8.1» gives it paragraph 1, that of AN 8.1; AN 3.51
falls on 3.52's— or gives it none. Those rows are in quarantine with reason: their
VRI text is not theirs. **The VRI's XML is not touched** (Jorge: "we cannot edit
VRI any more, only adding critical apparatus is allowed"): what would be corrected is the table's
pointer, in a separate layer, like `revision-se/localizaciones.json`.

**This measures and proposes; it applies nothing.** For each quarantined row of the four nikāyas
whose VRI paragraph is missing or shared with another row, it looks for the VRI sutta
whose title is the row's. A proposal could be accepted without human review
only if it meets the three conditions:

1. **the title belongs to a single sutta** of the VRI file;
2. **the paragraph is not used by another row** of the table (except its own);
3. **the row's Thai text matches it**: it shares half of the vocabulary,
   the same bar as the quarantine (`build_foureditions._casan`).

The VRI's titles are read from the XML: each `<p rend="subhead">` is assigned to the first
numbered paragraph following it. They are compared without diacritics, without the number in front and
without capitals.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import datetime
import json
import os
import re
import sys
import unicodedata

ROOT = workspace_root()
FOLDER = project_path('revision-vri')
CANDIDATES = os.path.join(FOLDER, 'candidatas.json')
NIKAYAS = ('DN', 'MN', 'SN', 'AN')


def plain(s: str) -> str:
    """The title for comparing: without a number in front, without diacritics or signs."""
    s = re.sub(r'^\s*[\d\-–.() ]+', '', s or '')
    s = unicodedata.normalize('NFD', s.lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', s)


_TITLES = {}


def titles(file: str) -> dict:
    """`{plain title: [paragraphs]}` of the VRI file."""
    if file not in _TITLES:
        with open(project_path('vri-xml', file + '.mul.xml'), encoding='utf-16') as fh:
            t = fh.read()
        out, pendiente = collections.defaultdict(list), None
        for m in re.finditer(r'<p rend="([^"]*)"(?: n="([^"]*)")?[^>]*>(.*?)</p>', t, re.S):
            rend, n, body = m.groups()
            if rend == 'subhead':
                pendiente = plain(re.sub(r'<[^>]+>', '', body))
            elif n and pendiente:
                out[pendiente].append(n)
                pendiente = None
        _TITLES[file] = out
    return _TITLES[file]


def vocabulary(t: str) -> set:
    t = re.sub(r'[^\w\s]', ' ', t.replace('ṁ', 'ṃ').lower())
    return {w for w in t.split() if len(w) > 3}


def match(a: str, b: str) -> float:
    va, vb = vocabulary(a), vocabulary(b)
    return len(va & vb) / len(va) if len(va) >= 5 and len(vb) >= 5 else 0.0


def candidates() -> list:
    pass  # Package imports do not depend on the workspace directory.
    from foureditions.sources import se as se
    from foureditions.sources import vri as vri
    with open(project_path('foureditions.json'), encoding='utf-8') as fh:
        U = [u for u in json.load(fh) if u['id'].split()[0] in NIKAYAS]
    used = collections.defaultdict(list)
    for u in U:
        c = u.get('cst') or {}
        if c.get('paragraph'):
            used[(c['file'], c['paragraph'])].append(u['id'])
    out = []
    for u in U:
        if 'quarantine' not in (u.get('flags') or []):
            continue
        c = u.get('cst') or {}
        if not c.get('file'):
            continue
        current = c.get('paragraph')
        if current and len(used[(c['file'], current)]) < 2:
            continue                         # its paragraph is its alone: it is not this error
        hits = titles(c['file']).get(plain(u.get('title')), [])
        caso = {'id': u['id'], 'titulo': u.get('title'), 'archivo_vri': c['file'],
                'parrafo_tabla': current, 'comparte_parrafo_con':
                    [x for x in used.get((c['file'], current), []) if x != u['id']],
                'propuesta': hits[0] if len(hits) == 1 else None,
                'titulo_unico': len(hits) == 1, 'titulo_hallado': bool(hits)}
        if caso['propuesta']:
            p = caso['propuesta']
            caso['ya_es_el_suyo'] = p == current
            others = [x for x in used.get((c['file'], p), []) if x != u['id']]
            caso['parrafo_libre'] = not others
            caso['lo_usa'] = others
            location = (u.get('se') or {})
            se_t = None
            if location.get('file') and location.get('lines'):
                try:
                    se_t = se.at(f"{location['file']}:{location['lines']}")
                except Exception:
                    se_t = None
            try:
                pv = vri.paragraph(c['file'], p)
            except Exception:
                pv = None
            caso['comparte_se'] = round(match(pv.text, se_t), 2) if pv and se_t else None
            caso['casa_se'] = (caso['comparte_se'] or 0) >= 0.5
            caso['tres_condiciones'] = caso['titulo_unico'] and caso['parrafo_libre'] \
                and caso['casa_se'] and not caso['ya_es_el_suyo']
        out.append(caso)
    return out


def main(argv: list) -> int:
    cs = candidates()
    os.makedirs(FOLDER, exist_ok=True)
    with open(CANDIDATES, 'w', encoding='utf-8') as fh:
        json.dump({'que_es': ('Filas en cuarentena de los cuatro nikāyas con el párrafo de la VRI '
                              'vacío o compartido con otra fila, y el párrafo que les da su título. '
                              'Propuestas, no decisiones; el XML de la VRI no se toca. Hecho por '
                              '`relocaliza_vri.py`.'),
                   'hecho': datetime.datetime.now().isoformat(timespec='seconds'),
                   'casos': cs}, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    c = collections.Counter()
    for x in cs:
        if not x['titulo_hallado']:
            c['título no hallado en la VRI'] += 1
        elif not x['titulo_unico']:
            c['título de varios suttas'] += 1
        elif x['ya_es_el_suyo']:
            c['su párrafo ya es el bueno (la mal enlazada es la otra fila)'] += 1
        elif x['tres_condiciones']:
            c['cumple las tres condiciones'] += 1
        elif not x['parrafo_libre']:
            c['el párrafo propuesto lo usa otra fila'] += 1
        elif x['comparte_se'] is None:
            c['sin texto tailandés con que comprobar'] += 1
        else:
            c['el texto tailandés no casa'] += 1
    print(f'{len(cs)} filas → {os.path.relpath(CANDIDATES, ROOT)}')
    for k, v in c.most_common():
        print(f'  {v:4}  {k}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
