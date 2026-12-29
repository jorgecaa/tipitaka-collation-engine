#!/usr/bin/env python3
"""quarantine_release — the units in quarantine that can be collated (layer).

The unit table puts a row in quarantine by one edition alone: when its text of the Siamese edition is not known, is of another
unit, or has lines that another row claims too. The unit was then left out for the five editions, and nothing told the
reader so (Jorge, 2026-12-29). AN 9.1 shares nine words in ten with each of the four, and its variants were not shown.

A row is released when two editions of the four or more, at the place the table gives them, share `ALIKE` of the words of the
base, and none of its passages of the VRI is of a unit already collated. A locator of Kᵉ or Sᵉ is left aside (`sin`) where

- the edition shares there less than `BAR` of the base's words, the quarantine's own bar: it is another text; or
- half or more of its lines are claimed by another row too: whose they are is not known.

Such an edition is then `unavailable` in the notes, not `absent`: nobody has looked for the unit in it. For the same reason a
released row loses `ke:ausente`, that the table gives to every row without a Cambodian locator. What `edge_spans` finds
between the locators of the neighbours can give it one, so that layer is made again after this one.

Eᵉ and Cᵉ go by pages, and the collation itself sets aside a text that is not the unit's. In the Saṃyutta and the Aṅguttara the
citation of the PTS is left aside too where the P mark of the VRI says another page: SN 35.90 was cited by page 87, of
SN 35.108, and is on 64. The collation takes the page from the mark then (`collate.PTS_SNAN_UNCITED_BY_VRI`). One page after the
mark is right as often, and stays. A released row is still passed over when the window of a unit that was never in
quarantine is closed (`collate.passed_over`).

The layer is `editorial/cotejo/cuarentena-liberada.json`: for each unit the share of each edition, the locators left aside and
why. `config.unit_table` applies a row only while the table still has the quarantine and those locators; the table itself
is not touched.

    python3 -m foureditions.alignment.quarantine_release            # summary
    python3 -m foureditions.alignment.quarantine_release --escribe  # write the layer (seconds, three processes)
    python3 -m foureditions.alignment.edge_spans --escribe          # and then these two
    python3 -m foureditions.alignment.ce_windows_build --write
"""
from __future__ import annotations

import collections
import json
import multiprocessing
import re
import sys

from foureditions.config import unit_table

ALIKE, BAR = 0.6, 0.5
EDITIONS = {'se': 'se', 'ke': 'ke', 'pts': 'pts', 'bjt': 'bjt'}
WORKERS = 3
_UNITS: list = []

_NASAL = re.compile(r'[ṃṅñṇnm](?=[kgcjṭḍtdpb])|[ṃṅ]')


def form(word: str) -> str:
    """A word by its letters alone, with one nasal before a consonant and at the end."""
    return re.sub('m$', 'M', _NASAL.sub('M', ''.join(c for c in word.lower().replace('ṁ', 'ṃ') if c.isalpha())))


def share(base: list, text: list) -> float:
    """How many of the words of `base` are in `text`, from 0 to 1."""
    there = {form(w) for w in text}
    return sum(form(w) in there for w in base) / len(base) if base else 0.0


def lines_of(row: dict) -> set:
    """The lines of a locator, that may have several pieces."""
    out = set()
    for piece in str((row or {}).get('lines') or '').split(';'):
        ends = [int(n) for n in re.findall(r'\d+', piece)]
        if ends:
            out.update(range(ends[0], ends[-1] + 1))
    return out


def claimed_too(units: list, edition: str) -> dict:
    """`{unit: how much of its locator another row claims, from 0 to 1}`, for the rows in quarantine."""
    rows = collections.defaultdict(list)
    for u in units:
        lines = lines_of(u.get(edition))
        if lines:
            rows[u[edition].get('file')].append((min(lines), max(lines), lines, u))
    out = {}
    for group in rows.values():
        for a, b, lines, u in group:
            if 'quarantine' in (u.get('flags') or ()):
                out[u['id']] = max((len(lines & other) / len(lines) for x, y, other, v in group
                                    if v is not u and x <= b and y >= a), default=0.0)
    return out


def decide(shares: dict, claimed: dict) -> dict | None:
    """What the layer says of a row: `{edition: why its locator is left aside}`, or None if it stays in quarantine."""
    if sum(x >= ALIKE for x in shares.values()) < 2:
        return None
    return {e: 'otro texto' if shares[e] < BAR else 'líneas de otra fila'
            for e in ('ke', 'se') if e in shares and (shares[e] < BAR or claimed.get(e, 0) >= 0.5)}


def other_page(u: dict) -> bool:
    """Whether the citation of the PTS and the P mark of the VRI at the row's paragraph are of different pages."""
    if u.get('book') not in ('SN', 'AN'):
        return False
    cited = re.match(r'\w+ [ivx]+ (\d+)', (u.get('pts') or {}).get('ref') or '')
    mark = (((u.get('cst') or {}).get('pages') or {}).get('pts') or {}).get('page')
    return bool(cited and mark) and int(cited.group(1)) - int(mark) not in (0, 1)


def _shares(i: int) -> tuple:
    from foureditions.alignment import collate
    texts = collate.texts(_UNITS, i)
    base = (texts.get('vri') or '').split()
    return i, {e: round(share(base, texts[k].split()), 2) for e, k in EDITIONS.items() if texts.get(k)}


def pieces(name: str, span: list, passages: list) -> set:
    """The lines of `span`, each by its file, its passage of the VRI and its place there. A passage is often cut between two
    units, before the title of the second."""
    by_number, out = collections.defaultdict(list), set()
    for k, whole in enumerate(passages):
        by_number[whole.number].append(k)
    for x in span:
        for k in by_number[x.number]:
            at = passages[k].text.find(x.text) if x.text else -1
            if at >= 0:
                for line in x.text.split('\n'):
                    out.add((name, k, at))
                    at += len(line) + 1
                break
    return out


def _passages(i: int) -> set:
    from foureditions.alignment import collate
    name = (_UNITS[i].get('cst') or {}).get('file')
    span = collate._vri_span(_UNITS, i)
    return pieces(name, span, collate._passages(name)[0]) if span else set()


def measured() -> dict:
    """The layer worked out anew from the table as it is on disk. What is made from it (the locators of `edge_spans`, the
    windows of Cᵉ) is not looked at, nor the layer itself: made twice, it is the same."""
    from foureditions.alignment import collate
    kept = unit_table.RELEASED, unit_table.EDGES, collate.CE_WINDOWS
    unit_table.RELEASED = unit_table.EDGES = ''
    collate.CE_WINDOWS = False
    try:
        return _measured()
    finally:
        unit_table.RELEASED, unit_table.EDGES, collate.CE_WINDOWS = kept
        collate._TABLE = None


def _measured() -> dict:
    global _UNITS
    from foureditions.alignment import collate, own_path
    from foureditions.apparatus import collated
    _UNITS = collate._TABLE = unit_table.load(collate.TABLE)
    order = {u['id']: i for i, u in enumerate(_UNITS)}
    ids = [u['id'] for f in collated.nikaya_files() for u in collated.units_of(f)]
    files = {(_UNITS[order[x]].get('cst') or {}).get('file') for x in ids if collate.in_quarantine(_UNITS[order[x]])}
    taken = {p for x in ids if not collate.in_quarantine(_UNITS[order[x]]) and not own_path.whole(x)
             and _UNITS[order[x]]['cst']['file'] in files for p in _passages(order[x])}
    wanted = [order[x] for x in ids if collate.in_quarantine(_UNITS[order[x]]) and not own_path.whole(x)]
    with multiprocessing.get_context('fork').Pool(WORKERS) as pool:
        found = dict(pool.imap_unordered(_shares, wanted, 8))
    claimed = {e: claimed_too(_UNITS, e) for e in ('ke', 'se')}
    out = {}
    for i in wanted:
        u, passages = _UNITS[i], _passages(i)
        aside = decide(found[i], {e: claimed[e].get(u['id'], 0) for e in claimed})
        if aside is None or not passages or passages & taken:
            continue
        taken |= passages
        if other_page(u):
            aside['pts'] = 'otra página que la marca de la VRI'
        out[u['id']] = {'comparte': found[i], 'sin': {
            e: {'antes': unit_table._locator(u, e), 'por': why} for e, why in aside.items()}}
    return out


if __name__ == '__main__':
    if '--escribe' in sys.argv:
        made = measured()
        with open(unit_table.RELEASED, 'w', encoding='utf-8') as fh:
            json.dump(made, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write('\n')
    data = unit_table.released_rows()
    print(f'{len(data)} unidades salen de la cuarentena')
    for (e, why), n in sorted(collections.Counter(
            (e, x['por']) for d in data.values() for e, x in d['sin'].items()).items()):
        print(f'  {n} sin su localizador de {e}: {why}')
