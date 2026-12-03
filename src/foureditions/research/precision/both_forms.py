"""Claims whose witness page carries both the note's form and the base's form
in the same one-word context (PLAN-concordancia-con-la-base.md, «casos borde»).

    python -m foureditions.research.precision.both_forms     (~6 min, 8 processes)

For a reading or addition: «previous + reading + next» and «previous + lemma +
next» (VRI words, letters run together) are both in the letters of the cited
witness page; for an omission, «previous + next» and «previous + lemma + next».
An occurrence of one form lying inside an occurrence of the other is the
same site and does not count (`_apart`). Then the letter route and the general route are satisfied by whichever
repetition carries the note's form, and cannot say which repetition is the
note's site.

**Resolution by wider context.** Every occurrence of either pattern on the page
is scored by how much the VRI context around the lemma (`WIDE` letters on each
side, beyond the one-word neighbours) resembles the page around the occurrence
(`rapidfuzz.fuzz.ratio`, left and right averaged). The note's site is the best
occurrence of all:

    nota      the best is an occurrence of the note's form, by `MARGIN` points
              over the best occurrence of the base's form
    base      the reverse: the witness reads as the VRI at the best site
    empate    within `MARGIN` (the wider context does not tell them apart)

Nothing is decided by this: it is written to `both_forms.tsv` beside this file.
"""
from __future__ import annotations

from foureditions.verification import repetition as rp

import collections
import multiprocessing
import os
import re
import sys

WIDE = rp.WIDE
MARGIN = 5
TEXT = ('lectura', 'omisión', 'adición (inserts X)')
OUT = os.path.join(os.path.dirname(__file__), 'both_forms.tsv')

_POP = None


def _best(chain: str, spans: list, left: str, right: str):
    from rapidfuzz import fuzz
    best = None
    for s, e in spans:
        lt = chain[max(0, s - len(left)):s]
        rt = chain[e:e + len(right)]
        sc = (fuzz.ratio(left, lt) if left else 100) / 2 + (fuzz.ratio(right, rt) if right else 100) / 2
        if best is None or sc > best[0]:
            best = (sc, s)
    return best


def case(i: int):
    from foureditions.verification import verify as ve
    p = _POP[i]
    if p['clase'] not in TEXT or p['aparato']:
        return None
    try:
        ref = p['referencias'].get(p['edicion'])
        chain, _, _, _ = ve._page(p['edicion'], p['nikaya'], p['unidad'], ref)
        Bp, ia, ip = ve.tramo(p)
    except Exception:
        return None
    if ia < 1 or ip >= len(Bp):
        return None
    B = [ve.letters(w) for w in Bp]
    prev, nxt = B[ia - 1], B[ip]
    lemma = ''.join(B[ia:ip])
    reading = ve.letters(p.get('lectura') or ve._reading(p['clausula']))
    note = prev + (reading if p['clase'] != 'omisión' else '') + nxt
    base = prev + lemma + nxt
    if note == base:
        return None
    sn, sb = rp.spans(chain, note), rp.spans(chain, base)
    sn, sb = rp.apart(sn, sb), rp.apart(sb, sn)
    if not sn or not sb:
        return None
    left = ''.join(B[:ia - 1])[-WIDE:]
    right = ''.join(B[ip + 1:])[:WIDE]
    bn = _best(chain, sn, left, right)
    bb = _best(chain, sb, left, right)
    d = bn[0] - bb[0]
    res = 'nota' if d >= MARGIN else ('base' if d <= -MARGIN else 'empate')
    # the VRI for pairing repetitions: the page's span widened by its own length on
    # each side, so that the repetitions the page carries are all there (AN 6.82 Sᵉ:
    # the page carries AN 6.81 too, the span did not)
    W = ve._index(p['archivo'])[0]
    lo, hi, k = ve._span_idx(p)
    lo2, hi2 = max(0, lo - (hi - lo)), min(len(W), hi + (hi - lo))
    Bw = [ve.letters(w) for w in W[lo2:hi2]]
    order = rp.ordinal(Bw, p['_wi'] - lo2 - k, note, base, sn, sb, chain, left, right)
    place = rp.page_position(p, W, Bw, lo2, p['_wi'] - lo2 - k, note, base, sn, sb, chain)
    return (p['unidad'], p['nota'], p['edicion'], p['clase'], p['clausula'],
            ' '.join(Bp[ia:ip]), p.get('lectura') or '', Bp[ia - 1], Bp[ip],
            ref, len(sn), len(sb),
            round(bn[0]), round(bb[0]), res, order, place)


def main(argv):
    global _POP
    from foureditions.verification import verify as ve
    _POP = ve.claims()
    multiprocessing.set_start_method('fork', force=True)
    with multiprocessing.Pool(8) as pool:
        rows = [r for r in pool.imap(case, range(len(_POP)), chunksize=500) if r]
    head = ('unidad', 'nota', 'edicion', 'clase', 'clausula', 'lema_vri', 'lectura',
            'anterior', 'siguiente', 'pagina', 'veces_forma_nota', 'veces_forma_base',
            'contexto_nota', 'contexto_base', 'resolucion', 'por_orden', 'por_posicion')
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write('\t'.join(head) + '\n')
        for r in rows:
            fh.write('\t'.join(str(x).replace('\t', ' ') for x in r) + '\n')
    c = collections.Counter((r[3], r[-2], r[-1]) for r in rows)
    print(collections.Counter((r[-2], r[-1]) for r in rows))
    print(len(rows), 'filas en', OUT)
    for k, n in sorted(c.items()):
        print(k, n)


if __name__ == '__main__':
    main(sys.argv[1:])
