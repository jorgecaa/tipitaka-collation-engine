#!/usr/bin/env python3
"""ke_spans — join the gaps of multi-span Cambodian locators (layer).

`ke-loci.tsv` (built by the Camboya project from its Khmer–Thai passage
alignment) gives 535 units a locator of several spans in one file
(`15-dn2.txt:4261-4441;4511-4573;4602-4658`). The lines between the spans
are left out of the unit, and the collation then prints «Kᵉ omits» where the
Cambodian edition does carry the text: on single-span loci Kᵉ omits 0.58 %
of base words (Sᵉ 0.52 %), on multi-span loci 1.83 % (`PLAN-khmer-fase3.md`
§8.3). Jorge, 2026-11-20: «Localizadores de varios tramos: hazlo».

A gap is joined to the unit when all of these hold:

- no other unit's Cambodian locator claims any of its lines;
- its body text has at least `MIN_WORDS` distinct words of four or more
  letters (fewer cannot be measured);
- at least `SHARE` of that vocabulary is in the unit's own VRI span, and
  strictly more than in the previous and the next unit's VRI span.

Measured over the 861 gaps (2026-11-20): none is claimed by another unit;
801 pass; 38 share as much or more with a neighbour (formulaic Vinaya and
Saṃyutta text: undecidable by vocabulary), 11 have under five words, 10
share less than half with any unit (Paṭṭhāna lists, SN 35.100, SN 35.195-197)
and 1 is a neighbour's (Dhātuk I.15) — those 61 stay as they are.

The layer is `editorial/khmer/tramos.json`; `build_foureditions` applies an
entry only while the table still has its `antes` locator, flag
`ke:tramos-unidos`. The Camboya project's table is not touched.

    python3 -m foureditions.alignment.ke_spans            # summary
    python3 -m foureditions.alignment.ke_spans --escribe  # write the layer (~15 min)
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict

from foureditions.config.paths import load_paths

LAYER = os.path.join(str(load_paths().editorial), 'khmer', 'tramos.json')
MIN_WORDS = 5
SHARE = 0.5


def _vocabulary(t: str) -> set:
    t = re.sub(r'[^\w\s]', ' ', t.replace('ṁ', 'ṃ').lower())
    return {w for w in t.split() if len(w) > 3}


def _spans(lines: str) -> list:
    out = []
    for piece in lines.split(';'):
        low, _, high = piece.partition('-')
        out.append((int(low), int(high or low)))
    return out


def _locator(spans: list) -> str:
    return ';'.join(f'{a}-{b}' for a, b in spans)


def table() -> dict:
    """The Camboya project's locators (`ke-loci.tsv`), before this layer:
    measuring the rebuilt table would measure the joined locators."""
    import csv
    from foureditions.config.runtime import project_path
    path = os.path.join(project_path('khmer'), 'ke-loci.tsv')
    out = {}
    with open(path, encoding='utf-8') as fh:
        for row in csv.DictReader(fh, delimiter='\t'):
            f, _, lines = (row.get('ke_loc') or '').partition(':')
            if lines:
                out[row['id']] = {'file': f, 'lines': lines}
    return out


def gaps() -> list:
    """Every gap of every multi-span locator, measured."""
    from foureditions.alignment import collate
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import ke

    units = collate._units()
    loci = table()
    claimed = defaultdict(list)
    for u in units:
        k = loci.get(u['id']) or {}
        if k.get('lines'):
            for a, b in _spans(k['lines']):
                claimed[k['file']].append((a, b, u['id']))
    cache = {}

    def vri(i):
        if not 0 <= i < len(units):
            return set()
        if i not in cache:
            cache[i] = _vocabulary(collate.complete_vri_text(units, i) or '')
        return cache[i]

    out = []
    for i, u in enumerate(units):
        k = loci.get(u['id']) or {}
        if ';' not in (k.get('lines') or ''):
            continue
        spans = _spans(k['lines'])
        for (_, b1), (a2, _) in zip(spans, spans[1:]):
            lo, hi = b1 + 1, a2 - 1
            others = sorted({x for a, b, x in claimed[k['file']]
                             if x != u['id'] and a <= hi and b >= lo})
            body = pn.normalize(ke._body_of(f"{k['file']}:{lo}-{hi}"), 'ke',
                                fold_case=False) if lo <= hi else ''
            g = _vocabulary(body)
            share = lambda j: round(len(g & vri(j)) / len(g), 3) if g else None
            own, prev, nxt = share(i), share(i - 1), share(i + 1)
            ok = (not others and len(g) >= MIN_WORDS and own >= SHARE
                  and own > (prev or 0) and own > (nxt or 0))
            out.append({'id': u['id'], 'file': k['file'], 'lo': lo, 'hi': hi,
                        'otros': others, 'vocabulario': len(g), 'propia': own,
                        'anterior': prev, 'siguiente': nxt, 'une': ok})
        print(u['id'], file=sys.stderr, flush=True)
    return out


def layer(measured: list) -> dict:
    """Per unit: the table's locator, the joined one and its gaps."""
    loc = table()
    by = defaultdict(list)
    for g in measured:
        by[g['id']].append(g)
    out = {}
    for uid, gs in by.items():
        if not any(g['une'] for g in gs):
            continue
        k = loc[uid]
        spans = _spans(k['lines'])
        joined = [spans[0]]
        for g, nxt in zip(gs, spans[1:]):
            if g['une']:
                joined[-1] = (joined[-1][0], nxt[1])
            else:
                joined.append(nxt)
        out[uid] = {'antes': f"{k['file']}:{k['lines']}",
                    'ke_loc': f"{k['file']}:{_locator(joined)}",
                    'huecos': gs}
    return out


def load() -> dict:
    if not os.path.exists(LAYER):
        return {}
    return json.load(open(LAYER, encoding='utf-8'))


if __name__ == '__main__':
    if '--escribe' in sys.argv:
        data = layer(gaps())
        os.makedirs(os.path.dirname(LAYER), exist_ok=True)
        with open(LAYER, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write('\n')
    data = load()
    hs = [g for d in data.values() for g in d['huecos']]
    print(f'{len(data)} unidades; huecos unidos {sum(g["une"] for g in hs)} '
          f'de {len(hs)} en esas unidades')
