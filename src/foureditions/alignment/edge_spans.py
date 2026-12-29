#!/usr/bin/env python3
"""edge_spans — the locators of Kᵉ and Sᵉ that stop short of their unit (layer).

The unit table gives each unit its lines of the Cambodian and of the Siamese edition. Some end before the unit does, or
begin after it: SN 1.5 had the first stanza of Kᵉ (lines 93-98) and not the second (99-102), so that the edition said
nothing of `vuttari` and `saṅgātito`, that it prints twice (Jorge, 2026-12-29: «Se detecta el segundo, pero Ke no, siendo
que está»). Others have no locator at all, though their text is printed between those of their neighbours. `ke_spans`
joins the gaps inside one locator; here the gaps between two are given to the unit they belong to.

The text between two consecutive locators of a file, with what stands on both sides, is aligned against the base of both
units and of those between them that have none. A line is of the unit its words match. It is given to it when, from the
locator's edge to the last such line, there are `MIN` words or more and `SHARE` of them are the unit's own, in its order.
Headings do not count. What is of no unit stays out: the text of a commentary, a passage the base has elsewhere.

Rows in quarantine and the works collated by their own path (`own_path`) are not looked at. Eᵉ and Cᵉ go by pages, and their
edges are found by the aligner.

The layer is `editorial/cotejo/tramos-bordes.json`: for each unit and edition the locator the table has (`antes`, empty
if none) and the one read (`ahora`). `config.unit_table` applies a row only while the table still has its `antes`; the
table itself is not touched.

    python3 -m foureditions.alignment.edge_spans            # summary
    python3 -m foureditions.alignment.edge_spans --escribe  # write the layer (about a minute, three processes)
"""
from __future__ import annotations

import collections
import json
import multiprocessing
import sys

from foureditions.config import unit_table

MIN, SHARE = 3, 0.5
SIDE = 400              # words of each neighbour aligned with the gap
SENTENCE = 3            # lines looked at for the end of a sentence whose word is cut in two
BETWEEN = 30            # rows without a locator looked for in one gap, at most
WORKERS = 3
EDITIONS = ('ke', 'se')
_UNITS: list = []


def _plain(text: str, edition: str) -> list:
    from foureditions.alignment import collate, left_out, pali_norm
    return [left_out._plain(w) for w in collate._for_collation(pali_norm.normalize(text, edition)).split()]


def _base(i: int) -> list:
    from foureditions.alignment import collate
    text = collate.complete_vri_text(_UNITS, i)
    return _plain(text, 'vri') if text else []


def _body(edition: str, name: str) -> tuple:
    """`({line: its words}, the lines that are headings)` of a file, lines counted from 1."""
    from foureditions.sources import ke, se
    source = ke if edition == 'ke' else se
    out, headings = {}, set()
    if edition == 'ke':
        skip, heads = ke._page_headers(name), ke._heading_lines(name)
        running = ke._headers().get(name, set())
    else:
        skip, heads, running = se._note_goes_on(name), (), ()
    for k, line in enumerate(source._raw(name)):
        s = line.strip()
        if not s or line.startswith(('footnote:', 'page number:')) or se._SEPARATOR_REGEX.match(s) \
                or k in skip or s in running:
            continue
        words = _plain(s, edition)
        if words:
            out[k + 1] = words
            if k in heads:
                headings.add(k + 1)
    return out, headings


def edges(lines: str) -> tuple:
    """First and last line of a locator, that may have several pieces."""
    pieces = [p.split('-') for p in str(lines).split(';')]
    return int(pieces[0][0]), int(pieces[-1][-1])


def owners(base: list, words: list) -> list:
    """For each of `words`, the unit whose word it matches in `base` (`(word, unit)`), or None."""
    from foureditions.alignment import sequences
    out = [None] * len(words)
    for a, b, n in sequences.blocks([w for w, _ in base], words):
        out[b:b + n] = [unit for _, unit in base[a:a + n]]
    return out


def shares(gap: list, text: dict, headings: set, got: dict, units: list) -> list:
    """`(unit, first line, last line, words, words its own)` of a gap: `got` counts, per line, the owner of its words;
    `units` are the one before, those without a locator, and the one after. No line is given twice."""
    out, free = [], list(gap)
    for x in units:
        own = [n for n in free if n not in headings and got[n][x] >= max(1, SHARE / 2 * len(text[n]))]
        if not own:
            continue
        lines = [n for n in free if (x == units[0] or n >= own[0]) and (x == units[-1] or n <= own[-1])]
        if x == units[-1] and lines[-1] != gap[-1]:
            continue
        body = [n for n in lines if n not in headings]
        words, mine = sum(len(text[n]) for n in body), sum(got[n][x] for n in body)
        if words >= MIN and mine >= MIN and mine >= SHARE * words:
            out.append((x, lines[0], lines[-1], words, mine))
            free = [n for n in free if n > lines[-1]]
    return out


def grown(gap: list, text: dict, headings: set, given: list, x: int, base: list) -> tuple:
    """The share of `x`, a unit that had no locator, with the lines beside it that nobody was given and that are its own
    when they are aligned against its text alone. Two neighbours that tell the same story take each other's words: Vin
    IV.51, who killed his mother, and IV.52, who killed his father."""
    mine = next(g for g in given if g[0] == x)
    taken = [n for y, a, b, *_ in given if y != x for n in gap if a <= n <= b]
    low = max((n for n in taken if n < mine[1]), default=0)
    high = min((n for n in taken if n > mine[2]), default=gap[-1] + 1)
    lines = [n for n in gap if low < n < high]
    inside = [(w, n) for n in lines for w in text[n]]
    got = collections.defaultdict(collections.Counter)
    for (_, n), y in zip(inside, owners([(w, x) for w in base], [w for w, _ in inside])):
        got[n][y] += 1
    more = shares(lines, text, headings, got, [-1, x, -2])      # neither the first nor the last of the row
    return more[0] if more and more[0][3] > mine[3] and more[0][1] <= mine[1] and more[0][2] >= mine[2] else mine


def whole_words(gap: list, lines: tuple, others: set, broken) -> tuple:
    """`lines`, first and last, moved out to the end of a sentence where they cut a word in two («ādi-» / «kammikassāti .»,
    Vin I.13), `SENTENCE` lines at most and none of `others`. `broken` says of a line whether its last word goes on in the
    next, and with `stop` whether it ends a sentence."""
    first, last = lines
    if last in gap and broken(last):
        for n in gap[gap.index(last) + 1:][:SENTENCE]:
            if n in others:
                break
            last = n
            if broken(n, stop=True):
                break
    before = gap[:gap.index(first)] if first in gap else []
    if before and broken(before[-1]):
        for n in reversed(before[-SENTENCE:]):
            if n in others or broken(n, stop=True):
                break
            first = n
    return first, last


def _of_file(job: tuple) -> list:
    from foureditions.sources import ke, se
    edition, name, rows = job
    text, headings = _body(edition, name)
    numbers, out = sorted(text), []
    raw = (ke if edition == 'ke' else se)._raw(name)

    def broken(n: int, stop: bool = False) -> bool:
        line = raw[n - 1].strip()
        return line.endswith('.') if stop else bool(ke._BROKEN_RE.search(line))
    for (a1, b1, i), (a2, b2, j) in zip(rows, rows[1:]):
        gap = [n for n in numbers if b1 < n < a2]
        if sum(len(text[n]) for n in gap if n not in headings) < MIN:
            continue
        between = [k for k in range(i + 1, j) if _usable(k) and not (_UNITS[k].get(edition) or {}).get('lines')] \
            if i < j <= i + BETWEEN else []
        before = [w for n in numbers if a1 <= n <= b1 for w in text[n]][-SIDE:]
        after = [w for n in numbers if a2 <= n <= b2 for w in text[n]][:SIDE]
        inside = [(w, n) for n in gap for w in text[n]]
        reach = 2 * SIDE + len(inside)
        # a row in quarantine is not lengthened, but its text is told from its neighbours'
        silent = [k for k in range(i + 1, j) if k not in between] if i < j <= i + BETWEEN else []
        base = [(w, i) for w in _base(i)[-reach:]] + [(w, k) for k in sorted(between + silent) for w in _base(k)] \
            + [(w, j) for w in _base(j)[:reach]]
        whose = owners(base, before + [w for w, _ in inside] + after)[len(before):len(before) + len(inside)]
        got = collections.defaultdict(collections.Counter)
        for (_, n), x in zip(inside, whose):
            got[n][x] += 1
        given = shares(gap, text, headings, got, [i, *sorted(between + silent), j])
        for x in between:
            if any(g[0] == x for g in given):
                given = [grown(gap, text, headings, given, x, _base(x)) if g[0] == x else g for g in given]
        for x, first, last, words, mine in given:
            if _usable(x):
                taken = {n for y, a, b, *_ in given if y != x for n in gap if a <= n <= b}
                first, last = whole_words(gap, (first, last), taken, broken)
                out.append((edition, name, x, 'final' if x == i else 'principio' if x == j else 'sin tramo',
                            first, last, words, mine))
    return out


def _usable(i: int) -> bool:
    from foureditions.alignment import own_path
    return 'quarantine' not in (_UNITS[i].get('flags') or ()) and not own_path.whole(_UNITS[i]['id'])


def _reference(edition: str, name: str, line: int) -> str:
    from foureditions.sources import ke
    page = ke._line_pages(name)[line - 1] if edition == 'ke' else ''
    return f"({'Kh' if edition == 'ke' else 'Se'}) {int(name.split('-')[0])} {int(page) if page.isdigit() else ''}".strip()


def layer(found: list) -> dict:
    """`{unit: {edition: {'antes', 'ahora', 'palabras', 'propias'}}}`; `ref` where the unit had no locator."""
    out = {}
    for edition, name, x, side, first, last, words, mine in found:
        row = _UNITS[x].get(edition) or {}
        cell = out.setdefault(_UNITS[x]['id'], {}).setdefault(edition, {
            'antes': f"{row['file']}:{row['lines']}" if row.get('lines') else '',
            'ahora': f"{row['file']}:{row['lines']}" if row.get('lines') else '', 'palabras': 0, 'propias': 0})
        if side == 'sin tramo':
            cell.update(ahora=f'{name}:{first}-{last}', ref=_reference(edition, name, first))
        else:
            pieces = [list(edges(p)) for p in cell['ahora'].partition(':')[2].split(';')]
            if side == 'final':
                pieces[-1][1] = last
            else:
                pieces[0][0] = first
            cell['ahora'] = name + ':' + ';'.join(f'{a}-{b}' for a, b in pieces)
        cell['palabras'] += words
        cell['propias'] += mine
    return out


def measured() -> dict:
    """The layer worked out anew from the table as it is on disk."""
    global _UNITS
    from foureditions.alignment import collate
    # the table without this layer, for the collation as well
    _UNITS = collate._TABLE = unit_table.load(collate.TABLE, lengthened=False)
    jobs = []
    for edition in EDITIONS:
        files = collections.defaultdict(list)
        for i, u in enumerate(_UNITS):
            row = u.get(edition) or {}
            if row.get('lines') and _usable(i):
                files[row['file']].append((*edges(row['lines']), i))
        jobs += [(edition, name, sorted(rows)) for name, rows in files.items()]
    jobs.sort(key=lambda job: -len(job[2]))
    path, unit_table.EDGES = unit_table.EDGES, ''       # nor for `sources.ke`, that reads the starts of the units
    try:
        with multiprocessing.get_context('fork').Pool(WORKERS) as pool:
            found = [x for part in pool.imap_unordered(_of_file, jobs) for x in part]
    finally:
        unit_table.EDGES = path
    return layer(sorted(found, key=lambda x: (x[0], x[1], x[4])))


if __name__ == '__main__':
    if '--escribe' in sys.argv:
        made = measured()
        with open(unit_table.EDGES, 'w', encoding='utf-8') as fh:
            json.dump(made, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write('\n')
    data = unit_table.edges()
    for e in EDITIONS:
        cells = [d[e] for d in data.values() if e in d]
        print(f"{e}: {len(cells)} unidades, {sum(not c['antes'] for c in cells)} de ellas sin tramo antes; "
              f"{sum(c['palabras'] for c in cells)} palabras")
