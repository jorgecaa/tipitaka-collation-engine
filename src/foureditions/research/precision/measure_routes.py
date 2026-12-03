"""Phase 0b of docs/planes/PLAN-ediciones-sin-decir.md: why a confirmation route does not carry a claim.

A claim enters the XML only if two of the three routes (`verify.caminos`: `letras`, `orden`,
`general`) reconstruct it from the page it cites. The claims that stay at that door are read
here on an **unfiltered XML** —a generation apart, `colacionada.py --todos --sin-filtrar`,
where every claim is written that the collation composed and passed the score—, each with what
`verify.why` found:

- which routes carry it and, of those that do not, why: a reason to count by, and the numbers
  behind it;
- what the plan's phase 2 would do with it (`candidates`): the order route judging the claim
  alone, with the lemma's neighbours sought 4 and 20 base words away; and the letters route
  with one neighbour, where the reading is unique on the page and is no particle;
- whether another edition of the same note says the same (`twin`): the cells the plan counts
  apart (its phase 3).

Since phase 2 was programmed, each claim at the door is also judged by `verify.caminos` with the
candidates' switches on, way by way (`CONFIGS`: the code that will run when a way is on), and
the count is checked against what the diagnosis foresaw from the same page. It is the second
of the plan's three measurements for phase 2 (the corpus); a sample of what each way brings in
is written to be read (`routes_sample.tsv`).

With `--contraste`, the third: what the external contrasts say (`abroad`) of the Cᵉ and Eᵉ
claims at the door —those a way brings in, those none does— and of a sample of the claims that
pass today: Cᵉ against tipitaka.lk's BJT ↔ CST links, Eᵉ against the digital copy at the word
address the XML writes. Neither knows the verification.

What carries a claim is no measure of its truth. The candidates are counted here and measured
in phase 2, against fabricated truth, the corpus and the external contrast.

Reads the XML through `verify.claims` —the unfiltered generation's, while `FOUREDITIONS_SALIDAS`
names it— and the published review report, to see that both read the same claims at the door.
Decides nothing and writes nothing of the edition. **Named `measure_`** to stay outside the
collation fingerprint.

    FOUREDITIONS_SALIDAS=<unfiltered generation> python -m foureditions.research.precision.measure_routes [--procesos N] [--sin-muestra] [--contraste]

Writes `research/precision/routes.tsv` (one row per textual claim at the door of the routes:
fewer than two carry it, or there was nothing to reconstruct it from),
`routes_summary.json` and `routes_sample.tsv` (a sample of what each way brings in, to be
read), and prints the tables.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import csv
import json
import multiprocessing
import os
import random
import sys
import time

from foureditions.config.runtime import workspace_root

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
OUT = os.path.join(OUT_DIR, 'routes.tsv')
SUMMARY = os.path.join(OUT_DIR, 'routes_summary.json')
SAMPLE_OUT = os.path.join(OUT_DIR, 'routes_sample.tsv')
EDITIONS = ('Ce', 'Ee', 'Ke', 'Se', 'Ms')
CLASSES = ('lectura', 'omisión', 'adición (inserts X)')
ROUTES = ('letras', 'orden', 'general')
NO_EVIDENCE = 'sin evidencia'
#: letters below which a reading is taken for a particle (`ca`, `pi`, `kadā`…): it keeps
#: demanding both neighbours
SPARE = 5
#: what each candidate adds, read from what the routes said; and the route each one strengthens
ONE_A, ONE_S, GAVE, ALL4, ALL20 = ('letras: anterior + lectura', 'letras: lectura + siguiente',
                                   'orden rindió', 'orden toda a 4', 'orden toda a 20')
CANDIDATES = (ONE_A, ONE_S, GAVE, ALL4, ALL20)
ROUTE_OF = {ONE_A: 'letras', ONE_S: 'letras', GAVE: 'orden', ALL4: 'orden', ALL20: 'orden'}
#: the ways of taking them, those of the bench of fabricated truth (`measure_truth.WAYS`)
LETRAS, ANTE, POST, RENDIDA, TODA4, TODA20, AMBOS, AMBOS_S = (
    'letras-1', 'letras-ante', 'letras-post', 'orden-rindió', 'orden-toda-4', 'orden-toda-20',
    'ambos', 'ambos-post')
WAYS = (LETRAS, ANTE, POST, RENDIDA, TODA4, TODA20, AMBOS, AMBOS_S)
TAKEN = {LETRAS: (ONE_A, ONE_S), ANTE: (ONE_A,), POST: (ONE_S,), RENDIDA: (GAVE,), TODA4: (ALL4,),
         TODA20: (ALL20,), AMBOS: (ONE_A, ONE_S, ALL20), AMBOS_S: (ONE_S, ALL20)}
#: the switches of `verify` each way turns on: what will run when the way is on. A string names
#: a constant of `verify`; a one-item tuple, the value itself
SWITCHES = ('ONE_NEIGHBOUR', 'NEIGHBOUR_SIDE', 'ORDER_ALONE', 'ORDER_OVER_NO', 'ORDER_REACH')
CONFIGS = {
    LETRAS: {'ONE_NEIGHBOUR': True, 'NEIGHBOUR_SIDE': ('both',)},
    ANTE: {'ONE_NEIGHBOUR': True, 'NEIGHBOUR_SIDE': ('ante',)},
    POST: {'ONE_NEIGHBOUR': True, 'NEIGHBOUR_SIDE': ('post',)},
    RENDIDA: {'ORDER_ALONE': True},
    TODA4: {'ORDER_ALONE': True, 'ORDER_OVER_NO': True, 'ORDER_REACH': 'NEIGHBORS'},
    TODA20: {'ORDER_ALONE': True, 'ORDER_OVER_NO': True},
    AMBOS: {'ONE_NEIGHBOUR': True, 'NEIGHBOUR_SIDE': ('both',), 'ORDER_ALONE': True,
            'ORDER_OVER_NO': True},
    AMBOS_S: {'ONE_NEIGHBOUR': True, 'NEIGHBOUR_SIDE': ('post',), 'ORDER_ALONE': True,
              'ORDER_OVER_NO': True},
}
#: the candidates off: how the routes read before them, whoever is on by default (`OFF`)
OFF = {'ONE_NEIGHBOUR': False, 'ORDER_ALONE': False, 'ORDER_OVER_NO': False}
#: how many claims each way brings in go to the sample, and the seed of the draw
SAMPLE, SEED = 40, 20261125
#: the external contrasts (`--contraste`): of the claims that pass today, one in every
#: `TODAY_EVERY` is contrasted, to compare with; the verdicts each contrast gives, and which
#: of them agree with our claim
TODAY_EVERY = 300
JUDGED = {'Ce': ('same', 'partly', 'other reading', 'no difference there', 'no counterpart', 'other place'),
          'Ee': ('match', 'no match')}
GOOD = {'same', 'match'}
_CONTRAST = {'on': False}
SAMPLE_COLUMNS = ['way', 'archivo', 'unit', 'nota', 'edition', 'pagina', 'clase', 'lema', 'lectura',
                  'lleva hoy', 'vri', 'testigo', 'letras en la página']
COLUMNS = ['archivo', 'unit', 'book', 'nota', 'edition', 'clase', 'lema', 'lectura', 'dentro',
           'letras', 'orden', 'general', 'lleva', 'falta', 'por letras', 'por orden',
           'por general', 'palabras', 'letras de la lectura', 'sola', 'con_ant', 'con_sig',
           'frase', 'trae', 'hueco', 'c4', 'c20', 'lejos', 'entre', 'region',
           'ajuste', 'base', 'twin', 'candidatos', 'alcanza', *[f'con {w}' for w in WAYS]]
_OF_FILE: dict = {}              # the claims of each file: the children inherit them through `fork`
_BOOKS: dict = {}


# ─────────────────────────────────────────────── one claim
def diagnose(p: dict) -> dict:
    """What the routes say of a textual claim and why: `verify.caminos` (which, with
    `verify.DIAGNOSE`, leaves `verify.why` in the claim), and where the claim is."""
    from foureditions.verification import verify as ve
    r = ve.caminos(p)
    try:
        d = p.pop('_porque', None) or ve.why(p, r)
    except Exception as x:                              # kept: it is also a result
        d = {'lleva': NO_EVIDENCE, 'falta': f'error: {x!r}'}
    n = ve._lemma(p['texto'], p['clase'], p['_antes'])
    row = {'archivo': p['archivo'], 'unit': p['unidad'], 'nota': p['nota'],
           'edition': p['edicion'], 'clase': p['clase'],
           'lema': ' '.join(p['_antes'][len(p['_antes']) - n:]) if n else '',
           'lectura': p.get('lectura') or ve._reading(p['clausula']), 'dentro': p.get('dentro'),
           'lleva': d.get('lleva'), 'falta': d.get('falta')}
    for c in ROUTES:
        row[c] = r[c] if r and d.get('lleva') != NO_EVIDENCE else None
        row[f'por {c}'] = d.get(c)
    row.update({k: v for k, v in d.items() if k not in ROUTES + ('lleva', 'falta')})
    return row


def carried_now(row: dict):
    """How many routes carry the claim today; `None` with nothing to reconstruct it from."""
    if row.get('lleva') == NO_EVIDENCE:
        return None
    return sum(1 for c in ROUTES if row[c] is True)


def candidates(row: dict) -> list:
    """The candidates of phase 2 that would carry the claim —each only where its route does not
    carry it already: they are additive, and never undo a route's yes."""
    if carried_now(row) is None:
        return []
    out = []
    if row['orden'] is not True:
        c4, c20 = row.get('c4'), row.get('c20')
        if c4 is None and c20 is True:
            out.append(GAVE)               # the route gave up: carried with the neighbours at 20
        if c4 is True:
            out += [ALL4, ALL20]           # over a decided no: at 4, and at 20
        elif c20 is True:
            out.append(ALL20)
    if row['letras'] is not True and row['clase'] != 'omisión' and row.get('letras de la lectura', 0) >= SPARE:
        if row.get('con_ant') == 1:
            out.append(ONE_A)                # «previous + reading» once on the page
        if row.get('con_sig') == 1:
            out.append(ONE_S)                # «reading + next» once on the page
    return out


def carried(row: dict, allowed: tuple = CANDIDATES) -> int:
    """How many routes carry the claim once the candidates in `allowed` are added."""
    return (carried_now(row) or 0) + len({ROUTE_OF[k] for k in candidates(row) if k in allowed})


@contextlib.contextmanager
def switched(on: dict):
    """With the switches of `verify` set as `on` (`{'ONE_NEIGHBOUR': True}`…; a string names a
    constant of `verify`, a one-item tuple gives the value), then as they were."""
    from foureditions.verification import verify as ve
    was = {k: getattr(ve, k) for k in SWITCHES}
    try:
        for k, v in on.items():
            setattr(ve, k, v[0] if isinstance(v, tuple) else getattr(ve, v) if isinstance(v, str) else v)
        yield
    finally:
        for k, v in was.items():
            setattr(ve, k, v)


def with_the_code(p: dict) -> dict:
    """`{way: how many routes carry the claim}`: `verify.caminos` with the switches each way
    turns on (`CONFIGS`): the code that will run when the way is on."""
    from foureditions.verification import verify as ve
    out = {}
    for way, on in CONFIGS.items():
        with switched(on):
            r = ve.caminos(p)
        out[way] = sum(1 for c in ROUTES if r and r[c] is True)
    return out


def _twins(rows: list) -> None:
    """Say of each claim which other editions of its note say the same (`twin`)."""
    from foureditions.verification import verify as ve

    def key(x):
        return (x['unit'], x['nota'], x.get('dentro'), x['clase'], ve.letters(x['lectura']))
    same = collections.defaultdict(set)
    for x in rows:
        same[key(x)].add(x['edition'])
    for x in rows:
        x['twin'] = ' '.join(sorted(same[key(x)] - {x['edition']}))


def _file_rows(file: str) -> tuple:
    """In a child: `[(edition, class, routes that carry, twin?)]` of every textual claim of
    the file (`None` where there was nothing to reconstruct them from), and the rows kept
    (`keep`)."""
    from foureditions.verification import verify as ve
    rows = []
    for p in _OF_FILE[file]:
        if p['aparato'] or p['clase'] not in ve.TEXT_CLASSES:
            continue
        row = diagnose(p)
        row['book'] = _BOOKS.get(p['unidad']) or (p['unidad'] or '').split()[0]
        rows.append((row, p))
    _twins([x for x, _ in rows])
    tallies = [(x['edition'], x['clase'], carried_now(x), bool(x['twin'])) for x, _ in rows]
    kept = []
    for x, p in rows:
        if not keep(x):
            continue
        x['candidatos'] = ' '.join(candidates(x))
        x['alcanza'] = carried(x)
        if carried_now(x) is not None:
            x['con'] = with_the_code(p)            # the code that will run, way by way
            x.update({f'con {w}': n for w, n in x['con'].items()})
            if _CONTRAST['on'] and x['edition'] in JUDGED:
                x['fuera'] = abroad(p)             # what the external contrasts say
        kept.append(x)
    # with `--contraste`: a sample of the claims that pass today, to compare with
    today = [{'unit': p['unidad'], 'nota': p['nota'], 'edition': p['edicion'], 'fuera': abroad(p)}
             for x, p in rows if _CONTRAST['on'] and carried_now(x) is not None and carried_now(x) >= 2
             and x['edition'] in JUDGED and p['_wi'] % TODAY_EVERY == 11]
    return tallies, kept, today


def keep(row: dict) -> bool:
    """Whether a row stays in `routes.tsv`: the claim is at the door of the routes —fewer than
    two carry it, or there was nothing to reconstruct it from."""
    return carried_now(row) is None or carried_now(row) < 2


def abroad(c: dict) -> str:
    """What the external contrasts say of a claim, which know nothing of the verification: Cᵉ
    against tipitaka.lk's BJT ↔ CST links (`cst_links.contrast_claim`: another program's
    siting of the differences), Eᵉ against the digital copy at the word address the XML writes
    (`copy_check.check_at`). `''` of another witness."""
    from foureditions.research.precision import copy_check, cst_links
    try:
        if c['edicion'] == 'Ce':
            return str(cst_links.contrast_claim(c)['verdict'])
        if c['edicion'] == 'Ee':
            original, copy_check._claim = copy_check._claim, lambda *a: [c]
            try:
                return str(copy_check.check_at({'key': '', 'stratum': '', 'witness': 'Ee',
                                                'unit': c['unidad'], 'note': c['nota']})['verdict'])
            finally:
                copy_check._claim = original
    except Exception as x:                     # kept: what could not be read is also a result
        return f'error: {type(x).__name__}'
    return ''


def contrast(rows: list, today: list) -> dict:
    """The external contrasts on the claims at the door, by what the ways do with them —a way
    brings a claim in, none does—, and on the claims sampled among those that pass today.
    `good`: the verdicts that agree with our claim (`GOOD`); `judged`: those the contrast
    decided, `JUDGED`."""
    S = {}
    for sig in JUDGED:
        door = [x for x in rows if x['edition'] == sig and 'con' in x and carried_now(x) is not None
                and carried_now(x) < 2]
        groups = {(w, True): [x for x in door if x['con'][w] >= 2] for w in WAYS}
        groups[('ninguna', False)] = [x for x in door if all(x['con'][w] < 2 for w in WAYS)]
        groups[('pasa hoy', None)] = [x for x in today if x['edition'] == sig]
        S[sig] = {}
        for (w, brings), rs in groups.items():
            judged = [x for x in rs if x['fuera'] in JUDGED[sig]]
            S[sig][f'entra · {w}' if brings else w] = {
                'n': len(rs), 'judged': len(judged), 'good': sum(1 for x in judged if x['fuera'] in GOOD),
                **dict(collections.Counter(x['fuera'] for x in rs).most_common())}
        _table(f'{sig}: what the external contrast says of the claims at the door, by what the ways do with them',
               ['group', 'claims', 'judged', 'agrees', '%'] + list(JUDGED[sig]),
               [[g, d['n'], d['judged'], d['good'], _pct(d['good'], d['judged'])]
                + [d.get(v, 0) for v in JUDGED[sig]] for g, d in S[sig].items()])
    return S


def _pct(x: int, n: int) -> str:
    return f'{100 * x / n:.1f}' if n else ''


# ─────────────────────────────────────────────── the tables
def _table(title: str, head: list, rows: list) -> None:
    print(f'\n{title}')
    print('  ' + '  '.join(f'{h:<{max(10, len(h)) if i else len(h)}}' for i, h in enumerate(head)))
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            c = str(c)
            cells.append(c if not i else f'{c:>{max(10, len(str(head[i])))}}')
        print('  ' + '  '.join(cells))


BREAK = ('lectura', 'omisión', 'adición', 'total', *EDITIONS)


def _break(counter: dict) -> list:
    """Of a `Counter` keyed `(edition, class)`: by class, the total, and by edition."""
    return ([sum(n for (e, k), n in counter.items() if k == c) for c in CLASSES]
            + [sum(counter.values())]
            + [sum(n for (e, k), n in counter.items() if e == ed) for ed in EDITIONS])


def _named(counter: dict) -> dict:
    """`{'Ce lectura': n}` of a `Counter` keyed `(edition, class)`, largest first."""
    return {f'{e} {k}': n for (e, k), n in sorted(counter.items(), key=lambda kv: -kv[1])}


def summarize(tallies: list, rows: list) -> dict:
    """The tables: what carries the claims, why a route does not, what the candidates would do,
    and the twins. `tallies`: `[(edition, class, routes that carry or None, twin?)]` of every
    textual claim; `rows`: those kept (`keep`)."""
    S = {}

    # 1. what carries them
    told = collections.defaultdict(collections.Counter)
    for edition, clase, n, twin in tallies:
        told[(edition, clase)]['claims'] += 1
        told[(edition, clase)]['sin evidencia' if n is None else f'{n} rutas'] += 1
    total = collections.Counter()
    for c in told.values():
        total.update(c)
    S['what carries them'] = {' '.join(k): dict(c) for k, c in sorted(told.items())}
    S['all'] = dict(total)
    _table('Textual claims of the XML read, by the routes that carry them',
           ['routes', 'claims'], [['claims', total['claims']]] + [[k, total[k]] for k in
                                                                 ('3 rutas', '2 rutas', '1 rutas', '0 rutas', 'sin evidencia')])
    _table('The same, by edition and class',
           ['edition', 'class', 'claims', '3', '2', '1', '0', 'sin evid.'],
           [[e, k, c['claims'], c['3 rutas'], c['2 rutas'], c['1 rutas'], c['0 rutas'], c['sin evidencia']]
            for (e, k), c in sorted(told.items())])

    short = [x for x in rows if carried_now(x) is not None and carried_now(x) < 2]
    none = [x for x in rows if carried_now(x) is None]
    # 2. which route when only one
    alone = collections.Counter((x['edition'], x['clase']) for x in short if carried_now(x) == 1)
    by_route = collections.defaultdict(collections.Counter)
    for x in short:
        if carried_now(x) == 1:
            by_route[(x['edition'], x['clase'])][next(c for c in ROUTES if x[c] is True)] += 1
    S['one route alone'] = {' '.join(k): dict(c) for k, c in sorted(by_route.items())}
    _table(f'Claims that one route alone carries ({sum(alone.values())}): which route',
           ['edition', 'class', 'letras', 'orden', 'general'],
           [[e, k, c['letras'], c['orden'], c['general']] for (e, k), c in sorted(by_route.items())]
           + [['all', '', *(sum(c[r] for c in by_route.values()) for r in ROUTES)]])
    S['without evidence'] = dict(collections.Counter(x.get('falta') for x in none).most_common())
    _table(f'Claims with nothing to reconstruct them from ({len(none)})', ['what is missing', 'claims'],
           [[k, v] for k, v in S['without evidence'].items()])
    _table('Claims that no route carries, by edition and class',
           ['edition', 'class', 'claims'], [[k, v] for k, v in _named(
               collections.Counter((x['edition'], x['clase']) for x in short if carried_now(x) == 0)).items()][:12])

    # 3. why each route does not carry
    S['why'] = {}
    for c in ROUTES:
        why = collections.defaultdict(collections.Counter)
        for x in short:
            if x[c] is not True:
                why[x.get(f'por {c}') or 'sin motivo'][(x['edition'], x['clase'])] += 1
        S['why'][c] = {str(k): {'total': sum(v.values()), 'by edition and class': _named(v)}
                       for k, v in sorted(why.items(), key=lambda kv: -sum(kv[1].values()))}
        _table(f'Why `{c}` does not carry the claim ({sum(sum(v.values()) for v in why.values())} claims)',
               ['reason', *BREAK],
               [[k, *_break(v)] for k, v in sorted(why.items(), key=lambda kv: -sum(kv[1].values()))])

    # 4. the candidates: what the diagnosis foresaw from the page (`candidates`), and what the
    #    code that will run says of the same claims (`with_the_code`)
    S['fewer than two'] = len(short)
    would = collections.defaultdict(collections.Counter)
    reach = collections.defaultdict(collections.Counter)
    real = collections.defaultdict(collections.Counter)
    seen = collections.Counter()
    for x in short:
        for k in candidates(x):
            would[k][(x['edition'], x['clase'])] += 1
        for w in WAYS:
            if carried(x, TAKEN[w]) >= 2:
                reach[w][(x['edition'], x['clase'])] += 1
            if 'con' in x:
                seen[w] += 1
                if x['con'][w] >= 2:
                    real[w][(x['edition'], x['clase'])] += 1
    S['candidates would carry'] = {k: {'total': sum(would[k].values()), 'by edition and class': _named(would[k])}
                                   for k in CANDIDATES}
    S['reach two with'] = {w: {'total': sum(reach[w].values()), 'by edition and class': _named(reach[w])}
                           for w in WAYS}
    _table(f'The candidates of phase 2 on the {len(short)} claims that fewer than two routes carry: '
           'which would carry them', ['candidate', *BREAK],
           [[k, *_break(would[k])] for k in CANDIDATES])
    _table('How many of them reach two routes, as the diagnosis foresaw', ['way', *BREAK],
           [[w, *_break(reach[w])] for w in WAYS])
    if seen:
        S['reach two with the code'] = {w: {'total': sum(real[w].values()), 'by edition and class': _named(real[w]),
                                            'judged': seen[w],
                                            'unlike the diagnosis': sum(
                                                (carried(x, TAKEN[w]) >= 2) != (x['con'][w] >= 2)
                                                for x in short if 'con' in x)}
                                        for w in WAYS}
        _table('How many of them reach two routes with the code that will run (`caminos` with the '
               'switches on)', ['way', *BREAK, 'unlike the diagnosis'],
               [[w, *_break(real[w]), S['reach two with the code'][w]['unlike the diagnosis']] for w in WAYS])

    # 5. the twins: every one is counted from `tallies`; those at the door are in `rows`
    by_routes = collections.Counter(str(n) for _, _, n, twin in tallies if twin)
    at_door = [x for x in short if x.get('twin')]
    S['twins'] = {
        'claims': sum(by_routes.values()),
        'by routes that carry': dict(by_routes.most_common()),
        'fewer than two': len(at_door),
        'of them, by edition and class': _named(collections.Counter((x['edition'], x['clase']) for x in at_door)),
        'of them, reaching two with every candidate': sum(1 for x in at_door if carried(x) >= 2)}
    _table('Claims of which another edition of the note says the same (twins)',
           ['routes that carry', 'claims', 'of them: fewer than two, reaching two with every candidate'],
           [[k, v, sum(1 for x in at_door if k == str(carried_now(x)) and carried(x) >= 2)]
            for k, v in S['twins']['by routes that carry'].items()])
    return S


# ─────────────────────────────────────────────── the corpus
def _bin(files: list) -> list:
    return [_file_rows(f) for f in files]


def published(xml_dir: str = None) -> tuple:
    """The published review report (`REVISION-MANUAL.tsv`), for the crossing: `Counter` by
    edition, class and cause, and the `(unit, edition, lemma)` of the rows the routes set aside."""
    from foureditions.config.runtime import project_path
    from foureditions.research.precision import measure_unsaid as u
    path = os.path.join(xml_dir or project_path('tipitaka-collated'), 'REVISION-MANUAL.tsv')
    index, _ = u.manual(path)
    out, aside = collections.Counter(), set()
    for (unit, edition, lemma), rs in index.items():
        for r in rs:
            cause = u.cause(r['Por qué'])
            out[(edition, r['Clase de afirmación'], cause)] += 1
            if cause == 'routes':
                aside.add((unit, edition, lemma))
    return out, aside


def drawn(rows: list) -> dict:
    """`{way: rows}`: the claims at the door that a way brings in (`con`), `SAMPLE` of them
    drawn at random with `SEED`, the same on every run."""
    rng = random.Random(SEED)
    out = {}
    for w in WAYS:
        got = [x for x in rows if carried_now(x) is not None and carried_now(x) < 2
               and x.get('con', {}).get(w, 0) >= 2]
        rng.shuffle(got)
        out[w] = got[:SAMPLE]
    return out


def _site(p: dict) -> tuple:
    """`(page, the VRI's words around the lemma, the witness's words around its aligned place —
    between ⌈ ⌉ what lies between the lemma's aligned neighbours—, the witness's letters around
    the reading)` of a claim: what is needed to read it at its site."""
    from foureditions.verification import verify as ve
    sig = p['edicion']
    ref = p['referencias'].get(sig) or ''
    chain, _, _, T = ve._page(sig, p['nikaya'], p['unidad'], ref) if ref else ('', (), '', ())
    Bp, ia, ip = ve.tramo(p)
    n = ve._lemma(p['texto'], p['clase'], p['_antes'])
    lema = ' '.join(p['_antes'][len(p['_antes']) - n:]) if n else ''
    vri = ' '.join(Bp[max(0, ia - 8):ia]) + ' [' + lema + '] ' + ' '.join(Bp[ip:ip + 8])
    if not T:
        return ref, vri, '', ''
    B = [ve.letters(w) for w in Bp]
    mapa = ve._mapping(tuple(B), tuple(ve.letters(w) for w in T))
    left = next((i for i in range(ia - 1, max(-1, ia - 1 - ve.FAR), -1) if i in mapa), None)
    right = next((i for i in range(ip, min(len(B), ip + ve.FAR)) if i in mapa), None)
    if left is None or right is None:
        j = int(ia * len(T) / max(1, len(B)))
        wit = ' '.join(T[max(0, j - 15):j + 15])
    else:
        wit = (' '.join(T[max(0, mapa[left] - 10):mapa[left] + 1]) + ' ⌈'
               + ' '.join(T[mapa[left] + 1:mapa[right]]) + '⌉ '
               + ' '.join(T[mapa[right] + 1:mapa[right] + 9]))
    said = ve.letters(p.get('lectura') or ve._reading(p['clausula']))
    at = chain.find(said) if said else chain.find(''.join(B[ia - 1:ip + 1]))
    letras = chain[max(0, at - 40):at + len(said) + 40] if at >= 0 else ''
    return ref, vri, wit, letras


def _key(p: dict) -> tuple:
    """What finds a claim again from its row."""
    from foureditions.verification import verify as ve
    return (p['archivo'], p['unidad'], p['nota'], p['edicion'], p['clase'],
            str(p.get('lectura') or ve._reading(p['clausula'])))


def write_sample(drawn_: dict, index: dict, path: str = None) -> dict:
    """`routes_sample.tsv`: for each way, the claims drawn, with their site to read them. A
    claim that cannot be found again is said, not invented. Returns `{way: rows written}`."""
    out, told = [], collections.Counter()
    for way, rs in sorted(drawn_.items()):
        for x in rs:
            p = index.get(_key_of_row(x))
            if p is None:
                told[way + ': claim not found again'] += 1
                continue
            page, vri, wit, letras = _site(p)
            out.append({'way': way, 'archivo': x['archivo'], 'unit': x['unit'], 'nota': x['nota'],
                        'edition': x['edition'], 'pagina': page, 'clase': x['clase'],
                        'lema': x['lema'], 'lectura': x['lectura'], 'lleva hoy': x['lleva'],
                        'vri': vri, 'testigo': wit, 'letras en la página': letras})
    path = path or SAMPLE_OUT
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, SAMPLE_COLUMNS, delimiter='\t', lineterminator='\n',
                           extrasaction='ignore')
        w.writeheader()
        w.writerows(out)
    print(f'\n{path}: ' + ' · '.join(f'{way} {len(rs)}' for way, rs in sorted(drawn_.items()))
          + (f' · not found again: {dict(told)}' if told else ''))
    return {'path': path, 'rows': len(out), **({'not found again': dict(told)} if told else {})}


def _key_of_row(x: dict) -> tuple:
    return (x['archivo'], x['unit'], x['nota'], x['edition'], x['clase'], str(x['lectura']))


def run(processes: int = None, xml_dir: str = None, sample: bool = True, outside: bool = False,
        out_dir: str = None) -> dict:
    """Diagnose every textual claim of the XML, write `routes.tsv` and `routes_summary.json`,
    and the sample (`routes_sample.tsv`) unless `sample` is false; print the tables. `xml_dir`:
    the unfiltered generation's XML (default: the one `FOUREDITIONS_SALIDAS` names, as `verify`
    reads it). With `outside`, the external contrasts too (`abroad`). `out_dir`: where to write
    (default `research/precision`). On the PUBLISHED XML, with the candidates off, no claim can
    be at the door: that is the guarantee that nothing published is lost (`--garantia`)."""
    from foureditions.alignment import collate as co
    from foureditions.apparatus import xml_notes
    from foureditions.verification import verify as ve
    saved, xml_notes.XML = xml_notes.XML, xml_dir or xml_notes.XML
    was, ve.DIAGNOSE = ve.DIAGNOSE, True
    tallies, rows, index, today, t0 = [], [], {}, [], time.time()
    _CONTRAST['on'] = outside
    try:
        population = ve.claims()
        # the complete readings of the sidecar beside that XML, where the XML omits them
        sidecar = os.path.join(os.path.dirname(os.path.normpath(xml_notes.XML)), 'informes',
                               'notas-del-xml.json')
        ve.put_readings(population, ve._notes() if os.path.exists(sidecar) else {})
        for p in population:
            if not p['aparato'] and p['clase'] in ve.TEXT_CLASSES:
                _OF_FILE.setdefault(p['archivo'], []).append(p)
                index[_key(p)] = p
        _BOOKS.update({u['id']: u.get('book') or u['id'].split()[0] for u in co._units()})
        files = sorted(_OF_FILE)
        cores = min(len(files), ve.CORES or ve._env_cores() or (os.cpu_count() or 1), ve._cores_that_fit())
        processes = min(processes or cores, cores)
        # with the candidates off, what the routes carry today is what they carried before them;
        # the children (forked here) inherit it, and `with_the_code` sets each way on its own
        with switched(OFF):
            if processes > 1:
                with multiprocessing.get_context('fork').Pool(processes) as pool:
                    done = pool.map(_bin, ve._bins(files, {f: len(_OF_FILE[f]) for f in files}, processes))
                parts = [x for part in done for x in part]
            else:
                parts = [_file_rows(f) for f in files]
        for tallies_, rows_, today_ in parts:
            tallies.extend(tallies_)
            rows.extend(rows_)
            today.extend(today_)
    finally:
        xml_notes.XML, ve.DIAGNOSE = saved, was
        _OF_FILE.clear()
        _CONTRAST['on'] = False
    rows = [x for x in rows if keep(x)]
    rows.sort(key=lambda x: (x['archivo'], x['unit'] or '', x['nota'], x['edition']))
    out_dir = out_dir or OUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    tsv = os.path.join(out_dir, os.path.basename(OUT))      # the rows first: they took the time
    with open(tsv, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    S = summarize(tallies, rows)
    if sample and any('con' in x for x in rows):
        S['sample'] = write_sample(drawn(rows), index, os.path.join(out_dir, os.path.basename(SAMPLE_OUT)))
    if today:
        S['external contrast'] = contrast(rows, today)
    # the published report beside this reading: the same claims at the door of the routes
    pub, aside = published()
    S['published report'] = {' '.join(k): v for k, v in sorted(pub.items())}
    S['crossing'] = crossing(pub, aside, tallies, rows)
    S.update(xml=xml_notes.XML, seconds=round(time.time() - t0))
    S['rows kept'] = len(rows)
    summary = os.path.join(out_dir, os.path.basename(SUMMARY))
    with open(summary, 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, default=str)
    print(f'\n{S["rows kept"]} rows kept · {summary} · {S["seconds"]} s')
    return S


def crossing(pub: dict, aside: set, tallies: list, rows: list) -> dict:
    """The published review report beside this reading. Of the rows it says the routes set
    aside (`pub`: by edition, class and cause), how many are read here as claims that fewer
    than two routes carry, sought by unit, edition and lemma (`aside`): both readings must
    be of the same claims."""
    seen = {(x['unit'], x['edition'], x['lema']) for x in rows
            if carried_now(x) is not None and carried_now(x) < 2}
    at_door = collections.Counter((e, k) for e, k, n, twin in tallies if n is not None and n < 2)
    was = {(e, k): v for (e, k, c), v in pub.items() if c == 'routes'}
    S = {'rows the routes set aside': sum(was.values()),
         'their (unit, edition, lemma)': len(aside), 'of them, read here at the door': len(aside & seen)}
    _table('The published review report beside this reading: claims the routes set aside',
           ['edition', 'class', 'published', 'read here'],
           [[e, k, was[(e, k)], at_door[(e, k)]] for e, k in sorted(was)]
           + [['all', '', sum(was.values()), sum(at_door.values())]])
    print(f"Of the published report's {S['rows the routes set aside']} rows set aside by the routes, "
          f"{S['of them, read here at the door']} of {S['their (unit, edition, lemma)']} (unit, edition, "
          'lemma) are read here as claims that fewer than two routes carry.')
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--procesos', type=int, help='worker processes (default: the cores that fit)')
    parser.add_argument('--xml', help='the folder of the unfiltered XML (default: the one '
                                     'FOUREDITIONS_SALIDAS names)')
    parser.add_argument('--sin-muestra', action='store_true', help='do not write the sample')
    parser.add_argument('--contraste', action='store_true',
                        help='and what the external contrasts say of the claims at the door')
    parser.add_argument('--salidas', help='folder to write to (default: research/precision)')
    a = parser.parse_args(argv)
    run(a.procesos, a.xml, not a.sin_muestra, a.contraste, a.salidas)
    return 0


if __name__ == '__main__':
    sys.exit(main())
