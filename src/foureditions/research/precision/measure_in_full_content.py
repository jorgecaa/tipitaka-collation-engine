"""What do the editions read INSIDE a passage they write out where the VRI abbreviates?
(docs/PLAN-peyyalas-ce.md, phase 5; 2026-12-23).

At a mark of the VRI there is no base to collate with, and a variant inside the passage is said
nowhere. Two comparisons, both kept out of the XML (decision D4):

- **between editions**: where two or more write the passage at the same mark, each with the first
  of them in the order Cᵉ, Sᵉ, Kᵉ, Eᵉ;
- **with the VRI**: where Cᵉ writes alone, with the same passage as the VRI writes it whole
  elsewhere, found as `alignment/expansion.py` finds it: by the words before the mark and those
  after it, never by what Cᵉ reads. **That text is borrowed**, and each row says so and cites its
  place. Every place is looked at: with more than one text among them, nothing is compared.

Word division and sandhi that count as the same reading (`collate.same_reading`) give no row. Two
passages with less than `ALIKE` of their words in common are not compared. What an edition lacks
in a passage it writes only in part may be its abbreviation: kind `lacks, written in part`. What it
lacks at the first or last word of the passage may be where the passage was cut (AN 5.253, the
borrowed text goes on to the next item of the list): kind `lacks, at the edge`.

    python -m foureditions.research.precision.measure_in_full_content --list units [--procesos 4]
    python -m foureditions.research.precision.measure_in_full_content --sample

Writes `research/precision/in_full_content_<list>.tsv` and `_summary.json`; `--sample`, from all
the lists measured, `in_full_content_sample.tsv`: 40 rows, up to 20 with the VRI and the rest
between editions, with the column `judgement` empty. **No verdict is given.** Named `measure_` to
stay outside the fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import glob
import json
import multiprocessing
import os
import random
import time

from foureditions.research.precision.measure_gate_divisions import _collate, _table
from foureditions.research.precision.measure_peyyala_ce import units
from foureditions.research.precision.measure_pts_start import OUT_DIR

ORDER = ('Ce', 'Se', 'Ke', 'Ee')
EDITION = {'Ce': 'bjt', 'Se': 'se', 'Ke': 'ke', 'Ee': 'pts'}
ALIKE = 0.5
PLACES = 400                # places of the VRI looked at for one key; as many, and it is too common
CONTEXT = 4
COLUMNS = ['unit', 'mark', 'comparison', 'words A', 'words B', 'edition A', 'edition B', 'kind',
           'before', 'A reads', 'B reads', 'after', 'page A', 'page B', 'places of the VRI']
SAMPLE, SEED = 20, 20261223


def compare(co, a: list, b: list) -> list:
    """`[(i1, i2, j1, j2)]`: the stretches where the two word lists do not read the same."""
    x, y = ([co.canonical_sandhi(w) for w in t] for t in (a, b))
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if op != 'equal' and not (op == 'replace' and co.same_reading(
                ' '.join(a[i1:i2]), ' '.join(b[j1:j2]))):
            out.append((i1, i2, j1, j2))
    return out


def kind_of(found: tuple, a: list, b: list, part_a: bool, part_b: bool) -> str:
    i1, i2, j1, j2 = found
    if i1 < i2 and j1 < j2:
        return 'reads'
    if part_a if i1 == i2 else part_b:
        return 'lacks, written in part'
    edge = (i1 == 0 and j1 == 0) or (i2 == len(a) and j2 == len(b))
    return 'lacks, at the edge' if edge else 'lacks'


def alike(co, a: list, b: list) -> float:
    x, y = ([co.canonical_sandhi(w) for w in t] for t in (a, b))
    return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()


def borrowed(co, before: str, after: str) -> tuple:
    """(the passage as the VRI writes it elsewhere, its places) or (None, why not)."""
    from foureditions.alignment import expansion as ex, index
    tail = ex._words(after)[:8]
    tails = [(d, tail[d:d + 3]) for d in range(5) if len(tail[d:d + 3]) == 3]
    if not tails:
        return None, 'the VRI has no words after its mark'
    for key in ex.keys(before):
        hits, texts = index.search('vri', key, PLACES), collections.defaultdict(list)
        head = ex._words(key)
        for row, cite, _ in hits:
            ws, k = ex._words(index.neighbors('vri', row, ex.PAGES)), 0
            k = ex._index(ws, head)
            if k < 0:
                continue
            start = k + len(head)
            for d, words in tails:
                j = ex._index(ws, words, start)
                if 0 <= j and j - k <= ex.LIMIT:
                    body = ws[start:max(start, j - d)]
                    if body and not any(w in ex._MARK for w in body):
                        texts[co.canonical_sandhi(' '.join(body))].append((cite, body))
                    break
        if texts:
            if len(hits) >= PLACES:
                return None, 'too many places in the VRI'
            if len(texts) > 1:
                return None, 'the VRI writes it with more than one text'
            found = next(iter(texts.values()))
            return found[0][1], list(dict.fromkeys(c for c, _ in found))
    return None, 'not written whole elsewhere in the VRI'


def _vri_page(cite: str) -> str:
    """`s0201m:12` with the page of the Burmese edition where the paragraph begins."""
    from foureditions.sources import vri
    file, _, number = cite.rpartition(':')
    p = vri.paragraph(file, number)
    page = p.pages.get('M') if p else None
    return f'{cite} (M {page})' if page else cite


def _page(co, words: list, i1: int, i2: int, extent: dict, sheets: list) -> str:
    """The sheet the words are on: the passage's (`Variant.extent`) or, if it takes several, the
    only one with the words and their neighbours; `first … last` when that is not known."""
    first, last = extent.get('from', ''), extent.get('to', '')
    if first == last or not (first and last):
        return first or last
    refs = [r for r, _ in sheets]
    if first in refs and last in refs:
        near = co.canonical_sandhi(' '.join(words[max(0, i1 - 2):i2 + 2]))
        on = [r for r, text in sheets[refs.index(first):refs.index(last) + 1]
              if near and near in co.canonical_sandhi(co._for_collation(text))]
        if len(on) == 1:
            return on[0]
    return f'{first} … {last}'


def one(uid: str) -> tuple:
    co, count, rows = _collate(), collections.Counter(), []
    try:
        U, sheets = co._units(), {}
        txt = co.texts(U, co.locate(U, uid), {}, sheets=sheets)
        notes = co.variantes(txt, {}, sheets)
        at = {n for n in co.base_marks(txt[co.BASE])}
        base = co._for_collation(txt[co.BASE]).split()
    except Exception as e:
        return [], count, f'{uid}: {type(e).__name__}: {e}'
    passages = collections.defaultdict(dict)
    for v in notes:
        for s, (reading, partial, extent) in co.written_out(v).items():
            if s in ORDER:
                words = reading.split()[len(v.base.split()):]
                if words:
                    passages[v.position][s] = (words, partial, extent)

    def told(position, kind, sa, a, sb, b, page_b=None, places=''):
        (wa, pa, ea), (wb, pb, eb) = a, b
        pages = lambda s: sheets.get(co.ADDRESS_SHEETS + EDITION[s]) or []        # noqa: E731
        count[f'{kind}: passages'] += 1
        if alike(co, wa, wb) < ALIKE:
            count[f'{kind}: not the same passage'] += 1
            return
        count[f'{kind}: compared'] += 1
        count[f'{kind}: words of A'] += len(wa)
        found = compare(co, wa, wb)
        count[f'{kind}: the same all through'] += not found
        for i1, i2, j1, j2 in found:
            rows.append(dict(zip(COLUMNS, (
                uid, position, kind, len(wa), len(wb), sa, sb,
                kind_of((i1, i2, j1, j2), wa, wb, pa, pb),
                ' '.join(wa[max(0, i1 - CONTEXT):i1]), ' '.join(wa[i1:i2]), ' '.join(wb[j1:j2]),
                ' '.join(wa[i2:i2 + CONTEXT]), _page(co, wa, i1, i2, ea, pages(sa)),
                page_b or _page(co, wb, j1, j2, eb, pages(sb)), places))))

    for position, here in sorted(passages.items()):
        have = [s for s in ORDER if s in here]
        for s in have[1:]:
            told(position, 'between editions', have[0], here[have[0]], s, here[s])
        if have == ['Ce']:
            count['with the VRI: Cᵉ alone'] += 1
            if position not in at:
                count['with the VRI: no mark at the word'] += 1
                continue
            body, places = borrowed(co, ' '.join(base[max(0, position - 12):position]),
                                    ' '.join(base[position:position + 12]))
            if body is None:
                count[f'with the VRI: {places}'] += 1
                continue
            told(position, 'with the VRI', 'Ce', here['Ce'], 'VRI, borrowed', (body, False, {}),
                 _vri_page(places[0]), len(places))
    return rows, count, None


def sample() -> None:
    rows = {}
    for path in sorted(glob.glob(os.path.join(OUT_DIR, 'in_full_content_*.tsv'))):
        if not path.endswith('_sample.tsv'):
            with open(path, encoding='utf-8', newline='') as fh:
                for r in csv.DictReader(fh, delimiter='\t'):
                    rows[tuple(r.values())] = r
    rng, out = random.Random(SEED), []
    for kind, size in (('with the VRI', SAMPLE), ('between editions', 2 * SAMPLE)):
        here = [r for r in rows.values() if r['comparison'] == kind and r['kind'] in ('reads', 'lacks')]
        out += sorted(rng.sample(here, min(size - len(out) * (size > SAMPLE), len(here))), key=lambda r: (r['unit'], int(r['mark'])))
        print(kind, len(here), 'rows to draw from')
    _table(os.path.join(OUT_DIR, 'in_full_content_sample.tsv'), ['no', *COLUMNS, 'judgement'],
           [{'no': n, **r, 'judgement': ''} for n, r in enumerate(out, 1)])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--list', choices=('units', 'control', 'declared'), default='units')
    ap.add_argument('--sample', action='store_true')
    ap.add_argument('--procesos', type=int, default=min(4, os.cpu_count() or 1))
    a, t0 = ap.parse_args(), time.time()
    if a.sample:
        return sample()
    co, jobs = _collate(), [u for u, _ in units(a.list)]
    U = co._units()
    size = {u: len(co.complete_vri_text(U, co.locate(U, u)) or '') for u in jobs}
    longest = sorted(jobs, key=lambda u: -size[u])
    with multiprocessing.get_context('fork').Pool(a.procesos) as pool:
        got = dict(zip(longest, pool.imap(one, longest, chunksize=1)))
    rows = [r for u in jobs for r in got[u][0]]
    _table(os.path.join(OUT_DIR, f'in_full_content_{a.list}.tsv'), COLUMNS, rows)
    out = {'units': len(jobs), 'errors': [got[u][2] for u in jobs if got[u][2]],
           'counts': dict(sorted(sum((got[u][1] for u in jobs), collections.Counter()).items())),
           'rows': {f'{k[0]}: {k[1]}': n for k, n in sorted(collections.Counter(
               (r['comparison'], r['kind']) for r in rows).items())},
           'rows without a page': sum(not (r['page A'] and r['page B']) for r in rows),
           'rows on several pages': sum('…' in r['page A'] + r['page B'] for r in rows)}
    with open(os.path.join(OUT_DIR, f'in_full_content_{a.list}_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
