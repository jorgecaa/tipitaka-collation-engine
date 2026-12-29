# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The frequency of each XML reading in its edition's whole corpus (`freq`, 2026-11-24)."""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.frequency')

import collections
import functools
import html
import os
from pathlib import Path
import re
import sys

from foureditions.config.runtime import output_path, project_path

FOLDER = project_path('var', 'frecuencias')
EDITIONS = {'Ce': 'bjt', 'Ee': 'pts', 'Ke': 'ke', 'Se': 'se', 'Ms': 'ms'}
BASE = {'Be': 'vri'}

_RDG = re.compile(r'<rdg\b[^>]*/>')
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')
_FREQ = re.compile(r' freq="\d+"')
_CONCORD_FREQ = re.compile(r' concord-freq="[^"]*"')
_NOTE = re.compile(r'<note type="collation" ([^>]*)>(.*?)</note>', re.S)
_LEMMA = re.compile(r'<app lemma="([^"]*)"')
_VOWELS = set('aāiīuūeo')


def _like_base(a: dict) -> list:
    """The `concord` editions and those the collation reads as the base (`unknown="Ee:base"`):
    both are shown with the lemma, so both carry their frequency in `concord-freq` (2026-12-07)."""
    eds = (a.get('concord') or '').split()
    return eds + [s for s in re.findall(r'(?:^|\s)(\w+):base(?=\s|$)', a.get('unknown') or '')
                  if s not in eds]


def _safe_child(base_dir: str, name: str) -> Path:
    base = Path(base_dir).resolve()
    target = (base / name).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f'path escapes directory {base}: {target}')
    return target


@functools.lru_cache(maxsize=1 << 20)
def _word_key(w: str) -> str:
    from foureditions.alignment import collate as co
    return co.canonical_sandhi(w)


def _join(acc: str, w: str) -> str:
    if acc.endswith('ṃ'):
        if w[:1] in _VOWELS:
            return acc[:-1] + 'm' + w
        if w[:1] == 'ñ':
            return acc + 'y' + w[1:]
    return acc + w


def lemma_key(lemma: str) -> str:
    from foureditions.alignment import collate as co
    return co.canonical_sandhi(html.unescape(lemma))


def _prefix_hashes(strings: set) -> set:
    """The hashes of every proper prefix of `strings`. Only whether a run of words can still grow
    into one of them is asked: a collision lengthens the run, never changes a count (that asks
    `in strings`, exactly). The prefixes themselves took ~39 GB once the Mahāsaṅgīti's unreliable
    readings (up to 95,648 characters) were in the XML (2026-12-11)."""
    return {hash(r[:i]) for r in strings for i in range(1, len(r))}


def concord_counts(siglum: str, keys: set) -> dict:
    if siglum not in EDITIONS and siglum not in BASE:
        raise ValueError(f'unknown siglum {siglum}')
    prefixes = _prefix_hashes(keys)
    out = collections.Counter()
    with _safe_child(FOLDER, f'{siglum}.txt').open(encoding='utf-8') as fh:
        for line in fh:
            w = [_word_key(x) for x in line.split()]
            n = len(w)
            for i in range(n):
                acc = w[i]
                j = i
                while True:
                    if acc in keys:
                        out[acc] += 1
                    if hash(acc) not in prefixes and not (acc.endswith('ṃ')
                                                          and hash(acc[:-1] + 'm') in prefixes):
                        break
                    j += 1
                    if j == n:
                        break
                    acc = _join(acc, w[j])
    return {r: out[r] for r in keys}


def _pages(siglum: str):
    if siglum == 'Be':
        from foureditions.sources import vri
        for f in vri.files():
            for p in vri.pages(f.name):
                if p.text:
                    yield p.text, None
    elif siglum == 'Se':
        from foureditions.sources import se
        for v in se.volumes():
            for p in se.pages(v.number):
                if p.text:
                    yield p.text, None
    elif siglum == 'Ce':
        from foureditions.sources import bjt
        for b in bjt.books():
            for p in bjt.pages(b.name):
                if p and p.text:
                    yield bjt.clean(p.text), None
    elif siglum == 'Ee':
        from foureditions.sources import pts
        for b in pts.books():
            for p in pts.pages(b.book_no):
                if p and p.text:
                    yield p.text, b.abbr
    elif siglum == 'Ke':
        from foureditions.sources import ke
        for v in ke.volumes():
            for text in ke._page_bodies(ke._file_of_volume(int(v.number))).values():
                if text:
                    yield text, None
    elif siglum == 'Ms':
        from foureditions.sources import ms
        for sc in sorted(ms.archivos()):
            for _, text in ms.segments(sc, con_rotulos=True):
                if text:
                    yield text, None
    else:
        raise ValueError(f'unknown siglum {siglum}')


def corpus_lines(siglum: str):
    from foureditions.alignment import collate as co
    from foureditions.alignment import pali_norm as pn
    ed = {**EDITIONS, **BASE}[siglum]
    for text, book in _pages(siglum):
        t = pn.normalize(text, ed, libro=book) if book else pn.normalize(text, ed)
        line = ' '.join(co._for_collation(t).lower().split())
        if line:
            yield line


def have_tables() -> bool:
    return all(_safe_child(FOLDER, f'{s}.{x}').exists()
               for s in {**EDITIONS, **BASE} for x in ('tsv', 'txt'))


def span_counts(siglum: str, readings: set) -> dict:
    if siglum not in EDITIONS and siglum not in BASE:
        raise ValueError(f'unknown siglum {siglum}')
    prefixes = _prefix_hashes(readings)
    out = collections.Counter()
    with _safe_child(FOLDER, f'{siglum}.txt').open(encoding='utf-8') as fh:
        for line in fh:
            w = line.split()
            n = len(w)
            for i in range(n):
                acc = w[i]
                j = i
                while True:
                    if acc in readings:
                        out[acc] += 1
                    if hash(acc) not in prefixes:
                        break
                    j += 1
                    if j == n:
                        break
                    acc += w[j]
    return {r: out[r] for r in readings}


def _key(reading: str) -> str:
    return ''.join(html.unescape(reading).lower().split())


def _files(folder: str) -> list[Path]:
    return sorted(_safe_child(folder, f) for f in os.listdir(folder) if f.endswith('.mul.xml'))


def _read(path: Path) -> str:
    with path.open(encoding='utf-16', newline='') as fh:
        return fh.read()


def _rewrite(folder: str, files: list, change, stats: collections.Counter, what: str) -> None:
    """Each file through `change(text)`, written back only if it changed, and only if nothing but
    `what` changed (`freq`, `concord-freq`)."""
    for path in files:
        old = _read(path)
        new = change(old)
        if new == old:
            continue
        if _CONCORD_FREQ.sub('', _FREQ.sub('', new)) != _CONCORD_FREQ.sub('', _FREQ.sub('', old)):
            raise RuntimeError(f'{path}: marking {what} changed something else')
        tmp = _safe_child(folder, path.name + '.freq.tmp')
        with tmp.open('w', encoding='utf-16', newline='') as fh:
            fh.write(new)
        tmp.replace(path)
        stats[f'archivos reescritos ({what})'] += 1


def mark(folder: str = None) -> dict:
    """`freq` on every reading. `concord-freq` is not marked here: it reads the card (`unknown`),
    which is marked after this step; `mark_concord` writes it once the card is there."""
    folder = folder or output_path('tipitaka-collated')
    files = _files(folder)
    wanted = collections.defaultdict(set)
    for path in files:
        for m in _RDG.finditer(_read(path)):
            a = dict(_ATTR.findall(m.group(0)))
            if a.get('wit') in EDITIONS and a.get('reading'):
                k = _key(a.get('compared') or a['reading'])      # `compared`: `raw_form`
                if k:
                    wanted[a['wit']].add(k)
    freq = {}
    for s, keys in wanted.items():
        for k, n in span_counts(s, keys).items():
            freq[s, k] = n
    stats = collections.Counter()

    def put(m):
        tag = m.group(0)
        a = dict(_ATTR.findall(tag))
        s, r = a.get('wit'), a.get('compared') or a.get('reading')
        if s not in EDITIONS or not r or not _key(r):
            return tag
        n = freq[s, _key(r)]
        stats['lecturas con freq'] += 1
        stats['freq 0'] += n == 0
        tag = _FREQ.sub('', tag)
        return re.sub(r'( reading="[^"]*")', lambda x: f'{x.group(1)} freq="{n}"', tag, count=1)

    _rewrite(folder, files, lambda old: _RDG.sub(put, old), stats, 'freq')
    return dict(stats)


def mark_concord(folder: str = None) -> dict:
    """`concord-freq` on every note, from its `concord` and its card's `:base` (`_like_base`).
    Run after the card (`apparatus/unknown.py`): before it, `_like_base` read the card of the
    previous run, or none, and 9,548 notes of the XML of 2026-12-10 lacked an edition the card
    reads as the base (Jorge, 2026-12-10: «Hoy su contenido depende del orden en que se calculan
    las cosas. Resuelve este problema»). Every value is written anew, so running it twice gives
    the same XML."""
    folder = folder or output_path('tipitaka-collated')
    files = _files(folder)
    wanted_c = collections.defaultdict(set)
    for path in files:
        for m in _NOTE.finditer(_read(path)):
            a, lm = dict(_ATTR.findall(m.group(1))), _LEMMA.search(m.group(2))
            if lm and lemma_key(lm.group(1)):
                for s in _like_base(a):
                    if s in EDITIONS or s in BASE:
                        wanted_c[s].add(lemma_key(lm.group(1)))
    cfreq = {}
    for s, keys in wanted_c.items():
        for k, n in concord_counts(s, keys).items():
            cfreq[s, k] = n
    stats = collections.Counter()

    def put_note(m):
        attrs, body = m.group(1), m.group(2)
        attrs = _CONCORD_FREQ.sub('', attrs)
        a, lm = dict(_ATTR.findall(attrs)), _LEMMA.search(body)
        eds = [s for s in _like_base(a) if s in EDITIONS or s in BASE]
        if lm and eds and lemma_key(lm.group(1)):
            k = lemma_key(lm.group(1))
            vals = ' '.join(f'{s}:{cfreq[s, k]}' for s in eds)
            stats['ediciones en concord con frecuencia'] += len(eds)
            stats['concord-freq 0'] += sum(cfreq[s, k] == 0 for s in eds)
            attrs = re.sub(r'( concord="[^"]*")', lambda x: f'{x.group(1)} concord-freq="{vals}"',
                           attrs, count=1)
        return f'<note type="collation" {attrs}>{body}</note>'

    _rewrite(folder, files, lambda old: _NOTE.sub(put_note, old), stats, 'concord-freq')
    return dict(stats)


def main(argv: list) -> int:
    if argv[:1] == ['--corpus'] and len(argv) == 2:
        out = sys.stdout
        for line in corpus_lines(argv[1]):
            out.write(line + '\n')
        return 0
    if argv[:1] == ['--mark']:
        if not have_tables():
            print(f'missing frequency tables in {FOLDER}', file=sys.stderr)
            return 1
        print(mark(argv[1] if len(argv) > 1 else None), file=sys.stderr)
        print(mark_concord(argv[1] if len(argv) > 1 else None), file=sys.stderr)
        return 0
    print('usage: --corpus Be|Ce|Ee|Ke|Se|Ms  |  --mark [folder]', file=sys.stderr)
    return 2


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
