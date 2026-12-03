"""The `concuerda` claims that the order route as it is confirms and the lemma-only
order route does not (PLAN-concordancia-con-la-base.md, «la ruta de orden mira solo
el lema»; Jorge, 2026-11-25: «las reglas generales no deben torcerse por casos
borde. es mejor tratar esos casos como excepciones»).

    python -m foureditions.research.precision.concord_lost [--tabla]   (~5 min, 4 processes)

Every claim of the XML is judged twice with the page loaded once: `orden` as today
(`verify.order_route`: the stretch between the lemma's aligned neighbours, letter for
letter the VRI's) and `orden-lema` (`concord.LEMMA_ONLY_ORDER`: a run of WHOLE witness
words in that stretch that is the lemma by Jorge's list). Letters and general are the
same in both. **Lost**: passes today and would not pass. Every other witness of the
note and every other note is counted too, so that nothing else moves unseen.

Each lost claim is read at its site, the VRI words and the witness's between the same
aligned neighbours, and classified by comparison only (`razón`):

  división pura                    the two stretches are the same reading by Jorge's list
                                   (`collate.same_reading`): the witness reads the VRI's
                                   words and cuts them otherwise (the lemma joined to a
                                   neighbour, a compound in parts)
  mismas letras, espacio en la     the same letters, only a space differs, at a sandhi
  juntura                          junction (the PTS writes `n atthi`, `evam evaṃ`,
                                   `n etaṃ`): Jorge's list does not give them as identical
  nasal ante h                     `atidhantaṃ hi` for `atidhantañhi`, and the reverse

Since 2026-11-25, later (Jorge's list applied as it is written: pure division is asked
first, and `ñh` is `ṃh`), the last two classes no longer arise: such claims pass by the
routes. What is lost is 103, all `división pura`.

With `--tabla`, the `concord.EXCEPTIONS` entries of the lost claims that are not
exceptions yet, as Python source: after a regeneration, the cases to read before
adding them. Nothing is decided by this: the rows are written to `concord_lost.tsv`
beside this file.
"""
from __future__ import annotations

import collections
import concurrent.futures
import multiprocessing
import os
import sys

OUT = os.path.join(os.path.dirname(__file__), 'concord_lost.tsv')
DIVISION = 'división pura'
JUNTURA = 'mismas letras, espacio en la juntura'
NASAL = 'nasal ante h'

_TASKS: dict = {}


def _of_file(file: str):
    """`(routes today, routes lemma-only)` of each claim of the file, or None where
    there is no page, lemma or neighbouring word to judge it by."""
    from foureditions.verification import concord as cc
    out = []
    for p in _TASKS[file]:
        a = cc.routes(p, lemma_only=False)
        b = None if a is None else cc.routes(p, lemma_only=True)
        out.append(None if a is None or b is None else (a, b))
    return file, out


def _neighbours(p: dict, T: tuple):
    """`(VRI words, lemma start, lemma end, mapping, left, right)`: the word alignment
    of the order routes and the lemma's aligned neighbours on the page `T`."""
    from foureditions.verification import verify as ve
    Bp, ia, ip = ve.tramo(p)
    B = [ve.letters(w) for w in Bp]
    mapa = ve._mapping(tuple(B), tuple(ve.letters(w) for w in T))
    left = next((i for i in range(ia - 1, max(-1, ia - 1 - ve.NEIGHBORS), -1) if i in mapa), None)
    right = next((i for i in range(ip, min(len(B), ip + ve.NEIGHBORS)) if i in mapa), None)
    return Bp, ia, ip, mapa, left, right


def _names(r: dict) -> str:
    return ' '.join(k for k in ('letras', 'orden', 'general') if r[k]) or '-'


def _razon(vri: str, wit: str, sig: str) -> str:
    """Why the stretch of the witness is the VRI's, by comparison only; `otro` when
    it is not, even in the verification's letters."""
    from foureditions.alignment import collate as co
    from foureditions.verification import verify as ve
    if co.same_reading(wit, vri, sig):
        return DIVISION
    if ve.letters(wit) != ve.letters(vri):
        return 'otro'
    mismo = ''.join(wit.lower().split())
    if mismo == ''.join(vri.lower().split()):
        return JUNTURA
    return NASAL


def _entrada(wi: int, lema: str, wit: str, razon: str) -> str:
    """An `EXCEPTIONS` entry, on one line when it fits in 100 columns."""
    uno = f"        ({wi}, {lema!r}, {wit!r}, {razon!r}),"
    if len(uno) <= 100:
        return uno
    return f"        ({wi}, {lema!r},\n         {wit!r}, {razon!r}),"


def tabla(rows: list) -> str:
    """Python source of the `concord.EXCEPTIONS` entries of `rows` that are not
    exceptions yet, per (file, witness) and by site."""
    from foureditions.verification import concord as cc
    hechos = {(f, sig, e[0]) for (f, sig), es in cc.EXCEPTIONS.items() for e in es}
    por = collections.OrderedDict()
    for r in rows:
        if (r['archivo'], r['edicion'], r['sitio']) not in hechos:
            por.setdefault((r['archivo'], r['edicion']), []).append(r)
    out = []
    for (f, sig), rs in sorted(por.items()):
        out.append(f"    ({f!r}, {sig!r}): [")
        out.extend(_entrada(r['sitio'], r['lema'], r['texto_testigo'], r['razon'])
                   for r in sorted(rs, key=lambda r: r['sitio']))
        out.append('    ],')
    return '\n'.join(out)


def main(argv):
    from foureditions.verification import concord as cc
    from foureditions.verification import verify as ve
    pop = cc.population()
    by_file = collections.OrderedDict()
    for n, p in enumerate(pop):
        by_file.setdefault(p['archivo'], []).append(n)
    global _TASKS
    _TASKS = {f: [pop[n] for n in ns] for f, ns in by_file.items()}
    files = sorted(by_file, key=lambda f: -len(by_file[f]))
    with concurrent.futures.ProcessPoolExecutor(
            min(len(files), os.cpu_count() or 1),
            mp_context=multiprocessing.get_context('fork')) as pool:
        done = list(pool.map(_of_file, files))
    tal = collections.defaultdict(collections.Counter)
    lost = []
    for f, rs in done:
        for n, r in zip(by_file[f], rs):
            c = tal[pop[n]['edicion']]
            c['afirmaciones'] += 1
            if r is None:
                c['sin juzgar'] += 1
                continue
            a, b = r
            hoy, nuevo = sum(a.values()) >= 2, sum(b.values()) >= 2
            c['pasa hoy'] += hoy
            c['pasa solo con la nueva'] += nuevo and not hoy
            c['se pierde'] += hoy and not nuevo
            if hoy and not nuevo:
                lost.append((n, a, b))
    rows = []
    for n, a, b in lost:
        p = pop[n]
        sig = p['edicion']
        ref = p['referencias'].get(sig)
        chain, _, _, T = ve._page(sig, p['nikaya'], p['unidad'], ref)
        Bp, ia, ip, mapa, left, right = _neighbours(p, T)
        vri = ' '.join(Bp[left + 1:right])
        wit = ' '.join(T[mapa[left] + 1:mapa[right]])
        rows.append({
            'razon': _razon(vri, wit, sig), 'archivo': p['archivo'], 'unidad': p['unidad'],
            'nota': p['nota'], 'edicion': sig, 'sitio': p['_wi'],
            'direccion': (p.get('direccion') or {}).get('at', ''), 'lema': ' '.join(Bp[ia:ip]),
            'anterior': Bp[left], 'siguiente': Bp[right] if right < len(Bp) else '',
            'texto_vri': vri, 'texto_testigo': wit, 'palabras_vri': len(Bp[left + 1:right]),
            'palabras_testigo': len(wit.split()), 'rutas_hoy': _names(a), 'rutas_nueva': _names(b),
            'pagina': ref or ''})
    rows.sort(key=lambda r: (r['archivo'], r['edicion'], r['sitio']))
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write('\t'.join(rows[0]) + '\n')
        for r in rows:
            fh.write('\t'.join(str(x).replace('\t', ' ') for x in r.values()) + '\n')
    todo = collections.Counter()
    for sig in sorted(tal, key=lambda s: -tal[s]['afirmaciones']):
        c = tal[sig]
        todo.update(c)
        print(sig, dict(c))
    print('todo', dict(todo))
    print('se pierden, por lo que son iguales:', dict(collections.Counter(r['razon'] for r in rows)))
    print('se pierden, por testigo:',
          {k: v for k, v in sorted(collections.Counter(r['edicion'] for r in rows).items())})
    print(len(rows), 'filas en', OUT)
    if '--tabla' in argv:
        print(tabla(rows))


if __name__ == '__main__':
    main(sys.argv[1:])
