"""Work bench of docs/planes/PLAN-defectos-fase4.md (phase 0).

A fixed set of control units is collated and what the collation gives is
kept (variants and the report's counters); after a change to the collation,
the same run is compared with the baseline and every entry that leaves,
enters or changes is listed — the «no change» guarantee is that nothing
moves outside what the change declares to touch.

    python -m foureditions.research.precision.fix_bench snapshot OUT.pkl
    python -m foureditions.research.precision.fix_bench diff BASE.pkl NEW.pkl
"""
import os
import pickle
import sys
import time
from multiprocessing import Pool

os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')

CONTROL = ['MN 10', 'DN 1', 'Vin I.2', 'Ja 547', 'Dhs I.2', 'Nidd I 3', 'SN 56.11', 'DN 2',
           'Ps 1.1', 'Kv I.1', 'Paṭṭh IV.1', 'Snp 1.1', 'Thag 1.1', 'Mil 3.1.1', 'MN 116',
           'Yam I.3', 'Yam I.5', 'Vin VIII.27', 'Vin I.33', 'Kv I.60', 'Kv I.116', 'Kv I.123',
           'Nidd I 5', 'Paṭṭh VI.18', 'Vibh I.16', 'MN 70', 'DN 21', 'SN 1.78', 'AN 4.67']


def entry(v):
    return (v.position, str(v.base), tuple(sorted((k, str(x)) for k, x in v.readings.items())),
            v.abbreviate, v.mark, v.complete)


def one(uid):
    from foureditions.alignment import collate
    units = collate._units()
    t0 = time.time()
    report, sheets = {}, {}
    try:
        i = collate.locate(units, uid)
        txt = collate.texts(units, i, report, sheets=sheets)
        vs = [entry(v) for v in collate.variantes(txt, report, sheets)]
    except Exception as e:  # kept: an error is also a result to compare
        vs = ('error', repr(e))
    counters = {k: v for k, v in report.items() if isinstance(v, (int, float, str))}
    return uid, vs, counters, time.time() - t0


def snapshot(path, units=None, processes=6):
    with Pool(processes, maxtasksperchild=4) as pool:
        out = {}
        for uid, vs, counters, dt in pool.imap_unordered(one, units or CONTROL):
            out[uid] = (vs, counters)
            print(uid, len(vs), f'{dt:.1f}s', flush=True)
    with open(path, 'wb') as fh:
        pickle.dump(out, fh)


def diff(base_path, new_path, show=12):
    with open(base_path, 'rb') as fh:
        base = pickle.load(fh)
    with open(new_path, 'rb') as fh:
        new = pickle.load(fh)
    total = 0
    for uid in base:
        if uid not in new:
            continue
        (b, bc), (n, nc) = base[uid], new[uid]
        gone = [e for e in b if e not in set(n)]
        came = [e for e in n if e not in set(b)]
        counters = {k: (bc.get(k), nc.get(k)) for k in sorted(set(bc) | set(nc))
                    if bc.get(k) != nc.get(k)}
        if not gone and not came and not counters:
            continue
        total += len(gone) + len(came)
        print(f'== {uid}: -{len(gone)} +{len(came)} {counters}')
        for sign, es in (('-', gone), ('+', came)):
            for e in es[:show]:
                print(f'  {sign}', e)
    print('entries moved:', total)
    return total


if __name__ == '__main__':
    if sys.argv[1] == 'snapshot':
        snapshot(sys.argv[2], sys.argv[3:] or None)
    else:
        diff(sys.argv[2], sys.argv[3])
