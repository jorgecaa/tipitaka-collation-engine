#!/usr/bin/env python3
"""Margaret Cone's criterion (a), in digital form, over /ee-sola-sn (Jorge, 2026-10-26).

"I consider erroneous any reading in an edition that differs from a unanimous reading in
the other 4 editions (that is, a 4-1), only when the word (1) does not appear in the
dictionary and is impossible, (2) is at a short Levenshtein distance from the unanimous
reading of the other 4." Translated thus, with what Jorge chose:

- **unanimous**: the VRI, the Thai, the Sinhalese, the Mahāsaṅgīti and, where the
  unit has it, the Cambodian (DECIDE 2 of PLAN-khmer-fase3.md) carry, letter for letter and
  without spaces or signs, «previous word + the VRI's form + next word» in the
  text the collation uses (`collate.texts`). Strict: a neighbour written otherwise in
  a single edition leaves the case out;
- **not in the dictionary**: every case on the page meets it (that is how it is built);
- **impossible**: `dpd-db`'s judge (`juzga_pts.judge`, PTS notation) takes it as not Pāli with
  basis `no_word` —its spelling derives from nothing known—; `possible` (well formed, nobody
  carries it) does not count;
- **short**: `abugida`'s phonological distance ≤ 1.7 between the **whole** Eᵉ reading and
  the **whole** VRI lemma, without spaces or signs and with word-final `m` as `ṃ`
  (an abbreviated lemma `A … B` is left out). Jorge, 2026-10-27: before it was Levenshtein (≤ 1,
  then 2, 3 and 4); at 4 notes came in that spend the distance on an added word
  (`kim ābhinivissa`, `tam mahānama`), and `m` for `ṃ` counted as a change. Over the 80
  cases Levenshtein ≤ 4 had given, `abugida` puts the 77 applied at 0.295–1.627 and
  the 3 set aside by hand at 2.279–2.902; the cut comes from those same cases, not from a
  known truth. The first version
  measured the stretch of the reading closest to the lemma, and so matched the distance of one word
  with the impossibility of another (`sambhavesinaṃ va` against `vā`): it was applied, undone
  by restoring both files and fixed the same day.
- **or unattested** (Jorge, 2026-10-27: "an erratum, even if morphologically possible,
  would fall in an attestation test"; "rare forms out, they do not help"): instead of
  `no_word`, it is enough that the reading's weakest word appears in **none of
  the other three editions** (VRI, Thai, Sinhalese; the formula of
  `revisa_atestiguacion` without the PTS's corpus, which gives 1). Without the PTS because its
  errata repeat on its own pages (`ñānaṃ`, `patipadā`): over the sample of 100
  Saṃyutta Eᵉ readings judged by Claude (AI, without scan), counting the PTS half
  of the best-attested stretch were errata; without it, at 1 there were 46 errata of 69, above
  1, 6 of 31. The first version, the same day, required «only at its own site» counting
  the PTS (48 notes), which stays inside this one.
- **an edition that does not carry the passage does not vote** (Jorge, 2026-10-27, for `dhanuggaho` /
  `danuggaho`, whose uddāna is missing from the Thai span: "refine the test first and then
  apply"): if of the four only one does not carry the key, and in it neither the five
  previous words nor the five following appear (similarity < 70, `rapidfuzz.partial_ratio`
  over the letters), the other three are enough. In the 475 editions that do carry the key,
  the better of the two sides always gives ≥ 91; between 70 and 91 it is left out as doubtful.
  **The Sinhalese never drops out this way** (Jorge: "with the Sinhalese it is mandatory, if we see
  PTS"): if it is the one that does not carry the passage, there is no criterion.

What meets everything is answered **«blacklist»**, marked `por_criterio: a`, without looking at the
scan: the note leaves the XML at the next regeneration (`blacklist.txt`, only that note).
Only **pending** cases; in a `throughout` note, only if all its pending
occurrences qualify. What was judged stays in `revision-ee-sola-sn/criterio-a.json`.

Since 2026-10-27 also over /ee-sola-mn (Jorge: "now I want to do the same, but
with the majjhima nikāya", with all the rules): `--libro MN` writes
`revision-ee-sola-mn/criterio-a.json`.

    python3 criterio_a_ee.py                      # measures and writes the json (~30 s)
    python3 criterio_a_ee.py --aplica             # also answers «blacklist»
    python3 criterio_a_ee.py --libro MN --aplica  # the same in the Majjhima
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import datetime
import json
import os
import re
import sys
import unicodedata

ROOT = workspace_root()
BOOKS = {'SN': 'revisa_ee_sola_sn', 'MN': 'revisa_ee_sola_mn', 'AN': 'revisa_ee_sola_an'}


def salida(libro: str = 'SN') -> str:
    return project_path(f'revision-ee-sola-{libro.lower()}', 'criterio-a.json')


OUTPUT = salida('SN')
DISTANCE = 1.7
IMPOSSIBLE = ('no_word',)
UNATTESTED = 1.0                        # in none of the other three editions
OUTSIDE_PTS = ('vri', 'se', 'bjt')


def _without_pts(C: dict, w: str) -> float:
    v = 1.0
    for s in OUTSIDE_PTS:
        p, n = C[s][0][w], C[s][1][w]
        v *= 1 + (p * p / n if n else 0.0)
    return v
#: the Cambodian edition votes where the unit has it (DECIDE 2 of
#: PLAN-khmer-fase3.md, Jorge, 2026-11-20: «es otro testigo textual, como Ce o Ee»)
OTHERS = ('vri', 'se', 'bjt', 'ms', 'ke')
SILENT = 70                                  # neither the context before nor the one after
#: the Sinhalese always votes: the PTS was edited on Sinhalese manuscripts (Jorge, 2026-10-27:
#: "with the Sinhalese it is mandatory, if we see PTS")
MANDATORY = ('bjt',)


def _n(t: str) -> str:
    return unicodedata.normalize('NFC', t.lower())


def _letters(t: str) -> str:
    return re.sub(r'[\W\d_]+', '', _n(t).replace('ṁ', 'ṃ'))


def _nasal(t: str) -> str:
    """The PTS's word-final `m` as `ṃ`."""
    return re.sub(r'm(?![^\W\d_])', 'ṃ', _n(t))


def _words(t) -> list:
    return [w for w in t if _letters(w)]


def judge(m) -> list:
    from foureditions.apparatus import collated as cl
    from foureditions.alignment import collate as co
    from foureditions.alignment import judge_pts
    from abugida import distance
    from foureditions.web import review_attestation as A
    C = A.counts()
    r = m._load()
    cs = [c for c in m.casos() if c['id'] not in r and m._reading(c).strip()
          and not c['nota'].startswith('Eᵉ inserts')]
    texts, by_file = {}, collections.defaultdict(set)
    for c in cs:
        by_file[c['archivo']].add(c['unidad'])
    for a, ids in by_file.items():
        us = cl.units_of(a)
        for i, u in enumerate(us):
            if u['id'] in ids:
                texts[u['id']] = {k: _letters(v or '') for k, v in co.texts(us, i).items()}
    def reading(c):
        """The reading with the vowel elided by an apostrophe restored from the lemma
        (`kir` → `kira`; Jorge, 2026-10-27): the apostrophe is not a missing letter."""
        return ' '.join(m.restore(_n(w), c['lema'], lemma_only=True)[0]
                        for w in re.findall(r'[^\W\d_]+', m._reading(c)))
    juez = judge_pts.judge(sorted({w for c in cs for w in reading(c).split()}), 'pts')
    out = []
    for c in cs:
        lemma = c['lema'].replace(' … ', ' ')
        k = len(lemma.split())                 # `before` ends with the lemma's words
        pre = _words(c['antes'])[:-k][-1:] if len(_words(c['antes'])) > k else []
        post = _words(c['despues'])[:1]
        key = _letters(' '.join(pre + [lemma] + post))
        has = texts.get(c['unidad'], {})
        missing = [ed for ed in OTHERS if (ed != 'ke' or ed in has)
                   and key not in has.get(ed, '')]
        callan = []
        if len(missing) == 1 and missing[0] not in MANDATORY:
            from rapidfuzz import fuzz
            pa = _words(c['antes'])
            a_ = _letters(' '.join(pa[:-k][-5:])) if len(pa) > k else ''
            d_ = _letters(' '.join(_words(c['despues'])[:5]))
            s_ = texts.get(c['unidad'], {}).get(missing[0], '')
            if a_ and d_ and max(fuzz.partial_ratio(a_, s_), fuzz.partial_ratio(d_, s_)) < SILENT:
                callan = missing
        ws = reading(c).split()
        dist = (round(distance(_letters(_nasal(reading(c))), _letters(_nasal(lemma))), 3)
                if '…' not in c['lema'] else 99)
        bases = {_n(w): (juez.get(_n(w)) or {}).get('base') for w in ws}
        impossible = [w for w, b in bases.items() if b in IMPOSSIBLE]
        at = min((_without_pts(C, A.nasal(_n(w))) for w in ws), default=99)
        alone = at <= UNATTESTED
        out.append({'id': c['id'], 'nota_id': c.get('nota_id', c['id']), 'nota': c['nota'],
                    'lema': lemma, 'faltan': missing, 'distancia': dist, 'juez': bases,
                    'atestiguacion': round(at, 3),
                    'callan': callan,
                    'erronea': (not missing or missing == callan) and (bool(impossible) or alone)
                    and dist <= DISTANCE})
    return out


def aplica(m, rows: list) -> int:
    por_nota = collections.defaultdict(list)
    for f in rows:
        por_nota[f['nota_id']].append(f)
    n = 0
    for note_id, fs in por_nota.items():
        if not all(f['erronea'] for f in fs):
            continue
        f = fs[0]
        bad = ', '.join(w for w, b in f['juez'].items() if b in IMPOSSIBLE)
        por_que = (f"Eᵉ «{bad}» no se deriva (dpd-db: no_word)" if bad else
                   f"Eᵉ «{f['nota'][3:]}» no aparece en la VRI, la tailandesa ni la cingalesa")
        quienes = {'vri': 'VRI', 'se': 'Sᵉ', 'bjt': 'Cᵉ', 'ms': 'Ms'}
        carry = ', '.join(v for k, v in quienes.items() if k not in f.get('callan', []))
        silent = ''.join(f" ({quienes[e]} no trae el pasaje)" for e in f.get('callan', []))
        r = m.to_blacklist(f['id'], nota_xml=f['nota'], por='a', nota=(
            f"criterio (a): {carry} traen «{f['lema']}»{silent}; {por_que}, a distancia "
            f"fonológica {f['distancia']} (abugida; automática, sin mirar el escaneo)"))
        if r.get('error'):
            continue
        n += r.get('apariciones', 1)
    return n


def main(argv=None) -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--aplica', action='store_true', help='responder «blacklist» a las erróneas')
    ap.add_argument('--libro', choices=sorted(BOOKS), default='SN')
    a = ap.parse_args(argv)
    pass  # Package imports do not depend on the workspace directory.
    import importlib
    m = importlib.import_module(BOOKS[a.libro])
    from foureditions.web import review_pts
    rows = judge(m)
    review_pts._write(salida(a.libro), {
        'que_es': f'Criterio (a) de Cone sobre los pendientes de /ee-sola-{a.libro.lower()} (`criterio_a_ee.py`): '
                  'otras 4 unánimes, forma no_word o ausente de VRI, Sᵉ y Cᵉ, distancia de abugida ≤ 1,7 (m final como ṃ).',
        'fecha': datetime.date.today().isoformat(), 'casos': rows})
    print(f"{sum(f['erronea'] for f in rows)} erróneas de {len(rows)} pendientes con lectura")
    if a.aplica:
        print('respondidos «blacklist» por el criterio (a):', aplica(m, rows))


if __name__ == '__main__':
    main()
