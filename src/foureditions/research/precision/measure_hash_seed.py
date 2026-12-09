"""The collation measured under Python's hash seed, before `collate.FORMS_S_MOST_FREQUENT`
goes on (2026-12-09).

`collate._join_divisions` replaces a witness's joined words by the base word of the same
canonical form (`forms_s`). The index was built from a **set** of the base's words, and where
the base prints two spellings of one form —DN 27: `tesaṃyeva` and `tesaññeva`; 21 units:
`tamhā` and `taṇhā`— the word the iteration met last won. A set is walked in an order that
changes with `PYTHONHASHSEED`, and every process has its own: the workers of a `regenerate`
inherit one per run. Eᵉ `tesaṃ ñeva` came out as either spelling, and DN 27 as 516 or 519
entries.

Every unit is read and its base searched for a canonical form with two spellings; those are
collated, and what each witness claimed is hashed. Run it once per seed, and once more with
`--fijo`:

    PYTHONHASHSEED=0 python -m foureditions.research.precision.measure_hash_seed --salida a.json
    PYTHONHASHSEED=1 python -m foureditions.research.precision.measure_hash_seed --salida b.json
    PYTHONHASHSEED=1 python -m foureditions.research.precision.measure_hash_seed --salida c.json --fijo
    python -m foureditions.research.precision.measure_hash_seed --comparar a.json b.json
    python -m foureditions.research.precision.measure_hash_seed --comparar b.json c.json

`--comparar` prints the units whose claims differ. Two runs under different seeds should
differ nowhere; with the fixed index they should equal the run of their own seed in every unit
but those where the representative changes. With `--todas` every unit is collated, to find a
dependence on the seed elsewhere. **Named `measure_`** to stay outside the collation
fingerprint; collates in memory and writes only the file asked.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import multiprocessing
import os
import sys
import time

from foureditions.config.runtime import workspace_root

# the compiled aligner and colony, as the regeneration runs them
os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')

SWITCH = 'FORMS_S_MOST_FREQUENT'
FIXED = False                                        # set by `run` in each worker


def _collate():
    from foureditions.alignment import collate as co
    return co


def spellings(base: str, co) -> dict:
    """`{canonical form: {spelling: times}}` for the canonical forms the base prints in two
    spellings or more: where `forms_s` has to choose."""
    cuenta = collections.Counter(base.split())
    g = collections.defaultdict(dict)
    for w in cuenta:
        g[co.canonical_sandhi(w)][w] = cuenta[w]
    return {k: v for k, v in g.items() if len(v) > 1}


def _claims(vs: list) -> str:
    said = sorted((v.position, str(v.base),
                   tuple(sorted((s, str(r)) for s, r in v.readings.items())),
                   tuple(sorted(v.abbreviate)), tuple(sorted(v.mark)),
                   tuple(sorted(v.complete)), tuple(sorted(v.concord))) for v in vs)
    return hashlib.sha256(repr(said).encode()).hexdigest()[:16]


def one(job: tuple) -> dict:
    """A unit: whether its base makes `forms_s` choose, and the hash of what was claimed."""
    uid, todo = job
    co = _collate()
    setattr(co, SWITCH, FIXED)
    t0 = time.time()
    out = {'seed': os.environ.get('PYTHONHASHSEED', ''), 'fixed': bool(getattr(co, SWITCH))}
    try:
        units = co._units()
        i = co.locate(units, uid)
        if i is None or co.in_quarantine(units[i]):
            raise LookupError('not a unit the collation reads')
        txt = co.texts(units, i, {}, sheets={})
        base = co._for_collation(txt[co.BASE])
        out['groups'] = spellings(base, co)
        if out['groups'] or todo:
            report, collated = {}, []
            vs = co.variantes(txt, report, sheets={}, collated=collated)
            out.update(hash=_claims(vs), entries=len(vs), collated=list(collated))
    except Exception as x:                                # kept: an error is also a result
        out['error'] = repr(x)[:300]
    out['seconds'] = round(time.time() - t0, 1)
    return uid, out


def _init(fixed: bool) -> None:
    global FIXED
    FIXED = fixed


def run(to: str, processes: int = None, only: list = None, every: bool = False,
        fixed: bool = False) -> dict:
    """Measure, write the file asked and print the totals."""
    co = _collate()
    units = co._units()
    if only:
        wanted = set()
        for q in only:
            i = co.locate(units, q)
            if i is None:
                raise SystemExit(f'`{q}` is not a unit of the table')
            wanted.add(units[i]['id'])
    jobs = [(u['id'], every) for u in units if not co.in_quarantine(u)
            and (not only or u['id'] in wanted)]
    processes = processes or min(3, os.cpu_count() or 1)
    t0 = time.time()
    with multiprocessing.get_context('fork').Pool(processes, initializer=_init,
                                                 initargs=(fixed,)) as pool:
        found = dict(pool.imap_unordered(one, jobs, chunksize=4))
    S = {'date': time.strftime('%Y-%m-%d %H:%M'), 'seconds': round(time.time() - t0),
         'processes': processes, 'seed': os.environ.get('PYTHONHASHSEED', '(random)'),
         'fixed': fixed, 'every unit collated': every, 'units measured': len(found),
         'units whose base makes the index choose': sum(1 for x in found.values()
                                                        if x.get('groups')),
         'units collated': sum(1 for x in found.values() if 'hash' in x),
         'errors': sorted(u for u, x in found.items() if 'error' in x), 'units': found}
    with open(to, 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"seed {S['seed']} · fixed {fixed} · {S['units measured']} units read · "
          f"{S['units whose base makes the index choose']} make the index choose · "
          f"{S['units collated']} collated · {len(S['errors'])} errors · {S['seconds']} s · {to}")
    return S


def compare(a: str, b: str) -> None:
    """Print the units whose claims differ between two files."""
    A, B = (json.load(open(f, encoding='utf-8')) for f in (a, b))
    ua, ub = A['units'], B['units']
    both = [u for u in ua if 'hash' in ua[u] and 'hash' in ub.get(u, {})]
    differ = [u for u in both if ua[u]['hash'] != ub[u]['hash']]
    print(f"A: seed {A['seed']}, fixed {A['fixed']} · B: seed {B['seed']}, fixed {B['fixed']}")
    print(f"{len(both)} units collated in both · {len(differ)} with other claims")
    for u in sorted(differ, key=lambda u: (ua[u].get('entries', 0) - ub[u].get('entries', 0))):
        x, y = ua[u], ub[u]
        g = '; '.join(' ~ '.join(f'{w} ×{n}' for w, n in sorted(v.items(), key=lambda p: -p[1]))
                      for v in x.get('groups', {}).values())
        print(f"   {u}: entries {x.get('entries')} → {y.get('entries')} · {g}")
    only = [u for u in ua if 'hash' in ua[u] and u not in ub] + \
           [u for u in ub if 'hash' in ub[u] and u not in ua]
    if only:
        print(f"collated in only one of them: {sorted(only)[:20]}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--salida', help='where to write what was measured')
    parser.add_argument('--comparar', nargs=2, metavar=('A', 'B'),
                        help='two files: print the units whose claims differ')
    parser.add_argument('--unidades', nargs='+', help='only these units')
    parser.add_argument('--todas', action='store_true',
                        help='collate every unit, not only those whose base makes the index choose')
    parser.add_argument('--fijo', action='store_true',
                        help=f'with `collate.{SWITCH}` on in memory')
    parser.add_argument('--procesos', type=int, help='worker processes (default: 3 or the cores)')
    a = parser.parse_args(argv)
    if a.comparar:
        compare(*a.comparar)
        return 0
    if not a.salida:
        parser.error('--salida is needed unless --comparar')
    run(a.salida, a.procesos, a.unidades, a.todas, a.fijo)
    return 0


if __name__ == '__main__':
    sys.exit(main())
