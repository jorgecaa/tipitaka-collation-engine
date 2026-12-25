"""What the collation receives of Cᵉ, before any change to how it is read, to compare it afterwards
(docs/PLAN-peyyalas-extendidos-ce.md, phase 0; 2026-12-25).

Two things:

- **sources**: the SHA-256 of every file of `data/raw/bjt-roman/`, and one over all of them;
- **texts**: for each unit of the lists of `measure_peyyala_ce`, the text of Cᵉ that
  `collate.texts` gives and each page it was read from, word by word as the collation numbers them.

    python -m foureditions.research.precision.measure_ce_texts --out ext_before
    python -m foureditions.research.precision.measure_ce_texts --compare ext_before ext_after

The units are those of `units` and `declared`; `reserved` is not read. Writes
`research/precision/peyyala_ce_<name>_sources.tsv`, `_texts.tsv` and `_texts_summary.json`.
**Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os

from foureditions.research.precision.measure_gate_divisions import _collate, _table
from foureditions.research.precision.measure_peyyala_ce import _path, units

LISTS = ('units', 'declared')
SOURCES = ['file', 'sha256']
TEXTS = ['unit', 'page', 'words', 'text']
WHOLE = 'whole'             # the row of the unit's text; the others are its pages


def sources() -> tuple:
    """([{file, sha256}], one SHA-256 over the names and the hashes)."""
    from foureditions.sources import bjt
    rows, total = [], hashlib.sha256()
    for f in sorted(os.listdir(bjt.CORPUS)):
        with open(os.path.join(bjt.CORPUS, f), 'rb') as fh:
            h = hashlib.sha256(fh.read()).hexdigest()
        rows.append({'file': f, 'sha256': h})
        total.update(f'{f} {h}\n'.encode())
    return rows, total.hexdigest()


def texts() -> tuple:
    """([{unit, page, words, text}], units read, units without Cᵉ)."""
    co = _collate()
    U, rows, seen, without = co._units(), [], [], []
    for uid in dict.fromkeys(u for which in LISTS for u, _ in units(which)):
        sheets = {}
        got = co.texts(U, co.locate(U, uid), {}, sheets=sheets).get('bjt')
        seen.append(uid)
        if not got:
            without.append(uid)
            continue
        for page, t in [(WHOLE, got), *sheets.get('bjt', [])]:
            rows.append({'unit': uid, 'page': page, 'words': len(t.split()), 'text': t})
    return rows, seen, without


def _sha(path: str) -> str:
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def run(name: str) -> None:
    files, total = sources()
    rows, seen, without = texts()
    _table(_path(f'{name}_sources.tsv'), SOURCES, files)
    _table(_path(f'{name}_texts.tsv'), TEXTS, rows)
    whole = [r for r in rows if r['page'] == WHOLE]
    summary = {'source files': len(files), 'sources sha256': total,
               'units': len(seen), 'units without Ce': without,
               'words': sum(r['words'] for r in whole), 'pages': len(rows) - len(whole),
               'texts sha256': _sha(_path(f'{name}_texts.tsv'))}
    with open(_path(f'{name}_texts_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def compare(before: str, after: str, show: int = 40) -> None:
    for kind, key in (('sources', ('file',)), ('texts', ('unit', 'page'))):
        def read(name):
            with open(_path(f'{name}_{kind}.tsv'), encoding='utf-8', newline='') as fh:
                return {tuple(r[k] for k in key): r for r in csv.DictReader(fh, delimiter='\t')}
        a, b = read(before), read(after)
        changed = [k for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)]
        print(kind, len(a), len(b), 'different:', len(changed))
        for k in changed[:show]:
            print('  ', *k, 'only before' if k not in b else 'only after' if k not in a else 'changed',
                  sep=' | ')


if __name__ == '__main__':
    csv.field_size_limit(10 ** 9)
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--out')
    ap.add_argument('--compare', nargs=2)
    a = ap.parse_args()
    if a.compare:
        compare(*a.compare)
    elif a.out:
        run(a.out)
    else:
        ap.error('--out or --compare')
