"""The Cᵉ window measured across the files of its book, before `collate.BJT_WINDOW_CROSSES_FILES`
goes on (2026-12-09).

`collate.texts` reads the pages of Cᵉ from the unit's page to where the next unit begins, or to
the cap its length sets (`limit`) —in the file of its page only. A unit that runs past the end
of that file is read short: Vin VIII.56 opens at `vp-pv-2:264` and ends in `vp-pv-14`; the
window read 10,707 Cᵉ words of a unit of 39,691, and the gate set Cᵉ aside (0.212). With the
switch on, the window follows on through the book's next files (`bjt.following`) under the same
budget, and the next unit's file is read up to its page.

Which units: every row out of quarantine with a BJT page that no later row of its own file
bounds is read both ways (`texts` only), and kept when the pages of Cᵉ change —the first pass
does not guess the window, it reads it—. Each is then collated with the switch off and on, the
gate's switch off both times: one switch at a time, as `measure_window` does. Of each:

- the files of Cᵉ read, its pages and its words;
- the gate's measure of Cᵉ as printed and after the join (`gate_score`), and whether the gate
  let it in;
- what Cᵉ claims: readings, silences that are omissions, silences that are abbreviations, the
  notes where it reads as the base;
- the entries of the OTHER editions that move, as the collation gives them and as the
  regeneration composes them (`collated.aparato`, without the reviewer nor a cache). More text
  of Cᵉ shifts the alignment: their notes come out split, joined or with another lemma. So
  their composed claims are counted again **by site** (`measure_gate_divisions.sites`): a run
  of base words an edition spoke of before and is silent about after. Where it still speaks
  within three words, the claim was re-segmented; where it does not, the site is written to
  `bjt_window_silent.tsv`, to be read before the switch goes on, with whether the edition says
  it again within forty words: farther than three is a claim that moved, not one that was lost.

**What is adopted**: the switch goes on only if no unit falls under `WITNESS_THRESHOLD` that is
not under it today, and none ends with fewer Cᵉ words than today —the criteria of
`BJT_WINDOW_SKIPS_QUARANTINE`—, and none loses Cᵉ at the gate. The sites the other editions
stop speaking of are counted and listed: they are the price to weigh.

    python -m foureditions.research.precision.measure_bjt_window [--procesos 3] [--unidades "Vin VIII.56" …]

Writes `research/precision/bjt_window.tsv` (one row per unit and way),
`bjt_window_summary.json`, `bjt_window_moves.tsv`, `bjt_window_displaces.tsv` and
`bjt_window_silent.tsv`, and prints each unit both ways. With `--unidades` the files carry
`-subset` in their names: a quick look does not replace the whole measurement. Collates in
memory; nothing is written to the published XML. The table read is the engine's
(`collate._units`), and its fingerprint goes into the summary. **Named `measure_`** to stay
outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import json
import multiprocessing
import os
import sys
import time

from foureditions.config.runtime import workspace_root
# the compiled aligner and colony, as the bench (`fix_bench`) runs them, are switched on by it
from foureditions.research.precision.measure_gate_divisions import (
    CLAIMS, ENTRIES, FAR, RESEGMENTED, SILENT, SILENT_COLUMNS, WAYS, _claim_order, _collate,
    _displace, _entries, _entry_order, _move, _table, composed, sites, switched, table_sha256,
    unavailable_today)
from foureditions.research.precision.measure_window import COUNTERS

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
STEMS = ('bjt_window.tsv', 'bjt_window_summary.json', 'bjt_window_moves.tsv',
         'bjt_window_displaces.tsv', 'bjt_window_silent.tsv')
MOVE_COLUMNS = ['editions', 'unit', 'change', 'position', 'lemma', 'readings']
#: the other editions' claims lost and gained once composed, one per row
DISPLACE_COLUMNS = ['editions', 'unit', 'change', 'position', 'lemma', 'witness', 'claim']
#: what is written of each way
SHOWN = ('files of Ce', 'first page', 'last page', 'pages of Ce', 'read', 'overlap',
         'overlap joined', 'in (the gate)', 'readings', 'omissions', 'abbreviations', 'concord',
         'entries', 'seconds')
COLUMNS = ['unit', 'book', 'words of the unit', 'way', *SHOWN, 'Ce:unavailable today']
FLAGGED = (('falls under the threshold', 'FALLS UNDER THE THRESHOLD'),
           ('fewer words', 'FEWER WORDS OF Cᵉ'), ('leaves', 'Cᵉ LEAVES AT THE GATE'),
           ('enters', 'Cᵉ ENTERS'))
SIGLUM = 'Ce'


def outputs(only: list = None) -> dict:
    """Where a run writes, `{stem: path}`; with `-subset` in the names when only some units
    were measured, so that a quick look does not replace the whole measurement."""
    tag = '-subset' if only else ''
    return {stem: os.path.join(OUT_DIR, stem.replace('.', tag + '.', 1)) for stem in STEMS}


def unbounded() -> list:
    """`[(unit id, book)]` of the rows out of quarantine with a BJT page that no later row of
    their own file bounds: the only ones whose window can reach past the file. The row that
    bounds is the one `_until_the_next` stops at for `_bjt_page` (`_bjt_next_row`)."""
    co = _collate()
    units = co._units()
    out = []
    for i, u in enumerate(units):
        if co.in_quarantine(u) or not (pb := co._bjt_page(u)):
            continue
        aqui = co._bjt_page(sig) if (sig := co._bjt_next_row(units, i)) else None
        if aqui and aqui[0] == pb[0] and aqui[1] >= pb[1]:
            continue                                  # bounded inside its own file
        out.append((u['id'], u.get('book') or u['id'].split()[0]))
    return out


def files_read(job: tuple) -> tuple:
    """`(unit, {way: [files of the pages of Cᵉ read]})`: the window as `collate.texts` reads it,
    the switch off and on. An error is kept as the way's value."""
    uid, _book = job
    co = _collate()
    out = {}
    for way in WAYS:
        sheets = {}
        try:
            with switched(co, 'BJT_WINDOW_CROSSES_FILES', way == 'on'):
                units = co._units()
                co.texts(units, co.locate(units, uid), {}, sheets=sheets)
            out[way] = sorted({r.split(':')[0] for r, _x in (sheets.get('bjt') or [])})
        except Exception as x:                        # kept: an error is also a result
            out[way] = f'error: {x!r}'
    return uid, out


def one(job: tuple) -> dict:
    """`(unit, book, way)` collated once, the window of Cᵉ off or on: what was read and claimed
    of Cᵉ, and the entries of the other editions."""
    uid, book, way = job
    co = _collate()
    units = co._units()
    t0 = time.time()
    report, sheets, collated = {}, {}, []
    row = {'unit': uid, 'book': book, 'way': way}
    try:
        with switched(co, 'BJT_WINDOW_CROSSES_FILES', way == 'on'), \
                switched(co, 'GATE_AFTER_DIVISIONS', False):      # one switch at a time
            i = co.locate(units, uid)
            txt = co.texts(units, i, report, sheets=sheets)
            vs = co.variantes(txt, report, sheets=sheets, collated=collated)
            base, wit = txt[co.BASE], txt.get('bjt') or ''
            s, _ = co.gate_score(base, wit)               # as printed
            with switched(co, 'GATE_AFTER_DIVISIONS', True):
                _, joined = co.gate_score(base, wit)
            said = [v for v in vs if SIGLUM in v.readings]
            labels = [r for r, _x in (sheets.get('bjt') or [])]
            row.update(**{
                'words of the unit': len(co._for_collation(base).split()),
                'files of Ce': ' '.join(sorted({r.split(':')[0] for r in labels})),
                'first page': labels[0] if labels else '',
                'last page': labels[-1] if labels else '',
                'pages of Ce': len(labels), 'read': len(wit.split()),
                'overlap': round(s, 3),
                'overlap joined': round(joined, 3) if joined is not None else '',
                'in (the gate)': int(SIGLUM in collated),
                'readings': sum(1 for v in said if v.readings[SIGLUM]),
                'omissions': sum(1 for v in said if not v.readings[SIGLUM]
                                 and SIGLUM not in v.abbreviate),
                'abbreviations': sum(1 for v in said if SIGLUM in v.abbreviate),
                'concord': sum(1 for v in vs if SIGLUM in v.concord),
                'entries': len(vs)},
                counters=json.dumps({k: report[k] for k in COUNTERS if k in report},
                                    ensure_ascii=False, default=str),
                _entries=_entries(vs, {SIGLUM}))
    except Exception as x:                            # kept: an error is also a result
        row['error'] = repr(x)
        return row
    row['_composed'] = composed(co, uid, 'BJT_WINDOW_CROSSES_FILES', way == 'on', {SIGLUM})
    row['seconds'] = round(time.time() - t0, 1)
    return row


def summarize(rows: list) -> dict:
    """Each unit both ways: what changed in the window, at the gate and in what Cᵉ claims; where
    the other editions' entries and composed claims moved, and which sites they stop speaking
    of; and whether the switch can go on."""
    T = _collate().WITNESS_THRESHOLD
    by = collections.defaultdict(dict)
    for r in rows:
        by[r['unit']][r['way']] = r
    S = {'units': {}, 'errors': [], 'moves': [], 'displaces': [], 'silent': []}
    for uid, ways in sorted(by.items()):
        if any('error' in w for w in ways.values()):
            S['errors'].append(f"{uid}: " + '; '.join(
                f"{way}: {w['error']}" for way, w in ways.items() if 'error' in w))
            continue
        off, on = ways['off'], ways['on']                    # ways['on']: the widened window
        a, b = off['_entries'], on['_entries']               # entries of the others
        x, y = off['_composed'], on['_composed']
        if not (isinstance(x, set) and isinstance(y, set)):
            S['errors'].append(f"{uid}: not composed: {x if isinstance(x, str) else y}")
            x, y = set(), set()
        lost, gained = x - y, y - x
        moved_sites = sites(x, y)
        quiet = [s for s in moved_sites if not s['still said nearby']]
        S['moves'] += [_move(SIGLUM, uid, '-', e) for e in sorted(a - b, key=_entry_order)]
        S['moves'] += [_move(SIGLUM, uid, '+', e) for e in sorted(b - a, key=_entry_order)]
        S['displaces'] += [_displace(SIGLUM, uid, '-', e) for e in sorted(lost, key=_claim_order)]
        S['displaces'] += [_displace(SIGLUM, uid, '+', e) for e in sorted(gained, key=_claim_order)]
        S['silent'] += [{'editions': SIGLUM, 'unit': uid, **s} for s in quiet]
        S['units'][uid] = {
            'book': off['book'], 'words of the unit': off['words of the unit'],
            'off': {k: off[k] for k in SHOWN}, 'on': {k: on[k] for k in SHOWN},
            'counters': {'off': off['counters'], 'on': on['counters']},
            'falls under the threshold': off['overlap'] >= T > on['overlap'],
            'fewer words': on['read'] < off['read'],
            'leaves': bool(off['in (the gate)']) and not on['in (the gate)'],
            'enters': not off['in (the gate)'] and bool(on['in (the gate)']),
            ENTRIES: {'-': len(a - b), '+': len(b - a)},
            CLAIMS: {'-': len(lost), '+': len(gained)},
            RESEGMENTED: len(moved_sites) - len(quiet),
            SILENT: len(quiet)}
    unavailable = unavailable_today(set(S['units']))
    for uid, x in S['units'].items():
        x['Ce:unavailable today'] = unavailable[(uid, SIGLUM)]
    U = S['units'].values()
    S['verdict'] = {
        'no unit falls under the threshold': not any(x['falls under the threshold'] for x in U),
        'no unit ends with fewer words of Cᵉ': not any(x['fewer words'] for x in U),
        'no unit loses Cᵉ at the gate': not any(x['leaves'] for x in U),
        'no error': not S['errors']}
    S['rows'] = [dict(unit=uid, book=x['book'], **{'words of the unit': x['words of the unit']},
                      way=way, **x[way], **{'Ce:unavailable today': x['Ce:unavailable today']})
                 for uid, x in S['units'].items() for way in WAYS]
    return S


def report(S: dict, out: dict) -> None:
    """Each unit both ways, and whether the switch can go on."""
    for uid, x in S['units'].items():
        flags = ' · '.join(text for key, text in FLAGGED if x[key])
        otros, claims = x[ENTRIES], x[CLAIMS]
        print(f"\n{uid} ({x['book']}, {x['words of the unit']} words) · Ce:unavailable today "
              f"{x['Ce:unavailable today']}" + (f' · {flags}' if flags else '')
              + f" · other editions: entries moved -{otros['-']} +{otros['+']}, composed claims "
                f"-{claims['-']} +{claims['+']}, sites re-segmented {x[RESEGMENTED]}, left "
                f"silent {x[SILENT]}")
        for way in WAYS:
            w = x[way]
            print(f"   {way:<4s} {w['files of Ce']:<34s} pages {w['pages of Ce']:>3d} · words "
                  f"{w['read']:>6d} · overlap {w['overlap']} · joined {w['overlap joined']} · "
                  f"gate {'in ' if w['in (the gate)'] else 'out'} · readings {w['readings']} · "
                  f"omissions {w['omissions']} · abbreviations {w['abbreviations']} · concord "
                  f"{w['concord']} · entries {w['entries']} · {w['seconds']} s")
    print()
    for k, ok in S['verdict'].items():
        print(f"  {'YES' if ok else 'NO'} · {k}")
    U = S['units'].values()
    print(f"\nCᵉ's own claims: readings {sum(x['off']['readings'] for x in U)} → "
          f"{sum(x['on']['readings'] for x in U)} · omissions {sum(x['off']['omissions'] for x in U)} → "
          f"{sum(x['on']['omissions'] for x in U)} · abbreviations "
          f"{sum(x['off']['abbreviations'] for x in U)} → {sum(x['on']['abbreviations'] for x in U)} · "
          f"concord {sum(x['off']['concord'] for x in U)} → {sum(x['on']['concord'] for x in U)}")
    again = sum(1 for x in S['silent'] if x['said within 40 words'])
    print(f"the other editions stop speaking of {len(S['silent'])} sites "
          f"({sum(x[RESEGMENTED] for x in U)} re-segmented, {again} of the silent ones said "
          f"again within {FAR} words): {out['bjt_window_silent.tsv']}")
    if S['errors']:
        print(f"\nerrors ({len(S['errors'])}): {S['errors'][:20]}")


def run(processes: int = None, only: list = None) -> dict:
    """Read the unbounded rows both ways, collate those whose window of Cᵉ changes, write the
    tables and the summary, print them."""
    out = outputs(only)
    jobs = unbounded()
    if only:
        co = _collate()
        units = co._units()
        chosen = set()
        for q in only:
            i = co.locate(units, q)
            if i is None or co.in_quarantine(units[i]) or not co._bjt_page(units[i]):
                raise SystemExit(f'`{q}` has no page of Cᵉ the collation reads')
            chosen.add(units[i]['id'])
        jobs = [(u['id'], u.get('book') or u['id'].split()[0]) for u in units if u['id'] in chosen]
    processes = processes or min(3, os.cpu_count() or 1)
    t0 = time.time()
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        read = dict(pool.imap_unordered(files_read, jobs, chunksize=8))

        def _files(way: str, uid: str) -> set:
            v = read[uid][way]
            return set(v) if isinstance(v, list) else set()
        change = [j for j in jobs if not isinstance(read[j[0]]['off'], list)
                  or not isinstance(read[j[0]]['on'], list)
                  or _files('on', j[0]) - _files('off', j[0])]
        read_ways = {'rows read both ways': len(jobs), 'unbounded, unchanged': sorted(
            f"{uid} ({', '.join(read[uid]['off'])})" for uid, _b in jobs
            if uid not in {c[0] for c in change} and isinstance(read[uid]['off'], list))}
        rows = list(pool.imap_unordered(
            one, [(uid, book, way) for uid, book in change for way in WAYS], chunksize=1))
    S = summarize(rows)
    S.update(read_ways)
    S.update(date=time.strftime('%Y-%m-%d %H:%M'), seconds=round(time.time() - t0),
             processes=processes, **{'units whose window changes': len(change),
                                     'table sha256': table_sha256()})
    os.makedirs(OUT_DIR, exist_ok=True)
    _table(out['bjt_window.tsv'], COLUMNS, S['rows'])
    _table(out['bjt_window_moves.tsv'], MOVE_COLUMNS, S['moves'])
    _table(out['bjt_window_displaces.tsv'], DISPLACE_COLUMNS, S['displaces'])
    _table(out['bjt_window_silent.tsv'], SILENT_COLUMNS, S['silent'])
    report(S, out)
    print(f"\n{S['units whose window changes']} of {S['rows read both ways']} rows read change "
          f"their window of Cᵉ")
    del S['rows']
    S["other editions' sites left silent"] = len(S.pop('silent'))
    with open(out['bjt_window_summary.json'], 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, default=str)
    print(f"{out['bjt_window.tsv']} · {out['bjt_window_summary.json']} · {S['seconds']} s")
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--procesos', type=int, help='worker processes (default: 3 or the cores)')
    parser.add_argument('--unidades', nargs='+',
                        help='only these units, bounded or not (default: every unbounded row)')
    a = parser.parse_args(argv)
    run(a.procesos, a.unidades)
    return 0


if __name__ == '__main__':
    sys.exit(main())
