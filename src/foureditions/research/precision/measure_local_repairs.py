"""What each local repair does to the claims of the collation, measured on its own
(`local_repairs.py`). For each unit the claims —(position of the lemma's last word, lemma,
witness, reading)— without repair, with the fusion repair and with the exemption repair:
what each one adds and removes, and whether what it removes is still said elsewhere.

    python3 -m foureditions.research.precision.measure_local_repairs "Ja 271" "Dhs I.11" …
    python3 -m foureditions/research/precision.measure_local_repairs --json out.json --workers 3 units.json
"""
import argparse
import json
import multiprocessing
import random
import os
import re
import sys

REPAIRS = ('fusión', 'exención', 'A', 'todas')
LETTERS = re.compile(r'[^a-zāīūṅñṭḍṇḷṃṁ]+')


def words(text):
    return [w for w in LETTERS.sub(' ', str(text or '').lower().replace('ṁ', 'ṃ')).split() if w]


def claims_of(entries):
    """`{(last word of the lemma, lemma, witness): reading}` of the entries of a collation."""
    return {(v.position, v.base, s): r for v in entries for s, r in (v.readings or {}).items()}


def collate(uid, repair=None):
    """`(claims, report)` of `uid`'s collation, with the repair asked for."""
    os.environ.setdefault('FOUREDITIONS_SALIDAS', '/tmp/verif-cobertura/repro')
    from foureditions.alignment import collate as co
    from foureditions.research.precision import local_repairs as lr
    from foureditions.research.precision import correspondences as cc
    U = co._units()
    report, sheets = {}, {}
    txt = co.texts(U, co.locate(U, uid), report, sheets=sheets)
    if repair == 'fusión':
        with lr.fusion_repair():
            entries = co.variantes(txt, report, sheets, collated=[])
    elif repair == 'exención':
        with lr.exemption_repair():
            entries = co.variantes(txt, report, sheets, collated=[])
    elif repair == 'A':
        with cc.correspondences_first():
            entries = co.variantes(txt, report, sheets, collated=[])
    elif repair == 'todas':
        with cc.correspondences_first(), lr.fusion_repair(), lr.exemption_repair():
            entries = co.variantes(txt, report, sheets, collated=[])
    else:
        entries = co.variantes(txt, report, sheets, collated=[])
    return claims_of(entries), report


def said_elsewhere(claim, reading, claims):
    """Is a reading that left still said, word by word, by the same witness over the lemmas
    that touch the one it left? (A reading of two words may now be two readings of one.)"""
    position, lemma, witness = claim
    first = position - len(lemma.split()) + 1
    mine = words(reading)
    if not mine:
        return True
    theirs = [w for (p, l, s), r in claims.items() if s == witness and r
              and p - len(l.split()) + 1 <= position + 1 and p >= first - 1 for w in words(r)]
    it = iter(theirs)
    return all(any(x == m for x in it) for m in mine)


def measure(uid):
    out = {'unidad': uid}
    try:
        base, _ = collate(uid)
        for repair in REPAIRS:
            claims, report = collate(uid, repair)
            added = {k: v for k, v in claims.items() if base.get(k) != v}
            removed = {k: v for k, v in base.items() if claims.get(k) != v}
            kept = [k for k, v in removed.items() if said_elsewhere(k, v, claims)]
            out[repair] = {
                'afirmaciones': len(base), 'añadidas': len(added), 'quitadas': len(removed),
                'quitadas y dichas de otra forma': len(kept),
                'quitadas sin que se digan': [{'posición': k[0], 'lema': k[1], 'testigo': k[2], 'lectura': v}
                                              for k, v in removed.items() if k not in kept][:40],
                'añadidas (muestra)': [{'posición': k[0], 'lema': k[1], 'testigo': k[2], 'lectura': v}
                                       for k, v in list(added.items())[:40]],
                'contadores': {k: v for k, v in report.items() if k.startswith('coherencia: fusión con')
                               or k.startswith('coherencia: fusión de') or k.startswith('exención')
                               or k.startswith('división del lema') or k.startswith('correspondencias')}}
    except Exception as e:                                  # a unit that could not be collated
        out['error'] = f'{type(e).__name__}: {e}'[:300]
    return out


def _run(uid):
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return measure(uid)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('units', nargs='*')
    ap.add_argument('--json')
    ap.add_argument('--workers', type=int, default=1)
    a = ap.parse_args(argv)
    units = a.units or json.load(open(sys.stdin.fileno())) if a.units or not sys.stdin.isatty() else a.units
    if a.workers > 1:
        with multiprocessing.Pool(a.workers) as pool:
            results = pool.map(_run, units, chunksize=1)
    else:
        results = [_run(u) for u in units]
    if a.json:
        json.dump(results, open(a.json, 'w'), ensure_ascii=False, indent=1)
    errors = [r for r in results if 'error' in r]
    print(f'{len(results)} unidades, {len(errors)} con error' + (f': {[r["unidad"] for r in errors][:8]}' if errors else ''))
    for repair in REPAIRS:
        tot = [0, 0, 0, 0]
        lines = []
        for r in results:
            if 'error' in r:
                continue
            d = r[repair]
            tot[0] += d['añadidas']; tot[1] += d['quitadas']
            tot[2] += d['quitadas y dichas de otra forma']; tot[3] += len(d['quitadas sin que se digan'])
            if d['añadidas'] or d['quitadas']:
                lines.append(f"    {r['unidad']:14s} añade {d['añadidas']:5d} · quita {d['quitadas']:5d} · "
                             f"dichas de otra forma {d['quitadas y dichas de otra forma']:5d} · "
                             f"sin decirse {len(d['quitadas sin que se digan']):4d}")
        print(f'== {repair}: añade {tot[0]} · quita {tot[1]} · dichas de otra forma {tot[2]} · sin decirse {tot[3]}')
        for line in lines[:25]:
            print(line)
    counters = {}
    for r in results:
        for repair in REPAIRS:
            for k, v in r.get(repair, {}).get('contadores', {}).items():
                counters[(repair, k)] = counters.get((repair, k), 0) + (v if isinstance(v, int) else sum(len(x) for x in v.values()))
    for (repair, k), v in sorted(counters.items()):
        print(f'  {v:7d}  {repair} · {k}')
    lost = [(r['unidad'], x) for r in results for repair in REPAIRS for x in r.get(repair, {}).get('quitadas sin que se digan', [])]
    random.seed(5)
    for unidad, x in random.sample(lost, min(30, len(lost))):
        print(f"    sin decirse · {unidad:12s} {x['posición']:6d} [{x['lema'][:34]:34s}] {x['testigo']}: {x['lectura'][:44]}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
