"""What the collation says is missing, on a fixed list of units, before and after a change of the
engine (docs/PLAN-omisiones.md, phase 0; 2026-12-22).

Per claim of the collation (`collate.variantes`, before scoring): unit, edition, position, lemma,
reading or silence (`om.`, `abbr.`) and what the per-word map says there (`Variant.quiet`). Per
edition: omissions, abbreviations, silences the map contradicts, and units whose end the edition's
text does not reach by `END_WORDS` words or more. And on fabricated witnesses
(`verification.ground_truth`): the recorded omissions the apparatus finds, and the omissions it
makes up.

    python -m foureditions.research.precision.measure_omissions --out before [--procesos 3]
    python -m foureditions.research.precision.measure_omissions --compare before after

The units are those of `research/precision/omissions_units.txt`: the 12 where the rule of the long
readings acted in the audit of 2026-12-22, and others drawn at random by book. No unit where Eᵉ is
out of scope (docs/rules.md, §3). Writes `research/precision/omissions_<name>.tsv` and
`omissions_<name>_summary.json`. Collates in memory; the published XML is not touched. **Named
`measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import multiprocessing
import os
import time

from foureditions.research.precision.measure_gate_divisions import _collate, _table
from foureditions.research.precision.measure_pts_start import OUT_DIR

COLUMNS = ['unit', 'edition', 'position', 'lemma', 'reading', 'silence', 'map']
END_WORDS = 5
FABRICATED = [(u, s) for u in ('DN 9', 'DN 11', 'MN 10', 'MN 27', 'MN 118', 'SN 56.11', 'SN 12.2',
                               'SN 22.59', 'AN 3.65', 'AN 10.60') for s in (1, 2)]


def _path(name: str) -> str:
    return os.path.join(OUT_DIR, f'omissions_{name}')


def units() -> list:
    with open(_path('units.txt'), encoding='utf-8') as fh:
        return [x.strip() for x in fh if x.strip() and not x.startswith('#')]


def real(uid: str) -> tuple:
    co, rows, count = _collate(), [], collections.Counter()
    U = co._units()
    i, report, sheets, agree, quiet, collated = co.locate(U, uid), {}, {}, {}, {}, []
    try:
        txt = co.texts(U, i, report, sheets=sheets)
        vs = co._with_concord(co.variantes(txt, report, sheets, agree=agree, quiet=quiet,
                                           collated=collated), agree, quiet, collated, report)
        if U[i].get('book') == 'Ja' and co.JA_GATE in report:
            vs = co._without_pts_in_prose(U, i, txt, vs, report)
    except Exception as e:
        return uid, [], {}, f'{uid}: {type(e).__name__}: {e}'
    for v in vs:
        for t, reading in v.readings.items():
            silence, told = '' if reading else v.silent(t), (v.quiet or {}).get(t) or ''
            rows.append(dict(zip(COLUMNS, (uid, t, v.position, v.base, reading, silence, told))))
            if silence:
                count[f'{t}|{silence}'] += 1
                count[f'{t}|contradicted'] += told != silence
    n = len(co._for_collation(txt[co.BASE]).split())
    for t in dict.fromkeys(collated):
        end = 0
        while end < n and (quiet.get(n - end) or {}).get(t) == co.BEYOND:
            end += 1
        count[f'{t}|end not reached'] += end >= END_WORDS
    return uid, rows, count, None


def fabricated(job: tuple) -> tuple:
    from foureditions.verification import calibration, ground_truth as gt
    co, (uid, seed) = _collate(), job
    U = co._units()
    k = co.locate(U, uid)
    base = co._for_collation(co.texts(U, k, {}).get(co.BASE) or '')
    book = gt.fabricate(uid, base, seed=seed, vecinos=gt._neighboring(U, k), norm=calibration.NORM)
    out = gt.passes(book)
    verdict = gt.judge(book, out)

    def omission(a):
        return a.expected_ok == 'entrada' and not a.lectura
    # what the collation itself says, before the pruning: which true omissions it has
    count = collections.Counter({
        'true omissions': sum(map(omission, book.alterations)),
        'found': sum(map(omission, verdict.is_ok)),
        'made up': sum(1 for *_, reading in verdict.surplus if not reading)})
    missed = [f'{uid}|{seed}|{a.witness}|{a.desde}-{a.hasta}|{why}'
              for a, why in verdict.wrong if omission(a)]
    return count, missed


def run(name: str, processes: int, switches: list = ()) -> dict:
    co = _collate()
    for x in switches:
        key, value = x.split('=')
        assert hasattr(co, key), key
        setattr(co, key, value == 'True')           # before the fork: every process has it
    t0, uids = time.time(), units()
    rows, errors, total, made, missed = [], [], collections.Counter(), collections.Counter(), []
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        later = pool.map_async(fabricated, FABRICATED, chunksize=1)
        for _, got, count, error in pool.imap(real, uids, chunksize=1):
            rows += got
            total.update(count)
            errors += [error] if error else []
        for count, lost in later.get():
            made.update(count)
            missed += lost
    kinds = ('om.', 'abbr.', 'contradicted', 'end not reached')
    summary = {
        'units': len(uids), 'errors': errors,
        'editions': {t: {k: total[f'{t}|{k}'] for k in kinds} for t in ('Se', 'Ke', 'Ee', 'Ce', 'Ms')},
        'all': {k: sum(v for x, v in total.items() if x.endswith(f'|{k}')) for k in kinds},
        'readings with text': sum(1 for r in rows if r['reading']),
        'fabricated': dict(made), 'fabricated omissions not found': sorted(missed)}
    _table(_path(f'{name}.tsv'), COLUMNS, rows)
    with open(_path(f'{name}_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != 'fabricated omissions not found'},
                     ensure_ascii=False, indent=1))
    print(f'{time.time() - t0:.0f} s')
    return summary


def compare(before: str, after: str, show: int = 40) -> None:
    def read(name):
        with open(_path(f'{name}.tsv'), encoding='utf-8', newline='') as fh:
            return {tuple(r[c] for c in COLUMNS[:6]) for r in csv.DictReader(fh, delimiter='\t')}
    a, b = read(before), read(after)
    for sign, rows in (('-', a - b), ('+', b - a)):
        said = collections.Counter(r[5] or 'reading' for r in rows)
        print(sign, dict(said))
        for r in sorted((r for r in rows if not r[5]), key=lambda r: (r[0], int(r[2])))[:show]:
            print('  ', sign, *r[:5], sep=' | ')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--out')
    ap.add_argument('--procesos', type=int, default=min(3, os.cpu_count() or 1))
    ap.add_argument('--switch', action='append', default=[], metavar='NAME=True|False',
                    help='a switch of `collate` for this measurement only')
    ap.add_argument('--compare', nargs=2)
    a = ap.parse_args()
    if a.compare:
        compare(*a.compare)
    elif a.out:
        run(a.out, a.procesos, a.switch)
    else:
        ap.error('--out or --compare')
