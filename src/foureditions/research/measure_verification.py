#!/usr/bin/env python3
"""medir_verifica — `verifica.decide` against a fabricated truth.

    python3 medir_verifica.py

The same yardstick and the same books as `medir_fiabilidad.py`: witnesses fabricated
with known alterations (`verdad.fabricate(norma=True)`), passed through the truth
collation, and for every claim the apparatus prints we know whether it is FAITHFUL —whether
it says what that witness has—. Here we look at what `verifica.decide` answers for
each of them, with the fabricated witness as the «page».

What a VERDAD/NO step has to satisfy, in this order:

    of what it calls VERDAD, how much is faithful      (it must not assert what is false)
    of what is faithful, how much it calls VERDAD      (it must not deny too much)

Limits: the fabricated witness is the whole unit, not a page; it carries no
footnotes, so subvariants (`v.l.`) cannot be measured here; and `in full`
is hardly ever fabricated.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import multiprocessing
import os
import sys

ROOT = workspace_root()
pass  # Package imports do not depend on the workspace directory.
from foureditions.verification import calibration as mf               # noqa: E402


def unit(args) -> list:
    uid, seed = args
    try:
        from foureditions.alignment import collate as co
        from foureditions.verification import ground_truth
        from foureditions.verification import verify as ve
        U = co._units()
        k = co.locate(U, uid)
        base = co._for_collation(co.aparato(U, k)[0] or '')
        book = ground_truth.fabricate(uid, base, seed=seed,
                               vecinos=ground_truth._neighboring(U, k), norm=mf.NORM)
        if ground_truth.review(book):
            return [{'error': uid}]
        s = ground_truth.passes(book)
        bw = co._for_collation(book.base).split()
        pag = {sig: ve.with_marks(t) for sig, t in book.witnesses.items()}
        # the reviewer, on the same book and through its gate (as in `medir_fiabilidad`)
        from foureditions.apparatus import revision as revision
        from foureditions.rendering import tex as tex
        notes = [{'clave': str(n), 'id': n, 'n': n, 'lema': v.base.strip(),
                  'posicion': v.position, 'remite': False,
                  'testigos': {sig: ({'lectura': tex._claimed(v, sig, l)} if l
                                     else {'silencio': v.silent(sig)})
                               | ({'completa': True} if sig in (v.complete or ())
                                  else {})
                               for sig, l in v.readings.items()
                               if sig in mf._EDITION}}
                 for n, v in enumerate(s.printed_items, 1)]
        record = {'unidad': f'{uid} (fabricada)', 'base': 'vri', 'lema_base': bw,
                'loci': {}, 'notas': notes}
        windows = {mf._EDITION[sig]: revision._words(t)
                    for sig, t in book.witnesses.items()}
        verdict_by_key = {(note['clave'], x['testigo']): x['veredicto']
               for note in revision.review(record, windows=windows)['notas']
               for x in note['veredictos']}
        can = [co.canonical_sandhi(w) for w in bw]
        # where the base abbreviates, in base words
        base_marks, k_ = [], 0
        for w in co.text_with_marks(book.base, book.base):
            if w == co._SENTINEL:
                base_marks.append(k_)
            else:
                k_ += 1
        out = []
        for num, v in enumerate(s.printed_items, 1):
            n = len(v.base.split())
            a = v.position - n
            for sig in v.readings:
                if sig not in mf._EDITION:
                    continue
                faithful = mf._ground_truth(book, v, sig, bw)[0]
                kind = mf._kind(v, sig)
                l, marks = pag[sig]
                route_decision = ve.decide(
                    {'adición (inserts X)': 'lectura'}.get(kind, kind),
                    ve.letters(' '.join(bw[:a])), ve.letters(' '.join(bw[a:v.position])),
                    ve.letters(v.readings[sig]), ve.letters(' '.join(bw[v.position:])),
                    l, marks)
                rev = verdict_by_key.get((str(num), sig), '')
                # the subtypes, to see WHERE it fails and not only how much
                from foureditions.apparatus import collated
                lem, lec = ve.letters(v.base), ve.letters(v.readings[sig])
                context = can[max(0, a - 2):v.position]
                times = sum(1 for i in range(len(can) - len(context) + 1)
                            if can[i:i + len(context)] == context) if context else 0
                near = lambda ms: any(abs(m - a) <= 6 for m in ms)
                import difflib
                difference = (len(lem) + len(lec) - 2 * sum(
                    b.size for b in difflib.SequenceMatcher(
                        None, lem, lec, autojunk=False).get_matching_blocks()))
                out.append({'sub': {
                    'la frase se repite en la unidad':
                        'una vez' if times <= 1 else
                        'dos o tres' if times <= 3 else 'cuatro o más',
                    'largo del lema': 'hasta 3 letras' if len(lem) <= 3 else
                        '4 a 8 letras' if len(lem) <= 8 else '9 o más',
                    'palabras del lema': '1' if n == 1 else '2 o 3' if n <= 3
                        else '4 o más',
                    'forma de la entrada': collated._form(
                        v.base.strip(), v.readings[sig]),
                    'cuánto cambia la lectura': '—' if not lec else
                        '1 letra' if difference <= 1 else '2 o 3 letras' if difference <= 3
                        else '4 o más',
                    'marca de abreviación de la base a 6 palabras o menos':
                        'sí' if near(base_marks) else 'no',
                    'sitio en la unidad': 'primeras o últimas 10 palabras'
                        if a < 10 or v.position > len(bw) - 10 else 'dentro',
                    'por qué no es fiel': mf._ground_truth(book, v, sig, bw)[2] or '—'},
                    'clase': kind, 'fiel': bool(faithful), 'dice': route_decision,
                            'los dos': route_decision and rev not in ('desmentida',
                                                            'no concluyente')})
        return out
    except Exception as e:
        return [{'error': f'{uid} {type(e).__name__}: {e}'}]


def main() -> int:
    jobs = [(u, s) for u in mf.SAMPLE for s in mf.SEEDS]
    rows = []
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) - 1)) as p:
        for r in p.imap_unordered(unit, jobs):
            rows += r
    for f in rows:
        if 'error' in f:
            print('ERROR', f['error'])
    rows = [f for f in rows if 'error' not in f]
    for step, field in (('PRIMER PASO · la comprobación literal', 'dice'),
                        ('LOS DOS PASOS · y que el revisor, si la miró, la confirme',
                         'los dos')):
        c = collections.Counter((f['clase'], f['fiel'], f[field]) for f in rows)
        print(step)
        print(f'{"clase":<22}{"afirm.":>8}{"fieles":>8}{"dice VERDAD":>13}'
              f'{"de VERDAD, fieles":>20}{"de fieles, VERDAD":>20}')
        for cl in sorted({f['clase'] for f in rows}) + ['TOTAL']:
            g = lambda faithful, route_decision: sum(n for (k, x, y), n in c.items()
                                       if (cl == 'TOTAL' or k == cl)
                                       and x == faithful and y == route_decision)
            tp, fp, fn = g(True, True), g(False, True), g(True, False)
            n = tp + fp + fn + g(False, False)
            print(f'{cl:<22}{n:>8}{tp + fn:>8}{tp + fp:>13}'
                  f'{100 * tp / max(1, tp + fp):>19.1f}%'
                  f'{100 * tp / max(1, tp + fn):>19.1f}%'
                  f'   (falsas dadas por VERDAD: {fp})')
    # ── by subtype, on the first step (the literal check)
    print()
    print('POR SUBTIPO · primer paso. «Niega de más»: fieles que salen NO.')
    for kind in ('lectura', 'omisión', 'adición (inserts X)', 'inserts …pe…', 'in full'):
        class_rows = [f for f in rows if f['clase'] == kind]
        if not class_rows:
            continue
        print(f'\n== {kind} ({len(class_rows)})')
        for axis in class_rows[0]['sub']:
            g = collections.defaultdict(lambda: [0, 0, 0, 0])
            for f in class_rows:
                c = g[f['sub'][axis]]
                c[0] += 1
                c[1] += f['fiel']
                c[2] += f['fiel'] and not f['dice']
                c[3] += (not f['fiel']) and f['dice']
            if len(g) < 2:
                continue
            print(f'  {axis}')
            for k, (n, fi, fn, fp) in sorted(g.items(), key=lambda z: -z[1][0]):
                print(f'     {k[:46]:<46} {n:>6} afirm. · niega de más '
                      f'{fn:>5} de {fi:>5} fieles ({100 * fn / max(1, fi):>4.1f} %)'
                      f' · falsas dadas por VERDAD {fp}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
