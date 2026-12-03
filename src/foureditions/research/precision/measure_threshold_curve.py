"""The quality threshold's curve: what enters, how much of it is valid, how much valid is lost.

Question (Jorge, 2026-11-28): move the score threshold (`collated.UMBRAL`, 0.93) and, at
each value, count what enters and what of it is wrong, against a fabricated truth.

Each (unit, seed) goes through `calibration.unit` — the same harness that calibrated the
score: fabricated witnesses (`norm=True`), production collation and pruning, and for each
printed claim its validity (`calibration._valid`) and its signals (class, form, literal
check).  The score is the production one, `collated.puntaje`, with the frozen
`fiabilidad.json`.  **Held out**: seed 3 and units other than the calibration's 22.

At each threshold t: `enter` = claims with score ≥ t; `precision` = valid among them;
`retained` = valid entering / valid printed.  The collation's own recall R0 (planted
alterations that print, `ground_truth.judge`, same books) times `retained` approximates the
recall after the threshold.  95 % intervals by a bootstrap over units.

**Not run here**: the recovery below the threshold (`collated.recuperada`), the concordance
filter, and the claims of what an apparatus declares (`v.l.`), which are not fabricated.

    python -m foureditions.research.precision.measure_threshold_curve [--units 20] [--workers 2]
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import sys

from foureditions.config.runtime import workspace_root

OUT = os.path.join(workspace_root(), 'research', 'precision', 'threshold_curve.json')
SEED = 3
THRESHOLDS = (0.0, 0.5, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99)


def run(uid):
    from foureditions.verification import calibration as cal
    from foureditions.apparatus import collated
    from foureditions.alignment import collate as co
    from foureditions.verification import ground_truth as gt
    rows = cal.unit((uid, SEED))
    if any('error' in r for r in rows):
        return {'unit': uid, 'error': rows[0].get('error')}
    claims = [{'valid': bool(r['valida']), 'kind': r['clase'],
               'score': collated.puntaje(r['clase'], r['forma'], r['literal'])}
              for r in rows]
    U = co._units()
    k = co.locate(U, uid)
    base = co._for_collation(co.aparato(U, k)[0] or '')
    book = gt.fabricate(uid, base, seed=SEED, vecinos=gt._neighboring(U, k), norm=cal.NORM)
    v = gt.judge(book, gt.passes(book))
    ok = sum(1 for a in v.is_ok if a.expected_ok != 'nada')
    bad = sum(1 for a, _ in v.wrong if a.expected_ok != 'nada')
    return {'unit': uid, 'k': ok + bad, 'd': ok, 'claims': claims}


def at(units, t):
    enter = [c for u in units for c in u['claims'] if c['score'] >= t]
    valid_all = sum(c['valid'] for u in units for c in u['claims'])
    v = sum(c['valid'] for c in enter)
    K = sum(u['k'] for u in units)
    D = sum(u['d'] for u in units)
    r0 = D / K if K else 0.0
    ret = v / valid_all if valid_all else 0.0
    return {'enter': len(enter), 'invalid_in': len(enter) - v,
            'precision': v / len(enter) if enter else None,
            'retained': ret, 'valid_out': valid_all - v,
            'recall0': r0, 'recall': r0 * ret}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--units', type=int, default=20)
    ap.add_argument('--workers', type=int, default=2)
    a = ap.parse_args()
    dose = json.load(open(os.path.join(os.path.dirname(OUT), 'dose_response.json')))
    sample = dose['units'][:a.units]
    with mp.get_context('fork').Pool(a.workers) as pool:
        res = []
        for r in pool.imap_unordered(run, sample):
            print(r['unit'], r.get('error') or len(r['claims']), file=sys.stderr, flush=True)
            res.append(r)
    good = [r for r in res if 'claims' in r]
    rnd = random.Random(SEED)
    table = {}
    for t in THRESHOLDS:
        point = at(good, t)
        bs = sorted((at([rnd.choice(good) for _ in good], t) for _ in range(2000)),
                    key=lambda x: x['recall'])
        prec = sorted(x['precision'] or 0 for x in bs)
        rec = [x['recall'] for x in bs]
        point['precision_95'] = [prec[49], prec[1949]]
        point['recall_95'] = [rec[49], rec[1949]]
        table[str(t)] = point
    out = {'seed': SEED, 'units': [r['unit'] for r in good],
           'errors': [r for r in res if 'error' in r], 'curve': table,
           'claims': sum(len(r['claims']) for r in good)}
    json.dump(out | {'rows': good}, open(OUT, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
