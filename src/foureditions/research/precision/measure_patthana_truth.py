"""How far a note of the Paṭṭhāna's own collation can be trusted (docs/PLAN-patthana.md, phase 5).

    python -m foureditions.research.precision.measure_patthana_truth --abierto       (a minute)
    python -m foureditions.research.precision.measure_patthana_truth --reservado     (a minute)
    python -m foureditions.research.precision.measure_patthana_truth --reales        (a minute)

**On the bench** each edition's text is known, and so is whether each note is true. The notes are those
of `patthana_align.collate`, with stretches of `STRETCH` words standing for the sections. Of each it is
kept its class and its form (as `collated` names them), how many routes of `patthana_verify` carry it,
and whether it is true. `--abierto` writes the table proposed, `patthana_fiabilidad_propuesta.json`:
**nothing reads it**. `--reservado` judges that table on the part that nothing had read; it changes
nothing in it.

**The twin** measures what the general verification does not see: the same claim is made of another
place of the stretch where the base has the same words between the same neighbours, and the edition does
not vary. The note cites the words it came from. Every one that is demonstrated is a false yes.

`--reales` says how many notes of the real editions are demonstrated, by class. It does not say how
many are true: that is what the cases for Jorge are for. **Named `measure_`** to stay outside the
collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import json
import multiprocessing
import os
import time
from typing import NamedTuple

from foureditions.alignment import patthana_align as pa
from foureditions.alignment import patthana_pts as pp
from foureditions.alignment import patthana_windows as pw
from foureditions.research.precision import measure_patthana_align as measure
from foureditions.research.precision import measure_patthana_bench as bench
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.research.precision.stats import wilson
from foureditions.verification import patthana_verify as pv

STRETCH = 2_000
THRESHOLD = 0.93                 # `collated.THRESHOLD`
TRUE = ('cierta', 'equivalente')
SMOOTHED, FEW = 20, 30           # as `calibration` and `collated`
TWINS = 3                        # places at most that each claim is moved to
TABLE = 'patthana_fiabilidad_propuesta.json'


# ─────────────────────────────────────────────── the real editions
class Claim(NamedTuple):
    edition: str
    section: str
    first: int           # words of the base in the section, from 0
    end: int
    kind: str
    shape: str
    routes: str          # those that carry it
    lemma: str
    reading: str
    silence: str
    start: int           # words given of the edition
    stop: int


def in_section(job: tuple) -> list:
    k, edition = job
    s = pw.load()['secciones'][k]
    base, (said, *_) = pw.text_of(s, 'vri').split(), pa.given(s, edition)
    siglum = measure.SIGLA[edition]
    own = pw.sections(s['unidad'])
    got = pa.collate(base, said, edition, siglum, pa._known_ends(own, [x['id'] for x in own].index(s['id']), edition),
                     pa.headings(s))
    place, out = pv.Place(base, said, edition, near=True), []
    for n in got.notes:
        lemma, routes = ' '.join(place.b.text[n.first:n.end]), place.routes(n)
        out.append(Claim(siglum, s['id'], n.first, n.end, pv.kind(lemma, n), form(lemma, n.reading),
                         ' '.join(routes), lemma, n.reading, n.silence, n.start, n.stop))
    return out


def real(processes: int) -> list:
    """Every note of every edition, section by section."""
    sections = pw.load()['secciones']
    for e in ('vri', *pa.EDITIONS):
        pw.stream(e)
    pp.text(0, 0)
    jobs = sorted(((k, e) for k, s in enumerate(sections) for e in pa.EDITIONS if 'ausente' not in s[e]),
                  key=lambda j: -sections[j[0]]['vri'].get('palabras', 0))
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        got = [c for z in pool.imap_unordered(in_section, jobs, chunksize=4) for c in z]
    order = {s['id']: k for k, s in enumerate(sections)}
    return sorted(got, key=lambda c: (list(measure.SIGLA.values()).index(c.edition), order[c.section], c.first, c.end))


def run_real(claims: list) -> dict:
    with open(os.path.join(OUT_DIR, TABLE), encoding='utf-8') as fh:
        t = json.load(fh)
    out: dict = {}
    for c in claims:
        x = out.setdefault(c.edition, {}).setdefault(c.kind, collections.Counter())
        n = pv.level(c.routes.split(), c.silence)
        x['notes'] += 1
        x[f'{n} routes'] += 1
        x['demonstrated'] += n >= pv.NEEDED
        x['score under 0.93'] += score(t, c.kind, c.shape, n) < THRESHOLD
    out = {s: {k: dict(sorted(v.items())) for k, v in sorted(x.items())} for s, x in out.items()}
    measure._write_json('patthana_verificacion.json', out)
    return out


# ─────────────────────────────────────────────── the bench
def stretches(words: list, changes: list) -> list:
    """`[(first, end, its changes)]`, cut where no change is."""
    out, a, own = [], 0, []
    for c in changes:
        if c['a'] - a >= STRETCH:
            cut = c['a'] - (c['a'] - (own[-1]['b'] if own else a)) // 2
            out.append((a, cut, own))
            a, own = cut, []
        own.append(c)
    return out + [(a, len(words), own)]


def form(lemma: str, reading: str) -> str:
    from foureditions.apparatus import collated
    return collated._form(lemma, reading)


def on_stretch(job: tuple) -> tuple:
    unit, s, words, changes = job
    text = bench.printed(words, changes).split()
    if s == 'Ee':
        text = pp.ready([w.lower() for w in text])
    got = pa.collate(words, text, measure.ON_BENCH[s], s)
    place = pv.Place(words, text, measure.ON_BENCH[s], near=True)
    place.know(got.notes)
    _, judged = bench.judge(words, changes, [(n.first, n.end, n.reading, n.silence) for n in got.notes],
                            {p for p, x in enumerate(got.says) if x == 'igual'})
    rows, twins = [], collections.Counter()
    altered = {i for c in changes for i in range(c['a'] - 1, c['b'] + 1)}
    frames = collections.defaultdict(list)
    for n, (*_, verdict) in zip(got.notes, judged):
        lemma, routes = ' '.join(words[n.first:n.end]), place.routes(n)
        kind = pv.kind(lemma, n)
        rows.append((s, kind, form(lemma, n.reading), pv.level(routes, n.silence), verdict in TRUE,
                     ' '.join(routes), unit, lemma, n.reading or n.silence, verdict))
        size = n.end - n.first + 2
        if verdict not in TRUE or not n.first or n.end >= len(words) or size > 12:
            continue
        if size not in frames:
            frames[size] = collections.defaultdict(list)
            for i in range(len(words) - size + 1):
                frames[size][tuple(words[i:i + size])].append(i)
        others = [i for i in frames[size][tuple(words[n.first - 1:n.end + 1])]
                  if i != n.first - 1 and not altered & set(range(i, i + size))]
        for i in sorted(others, key=lambda i: abs(i - n.first))[:TWINS]:
            moved = place.routes(n._replace(first=i + 1, end=i + size - 1))
            twins[s, kind, 'trasladadas'] += 1
            twins[s, kind, 'demostradas'] += pv.level(moved, n.silence) >= pv.NEEDED
            for r in pv.ROUTES:
                twins[s, kind, r] += r in moved
    return rows, twins


def on_bench(part: str, processes: int) -> tuple:
    jobs = []
    for b in bench.books(part):
        words = b['base'].split()
        for s in measure.ON_BENCH:
            for a, z, own in stretches(words, b['changes'][s]):
                jobs.append((b['unit'], s, words[a:z], [{**c, 'a': c['a'] - a, 'b': c['b'] - a} for c in own]))
    pp._known()
    rows, twins = [], collections.Counter()
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        for r, t in pool.imap(on_stretch, jobs, chunksize=2):
            rows += r
            twins.update(t)
    return rows, twins


def rate(x: int, n: int) -> dict:
    low, high = wilson(x, n)
    return {'n': n, 'x': x, '%': round(100 * x / n, 2), '95 %': [round(100 * float(low), 2), round(100 * float(high), 2)]} if n else {'n': 0}


def summary(rows: list, twins: dict) -> dict:
    out = {}
    for s in measure.ON_BENCH:
        out[s] = {}
        for kind in (None, *sorted({r[1] for r in rows if r[0] == s})):
            own = [r for r in rows if r[0] == s and kind in (None, r[1])]
            yes = [r for r in own if r[3] >= pv.NEEDED]
            moved = sum(n for (e, k, w), n in twins.items() if e == s and w == 'trasladadas' and kind in (None, k))
            passed = sum(n for (e, k, w), n in twins.items() if e == s and w == 'demostradas' and kind in (None, k))
            out[s][kind or 'todas'] = {
                'true': rate(sum(r[4] for r in own), len(own)),
                'true among the demonstrated': rate(sum(r[4] for r in yes), len(yes)),
                'demonstrated among the true': rate(sum(r[4] for r in yes), sum(r[4] for r in own)),
                'false': len(own) - sum(r[4] for r in own),
                'false demonstrated': len(yes) - sum(r[4] for r in yes),
                'twins demonstrated': rate(passed, moved)}
    return out


def table(rows: list) -> dict:
    cells = collections.defaultdict(lambda: [0, 0])
    for _, kind, shape, routes, true, *_ in rows:
        for key in (f'{kind}|{shape}|{routes}', f'{kind}||{routes}', f'{kind}||'):
            cells[key][0] += 1
            cells[key][1] += true
    return {'qué es': 'PROPUESTA, sin poner en vigor: verdaderas / fabricadas en el banco abierto del Paṭṭhāna, por '
                      'clase|forma|caminos que la llevan. Solo para el Paṭṭhāna',
            'media': sum(r[4] for r in rows) / len(rows), 'suavizado': SMOOTHED, 'afirmaciones': len(rows),
            'celdas': dict(sorted(cells.items()))}


def score(t: dict, kind: str, shape: str, routes: int) -> float:
    """As `collated.puntaje`: the narrowest cell with enough cases, smoothed towards the mean."""
    for key in (f'{kind}|{shape}|{routes}', f'{kind}||{routes}', f'{kind}||'):
        n, true = t['celdas'].get(key, (0, 0))
        if n >= FEW:
            return (true + SMOOTHED * t['media']) / (n + SMOOTHED)
    return 0.0 if kind == 'in full' else t['media']


def judged_by_table(rows: list, t: dict) -> dict:
    """What the table promises and what is true, over the threshold and under it, by edition."""
    out = {}
    for s in (*measure.ON_BENCH, 'all'):
        own = [(score(t, r[1], r[2], r[3]), r[4]) for r in rows if s in (r[0], 'all')]
        over = [x for x in own if x[0] >= THRESHOLD]
        out[s] = {'promised, %': round(100 * sum(p for p, _ in own) / len(own), 2), 'true': rate(sum(y for _, y in own), len(own)),
                  'true over 0.93': rate(sum(y for _, y in over), len(over)), 'under 0.93': len(own) - len(over)}
    return out


def run_bench(part: str, processes: int) -> dict:
    rows, twins = on_bench(part, processes)
    out = {'part': part, 'stretch': STRETCH, 'editions': summary(rows, twins),
           'twins by route': {r: {'x': sum(n for (_, _, w), n in twins.items() if w == r)} for r in pv.ROUTES},
           'by routes': {str(k): [sum(r[3] == k for r in rows), sum(r[3] == k and r[4] for r in rows)] for k in range(4)}}
    if part == 'abierto':
        measure._write_json(TABLE, table(rows))
    with open(os.path.join(OUT_DIR, TABLE), encoding='utf-8') as fh:
        out['by the table'] = judged_by_table(rows, json.load(fh))
    header = ('edition', 'class', 'form', 'routes', 'true', 'which', 'unit', 'lemma', 'said', 'verdict')
    out['rows sha256'] = measure._write_rows(f'patthana_verdad_{part}.tsv.gz', header, [
        r for r in rows if not r[4] or r[3] < pv.NEEDED])
    measure._write_json(f'patthana_verdad_{part}.json', out)
    return out


def shown(out: dict) -> None:
    for s, x in out['editions'].items():
        for kind, y in x.items():
            print(f"{s} {kind:22}", *(f"{k}: {y[k].get('%', '—')} ({y[k]['n']})" if isinstance(y[k], dict) else f'{k}: {y[k]}'
                                      for k in y), sep=' | ')
    print(out['by routes'], out['twins by route'])
    for s, x in out['by the table'].items():
        print(s, x)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    for x in ('abierto', 'reservado', 'reales'):
        ap.add_argument(f'--{x}', action='store_true')
    ap.add_argument('--procesos', type=int, default=min(3, multiprocessing.cpu_count()))
    a = ap.parse_args()
    t0 = time.time()
    for part in ('abierto', 'reservado'):
        if getattr(a, part):
            shown(run_bench(part, a.procesos))
    if a.reales:
        for s, x in run_real(real(a.procesos)).items():
            for kind, y in x.items():
                print(s, f'{kind:22}', y)
    print(f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
