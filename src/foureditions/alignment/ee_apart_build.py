# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Makes `data/units/ee-aparte.json`: which paragraphs of the Yamaka, and which verses of the
Cūḷaniddesa, the PTS prints, and with which of its words (`ee_apart`). It is not part of the collation.

    python -m foureditions.alignment.ee_apart_build [unit …]     # all by default; about a minute

The whole unit is aligned word by word (`ee_apart.pairs`). A paragraph of the base goes with the words of
the PTS from the first paired with one of its own to the last, if enough of them are paired. What is left
between two paragraphs is of the one before (an answer: `No.`), but for the sentence the next begins in.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.ee_apart_build')

import json
import sys

from foureditions.alignment import ee_apart as ea

ENOUGH = 0.5                 # of the words of a paragraph, paired; or of the PTS's between the first and last
SHORT = 6                    # words of an answer left after a paragraph, at most
FEW = 2                      # words paired, at least, in a paragraph of more
ALIKE = 60                   # how like two verses must be, of 100
#: verse → words of the base and of the PTS left out at its beginning: GRETIL has lost it there
#: (`(=35): āya daṇḍaṃ`, for `Sabbesu bhūtesu nidhāya daṇḍaṃ`)
SPOILED = {'35': (3, 1)}


def _base(unit: str) -> tuple:
    """`(words the engine collates, [(first, end, kind)] by paragraph)`."""
    from foureditions.alignment import collate as co, pali_norm as pn
    units = co._units()
    out, blocks = [], []
    for rend, text in co.layout_vri(units, co.locate(units, unit)):
        ws = co._for_collation(pn.normalize(text, 'vri')).split()
        if ws:
            blocks.append((len(out), len(out) + len(ws), rend, text))
            out += ws
    whole = co._for_collation(pn.normalize('\n'.join(
        x.text for x in co._vri_span(units, co.locate(units, unit))), 'vri')).split()
    if whole != out:
        raise SystemExit(f'{unit}: los párrafos no suman el texto que se coteja')
    return out, blocks


def _yamaka(unit: str) -> tuple:
    base, blocks = _base(unit)
    its = ea.items(unit)
    whole = ea.undivided(base, its)
    with_ = dict(ea.pairs(base, whole))
    own = []                             # paragraph → its first item and its last
    for a, b, *_ in blocks:
        js = [with_[i] for i in range(a, b) if i in with_]
        between = [x for x in whole[js[0]:js[-1] + 1] if x.kind != 'mark'] if js else []
        good = len(js) >= min(FEW, b - a) and (len(js) >= ENOUGH * (b - a) or len(js) >= ENOUGH * len(between)
                                               and len(js) >= 4)
        own.append((js[0], js[-1] + 1) if good else None)
    where = [k for k, x in enumerate(own) if x]
    starts, ends, stray = {}, {}, 0
    for n, k in enumerate(where):
        # from where its sentence begins; what is left before is the end of the paragraph before: an answer
        last = ends.get(where[n - 1], 0) if n else 0
        first = own[k][0]
        begins = first
        if first not in (with_.get(blocks[k][0]), last):
            begins = next((j for j in range(first, last - 1, -1) if its[j].first), first)
        starts[k] = begins
        ends[k] = own[k][1]
        if n:
            before = where[n - 1]
            if before == k - 1:
                ends[before] = begins
            else:                        # with others left out between, only up to the end of its sentence
                j = next((j for j in range(last, begins) if its[j].first and j > last), begins)
                if with_.get(blocks[before][1] - 1) is None and j - last <= SHORT:
                    ends[before] = j
                stray += sum(x.kind != 'mark' for x in its[ends[before]:begins])
    out = []
    for k, (a, b, *_) in enumerate(blocks):
        if own[k]:
            out.append([a, b, starts[k], ends[k]])
            continue
        before = max((j for j in where if j < k), default=None)
        after = min((j for j in where if j > k), default=None)
        i = own[before][1] if before is not None else 0
        j = own[after][0] if after is not None else len(its)
        code = 'abbr.' if any(x.kind == 'mark' for x in its[i:j]) else 'fuera'
        if out and len(out[-1]) == 3 and out[-1][2] == code:
            out[-1][1] = b
        else:
            out.append([a, b, code])
    return base, its, out, {'sin sitio': stray}


def _verses(units: list) -> dict:
    """The root verses of the Cūḷaniddesa: the first copy of each, which opens without quotation marks."""
    from rapidfuzz import fuzz
    from foureditions.alignment import patthana_milestones as pm
    groups, bases = [], {}
    for unit in units:
        base, blocks = _base(unit)
        bases[unit] = base
        own = None
        for a, b, rend, text in blocks:
            if not rend.startswith('gatha'):
                own = None
                continue
            if own is None or rend == 'gatha1' and (own['closed'] or own['lines'] > 1 or text.lstrip()[:1] in '‘“"'):
                own = {'unit': unit, 'a': a, 'lines': 0, 'quoted': text.lstrip()[:1] in '‘“"', 'closed': False}
                groups.append(own)
            own['lines'] += 1
            own['b'], own['closed'] = b, rend == 'gathalast' or own['closed']
    groups = [g for g in groups if not g['quoted']]
    folded = [''.join(pm.fold(w) for w in bases[g['unit']][g['a']:g['b']]) for g in groups]
    its, printed, n = ea.verses(), [], 0
    for number, v in its:
        printed.append((n, n + len(v), ''.join(pm.fold(x.word) for x in v if not x.kind)))
        n += len(v)
    like = [[fuzz.partial_ratio(p[2], g) if len(p[2]) < 0.6 * len(g) else fuzz.ratio(p[2], g) for g in folded]
            for p in printed]
    # the pairing in order that is worth most
    N, M = len(printed), len(folded)
    best = [[0.0] * (M + 1) for _ in range(N + 1)]
    for i in range(N):
        for j in range(M):
            w = like[i][j] - ALIKE + 1 if like[i][j] >= ALIKE else -1e9
            best[i + 1][j + 1] = max(best[i][j + 1], best[i + 1][j], best[i][j] + w)
    i, j, with_ = N, M, {}
    while i and j:
        if best[i][j] == best[i - 1][j]:
            i -= 1
        elif best[i][j] == best[i][j - 1]:
            j -= 1
        else:
            i, j = i - 1, j - 1
            with_[j] = i
    end = {}                             # a verse that the base prints as two stanzas
    for j, i in with_.items():
        g, whole, last = groups[j], folded[j], j
        while last + 1 < M and last + 1 not in with_ and groups[last + 1]['unit'] == g['unit'] \
                and groups[last + 1]['a'] == groups[last]['b'] \
                and fuzz.ratio(printed[i][2], whole + folded[last + 1]) > fuzz.ratio(printed[i][2], whole):
            last += 1
            whole += folded[last]
        end[j] = groups[last]['b']
    out = {}
    for unit in units:
        cells, at = [], 0
        for j, g in enumerate(groups):
            if g['unit'] != unit or j not in with_:
                continue
            skip, lost = SPOILED.get(its[with_[j]][0], (0, 0))
            if at < g['a'] + skip:
                cells.append([at, g['a'] + skip, 'fuera'])
            cells.append([g['a'] + skip, end[j], printed[with_[j]][0] + lost, printed[with_[j]][1]])
            at = end[j]
        if at < len(bases[unit]):
            cells.append([at, len(bases[unit]), 'fuera'])
        out[unit] = (bases[unit], ea.items(unit), cells, {'versos': sum(len(c) == 4 for c in cells)})
    free = [its[i][0] for i in range(N) if i not in with_.values()]
    print('versos de la PTS', N, 'con pareja', len(with_), 'sin ella', free, file=sys.stderr)
    return out


def main(argv: list) -> int:
    from foureditions.alignment import collate as co
    niddesa = [u['id'] for u in co._units() if u['id'].startswith('Nidd II ') and int(u['id'].split()[2]) >= 5]
    asked = argv or [*ea.PAGES, *niddesa]
    try:
        with open(ea.PATH, encoding='utf-8') as fh:
            whole = json.load(fh)['unidades']
    except OSError:
        whole = {}
    made = _verses(niddesa) if set(asked) & set(niddesa) else {}
    for unit in asked:
        base, its, cells, facts = made[unit] if unit in made else _yamaka(unit)
        whole[unit] = {'base': ea.sha(base), 'pts': ea.sha(x.word for x in its), **facts, 'tramos': cells}
        printed = sum(c[1] - c[0] for c in cells if len(c) == 4)
        print(f'{unit:12} base {len(base):6} palabras; la PTS imprime {printed:6} ({100 * printed / len(base):.0f} %) '
              f'con {sum(c[3] - c[2] for c in cells if len(c) == 4):6} de sus {len(its):6}; {facts}', flush=True)
    order = {u: n for n, u in enumerate([*ea.PAGES, *niddesa])}
    with open(ea.PATH, 'w', encoding='utf-8') as fh:
        fh.write('{\n "qué es": "Qué párrafos del Yamaka y qué versos del Cūḷaniddesa imprime la PTS, y con qué '
                 'palabras suyas (foureditions.alignment.ee_apart_build)",\n "unidades": {\n')
        fh.write(',\n'.join(f'  {json.dumps(u, ensure_ascii=False)}: {json.dumps(whole[u], ensure_ascii=False)}'
                            for u in sorted(whole, key=order.get)))
        fh.write('\n }\n}\n')
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
