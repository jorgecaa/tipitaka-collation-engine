"""Phase 2 of docs/planes/PLAN-ediciones-sin-decir.md: the two candidates of the confirmation
routes, measured against fabricated truth before either is switched on.

    python -m foureditions.research.precision.measure_truth [--pequeno] [--semillas 2] [--procesos 4]
    python -m foureditions.research.precision.measure_truth --unidades "MN 10" "Dhs I.1" --semillas 1

Books from `ground_truth.fabricate` —witnesses built from a real unit, with every alteration
recorded; Sᵉ, Kᵉ, Eᵉ and Cᵉ—, through the real collation (`ground_truth.passes`). Of each
printed entry and witness with a reading, an omission or an addition, three things are judged:

  claim               what the collation says. **True** when it says what the fabricated
                      witness has there (`calibration._ground_truth`); false otherwise (an
                      excess, another reading, silence where there is text). The false ones
                      are what the routes must keep out;
  control-lectura     the same claim with its reading respelled (`ground_truth._respell`): a
                      reading the witness does not have;
  control-repetición  the same lemma and the same reading, claimed at ANOTHER occurrence of the
                      lemma where the witness reads as the base: the reading is on the page,
                      at its own site, not at the one claimed.

Each is judged on a page cut from the witness around the site, by the functions of `verify`
themselves (`letter_route`, `letter_route_one`, `order_route`, `run_route`, `decide`), each
asked once; the ways of taking the candidates are tallied from what they said (`ways`):

  hoy              the three routes as they are;
  letras-1         and letters with one neighbour (`ONE_NEIGHBOUR`): «previous + reading» or
                   «reading + next» once on the page;
  letras-ante      only «previous + reading» (the word after the reading is the one that varies);
  letras-post      only «reading + next» (the word before it is the one that varies);
  orden-rindió     and the order route judging the claim alone where it gave up (`ORDER_ALONE`
                   with `ORDER_OVER_NO` off), neighbours sought 20 words away;
  orden-toda-4     the same over a decided no too (the exception open to explore), 4 words away;
  orden-toda-20    the same, 20 words away;
  ambos            letras-1 and orden-toda-20;
  ambos-post       letras-post and orden-toda-20.

For every way, by class: of the true claims, how many pass (two of three routes); of the false,
how many. **The false ones that pass may not rise**; where they do, the way stays off. The
fabricated is not the corpus: what transfers is how much each way separates, not how many.

This follows `research/precision/concord_bench.py`, the bench that measured the same candidate
for the concordance with the base (with its negative controls); it replaces for this phase the
bench of October (`calidad-aparato/banco.py`, `mide_metodos.py`), which knew two routes and no
Kᵉ. Writes `research/precision/truth.tsv` and `truth_summary.json`. Decides nothing and writes
nothing of the edition. **Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import multiprocessing
import os
import random
import sys
import time

from foureditions.config.runtime import workspace_root

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
OUT = os.path.join(OUT_DIR, 'truth.tsv')
SUMMARY = os.path.join(OUT_DIR, 'truth_summary.json')
CLASSES = ('lectura', 'omisión', 'adición (inserts X)')
KINDS = ('claim', 'control-lectura', 'control-repetición')
#: the ways of taking the candidates, and what each one adds
HOY, LETRAS, ANTE, POST, RENDIDA, TODA4, TODA20, AMBOS, AMBOS_S = (
    'hoy', 'letras-1', 'letras-ante', 'letras-post', 'orden-rindió', 'orden-toda-4',
    'orden-toda-20', 'ambos', 'ambos-post')
WAYS = (HOY, LETRAS, ANTE, POST, RENDIDA, TODA4, TODA20, AMBOS, AMBOS_S)
#: other books besides the sample of the four nikāyas: Abhidhamma, Vinaya and Khuddaka, medium
#: and small units (the big ones take minutes to fabricate and collate)
OTHER = ('Dhs I.2', 'Dhs I.5', 'Vibh I.2', 'Vibh I.3', 'Kv I.3', 'Paṭṭh I.2', 'Dhātuk I.2',
         'Vin I.1', 'Vin I.2', 'Dhp 1-20', 'Ud 1.1', 'Iti 1', 'Nett 1')
#: the VRI words read on each side of the site, as `verify.WINDOW` (the span of a witness
#: cited without page marks), and the witness's words read around its site: a page's
WINDOW, BACK, FRONT = 120, 250, 250
CONTEXT = 60          # base words of context on each side for the general route
COLUMNS = ['kind', 'truth', 'clase', 'sig', 'unit', 'seed', 'a', 'lema', 'lectura', 'por',
           'L0', 'L1', 'L1a', 'L1s', 'O0', 'R4', 'R20', 'G']
PRIMITIVES = ('L0', 'L1', 'L1a', 'L1s', 'O0', 'R4', 'R20', 'G')


def ways(r: dict) -> dict:
    """`{way: how many routes carry the claim}` from what each route and each candidate said
    (`judge`). The candidates are additive: a route that carries already is not asked again."""
    L, O, G = bool(r['L0']), bool(r['O0']), bool(r['G'])
    one = L or bool(r.get('L1') or r.get('L1a') or r.get('L1s'))
    ante = L or bool(r.get('L1a'))
    post = L or bool(r.get('L1s'))
    gave_up = O or (r['R4'] is None and r['R20'] is True)
    every4, every20 = O or r['R4'] is True, O or r['R20'] is True
    return {HOY: L + O + G, LETRAS: one + O + G, ANTE: ante + O + G, POST: post + O + G,
            RENDIDA: L + gave_up + G, TODA4: L + every4 + G, TODA20: L + every20 + G,
            AMBOS: one + every20 + G, AMBOS_S: post + every20 + G}


def passes(r: dict, way: str) -> bool:
    """Does the claim enter under `way`: two of the three routes."""
    return ways(r)[way] >= 2


# ─────────────────────────────────────────────── one claim on given texts
def judge(Bp: list, a: int, b: int, kind: str, reading: str, T: list, sig: str) -> dict:
    """What each route, and each candidate, says of «the witness `T` reads `reading` at the
    base words `Bp[a:b]`» (class `kind`; of an omission, no reading; of an addition, only what
    it inserts). The functions are those of `verify`, on the texts `caminos` would read."""
    from foureditions.verification import verify as ve
    B = [ve.letters(w) for w in Bp]
    Tl = [ve.letters(w) for w in T]
    chain, marks = ve.with_marks(' '.join(T))
    lemma, said = ''.join(B[a:b]), ve.letters(reading)
    ant, next_ = B[a - 1], B[b]
    L0 = ve.letter_route(kind, ant, lemma, said, next_, chain)
    spare = kind != 'omisión' and len(said) >= ve.SPARE and bool(ant) and bool(next_)
    once = {x: chain.count(x) == 1 for x in (ant + said, said + next_)}
    O0 = ve.order_route(B, a, b, said, Tl) is True
    R4 = None if O0 else ve.run_route(Bp, a, b, reading, T, sig, ve.NEIGHBORS)[0]
    R20 = None if O0 else ve.run_route(Bp, a, b, reading, T, sig, ve.FAR)[0]
    ahead = ve.letters(' '.join(Bp[max(0, a - CONTEXT):a]))
    behind = ve.letters(' '.join(Bp[b:b + CONTEXT]))
    try:
        G = bool(ve.decide('adición' if kind.startswith('adición') else kind, ahead, lemma, said,
                           behind, chain, tuple(marks)))
    except Exception:                       # as `caminos`: an unreadable page decides nothing
        G = False
    # letters with one neighbour: «previous + reading» (`L1a`) or «reading + next» (`L1s`)
    return {'L0': bool(L0), 'L1': bool(ve.letter_route_one(ant, said, next_, chain)),
            'L1a': bool(spare and once[ant + said]), 'L1s': bool(spare and once[said + next_]),
            'O0': O0, 'R4': R4, 'R20': R20, 'G': G}


def page(bw: list, tw: list, a: int, b: int) -> tuple:
    """`(Bp, T)`: the VRI words read around the site `bw[a:b]` (`WINDOW` on each side), and the
    witness's page: its words from `BACK` before to `FRONT` after the place the word alignment
    of the whole book gives the site, and as many as the lemma has."""
    from foureditions.verification import verify as ve
    mapa = ve._mapping(tuple(ve.letters(w) for w in bw), tuple(ve.letters(w) for w in tw))
    near = [i for i in mapa if abs(i - a) <= 40]
    if not near:
        return None
    i0 = min(near, key=lambda i: (abs(i - a), i))
    j = mapa[i0] - (i0 - a)
    Bp = bw[max(0, a - WINDOW):b + WINDOW]
    T = tw[max(0, j - BACK):j + FRONT + (b - a)]
    return (Bp, (a - max(0, a - WINDOW)), (a - max(0, a - WINDOW)) + (b - a), T) if len(T) > 20 else None


def reads_base(book, sig: str, a: int, b: int) -> bool:
    """Does the fabricated witness `sig` read the base at words [a, b): no alteration of its
    touches them (one whose text is the same by Jorge's list does not count)."""
    from foureditions.alignment import collate as co
    bw = book.base.split()
    for alt in book.alterations:
        if alt.witness != sig or alt.hasta <= a or alt.desde >= b:
            continue
        if alt.lectura and co.same_reading(alt.lectura, ' '.join(bw[alt.desde:alt.hasta]), sig):
            continue
        return False
    return True


def _row(kind: str, truth: bool, clase: str, sig: str, unit: str, seed: int, a: int, lema: str,
         lectura: str, por: str, said: dict) -> dict:
    return {'kind': kind, 'truth': truth, 'clase': clase, 'sig': sig, 'unit': unit, 'seed': seed,
            'a': a, 'lema': lema, 'lectura': lectura, 'por': por, **said}


def book(job: tuple) -> list:
    """The rows of a fabricated book: every textual claim of the collation on it, true or
    false, and its controls."""
    uid, seed = job
    from foureditions.alignment import collate as co
    from foureditions.verification import calibration as cal
    from foureditions.verification import ground_truth as gt
    U = co._units()
    k = co.locate(U, uid)
    base = co._for_collation(co.aparato(U, k)[0] or '')
    lb = gt.fabricate(uid, base, seed=seed, vecinos=gt._neighboring(U, k), norm=True)
    if gt.review(lb):
        return [{'kind': 'error', 'lectura': 'libro mal formado', 'unit': uid, 'seed': seed}]
    s = gt.passes(lb)
    bw = lb.base.split()
    TW = {sig: t.split() for sig, t in lb.witnesses.items()}
    rng = random.Random(seed)
    out = []
    for v in s.printed_items:
        n = len(v.base.split())
        a, b = v.position - n, v.position
        for sig, l in v.readings.items():
            clase = cal._kind(v, sig)
            if clase not in CLASSES or sig not in TW or a < 1 or b >= len(bw):
                continue
            fiel, _, por = cal._ground_truth(lb, v, sig, bw)
            # of an addition the XML keeps the anchor word too: the routes read what it inserts
            lectura = l[len(v.base.strip()) + 1:] if clase.startswith('adición') else l
            cut = page(bw, TW[sig], a, b)
            if cut is None:
                continue
            Bp, ia, ip, T = cut
            # an addition claims no word of the base: the routes read it after its anchor word
            # (`caminos`: `ia == ip` there), and `reading` is only what it inserts
            if clase.startswith('adición'):
                ia = ip
            said = judge(Bp, ia, ip, clase, lectura, T, sig)
            out.append(_row('claim', bool(fiel), clase, sig, uid, seed, a, v.base.strip(), lectura,
                            por or '', said))
            # the same claim with its reading respelled: one the witness does not have
            if lectura:
                fake = ' '.join(gt._respell(w, rng) or w for w in lectura.split())
                if (fake != lectura and not co.same_reading(fake, lectura, sig)
                        and ve_letters(fake) != ve_letters(lectura)):
                    said = judge(Bp, ia, ip, clase, fake, T, sig)
                    out.append(_row('control-lectura', False, clase, sig, uid, seed, a,
                                    v.base.strip(), fake, 'lectura cambiada', said))
            # the same lemma and reading at another occurrence of the lemma where the witness
            # reads as the base
            lem = bw[a:b]
            others = [i for i in range(1, len(bw) - n) if i != a and bw[i:i + n] == lem
                      and not (i < b and a < i + n) and reads_base(lb, sig, i, i + n)]
            if others:
                i = rng.choice(others)
                cut = page(bw, TW[sig], i, i + n)
                if cut is not None:
                    Bp, ia, ip, T = cut
                    if clase.startswith('adición'):
                        ia = ip
                    said = judge(Bp, ia, ip, clase, lectura, T, sig)
                    out.append(_row('control-repetición', False, clase, sig, uid, seed, i,
                                    v.base.strip(), lectura, 'otra repetición del lema', said))
    return out


def ve_letters(text: str) -> str:
    from foureditions.verification import verify as ve
    return ve.letters(text)


# ─────────────────────────────────────────────── the tables
def _table(title: str, head: list, rows: list) -> None:
    print(f'\n{title}')
    print('  ' + '  '.join(f'{h:<{max(10, len(h)) if i else len(h)}}' for i, h in enumerate(head)))
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            c = str(c)
            cells.append(c if not i else f'{c:>{max(10, len(str(head[i])))}}')
        print('  ' + '  '.join(cells))


def _pct(x: int, n: int) -> str:
    return f'{100 * x / n:.1f}' if n else ''


HEAD = ['way', 'true', 'of', '%', 'false', 'of', '%', 'ctrl. lectura', 'of', '%',
        'ctrl. repetición', 'of', '%']
THE_ROWS = (('claim', True), ('claim', False), ('control-lectura', False), ('control-repetición', False))


def summarize(rows: list, told: dict = None) -> dict:
    """By class and kind of row: how many claims there are, true and false, and how many pass
    under each way; and by witness the same. The books that could not be made are said apart."""
    S = {'errors': dict(told or {})}
    errors = [r for r in rows if r['kind'] == 'error']
    if errors:
        S['errors'].update(books_not_made=len(errors), first=errors[0])
    rows = [r for r in rows if r['kind'] != 'error']

    def tally(key):
        out = {}
        for k in sorted({key(r) for r in rows}, key=str):
            for kind, truth in THE_ROWS:
                rs = [r for r in rows if key(r) == k and r['kind'] == kind and r['truth'] is truth]
                if rs:
                    out[f'{k} · {kind} · {"true" if truth else "false"}'] = {
                        'n': len(rs), **{w: sum(passes(r, w) for r in rs) for w in WAYS}}
        return out

    def line(T, k, w):
        cells = [w]
        for kind, truth in THE_ROWS:
            d = T.get(f'{k} · {kind} · {"true" if truth else "false"}') or {}
            cells += [d.get(w, 0), d.get('n', 0), _pct(d.get(w, 0), d.get('n', 0))]
        return cells

    S['by class and kind'] = tally(lambda r: r['clase'])
    S['by witness'] = tally(lambda r: f"{r['clase']} · {r['sig']}")
    for clase in CLASSES:
        _table(f'{clase}: claims that pass (two of three routes), by way', HEAD,
               [line(S['by class and kind'], clase, w) for w in WAYS])
        sigs = sorted({r['sig'] for r in rows if r['clase'] == clase})

        def cell(sig, truth, w):
            d = S['by witness'].get(f"{clase} · {sig} · claim · {'true' if truth else 'false'}") or {}
            return _pct(d.get(w, 0), d.get('n', 0))
        _table(f"{clase}, by witness: % of the collation's own claims that pass, true and false",
               ['way', *(f'{s} true' for s in sigs), *(f'{s} false' for s in sigs)],
               [[w] + [cell(s, True, w) for s in sigs] + [cell(s, False, w) for s in sigs]
                for w in WAYS])
    return S


# ─────────────────────────────────────────────── the bench
def units(small: bool = False) -> tuple:
    """The units fabricated: those of `concord_bench` (`small`), or the sample of the four
    nikāyas (`calibration.SAMPLE`) and `OTHER`."""
    from foureditions.verification import calibration as cal
    from foureditions.research.precision import concord_bench
    if small == 'sample':
        return tuple(cal.SAMPLE)
    return tuple(concord_bench.UNITS) if small else tuple(cal.SAMPLE) + OTHER


def run(processes: int = None, small: bool = False, seeds: int = 2, chosen: list = None) -> dict:
    """Fabricate, collate and judge; write `truth.tsv` and `truth_summary.json`; print."""
    chosen = chosen or units(small)
    jobs = [(u, s) for u in chosen for s in range(1, seeds + 1)]
    processes = processes or min(4, os.cpu_count() or 1)
    t0 = time.time()
    if processes > 1 and len(jobs) > 1:
        with multiprocessing.get_context('fork').Pool(processes) as pool:
            done = pool.map(book, jobs)
    else:
        done = [book(j) for j in jobs]
    rows = [r for rs in done for r in rs]
    rows.sort(key=lambda r: (r['clase'], r['kind'], str(r['truth']), r['unit'], r['a'], r['sig']))
    S = summarize(rows, {'books': len(jobs), 'seconds each': round((time.time() - t0) / len(jobs), 1)})
    S.update(books=len(jobs), units=sorted({u for u, _ in jobs}), seeds=seeds,
             seconds=round(time.time() - t0))
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    with open(SUMMARY, 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, default=str)
    print(f'\n{len(jobs)} books ({S["seconds"]} s) · {len(rows)} rows · {OUT} · {SUMMARY}')
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--pequeno', action='store_true', help='the twelve units of concord_bench')
    parser.add_argument('--sin-otros', action='store_true', help='only the sample of the four nikāyas')
    parser.add_argument('--semillas', type=int, default=2)
    parser.add_argument('--procesos', type=int)
    parser.add_argument('--unidades', nargs='+')
    a = parser.parse_args(argv)
    run(a.procesos, a.pequeno or a.sin_otros and 'sample', a.semillas, a.unidades)
    return 0


if __name__ == '__main__':
    sys.exit(main())
