# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The works that are not collated by the general engine, or not wholly (docs/PLAN-patthana.md, phase 6).

    whole      the Paṭṭhāna: every edition is collated by `patthana_align`, over the windows of
               `data/units/patthana-ventanas.json`
    Eᵉ apart   the Yamaka and the Cūḷaniddesa: the general engine collates the other editions as always,
               without the PTS, and Eᵉ is collated by `ee_apart` and joined to their notes

`collate.aparato` asks here which way a unit goes, and nothing else does. The notes of these ways carry
in `Variant.proof` how many routes reach them at their place; from that comes their score (`score`), and
the general table, the reviewer and the general verification, which look for a reading anywhere on its page,
are not asked: in these works the page has the same formula many times.

`COLACIONADA_CAMINO_PROPIO=0` goes back to the general engine, without the PTS in the three works.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.own_path')

import dataclasses
import functools
import json
import os
import re

ON = os.environ.get('COLACIONADA_CAMINO_PROPIO', '1') != '0'

#: Why a note of these works is not reliable.
UNPROVED = 'sin demostrar en su sitio'
NO_ROUTE = 'escrito entero: ningún camino lo demuestra'


def _in(unit: str, book: str) -> bool:
    return unit == book or unit.startswith(book + ' ')


def whole(unit: str) -> bool:
    """Whether every edition of the unit is collated on its own path."""
    return ON and _in(unit or '', 'Paṭṭh')


def ee_apart(unit: str) -> bool:
    """Whether the PTS of the unit is collated on its own path, and the rest by the general engine."""
    if not ON or not (_in(unit or '', 'Yam') or _in(unit or '', 'Nidd II')):
        return False
    from foureditions.alignment import ee_apart as ea
    return ea.has(unit)


def covers(unit: str, edition: str) -> bool:
    """Whether the notes of an edition (`Ee`, `Ce`…) in a unit are of these ways."""
    return whole(unit) and edition in ('Se', 'Ke', 'Ee', 'Ce', 'Ms') or edition == 'Ee' and ee_apart(unit)


def reads_ee(unit: str) -> bool:
    return covers(unit, 'Ee')


# ─────────────────────────────────────────────── the Paṭṭhāna
def _windows(unit: str) -> list:
    from foureditions.alignment import patthana_windows as pw
    return pw.sections(unit)


def texts(unit: str, base: str) -> tuple:
    """`(texts, sheets)` of a unit of the Paṭṭhāna, as `collate.texts` gives them: `base` as it is, and
    of each edition the text of its windows, by page."""
    from foureditions.alignment import patthana_align as pa
    out, sheets = {'vri': base}, {}
    for e in pa.EDITIONS:
        where, pages = pa._where(e), []
        for s in _windows(unit):
            if 'ausente' in s[e]:
                continue
            for word, first in zip(*pa.given(s, e)[:2]):
                if pages and pages[-1][0] == where.sheet[first]:
                    pages[-1][1].append(word)
                else:
                    pages.append((where.sheet[first], [word]))
        if pages:
            sheets[e] = [(ref, ' '.join(ws)) for ref, ws in pages]
            out[e] = ' '.join(t for _, t in sheets[e])
    return out, sheets


@functools.lru_cache(maxsize=4096)
def ordinals(siglum: str, ref: str, words: tuple) -> tuple:
    """The number that each of the words read in a page has among those of its sheet (`raw_map.sheet`), by which
    the project cites a word; None where it is not one to one. These ways read the page by their own
    readers, which divide and leave out other things, and count otherwise."""
    from rapidfuzz.distance import Indel
    from foureditions.sources import raw_map
    got = raw_map.sheet(siglum, ref)
    out: list = [None] * len(words)
    if got is not None:
        mine, sheet = ([re.sub(r'[\W\d_]', '', w).lower() for w in ws] for ws in (words, got[0]))
        for op in Indel.opcodes(mine, sheet):
            if op.tag == 'equal':
                for k in range(op.src_end - op.src_start):
                    out[op.src_start + k] = op.dest_start + k + 1
    return tuple(out)


def address(first: tuple, last: tuple, check: str) -> dict | None:
    """The address of a reading from its first word and its last, `(sheet, number)`; None if one has none."""
    if first[1] is None or last[1] is None or first[0] == last[0] and first[1] > last[1]:
        return None
    return {'start': first, 'end': last, 'check': check}


@functools.lru_cache(maxsize=1)
def _ends() -> dict:
    """`{unit: (first passage, last)}` of the VRI, from the file as it is: every unit of the canon asks it, also
    where the sources of the Paṭṭhāna are not, and `load` checks them all."""
    from foureditions.alignment import patthana_windows as pw
    out: dict = {}
    try:
        with open(pw.PATH, encoding='utf-8') as fh:
            rows = json.load(fh)['secciones']
    except OSError:
        return out
    for s in rows:
        out[s['unidad']] = (out.get(s['unidad'], (s['vri']['inicio'],))[0], s['vri']['fin'])
    return out


def second_file(unit: str) -> tuple | None:
    """`(file, its last passage)` where a unit goes on in the VRI's next file (decision D3)."""
    if not whole(unit):
        return None
    if unit not in _ends():
        return None
    first, last = _ends()[unit][0].split(':')[0], _ends()[unit][1].split(':')
    return None if first == last[0] else (last[0], int(last[1]))


def continues_in(file: str) -> list:
    """The units that begin in another file of the VRI and end in this one."""
    if not ON or file != 'abh03m10':     # the only one, and the windows are not read for the others
        return []
    return [u for u in ('Paṭṭh IV.1',) if (second_file(u) or ('',))[0] == file]


@functools.lru_cache(maxsize=None)
def words_before(unit: str, file: str) -> int:
    """How many words of the base of a unit, as they are collated, stand before a file."""
    from foureditions.alignment import patthana_align as pa, patthana_windows as pw
    st, own = pw.stream('vri'), _windows(unit)
    first, end = pw.span(own[0], 'vri')[0], pw.span(own[-1], 'vri')[1]
    cut = next(k for k in range(first, end) if st.pieces[st.piece(k)][0].startswith(file + ':'))
    return len(pa.prepare(st.words[first:cut], 'vri').text)


def part_of(ap: dict, unit: str, file: str) -> tuple:
    """`(record, notes before it)`: what of a unit's record falls in a file, with its positions counted from
    the first word there. A note over the end of a file stays in none, and there is none today (test)."""
    beyond = second_file(unit)
    if beyond is None or ap is None:
        return ap, 0
    n, notes, base = words_before(unit, beyond[0]), ap['acta']['notas'], ap['acta']['lema_base']
    if file == beyond[0]:
        own = [{**x, 'posicion': x['posicion'] - n} for x in notes if x['posicion'] - len(x['lema'].split()) >= n]
        return {**ap, 'acta': {**ap['acta'], 'lema_base': base[n:], 'notas': own}}, \
            sum(x['posicion'] <= n for x in notes)
    return {**ap, 'acta': {**ap['acta'], 'lema_base': base[:n],
                           'notas': [x for x in notes if x['posicion'] <= n]}}, 0


# ─────────────────────────────────────────────── the reliability
@functools.lru_cache(maxsize=1)
def rates() -> dict:
    """What a note is worth by whether it is proved: `editorial/cotejo/fiabilidad-camino-propio.json`."""
    from foureditions.config.runtime import project_path
    with open(project_path('editorial', 'cotejo', 'fiabilidad-camino-propio.json'), encoding='utf-8') as fh:
        return json.load(fh)


def score(proof, siglum: str, kind: str, unit: str) -> tuple:
    """`(score or None, why it is not reliable)` of an edition's claim in a note of `unit`. A claim whose proof was
    lost on the way to the note counts as not proved."""
    from foureditions.verification.patthana_verify import NEEDED
    level = (proof or {}).get(siglum)
    if kind == 'in full' and not (whole(unit) and level is not None and level >= NEEDED):
        return None, NO_ROUTE
    r = rates()['puntaje']['Paṭṭhāna' if whole(unit) else 'Yamaka y Cūḷaniddesa']
    return (r['demostrada'], '') if level is not None and level >= NEEDED else (r['sin demostrar'], UNPROVED)


#: The state of Eᵉ on a word that it cuts short or sums up with a mark: neither a reading, nor an omission, nor
#: agreement (R3, D4). The card says `Ee:abbreviated-passage`; with `abbr.` the note would say `absent`.
SHORT = 'abreviado'


def prove(variants: list, levels: dict) -> list:
    """The variants with their `proof`. `levels`: siglum → `[(first, last, level)]` by word of the base,
    from 1, of the notes as the edition's own collation gave them; a note joined of several is worth what
    the least proved of them is."""
    import bisect
    starts = {t: [x[0] for x in rows] for t, rows in levels.items()}
    longest = {t: max((b - a for a, b, _ in rows), default=0) for t, rows in levels.items()}
    out = []
    for v in variants:
        if (v.quiet or {}).get('Ee') == 'abbr.':
            v = dataclasses.replace(v, quiet={**v.quiet, 'Ee': SHORT})
        a, proof = v.position - len(v.base.split()) + 1, {}
        for t in v.readings:
            if t not in levels:
                continue
            i, j = bisect.bisect_left(starts[t], a - longest[t]), bisect.bisect_right(starts[t], v.position)
            own = [lv for x, y, lv in levels[t][i:j] if y >= a]
            if own:
                proof[t] = min(own)
        out.append(dataclasses.replace(v, proof=proof) if proof else v)
    return out
