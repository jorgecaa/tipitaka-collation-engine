"""Do three routes on Cᵉ's page tell a true `in full` from one moved three words?
(docs/PLAN-peyyalas-ce.md, phase 4, points 1 and 2; 2026-12-23).

Collates in memory the units of `research/precision/peyyala_ce_units.txt`, takes every passage that
Cᵉ is said to write in full or in part, and asks `verification/in_full.py` of each as it is and
with the VRI's mark moved three words on and three words back. The bar is the one of `inserts
…pe…`: 2.5 % of the moved ones pass. The routes were set looking at those units; `--list control`
measures them on others (`peyyala_ce_control.txt`). Writes `research/precision/in_full_ce.tsv` (a
row per passage) and `in_full_ce_summary.json`, with `_control` for the second list. Changes no note and no score. **Named `measure_`** to stay
outside the collation fingerprint.

    python -m foureditions.research.precision.measure_in_full [--list control] [--again]

`--again` reads the claims of the last run (`--claims PATH`) instead of collating.
"""
from __future__ import annotations

import argparse
import collections
import json
import multiprocessing
import os
import time

from foureditions.research.precision.measure_gate_divisions import _collate, _table
from foureditions.research.precision.measure_peyyala_ce import units
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.verification import in_full, verify as ve

SITE = 'Ce'
MOVES = (0, 3, -3)
COLUMNS = ['unit', 'position', 'lemma', 'full', 'words', 'from', 'to', 'start of the passage',
           'as it is', 'moved 3 on', 'moved 3 back']


def _letters(words: list, sentinel: str) -> list:
    """The VRI's words as `in_full` wants them, with `verify`'s letters."""
    return [ve.MARK if w == sentinel else ve.letters(w) for w in words]


def one(uid: str) -> tuple:
    co = _collate()
    U, sheets = co._units(), {}
    try:
        txt = co.texts(U, co.locate(U, uid), {}, sheets=sheets)
        vs = co.variantes(txt, {}, sheets, agree={}, quiet={}, collated=[])
    except Exception as e:
        return [], f'{uid}: {type(e).__name__}: {e}'
    marked = co.text_with_marks(txt[co.BASE], txt[co.BASE])
    at, out = [n for n, w in enumerate(marked) if w != co._SENTINEL], []
    for v in vs:
        if SITE not in co.written_out(v):
            continue
        reading, partial, extent = co.written_out(v)[SITE]
        k, n = at[v.position - 1] + 1, len(v.base.split())
        passage = reading.split()[n:]
        e = k                               # past the mark itself: `after` begins with a word
        while e < len(marked) and marked[e] == co._SENTINEL:
            e += 1
        out.append({'unit': uid, 'position': v.position, 'lemma': v.base,
                    'full': 'partial' if partial else 'true', 'words': len(passage),
                    'from': extent.get('from', ''), 'to': extent.get('to', ''),
                    'start': [ve.letters(w) for w in passage[:in_full.SIDE]],
                    'passage': ' '.join(passage[:8]),
                    'before': _letters(marked[max(0, k - 2 * in_full.SPAN):k], co._SENTINEL),
                    'after': _letters(marked[e:e + 2 * in_full.SPAN], co._SENTINEL)})
    return out, None


def _share(n: int, of: int) -> str:
    return f'{n}/{of} = {100 * n / of:.1f} %' if of else '0/0'


def summary(claims: list, got: list) -> dict:
    """Per class and length: how many pass, as they are and moved."""
    groups = collections.OrderedDict()
    for c, r in zip(claims, got):
        size = '1-3 words' if c['words'] <= 3 else '4-20 words' if c['words'] <= 20 else 'over 20 words'
        for key in ('all', f'full={c["full"]}', size):
            groups.setdefault(key, []).append(r)
    out = {}
    for key, rs in groups.items():
        out[key] = {}
        for m in MOVES:
            here = [r[m] for r in rs if r[m] is not None]
            out[key][f'moved {m}' if m else 'as it is'] = {
                'two of three': _share(sum(sum(r.values()) >= 2 for r in here), len(here)),
                'all three': _share(sum(all(r.values()) for r in here), len(here)),
                **{k: _share(sum(r[k] for r in here), len(here)) for k in in_full.ROUTES}}
        moved = [r[m] for r in rs for m in MOVES if m and r[m] is not None]
        out[key]['control, two of three'] = _share(sum(sum(r.values()) >= 2 for r in moved), len(moved))
        out[key]['control, all three'] = _share(sum(all(r.values()) for r in moved), len(moved))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--procesos', type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument('--list', default='units', choices=('units', 'control'),
                    help='`control`: units drawn before being looked at, not in the other lists')
    ap.add_argument('--claims', help='where the claims are kept for `--again`')
    ap.add_argument('--again', action='store_true')
    a = ap.parse_args()
    t0, errors, tail = time.time(), [], '_control' if a.list == 'control' else ''
    if a.again:
        with open(a.claims, encoding='utf-8') as fh:
            claims = json.load(fh)
    else:
        co, jobs = _collate(), [u for u, _ in units(a.list)]
        order = {u['id']: i for i, u in enumerate(co._units())}
        longest = sorted(jobs, key=lambda u: -len(co.complete_vri_text(co._units(), order[u]) or ''))
        with multiprocessing.get_context('fork').Pool(a.procesos) as pool:
            done = dict(zip(longest, pool.imap(one, longest, chunksize=1)))
        claims = [c for u in jobs for c in done[u][0]]
        errors = [done[u][1] for u in jobs if done[u][1]]
        if a.claims:
            with open(a.claims, 'w', encoding='utf-8') as fh:
                json.dump(claims, fh, ensure_ascii=False)
    got = []
    for c in claims:
        tried = {m: in_full.moved(c, m) if m else c for m in MOVES}
        got.append({m: in_full.routes(x) if x else None for m, x in tried.items()})
    said = lambda r: '' if r is None else ' '.join(k for k in in_full.ROUTES if r[k]) or 'none'  # noqa: E731
    _table(os.path.join(OUT_DIR, f'in_full_ce{tail}.tsv'), COLUMNS, [
        dict(zip(COLUMNS, (c['unit'], c['position'], c['lemma'], c['full'], c['words'], c['from'],
                           c['to'], c['passage'], *(said(r[m]) for m in MOVES))))
        for c, r in zip(claims, got)])
    out = {'errors': errors, 'passages': len(claims), 'bar': '2.5 %', **summary(claims, got)}
    with open(os.path.join(OUT_DIR, f'in_full_ce{tail}_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
