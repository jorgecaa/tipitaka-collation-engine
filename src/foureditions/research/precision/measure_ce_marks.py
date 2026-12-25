"""What the detector of the extended peyyālas of Cᵉ finds (`sources.ce_peyyala`): how much of it chance
alone would give, how much of what is already published as `in full` it reaches, and a sample to be read
(docs/PLAN-peyyalas-extendidos-ce.md, phase 1; 2026-12-25).

    python -m foureditions.research.precision.measure_ce_marks --chance [--draws 8] [--procesos 3]
    python -m foureditions.research.precision.measure_ce_marks --published
    python -m foureditions.research.precision.measure_ce_marks --sample

**chance**: each beginning of a formula with the end of another formula of the same file, drawn at
random, and the same search and choice; for three contexts and for the rule of the module without its
`NEEDED`. It is what coincidence gives, not a share of errors: only reading says what is wrong.

**published**: the passages `in full` of Cᵉ in `build/collated`, of three words or more, looked for on
their page by their first words; where they are there more than once, the place best reached counts, so the
figures are a maximum. Not used to adjust the detector.

**sample**: 40 marked and 20 doubtful at random (fixed seed), with the text around and the place where the
formula is abbreviated, to `research/precision/ce_peyyala_muestra.md`.

**Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import multiprocessing
import os
import random
import re

from foureditions.config.runtime import workspace_root
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.sources import ce_peyyala as cp

BANDS = (5, 10, 20, 40, cp.LONGEST)
VARIANTS = {'the rule': (3, None), '3 words, any length': (3, ()), '2 words, any length': (2, ()),
            '4 words, any length': (4, ())}
SEED = 20261225
AROUND = 18
_STATE = {}


# ------------------------------------------------------------------------------------------- chance
def _formulas() -> dict:
    out = {}
    for f, s in _STATE['ce'].items():
        cp.add_formulas(out, 'Ce', f, s)
    for f, s in _STATE['be'].items():
        cp.add_formulas(out, 'Be', f, s)
    return out


def _drawn(formulas: dict, seed: int) -> dict:
    """The formulas with their ends dealt again within each file; none that exists."""
    rnd, pool, items = random.Random(seed), collections.defaultdict(list), []
    for before, ends in formulas.items():
        for after, marks in ends.items():
            file = marks[0][1].split(':')[0]
            pool[file].append((after, marks))
            items.append((before, marks, file))
    for file in pool:
        rnd.shuffle(pool[file])
    out = {}
    for before, marks, file in items:
        after, other = pool[file].pop()
        if after not in formulas[before]:
            out.setdefault(before, {})[after] = [(m[0], m[1], m[2], other[i % len(other)][3])
                                                 for i, m in enumerate(marks)]
    return out


def _one(job: tuple) -> tuple:
    name, seed = job
    cp.CONTEXT, needed = VARIANTS[name]
    cp.NEEDED = _STATE['needed'] if needed is None else ((cp.LONGEST, 2 * cp.CONTEXT),)
    formulas = _formulas()
    if seed:
        formulas = _drawn(formulas, seed)
    count, pairs = collections.Counter(), set()
    for f, s in _STATE['ce'].items():
        for c in cp.choose(formulas, s, cp.candidates(formulas, f, s))[0]:
            count[next(b for b in BANDS if c.end - c.start <= b)] += 1
            pairs.add((c.before, c.after))
    return name, seed, count, len(pairs)


def chance(draws: int, processes: int) -> None:
    _STATE.update(needed=cp.NEEDED, ce={f: cp.ce_stream(f) for f in cp.ce_files()},
                  be={f: cp.vri_stream(f) for f in cp.vri_files()})
    jobs = [(v, seed) for v in VARIANTS for seed in range(draws + 1)]
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        got = pool.map(_one, jobs, chunksize=1)
    for v in VARIANTS:
        real = next(r for r in got if r[0] == v and not r[1])
        null = [r for r in got if r[0] == v and r[1]]
        mean = {b: sum(r[2][b] for r in null) / len(null) for b in BANDS}
        totals = [sum(r[2].values()) for r in null]
        n = sum(real[2].values())
        print(f'{v}: {n} passages; chance {sum(totals) / len(null):.0f} ({100 * sum(totals) / len(null) / n:.1f} %), '
              f'from {min(totals)} to {max(totals)}; different formulas {real[3]}, '
              f'chance {sum(r[3] for r in null) / len(null):.0f}')
        print('   by words, real/chance:', ' · '.join(f'≤{b}: {real[2][b]}/{mean[b]:.0f}' for b in BANDS))


# ---------------------------------------------------------------------------------------- published
_RDG = re.compile(r'<rdg [^>]*>')
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')


def _published() -> list:
    out = []
    for path in sorted(glob.glob(os.path.join(workspace_root(), 'build', 'collated', 'tipitaka-collated', '*.xml'))):
        with open(path, 'rb') as fh:
            raw = fh.read()
        text = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8')
        for m in _RDG.finditer(text):
            a = dict(_ATTR.findall(m.group(0)))
            if 'full' in a and 'Ce' in a.get('wit', '').split() and int(a.get('full-words', 0)) >= 3 \
                    and not a['full-from'].startswith(cp.OUT_OF_SCOPE):
                out.append((a['full-from'], int(a['full-words']), a['reading'].lower().split(), a['full']))
    return out


def _located(stream, page: int, size: int, reading: list) -> list:
    """The places of the page where the passage can be, as positions in the stream: `reading` is the
    lemma and the first words of the passage, which goes on for `size` words after the lemma."""
    w = stream.words
    return [(i + 1, min(i + 1 + size, len(w))) for i, (p, _) in enumerate(stream.places)
            if p == page and w[i] == reading[0] and w[i:i + len(reading)] == reading]


def published() -> None:
    tables = [cp._table(p) for p in (cp.MARKED, cp.DOUBTFUL)]
    streams, total, example = {}, collections.defaultdict(collections.Counter), collections.defaultdict(list)
    for at, size, reading, full in _published():
        file, page = at.rsplit(':', 1)
        s = streams.get(file) or streams.setdefault(file, cp.ce_stream(file))
        group = ('Apadāna' if file.startswith('kn-ap') else 'the rest') + (', in part' if full == 'partial' else '')
        n = total[group]
        n['published'] += 1
        spans = [[(cp.place(x['from'])[1:], cp.place(x['to'])[1:]) for x in t.get(file, [])] for t in tables]
        best = None                     # the place of the page where most of it is reached
        for a, b in _located(s, int(page), size, reading):
            words = s.places[a:b]
            hit = [max((sum(x <= p <= y for p in words) for x, y in t), default=0) for t in spans]
            kind = (4 if hit[0] == len(words) else 3 if hit[0] else 2 if hit[1] else
                    1 if None not in s.words[max(0, a - 3):b + 3] else 0)
            best = max(best or (kind, a, b), (kind, a, b))
        if best is None:
            n['not located'] += 1
            continue
        kind = KINDS[best[0]]
        n[kind] += 1
        if best[0] < 2:
            example[group, kind].append((at, size, ' '.join(str(w) for w in s.words[best[1] - 3:best[1]]) + ' [',
                                         ' '.join(str(w) for w in s.words[best[1]:best[2]])[:110] + ' ]',
                                         ' '.join(str(w) for w in s.words[best[2]:best[2] + 3])))
    print(json.dumps(total, ensure_ascii=False, indent=1))
    rnd = random.Random(SEED)
    for group, xs in example.items():
        print(*group, len(xs), sep=' · ')
        for x in rnd.sample(xs, min(12, len(xs))):
            print('  ', *x, sep=' | ')


KINDS = ('not found: Cᵉ abbreviates or has a title inside or beside', 'not found: no formula', 'doubtful',
         'marked, in part', 'marked, whole')


# ------------------------------------------------------------------------------------------- sample
def _around(file: str, a: tuple, b: tuple) -> tuple:
    """The printed words before the place `a` and after the place `b`, up to `AROUND`."""
    from foureditions.sources import bjt, layout_kinds
    pages = sorted(bjt._pages(file))
    flat = [(p, n, w) for p in pages if a[0] - 2 <= p <= b[0] + 2
            for n, w in enumerate(layout_kinds.bjt_sheet(file, p, True)[0], 1)]
    return (' '.join(w for p, n, w in flat if (p, n) < a) .split()[-AROUND:],
            ' '.join(w for p, n, w in flat if (p, n) > b).split()[:AROUND])


def _evidence(e: dict, short: str) -> str:
    """The text around the mark that shows the formula abbreviated."""
    if e['edition'] == 'Ce':
        f, *at = cp.place(e['at'])
        before, after = _around(f, tuple(at), tuple(at))
        word = cp.printed(f, tuple(at), tuple(at))
        return f"{' '.join(before[-8:])} {word} {' '.join(after[:9])}"
    from foureditions.sources import vri
    f, number = e['at'].split(':')
    first, last = (x.split() for x in short.split(' …pe… '))
    for p in vri.paragraphs(f):
        if p.number == number:
            t = re.sub(r'\s*…pe…\s*', ' …pe… ', p.text).split()
            low = [re.sub(r'[^\w…]', '', w).lower() for w in t]
            for i, w in enumerate(low):
                if '…pe…' in w and low[i - 3:i] == first and low[i + 1:i + 4] == last:
                    return ' '.join(t[max(0, i - 8):i + 9])
    return ''


def sample() -> str:
    rnd, out = random.Random(SEED), []
    out.append('# Muestra de los peyyāla extendidos de Cᵉ\n')
    out.append('40 pasajes marcados y 20 dudosos, al azar (semilla fija). El pasaje va entre corchetes y en '
               'negrita. Debajo, un lugar donde la misma fórmula está abreviada.\n')
    out.append('**Respuesta:** `sí` = es un peyyāla extendido con esos límites; `límites` = lo es, pero empieza o '
               'acaba en otra palabra; `no` = no lo es.\n')
    k = 0
    for title, path, size in (('Marcados', cp.MARKED, 40), ('Dudosos (hoy no se marcan)', cp.DOUBTFUL, 20)):
        with open(path, encoding='utf-8') as fh:
            entries = json.load(fh)['passages']
        picked = sorted(rnd.sample(range(len(entries)), size))
        out.append(f'\n## {title}\n')
        for i in picked:
            x, k = entries[i], k + 1
            f, *a = cp.place(x['from'])
            before, after = _around(f, tuple(a), cp.place(x['to'])[1:])
            out.append(f"### {k}. `{f}:{a[0]}` — {x['words']} palabras\n")
            if x.get('doubt'):
                out.append(f"Motivo de duda: {'; '.join(DOUBT_ES[d] for d in x['doubt'])}.\n")
            out.append(f"… {' '.join(before)} **[{x['text']}]** {' '.join(after)} …\n")
            for e in x['evidence']:
                name = 'Cᵉ' if e['edition'] == 'Ce' else 'VRI'
                times = 'una vez' if e['times'] == 1 else f"{e['times']} veces"
                out.append(f"- Abreviado en {name} {times}; `{e['at'].split('#')[0]}`: "
                           f"{_evidence(e, x['short']) or '(' + x['short'] + ')'}")
            out.append('\nRespuesta:\n')
    text = '\n'.join(out)
    path = os.path.join(OUT_DIR, 'ce_peyyala_muestra.md')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)
    return path


DOUBT_ES = {cp.REPEATED: 'el comienzo se repite antes del final', cp.LONG: f'más de {cp.LONGEST} palabras',
            cp.LITTLE: 'comparte poco contexto para su largo', cp.EQUAL: 'se solapa con otro igual de bueno'}


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--chance', action='store_true')
    ap.add_argument('--draws', type=int, default=8)
    ap.add_argument('--procesos', type=int, default=3)
    ap.add_argument('--published', action='store_true')
    ap.add_argument('--sample', action='store_true')
    a = ap.parse_args()
    if a.chance:
        chance(a.draws, a.procesos)
    if a.published:
        published()
    if a.sample:
        print(sample())
