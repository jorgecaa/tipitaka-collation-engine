"""A lower bound on how much of a perfect apparatus the published XML covers.

Question (Jorge, 2026-11-28): if a perfect aligner registered 100 % of the differences
between the base and each witness, what share of that does this software deliver — at least?

Denominator S (a superset of the truth).  For a unit and a witness, the base words and the
witness words as the collation receives them (`collate.texts` → `_for_collation`), compared
word list against word list by `difflib.SequenceMatcher(autojunk=False)`, not by the
collation.  Every non-equal block is a *site*; a block is dropped only when it differs in
nothing the project declares identical (memory «Idéntica vs convención»): word division
alone, `ṃy`/`ññ`, word-final `m`/`n`/`ṅ` = `ṃ`, `ṃ` before a nasal = that nasal doubled
(`evaṃnāmo` = `evannāmo`), and the separated `ti` (word division).  Sandhi, spelling,
abbreviation and the rest stay in S.  Pure insertions before the first or after the last
base word are left out (the window surplus of page-cited witnesses carries the neighbouring
units' text; a base-anchored apparatus has no site there).

Numerator T.  A site counts as covered when a claim the published XML keeps for that witness
(`notas-del-xml.json` → the note's place in the cached record) touches it.  `throughout`
notes count only at their own place (conservative).  T is then multiplied by a lower bound
on the precision of published claims (`P_MIN`, from `stats.json`: A by bracket, pending
counted wrong, lower Jeffreys bound).

Sample.  60 collated units drawn with probability proportional to their base word count
(SHA-256 of a seed, systematic PPS), so the pooled ratio estimates the word-weighted share.
Since 2026-12-06 each edition's figure (`by_witness`) has its own 60, drawn only from the
units that collate it (`witness_frame`); the pooled figure (`all`) keeps the common sample.
Bound: the 5th percentile of a bootstrap over units (one-sided 95 %).  Quarantined units
count 0 for the canon-wide figure.

Named `measure_` to stay outside the collation fingerprint.  Recollates nothing.

    python -m foureditions.research.precision.measure_coverage_bound [--n 60] [--seed S]
"""
from __future__ import annotations

import argparse
import difflib
import glob
import hashlib
import json
import os
import pickle
import random
import re
import sys

from foureditions.config.runtime import workspace_root

ROOT = workspace_root()
CACHE = os.path.join(ROOT, 'var', 'cache-cotejo')
SIDECAR = os.path.join(ROOT, 'research', 'informes', 'notas-del-xml.json')
OUT_DIR = os.path.join(ROOT, 'research', 'precision')
#: What `python -m tipitaka_collation_engine regenerate` publishes (`--output`, by default
#: `build/collated`): the collation cache of the current run, named by `cotejo-vigente`, and
#: the notes of the XML. Used when present, before the `var/` and `research/` layout above.
PUBLISHED = os.path.join(ROOT, 'build', 'collated')


def published() -> tuple:
    """(collation cache folder, notes of the XML) of the last regeneration."""
    current = os.path.join(PUBLISHED, 'cotejo-vigente')
    if os.path.isfile(current):
        with open(current) as fh:
            key = fh.read().strip()
        folder = os.path.join(PUBLISHED, 'cache-cotejo', key)
        sidecar = os.path.join(PUBLISHED, 'informes', 'notas-del-xml.json')
        if os.path.isdir(folder) and os.path.isfile(sidecar):
            return folder, sidecar
    return max(glob.glob(os.path.join(CACHE, '*/')), key=os.path.getmtime), SIDECAR
SEED = 'foureditions-coverage-bound-2026-11-28'
P_MIN = 0.9346   # stats.json A_bracket, global, pending counted wrong, Jeffreys lower
KEY = {'Se': 'se', 'Ee': 'pts', 'Ce': 'bjt', 'Ke': 'ke', 'Ms': 'ms'}


def canon(w: str) -> str:
    """One word with the project's declared identities applied (both sides alike)."""
    w = w.lower().replace('ṁ', 'ṃ').replace('-', '').replace("'", '').replace('’', '')
    w = w.replace('ññ', 'ṃy')
    w = re.sub(r'ṃ([nm])', r'\1\1', w)                # ṃn = nn, ṃm = mm
    w = re.sub(r'[mnṅ]$', 'ṃ', w)
    return w


_NASAL_BEFORE_CONSONANT = re.compile(r'[ṅñnm](?=[kgcjṭḍtdnpbmyrlvsh])')


def letters(ws) -> str:
    """Joined letters, with the niggahīta's notations applied across the join too: the nasal
    juncture (`evaṃ me` = `evamme`) and the homorganic nasal for `ṃ` before a consonant
    (`evaṃ bhante` = `evambhante`, `taṃ te` = `tante`, `tesaṃ hi` = `tesañhi`), which the
    collation undoes as notation (`collate.canonical_sandhi`)."""
    s = re.sub(r'ṃ([nm])', r'\1\1', ''.join(ws))
    return _NASAL_BEFORE_CONSONANT.sub('ṃ', s)


def sites(base: list, wit: list) -> list:
    """Non-equal blocks `(i1, i2)` in base coordinates, minus declared identities and edge
    insertions."""
    cb, cw = [canon(x) for x in base], [canon(x) for x in wit]
    out = []
    sm = difflib.SequenceMatcher(None, cb, cw, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        if tag == 'insert' and (i1 == 0 or i1 == len(base)):
            continue
        if letters(cb[i1:i2]) == letters(cw[j1:j2]):
            continue
        out.append((i1, i2, ' '.join(wit[j1:j2])))
    return out


_PAIRS = None


def spelling_by_rule(lemma: str, reading: str, pts: bool) -> bool:
    """Would the XML set this one-word pair aside as spelling, by its written rules?
    The form rule's pairs whose reason is spelling (`collated.SPELLING_REASONS`), the doubled
    consonant and `vya`/`bya` (`tex._geminates_only`, `tex._vyabya_only`).  Not the
    attestation rule, the visual-confusion rule, nor junctions or elision: those are not
    spelling."""
    global _PAIRS
    from foureditions.apparatus import collated
    from foureditions.rendering import tex
    if _PAIRS is None:
        _PAIRS = collated._discard_pairs()
    if len(lemma.split()) != 1:
        return False
    lec = collated.a_word(reading, pts)
    if not lec:
        return False
    lemma, lec = lemma.lower(), lec.lower()
    if _PAIRS.get(f'{lemma}>{lec}') in collated.SPELLING_REASONS:
        return True
    return tex._vyabya_only(lemma, lec) or tex._geminates_only(lemma, lec)


def covered(site, spans) -> bool:
    i1, i2 = site[:2]
    for a, b in spans:
        if i1 == i2:                     # insertion after base word i1-1
            if b == i1 or a == i1:
                return True
        elif a < i2 and b > i1:
            return True
    return False


_FRAMES = {}


def _read_frame(folder: str) -> tuple:
    """`({uid: base words}, {uid: editions collated})` of every collated unit in the cache."""
    if folder not in _FRAMES:
        sizes, editions = {}, {}
        for f in glob.glob(os.path.join(folder, '*.pkl')):
            try:
                _, acta = pickle.load(open(f, 'rb'))
            except Exception:
                continue
            sizes[acta['unidad']] = len(acta.get('lema_base') or [])
            editions[acta['unidad']] = frozenset(acta.get('cotejados') or ())
        _FRAMES[folder] = (sizes, editions)
    return _FRAMES[folder]


def frame(folder: str) -> dict:
    """`{uid: base words}` of every collated unit in the cache."""
    return dict(_read_frame(folder)[0])


def witness_frame(folder: str, witness: str) -> dict:
    """`{uid: base words}` of the units that collate `witness`.

    **Each edition is measured on units it is collated in** (Jorge, 2026-12-06: «quita del
    cálculo de cobertura a los volúmenes que no se pueden cotejar»). Drawn from `frame`, the
    huge Paṭṭhāna units took 7 of the 60 places and gave Eᵉ 50 units: the edition is not
    collated there (no PTS print), so its figure rested on fewer units. Drawn from this frame,
    each edition gets its own 60."""
    sizes, editions = _read_frame(folder)
    return {u: n for u, n in sizes.items() if witness in editions[u]}


def witness_seed(seed: str, witness: str) -> str:
    """The seed of an edition's own sample."""
    return f'{seed}|{witness}'


def pps(sizes: dict, n: int, seed: str) -> list:
    """Systematic PPS over units sorted by a seeded hash; repeats possible for huge units."""
    ids = sorted(sizes, key=lambda u: hashlib.sha256(f'{seed}|{u}'.encode()).hexdigest())
    total = sum(sizes[u] for u in ids)
    step = total / n
    start = int(hashlib.sha256(seed.encode()).hexdigest(), 16) % 10**9 / 10**9 * step
    marks = [start + k * step for k in range(n)]
    out, acc, m = [], 0, 0
    for u in ids:
        acc += sizes[u]
        while m < n and marks[m] < acc:
            out.append(u)
            m += 1
    return out


def measure(uid: str, folder: str, notes: dict) -> dict:
    from foureditions.alignment import collate as co
    path = os.path.join(folder, re.sub(r'\W', '_', uid) + '.pkl')
    _, acta = pickle.load(open(path, 'rb'))
    base = acta['lema_base']
    U = co._units()
    txt = co.texts(U, co.locate(U, uid), {}, sheets={})
    claims = {}
    for k, e in notes.items():
        if k.rsplit('|', 1)[0] != uid:
            continue
        n = acta['notas'][e['k']]
        lem = (n.get('lema') or '').split()
        p = n['posicion']
        for w in e['lecturas']:
            claims.setdefault(w, []).append((p - max(len(lem), 1), p))
    res = {'unit': uid, 'words': len(base), 'witness': {}}
    found = {}
    for w in acta.get('cotejados') or []:
        t = txt.get(KEY.get(w))
        if not t:
            continue
        wit = co._for_collation(str(t)).split()
        found[w] = sites(base, wit)
    # a spelling site stays in S when every collated edition (Cᵉ Eᵉ Kᵉ Sᵉ: not Mᵉ, as
    # `collated.THE_OTHERS`) reads the same there, as `SPELLING_IF_ALL` keeps it
    readings = {}
    for w, ss in found.items():
        if w in ('Se', 'Ee', 'Ce', 'Ke'):
            for i1, i2, r in ss:
                readings.setdefault((i1, i2), {})[w] = r.lower()
    editions = [w for w in found if w in ('Se', 'Ee', 'Ce', 'Ke')]
    for w, ss in found.items():
        cl = claims.get(w, [])
        cov = [covered(x, cl) for x in ss]
        spell_out = 0
        for x, c in zip(ss, cov):
            i1, i2, r = x
            if c or i2 - i1 != 1:
                continue
            same = readings.get((i1, i2), {})
            if len(same) == len(editions) and len(set(same.values())) == 1:
                continue
            if spelling_by_rule(base[i1], r, w == 'Ee'):
                spell_out += 1
        res['witness'][w] = {'S': len(ss), 'T': sum(cov), 'claims': len(cl),
                             'spelling_out': spell_out}
    return res


def bootstrap(rows, p_min, reps=5000, seed=SEED, minus_spelling=False):
    rnd = random.Random(seed)

    def ratio(rs):
        S = sum((v['S'] - (v.get('spelling_out', 0) if minus_spelling else 0)) / r['words']
                for r in rs for v in r['witness'].values())
        T = sum(v['T'] / r['words'] for r in rs for v in r['witness'].values())
        return T / S if S else 0.0
    point = ratio(rows)
    bs = sorted(ratio([rnd.choice(rows) for _ in rows]) for _ in range(reps))
    return {'raw': point, 'raw_low95': bs[int(0.05 * reps)],
            'bound': point * p_min, 'bound_low95': bs[int(0.05 * reps)] * p_min}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=60)
    ap.add_argument('--seed', default=SEED)
    ap.add_argument('--cache', default=None)
    a = ap.parse_args()
    folder, sidecar = published()
    folder = a.cache or folder
    print(f'caché: {folder}\nnotas: {sidecar}', file=sys.stderr, flush=True)
    sizes = frame(folder)
    sample = pps(sizes, a.n, a.seed)
    notes = json.load(open(sidecar))
    rows, done = [], {}
    for u in sample:
        print(u, file=sys.stderr, flush=True)
        if u not in done:
            done[u] = measure(u, folder, notes)
        rows.append(done[u])
    # each unit's ratio is weighted by 1/words in `bootstrap`: with PPS that gives the
    # word-weighted mean of per-word site and coverage densities.
    res = {'cache': folder, 'n': a.n, 'seed': a.seed, 'p_min': P_MIN,
           'frame_units': len(sizes), 'frame_words': sum(sizes.values()),
           'all': bootstrap(rows, P_MIN),
           'all_minus_spelling': bootstrap(rows, P_MIN, minus_spelling=True),
           'by_witness': {}, 'by_witness_minus_spelling': {}, 'rows': rows}
    # each edition on its own PPS sample of the units that collate it (`witness_frame`)
    res['samples'] = {}
    for w in KEY:
        frame_w = witness_frame(folder, w)
        if not frame_w:
            continue
        sample_w = pps(frame_w, a.n, witness_seed(a.seed, w))
        res['samples'][w] = {'frame_units': len(frame_w), 'frame_words': sum(frame_w.values()),
                             'units': sample_w}
        for u in sample_w:
            if u not in done:
                print(u, file=sys.stderr, flush=True)
                done[u] = measure(u, folder, notes)
        sub = [{'words': done[u]['words'], 'witness': {w: done[u]['witness'][w]}}
               for u in sample_w if w in done[u]['witness']]
        if sub:
            res['by_witness'][w] = bootstrap(sub, P_MIN) | {'units': len(sub)}
            res['by_witness_minus_spelling'][w] = bootstrap(sub, P_MIN, minus_spelling=True)
    out = os.path.join(OUT_DIR, 'coverage_bound.json')
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ('frame_units', 'frame_words', 'all', 'by_witness',
                                          'all_minus_spelling', 'by_witness_minus_spelling')},
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
