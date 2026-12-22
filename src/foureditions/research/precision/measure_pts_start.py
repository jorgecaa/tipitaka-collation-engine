"""The start page of the Eᵉ window measured before and after `collate.PTS_START_SWITCHES`
(docs/PLAN-localizacion.md, phases 0 and 1; 2026-12-22).

`collate._pts_start` corrects the table's PTS page by the VRI's P marks. Three switches change it:
the mark of the unit's own paragraph instead of the one before (`PTS_START_OWN_MARK`), no marks of
another edition (`PTS_START_FOREIGN_OUT`), and evidence for a move of 2–20 pages
(`PTS_START_EVIDENCE`). They are measured together.

Which units: every row the collation reads with Eᵉ in scope has its start page computed both ways
(seconds); where it is the same, `texts` reads the same pages and nothing else can change. Those
whose start moves are collated both ways. Of each:

- the start page, and the share of the unit's opening on it (`_opening_share`);
- the words of Eᵉ read, and those kept after the trim;
- whether the gate lets Eᵉ in, and what it claims;
- the claims of ALL the editions, composed as the regeneration composes them
  (`collated.aparato`), that leave (`-`) or come (`+`).

    python -m foureditions.research.precision.measure_pts_start [--procesos 3] [--solo-paginas]
        [--unidades "Vin IV.17" …]

Writes `research/precision/pts_start.tsv` (one row per unit), `pts_start_claims.tsv` and
`pts_start_summary.json`; with `--unidades`, `-subset` in the names. Collates in memory; nothing is
written to the published XML. **Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import json
import multiprocessing
import os
import time

from foureditions.config.runtime import workspace_root
# switches on the compiled aligner and colony, as the regeneration runs them
from foureditions.research.precision.measure_gate_divisions import (
    WAYS, _claim_order, _collate, _table, composed, switched, table_sha256)

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
SIGLUM = 'Ee'
SHOWN = ('page', 'opening', 'read', 'kept', 'in (the gate)', 'readings', 'omissions',
         'abbreviations', 'concord')
COLUMNS = ['unit', 'book', 'table page', 'words of the unit',
           *[f'{k} {way}' for k in SHOWN for way in WAYS], 'claims -', 'claims +', 'seconds']
CLAIM_COLUMNS = ['unit', 'change', 'position', 'lemma', 'witness', 'claim']


def output(name: str, only) -> str:
    stem, dot, ext = name.partition('.')
    return os.path.join(OUT_DIR, stem + ('-subset' if only else '') + dot + ext)


@contextlib.contextmanager
def way_of(co, on: bool):
    """The three switches off or on while the block runs."""
    with contextlib.ExitStack() as stack:
        for name in co.PTS_START_SWITCHES:
            stack.enter_context(switched(co, name, on))
        yield


def starts() -> list:
    """`[(unit, book, table page, start off, start on)]` of the rows with an Eᵉ window."""
    co = _collate()
    units, out = co._units(), []
    for i, u in enumerate(units):
        if co.in_quarantine(u) or co.ee_out_of_scope(u['id']) or u.get('book') == 'Ja':
            continue
        pg = co._pts_page(u)
        if not pg:
            continue
        span, got = co._vri_span(units, i), []
        for on in (False, True):
            with way_of(co, on):
                got.append(co._pts_start(u, span, pg, {})[0][1])
        out.append((u['id'], u.get('book'), pg[1], *got))
    return out


def one(job: tuple) -> dict:
    """A unit collated both ways."""
    uid, book, table, *pages = job
    co = _collate()
    units = co._units()
    i = co.locate(units, uid)
    row = {'unit': uid, 'book': book, 'table page': table}
    t0, claims = time.time(), {}
    span, pg = co._vri_span(units, i), co._pts_page(units[i])
    real = co._trailing_titles
    kept = {}

    def spy(base_txt, t, e, uid=None):
        r = real(base_txt, t, e, uid)
        kept[e] = len(r.split())
        return r
    try:
        for way, page in zip(WAYS, pages):
            kept.clear()
            report, sheets, collated = {}, {}, []
            with way_of(co, way == 'on'):
                with switched(co, '_trailing_titles', spy):
                    txt = co.texts(units, i, report, sheets=sheets)
                    vs = co.variantes(txt, report, sheets=sheets, collated=collated)
                claims[way] = composed(co, uid, co.PTS_START_SWITCHES[0], way == 'on', set())
            said = [v for v in vs if SIGLUM in v.readings]
            row['words of the unit'] = len(txt[co.BASE].split())
            for k, v in {
                    'page': page, 'opening': round(co._opening_share(span, pg[0], page, page + 1), 2),
                    'read': len((txt.get('pts') or '').split()), 'kept': kept.get('pts', ''),
                    'in (the gate)': int(SIGLUM in collated),
                    'readings': sum(1 for v in said if v.readings[SIGLUM]),
                    'omissions': sum(1 for v in said if not v.readings[SIGLUM]
                                     and SIGLUM not in v.abbreviate),
                    'abbreviations': sum(1 for v in said if SIGLUM in v.abbreviate),
                    'concord': sum(1 for v in vs if SIGLUM in v.concord)}.items():
                row[f'{k} {way}'] = v
        for way in WAYS:
            if not isinstance(claims[way], set):
                raise RuntimeError(f'not composed ({way}): {claims[way]}')
    except Exception as x:                                # kept: an error is also a result
        row['error'] = repr(x)
        return row
    gone, came = claims['off'] - claims['on'], claims['on'] - claims['off']
    row['_claims'] = [dict(zip(CLAIM_COLUMNS, (uid, sign, *c)))
                      for sign, cs in (('-', gone), ('+', came)) for c in sorted(cs, key=_claim_order)]
    row['claims -'], row['claims +'] = len(gone), len(came)
    row['seconds'] = round(time.time() - t0, 1)
    return row


def run(processes: int = None, only: list = None, pages_only: bool = False) -> dict:
    t0 = time.time()
    read = starts()
    moved = [x for x in read if x[3] != x[4]]
    if only:
        moved = [x for x in read if x[0] in set(only)]
        if len(moved) != len(set(only)):
            raise SystemExit(f'without an Eᵉ window: {set(only) - {x[0] for x in moved}}')
    by_book = collections.Counter(x[1] for x in moved)
    print(f'{len(read)} rows with an Eᵉ window; {len(moved)} to collate: {dict(by_book)}')
    if pages_only:
        for x in moved:
            print('  %s: table %s, %s → %s' % (x[0], *x[2:]))
        return {}
    with multiprocessing.get_context('fork').Pool(processes or min(3, os.cpu_count() or 1)) as pool:
        rows = []
        for r in pool.imap_unordered(one, moved, chunksize=1):
            rows.append(r)
            print(r['unit'], r.get('error') or f"-{r['claims -']} +{r['claims +']} "
                  f"{r['seconds']} s", flush=True)
    order = {x[0]: k for k, x in enumerate(read)}
    rows.sort(key=lambda r: order[r['unit']])
    good = [r for r in rows if 'error' not in r]
    S = {
        'date': time.strftime('%Y-%m-%d %H:%M'), 'table sha256': table_sha256(),
        'rows with an Ee window': len(read), 'units measured': len(rows), 'by book': dict(by_book),
        'errors': [f"{r['unit']}: {r['error']}" for r in rows if 'error' in r],
        'leaves at the gate': [r['unit'] for r in good
                               if r['in (the gate) off'] and not r['in (the gate) on']],
        'enters at the gate': [r['unit'] for r in good
                               if r['in (the gate) on'] and not r['in (the gate) off']],
        'less of the opening on the start page': [
            [r['unit'], r['opening off'], r['opening on']] for r in good
            if r['opening on'] < r['opening off']],
        'claims': {w: dict(collections.Counter(
            c['witness'].split('-')[0] for r in good for c in r['_claims'] if c['change'] == w))
            for w in '-+'},
        'totals': {f'{k} {way}': sum(r[f'{k} {way}'] or 0 for r in good)
                   for k in SHOWN[2:] for way in WAYS},
        'seconds': round(time.time() - t0)}
    _table(output('pts_start.tsv', only), COLUMNS, good)
    _table(output('pts_start_claims.tsv', only), CLAIM_COLUMNS,
           [c for r in good for c in r['_claims']])
    with open(output('pts_start_summary.json', only), 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    print(json.dumps(S, ensure_ascii=False, indent=1))
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--procesos', type=int, help='worker processes (default: 3 or the cores)')
    parser.add_argument('--unidades', nargs='+', help='only these units, moved or not')
    parser.add_argument('--solo-paginas', action='store_true', help='only the start pages, no collation')
    a = parser.parse_args(argv)
    run(a.procesos, a.unidades, a.solo_paginas)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
