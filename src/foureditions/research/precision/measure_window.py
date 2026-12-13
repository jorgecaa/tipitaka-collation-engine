"""Phase 1 of docs/planes/PLAN-ediciones-sin-decir.md, measured before its switches go on.

Every unit that the collation reads short of the Mahāsaṅgīti — its linked ids bring less than
`ms.SHORT` of the unit's base words — is collated with `collate.MS_SPAN` off and on; the
three units of `collate.KE_AFTER`, with `collate.KE_SPAN` off and on. One switch at a time:
each is measured as if it were the only one on. Of each way:

- how many words of Mᵉ (or Kᵉ) are read, and whether the gate (`WITNESS_THRESHOLD`) let the
  edition in;
- what is claimed of it: readings, silences that are omissions, silences that are
  abbreviations, and the notes where it reads as the base (`concord`);
- the report's counters that tell of the edition's window: blocks without it, spans left
  uncollated, words in surplus at the border;
- the entries of the OTHER editions that move, twice. As the collation gives them, and as the
  regeneration composes them (`collated.aparato`, without the reviewer nor a cache): the
  entries are not yet notes. **The first measure looked at the entries alone and said of Mᵉ
  that nothing of the others moved (2026-11-25); composed, its window made the other editions
  lose 738 claims in 53 units, and the regeneration with it on took 470 published notes of Cᵉ
  and Sᵉ out of the XML (found 2026-11-26)**: its «escribe entero» entries take lemmas of ten
  words and more, and a reading of Cᵉ or Sᵉ inside is composed as `otro`. So Mᵉ is collated
  with the others, as Kᵉ is. An entry where the edition measured is the only witness is no
  entry of the others: it is not counted.

What it does not measure: how many of the edition's claims the three routes confirm (that
takes the notes placed in the XML: a generation apart).

    python -m foureditions.research.precision.measure_window [--procesos 4] [--unidades "Dhs I.3" …]

Writes `research/precision/window.tsv` (one row per unit and way), `window_summary.json`,
`window_moves.tsv` (the other editions' entries that moved as the collation gives them, one per
row: `-` it left, `+` it came) and `window_displaces.tsv` (the same once composed: the claims
of the other editions that would not be composed with the switch on, `-`, and the new ones,
`+`), and prints the totals; of Mᵉ, whether `collate.MS_NO_SPAN` lists exactly the units where
the others lose. The table is lifted to measure what the window does where it is not read.
Collates in memory; nothing is written to the published XML. Run it over a complete workspace
(`FOUREDITIONS_SALIDAS` apart only if it holds every XML: the units are listed from them).
**Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import multiprocessing
import os
import sys
import time

from foureditions.config.runtime import workspace_root

# the compiled aligner and colony, as the bench (`fix_bench`) runs them: without them the
# collation of a large unit takes minutes in pure Python
os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
OUT = os.path.join(OUT_DIR, 'window.tsv')
SUMMARY = os.path.join(OUT_DIR, 'window_summary.json')
#: the other editions' entries that moved, one per row, to be read before the switch goes on
MOVES = os.path.join(OUT_DIR, 'window_moves.tsv')
MOVE_COLUMNS = ['edition', 'unit', 'way', 'position', 'lemma', 'readings']
#: the other editions' claims lost and gained once composed, one per row
DISPLACES = os.path.join(OUT_DIR, 'window_displaces.tsv')
DISPLACE_COLUMNS = ['edition', 'unit', 'way', 'position', 'lemma', 'witness', 'claim']
COLUMNS = ['unit', 'book', 'edition', 'way', 'read', 'words of the unit', 'in (the gate)',
           'readings', 'omissions', 'abbreviations', 'concord', 'entries', 'others moved',
           'others lost composed', 'counters']
COUNTED = ('in (the gate)', 'readings', 'omissions', 'abbreviations', 'concord', 'entries')
#: the report's counters that tell of a witness's window
COUNTERS = ('testigos descartados', 'bloques sin el testigo', 'testigo sin cotejar en un tramo',
            'palabras de sobra en el borde', 'palabras de sobra por delante',
            'palabras de ventana recortadas', 'lecturas desalineadas')
KEYS = {'Ms': 'ms', 'Ke': 'ke'}           # the edition's key in the texts the collation reads


def short_units() -> list:
    """`[(unit id, book)]` of the units the collation reads short of the Mahāsaṅgīti: those
    linked to it whose linked ids bring less than `ms.SHORT` of the unit's base words (the
    VRI span's, as `collate.texts` measures them for `ms.span`). These and only these does
    `collate.MS_SPAN` read on."""
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated as cl, xml_notes
    from foureditions.sources import ms
    units = co._units()
    at = {u['id']: i for i, u in enumerate(units)}
    seen, out = set(), []
    for name in xml_notes.archivos():
        for u in cl.units_of(name[:-len('.mul.xml')]):
            if 'quarantine' in (u.get('flags') or []) or u['id'] in seen or u['id'] not in at:
                continue
            seen.add(u['id'])
            ids, _ = ms.link(u, units)
            if not ids:
                continue
            words = sum(len(x.text.split()) for x in co._vri_span(units, at[u['id']]))
            if sum(ms._words(k) for k in ids) < ms.SHORT * words:
                out.append((u['id'], u.get('book') or u['id'].split()[0]))
    return sorted(out, key=lambda x: (x[1], x[0]))


def _without_table(edition: str, on: bool):
    """`collate.MS_NO_SPAN` emptied while the window of Mᵉ is measured on: what is measured
    is the window, also where the regeneration does not read it. Restore it after."""
    co = _collate()
    if edition != 'Ms' or not on:
        return co.MS_NO_SPAN, co.MS_NO_SPAN
    saved = co.MS_NO_SPAN
    co.MS_NO_SPAN = frozenset()
    return saved, co.MS_NO_SPAN


def composed(uid: str, edition: str, on: bool) -> set:
    """What the other editions claim in the unit's notes, composed as the regeneration
    composes them (`collated.aparato`, without the reviewer nor a cache): `{(position, lemma,
    witness, reading)}`. The collation's entries are not yet notes: with a lemma of ten words
    the composition makes one entry of what were several, and a reading inside it is `otro`."""
    from foureditions.apparatus import collated as cl
    co = _collate()
    # as `one`: the edition's own switch, as if it were the only one on
    co.MS_SPAN, co.KE_SPAN = edition == 'Ms' and on, edition == 'Ke' and on
    saved, table = _without_table(edition, on)
    co.MS_NO_SPAN = table
    cache = os.environ.pop('COLACIONADA_CACHE', None)      # neither read nor written
    try:
        out = cl.aparato(uid, review=False)
    finally:
        co.MS_NO_SPAN = saved
        if cache is not None:
            os.environ['COLACIONADA_CACHE'] = cache
    return {(n.get('posicion'), n.get('lema'), s, str(r))
            for n in out['acta']['notas'] for s, r in (n.get('testigos') or {}).items()
            if s != edition}


def _collate():
    from foureditions.alignment import collate as co
    return co


def _entry(v, edition: str):
    """An entry as the bench keeps it (`fix_bench.entry`), without the edition's own reading
    and marks, so that what it claimed does not count as a move of the others; `None` when the
    edition is the entry's only witness (no entry of the others)."""
    otros = tuple(sorted((k, str(x)) for k, x in v.readings.items() if k != edition))
    if not otros:
        return None
    return (v.position, str(v.base), otros, tuple(s for s in v.abbreviate if s != edition),
            tuple(s for s in v.mark if s != edition), tuple(s for s in v.complete if s != edition))


def one(job: tuple) -> dict:
    """`(unit, book, edition, way)` collated once: what was read and claimed of `edition`."""
    uid, book, edition, way = job
    from foureditions.alignment import collate as co
    # one switch at a time: the edition's own, as if it were the only one on
    co.MS_SPAN = edition == 'Ms' and way == 'on'
    co.KE_SPAN = edition == 'Ke' and way == 'on'
    saved, table = _without_table(edition, way == 'on')
    co.MS_NO_SPAN = table
    t0 = time.time()
    report, sheets, collated = {}, {}, []
    row = {'unit': uid, 'book': book, 'edition': edition, 'way': way}
    try:
        units = co._units()
        txt = co.texts(units, co.locate(units, uid), report, sheets=sheets)
        vs = co.variantes(txt, report, sheets, collated=collated)
    except Exception as x:                            # kept: an error is also a result
        row['counters'] = f'error: {x!r}'
        row['_entries'] = []
        return row
    finally:
        co.MS_NO_SPAN = saved
    said = [v for v in vs if edition in v.readings]
    row.update(read=len(txt.get(KEYS[edition], '').split()),
               **{'words of the unit': len(co._for_collation(txt[co.BASE]).split()),
                  'in (the gate)': int(edition in collated),
                  'readings': sum(1 for v in said if v.readings[edition]),
                  'omissions': sum(1 for v in said if not v.readings[edition]
                                   and edition not in v.abbreviate),
                  'abbreviations': sum(1 for v in said if edition in v.abbreviate),
                  'concord': sum(1 for v in vs if edition in v.concord),
                  'entries': len(vs)},
               counters=json.dumps({k: report[k] for k in COUNTERS if k in report},
                                   ensure_ascii=False, default=str),
               _entries=[e for v in vs if (e := _entry(v, edition))],
               _seconds=round(time.time() - t0, 1))
    try:
        row['_composed'] = composed(uid, edition, way == 'on')
    except Exception as x:                            # kept: an error is also a result
        row['_composed'] = f'error: {x!r}'
    return row


def _entry_order(entry: tuple) -> tuple:
    return entry[0], entry[1]


def _displace(edition: str, uid: str, way: str, claim: tuple) -> dict:
    """A row of `window_displaces.tsv`: a claim of the other editions that would not be
    composed with the switch on (`-`) or would (`+`)."""
    position, base, witness, reading = claim
    return {'edition': edition, 'unit': uid, 'way': way, 'position': position, 'lemma': base,
            'witness': witness, 'claim': reading}


def _claim_order(claim: tuple) -> tuple:
    position, base, *_ = claim
    return (position is None, position or 0, base or '')


def _move(edition: str, uid: str, way: str, entry: tuple) -> dict:
    """A row of `window_moves.tsv`: an entry of the other editions that left (`-`) or came
    (`+`) with the switch on."""
    position, base, otros, *_ = entry
    return {'edition': edition, 'unit': uid, 'way': way, 'position': position, 'lemma': base,
            'readings': '; '.join(f'{s}: {r or "absent"}' for s, r in otros)}


def summarize(rows: list) -> dict:
    """Totals per edition and way, the units whose gate opened, and where the other
    editions' entries moved (`moved entries`: each one, to be read)."""
    by = collections.defaultdict(lambda: collections.defaultdict(dict))
    for r in rows:
        by[r['edition']][r['unit']][r['way']] = r
    S = {'units': {}, 'moved entries': [], 'displaced claims': []}
    for edition, its in by.items():
        tot = {way: collections.Counter() for way in ('off', 'on')}
        moved, opened, errors, displaced, not_composed = {}, [], [], {}, []
        for uid, ways in sorted(its.items()):
            off, on = ways['off'], ways['on']
            if 'error' in str(off['counters']) or 'error' in str(on['counters']):
                errors.append(uid)
                continue
            for way in ('off', 'on'):
                tot[way]['units'] += 1
                tot[way]['read'] += ways[way]['read']
                for k in COUNTED:
                    tot[way][k] += ways[way][k]
            a, b = set(off['_entries']), set(on['_entries'])      # entries of the others
            ways['on']['others moved'] = ways['off']['others moved'] = len(a - b) + len(b - a)
            if a != b:
                moved[uid] = {'-': len(a - b), '+': len(b - a)}
                S['moved entries'] += [_move(edition, uid, '-', e) for e in sorted(a - b, key=_entry_order)]
                S['moved entries'] += [_move(edition, uid, '+', e) for e in sorted(b - a, key=_entry_order)]
            if not off['in (the gate)'] and on['in (the gate)']:
                opened.append(uid)
            # the same once composed, as the regeneration composes: what is published
            x, y = off.get('_composed'), on.get('_composed')
            if isinstance(x, set) and isinstance(y, set):
                lost, gained = x - y, y - x
                ways['on']['others lost composed'] = ways['off']['others lost composed'] = (
                    len(lost) + len(gained))
                tot['off']['others lost composed'] += len(lost)
                tot['on']['others lost composed'] += len(gained)
                if lost or gained:
                    displaced[uid] = {'-': len(lost), '+': len(gained)}
                S['displaced claims'] += [_displace(edition, uid, '-', e)
                                          for e in sorted(lost, key=_claim_order)]
                S['displaced claims'] += [_displace(edition, uid, '+', e)
                                          for e in sorted(gained, key=_claim_order)]
            elif 'error' in str(x) or 'error' in str(y):
                not_composed.append(uid)               # counts in no total
        S['units'][edition] = {
            'totals': {w: dict(c) for w, c in tot.items()}, 'others moved': moved,
            'others displaced': displaced, 'not composed': not_composed,
            'gate opened in': opened, 'errors': errors,
            'ways': {u: {w: {k: v for k, v in r.items() if not k.startswith('_')}
                         for w, r in ways.items()} for u, ways in its.items()}}
    if 'Ms' in S['units']:
        # the table of units where the window is not read must be the units where the others
        # lose: say where it is not
        co = _collate()
        measured = set(S['units']['Ms']['ways']) - set(S['units']['Ms']['not composed'])
        losing = {u for u, v in S['units']['Ms']['others displaced'].items() if v['-']}
        S['table MS_NO_SPAN'] = {
            'units measured': sorted(measured),
            'lose with the window and are not in the table': sorted(losing - co.MS_NO_SPAN),
            'are in the table and do not lose': sorted((co.MS_NO_SPAN - losing) & measured),
            'are in the table and were not measured': sorted(co.MS_NO_SPAN - measured)}
    return S


def run(processes: int = None, units: list = None) -> dict:
    """Collate, write `window.tsv` and `window_summary.json`, print the totals."""
    from foureditions.alignment import collate as co
    jobs = []
    for uid, book in (units or short_units()):
        jobs += [(uid, book, 'Ms', 'off'), (uid, book, 'Ms', 'on')]
    for uid in co.KE_AFTER:
        jobs += [(uid, uid.split()[0], 'Ke', 'off'), (uid, uid.split()[0], 'Ke', 'on')]
    processes = processes or min(4, os.cpu_count() or 1)
    t0 = time.time()
    if processes > 1:
        with multiprocessing.get_context('fork').Pool(processes) as pool:
            rows = list(pool.imap_unordered(one, jobs))
    else:
        rows = [one(job) for job in jobs]
    rows.sort(key=lambda r: (r['edition'], r['unit'], r['way']))
    S = summarize(rows)
    S.update(date=time.strftime('%Y-%m-%d %H:%M'), seconds=round(time.time() - t0))
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    with open(SUMMARY, 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, default=str)
    with open(MOVES, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, MOVE_COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(S['moved entries'])
    with open(DISPLACES, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, DISPLACE_COLUMNS, delimiter='\t', lineterminator='\n',
                           extrasaction='ignore')
        w.writeheader()
        w.writerows(S['displaced claims'])
    for edition, s in S['units'].items():
        print(f"\n{edition}")
        for way in ('off', 'on'):
            c = s['totals'][way]
            print(f"  {way}: {c['units']} units · read {c['read']} words · in (the gate) "
                  f"{c['in (the gate)']} units · readings {c['readings']} · omissions "
                  f"{c['omissions']} · abbreviations {c['abbreviations']} · concord "
                  f"{c['concord']} · entries {c['entries']}")
        print(f"  the gate opened in {len(s['gate opened in'])} units: {s['gate opened in']}")
        print(f"  the other editions' entries moved in {len(s['others moved'])} units: "
              f"{sum(v['-'] + v['+'] for v in s['others moved'].values())}")
        for uid, v in sorted(s['others moved'].items(),
                             key=lambda x: -(x[1]['-'] + x[1]['+']))[:12]:
            print(f"     {uid}: -{v['-']} +{v['+']}")
        if s['errors']:
            print(f"  errors in {len(s['errors'])} units: {s['errors']}")
        lost = sum(v['-'] for v in s['others displaced'].values())
        gained = sum(v['+'] for v in s['others displaced'].values())
        print(f"  composed as the regeneration composes: the other editions lose {lost} claims "
              f"and gain {gained}, in {len(s['others displaced'])} units")
        for uid, v in sorted(s['others displaced'].items(), key=lambda x: -x[1]['-'])[:12]:
            print(f"     {uid}: -{v['-']} +{v['+']}")
        if s['not composed']:
            print(f"  not composed (an error, kept): {s['not composed']}")
    if 'table MS_NO_SPAN' in S:
        t = S['table MS_NO_SPAN']
        print(f"\ncollate.MS_NO_SPAN: {len(t['units measured'])} units measured; lose with the "
              f"window and are not in the table: {t['lose with the window and are not in the table']}; "
              f"in the table and do not lose: {t['are in the table and do not lose']}; in the "
              f"table and not measured: {t['are in the table and were not measured']}")
    print(f"\n{OUT} ({len(rows)} rows) · {SUMMARY} · {S['seconds']} s")
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--procesos', type=int, help='worker processes (default: 4 or the cores)')
    parser.add_argument('--unidades', nargs='+', help='only these units (default: every short one)')
    a = parser.parse_args(argv)
    if a.unidades:
        from foureditions.alignment import collate as co
        units = co._units()
        chosen = [(u, units[co.locate(units, u)].get('book') or u.split()[0]) for u in a.unidades]
    else:
        chosen = None
    run(a.procesos, chosen)
    return 0


if __name__ == '__main__':
    sys.exit(main())
