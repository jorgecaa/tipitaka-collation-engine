"""How complete the XML is: of all the readings it should have, how many it has (Jorge, 2026-12-26).

«El teórico máximo de new style es una versión de new style que cumple al 100 %. Con los criterios que tiene, y la
política editorial, cumple un 100 % de cobertura.» So 100 % is the same XML, with the same rules, where no note that is
due is missing. What the rules leave out on purpose is not due. A reading held back as unreliable is due: the ideal
version would have it.

The places are those of `measure_uncovered_sites`, sorted by its rules, but **in all the units collated and not in a
sample, and each place counts one**: the figure is a plain share of a plain count, with no interval of sampling. For
the same reason it is not the figure of that program, where each place weighs one part of the words of its unit.

    shown     a note tells it, as reliable
    doubtful  only the full XML: a note tells it, marked `unreliable`
    held      the collation has a note there, and this XML does not show it
    absent    the collation made no note there

That a place is told does not say the reading is right, and what is due is decided by a program.

    python -m foureditions.research.precision.measure_completeness --workers 3

Writes `research/precision/completeness.json`. Recollates nothing.
"""
from __future__ import annotations

import collections
import json
import multiprocessing
import os
import sys
import time

from foureditions.research.precision import measure_coverage_bound as cb
from foureditions.research.precision import measure_uncovered_sites as mu

OUT = os.path.join(mu.ROOT, 'research', 'precision', 'completeness.json')
STYLES = {'new_style': mu.NEW_STYLE, 'full': 'tipitaka-collated'}
HOW = ('shown', 'doubtful', 'held', 'absent')


def kind(base: int, said: int) -> str:
    """What a difference is, by how many words each side has there."""
    return 'other words' if base and said else 'words the edition lacks' if base else 'words the edition adds'


def of_unit(uid: str, folder: str, notes: dict, shown: dict) -> dict:
    """`{(style, witness, kind, how): places}`. `shown`: per style, the readings its XML has (`kept_readings`)."""
    out = collections.Counter()
    data = mu.aligned(uid, folder)
    acta = data[0]
    marked = {}                     # what the full XML shows as unreliable, by witness
    for k, e in notes.items():
        for w in (e.get('apartan') or {}):
            if w in shown['full'].get(k, ()):
                marked.setdefault(w, []).append((*mu._span(acta['notas'][e['k']]), '', '', True))
    marked = {w: mu.Spans(x) for w, x in marked.items()}
    for style in STYLES:
        told = []
        rows, _, _ = mu.classify(uid, folder, notes, shown[style] if style == 'new_style' else None, data, told,
                                parts=True)
        for w, a, b in told:
            out[style, w, kind(a, b), 'shown'] += 1
        for r in rows:
            if r['class'] not in mu.LOSS:
                continue
            w, i1, i2 = r['witness'], r['i1'], r['i2']
            how = 'absent' if r['class'] == 'sin nota compuesta' else 'held'
            if how == 'held' and style == 'full' and w in marked and \
                    (marked[w].on(i1, i2) or marked[w].near(i1, i2, 0)):
                how = 'doubtful'
            out[style, w, kind(i2 - i1, len(r['reading'].split())), how] += 1
    return dict(out)


def _one(task: tuple) -> tuple:
    return task[0], of_unit(*task)


def share(n: dict) -> dict:
    """The counts, what is due, and the shares of it that appear and that are missing."""
    n = {h: n.get(h, 0) for h in HOW}
    due = sum(n.values())
    there = n['shown'] + n['doubtful']
    return {**n, 'due': due, 'appears': there / due if due else 0.0, 'missing': 1 - there / due if due else 0.0}


def result(units: dict) -> dict:
    """The table of each style: all, by edition, by kind of difference and by book."""
    out = {}
    for style in STYLES:
        sums = {'all': {}, 'by_witness': {}, 'by_kind': {}, 'by_book': {}}
        for uid, places in units.items():
            for (s, w, k, how), n in places.items():
                if s != style:
                    continue
                for d in (sums['all'], sums['by_witness'].setdefault(w, {}), sums['by_kind'].setdefault(k, {}),
                          sums['by_book'].setdefault(uid.rsplit(' ', 1)[0], {})):
                    d[how] = d.get(how, 0) + n
        out[style] = {name: share(d) if name == 'all' else {k: share(x) for k, x in d.items()}
                      for name, d in sums.items()}
    return out


def tasks(folder: str, sidecar: str, only=None) -> list:
    """`(unit, folder, its notes, {style: readings shown})`, the largest first."""
    sizes, by_unit = cb.frame(folder), {}
    with open(sidecar, encoding='utf-8') as fh:
        for k, e in json.load(fh).items():
            by_unit.setdefault(k.rsplit('|', 1)[0], {})[k] = e
    shown = {}
    for style, xml in STYLES.items():
        for k, wits in mu.kept_readings(os.path.join(cb.PUBLISHED, xml)).items():
            shown.setdefault(k.rsplit('|', 1)[0], {}).setdefault(style, {})[k] = wits
    return [(u, folder, by_unit.get(u, {}), {s: shown.get(u, {}).get(s, {}) for s in STYLES})
            for u in sorted(only or sizes, key=lambda u: -sizes[u])]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    workers = int(argv[argv.index('--workers') + 1]) if '--workers' in argv else 1
    out = argv[argv.index('--out') + 1] if '--out' in argv else OUT
    folder, sidecar = cb.published()
    todo, units, start = tasks(folder, sidecar), {}, time.time()
    with multiprocessing.get_context('fork').Pool(workers) as pool:
        for u, places in pool.imap_unordered(_one, todo):
            units[u] = places
            if len(units) % 250 == 0 or len(units) == len(todo):
                print(f'{len(units)}/{len(todo)} · {time.time() - start:.0f} s', file=sys.stderr, flush=True)
    res = {'collation': os.path.basename(folder), 'units': len(units), **result(units)}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print(out)
    print(json.dumps({s: {k: res[s][k] for k in ('all', 'by_witness', 'by_kind')} for s in STYLES},
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
