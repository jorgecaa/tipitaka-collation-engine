"""The witness gate measured with the witnesses' divisions joined, before
`collate.GATE_AFTER_DIVISIONS` goes on (2026-12-09).

The gate of `collate.variantes` measures each witness as its edition prints it. The
preparation joins what the base writes as one word (`_join_divisions`: Cᵉ `na kusalaṃ` where
the VRI prints `nakusalaṃ`) only once the gate has admitted the witness, so a witness that
prints its divisions was measured without them. Every unit the collation reads is measured
here witness by witness: the overlap as printed, and the same after the join
(`collate.gate_score`, the switch off and on).

**What is adopted**: the switch goes on only if no witness leaves —no unit where an edition
is collated today and would not be with the join—. And Cᵉ has to show exactly the five
Paccanīya units of the Paṭṭhāna (VI.2–VI.6) entering: SN 55.61 (0.278, an uddāna worded
otherwise) stays out. If a witness leaves, stop and show it. Measured with the window of Cᵉ
still cut at the end of its file (2026-12-09), Cᵉ entered a sixth unit, Paṭṭh IV.1 (0.284 →
0.345): with `BJT_WINDOW_CROSSES_FILES` on it passes as printed, and the verdict holds.

Two passes:

- every unit: `collate.texts` once, and `collate.gate_score` per witness, both ways. A witness
  at or above `WITNESS_THRESHOLD` as printed is admitted either way: only one under it can move.
- the units where some witness measures under the threshold —the only ones where the join can
  change an admission—: the real `variantes`, each way over a fresh reading. The admission is
  read from its report (`testigos descartados`), never predicted. The other admissions of Eᵉ
  (its text expanded, `PTS_GATE_EXCEPTIONS`, the short unit) and the Jātaka gate do not pass
  through `gate_score`: counted both ways, they must not move.

Of each witness that enters or leaves: what it claims —readings, silences that are omissions,
silences that are abbreviations, the notes where it reads as the base—; the entries of the
OTHER editions that move, twice (as the collation gives them and as the regeneration composes
them, `collated.aparato` without the reviewer nor a cache: the entries are not yet notes, the
lesson `measure_window` records); and how many published notes carry `<siglum>:unavailable` for
it today. An entry or a claim where the editions measured are the only witnesses is no entry of
the others: it is not counted.

**A witness that enters shifts the alignment**, and the notes of the others come out split,
joined, or with another lemma: their composed claims move while saying the same. So they are
counted a third time, **by site** (`sites`): a run of base words an edition spoke of before
and is silent about after. Where the edition still speaks within three words of the run, the
claim was re-segmented; where it does not, the site is written to `gate_divisions_silent.tsv`,
to be read before the switch goes on, with whether the edition says it again within forty
words: farther than three is a claim that moved, not one that was lost.

    python -m foureditions.research.precision.measure_gate_divisions [--procesos 3] [--unidades "Paṭṭh VI.3" …]

Writes `research/precision/gate_divisions.tsv` (one row per unit and witness),
`gate_divisions_summary.json`, `gate_divisions_moves.tsv`, `gate_divisions_displaces.tsv` (the
other editions' entries and composed claims that move, one per row: `-` left, `+` came) and
`gate_divisions_silent.tsv` (the sites the other editions stop speaking of), and prints per
edition the units that enter and those that leave. With `--unidades` the files carry `-subset`
in their names: a quick look does not replace the whole measurement. Collates in memory;
nothing is written to the published XML. The table read is the engine's (`collate._units`),
out of quarantine, and its fingerprint goes into the summary. **Named `measure_`** to stay
outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import csv
import hashlib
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
STEMS = ('gate_divisions.tsv', 'gate_divisions_summary.json', 'gate_divisions_moves.tsv',
         'gate_divisions_displaces.tsv', 'gate_divisions_silent.tsv')
MOVE_COLUMNS = ['editions', 'unit', 'change', 'position', 'lemma', 'readings']
#: the other editions' claims lost and gained once composed, one per row
DISPLACE_COLUMNS = ['editions', 'unit', 'change', 'position', 'lemma', 'witness', 'claim']
#: a run of base words an edition spoke of before and is silent about after, one per row
SILENT_COLUMNS = ['editions', 'unit', 'witness', 'from', 'to', 'lemma', 'reading',
                  'said within 40 words']
#: how far from a silent site the same edition is looked for, to tell a claim that moved
#: farther from three words from one that left
FAR = 40
SWITCH = 'GATE_AFTER_DIVISIONS'                       # the switch measured
WAYS = ('off', 'on')
NAMED = {'off': 'today', 'on': 'joined'}              # how each way is printed
ORDER = ('Ce', 'Ee', 'Ke', 'Se', 'Ms')                # as the card orders the editions
SHOW = {'Ce': 'Cᵉ', 'Ee': 'Eᵉ', 'Ke': 'Kᵉ', 'Se': 'Sᵉ', 'Ms': 'Mᵉ'}
CLAIMED = ('readings', 'omissions', 'abbreviations', 'concord', 'entries')
FLAT = [f'{k} {way}' for k in CLAIMED for way in NAMED.values()]
COLUMNS = ['unit', 'book', 'edition', 'words of the unit', 'words of the witness', 'overlap',
           'overlap joined', 'collated today', 'collated joined', 'admitted by today',
           'admitted by joined', 'unavailable notes today', *FLAT, 'seconds']
#: how the report of `variantes` names the admissions that do not pass through `gate_score`
OTHER_ROUTES = {'pts: admitida por su texto expandido': 'expanded text',
                'pts: admitida por excepción de la puerta': 'PTS_GATE_EXCEPTIONS',
                'pts: admitida por fragmentos de letras (unidad corta)': 'short unit'}
#: what Cᵉ has to show for the switch to go on: the Paccanīya units of the Paṭṭhāna
EXPECTED_CE = ('Paṭṭh VI.2', 'Paṭṭh VI.3', 'Paṭṭh VI.4', 'Paṭṭh VI.5', 'Paṭṭh VI.6')
ENTRIES, CLAIMS = ("other editions' entries moved",
                   "other editions' claims displaced, composed")
RESEGMENTED, SILENT = ("other editions' sites re-segmented",
                       "other editions' sites left silent")


def outputs(only: list = None) -> dict:
    """Where a run writes, `{stem: path}`; with `-subset` in the names when only some units
    were measured, so that a quick look does not replace the whole measurement."""
    tag = '-subset' if only else ''
    return {stem: os.path.join(OUT_DIR, stem.replace('.', tag + '.', 1)) for stem in STEMS}


def _collate():
    from foureditions.alignment import collate as co
    return co


@contextlib.contextmanager
def switched(co, name: str, on: bool):
    """`co.<name>` is `on` while the block runs, and what it was before after it: a switch
    read in the file as on must not be left off by a measurement. Shared with
    `measure_bjt_window`."""
    before = getattr(co, name)
    setattr(co, name, on)
    try:
        yield
    finally:
        setattr(co, name, before)


def read_units(only: list = None) -> list:
    """`[(unit id, book)]` of the units the collation reads: the table's rows out of quarantine;
    only those asked (`only`) when some are."""
    co = _collate()
    units = co._units()
    out = [(u['id'], u.get('book') or u['id'].split()[0])
           for u in units if not co.in_quarantine(u)]
    if not only:
        return out
    asked = set()
    for q in only:
        i = co.locate(units, q)
        if i is None or co.in_quarantine(units[i]):
            raise SystemExit(f'`{q}` is not a unit the collation reads')
        asked.add(units[i]['id'])
    return [x for x in out if x[0] in asked]


def _route(co, report: dict, siglum: str) -> str:
    """By which the gate of `variantes` admitted the witness `siglum` (it is in the unit)."""
    if report.get(f'{siglum}: admitida con sus divisiones unidas'):
        return 'divisions joined'
    if siglum == 'Ee':
        if co.JA_GATE in report:
            return 'Jātaka gate'
        for key, name in OTHER_ROUTES.items():
            if key in report:
                return name
    return 'as printed'


def collated_way(co, uid: str, way: str) -> dict:
    """A unit collated by the real `variantes`, the switch off (`off`) or on (`on`), over a
    fresh reading: per witness, whether the gate let it in, by which route, and what it claimed."""
    units = co._units()
    report, sheets = {}, {}
    out = {'witnesses': {}}
    try:
        with switched(co, SWITCH, way == 'on'):
            i = co.locate(units, uid)
            txt = co.texts(units, i, report, sheets=sheets)
            vs = co.variantes(txt, report, sheets=sheets)
    except Exception as x:                            # kept: an error is also a result
        out['error'] = repr(x)
        return out
    discarded = report.get('testigos descartados') or {}
    out['entries'] = len(vs)
    out['_variants'] = vs
    for e in co.WITNESSES:
        if e == co.BASE or e not in txt:
            continue
        s = co.SIGLUM[e]
        if s in discarded:
            out['witnesses'][s] = {'collated': False, 'overlap': discarded[s]}
            continue
        said = [v for v in vs if s in v.readings]
        out['witnesses'][s] = {
            'collated': True, 'admitted by': _route(co, report, s),
            'readings': sum(1 for v in said if v.readings[s]),
            'omissions': sum(1 for v in said if not v.readings[s] and s not in v.abbreviate),
            'abbreviations': sum(1 for v in said if s in v.abbreviate),
            'concord': sum(1 for v in vs if s in v.concord)}
    return out


def _entries(vs: list, moving: set) -> set:
    """The entries as the bench keeps them (`measure_window._entry`), without the readings and
    the marks of the editions that move (`moving`), so that what they claimed does not count as
    a move of the others. An entry where they are the only witnesses is no entry of the others:
    it is left out."""
    out = set()
    for v in vs:
        otros = tuple(sorted((k, str(x)) for k, x in v.readings.items() if k not in moving))
        if otros:
            out.add((v.position, str(v.base), otros,
                     tuple(s for s in v.abbreviate if s not in moving),
                     tuple(s for s in v.mark if s not in moving),
                     tuple(s for s in v.complete if s not in moving)))
    return out


def composed(co, uid: str, switch: str, on: bool, moving: set):
    """What the other editions claim in the unit's notes with the collation's switch `switch`
    off or on, composed as the regeneration composes them (`collated.aparato`, without the
    reviewer nor a cache): `{(position, lemma, witness, reading)}`, without the editions that
    move. Shared with `measure_bjt_window`."""
    from foureditions.apparatus import collated as cl
    cache = os.environ.pop('COLACIONADA_CACHE', None)      # neither read nor written
    try:
        with switched(co, switch, on):
            out = cl.aparato(uid, review=False)
    except Exception as x:                                # kept: an error is also a result
        return f'error: {x!r}'
    finally:
        if cache is not None:
            os.environ['COLACIONADA_CACHE'] = cache
    return {(n.get('posicion'), n.get('lema'), s, str(r))
            for n in out['acta']['notas'] for s, r in (n.get('testigos') or {}).items()
            if s.split('-')[0] not in moving}


def _runs(positions) -> list:
    """`[(from, to)]`: the consecutive runs of a set of base positions."""
    out, start, last = [], None, None
    for p in sorted(positions):
        if start is None:
            start = last = p
        elif p == last + 1:
            last = p
        else:
            out.append((start, last))
            start = last = p
    if start is not None:
        out.append((start, last))
    return out


def sites(before: set, after: set, near: int = 3) -> list:
    """The runs of base words an edition spoke of in `before` and is silent about in `after`
    —composed claims, `(position, lemma, witness, reading)`—: `[{witness, from, to, lemma,
    reading, still said nearby, said within 40 words}]`, with what the edition said at the
    first word. `still said nearby`: it speaks within `near` words of the run, so the claim
    was re-segmented. `said within 40 words` (`FAR`): it speaks that far, so the claim moved
    farther than `near`; where it does not, nothing of it is left near the site. Shared with
    `measure_bjt_window`."""
    said, was, now = collections.defaultdict(dict), collections.defaultdict(set), \
        collections.defaultdict(set)

    def _words(pos, lemma):
        return range(pos, pos + max(len((lemma or '').split()), 1))
    for pos, lemma, w, r in before:
        if pos is None:
            continue                                  # an addition: no base word to speak of
        s = w.split('-')[0]
        was[s].update(_words(pos, lemma))
        for p in _words(pos, lemma):
            said[s].setdefault(p, (lemma, str(r)))
    for pos, lemma, w, _r in after:
        if pos is not None:
            now[w.split('-')[0]].update(_words(pos, lemma))
    out = []
    for s, positions in was.items():
        for a, b in _runs(positions - now[s]):
            lemma, reading = said[s][a]
            out.append({'witness': s, 'from': a, 'to': b, 'lemma': lemma, 'reading': reading,
                        'still said nearby': any(p in now[s] for p in range(a - near, b + near + 1)),
                        'said within 40 words': any(p in now[s] for p in
                                                    range(a - FAR, b + FAR + 1))})
    return out


def one(job: tuple) -> dict:
    """A unit measured: per witness, the overlap as printed and after the join; and, where some
    witness measures under the threshold, the real `variantes` each way and what moved."""
    uid, book = job
    co = _collate()
    units = co._units()
    row = {'unit': uid, 'book': book, 'witnesses': {}}
    t0 = time.time()
    try:
        i = co.locate(units, uid)
        if i is None:
            raise LookupError('not in the table')
        txt = co.texts(units, i, {}, sheets={})
        base = txt.get(co.BASE)
        if not base:
            raise LookupError('without base text')
        row['words of the unit'] = len(co._for_collation(base).split())
        for e in co.WITNESSES:
            if e == co.BASE or not txt.get(e):
                continue
            with switched(co, SWITCH, False):
                s, _ = co.gate_score(base, txt[e])
            with switched(co, SWITCH, True):
                _, joined = co.gate_score(base, txt[e])
            row['witnesses'][co.SIGLUM[e]] = {
                'overlap': round(s, 3),
                'overlap joined': round(joined, 3) if joined is not None else '',
                'words of the witness': len(txt[e].split())}
    except Exception as x:                                # kept: an error is also a result
        row['error'] = repr(x)
        return row
    if any(w['overlap'] < co.WITNESS_THRESHOLD for w in row['witnesses'].values()):
        ways = {way: collated_way(co, uid, way) for way in WAYS}
        let_in = {s: [bool((ways[way].get('witnesses') or {}).get(s, {}).get('collated'))
                      for way in WAYS] for s in row['witnesses']}
        row['moving'] = sorted(s for s, (hoy, unido) in let_in.items() if hoy != unido)
        row['_ways'] = {way: {k: v for k, v in w.items() if k != '_variants'}
                        for way, w in ways.items()}
        row['_entries'] = {way: _entries(ways[way].get('_variants') or [], set(row['moving']))
                           for way in WAYS}
        row['_composed'] = {way: composed(co, uid, SWITCH, way == 'on', set(row['moving']))
                            for way in WAYS}
    row['seconds'] = round(time.time() - t0, 1)
    return row


def _entry_order(entry: tuple) -> tuple:
    return entry[0], entry[1]


def _claim_order(claim: tuple) -> tuple:
    position, base, *_ = claim
    return (position is None, position or 0, base or '')


def _move(editions: str, uid: str, change: str, entry: tuple) -> dict:
    """A row of `gate_divisions_moves.tsv`: an entry of the other editions that left (`-`) or
    came (`+`) with the join."""
    position, base, otros, *_ = entry
    return {'editions': editions, 'unit': uid, 'change': change, 'position': position,
            'lemma': base, 'readings': '; '.join(f'{s}: {r or "absent"}' for s, r in otros)}


def _displace(editions: str, uid: str, change: str, claim: tuple) -> dict:
    """A row of `gate_divisions_displaces.tsv`: a claim of the other editions lost (`-`) or
    gained (`+`) with the join, once composed."""
    position, base, witness, reading = claim
    return {'editions': editions, 'unit': uid, 'change': change, 'position': position,
            'lemma': base, 'witness': witness, 'claim': reading}


def unavailable_today(wanted: set) -> collections.Counter:
    """`{(unit, siglum): notes}`: the notes of the published XML that carry
    `<siglum>:unavailable` today, in the units of `wanted`. Read from the XML as published."""
    from foureditions.apparatus import collated as cl, unknown, xml_notes
    out = collections.Counter()
    if not wanted:
        return out
    file_of = {u['id']: name for name in xml_notes.archivos()
               for u in cl.units_of(name[:-len('.mul.xml')])}
    for name in sorted({file_of[u] for u in wanted if u in file_of}):
        with open(os.path.join(xml_notes.XML, name), encoding='utf-16') as fh:
            raw = fh.read()
        for _m, a, unit in unknown.notes_of(raw):
            if unit not in wanted:
                continue
            for part in (a.get(unknown.ATTRIBUTE) or '').split():
                siglum, _, cause = part.partition(':')
                if cause.partition('-like-')[0] == 'unavailable':
                    out[(unit, siglum)] += 1
    return out


def _moved(moved: list) -> dict:
    """`{unit: {'-': n, '+': n}}`: the entries, or the composed claims, that moved."""
    per = collections.defaultdict(collections.Counter)
    for x in moved:
        per[x['unit']][x['change']] += 1
    return per


def summarize(rows: list) -> dict:
    """Per edition: the witnesses collated each way and by which route, the units that enter and
    those that leave, those that stay out; where the other editions' entries and composed claims
    moved and which sites they stop speaking of; and whether the switch can go on."""
    T = _collate().WITNESS_THRESHOLD
    info = collections.defaultdict(dict)            # edition → unit → what was measured
    flat, pairs = [], []
    S = {'units measured': 0, 'errors': [], 'mismatch with the gate': [], 'moves': [],
         'displaces': [], 'silent': [], 'editions': {}}
    resegmented = collections.Counter()
    for r in rows:
        if 'error' in r:
            S['errors'].append(f"{r['unit']}: {r['error']}")
            continue
        S['units measured'] += 1
        ways = r.get('_ways') or {}
        moving = r.get('moving') or []
        if moving:
            ed = '+'.join(moving)
            a, b = r['_entries']['off'], r['_entries']['on']       # entries of the others
            S['moves'] += [_move(ed, r['unit'], '-', e) for e in sorted(a - b, key=_entry_order)]
            S['moves'] += [_move(ed, r['unit'], '+', e) for e in sorted(b - a, key=_entry_order)]
            x, y = r['_composed']['off'], r['_composed']['on']
            if isinstance(x, set) and isinstance(y, set):
                S['displaces'] += [_displace(ed, r['unit'], '-', e)
                                   for e in sorted(x - y, key=_claim_order)]
                S['displaces'] += [_displace(ed, r['unit'], '+', e)
                                   for e in sorted(y - x, key=_claim_order)]
                moved_sites = sites(x, y)
                resegmented[r['unit']] = sum(1 for s in moved_sites if s['still said nearby'])
                S['silent'] += [{'editions': ed, 'unit': r['unit'], **s}
                                for s in moved_sites if not s['still said nearby']]
            else:
                S['errors'].append(f"{r['unit']}: not composed: {x if isinstance(x, str) else y}")
        for s in ORDER:
            w = r['witnesses'].get(s)
            if not w:
                continue
            d = {'overlap': w['overlap'], 'overlap joined': w['overlap joined']}
            if w['overlap'] >= T:
                d.update(today=True, joined=True, **{'by today': 'as printed',
                                                     'by joined': 'as printed'})
            else:
                off = (ways.get('off') or {}).get('witnesses', {}).get(s) or {}
                on = (ways.get('on') or {}).get('witnesses', {}).get(s) or {}
                d.update(today=bool(off.get('collated')), joined=bool(on.get('collated')),
                         **{'by today': off.get('admitted by', 'discarded'),
                            'by joined': on.get('admitted by', 'discarded')})
                if 'collated' in off and 'collated' in on:
                    for way, whole in (('today', ways['off']), ('joined', ways['on'])):
                        x = whole['witnesses'][s]
                        d.update({f'{k} {way}': x.get(k, 0) if x['collated'] else 0
                                  for k in CLAIMED if k != 'entries'})
                        d[f'entries {way}'] = whole.get('entries', 0) if x['collated'] else 0
                else:
                    d['not collated'] = [way for way in WAYS
                                         if 'error' in (ways.get(way) or {})] \
                        or ['absent from the reading']
                if 'overlap' in off and off['overlap'] != w['overlap']:
                    S['mismatch with the gate'].append(
                        f"{r['unit']} {s}: measured {w['overlap']}, the gate set it aside at "
                        f"{off['overlap']}")
            info[s][r['unit']] = d
            f = {'unit': r['unit'], 'book': r['book'], 'edition': s,
                 'words of the unit': r.get('words of the unit'),
                 'words of the witness': w['words of the witness'],
                 'overlap': w['overlap'], 'overlap joined': w['overlap joined'],
                 'collated today': int(d['today']), 'collated joined': int(d['joined']),
                 'admitted by today': d['by today'], 'admitted by joined': d['by joined'],
                 'unavailable notes today': 0, 'seconds': r.get('seconds', '')}
            f.update({k: d.get(k, '') for k in FLAT})
            flat.append(f)
            pairs.append((f, (r['unit'], s)))

    entries_moved, claims_moved = _moved(S['moves']), _moved(S['displaces'])
    silent = collections.Counter(x['unit'] for x in S['silent'])
    changed = {(u, s) for s, its in info.items() for u, d in its.items() if d['today'] != d['joined']}
    unavailable = unavailable_today({u for u, _ in changed})
    for f, key in pairs:
        f['unavailable notes today'] = unavailable[key]
    for ed in ORDER:
        its = info.get(ed) or {}
        enters = {u: d for u, d in its.items() if not d['today'] and d['joined']}
        leaves = {u: d for u, d in its.items() if d['today'] and not d['joined']}
        for u, d in {**enters, **leaves}.items():
            d['unavailable notes today'] = unavailable[(u, ed)]
            d[ENTRIES] = dict(entries_moved.get(u) or {})
            d[CLAIMS] = dict(claims_moved.get(u) or {})
            d[RESEGMENTED] = resegmented[u]
            d[SILENT] = silent[u]
        S['editions'][ed] = {
            'units with its text': len(its),
            'collated': {way: sum(1 for d in its.values() if d[way]) for way in ('today', 'joined')},
            'admitted by': {way: dict(collections.Counter(d[f'by {way}'] for d in its.values())
                                      .most_common()) for way in ('today', 'joined')},
            'enters': enters, 'leaves': leaves,
            'stays out': {u: [d['overlap'], d['overlap joined']] for u, d in its.items()
                          if not d['today'] and not d['joined']},
            'not collated (an error, kept)': sorted(u for u, d in its.items() if 'not collated' in d)}
    S["Eᵉ's other admissions moved"] = sorted(
        f"{u}: {d['by today']} → {d['by joined']}" for u, d in (info.get('Ee') or {}).items()
        if d['by today'] != d['by joined']
        and not (d['by today'] == 'discarded' and d['by joined'] == 'divisions joined'))
    ce = sorted(S['editions'].get('Ce', {}).get('enters') or {})
    S['verdict'] = {
        'no witness leaves': not any(x['leaves'] for x in S['editions'].values()),
        'Cᵉ enters exactly the Paccanīya units of the Paṭṭhāna': ce == sorted(EXPECTED_CE),
        "Eᵉ's other admissions do not move": not S["Eᵉ's other admissions moved"],
        'the first pass and the gate agree': not S['mismatch with the gate'],
        'no error': not S['errors']}
    S['rows'] = flat
    return S


def report(S: dict, out: dict) -> None:
    """What was measured, per edition, and whether the switch can go on."""
    for ed in ORDER:
        x = S['editions'].get(ed)
        if not x:
            continue
        print(f"\n{SHOW[ed]}")
        print(f"  units with its text {x['units with its text']} · collated today "
              f"{x['collated']['today']} · with the divisions joined {x['collated']['joined']}")
        for way in NAMED.values():
            print(f"  admitted by, {way}: "
                  + ' · '.join(f'{k} {v}' for k, v in x['admitted by'][way].items()))
        for name, way in (('enters', 'joined'), ('leaves', 'today')):
            print(f"  {name} ({len(x[name])})")
            for u, d in sorted(x[name].items()):
                otros = d[ENTRIES]
                print(f"     {u}: {d['overlap']} → {d['overlap joined']} · {ed}:unavailable today "
                      f"{d['unavailable notes today']} · readings {d.get('readings ' + way, 0)} · "
                      f"omissions {d.get('omissions ' + way, 0)} · abbreviations "
                      f"{d.get('abbreviations ' + way, 0)} · concord {d.get('concord ' + way, 0)} · "
                      f"entries {d.get('entries ' + way, 0)} · other editions: entries moved "
                      f"-{otros.get('-', 0)} +{otros.get('+', 0)}, composed claims "
                      f"-{d[CLAIMS].get('-', 0)} +{d[CLAIMS].get('+', 0)}, sites re-segmented "
                      f"{d[RESEGMENTED]}, left silent {d[SILENT]}")
        print(f"  stays out ({len(x['stays out'])}): "
              + ', '.join(f'{u} ({a} → {b})' for u, (a, b) in sorted(x['stays out'].items())))
        if x['not collated (an error, kept)']:
            print(f"  not collated (an error, kept): {x['not collated (an error, kept)']}")
    print()
    for k, ok in S['verdict'].items():
        print(f"  {'YES' if ok else 'NO'} · {k}")
    if S['silent']:
        again = sum(1 for x in S['silent'] if x['said within 40 words'])
        print(f"\nthe other editions stop speaking of {len(S['silent'])} sites, {again} of them "
              f"said again within {FAR} words: {out['gate_divisions_silent.tsv']}")
    moved = S["Eᵉ's other admissions moved"]
    if moved:
        print(f"\nthe other admissions of Eᵉ moved ({len(moved)}): {moved[:20]}")
    if S['mismatch with the gate']:
        print(f"\nthe first pass and the gate disagree ({len(S['mismatch with the gate'])}): "
              f"{S['mismatch with the gate'][:20]}")
    if S['errors']:
        print(f"\nerrors ({len(S['errors'])}): {S['errors'][:20]}")
    print(f"\n{out['gate_divisions.tsv']} ({len(S['rows'])} rows) · "
          f"{out['gate_divisions_summary.json']} · {S['seconds']} s")


def _table(path: str, columns: list, rows: list) -> None:
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, columns, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def table_sha256() -> str:
    """The fingerprint of the table the measurement read —its rows, as the engine loads them—:
    the summary says which table it was."""
    rows = _collate()._units()
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False,
                                     default=str).encode()).hexdigest()[:16]


def run(processes: int = None, only: list = None) -> dict:
    """Measure every unit, write the tables and the summary, print them."""
    out = outputs(only)
    jobs = read_units(only)
    processes = processes or min(3, os.cpu_count() or 1)
    t0 = time.time()

    def _progress(found):
        for n, r in enumerate(found, 1):               # the run is long: say where it is
            if n % 500 == 0:
                print(f'  {n} of {len(jobs)} units · {round(time.time() - t0)} s',
                      file=sys.stderr, flush=True)
            yield r

    if processes > 1:
        with multiprocessing.get_context('fork').Pool(processes) as pool:
            rows = list(_progress(pool.imap_unordered(one, jobs, chunksize=4)))
    else:
        rows = list(_progress(map(one, jobs)))
    rows.sort(key=lambda r: (r['book'], r['unit']))
    S = summarize(rows)
    S.update(date=time.strftime('%Y-%m-%d %H:%M'), seconds=round(time.time() - t0),
             processes=processes, units=len(jobs), **{'table sha256': table_sha256()})
    os.makedirs(OUT_DIR, exist_ok=True)
    _table(out['gate_divisions.tsv'], COLUMNS, S['rows'])
    _table(out['gate_divisions_moves.tsv'], MOVE_COLUMNS, S['moves'])
    _table(out['gate_divisions_displaces.tsv'], DISPLACE_COLUMNS, S['displaces'])
    _table(out['gate_divisions_silent.tsv'], SILENT_COLUMNS, S['silent'])
    report(S, out)
    del S['rows']
    S["other editions' sites left silent"] = len(S.pop('silent'))
    with open(out['gate_divisions_summary.json'], 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, default=str)
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--procesos', type=int, help='worker processes (default: 3 or the cores)')
    parser.add_argument('--unidades', nargs='+', help='only these units (default: every unit read)')
    a = parser.parse_args(argv)
    run(a.procesos, a.unidades)
    return 0


if __name__ == '__main__':
    sys.exit(main())
