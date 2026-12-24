"""What `verify` says of the passages written out and of the words before them, on the real notes of a
regeneration (docs/PLAN-peyyalas-ce.md; 2026-12-24).

Two rules of 2026-12-24, each as it is and against its controls:

    word      a marked word that is a reading of its own (`verify.PASSAGE_CONTEXT`), with the
              passage as context and without it
    in part   Cᵉ's `in full in part` (`verify.IN_PART`)

The claims are made again from the XML and the sidecar, also those set aside. **Controls**, whose
notes should not pass: the note moved three words on and back; and, for the words, the note at
another place with the same lemma where the record says that the edition reads as the VRI. Writes
`passages_verified_{word,in_part}.tsv` and `passages_verified_summary.json`. Changes no note.
**Named `measure_`** to stay outside the collation fingerprint.

    python -m foureditions.research.precision.measure_passages_verified --from build/DIR
"""
from __future__ import annotations

import argparse
import bisect
import collections
import html
import json
import multiprocessing
import os
import re
import time

MOVES = (3, -3)
_LEMMA = re.compile(r'<app lemma="([^"]*)"')
_PARTIAL = re.compile(r'<rdg ([^>]*full="partial"[^>]*)/>')
NOTES: dict = {}


def _claim(name: str, unit: str, m, attribute: dict, e: str, lemma: str, reading: str) -> dict:
    from foureditions.apparatus import xml_notes as xn
    return {'archivo': name[:-len('.mul.xml')], 'sigla': e, 'nikaya': xn._NIKAYA[xn._key(name)],
            'unidad': unit, 'nota': int(attribute['n']), 'texto': f'{lemma}{e} {reading}', 'q': '',
            'edicion': e, 'aparato': False, 'clausula': reading, 'lectura': reading,
            'referencias': {k: attribute[k] for k in ('Be', 'Ce', 'Ee', 'Se', 'Ms', 'Ke')
                            if k in attribute},
            'direccion': {}, '_ini': m.start(), '_fin': m.end()}


def claims_of(name: str) -> tuple:
    """(claims about words, claims in part, {edition: places where the record says something else
    than the VRI}) of one XML file."""
    from foureditions.apparatus import xml_notes as xn
    from foureditions.verification import verify as ve
    with open(os.path.join(xn.XML, name), encoding='utf-16') as fh:
        raw = fh.read()
    lemmas, unit, words, part, notes = xn.written_lemmas(raw), '', [], [], []
    for m in xn._NOTE.finditer(raw):
        a = xn._attributes(m.group(2))
        if m.group(1):
            if a.get('status') == 'collated':
                unit = html.unescape(a.get('unit', ''))
            continue
        entry, lemma = NOTES.get(f"{unit}|{a.get('n')}") or {}, lemmas.get(m.start(), '')
        aside = entry.get('apartan') or {}
        notes.append((m, entry))
        for e, x in (entry.get('desplegados') or {}).items():
            got = (entry.get('lecturas') or {}).get(e) or (aside.get(e) or {}).get('que') or {}
            if got.get('lectura'):
                said = got['lectura'].split()
                words.append({**_claim(name, unit, m, a, e, lemma, got['lectura']),
                              'clase': 'lectura', 'puntaje': (entry.get('puntajes') or {}).get(e),
                              'tras': ' '.join(x['lectura'].split()[len(said):])})
        for r in _PARTIAL.finditer(m.group(0)):
            x = {k: html.unescape(v) for k, v in xn._attributes(r.group(1)).items()}
            if x['wit'] in ve.IN_PART and x['wit'] not in (entry.get('desplegados') or {}):
                # `lectura` empty, as `xml_notes` gives it for an `in full`
                part.append({**_claim(name, unit, m, a, x['wit'], lemma, x.get('reading', '')), 'lectura': '',
                             'clase': 'in full', 'pasaje': x,
                             'puntaje': (entry.get('puntajes') or {}).get(x['wit'])})
    said = collections.defaultdict(set)
    if words:
        before = ve._index(name[:-len('.mul.xml')])[1]
        keys = sorted(before)
        for m, entry in notes:
            w = before[keys[max(0, bisect.bisect_right(keys, m.start()) - 1)]]
            lemma = _LEMMA.search(m.group(0))
            here = {s.split('-')[0] for f in ('lecturas', 'apartan', 'callan', 'desplegados')
                    for s in entry.get(f) or {}} - set(entry.get('concuerda') or {})
            for e in here:
                said[e].update(range(w - (len(lemma[1].split()) if lemma else 1), w + 1))
    return ve._enrich(words), ve._enrich(part), said


def _at(p: dict, wi: int):
    from foureditions.verification import verify as ve
    return ve.Claim({**dict(p), '_wi': wi})


def _word(p: dict) -> dict:
    """The routes of a claim about a word, with its passage and without it."""
    from foureditions.verification import verify as ve
    with_, without = ve.caminos(p), ve.caminos(ve.Claim({k: v for k, v in dict(p).items() if k != 'tras'}))
    return {'with': sum((with_ or {}).values()) >= 2, 'without': sum((without or {}).values()) >= 2,
            'routes': ' '.join(k for k, v in (with_ or {}).items() if v) or 'none'}


def one(name: str) -> tuple:
    from foureditions.verification import in_full, verify as ve
    words, part, said = claims_of(name)
    rows, rows_part = [], []
    for p in words:
        W, wi, (lo, hi, k) = p['_W'], p['_wi'], ve._span_idx(p)
        lemma = [ve.letters(w) for w in W[wi - k:wi]]
        again = [j for j in range(lo + k + 1, hi) if j != wi
                 and [ve.letters(w) for w in W[j - k:j]] == lemma
                 and not said[p['edicion']].intersection(range(j - k, j + 1))]
        rows.append((p, _word(p), [_word(_at(p, wi + by)) for by in MOVES],
                     [_word(_at(p, j)) for j in again]))
    for p in part:
        claim = ve.passage_claim(p)
        rows_part.append((p, *([in_full.routes(c) if c else None for c in (
            claim, *(in_full.moved(claim, by) for by in MOVES))] if claim else [None] * 3)))
    plain = lambda p: {k: p.get(k) for k in ('unidad', 'nota', 'edicion', 'lectura', 'tras',   # noqa: E731
                                             'puntaje', 'pasaje')}
    return ([(plain(r[0]), *r[1:]) for r in rows], [(plain(r[0]), *r[1:]) for r in rows_part])


def _share(got: list) -> str:
    return f'{sum(got)}/{len(got)} = {100 * sum(got) / len(got):.1f} %' if got else '0/0'


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--from', dest='source', required=True, help='the output of a regeneration')
    ap.add_argument('--procesos', type=int, default=3)
    a = ap.parse_args()
    t0 = time.time()
    os.environ['FOUREDITIONS_SALIDAS'] = os.path.abspath(a.source)
    from foureditions.apparatus import xml_notes as xn
    from foureditions.research.precision.measure_gate_divisions import _table
    from foureditions.research.precision.measure_pts_start import OUT_DIR
    assert xn.XML.startswith(os.path.abspath(a.source)), xn.XML
    with open(os.path.join(a.source, 'informes', 'notas-del-xml.json'), encoding='utf-8') as fh:
        NOTES.update({k: v for k, v in json.load(fh).items()})
    names = sorted(xn.archivos(), key=lambda n: -os.path.getsize(os.path.join(xn.XML, n)))
    with multiprocessing.get_context('fork').Pool(a.procesos) as pool:
        done = dict(zip(names, pool.imap(one, names, chunksize=1)))
    words = [r for n in sorted(done) for r in done[n][0]]
    part = [r for n in sorted(done) for r in done[n][1]]
    _table(os.path.join(OUT_DIR, 'passages_verified_word.tsv'),
           ['unit', 'note', 'edition', 'reading', 'passage', 'score', 'without', 'with', 'routes',
            'moved', 'reads as the VRI elsewhere'],
           [{'unit': p['unidad'], 'note': p['nota'], 'edition': p['edicion'], 'reading': p['lectura'],
             'passage': p['tras'], 'score': p['puntaje'], 'without': 'yes' if r['without'] else 'no',
             'with': 'yes' if r['with'] else 'no', 'routes': r['routes'],
             'moved': _share([x['with'] for x in mv]),
             'reads as the VRI elsewhere': _share([x['with'] for x in again])}
            for p, r, mv, again in words])
    passes = lambda r: bool(r) and all(r.values())                          # noqa: E731
    said = lambda r: '' if r is None else ' '.join(k for k, v in r.items() if v) or 'none'  # noqa: E731
    _table(os.path.join(OUT_DIR, 'passages_verified_in_part.tsv'),
           ['unit', 'note', 'edition', 'reading', 'words', 'from', 'to', 'score', 'routes',
            'moved 3 on', 'moved 3 back'],
           [{'unit': p['unidad'], 'note': p['nota'], 'edition': p['edicion'], 'reading': p['pasaje'].get('reading'),
             'words': p['pasaje'].get('full-words'), 'from': p['pasaje'].get('full-from'),
             'to': p['pasaje'].get('full-to'), 'score': p['puntaje'], 'routes': said(r),
             'moved 3 on': said(on), 'moved 3 back': said(back)} for p, r, on, back in part])
    moved = [r for x in part for r in x[2:] if r is not None]
    out = {'source': a.source, 'word': {
        k: {'as it is': _share([r[k] for _, r, _, _ in words]),
            'moved 3 words': _share([x[k] for _, _, mv, _ in words for x in mv]),
            'where the edition reads as the VRI': _share([x[k] for *_, again in words for x in again])}
        for k in ('without', 'with')},
        'in part': {'no claim could be made': sum(r is None for _, r, _, _ in part),
                    'as it is': _share([passes(r) for _, r, _, _ in part]),
                    'moved 3 words': _share([passes(r) for r in moved])}}
    with open(os.path.join(OUT_DIR, 'passages_verified_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
