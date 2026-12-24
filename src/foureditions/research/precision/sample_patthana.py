"""Forty notes per edition of the Paṭṭhāna's own collation, for Jorge to judge (docs/PLAN-patthana.md, D5).

    python -m foureditions.research.precision.sample_patthana        (a minute)

Drawn at random with a fixed seed, in three groups: variants that two routes of `patthana_verify`
demonstrate, variants that they do not, and words that the edition abbreviates. The sheets
(`muestra-oro/patthana-{edition}-{DATE}.md`) tell neither the group nor what the program found: that is in
the key, with the size of each group, by which its cases must be weighed. **A sheet that exists is not
written again**: it may hold answers.

The notes are those of each edition by itself, before the editions that say the same are joined in one.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import random

from foureditions.alignment import patthana_align as pa
from foureditions.alignment import patthana_windows as pw
from foureditions.research.precision import measure_patthana_truth as truth
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.verification import patthana_verify as pv

DATE, SEED = '2026-12-24', 20261224
GROUPS = {'variante demostrada': 20, 'variante sin demostrar': 12, 'abreviatura': 8}
AROUND = 25
FOLDER = os.path.join(OUT_DIR, 'muestra-oro')
EDITION_OF = {v: k for k, v in truth.measure.SIGLA.items()}
NAMES = {'Se': ('Sᵉ', 'tailandesa'), 'Ke': ('Kᵉ', 'camboyana'), 'Ee': ('Eᵉ', 'Pali Text Society, copia de GRETIL'),
         'Ce': ('Cᵉ', 'cingalesa, Buddha Jayanti'), 'Ms': ('Mᵉ', 'Mahāsaṅgīti')}
HEAD = """# Paṭṭhāna: 40 notas de {siglum} para juzgar

Son 40 notas del cotejo nuevo del Paṭṭhāna, edición {siglum} ({name}), sorteadas al azar. Sirven para saber cuántas
son correctas en la edición real: el banco de pruebas no puede decirlo. **No se muestra lo que el programa concluyó de
cada una**; está en un archivo aparte.

## Cómo responder

Cambie `[ ]` por `[x]` en una sola casilla:

- **A — La nota es buena.** La edición trae eso **en ese sitio**.
- **B — La nota es falsa.** La edición no trae eso, o lo trae en otro sitio: la fórmula está emparejada con otra.
- **C — Es cierta, pero no como nota.** No es una variante, o el lema está mal delimitado.
- **D — No se puede decidir** con lo que se muestra.

## Cómo leer cada caso

- **⟦ ⟧** encierra en VRI las palabras de las que habla la nota, y en la edición el sitio donde el programa las puso.
  **⟦—⟧**: ahí la edición no trae esas palabras; si las abrevia, la señal está al lado.
- «La edición abrevia» quiere decir que no imprime esas palabras, pero lo señala (`…pe…`, `°`, una palabra cortada).
- Los dos textos salen con sus propios `…pe…`: donde VRI abrevia y la edición trae el pasaje, eso se ve ahí.
- El texto de la edición es el de la copia digital del proyecto, no el escaneo. La página es la de esa copia.
"""


def group(c: truth.Claim) -> str:
    if c.silence == 'abbr.':
        return 'abreviatura'
    shown = pv.level(c.routes.split(), c.silence) >= pv.NEEDED
    return 'variante demostrada' if shown else 'variante sin demostrar'


def draw(claims: list) -> tuple:
    """`({edition: its cases in a random order}, {edition: {group: how many there are}})`."""
    cases, sizes = {}, {}
    for s in NAMES:
        rng, own = random.Random(f'{SEED} {s}'), {g: [c for c in claims if c.edition == s and group(c) == g] for g in GROUPS}
        cases[s] = [c for g, n in GROUPS.items() for c in rng.sample(own[g], min(n, len(own[g])))]
        rng.shuffle(cases[s])
        sizes[s] = {g: len(x) for g, x in own.items()}
    return cases, sizes


def page(section: dict, edition: str, k: int) -> str:
    """The page of word `k` of a section."""
    return next((str(p) for p, first in reversed(section[edition]['páginas']) if first <= k), '—')


def passage(c: truth.Claim, sections: dict) -> dict:
    """What a case shows of the two texts."""
    s, edition = sections[c.section], EDITION_OF[c.edition]
    given = pw.text_of(s, 'vri').split()         # with its own `…pe…`, which the collation sets aside
    raw = pa.prepare(given, 'vri').raw
    words, (_, first, after) = pw.text_of(s, edition).split(), pa.given(s, edition)
    begin = pw.span(s, edition)[0]
    if c.reading:
        k, r = first[c.start] - begin, after[c.stop - 1] - begin
    else:                                # a silence cites the word before it
        k = r = 0 if not c.start and not c.first else after[c.start] - begin

    def shown(said, i: int, j: int) -> str:
        left, right = max(0, i - AROUND), j + AROUND
        return ' '.join(x for x in ('…' * (left > 0), *said[left:i], f"**⟦{' '.join(said[i:j]) or '—'}⟧**",
                                    *said[j:right], '…' * (right < len(said))) if x)
    return {'base': shown(given, raw[c.first], raw[c.end - 1] + 1), 'edition': shown(words, k, r),
            'página': page(s, edition, k), 'página de VRI': page(s, 'vri', raw[c.first])}


def says(c: truth.Claim, siglum: str) -> str:
    if c.silence == 'abbr.':
        return f'{siglum} abrevia estas palabras'
    if not c.reading:
        return f'{siglum} no trae estas palabras'
    return f'«{c.lemma}» → {siglum} «{c.reading}»'


def sheet(s: str, cases: list, sections: dict) -> str:
    siglum, name = NAMES[s]
    out = [HEAD.format(siglum=siglum, name=name)]
    for n, c in enumerate(cases, 1):
        x, where = passage(c, sections), sections[c.section]
        title = ' · '.join(v for v in (where['matriz'], where['pada'], where['capítulo'], where['modo']) if v)
        out.append(f"### {n}. {c.section.split('/')[0]} · {title}\n\n"
                   f"- **Dónde:** {siglum}, p. {x['página']}; VRI, p. {x['página de VRI']}\n"
                   f"- **VRI:** {x['base']}\n- **La nota dice:** {says(c, siglum)}\n"
                   f"- **Texto de la edición:** {x['edition']}\n\n"
                   f"Respuesta: [ ] A   [ ] B   [ ] C   [ ] D\n\nComentario:\n")
    return '\n'.join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--procesos', type=int, default=min(3, multiprocessing.cpu_count()))
    claims = truth.real(ap.parse_args().procesos)
    truth.run_real(claims)
    cases, sizes = draw(claims)
    sections = {s['id']: s for s in pw.load()['secciones']}
    files = {f'patthana-{s}-{DATE}.md': sheet(s, own, sections) for s, own in cases.items()}
    files[f'clave-patthana-{DATE}.json'] = json.dumps(
        {'semilla': SEED, 'tamaño de cada grupo': sizes,
         'casos': {s: [{'n': n, 'grupo': group(c), **c._asdict()} for n, c in enumerate(own, 1)]
                   for s, own in cases.items()}}, ensure_ascii=False, indent=1) + '\n'
    for name, text in files.items():
        path = os.path.join(FOLDER, name)
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                print(name, 'ya existe y no se toca:', 'igual' if fh.read() == text else 'DISTINTO')
            continue
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        print(name, 'escrito')


if __name__ == '__main__':
    main()
