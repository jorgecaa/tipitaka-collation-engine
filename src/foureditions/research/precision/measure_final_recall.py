"""Recall of the XML's two filters together, against a fabricated truth (step 2 of making the
three coverage measures converge; Jorge, 2026-11-28).

`measure_threshold_curve` ran the score threshold alone.  The XML also keeps only what two of
the three routes of `verify` reconstruct (double or triple concordance).  This applies both to
the **same** claims, so their correlation is in the figure:

  for each (unit, seed 3) of the threshold curve: `calibration.unit` gives each printed claim's
  validity and signals → `collated.puntaje`; the same book (same seed, `norm=True`) through
  `ground_truth.passes` again, in the same order, gives each claim's site, and the routes are
  asked with `measure_truth.page` + `measure_truth.judge` (the functions of `verify`, as
  `measure_truth` asks them).  A claim enters when score ≥ 0.93 and two routes carry it.
  `inserts …pe…` and `in full` are not asked here: `in full` never enters the XML; `inserts
  …pe…` is counted as entering when its score passes (its own routes, `pe_routes`, read marks
  in real pages).

  **Today's rule** (`today`; Jorge, 2026-12-11: «sí»): a reading (class `lectura`) read
  literally at its word address and scored at the threshold enters whatever its routes say,
  unless `repetition.address_site` puts it in another repetition (`verify.deterministic`).
  The books go through `ground_truth.passes` with their sheets (`ground_truth.sheets_of`), so
  the collation addresses each reading as on real pages.  `both` keeps the 28 November filter,
  for comparison.  What `verify.SAME_NOTE` changes (a verdict kept between rounds) is not run:
  the bench has one round.

  R0 = planted alterations that print (`ground_truth.judge`); recall = R0 × valid entering /
  valid printed.  95 % intervals by a bootstrap over units.

Not run: the recovery below the threshold (`collated.recuperada`), `throughout` at its other
occurrences, the XML's rules that set aside headings, unions and elisions (those cases are not
fabricated as readings).

    python -m foureditions.research.precision.measure_final_recall [--workers 2]
        [--units-file UNITS.json] [--out OUT.json]
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import sys

from foureditions.config.runtime import workspace_root

OUT = os.path.join(workspace_root(), 'research', 'precision', 'final_recall.json')
SEED = 3
THRESHOLD = 0.93
TEXT = ('lectura', 'omisión', 'adición (inserts X)')


def run(uid):
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated
    from foureditions.research.precision import measure_truth as mt
    from foureditions.verification import calibration as cal
    from foureditions.verification import ground_truth as gt
    from foureditions.verification import repetition as rep
    rows = cal.unit((uid, SEED))
    if any('error' in r for r in rows):
        return {'unit': uid, 'error': rows[0].get('error')}
    U = co._units()
    k = co.locate(U, uid)
    base = co._for_collation(co.aparato(U, k)[0] or '')
    book = gt.fabricate(uid, base, seed=SEED, vecinos=gt._neighboring(U, k), norm=cal.NORM)
    sheets = gt.sheets_of(book)
    rep.FABRICATED_SHEETS.clear()
    for pages in sheets.values():
        for ref, text in pages:
            rep.FABRICATED_SHEETS[ref] = text.split()
    s = gt.passes(book, sheets)
    aw = co._for_collation(book.base).split()
    v_ = gt.judge(book, s)
    ok = sum(1 for a in v_.is_ok if a.expected_ok != 'nada')
    bad = sum(1 for a, _ in v_.wrong if a.expected_ok != 'nada')
    bw = book.base.split()
    TW = {sig: t.split() for sig, t in book.witnesses.items()}
    order = [(v, sig) for v in s.printed_items for sig in v.readings if sig in cal._EDITION]
    if len(order) != len(rows):
        return {'unit': uid, 'error': f'order {len(order)} != rows {len(rows)}'}
    claims, mismatch = [], 0
    for (v, sig), r in zip(order, rows):
        if v.base.strip()[:60] != r['lema'] or sig != r['testigo']:
            mismatch += 1
        score = collated.puntaje(r['clase'], r['forma'], r['literal'])
        routes = None
        kind = r['clase']
        if kind in TEXT and sig in TW:
            n = len(v.base.split())
            a, b = v.position - n, v.position
            if a >= 1 and b < len(bw):
                l = v.readings[sig]
                lectura = l[len(v.base.strip()) + 1:] if kind.startswith('adición') else l
                cut = mt.page(bw, TW[sig], a, b)
                if cut is not None:
                    Bp, ia, ip, T = cut
                    if kind.startswith('adición'):
                        ia = ip
                    routes = mt.ways(mt.judge(Bp, ia, ip, kind, lectura, T, sig))[mt.HOY]
        if kind == 'in full':
            concord = False
        elif kind in TEXT:
            concord = routes is not None and routes >= 2
        else:
            concord = True
        claims.append({'valid': bool(r['valida']), 'kind': kind, 'score': score,
                       'routes': routes, 'concord': concord,
                       'rule': kind == 'lectura' and score >= THRESHOLD
                       and _rule(rep, aw, v, sig, uid)})
    return {'unit': uid, 'k': ok + bad, 'd': ok, 'mismatch': mismatch, 'claims': claims}


def _rule(rep, W, v, sig, uid) -> bool:
    """`verify.deterministic` on a bench reading: literal word address, and the address not
    in another repetition (the score is asked by the caller)."""
    from foureditions.apparatus.collated import address_text
    d = (v.address or {}).get(sig)
    if not d or d.get('check') != 'literal':
        return False
    p = {'clase': 'lectura', 'edicion': sig, '_W': W, '_wi': v.position, 'unidad': uid,
         'direccion': {'at': address_text(tuple(d['start']), tuple(d['end'])),
                       'at-check': 'literal'}}
    rep.LAST.clear()
    try:
        said = rep.address_site(p, len(v.base.split()))
    except Exception:
        return False
    return said != 'base' and not said.startswith('error')


def tally(units):
    K = sum(u['k'] for u in units)
    D = sum(u['d'] for u in units)
    cs = [c for u in units for c in u['claims']]
    valid = [c for c in cs if c['valid']]
    def enter(c, which):
        return {'score': c['score'] >= THRESHOLD, 'concord': c['concord'],
                'both': c['score'] >= THRESHOLD and c['concord'],
                'today': c['score'] >= THRESHOLD and (c['concord'] or c.get('rule', False))}[which]
    out = {'R0': D / K if K else 0.0, 'claims': len(cs), 'valid': len(valid)}
    for which in ('score', 'concord', 'both', 'today'):
        e = [c for c in cs if enter(c, which)]
        ve = sum(c['valid'] for c in e)
        out[which] = {'enter': len(e), 'precision': ve / len(e) if e else None,
                      'retained': ve / len(valid) if valid else None,
                      'recall': out['R0'] * ve / len(valid) if valid else None}
    by = {}
    for kind in sorted({c['kind'] for c in cs}):
        v = [c for c in valid if c['kind'] == kind]
        e = [c for c in v if enter(c, 'both')]
        e2 = [c for c in v if enter(c, 'today')]
        by[kind] = {'valid': len(v), 'retained_both': len(e) / len(v) if v else None,
                    'retained_today': len(e2) / len(v) if v else None}
    out['by_kind'] = by
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=2)
    ap.add_argument('--units-file', default=None,
                    help='a JSON list of units (default: those of threshold_curve.json)')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    if a.units_file:
        sample = json.load(open(a.units_file))
    else:
        sample = json.load(open(os.path.join(os.path.dirname(OUT), 'threshold_curve.json')))['units']
    with mp.get_context('fork').Pool(a.workers) as pool:
        res = []
        for r in pool.imap_unordered(run, sample):
            print(r['unit'], r.get('error') or len(r['claims']), r.get('mismatch'),
                  file=sys.stderr, flush=True)
            res.append(r)
    good = [r for r in res if 'claims' in r]
    point = tally(good)
    rnd = random.Random(SEED)
    bs = [tally([rnd.choice(good) for _ in good]) for _ in range(2000)]
    for which in ('score', 'concord', 'both', 'today'):
        rec = sorted(x[which]['recall'] for x in bs)
        prec = sorted(x[which]['precision'] or 0 for x in bs)
        point[which]['recall_95'] = [rec[49], rec[1949]]
        point[which]['precision_95'] = [prec[49], prec[1949]]
    out = {'seed': SEED, 'units': [r['unit'] for r in good],
           'errors': [r for r in res if 'error' in r],
           'mismatches': sum(r['mismatch'] for r in good), 'result': point}
    json.dump(out | {'rows': good}, open(a.out, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
