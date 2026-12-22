"""The exit for windows with fewer than two anchors, measured before and after
`collate.TRIM_UNANCHORED` (docs/PLAN-localizacion.md, phase 2; 2026-12-22).

`collate.trim_window` leaves whole the Eᵉ and Cᵉ windows with fewer than two unique words in
common with the base. With the switch on, `_unanchored` cuts them where it finds the unit's edges
and the neighbours beside them. Of every unit with such a window:

- per edition, the words of the base, of the window and of what is kept, both ways, and whether
  the kept text is still far longer than the base (`_overlong`);
- the claims of ALL the editions, composed as the regeneration composes them
  (`collated.aparato`), that leave (`-`) or come (`+`).

    python -m foureditions.research.precision.measure_unanchored [--procesos 3] [--unidades …]

First every window is prepared, without aligning (about four minutes, three processes); then the
units the switch cuts are collated both ways. Writes `research/precision/unanchored.tsv`,
`unanchored_claims.tsv` and `unanchored_summary.json`; with `--unidades`, `-subset` in the names.
Collates in memory; nothing is written to the published XML. **Named `measure_`** to stay outside
the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import json
import multiprocessing
import os
import time

from foureditions.research.precision.measure_gate_divisions import (
    WAYS, _claim_order, _collate, _table, composed, switched, table_sha256)
from foureditions.research.precision.measure_pts_start import CLAIM_COLUMNS, output

SWITCH = 'TRIM_UNANCHORED'
COLUMNS = ['unit', 'edition', 'base', 'window', 'cut before', 'cut after', 'kept',
           'overlong off', 'overlong on']


class _Prepared(Exception):
    """The windows are ready; the alignment is not needed."""


def windows(i: int) -> list:
    """A row per edition whose window in unit `i` has fewer than two anchors."""
    co = _collate()
    units, rows = co._units(), []
    uid = units[i]['id']
    real_trim, real_exit = co._unanchored, co.abbreviate_after

    def spy(base_txt, t, report, siglum, uid_=None):
        base, test = base_txt.split(), t.split()
        got = real_trim(base_txt, t, report, siglum, uid_)
        if len(co.anchors(base, test)) < 2:
            a, z = (report.get('ventanas sin anclas recortadas') or {}).get(siglum, (0, 0))
            limit = co.OVERLONG_TIMES * len(base) + 2 * co.ANCHOR_MARGIN
            rows.append(dict(zip(COLUMNS, (uid, siglum, len(base), len(test), a, z,
                                           len(got.split()), int(len(test) > limit),
                                           int(len(got.split()) > limit)))))
        return got

    def stop(*_):
        raise _Prepared
    co._unanchored, co.abbreviate_after = spy, stop
    try:
        with switched(co, SWITCH, True):
            report, sheets = {}, {}
            co.variantes(co.texts(units, i, report, sheets=sheets), report, sheets=sheets)
    except _Prepared:
        pass
    finally:
        co._unanchored, co.abbreviate_after = real_trim, real_exit
    return rows


def claims(uid: str) -> tuple:
    co = _collate()
    off, on = (composed(co, uid, SWITCH, way == 'on', set()) for way in WAYS)
    if not (isinstance(off, set) and isinstance(on, set)):
        return uid, None, f'{off if isinstance(off, str) else on}'
    return uid, [dict(zip(CLAIM_COLUMNS, (uid, sign, *c)))
                 for sign, cs in (('-', off - on), ('+', on - off))
                 for c in sorted(cs, key=_claim_order)], None


def run(processes: int = None, only: list = None) -> dict:
    t0, co = time.time(), _collate()
    units = co._units()
    todo = [co.locate(units, u) for u in only] if only else \
        [i for i, u in enumerate(units) if not co.in_quarantine(u)]
    with multiprocessing.get_context('fork').Pool(processes or min(3, os.cpu_count() or 1)) as pool:
        rows = [r for rs in pool.imap(windows, todo, chunksize=8) for r in rs]
        cut = list(dict.fromkeys(r['unit'] for r in rows if r['cut before'] or r['cut after']))
        print(f'{len(todo)} units read, {len(rows)} windows with few anchors, {len(cut)} units cut; '
              f'{time.time() - t0:.0f} s', flush=True)
        said, errors = [], []
        for uid, got, error in pool.imap(claims, cut, chunksize=2):
            errors += [f'{uid}: {error}'] if error else []
            said += got or []
    S = {'date': time.strftime('%Y-%m-%d %H:%M'), 'table sha256': table_sha256(),
         'units read': len(todo), 'units cut': len(cut), 'errors': errors,
         'editions': {e: {
             'few anchors': len(rs), 'cut': sum(1 for r in rs if r['cut before'] or r['cut after']),
             'words out': sum(r['cut before'] + r['cut after'] for r in rs),
             'overlong off': sum(r['overlong off'] for r in rs),
             'overlong on': sum(r['overlong on'] for r in rs)}
             for e in ('Ee', 'Ce') for rs in [[r for r in rows if r['edition'] == e]]},
         'units with claims that change': len({c['unit'] for c in said}),
         'claims': {w: dict(collections.Counter(c['witness'].split('-')[0] for c in said
                                                if c['change'] == w)) for w in '-+'},
         'seconds': round(time.time() - t0)}
    _table(output('unanchored.tsv', only), COLUMNS, rows)
    _table(output('unanchored_claims.tsv', only), CLAIM_COLUMNS, said)
    with open(output('unanchored_summary.json', only), 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1)
    print(json.dumps(S, ensure_ascii=False, indent=1))
    return S


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--procesos', type=int)
    ap.add_argument('--unidades', nargs='+')
    a = ap.parse_args()
    run(a.procesos, a.unidades)
