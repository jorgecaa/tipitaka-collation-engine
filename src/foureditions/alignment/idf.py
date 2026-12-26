#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""idf — the rarity of each form of the canon, to weigh the matches when placing.

It is step 1 of [PLAN-idf.md](PLAN-idf.md): the cheap, deterministic one without a
model. What it solves, measured: the reviewer's placer scores each match
by the frequency of the word **inside the window** it compares
(`1/cuenta[w]`), and that weight swings in a way it should not —a word
rare in the canon that occurs twice here is worth half, and a common one that occurs once
is worth a whole—. This module gives the rarity **in the canon**, which does not depend on the
window: `idf(w) = log(N / (1 + df(w))) + 1`.

Three decisions, and all three are measured or reasoned:

**The documents are the units the module resolves: 5,438.** Of the 6,995
rows of the master table, 1,503 have no paranumber (67 with a file and without a
passage, and the rest without a `cst` block) and of the 5,492 that have one `vri.paragraph`
resolves 5,438 and fails on 54 for an ambiguous or missing number. Both kinds are
**declared** in the manifest: they are neither filled in nor silently discounted.

**The yardstick is that of PLACING**, `revision._for_locating`, not that of judging. With the
strict one, `paṭhaviṃ` and `pathaviṃ` would be two entries and the weight of the same
word would be split between two spellings; the apparatus tells them apart when judging,
which is another question.

**`df` is counted —in how many units it appears— and not just the times.** It is the
robust choice: a word that occurs twenty times in one sutta and nowhere else is rare in the
canon even if it is frequent in its corner.

The artefact is versioned with its manifest, like `enmiendas-pts.json`: if the
corpus moves and the table does not, `--novedades` and the test in `test_idf.py`
say so with the name of what changed.

Usage: `python3 idf.py --manifiesto` · `--novedades` · `--json`
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.idf')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import hashlib
import json
import math
import os
import sys

from foureditions.apparatus import revision as rev
from foureditions.sources import vri as vri

ROOT = workspace_root()
TABLE = project_path('foureditions.json')
ARTIFACT = project_path('idf-pali.json')
FORMULA = 'log(N / (1 + df)) + 1'

#: What the table keeps per form: `[df, veces]`.
_DF, _TIMES = 0, 1


def _units() -> list:
    with open(TABLE) as fh:
        return json.load(fh)


def _page_hint(cst: dict):
    """The volume and page of the Burmese edition, if the row carries them.

    It is passed to `vri.paragraph` because `fichero:número` is not always a
    unique address: in the Jātaka and the Apadāna numbering restarts in each
    section, and without the hint the module returns None rather than risk it.
    """
    pg = (cst.get('pages') or {}).get('myanmar')
    return f"{pg['volume']}.{pg['page']:04d}" if pg else None


def documents(declara: dict = None):
    """The units that can be read, one by one, with their text.

    `declare` keeps count of what could NOT be read, with its reason: it is what the
    manifest publishes so that the table does not seem to cover what it does not.
    """
    if declara is None:
        declara = collections.Counter()
    declara.setdefault('no_resueltas', [])
    for u in _units():
        c = u.get('cst') or {}
        if not c.get('paragraph'):
            declara['sin_paranumero'] += 1
            continue
        try:
            p = vri.paragraph(c['file'], c['paragraph'],
                              page=_page_hint(c))
        except Exception as ex:                                # noqa: BLE001
            declara['no_resueltas'].append([u['id'], f'{type(ex).__name__}: {ex}'])
            continue
        if p is None:
            declara['no_resueltas'].append(
                [u['id'], f"{c['file']}:{c['paragraph']} (ambiguo o ausente)"])
            continue
        text = p.text or ''
        if not text.strip():
            declara['vacia'] += 1
            continue
        yield u['id'], text


def tabla(declara: dict = None) -> tuple:
    """(df, veces, documentos, tokens): the whole count of the corpus.

    The form is folded with the placing yardstick BEFORE counting, so two spellings
    of the same word are a single entry —which is what is wanted— and the
    second pass does not count the same thing again.
    """
    if declara is None:
        declara = collections.Counter()
    df = collections.Counter()
    times = collections.Counter()
    n = tokens = 0
    for _, text in documents(declara):
        words = [rev._for_locating(w) for w in rev._words(text)]
        if not words:
            continue
        n += 1
        tokens += len(words)
        for w in set(words):          # once per document: that is `df`
            df[w] += 1
        times.update(words)
    return df, times, n, tokens


def _sha_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()[:16]


def _corpus_sha() -> str:
    """A fingerprint of `vri-xml` by name and size, which is what moves.

    Hashing the 59 whole files costs a second and is not needed: if the
    corpus changes, the names or sizes change, and if someone rewrites a
    file keeping the size, the test that rebuilds the table catches it anyway.
    """
    h = hashlib.sha256()
    for name in sorted(os.listdir(vri.CORPUS)):
        path = os.path.join(vri.CORPUS, name)
        h.update(f'{name}:{os.path.getsize(path)}\n'.encode())
    return h.hexdigest()[:16]


def manifest(path: str = ARTIFACT) -> dict:
    """Rebuilds the table and writes it with its manifest."""
    declare: dict = collections.Counter()
    df, times, n, tokens = tabla(declare)
    import datetime
    d = {
        'que': 'idf del pali para el situador del revisor',
        'formula': FORMULA,
        'documentos': n,
        'tokens': tokens,
        'formas': len(df),
        'fecha': datetime.date.today().isoformat(),
        'vara': 'revision._para_situar',
        'fuentes': {'foureditions.json': _sha_of(TABLE),
                    'vri-xml': _corpus_sha()},
        'sin_paranumero': declare['sin_paranumero'],
        'no_resueltas': len(declare['no_resueltas']),
        'no_resueltas_cuales': declare['no_resueltas'],
        'tabla': {w: [df[w], times[w]] for w in sorted(df)},
    }
    with open(path, 'w') as fh:
        json.dump(d, fh, ensure_ascii=False, separators=(',', ':'))
    return d


# ------------------------------------------------------------------- running
_LOADED = None


def load(path: str = ARTIFACT):
    """(documentos, tabla) or None if the artefact is not there."""
    global _LOADED
    if _LOADED is None:
        if not os.path.exists(path):
            return None
        with open(path) as fh:
            d = json.load(fh)
        _LOADED = (d['documentos'], d['tabla'])
    return _LOADED


def weight(w: str, path: str = ARTIFACT) -> float:
    """The rarity of a form: `log(N / (1 + df)) + 1`.

    A form not in the table receives the maximum —`df = 0`—, which is what
    the formula already gives: the spelling of a witness the base never writes is, by
    definition, rare.
    """
    t = load(path)
    if t is None:
        return 1.0
    n, table_ = t
    row = table_.get(w)
    df = row[_DF] if row else 0
    return math.log(n / (1 + df)) + 1


def news(path: str = ARTIFACT) -> list:
    """What the manifest says that is no longer true of the current corpus."""
    if not os.path.exists(path):
        return ['no hay artefacto: hace falta --manifiesto']
    with open(path) as fh:
        d = json.load(fh)
    excluded = []
    if d.get('fuentes', {}).get('foureditions.json') != _sha_of(TABLE):
        excluded.append('la tabla maestra cambió desde que se hizo el IDF')
    if d.get('fuentes', {}).get('vri-xml') != _corpus_sha():
        excluded.append('el corpus de la VRI cambió desde que se hizo el IDF')
    return excluded


def main(argv: list[str]) -> int:
    if '--manifiesto' in argv:
        d = manifest()
        print(f"escrito {os.path.basename(ARTIFACT)}: "
              f"{d['documentos']:,} documentos · {d['tokens']:,} palabras · "
              f"{d['formas']:,} formas · {d['sin_paranumero']:,} sin paranúmero · "
              f"{d['no_resueltas']} no resueltas")
        return 0
    if '--novedades' in argv:
        excluded = news()
        print('\n'.join(excluded) if excluded else 'la tabla está al día')
        return 0
    if '--json' in argv:
        t = load()
        if t is None:
            print('no hay artefacto', file=sys.stderr)
            return 1
        n, table_ = t
        print(json.dumps({'documentos': n, 'formas': len(table_)},
                         ensure_ascii=False))
        return 0
    print(__doc__.strip())
    return 2


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
