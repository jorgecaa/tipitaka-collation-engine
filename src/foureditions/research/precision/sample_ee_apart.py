"""Notes of Eᵉ in the Yamaka and in the Cūḷaniddesa, drawn to be judged (docs/PLAN-patthana.md, phase 6).

    python -m foureditions.research.precision.sample_ee_apart        (a minute)

As `sample_patthana`: drawn at random with a fixed seed among the notes that two routes demonstrate, those
that they do not and the abbreviations. The sheet (`muestra-oro/ee-aparte-{DATE}.md`) does not tell which is
which; the key does, with the size of each group. A first draw (seed 20261225) was read to find faults, which
were corrected, and does not count. **A sheet that exists is not written again.**
"""
from __future__ import annotations

import collections
import json
import os
import random

from foureditions.alignment import ee_apart as ea
from foureditions.alignment import ee_apart_build as build
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.verification import patthana_verify as pv

DATE, SEED, AROUND = '2026-12-24', 20261226, 18
FOLDER = os.path.join(OUT_DIR, 'muestra-oro')
WORKS = {'Yam': 'Yamaka', 'Nidd II': 'Cūḷaniddesa'}
GROUPS = {('Yam', 'demostrada'): 50, ('Yam', 'sin demostrar'): 30,
          ('Nidd II', 'demostrada'): 20, ('Nidd II', 'sin demostrar'): 10}
HEAD = """# Eᵉ en el Yamaka y el Cūḷaniddesa: notas para juzgar

Notas del cotejo de la PTS (copia de GRETIL), sorteadas al azar. No se dice qué concluyó el programa de cada una.

- **A — La nota es buena.** La PTS trae eso en ese sitio.
- **B — La nota es falsa.** No lo trae, o lo trae en otro sitio.
- **C — Es cierta, pero no como nota.** No es una variante, o el lema está mal delimitado.
- **D — No se puede decidir** con lo que se muestra.

**⟦ ⟧** encierra las palabras de que habla la nota. **⟦—⟧**: ahí la PTS no las trae.
"""


def claims() -> list:
    """Every variant of Eᵉ: `(work, group, unit, position, lemma, reading, the two passages, page)`."""
    out = []
    for unit in ea.load()['unidades']:
        base, _ = build._base(unit)
        got, its = ea.of_unit(unit, ' '.join(base)), ea.items(unit)
        cells = [c for c in ea.cells(unit, base)[0] if len(c) == 4]
        level = {(first, last): n for first, last, n in got.levels}
        for v in got.variants:
            if v.abbreviate or v.complete:
                continue
            last = v.position
            first = last - len(v.base.split())
            a, b, k, r = next(c for c in cells if c[0] <= first < c[1])
            left, right = max(0, first - AROUND), last + AROUND
            shown = ' '.join([*base[left:first], f'**⟦{v.base}⟧**', *base[last:right]])
            # the place in the book, by the proportion of the paragraph: enough to find it by eye
            at = k + round((first - a) * (r - k) / max(1, b - a))
            its_text = ' '.join(x.word for x in its[max(k - 4, at - 2 * AROUND):min(r + 4, at + 2 * AROUND)])
            work = 'Nidd II' if unit.startswith('Nidd') else 'Yam'
            group = 'demostrada' if level[first + 1, last] >= pv.NEEDED else 'sin demostrar'
            out.append((work, group, unit, last, v.base, v.readings['Ee'], shown, its_text, v.page['Ee']))
    return out


def main() -> None:
    every, rng, cases = claims(), random.Random(SEED), []
    sizes = collections.Counter(c[:2] for c in every)
    for g, n in GROUPS.items():
        own = [c for c in every if c[:2] == g]
        cases += rng.sample(own, min(n, len(own)))
    rng.shuffle(cases)
    sheet = [HEAD]
    for n, (_, _, unit, _, lemma, reading, base, its, page) in enumerate(cases, 1):
        note = f'«{lemma}» → Eᵉ «{reading}»' if reading else f'Eᵉ no trae «{lemma}»'
        sheet.append(f'### {n}. {unit} · {page}\n\n- **VRI:** {base}\n- **La nota dice:** {note}\n'
                     f'- **PTS:** {its}\n\nRespuesta: [ ] A   [ ] B   [ ] C   [ ] D\n\nComentario:\n')
    key = {'semilla': SEED, 'tamaño de cada grupo': {' '.join(g): n for g, n in sizes.items()},
           'casos': [{'n': n, 'obra': c[0], 'grupo': c[1], 'unidad': c[2], 'posición': c[3], 'lema': c[4],
                      'lectura': c[5]} for n, c in enumerate(cases, 1)]}
    for name, text in ((f'ee-aparte-{DATE}.md', '\n'.join(sheet)),
                       (f'clave-ee-aparte-{DATE}.json', json.dumps(key, ensure_ascii=False, indent=1) + '\n')):
        path = os.path.join(FOLDER, name)
        if os.path.exists(path):
            print(name, 'ya existe y no se toca')
            continue
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        print(name, 'escrito')


if __name__ == '__main__':
    main()
