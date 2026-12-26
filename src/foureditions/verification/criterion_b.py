#!/usr/bin/env python3
"""prueba_criterio_b — the collation's criterion (b), outside the pipeline.

Criterion (b) (Jorge, 2026-10-19): when a site is 4-1 and the odd reading can
be explained by a pair of the visual sets of `criterio_visual` **and both
forms are in the dictionary** (DPD), the glyph difference is not enough to
discard: it may be a different word. The semantic distance between
a sample of the definitions of the two forms is measured with Dharmamitra's embedder
(`buddhist-nlp/mitra-qwen35-2b-embedder`) and, if they diverge, the case goes to
`criterio-b.json` for Jorge to verify in the webapp —whether the difference
exists or is a typo— before correcting anything.

The model is loaded here, never in `colacionada.py`: the JSON stays frozen and the
XML calls no model (the API rule: out of the path).

    python3 prueba_criterio_b.py            # writes criterio-b.json
    python3 prueba_criterio_b.py --tabla    # all the pairs and their cosine
    python3 prueba_criterio_b.py --tsv criterio-b.tsv  # and the table to a file
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import argparse
import datetime
import json
import os
import re
import sqlite3

ROOT = workspace_root()
#: the DPD the engine opens: `FOUREDITIONS_DPD`, or the project's own, read from its copy in memory
from foureditions.apparatus.compounds import dpd_path
DPD = dpd_path()
MANUAL = project_path('tipitaka-collated', 'REVISION-MANUAL.tsv')
OUTPUT = project_path('criterio-b.json')
MODEL = os.environ.get(
    'FOUREDITIONS_EMBEDDER',
    project_path('.models', 'mitra-qwen35-2b-embedder'))
#: cosine below which the definitions diverge. Calibrated on 2026-10-19
#: over the 51 pairs: there is a gap between 0.737 and 0.794, and below are those
#: that read as different words (`aho`/`ato`, `pihessati`/`vihessati`,
#: `vattāro`/`cattāro`); above, those that are the same word or nearly
#: (`majjhanhike`/`majjhantike`, `abyābajjhaṃ`/`abyāpajjhaṃ`).
THRESHOLD = 0.75
#: how many characters of definition are given to the embedder on each side (the sample)
SAMPLE = 800

_SIGLUM = re.compile(r'^(?:[BCES]ᵉ|Kᵉ|Ms|[BC][¹²])(?:\s+ᵛ·ˡ·)?$')
_TAIL = re.compile(r'\s+(?:similarly\s+)?throughout(?:,\s*except as noted)?\s*$')


def reading_of(cell: str) -> str:
    """`Cᵉ vāhaṃ throughout` → `vāhaṃ`: the reading without siglum or tail."""
    t = (cell or '').strip()
    t = _TAIL.sub('', t)
    parts = t.split()
    if parts and _SIGLUM.match(parts[0]):
        parts = parts[1:]
    return ' '.join(parts).strip()


def definitions(con, forma: str):
    """The sample of the definition of `form` in DPD, or None if it is not there.

    The three things the dictionary says of the form are put together: **how it
    breaks down** (`deconstructor`: `rājāva` → `rājā + eva`, `rājā + iva`),
    **what it is** (`grammar`: `[lemma, pos, inflection]`) and **what it means**
    (`meaning_1`/`meaning_2` of its lemmas). Without the breakdown, two forms
    like `rājāva` and `rājāca` give the same definition —both are «king»— and the
    embedder does not see the difference. It is trimmed to `SAMPLE` characters.
    """
    row = con.execute('select headwords, deconstructor, grammar from lookup '
                       'where lookup_key=? limit 1', (forma,)).fetchone()
    if not row or not row[0]:
        return None
    ids = json.loads(row[0])
    if not ids:
        return None
    parts = []
    if row[1]:
        try:
            parts += [str(a) for a in json.loads(row[1])]
        except (ValueError, TypeError):
            pass
    if row[2]:
        try:
            parts += [f'{lemma} ({position}, {g})' for lemma, position, g in json.loads(row[2])]
        except (ValueError, TypeError):
            pass
    marks = ','.join('?' * len(ids))
    glosses = []
    for lemma, position, m1, m2 in con.execute(
            f'select lemma_1, pos, meaning_1, meaning_2 from dpd_headwords '
            f'where id in ({marks})', ids):
        for m in (m1, m2):
            if m and m.strip():
                glosses.append(f'{lemma} ({position}): {m.strip()}')
    glosses = list(dict.fromkeys(glosses))
    if not parts and not glosses:
        return None
    sample = ' | '.join(parts)
    if glosses:
        sample += (' — ' if sample else '') + ' | '.join(glosses)
    return sample[:SAMPLE]


def casos(con, rows):
    """The pairs (lemma, reading) with both forms in DPD and a definition."""
    out = []
    for r in rows:
        lemma = (r[7] if len(r) > 7 else '').strip()
        reading = reading_of(r[5] if len(r) > 5 else '')
        if not lemma or not reading or ' ' in lemma or ' ' in reading:
            continue
        dl, dr = definitions(con, lemma), definitions(con, reading)
        if not dl or not dr:
            continue
        out.append({'unidad': r[0], 'archivo': r[1], 'ref': r[2], 'testigo': r[3],
                    'lema': lemma, 'lectura': reading,
                    'definicion_lema': dl, 'definicion_lectura': dr})
    return out


def embed(texts, modelo: str = MODEL, batch: int = 16):
    """L2-normalised vectors from the embedder, last token with left padding."""
    import torch
    from transformers import AutoModel, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(modelo)
    tok.padding_side = 'left'
    model = AutoModel.from_pretrained(modelo, dtype=torch.float32).eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), batch):
            enc = tok(texts[i:i + batch], padding=True, truncation=True,
                      max_length=512, return_tensors='pt')
            h = model(**enc).last_hidden_state[:, -1]
            out.extend(torch.nn.functional.normalize(h.float(), dim=-1).tolist())
    return out


def _cosine(a, b) -> float:
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if not na or not nb:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def measure(evaluated, embed_fn=None, threshold: float = THRESHOLD):
    """Adds to each case its cosine and whether it diverges, with the given vectors."""
    if not evaluated:
        return []
    embed_fn = embed_fn or embed
    texts = [t for c in evaluated for t in (c['definicion_lema'], c['definicion_lectura'])]
    neighbors = embed_fn(texts)
    out = []
    for i, c in enumerate(evaluated):
        similarity = _cosine(neighbors[2 * i], neighbors[2 * i + 1])
        out.append({**c, 'coseno': round(similarity, 4), 'divergente': similarity < threshold})
    return out


def manual_rows(path: str = MANUAL):
    """The rows of `REVISION-MANUAL.tsv` set aside for «visual confusion»."""
    out = []
    with open(path, encoding='utf-8') as fh:
        for r in __import__('csv').reader(fh, delimiter='\t'):
            if len(r) > 10 and 'confusión visual' in r[-1]:
                out.append(r)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--tabla', action='store_true', help='imprime todos los pares y su coseno')
    ap.add_argument('--umbral', type=float, default=THRESHOLD)
    ap.add_argument('--manual', default=MANUAL)
    ap.add_argument('--salida', default=OUTPUT)
    ap.add_argument('--tsv', default=None, help='escribe todos los pares con su coseno')
    args = ap.parse_args(argv)

    from foureditions.config import ram
    con = sqlite3.connect(f'file:{ram.dictionary(DPD)}?immutable=1', uri=True)
    rows = manual_rows(args.manual)
    evaluated = casos(con, rows)
    medidos = measure(evaluated, threshold=args.umbral)
    divergent = [c for c in medidos if c['divergente']]
    divergent.sort(key=lambda c: c['coseno'])
    if args.tabla:
        for c in sorted(medidos, key=lambda c: c['coseno']):
            print(f"{c['coseno']:.4f}\t{c['unidad']}\t{c['lema']}\t{c['lectura']}")
    if args.tsv:
        with open(args.tsv, 'w', encoding='utf-8') as fh:
            fh.write('coseno\tunidad\tref\ttestigo\tlema\tlectura\tdivergente\n')
            for c in sorted(medidos, key=lambda c: c['coseno']):
                fh.write(f"{c['coseno']}\t{c['unidad']}\t{c['ref']}\t{c['testigo']}\t"
                         f"{c['lema']}\t{c['lectura']}\t{int(c['divergente'])}\n")
    output = {
        '_meta': {
            'criterio': 'b: 4-1 explicable por los conjuntos visuales y ambas formas en DPD',
            'modelo': 'buddhist-nlp/mitra-qwen35-2b-embedder',
            'umbral_coseno': args.umbral,
            'muestra_caracteres': SAMPLE,
            'fecha': datetime.date.today().isoformat(),
            'filas_con_confusion_visual': len(rows),
            'pares_evaluados': len(evaluated),
            'divergentes': len(divergent),
            'nota': 'para verificar en la webapp si la diferencia existe o es un typo; '
                    'no se corrige aquí',
        },
        'casos': divergent,
    }
    with open(args.salida, 'w', encoding='utf-8') as fh:
        json.dump(output, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    print(f'{len(evaluated)} pares evaluados, {len(divergent)} con divergencia '
          f'→ {args.salida}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
