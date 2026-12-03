"""Phase 2 of PLAN-concordancia-con-la-base.md: the claim «this witness reads as
the base here» (`Variant.concord`), and three routes to demonstrate it,
measured against fabricated truth before any of it is used.

    python -m foureditions.research.precision.concord_bench [--seeds 2]

Books from `ground_truth.fabricate` (known alterations), through the real
collation (`ground_truth.passes`). For each printed entry and each witness in
its `concord`:

  truth   the witness really reads the lemma: no alteration of that witness
          touches the lemma's words (an alteration whose text is identical by
          Jorge's list, `collate.same_reading`, does not count).

The three routes, reversed from those of a reading (`verify`): the claimed
reading is the lemma, the competing hypotheses are the other readings of
the note (or nothing, where they are silences).

  letras   «previous + lemma + next», letters run together, is in the witness.
  orden    the base and the witness aligned word by word; at the site the
           witness carries the lemma between the lemma's mapped neighbours.
  general  `verify.decide`: the passage found by context; the lemma fits it
           better than every other reading of the note.

Negative control: the same claim with the lemma respelled (`ground_truth.
_respell`): a witness that does not carry it; every route must say no.
"""
from __future__ import annotations

import collections
import multiprocessing
import random
import sys

UNITS = ('DN 9', 'DN 11', 'DN 21', 'MN 10', 'MN 26', 'MN 82', 'SN 12.2',
         'SN 22.59', 'SN 56.11', 'AN 3.65', 'AN 4.198', 'AN 10.60')
CONTEXT_WORDS = 12
SITE_REACH = 20     # base words searched on each side for a mapped neighbour
SITE_PAD = 15       # witness words kept beyond the mapped neighbours (the general route needs its context)


def _truth(book, siglum: str, a: int, b: int) -> bool:
    from foureditions.alignment import collate as co
    bw = book.base.split()
    for alt in book.alterations:
        if alt.witness != siglum or alt.hasta <= a or alt.desde >= b:
            continue
        if alt.lectura and co.same_reading(alt.lectura, ' '.join(bw[alt.desde:alt.hasta]),
                                           siglum):
            continue
        return False
    return True


def routes(bw: list, tw: list, a: int, b: int, claimed: str, others: list) -> dict:
    """What each route says of «the witness `tw` reads `claimed` at base
    words [a, b)»; `others` are the note's competing readings.

    Since 2026-11-25 this calls `concord.judge`, the code `concord` uses on the
    real pages, searching the WHOLE witness (as `verify` does, `AT_SITE =
    False`), with the order route both ways: `orden` (the stretch between the
    aligned neighbours, letter for letter) and `orden-lema` (`LEMMA_ONLY_ORDER`:
    only a run of whole words that is the lemma by Jorge's list). The earlier
    «only at the site» version of this bench is in git history."""
    from foureditions.verification import concord as cc
    from foureditions.verification import verify as ve
    if a < 1 or b >= len(bw):
        return None
    Bp = list(bw[:a]) + claimed.split() + list(bw[b:])
    ia, ip = a, a + len(claimed.split())
    chain = ''.join(ve.letters(w) for w in tw)
    ahead = ''.join(ve.letters(w) for w in bw[max(0, a - CONTEXT_WORDS):a])
    behind = ''.join(ve.letters(w) for w in bw[b:b + CONTEXT_WORDS])
    alts = {ve.letters(o) for o in others}
    sig = _SIG
    r = cc.judge(Bp, ia, ip, tw, chain, (), ahead, behind, alts, sig, lemma_only=False)
    r2 = cc.judge(Bp, ia, ip, tw, chain, (), ahead, behind, alts, sig, lemma_only=True)
    r['orden-lema'] = r2['orden']
    return r


_SIG = ''      # the witness under judgement (set per claim in `book`)


def _repeated_site(bw, tw, a, b, rng):
    """The risk control of `orden-lema`: the lemma is elsewhere in the witness
    too, and at its own site the witness is made to read otherwise (its words
    there respelled). A witness built so does not read the lemma at the site;
    every route must say no. None when the lemma does not repeat or its site is
    not aligned word for word."""
    from foureditions.verification import verify as ve
    from foureditions.verification.ground_truth import _respell
    B = [ve.letters(w) for w in bw]
    T = [ve.letters(w) for w in tw]
    lem = B[a:b]
    if not lem or sum(T[i:i + len(lem)] == lem for i in range(len(T))) < 2:
        return None
    mapa = ve._mapping(tuple(B), tuple(T))
    if any(i not in mapa for i in range(a, b)):
        return None
    tw2 = list(tw)
    changed = False
    for i in range(a, b):
        w = _respell(tw2[mapa[i]], rng)
        if w and ve.letters(w) != T[mapa[i]]:
            tw2[mapa[i]] = w
            changed = True
    if not changed:
        return None
    # a respelling Jorge's list counts as identical (`ṃ`/`m`…) still reads the lemma: not a control
    from foureditions.alignment import collate as co
    if co.same_reading(' '.join(tw2[mapa[a]:mapa[b - 1] + 1]), ' '.join(bw[a:b]), _SIG):
        return None
    return tw2


def book(args):
    uid, seed = args
    from foureditions.alignment import collate as co
    from foureditions.verification import ground_truth as gt
    from foureditions.verification.ground_truth import _respell
    U = co._units()
    k = co.locate(U, uid)
    base = co._for_collation(co.aparato(U, k)[0] or '')
    lb = gt.fabricate(uid, base, seed=seed, vecinos=gt._neighboring(U, k), norm=True)
    if gt.review(lb):
        return uid, seed, []
    s = gt.passes(lb)
    bw = lb.base.split()
    rng = random.Random(seed)
    rows = []
    for v in s.printed_items:
        n = len(v.base.split())
        a, b = v.position - n, v.position
        others = [r for r in v.readings.values()]
        for sig in v.concord:
            if sig not in lb.witnesses:
                continue
            tw = lb.witnesses[sig].split()
            global _SIG
            _SIG = sig
            r = routes(bw, tw, a, b, ' '.join(bw[a:b]), others)
            if r is None:
                continue
            t = _truth(lb, sig, a, b)
            rows.append(('claim', t, r))
            if t:
                tw2 = _repeated_site(bw, tw, a, b, rng)
                if tw2 is not None:
                    rows.append(('control-repeticion', False,
                                 routes(bw, tw2, a, b, ' '.join(bw[a:b]), others)))
            if not t:
                rows.append(('ejemplo-falsa', uid, (sig, ' '.join(bw[a:b]), sum(r.values()),
                             [(x.tipo, x.lectura) for x in lb.alterations
                              if x.witness == sig and x.desde < b and x.hasta > a])))
            fake = ' '.join(_respell(w, rng) or w for w in bw[a:b])
            from foureditions.verification import verify as ve
            if fake != ' '.join(bw[a:b]) and not co.same_reading(fake, ' '.join(bw[a:b]), sig):
                if ve.letters(fake) == ve.letters(' '.join(bw[a:b])):
                    rows.append(('control-igual-en-letras', False, None))
                    continue
                rc = routes(bw, tw, a, b, fake, others + [' '.join(bw[a:b])])
                rows.append(('control', False, rc))
                if rc and sum(rc.values()) >= 2:
                    rows.append(('ejemplo', uid, (sig, ' '.join(bw[a:b]), fake,
                                 ' '.join(bw[max(0, a - 4):b + 4]))))
    return uid, seed, rows


def main(argv):
    seeds = int(argv[argv.index('--seeds') + 1]) if '--seeds' in argv else 2
    multiprocessing.set_start_method('fork', force=True)
    jobs = [(u, s) for u in UNITS for s in range(1, seeds + 1)]
    tally = collections.Counter()
    with multiprocessing.Pool(4) as pool:
        for uid, seed, rows in pool.imap_unordered(book, jobs):
            for kind, truth, r in rows:
                if kind.startswith('ejemplo'):
                    if tally[kind] < 12:
                        print(kind, truth, r)
                    tally[kind] += 1
                    continue
                if r is None:
                    tally[kind] += 1
                    continue
                n = sum(r.values())
                key = (kind, truth)
                tally[key + ('n',)] += 1
                for name, ok in r.items():
                    tally[key + (name,)] += ok
                n = r['letras'] + r['orden'] + r['general']
                m = r['letras'] + r['orden-lema'] + r['general']
                tally[key + ('dos de tres',)] += n >= 2
                tally[key + ('tres',)] += n == 3
                tally[key + ('dos de tres (lema)',)] += m >= 2
    print('controles iguales en letras:', tally['control-igual-en-letras'])
    for kind, truth in (('claim', True), ('claim', False), ('control', False),
                        ('control-repeticion', False)):
        n = tally[(kind, truth, 'n')]
        print(f'{kind:8s} verdad={truth!s:5s} n={n}')
        for name in ('letras', 'orden', 'orden-lema', 'general', 'dos de tres', 'tres',
                     'dos de tres (lema)'):
            x = tally[(kind, truth, name)]
            print(f'    {name:12s} {x:6d}  {100 * x / max(1, n):5.1f} %')


if __name__ == '__main__':
    main(sys.argv[1:])
