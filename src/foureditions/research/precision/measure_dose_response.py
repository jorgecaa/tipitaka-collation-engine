"""Dose–response with a fabricated truth: recall as the slope of detected against planted.

Question (Jorge, 2026-11-28): plant known alterations at several doses, count how many the
pipeline reports, fit a line, and read the quotient (recall) with its margin of error.

For each unit and dose f, `ground_truth.fabricate` builds the witnesses with every rate of
`ground_truth.RATES` multiplied by f; `ground_truth.passes` runs them through production
(`collate.variantes` + `tex.prune`, the same call as `tex.document`); `ground_truth.judge`
says which alterations came out as the ledger expects.  k = alterations that must print
(`expected_ok != 'nada'`), d = those that did; `surplus` = printed readings no alteration
explains.  Fit d = r·k + b by least squares over all (unit, dose) points; r and its 95 %
interval by a bootstrap over units.  Recall per dose shows whether the line bends.

**What this measures**: the collation and its pruning (the PDF path), not the XML's quality
filter nor the concordance filter, which the harness does not run.  Fabricated alterations
are not the corpus' (respelling, omission, abbreviation, division, sandhi, initials).

Units: the PPS sample of `measure_coverage_bound` (same seed), those of at most `--max-words`
base words, the first `--units` of them.

    python -m foureditions.research.precision.measure_dose_response [--units 20] [--workers 2]
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import random
import sys

from foureditions.config.runtime import workspace_root

OUT = os.path.join(workspace_root(), 'research', 'precision', 'dose_response.json')
DOSES = (0.25, 0.5, 1.0, 2.0, 4.0)
SEED = 20261128


def run(job):
    uid, f = job
    from foureditions.alignment import collate as co
    from foureditions.verification import ground_truth as gt
    U = co._units()
    k = co.locate(U, uid)
    base = co._for_collation(co.aparato(U, k)[0] or '')
    if not base.split():
        return None
    rates = {s: {t: v * f for t, v in r.items()} for s, r in gt.RATES.items()}
    lib = gt.fabricate(uid, base, seed=SEED, rates=rates, vecinos=gt._neighboring(U, k))
    if gt.review(lib):
        return {'unit': uid, 'dose': f, 'error': 'libro mal formado'}
    out = gt.passes(lib)
    v = gt.judge(lib, out)
    ok = sum(1 for a in v.is_ok if a.expected_ok != 'nada')
    bad = sum(1 for a, _ in v.wrong if a.expected_ok != 'nada')
    printed = sum(len(x.readings) for x in out.printed_items)
    return {'unit': uid, 'dose': f, 'words': len(base.split()), 'k': ok + bad, 'd': ok,
            'nothing_ok': sum(1 for a in v.is_ok if a.expected_ok == 'nada'),
            'nothing_bad': sum(1 for a, _ in v.wrong if a.expected_ok == 'nada'),
            'surplus': len(v.surplus), 'printed': printed}


def fit(points):
    n = len(points)
    mk = sum(p['k'] for p in points) / n
    md = sum(p['d'] for p in points) / n
    sxx = sum((p['k'] - mk) ** 2 for p in points)
    r = sum((p['k'] - mk) * (p['d'] - md) for p in points) / sxx if sxx else 0.0
    return r, md - r * mk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--units', type=int, default=20)
    ap.add_argument('--max-words', type=int, default=3000)
    ap.add_argument('--workers', type=int, default=2)
    a = ap.parse_args()
    import glob
    from foureditions.research.precision import measure_coverage_bound as cb
    folder = max(glob.glob(os.path.join(cb.CACHE, '*/')), key=os.path.getmtime)
    sizes = cb.frame(folder)
    sample, seen = [], set()
    for u in cb.pps(sizes, 60, cb.SEED):
        if u not in seen and sizes[u] <= a.max_words:
            seen.add(u)
            sample.append(u)
    sample = sample[:a.units]
    jobs = [(u, f) for u in sample for f in DOSES]
    with mp.get_context('fork').Pool(a.workers) as pool:
        rows = []
        for r in pool.imap_unordered(run, jobs):
            if r:
                rows.append(r)
                print(r.get('unit'), r.get('dose'), r.get('d'), '/', r.get('k'),
                      file=sys.stderr, flush=True)
    pts = [r for r in rows if 'k' in r]
    r, b = fit(pts)
    rnd = random.Random(SEED)
    units = sorted({p['unit'] for p in pts})
    bs = []
    for _ in range(5000):
        pick = [rnd.choice(units) for _ in units]
        sub = [p for u in pick for p in pts if p['unit'] == u]
        bs.append(fit(sub)[0])
    bs.sort()
    per_dose = {}
    for f in DOSES:
        q = [p for p in pts if p['dose'] == f]
        K, D = sum(p['k'] for p in q), sum(p['d'] for p in q)
        S, P = sum(p['surplus'] for p in q), sum(p['printed'] for p in q)
        per_dose[str(f)] = {'k': K, 'd': D, 'recall': D / K if K else None,
                            'surplus': S, 'printed': P,
                            'surplus_share': S / P if P else None}
    res = {'units': units, 'doses': DOSES, 'seed': SEED,
           'slope': r, 'intercept': b, 'slope_95': [bs[124], bs[4874]],
           'per_dose': per_dose, 'rows': rows}
    json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ('slope', 'intercept', 'slope_95', 'per_dose')},
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
