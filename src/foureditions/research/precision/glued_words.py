"""Readings given as a witness's word for a base word that the witness reads right after
(`var/regresiones-2026-11-26/cierre-104.json`, «sin base»; Tha-ap 392: `ahū → Cᵉ mamaṃ`,
published on 2026-11-26 while Cᵉ reads `mamaṃ ahu`, a change of order).

CollateX now and then glues a witness's word to the base word before it and leaves the
witness's own reading of that base word in a row without base, where the loop never reads
it. The row then yields a claim —the witness reads the glued word for the base word— that
the witness's text contradicts, and the reading in the row without base is lost.

For every unit: the rows the loop sees, and the entries that came out of them. A row with a
base word `B` where witness `t` reads `X` (not the base by Jorge's list), followed by a row
without base where `t` reads a word that is `B` by Jorge's list or by skeleton, is a glued word. The claim
is recorded when an entry came out of that row with `X`, with whether the published XML
carries it.

    python3 -m foureditions.research.precision.glued_words --workers 3 --out glued.tsv
"""
import argparse
import contextlib
import csv
import html
import io
import json
import multiprocessing
import os
import re
import sys

BASE = 'Be'


def _units():
    from foureditions.alignment import collate as co
    return co._units()


def unit_rows(uid):
    """`(rows, entries, error)`: the rows the loop sees, `[(position, cells)]`, and the
    entries by `(last base word, witness)`."""
    os.environ.setdefault('FOUREDITIONS_SALIDAS', '/tmp/verif-cobertura/repro')
    os.environ.pop('COLACIONADA_CACHE', None)
    from foureditions.alignment import collate as co
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            U = co._units()
            i = co.locate(U, uid)
            if i is None:
                return [], [], 'unit not found'
            report, sheets = {}, {}
            txt = co.texts(U, i, report, sheets=sheets)
            filas, original, tap = [], co._collate, co.ROW_TAP

            def espía(*a, **k):
                antes = len(co.ROW_TAP)
                out = original(*a, **k)
                filas.extend((p, dict(c)) for p, c, _ in co.ROW_TAP[antes:])
                return out
            co._collate, co.ROW_TAP = espía, []
            try:
                vs = co.variantes(txt, report, sheets, collated=[])
            finally:
                co._collate, co.ROW_TAP = original, tap
            return filas, vs, ''
    except Exception as e:
        return [], [], f'{type(e).__name__}: {e}'[:200]


def glued(uid, filas, vs):
    """The glued words of one unit."""
    dicho = {(v.position, s): r for v in vs for s, r in (v.readings or {}).items()}
    out = []
    for (p, c), (q, d) in zip(filas, filas[1:]):
        base = str(c.get(BASE, ''))
        if not base or str(d.get(BASE, '')):
            continue
        for t, x in c.items():
            if t == BASE or not str(x) or co_same(x, base, t):
                continue
            palabras = [w for w in base.split() if any(co_same(y, w, t) for y in str(d.get(t, '')).split())]
            if palabras:
                out.append({'unidad': uid, 'posición': p + len(base.split()), 'base': base, 'testigo': t,
                            'pegada': str(x), 'sin base': str(d.get(t, '')), 'base_leída_detrás': ' '.join(palabras),
                            'afirmación': dicho.get((p + len(base.split()), t)) == str(x)})
    return out


_CO = None


def co_same(witness, base, siglum):
    """The same word by Jorge's list, or by skeleton (vowel length and retroflexion aside):
    the witness's own reading of the base word may vary, as `ahu` for `ahū`."""
    global _CO
    if _CO is None:
        from foureditions.alignment import collate as co
        _CO = co
    return _CO.same_reading(witness, base, siglum) or _CO._skeleton(witness) == _CO._skeleton(base)


def _one(uid):
    filas, vs, error = unit_rows(uid)
    return glued(uid, filas, vs) if not error else [{'unidad': uid, 'error': error}]


def published():
    """`(unit, last base word) → {(witness): reading}` of the XML notes that are published."""
    from foureditions.apparatus import xml_notes
    NOTE = re.compile(r'<note type="collation(-unit)?"([^>]*)>(.*?)</note>', re.S)
    RDG = re.compile(r'<rdg ([^>]*)/>')
    out = {}
    for name in xml_notes.archivos():
        with open(os.path.join(xml_notes.XML, name), encoding='utf-16') as fh:
            raw = fh.read()
        unit = None
        for m in NOTE.finditer(raw):
            a = xml_notes._attributes(m.group(2))
            if m.group(1):
                if a.get('status') == 'collated':
                    unit = html.unescape(a.get('unit', ''))
                continue
            app = re.search(r'<app ([^>]*)>', m.group(3))
            if not app or unit is None:
                continue
            ap = xml_notes._attributes(app.group(0)[5:-1])
            try:
                position = int(ap.get('base-position'))
            except (TypeError, ValueError):
                continue
            out[(unit, position)] = {xml_notes._attributes(r[0:-2]).get('wit'): html.unescape(
                xml_notes._attributes(r[0:-2]).get('reading') or '')
                for r in RDG.findall(m.group(3))}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=1)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    units = [u['id'] for u in _units()]
    if a.workers > 1:
        with multiprocessing.Pool(a.workers) as pool:
            results = pool.map(_one, units, chunksize=4)
    else:
        results = [_one(u) for u in units]
    rows = [r for rs in results for r in rs]
    errors = [r for r in rows if 'error' in r]
    rows = [r for r in rows if 'error' not in r]
    xml = published()
    for r in rows:
        r['publicada'] = xml.get((r['unidad'], r['posición']), {}).get(r['testigo']) == r['pegada']
    fields = ['unidad', 'posición', 'base', 'testigo', 'pegada', 'sin base', 'base_leída_detrás', 'afirmación', 'publicada']
    with open(a.out, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, delimiter='\t')
        w.writeheader()
        w.writerows(rows)
    by = {}
    for r in rows:
        d = by.setdefault(r['testigo'], {'palabras pegadas': 0, 'afirmación salió': 0, 'publicada': 0})
        d['palabras pegadas'] += 1
        d['afirmación salió'] += r['afirmación']
        d['publicada'] += r['publicada']
    print(f'{len(units)} unidades, {len(errors)} sin cotejar')
    for t, d in sorted(by.items()):
        print(f'  {t}: {d}')
    print(f'escrito {a.out}')


if __name__ == '__main__':
    sys.exit(main())
