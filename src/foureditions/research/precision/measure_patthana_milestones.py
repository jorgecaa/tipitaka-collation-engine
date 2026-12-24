"""The milestones of the Paṭṭhāna, on the open bench and in the editions (docs/PLAN-patthana.md,
phase 2).

    python -m foureditions.research.precision.measure_patthana_milestones [--procesos 3]

**On the bench** the place of every word is known, so each pair is right or wrong. Its texts are whole
units, without sections, numbers or stops: harder than what the algorithm will be given. A formula
exchanged (`movida`) or carried (`trasladada`) counts as misplaced if a fixed point puts it in a slot
that is not its own; a carried one, which has none in the order of the text, if any does. `words out
of their cell`: the printed words, those of a carried clause aside, whose place in the base is not in
the cell they fall in.

**In the editions** nothing says which pairs are right: what is counted is how many of the base's
milestones find theirs. `said` and `sure` are not the same: the first, paired and saying the same;
the second, a fixed point. `as in phase 0` counts only answers (`…paccayena paccayo`) and counts with
the numbers its recogniser knew, so that the two figures speak of the same places; there the figure
was the longest common sequence of the whole unit, and the number had to agree.

**Cells** are the stretches between fixed points. `different` is how many pairs of texts there are
once the repeated ones are taken away. Writes `research/precision/patthana_hitos.json`. The reserved
part of the bench is not read. Named `measure_` to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import json
import multiprocessing
import os
import time

from foureditions.alignment import patthana_milestones as pm
from foureditions.alignment import patthana_windows as pw
from foureditions.research.precision import measure_patthana as phase0
from foureditions.research.precision import measure_patthana_bench as bench
from foureditions.research.precision.measure_patthana import LARGE
from foureditions.research.precision.measure_pts_start import OUT_DIR

OUT = os.path.join(OUT_DIR, 'patthana_hitos.json')
EDITIONS = {'Se': 'se', 'Ke': 'ke', 'Ce': 'bjt', 'Ms': 'ms', 'Ee': 'pts'}
SIZES = (5, 10, 20, 50, 100, 200)


# ─────────────────────────────────────────────── the bench
def printed(words: list, changes: list) -> tuple:
    """The edition's words and, for each, its place in the base (None: planted) and whether a carried
    clause brought it."""
    out, place, carried, at = [], [], [], 0
    for c in changes:
        new = c['print'].split()
        out += words[at:c['a']] + new
        place += [*range(at, c['a']), *(c['a'] if k == 0 and c['t'] != 'pe' else None for k in range(len(new)))]
        carried += [False] * (c['a'] - at) + [c['t'] == 'trasladada' and k > 0 for k in range(len(new))]
        at = c['b']
    return out + words[at:], place + [*range(at, len(words))], carried + [False] * (len(words) - at)


def on_bench(book: dict, sigla: str) -> dict:
    words, changes = book['base'].split(), book['changes'][sigla]
    text, place, carried = printed(words, changes)
    x, y = pm.milestones(words, 'vri'), pm.milestones(text, EDITIONS[sigla])
    moved = {k for c in changes if c['t'] == 'movida' for k in range(c['a'], c['b'])}
    n = collections.Counter({'milestones': len(x.marks), 'fixed': 0, 'fixed, wrong': 0,
                             'words': 0, 'words out of their cell': 0, 'exchanged': 0, 'exchanged, in another slot': 0, 'carried, in a slot': 0})
    n['exchanged'] = sum(any(k in moved for k in range(m.first, m.last)) for m in x.marks)
    wrong, pairs = [], pm.pair(x, y)
    for i, j, k, r in pm.cells(x, y, pairs, len(words), len(text)):
        for w in range(k, r):
            if place[w] is not None and not carried[w]:
                n['words'] += 1
                n['words out of their cell'] += not i <= place[w] < j
    for p in pairs:
        if not p.sure:
            continue
        m, o = x.marks[p.base], y.marks[p.other]
        n['fixed'] += 1
        if any(place[k] is not None and m.first <= place[k] < m.last for k in range(o.first, o.last)):
            continue
        n['fixed, wrong'] += 1
        n['exchanged, in another slot'] += any(k in moved for k in range(m.first, m.last))
        n['carried, in a slot'] += any(carried[o.first:o.last])
        wrong.append({'unit': book['unit'], 'edition': sigla, 'milestone': m.key,
                      'base': ' '.join(words[max(0, m.first - 6):m.last + 4]),
                      'printed': ' '.join(text[max(0, o.first - 6):o.last + 4])})
    return {'edition': sigla, 'counts': dict(n), 'wrong': wrong}


# ─────────────────────────────────────────────── the editions
def _of_phase_0(m, words: list) -> bool:
    """Whether the recogniser of phase 0 saw it: answers, and counts with some of the numbers."""
    text = phase0._fold(' '.join(words[m.first:m.last + 1]))
    return m.form == 'ena' if m.kind == 'condition' else m.kind == 'count' and bool(phase0._COUNT.match(text))


def in_edition(edition: str) -> dict:
    units, sizes, biggest = collections.defaultdict(collections.Counter), collections.Counter(), []
    kinds, seen, tokens = collections.Counter(), collections.Counter(), collections.Counter()
    words = 0
    for s in pw.load()['secciones']:
        if 'ausente' in s[edition]:
            continue
        u = s['unidad']
        a, b = pw.text_of(s, 'vri').split(), pw.text_of(s, edition).split()
        x, y = pm.milestones(a, 'vri'), pm.milestones(b, edition)
        pairs = pm.pair(x, y)
        n = units[u]
        n['base'] += len(x.marks)
        old = {i for i, m in enumerate(x.marks) if _of_phase_0(m, a)}
        n['base, as in phase 0'] += len(old)
        kinds.update(m.kind for m in x.marks)
        for p in pairs:
            m, o = x.marks[p.base], y.marks[p.other]
            same = m.kind == o.kind and m.key == o.key
            n['said'] += same or p.sure
            n['said, as in phase 0'] += (same or p.sure) and p.base in old
            n['sure'] += p.sure
            kinds[m.kind + ', sure'] += p.sure
        for i, j, k, r in pm.cells(x, y, pairs, len(a), len(b)):
            size = max(j - i, r - k)
            sizes[next((z for z in SIZES if size <= z), SIZES[-1] + 1)] += 1
            tokens[next((z for z in SIZES if size <= z), SIZES[-1] + 1)] += j - i
            seen[' '.join(a[i:j]), ' '.join(b[k:r])] += 1
            biggest = sorted([*biggest, (size, j - i, r - k, s['id'], ' '.join(a[i:i + 8]))], reverse=True)[:12]
        words += len(a)
    return {'edition': edition, 'words of the base': words, 'units': {u: dict(c) for u, c in units.items()},
            'kinds': dict(kinds), 'cells': {'total': sum(sizes.values()), 'different': len(seen),
            'up to': {str(k): sizes[k] for k in sorted(sizes)}, 'words of the base in them':
            {str(k): tokens[k] for k in sorted(tokens)}, 'largest': biggest}}


def _job(job: tuple) -> tuple:
    kind, *rest = job
    if kind == 'bench':
        return kind, on_bench(next(b for b in bench.books('abierto') if b['unit'] == rest[0]), rest[1])
    return kind, in_edition(*rest)


def run(processes: int) -> dict:
    t0 = time.time()
    books = bench.books('abierto')
    jobs = [('edition', e) for e in ('bjt', 'se', 'ms', 'pts', 'ke')]
    jobs += sorted((('bench', b['unit'], s) for b in books for s in EDITIONS), key=lambda j: j[1] not in LARGE)
    out = {'bench': {s: collections.Counter() for s in EDITIONS}, 'wrong': [], 'editions': {}}
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        for kind, r in pool.imap_unordered(_job, jobs, chunksize=1):
            if kind == 'bench':
                out['bench'][r['edition']].update(r['counts'])
                out['wrong'] += r['wrong']
            else:
                out['editions'][r['edition']] = r
            if kind == 'edition':
                print(r['edition'], f'{time.time() - t0:.0f} s', flush=True)
    out['wrong'].sort(key=lambda w: (w['unit'], w['edition'], w['base']))
    out['editions'] = {e: out['editions'][e] for e in sorted(out['editions'])}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--procesos', type=int, default=3)
    out = run(ap.parse_args().procesos)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write('\n')
    for s, c in out['bench'].items():
        print(s, dict(c))
    for e, r in out['editions'].items():
        print(e, r['kinds'], '\n  ', r['cells'])
        for u in LARGE:
            if (n := r['units'].get(u)):
                print('  ', u, {k: f"{100 * n[k] / n[b]:.1f}" for k, b in (
                    ('said, as in phase 0', 'base, as in phase 0'), ('said', 'base'), ('sure', 'base'))})


if __name__ == '__main__':
    main()
