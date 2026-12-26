# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""PTS truncations, decided on the scan BEFORE collation (Jorge, 2026-11-14).

Jorge: «hay partes que son problemáticas para el algoritmo. Esas partes requieren
revisión inmediata manual en webapp como lo que pasa con dukkhas. Es de suma
importancia entregar un camino despejado al algoritmo»; «1. antes del cotejo»;
«sí, empieza por el 1» (the truncations).

The collation's rule (`collate.PRINTED_TRUNCATION`, `_printed_truncations`)
decides by itself, window by window, whether a word the PTS prints followed by
a point and ending in a letter that closes no Pāli word is an abbreviation
(`āp.`, `dukkhas.`): it is when the window prints it with its point more often
than without.  That decision is now Jorge's, form by form and volume by
volume, made on the scan:

- `abreviatura`: the book prints the word cut short; it is not a reading
  (the collation sets aside a reading carrying it, as the rule did);
- `palabra`: it is not an abbreviation; the collation reads it as a word;
- `dudoso`, or no answer: the rule decides, as before.

**Candidates** (`candidates()`, `python -m foureditions.alignment.truncations_source
--construir`, ~1 min): every form of the copy's body (GRETIL with the approved
corrections) that the rule could take for a truncation in some window — a point
after it and a final letter no Pāli word ends in — per PTS volume, with every
page where it stands with the point, how many times with and without it, and
what the rule says over the whole volume.  Roman numerals are left out: the
collation removes them before anything else.  Written to
`revision-truncamientos/fuente-candidatas.json` (derived).

**Decisions**: `revision-truncamientos/fuente.json`, key `volume|form`, read by
`decision()` and applied by `collate._printed_truncations`; in the collation
fingerprint.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.truncations_source')

import collections
import functools
import json
import os
import re
import sys

from foureditions.config.runtime import project_path

DECISIONS = project_path('revision-truncamientos', 'fuente.json')
CANDIDATES = project_path('revision-truncamientos', 'fuente-candidatas.json')
STATES = ('abreviatura', 'palabra', 'dudoso')
_ROMAN = re.compile(r'^[ivxlcdm]+$')


@functools.lru_cache(maxsize=None)
def decisions() -> dict:
    """`{(volume, form): state}` of Jorge's answers (empty without the file)."""
    try:
        with open(DECISIONS, encoding='utf-8') as fh:
            d = json.load(fh).get('respuestas', {})
    except FileNotFoundError:
        return {}
    out = {}
    for k, v in d.items():
        volume, form = k.rsplit('|', 1)
        out[(volume, form)] = v.get('estado', '')
    return out


def decision(volume, form: str) -> str:
    """`abreviatura`, `palabra`, or '' (undecided or doubtful: the rule decides)."""
    s = decisions().get((volume or '', form), '')
    return s if s in ('abreviatura', 'palabra') else ''


def _page_forms(raw: str, volume: str):
    """`(cut, whole)` Counters of one page, with the collation's own reading."""
    from foureditions.alignment import collate as co
    from foureditions.alignment import pali_norm as pn
    printed = pn.normalize(raw, 'pts', libro=volume, signs=True)
    cut, whole = collections.Counter(), collections.Counter()
    for m in co._CUT_WORD.finditer(printed):
        ws = co._for_collation(pn.for_comparison(m.group(1))).split()
        if not ws:
            continue
        whole.update(ws[:-1])
        w = ws[-1]
        if m.group(2) and not m.group(1).endswith('’') and len(w) > 1 \
                and not co.a_letter(w) and w[-1] not in co._WORD_FINAL:
            cut[w] += 1
        else:
            whole[w] += 1
    return cut, whole


def candidates(log=None) -> list:
    """One row per (volume, form) the rule could take for a truncation."""
    from foureditions.sources import pts
    rows = []
    for b in pts.books():
        v = b.abbr
        cut, whole = collections.Counter(), collections.Counter()
        sites = collections.defaultdict(list)
        for p in pts.pages(v):
            if p is None or not p.text:
                continue
            c, w = _page_forms(p.text, v)
            cut.update(c)
            whole.update(w)
            for f, n in c.items():
                sites[f].append([p.page_no, n])
        for f, n in sorted(cut.items()):
            if _ROMAN.match(f):
                continue
            rows.append({'volumen': v, 'forma': f, 'con_punto': n, 'sin_punto': whole[f],
                         'regla': 'abreviatura' if n > whole[f] else 'palabra',
                         'paginas': sites[f]})
        if log:
            log(f'{v}: {sum(1 for r in rows if r["volumen"] == v)}')
    return rows


def write_candidates(log=print) -> int:
    from foureditions.web import review_pts
    rows = candidates(log)
    os.makedirs(os.path.dirname(CANDIDATES), exist_ok=True)
    review_pts._write(CANDIDATES, {
        'que_es': 'Formas de la copia de la PTS que la regla de truncamientos del cotejo '
                  'podría tomar por abreviatura (punto detrás, letra final que no cierra '
                  'palabra pāli), por volumen; derivado de truncations_source.candidates(). '
                  '«regla»: lo que la regla decide hoy sobre el volumen entero.',
        'candidatas': rows})
    return len(rows)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if '--construir' in argv:
        n = write_candidates(log=lambda s: print(s, file=sys.stderr))
        print(n, 'candidatas')
        return 0
    print(__doc__)
    return 0


def _run_as_main():
    sys.exit(main())


if __name__ == '__main__':
    _run_as_main()
