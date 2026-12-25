"""Whether each paragraph of the VRI falls opposite its own in the Mahāsaṅgīti (docs/PLAN-ms-mapeo-1a1.md, «Párrafo por
párrafo»).

    python3 -m foureditions.research.measure_ms_paragraphs [--workers 3]

The windows of Mᵉ are set at the two ends of a unit, not at each paragraph; this measures what happens inside. Two ways,
each with the windows the collation uses:

- every book but the Paṭṭhāna (`ms_books`): the paragraphs of eight words or more, by their paired words. `whole`: half of
  them or more are paired, and no two neighbours are more than `GAP` words apart in Mᵉ. In the Vinaya and the Abhidhamma,
  also how far the paragraph is from the division of Mᵉ with its number (`msdiv` in SuttaCentral's reference files), which
  the pairing does not read. The numbers of the two editions are matched in their order; where one of them counts
  otherwise the mark is far and the text is right;
- the Paṭṭhāna (`patthana_windows`): each section, by the share of the VRI's words paired in its window.

Writes `research/ms_mapping/paragraphs.json` and, with the paragraphs that are not whole, `paragraphs.tsv`. It changes
nothing of the collation.
"""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import functools
import json
import multiprocessing
import os
import re

from foureditions.config.runtime import project_path
from foureditions.sources import ms, ms_books as mb, vri

GAP, WORDS, NEAR = 30, 8, 5
OUT = project_path('research', 'ms_mapping', 'paragraphs')
FIELDS = ('book', 'paragraph', 'units', 'words', 'paired', 'gap', 'text')


def books() -> list:
    """The VRI's books whose Mᵉ is read by the mapping of the whole book."""
    return [f for f in mb.table() if not re.match(r'abh03m(7|8|9|10|11)\b', f)]


@functools.lru_cache(maxsize=1)
def _references() -> dict:
    return {x[:-len('_reference.json')]: os.path.join(d, x) for d, _, fs in os.walk(ms.REFERENCE) for x in fs
            if x.endswith('_reference.json')}


def _marks(book: str, al: dict) -> list:
    """`[(index in al['ms'], number)]` of the divisions of Mᵉ, in order."""
    first, out = {}, []
    for r, word in enumerate(al['ms']):
        first.setdefault(word[1], r)
    for sc in mb.table()[book]:
        if sc in _references():
            with open(_references()[sc], encoding='utf-8') as fh:
                for key, value in json.load(fh).items():
                    out += [(first[key], n) for n in re.findall(r'\bmsdiv(\d+)', value) if key in first]
    return sorted(out)


def book(name: str) -> tuple:
    """`(book, counts, paragraphs that are not whole)`."""
    from foureditions.alignment import collate as co
    units = co._units()
    _, _, vri_of, pairs = mb.unit_runs(name, units)
    al, paragraphs = mb.book_alignment(name), list(vri.paragraphs(name))
    place = {r: q for q, r in enumerate(al['ms_letter'])}
    words = collections.defaultdict(list)
    for t, (n, _) in enumerate(al['vri']):
        words[n].append(t)
    counts, rows = collections.Counter(), []
    for n, ts in words.items():
        if len(ts) < WORDS:
            continue
        there = [place[pairs[t]] for t in ts if t in pairs]
        gap = max((abs(b - a) for a, b in zip(there, there[1:])), default=0)
        counts['paragraphs'] += 1
        if 2 * len(there) >= len(ts) and gap <= GAP:
            counts['whole'] += 1
            continue
        own = [units[i]['id'] for i, (a, b) in vri_of.items() if a < ts[-1] + 1 and ts[0] < b]
        counts['not whole, in a unit' if own else 'not whole, in no unit'] += 1
        rows.append(dict(zip(FIELDS, (name, paragraphs[n].number, ' · '.join(own), len(ts), len(there), gap,
                                      paragraphs[n].text[:100]))))
    if name.startswith(('vin', 'abh')):
        marks = _marks(name, al)
        numbered = [n for n in sorted(words) if re.fullmatch(r'\d+', paragraphs[n].number or '')
                    and (n == 0 or paragraphs[n - 1].number != paragraphs[n].number)]
        same = difflib.SequenceMatcher(None, [paragraphs[n].number for n in numbered], [x for _, x in marks], autojunk=False)
        for a, b, size in same.get_matching_blocks():
            for k in range(size):
                got = next(((i, pairs[t]) for i, t in enumerate(words[numbered[a + k]][:25]) if t in pairs), None)
                off = abs(got[1] - got[0] - marks[b + k][0]) if got else None
                counts['marks'] += 1
                counts['marks: near' if off is not None and off <= NEAR else 'marks: far'] += 1
    return name, dict(counts), rows


@functools.lru_cache(maxsize=1)
def _windows() -> dict:
    from foureditions.alignment import patthana_windows as pw
    return pw.load()


def sections(unit: str) -> list:
    """The share of the VRI's words paired in each section of a unit of the Paṭṭhāna; None without Mᵉ."""
    from foureditions.alignment import patthana_windows as pw, sequences
    from foureditions.apparatus.collated import letters
    out = []
    for s in pw.sections(unit, _windows()):
        if 'ausente' in s['vri']:
            continue
        a, b = ([] if 'ausente' in s[e] else [w for w in letters(pw.text_of(s, e).replace('…', ' ').split()) if w]
                for e in ('vri', 'ms'))
        out.append((len(a), sum(x[2] for x in sequences.blocks(a, b))) if b else None)
    return out


def measure(names: list, workers: int = 3) -> tuple:
    units = list(dict.fromkeys(s['unidad'] for s in _windows()['secciones']))       # read once, before the fork
    with multiprocessing.get_context('fork').Pool(workers) as pool:
        got = sorted(pool.imap_unordered(book, sorted(names, key=lambda f: -len(mb.table()[f])), chunksize=1))
        cut = [x for r in pool.imap_unordered(sections, units, chunksize=1) for x in r]
    total = collections.Counter()
    for _, c, _ in got:
        total.update(c)
    with_ms = [x for x in cut if x]
    patthana = {'sections': len(cut), 'without Mᵉ': len(cut) - len(with_ms), 'words': sum(a for a, _ in with_ms),
                'paired': round(sum(b for _, b in with_ms) / sum(a for a, _ in with_ms), 4),
                'lowest': round(min(b / a for a, b in with_ms), 3)}
    return {'all': dict(total), 'Paṭṭhāna': patthana, 'books': {n: c for n, c, _ in got}}, [r for _, _, rs in got for r in rs]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--workers', type=int, default=3)
    result, rows = measure(books(), p.parse_args(argv).workers)
    with open(OUT + '.json', 'w', encoding='utf-8') as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    with open(OUT + '.tsv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, FIELDS, delimiter='\t', lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print(json.dumps({k: result[k] for k in ('all', 'Paṭṭhāna')}, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
