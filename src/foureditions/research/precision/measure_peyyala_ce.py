"""What each edition writes out where the VRI abbreviates, and what the collation says of it, on a
fixed list of units, before and after a change of the engine (docs/PLAN-peyyalas-ce.md, phase 0;
2026-12-23).

Three things per unit, collated in memory (`collate.variantes`, before scoring):

- **fragments**: every stretch of an edition's text with no word of the base opposite it, at a mark
  of the base or within `collate.NEAR_MARK` words of one, inside the unit's edges: `said` when the
  collation gives it, as `in full` or as an addition, `not said` when it stays only in the report;
- **claims**: every reading and silence of every edition, to compare two runs word by word;
- **window**: the last BJT page read, the page of the next unit, and whether the cap on the pages
  (`collate.limit`) came first.

    python -m foureditions.research.precision.measure_peyyala_ce --out before [--procesos 4]
    python -m foureditions.research.precision.measure_peyyala_ce --compare before after
    python -m foureditions.research.precision.measure_peyyala_ce --out x --list reserved
    python -m foureditions.research.precision.measure_peyyala_ce --out x --off REPEATED_AFTER_MARK

The units are those of `research/precision/peyyala_ce_units.txt` (the audit's; a `+` marks those
added for the window, counted apart) or, with `--list reserved`, of `peyyala_ce_reserved.txt`,
which is not looked at before phase 6. `declared`: those where Cᵉ declares in brackets (1c). Without Yamaka and Paṭṭhāna. Writes
`research/precision/peyyala_ce_<name>_{fragments,claims}.tsv` and `_summary.json`. The published
XML is not touched. **Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import multiprocessing
import os
import time

from foureditions.research.precision.measure_gate_divisions import _collate, _table
from foureditions.research.precision.measure_pts_start import OUT_DIR

FRAGMENTS = ['unit', 'edition', 'mark', 'distance', 'outcome', 'words', 'text']
CLAIMS = ['unit', 'edition', 'position', 'lemma', 'reading', 'silence', 'full']
EDITIONS = ('Ce', 'Se', 'Ke', 'Ee', 'Ms')
LONG = 8                    # words from which a fragment is a passage
SHOWN = 12                  # words of a fragment kept in the table
REPORT = 'texto de más por edición'     # the engine's own count (`collate._additions`)
_SEEN = []


def _path(name: str) -> str:
    return os.path.join(OUT_DIR, f'peyyala_ce_{name}')


def units(which: str = 'units') -> list:
    """[(unit, added for the window?)]"""
    with open(_path(f'{which}.txt'), encoding='utf-8') as fh:
        lines = [x.strip() for x in fh if x.strip() and not x.startswith('#')]
    return [(x.lstrip('+').strip(), x.startswith('+')) for x in lines]


def _baseless(co, rows, jb, j, shift, first, last) -> list:
    """[(base words before it, its words)]: the edition's text without base, inside the edges."""
    start, end = co._edge_anchors(rows, jb, j)
    out, position, i = [], shift, 0
    while i < len(rows):
        if rows[i][jb]:
            position += len(rows[i][jb].split())
        else:
            a = i
            while i + 1 < len(rows) and not rows[i + 1][jb]:
                i += 1
            words = [w for x in range(a, i + 1) for w in str(rows[x][j]).split()]
            if words and start is not None and not (first and a < start) and not (last and i > end):
                out.append((position, words))
        i += 1
    return out


def _watch(co):
    """Reads the rows before and after `collate._additions`, which decides as always."""
    engine = co._additions
    if getattr(engine, 'watched', False):
        return

    def additions(rows, jb, witnesses, shift, first, last, marks, report, *a, **k):
        look = [(j, t) for j, t in enumerate(witnesses) if j != jb]
        before = {t: _baseless(co, rows, jb, j, shift, first, last) for j, t in look}
        result = engine(rows, jb, witnesses, shift, first, last, marks, report, *a, **k)
        for j, t in look:
            left = {p for p, _ in _baseless(co, rows, jb, j, shift, first, last)}
            for p, words in before[t]:
                near = min(marks, key=lambda m: (abs(p - m), m), default=None)
                if near is not None and abs(p - near) <= co.NEAR_MARK:
                    _SEEN.append((t, near, abs(p - near), 'not said' if p in left else 'said',
                                  len(words), ' '.join(words[:SHOWN])))
        return result
    additions.watched = True
    co._additions = additions


def _window(co, U, i, sheets: dict) -> dict:
    """The last page really read, against the page where the next unit of the same file begins."""
    page, row = co._bjt_page(U[i]), co._bjt_next_row(U, i)
    if not page or not sheets.get('bjt'):
        return {}
    file, last = sheets['bjt'][-1][0].split(':')
    following = co._bjt_page(row) if row else None
    beside = bool(following) and following[0] == page[0] == file and following[1] >= page[1]
    return {'read to': f'{file}:{last}', 'next unit': following[1] if beside else None,
            'cap first': beside and int(last) < following[1]}


def one(job: tuple) -> dict:
    uid, added = job
    co = _collate()
    _watch(co)
    _SEEN.clear()
    U = co._units()
    i, report, sheets, agree, quiet, collated = co.locate(U, uid), {}, {}, {}, {}, []
    try:
        txt = co.texts(U, i, report, sheets=sheets)
        vs = co.variantes(txt, report, sheets, agree=agree, quiet=quiet, collated=collated)
    except Exception as e:
        return {'unit': uid, 'added': added, 'error': f'{uid}: {type(e).__name__}: {e}'}
    claims = [dict(zip(CLAIMS, (uid, t, v.position, v.base, reading,
                                '' if reading else v.silent(t),
                                'partial' if t in v.partial else 'full' if t in v.complete else '')))
              for v in vs for t, reading in v.readings.items()]
    # the passages told apart from their marked word (`collate.HEAD_WORD_APART`)
    claims += [dict(zip(CLAIMS, (uid, t, v.position, v.base, x['reading'], '',
                                 'partial' if x['partial'] else 'full')))
               for v in vs for t, x in (v.unfolded or {}).items()]
    return {'unit': uid, 'added': added, 'error': None, 'collated': collated,
            'marks': len(co.base_marks(txt[co.BASE])), 'claims': claims,
            'fragments': [dict(zip(FRAGMENTS, (uid, *f))) for f in _SEEN],
            'report': report.get(REPORT) or {},
            'window': _window(co, U, i, sheets)}


def _editions(done: list) -> dict:
    out = {}
    for t in EDITIONS:
        here = [r for r in done if t in r['collated']]
        fr = [f for r in here for f in r['fragments'] if f['edition'] == t]
        unsaid = [f for f in fr if f['outcome'] == 'not said']
        engine = collections.Counter()
        for r in here:
            for key, n in r['report'].items():
                if key.startswith(t + '|'):
                    engine[key.split('|', 1)[1]] += n
        out[t] = {
            'units': len(here), 'marks of the base': sum(r['marks'] for r in here),
            'marks with more text': len({(f['unit'], f['mark']) for f in fr}),
            'said': sum(f['outcome'] == 'said' for f in fr),
            'not said': len(unsaid), 'not said, words': sum(f['words'] for f in unsaid),
            f'not said, {LONG} words or more': sum(f['words'] >= LONG for f in unsaid),
            'claims in full': sum(c['full'] == 'full' for r in here for c in r['claims']
                                  if c['edition'] == t),
            'claims in part': sum(c['full'] == 'partial' for r in here for c in r['claims']
                                  if c['edition'] == t),
            'engine': dict(sorted(engine.items()))}
    return out


def _sha(path: str) -> str:
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:16]


def run(name: str, processes: int, which: str) -> dict:
    t0, jobs = time.time(), units(which)
    co = _collate()
    order = {u['id']: i for i, u in enumerate(co._units())}      # read once, before the fork
    # the longest first: none is left alone at the end
    long_first = sorted(jobs, key=lambda x: -len(co.complete_vri_text(co._units(), order[x[0]]) or ''))
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        got = {r['unit']: r for r in pool.imap_unordered(one, long_first, chunksize=1)}
    rows = [got[u] for u, _ in jobs]                # the list's order, whatever finished first
    done = [r for r in rows if not r['error']]
    _table(_path(f'{name}_fragments.tsv'), FRAGMENTS, [f for r in done for f in r['fragments']])
    _table(_path(f'{name}_claims.tsv'), CLAIMS, [c for r in done for c in r['claims']])
    summary = {
        'list': which, 'errors': [r['error'] for r in rows if r['error']],
        'units': _editions([r for r in done if not r['added']]),
        'added for the window': [r['unit'] for r in done if r['added']],
        'window cut before the next unit': {r['unit']: r['window'] for r in done
                                            if r['window'].get('cap first')},
        'fragments sha256': _sha(_path(f'{name}_fragments.tsv')),
        'claims sha256': _sha(_path(f'{name}_claims.tsv'))}
    with open(_path(f'{name}_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f'{len(done)} units, {time.time() - t0:.0f} s')
    return summary


def compare(before: str, after: str, show: int = 40) -> None:
    for kind, columns in (('claims', CLAIMS), ('fragments', FRAGMENTS)):
        def read(name):
            with open(_path(f'{name}_{kind}.tsv'), encoding='utf-8', newline='') as fh:
                return collections.Counter(tuple(r[c] for c in columns)
                                           for r in csv.DictReader(fh, delimiter='\t'))
        a, b = read(before), read(after)
        for sign, rows in (('-', a - b), ('+', b - a)):
            print(kind, sign, sum(rows.values()), dict(collections.Counter(r[1] for r in rows)))
            for r in sorted(rows)[:show]:
                print('  ', sign, *r, sep=' | ')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--out')
    ap.add_argument('--list', default='units', choices=('units', 'reserved', 'declared'))
    ap.add_argument('--procesos', type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument('--compare', nargs=2)
    ap.add_argument('--off', action='append', default=[], help='a switch of `collate` to turn off')
    a = ap.parse_args()
    for switch in a.off:
        assert getattr(_collate(), switch) is True, switch
        setattr(_collate(), switch, False)
    if a.compare:
        compare(*a.compare)
    elif a.out:
        run(a.out, a.procesos, a.list)
    else:
        ap.error('--out or --compare')
