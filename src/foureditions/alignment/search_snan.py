#!/usr/bin/env python3
"""busca_snan — review of the quarantined rows of the Saṃyutta and the Aṅguttara, one by one.

    python3 busca_snan.py              # writes revision-snan/busqueda.json and revision-693.tsv
    python3 busca_snan.py --verdad N   # the search against fabricated truth (N verified rows)
    python3 busca_snan.py --verdad-ajeno N   # the detection of a foreign span, likewise
    python3 busca_snan.py --verdad-extremo N   # the edge cut mid-sentence, likewise
    python3 busca_snan.py --verdad-distintivo N   # that of a twin's span, by distinctive vocabulary
    python3 busca_snan.py --verdad-vagga   # the split by vagga, with a vagga's spans shifted
    python3 busca_snan.py --verdad-frontera N   # the line shared by two consecutive rows, likewise
    python3 busca_snan.py --verdad-borde N      # the border shifted one line without overlap, likewise
    python3 busca_snan.py --verdad-parrafo N    # the numbered paragraph split by the border, likewise
    python3 busca_snan.py --verdad-encaje N [S] # the span shifted mid-paragraph, likewise (seed S)

2026-10-31, autonomous task (Jorge: "review the 693 rows"). For each SN and AN row in
quarantine with a VRI passage to measure, its text is searched in the Thai **within the region
its verified neighbours leave** (the previous and next rows of the table that are not in
quarantine, in the same Thai file): of all windows of 1 to 40 Thai paragraphs
(separated by an empty line) of that region, the one with the highest vocabulary Dice with the passage
(`capa_snan._vocabulary`, words of more than 3 letters). It is accepted only if

- it covers at least half the passage's vocabulary;
- the best window that does **not** overlap it stays at least `MARGIN` (0.3) below
  (uniqueness: in formulaic text the second copy of the formula is rejected);
- it does not overlap another row's proposal in the same region, a region's rows go in the order
  of the table, and the window matches its row better than any other row of the region.

**Measured against fabricated truth** (`--verdad`): verified SN/AN rows have their span erased and
are searched for. 600 rows: 461 equal, 17 with surplus, 59 with a piece missing, 11 inside but short,
49 rejected, **2 on other text** — and in both the error is the table's, not the search's:
AN 10.188 is in the AN 10's shifted zone (the table gives it the *Sacchikātabba*, 0.68; the search
gives the *Vipāka*, its text, 0.89) and AN 4.221 carries a two-line span in the table.

The quarantine's bar is not touched: the layer gives a span and `_verificada` decides. **It is only applied
where the table has no span** (`busqueda.json`, step 6v of `build_foureditions.py`). Where the table
carries a span that does not match, the proposal is written in `revision-693.tsv`; since 2026-10-31
(Jorge: "fix… the shifted spans") it is applied through `tramos.json` (step 6w), with the
short spans, those with surplus or out of order of verified rows (see `spans`).

Afterwards (2026-10-31, "fix the things left unaddressed… critical philological judgement"), `spans` goes on,
in this order, with five cases that read what the Thai prints; none changes a row of
`busqueda.json`, and all require the new span to pass the bar:

- `_ordinals` ("by ordinal"): in the SN the Thai closes each sutta with its number in the vagga
  («…sikkhitabbanti. tatiyaṃ.»; not the uddāna nor an ordinal mid-sentence). The rows whose span passes
  and ends in a closing vote the offset vagga by vagga; with it, each row takes from closing to closing.
  Fixes the SN 17 zone and the SN 35's.
- `_distinctive` ("by distinctive vocabulary"): a row that passes the bar without any of the
  words that tell it from its twins (±3 rows) goes to the only window within ±400 lines that
  carries all the possible ones and none of the neighbours'.
- `_borders` ("border"): the line two consecutive rows share goes with the opening formula
  (`evamme sutaṃ`, `sāvatthī…`) to the next, with an ordinal closing to the previous.
- `_numbers` ("by number"): in the AN the paragraph starting with the sutta's number («83 seyyathāpi»)
  opens the row; that of its number + 1 closes it.
- `_ends` ("extreme", "extreme (yields to the neighbour)"): if the first or last six words of the
  VRI are not at the span's edge, it is extended line by line (up to 40, not crossing another
  sutta's closing nor its opening) until they are found; the neighbour yields those lines if it keeps text of its own and
  still passes.

And, in the same task, seven more cases (each with its fabricated truth, in its docstring):

- `_by_vagga` ("by vagga"): in the Sagāthāvagga the title "ordinal + Xsuttaṃ" heads the next
  sutta; the suttas of a vagga go by the title and by the Thai's count.
- in `_distinctive`, "(yields)": the neighbour that passes the bar with this one's paragraph at one edge
  lets go of it, and the window is searched between the spans of the previous and next rows (both editions
  carry the suttas in the same order).
- `_edges` ("edge"): the border shifted without overlap goes to the paragraph edge; the split paragraph belongs to
  the row whose VRI end or start it carries (not to "the next": measured, that fails 365 of 600).
- `_split_paragraph` ("split paragraph"): the numbered line two rows overlap belongs to the second if
  its vocabulary is more in that one's VRI.
- `_fit` ("fit"): the span that neither starts nor ends at a paragraph edge goes to the whole
  paragraphs most like its VRI letter by letter (zone SN 48.59–64).

Fabricated truth: `--verdad-distintivo` (a twin's span 1–3 rows away) 501 that pass the bar:
236 come back, 263 are not detected, 0 to other text; `--verdad-extremo` (1–6 lines removed from an edge)
478: 242 exact, 43 short, 193 do not come back, 0 overshoot.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import csv
import datetime
import functools
import json
import os
import random
import re
import sys

from foureditions.sources import se as se
import unicodedata
from foureditions.sources import vri as vri
from foureditions.review import snan_layer as C

ROOT = workspace_root()
LAYER = project_path('revision-snan', 'busqueda.json')
REVISION = project_path('revision-snan', 'revision-693.tsv')
SPANS = project_path('revision-snan', 'tramos.json')
BOOKS = ('SN', 'AN')
MARGIN = 0.3
LENGTH = 40


@functools.lru_cache(maxsize=None)
def _lines(f):
    return [se.at(f'{f}:{k}-{k}') for k in range(1, len(se._raw(f)) + 1)]


@functools.lru_cache(maxsize=None)
def _blocks(f, a, b):
    L = _lines(f)
    out, cur = [], []
    for n in range(a, b + 1):
        if 0 < n <= len(L) and L[n - 1].strip():
            cur.append(n)
        elif cur:
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return [(c[0], c[-1], frozenset(C._vocabulary(' '.join(L[k - 1] for k in c)))) for c in out]


def _dice_coefficient(A, B):
    return 2 * len(A & B) / (len(A) + len(B)) if A and B else 0.0


def choose(V, f, a, b, margin=MARGIN):
    """((ini, fin, dice, cubre, segunda), 'ok') or (None, reason)."""
    blq = _blocks(f, a, b)
    candidate = []
    for s in range(len(blq)):
        U = set()
        for e in range(s, min(len(blq), s + LENGTH)):
            U |= blq[e][2]
            candidate.append((_dice_coefficient(V, U), len(V & U) / len(V), blq[s][0], blq[e][1]))
    if not candidate:
        return None, 'sin texto en la región'
    candidate.sort(reverse=True)
    d, c, x, y = candidate[0]
    if c < 0.5:
        return None, f'la mejor ventana cubre {c:.2f}'
    segment = next((z for z in candidate[1:] if z[3] < x or z[2] > y), None)
    if segment and segment[0] > d - margin:
        return None, f'ambigua: {d:.2f} contra {segment[0]:.2f}'
    return (x, y, round(d, 2), round(c, 2), round(segment[0], 2) if segment else 0.0), 'ok'


# the marks of step 6x of `build_foureditions.py` (unverified span → quarantine): applied
# after this layer, and the layer is computed without them
_DOUBTFUL = ('se:frontera-dudosa', 'se:zona-corrida', 'se:solape')


def _table():
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    # the layer after these (6y, `capa_sn45`: the Gaṅgāpeyyāla and the vaggas after it) is
    # undone first, to search over the table these layers saw
    from foureditions.review import sn45_layer
    rows = sn45_layer._undone(rows)
    # the quarantine goes back to that of the bar (`capa_snan._shared_fraction`, the same as `_verificada`:
    # checked on the 295 rows marked on 2026-10-31)
    for r in rows:
        fl = r['flags'].split('; ')
        if any(f in _DOUBTFUL for f in fl):
            passes = bool(r['se_loc']) and C._shared_fraction(C._vri_text(r) or '', se.at(r['se_loc'])) >= C.BAR
            fl = [f for f in fl if f not in _DOUBTFUL and f != 'quarantine'] + ([] if passes else ['quarantine'])
            r['flags'] = '; '.join(fl)
    # what this same layer put counts again as "without span and in quarantine": otherwise, on
    # regenerating it after applying it, its rows would disappear from it
    if os.path.exists(LAYER):
        previa = json.load(open(LAYER, encoding='utf-8'))['filas']
        for r in rows:
            if r['id'] in previa and r['se_loc'] == previa[r['id']]['se_loc']:
                r['se_loc'] = ''
                r['flags'] = '; '.join([*r['flags'].split('; '), 'quarantine'])
    if os.path.exists(SPANS):
        previa = json.load(open(SPANS, encoding='utf-8'))['filas']
        # undoing the layer requires the table to carry it applied: if not (this was run twice without
        # `build_foureditions.py` in between), a row with an earlier layer's span would be taken
        # for the master table's and its `se_antes` would come out wrong
        ids = {r['id']: r['se_loc'] for r in rows}
        sin = [k for k, d in previa.items() if k in ids and ids[k] != d['se_loc']]
        if sin:
            raise SystemExit(f'{SPANS} no está aplicada en la tabla ({len(sin)} filas, p. ej. '
                             f'{sin[0]}): corre antes build_foureditions.py (si ya se corrió, la tabla '
                             'maestra cambió bajo la capa: vacía revision-snan/tramos.json, reconstruye '
                             'y vuelve a correr esto)')
        for r in rows:
            d = previa.get(r['id'])
            if d and r['se_loc'] == d['se_loc']:
                r['se_loc'] = d['se_antes']
                fl = [x for x in r['flags'].split('; ') if x and x != 'quarantine']
                r['flags'] = '; '.join(fl + (['quarantine'] if d['en_cuarentena_antes'] else []))
    return rows


def _in_quarantine(r):
    return 'quarantine' in r['flags'].split('; ')


def review():
    rows = _table()
    ok = {i for i, r in enumerate(rows) if r['book'] in BOOKS and not _in_quarantine(r) and C._location(r)}
    out, regions = [], collections.defaultdict(list)
    for i, r in enumerate(rows):
        if r['book'] not in BOOKS or not _in_quarantine(r):
            continue
        d = {'id': r['id'], 'se_loc': r['se_loc']}
        t = C._vri_text(r)
        if not r['cst_ref'].partition(':')[2]:
            out.append({**d, 'causa': 'la fila no trae párrafo de la VRI'}); continue
        if t is None:
            out.append({**d, 'causa': 'el párrafo de la VRI no se resuelve sin rango plegado'}); continue
        V = frozenset(C._vocabulary(t))
        if len(V) < 5:
            out.append({**d, 'causa': 'el pasaje de la VRI es demasiado corto para medir'}); continue
        if r['se_loc']:
            d['comparte_ahora'] = C._shared_fraction(t, se.at(r['se_loc']))
        jp = next((j for j in range(i - 1, -1, -1) if j in ok), None)
        jn = next((j for j in range(i + 1, len(rows)) if j in ok), None)
        if (jp is None or jn is None or C._location(rows[jp])[0] != C._location(rows[jn])[0]
                or rows[jp]['book'] != r['book'] or rows[jn]['book'] != r['book']):
            out.append({**d, 'causa': 'sus vecinas verificadas no están en un mismo fichero tailandés'}); continue
        f = C._location(rows[jp])[0]
        a, b = C._location(rows[jp])[2] + 1, C._location(rows[jn])[1] - 1
        d['vecinas'] = [rows[jp]['id'], rows[jn]['id']]
        if b < a:
            out.append({**d, 'causa': 'no quedan líneas tailandesas entre sus vecinas verificadas'}); continue
        d['region'] = f'{f}:{a}-{b}'
        result, reason = choose(V, f, a, b)
        if result is None:
            cause = ('el texto no está en la región (' + reason + ')' if reason.startswith('la mejor')
                     else 'dos sitios de la región casan casi igual (' + reason + ')'
                     if reason.startswith('ambigua') else reason)
            out.append({**d, 'causa': cause}); continue
        x, y, dc, cu, sg = result
        e = {**d, 'propuesta': f'{f}:{x}-{y}', 'dice': dc, 'segunda': sg,
             'comparte': C._shared_fraction(t, se.at(f'{f}:{x}-{y}')), '_V': V, '_xy': (x, y)}
        out.append(e)
        regions[d['region']].append(e)
    for es in regions.values():
        for e in es:
            for o in es:
                if o is not e and not (e['_xy'][1] < o['_xy'][0] or o['_xy'][1] < e['_xy'][0]):
                    e.setdefault('conflicto', f"se solapa con la propuesta de {o['id']}")
        if [e['id'] for e in sorted(es, key=lambda e: e['_xy'])] != [e['id'] for e in es]:
            for e in es:
                e.setdefault('conflicto', 'las propuestas de la región no van en el orden de la tabla')
        for e in es:
            W = frozenset(C._vocabulary(se.at(e['propuesta'])))
            best = max(es, key=lambda o: _dice_coefficient(o['_V'], W))
            if best is not e:
                e.setdefault('conflicto', f"la ventana casa mejor con {best['id']}")
    for e in out:
        e.pop('_V', None); e.pop('_xy', None)
        if 'propuesta' in e:
            if e.get('conflicto'):
                e['causa'] = 'propuesta descartada: ' + e['conflicto']
            elif e['comparte'] < C.BAR:
                e['causa'] = 'propuesta descartada: no llega a la barra (comparte < 0,5)'
            elif e['se_loc']:
                e['causa'] = 'la tabla trae un tramo que no casa; el texto está en la propuesta (no aplicada)'
            else:
                e['causa'] = 'sin tramo en la tabla; se aplica la propuesta'
    return out


def layer(rev):
    rows = {e['id']: {'se_loc': e['propuesta'], 'comparte': e['comparte'], 'dice': e['dice'],
                       'segunda': e['segunda'], 'vecinas': e['vecinas']}
             for e in rev if e['causa'] == 'sin tramo en la tabla; se aplica la propuesta'}
    return {'fecha': datetime.date.today().isoformat(),
            'regla': f'la mejor ventana de 1–{LENGTH} párrafos tailandeses entre las vecinas verificadas; '
                     f'cubre ≥ 0,5, la mejor ventana ajena queda ≥ {MARGIN} por debajo, sin solaparse '
                     'con otra fila de la región; solo donde la tabla no trae tramo',
            'filas': rows}


def _lines_with_text(f, a, b):
    L = _lines(f)
    return {m for m in range(a, b + 1) if 0 < m <= len(L) and L[m - 1].strip()}


def spans(rev=None):
    """The spans the table carries and the search corrects (2026-10-31, Jorge: "fix… the short
    windows and the shifted spans"). Four cases, each with its condition:

    - **shifted** (quarantined row): the proposal of `review()` whose table span does not
      match — the search, unique, shares ≥ 0.5;
    - **short** (verified row): the search carries all the table's lines and more, and shares
      **more** than the table's span (what is added is the passage's vocabulary: the end, the ordinal,
      the vagga colophon), and what is added matches it better than any row of the table that
      lies between the neighbours;
    - **with surplus** (verified): the table's span overlaps a verified neighbour's; only those
      lines are removed, if it shares the same (±0.01) without them;
    - **out of order** (verified): the table's span does not fall between its neighbours, and the search
      —between them— shares more.
    """
    rev = rev if rev is not None else review()
    rows = _table()
    idx = {r['id']: i for i, r in enumerate(rows)}
    out = {}
    for e in rev:
        if e['causa'].startswith('la tabla trae un tramo que no casa'):
            out[e['id']] = {'se_antes': e['se_loc'], 'se_loc': e['propuesta'], 'caso': 'desplazado',
                            'comparte_antes': e['comparte_ahora'], 'comparte': e['comparte'],
                            'en_cuarentena_antes': True}
    ok = [i for i, r in enumerate(rows) if r['book'] in BOOKS and not _in_quarantine(r) and C._location(r)]
    for k in range(1, len(ok) - 1):
        p, i, q = ok[k - 1], ok[k], ok[k + 1]
        (fp, ap, bp), (f, a, b), (fq, aq, bq) = C._location(rows[p]), C._location(rows[i]), C._location(rows[q])
        if not fp == f == fq or not bp < aq or aq - 1 < bp + 1:
            continue
        t = C._vri_text(rows[i])
        V = frozenset(C._vocabulary(t or ''))
        if len(V) < 5:
            continue
        before = C._shared_fraction(t, se.at(rows[i]['se_loc']))
        if (a <= bp or b >= aq) and ap <= a <= aq:
            # with surplus: ONLY the lines that belong to a verified neighbour are removed
            x, y = max(a, bp + 1), min(b, aq - 1)
            if x > y:
                continue
            nueva, caso = C._shared_fraction(t, se.at(f'{f}:{x}-{y}')), 'con sobra'
            if nueva < before - 0.01:
                continue
            # and only if what is removed matches the neighbour better than this row: two rows that
            # share a line both removed it, and it was left with no owner (SN 56.11 and 56.12,
            # 14021 = the end of 56.11; 2026-10-31)
            suya = False
            for j, m, n in ((p, a, bp), (q, aq, b)):
                if m > n:
                    continue
                W = frozenset(C._vocabulary(' '.join(_lines(f)[k - 1] for k in range(m, n + 1))))
                Vj = frozenset(C._vocabulary(C._vri_text(rows[j]) or ''))
                suya |= bool(W) and len(W & V) >= len(W & Vj)
            if suya:
                continue
        else:
            result, _ = choose(V, f, bp + 1, aq - 1)
            if result is None or (result[0], result[1]) == (a, b):
                continue
            x, y = result[0], result[1]
            nueva = C._shared_fraction(t, se.at(f'{f}:{x}-{y}'))
            T, A = _lines_with_text(f, a, b), _lines_with_text(f, x, y)
            if T < A and nueva > before:
                # short: what is added must match this row better than any other row
                # of the table lying between the verified neighbours (quarantined, without span)
                W = frozenset(C._vocabulary(' '.join(_lines(f)[m - 1] for m in sorted(A - T))))
                other = [frozenset(C._vocabulary(C._vri_text(rows[j]) or '')) for j in range(p + 1, q) if j != i]
                if any(_dice_coefficient(o, W) >= _dice_coefficient(V, W) for o in other if len(o) >= 5):
                    continue
                caso = 'corto'
            elif (b < ap or a > aq) and nueva > before:
                caso = 'fuera de orden'
            else:
                continue
        out[rows[i]['id']] = {'se_antes': rows[i]['se_loc'], 'se_loc': f'{f}:{x}-{y}', 'caso': caso,
                               'comparte_antes': before, 'comparte': nueva, 'en_cuarentena_antes': False}
    _others(rows, out)
    # the rows busqueda.json fills (step 6v, before this one) count with their span: they are anchors
    filled = {k: d['se_loc'] for k, d in layer(rev)['filas'].items()}
    _ordinals(rows, out, filled)
    _by_vagga(rows, out, filled)
    _distinctive(rows, out, filled)
    _borders(rows, out, filled)
    _edges(rows, out, filled)
    _numbers(rows, out, filled)
    _ends(rows, out, filled)
    _fit(rows, out, filled)
    # a span shifted a whole line: "edge" or "extreme" fix its start and the end
    # stays overlapping the neighbour's (SN 22.115/116, SN 28.4/5) — another pass
    _borders(rows, out, filled)
    _split_paragraph(rows, out, filled)
    _edges(rows, out, filled)
    # a later case can give a row back the table's span (SN 6.13): it is not a correction
    out = {k: d for k, d in out.items() if d['se_loc'] != d['se_antes']}
    return {'fecha': datetime.date.today().isoformat(),
            'regla': 'búsqueda entre las vecinas verificadas (la misma de busqueda.json); se aplica solo '
                     'mientras la tabla traiga `se_antes`',
            'filas': dict(sorted(out.items(), key=lambda kv: idx[kv[0]]))}


WIDTH = 400
WINS = 0.1


def _foreign(V, t, f, a, b):
    """Is there, within ±`WIDTH` lines of the span, a unique site, disjoint from it, that shares with the passage
    at least `WINS` more? Its span, or None."""
    n = len(_lines(f))
    result, _ = choose(V, f, max(1, a - WIDTH), min(n, b + WIDTH))
    if result is None:
        return None
    x, y = result[0], result[1]
    T, A = _lines_with_text(f, a, b), _lines_with_text(f, x, y)
    if not A or len(T & A) / len(A) >= 0.5:
        return None
    if C._shared_fraction(t, se.at(f'{f}:{x}-{y}')) < C._shared_fraction(t, se.at(f'{f}:{a}-{b}')) + WINS:
        return None
    return x, y


def _others(rows, out):
    """**foreign**: the span (the table's, or the one already corrected) is another row's text — the zone of the
    SN 17, where the table gives 17.13–20 the lines of 17.21–27 and 17.21 and 17.22 those of 17.28 and
    17.29 (they pass the bar, 0.53, by formula), or AN 10.188. A search in a wide window (±400
    lines), unique, disjoint from the span and sharing ≥ `WINS` more. Measured against fabricated truth
    (`--verdad-ajeno`). If the new span overlaps another row's that shares it with ≥ 0.5, that other one
    is trimmed only if without those lines it shares the same (±0.01, the 17.13–20 above); if not, it is not
    applied. Rows are walked in the order of the table."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else r['se_loc']) for r in rows}
    props = {}
    for r in rows:
        if r['book'] not in BOOKS or not current[r['id']]:
            continue
        m = C._LOCATION.match(current[r['id']])
        if not m:
            continue
        f, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        t = C._vri_text(r)
        V = frozenset(C._vocabulary(t or ''))
        if len(V) < 5:
            continue
        d = _foreign(V, t, f, a, b)
        if d:
            props[r['id']] = (f, d[0], d[1], t, C._shared_fraction(t, se.at(current[r['id']])))
    por_id = {r['id']: r for r in rows}

    def shared_fraction(row_id, location):
        return C._shared_fraction(C._vri_text(por_id[row_id]), se.at(location))

    for i in [r['id'] for r in rows if r['id'] in props]:          # in the order of the table
        f, x, y, t, before = props[i]
        if any(j != i and d[0] == f and d[1] <= y and x <= d[2] for j, d in props.items()):
            continue                                   # overlaps another row's proposal
        trims, blocked = {}, False
        for r2 in rows:
            m = C._LOCATION.match(current[r2['id']] or '')
            if r2['id'] == i or r2['book'] not in BOOKS or not m or m.group(1) != f:
                continue
            a2, b2 = int(m.group(2)), int(m.group(3))
            if not (a2 <= y and x <= b2):
                continue
            ya = shared_fraction(r2['id'], current[r2['id']])
            if ya < C.BAR:
                continue                               # its span is not its own either: it is not defended
            # the overlapped one is trimmed if without those lines it shares the same (±0.01)
            for c2 in ((a2, x - 1), (y + 1, b2)):
                if c2[0] <= c2[1] and not (c2[0] <= y and x <= c2[1]) \
                        and shared_fraction(r2['id'], f'{f}:{c2[0]}-{c2[1]}') >= ya - 0.01:
                    trims[r2['id']] = (f'{f}:{c2[0]}-{c2[1]}', ya)
                    break
            else:
                blocked = True
                break
        if blocked:
            continue
        for row_id, (location, ya) in trims.items():
            r2 = por_id[row_id]
            out[row_id] = {'se_antes': out[row_id]['se_antes'] if row_id in out else r2['se_loc'], 'se_loc': location,
                        'caso': 'con sobra', 'comparte_antes': ya, 'comparte': shared_fraction(row_id, location),
                        'en_cuarentena_antes': out[row_id]['en_cuarentena_antes'] if row_id in out
                        else _in_quarantine(r2)}
            current[row_id] = location
        r = por_id[i]
        out[i] = {'se_antes': out[i]['se_antes'] if i in out else r['se_loc'], 'se_loc': f'{f}:{x}-{y}',
                  'caso': 'ajeno', 'comparte_antes': before,
                  'comparte': C._shared_fraction(t, se.at(f'{f}:{x}-{y}')),
                  'en_cuarentena_antes': out[i]['en_cuarentena_antes'] if i in out else _in_quarantine(r)}
        current[i] = f'{f}:{x}-{y}'


_ORDINALS = {w: i + 1 for i, w in enumerate(
    'paṭhamaṃ dutiyaṃ tatiyaṃ catutthaṃ pañcamaṃ chaṭṭhaṃ sattamaṃ aṭṭhamaṃ navamaṃ dasamaṃ ekādasamaṃ '
    'dvādasamaṃ terasamaṃ cuddasamaṃ pannarasamaṃ soḷasamaṃ sattarasamaṃ aṭṭhārasamaṃ ekūnavīsatimaṃ '
    'vīsatimaṃ'.split())}
# the ordinal closing a sutta comes after the end of a sentence («…sikkhitabbanti. tatiyaṃ.»), or alone
_CLOSING = re.compile(r'(?:^|[.?!’”]\s+)(' + '|'.join(_ORDINALS) + r')\.?$')
_VAGGA = re.compile(r'vaggo(?:\s+\S+)?\.?$')
_END = re.compile(r'saṃyuttaṃ(?:\s+\S+)?\s+(?:samattaṃ|niṭṭhitaṃ)\.?$')
_ID_SN = re.compile(r'SN (\d+)\.(\d+)(?:-(\d+))?$')
# in the Sagāthāvagga the sutta is **headed** by its ordinal with its title, on a line after the last
# verse of the previous one («dasamaṃ araññasuttaṃ» opens SN 1.10, the Araññasutta)
_SUTTA_TITLE = re.compile(r'^(?:' + '|'.join(_ORDINALS) + r')\s+\S+sutt(?:aṃ|āni)\.?$')


@functools.lru_cache(maxsize=None)
def _vaggas(f):
    """The vaggas of the Thai file of the Saṃyutta: per vagga, {ordinal: [(first, last line)]}
    of the suttas it closes with its ordinal. A vagga goes from a line `…vaggo …` (closing or title) to
    the next, or to the end of the saṃyutta; what follows an `uddānaṃ` up to the vagga mark does not
    close anything (the uddāna also ends in an ordinal: «…dasahi aṅgehi ca sattamaṃ.»)."""
    vs, cur, prev, uddana = [], {}, 0, False
    for k, t in enumerate(_lines(f), 1):
        t = t.replace('ṁ', 'ṃ').strip()
        if not t or t.startswith('footnote'):
            continue
        if _END.search(t) or (_VAGGA.search(t) and len(t.split()) <= 4):
            if cur:
                vs.append(cur)
            cur, prev, uddana = {}, k, False
            continue
        if t.endswith('uddānaṃ'):
            uddana = True
            continue
        m = _CLOSING.search(t)
        if m and not uddana and len(t.split()) > 1:
            cur.setdefault(_ORDINALS[m.group(1)], []).append((prev + 1, k))
            prev = k
    if cur:
        vs.append(cur)
    return vs


def _ordinals(rows, out, filled={}):
    """**by ordinal** (2026-10-31, Jorge: "fix… the SN 17 zone"): the Thai of the Saṃyutta
    closes each sutta with its number within the vagga («…sikkhitabbanti. tatiyaṃ.»), the edition's
    own criterion. In each vagga, the rows whose current span passes the bar and ends in a closing
    with an ordinal give the offset (sutta number − ordinal); if two or more give it and they are more than
    all those giving another, sutta n is the one closed by ordinal n − offset, from the previous
    mark (closing or vagga). A row of several suttas (`SN 17.13-20`) takes the closing of its last
    number if the previous closing is that of its first − 1 (the Thai contracts them alike). The new
    span must pass the bar; it replaces the table's if this does not pass; if it is the same sutta
    with another edge, if it trims it without loss (±0.01: the uddāna and vagga mark before) or
    shares more (> 0.01); if it is another site, if it shares more; or, in any case, if the table's **carries the last line of another row's final span** (its closing: it is text
    of another sutta). If a row
    receives two proposals, it is not touched."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    por_id = {r['id']: r for r in rows}

    def num(r):
        m = _ID_SN.match(r['id'])
        return (int(m.group(1)), int(m.group(2)), int(m.group(3) or m.group(2))) if m else None

    def location(row_id):
        m = C._LOCATION.match(current[row_id] or '')
        return (m.group(1), int(m.group(2)), int(m.group(3))) if m else None

    @functools.lru_cache(maxsize=None)
    def shared_fraction(row_id, l):
        return C._shared_fraction(C._vri_text(por_id[row_id]) or '', se.at(l)) if l else None

    sn = [r for r in rows if num(r)]
    props = collections.defaultdict(list)
    for f in sorted({location(r['id'])[0] for r in sn if location(r['id'])}):
        V = _vaggas(f)
        closing = {b: (vi, k) for vi, d in enumerate(V) for k, ss in d.items() for _, b in ss}
        votes = collections.defaultdict(collections.Counter)
        for r in sn:
            L = location(r['id'])
            if not L or L[0] != f or (shared_fraction(r['id'], current[r['id']]) or 0) < C.BAR:
                continue
            T = _lines_with_text(f, L[1], L[2])
            u = max(T) if T else None
            if u in closing:
                vi, k = closing[u]
                votes[vi][(num(r)[0], num(r)[2] - k)] += 1
        for vi, c in votes.items():
            (s, o), n = c.most_common(1)[0]
            if n < 2 or n <= sum(c.values()) - n:
                continue
            d = V[vi]
            for r in sn:
                x = num(r)
                k = x[2] - o
                if x[0] != s or k not in d or len(d[k]) != 1:
                    continue
                if max([j for j in d if j < k], default=0) != x[1] - 1 - o:
                    continue
                a, b = d[k][0]
                props[r['id']].append(f'{f}:{a}-{b}')
    nuevas = {}
    for row_id, ps in props.items():
        if len(ps) != 1 or ps[0] == current[row_id] or row_id in filled:
            continue
        L, (f, a, b) = location(row_id), C._LOCATION.match(ps[0]).groups()
        if L and L[0] == f and _lines_with_text(f, L[1], L[2]) == _lines_with_text(f, int(a), int(b)):
            continue
        if (shared_fraction(row_id, ps[0]) or 0) >= C.BAR:
            nuevas[row_id] = ps[0]
    accept, change = {}, True
    while change:
        change = False
        for row_id, l in nuevas.items():
            if row_id in accept:
                continue
            before, nueva = shared_fraction(row_id, current[row_id]), shared_fraction(row_id, l)
            if before is None or before < C.BAR:
                ok = True
            else:
                # the same sutta with another edge: only if it trims (without loss) or shares more; one that
                # adds without gaining carries the title of the saṃyutta or the vagga
                L, m = location(row_id), C._LOCATION.match(l)
                T, A = _lines_with_text(*L), _lines_with_text(m.group(1), int(m.group(2)), int(m.group(3)))
                if L[0] == m.group(1) and len(T & A) >= len(T) / 2:
                    ok = (A < T and nueva >= before - 0.01) or nueva > before + 0.01
                else:
                    ok = nueva > before
            if not ok:
                # the table's span carries another row's closing: it is another sutta's text
                L = location(row_id)
                T = _lines_with_text(*L)
                for r2 in sn:
                    m = C._LOCATION.match(accept.get(r2['id'], current[r2['id']]) or '')
                    if r2['id'] == row_id or not m or m.group(1) != L[0]:
                        continue
                    T2 = _lines_with_text(m.group(1), int(m.group(2)), int(m.group(3)))
                    if T2 and max(T2) in T and max(T2) != max(T):
                        ok = True
                        break
            if ok:
                accept[row_id], change = l, True
    for row_id, l in accept.items():
        r = por_id[row_id]
        out[row_id] = {'se_antes': out[row_id]['se_antes'] if row_id in out else r['se_loc'], 'se_loc': l,
                    'caso': 'por ordinal', 'comparte_antes': shared_fraction(row_id, current[row_id]),
                    'comparte': shared_fraction(row_id, l),
                    'en_cuarentena_antes': out[row_id]['en_cuarentena_antes'] if row_id in out
                    else _in_quarantine(r)}


# the vocabulary that separates a row from its twins: without ordinals or titles, the vowel
# length and the final nasal folded (the Thai writes `sārīputto`, `mahākoṭṭhitaṃ`, `-n`/`-ṃ`)
_FOLD = str.maketrans('āīū', 'aiu')
_TITLE = re.compile(r'sutt(?:aṃ|āni)$|vaggo$|vaggassa$')


def _fold(w):
    return re.sub(r'[ṃmnṅñ]$', 'ṃ', w.translate(_FOLD))


def _folded_vocabulary(t):
    return frozenset(_fold(w) for w in C._vocabulary(t) if w not in _ORDINALS and not _TITLE.search(w))


def _en(D, U):
    """How many of the words D are in U, whole or as a member of a compound (the Thai
    writes joined `cakkhusamphassajāvedanā` what the VRI separates): start or end of a
    word of U, if they have 6 letters or more."""
    t = ' ' + ' '.join(U) + ' '
    return sum(1 for w in D if f' {w} ' in t or (len(w) >= 6 and (f' {w}' in t or f'{w} ' in t)))


@functools.lru_cache(maxsize=None)
def _vri_shared_fraction(cst_ref, pagina, l):
    return C._shared_fraction(C._vri_text({'cst_ref': cst_ref, 'page_myanmar': pagina}) or '', se.at(l))


# --- by vagga ---------------------------------------------------------------------------------------
_ORD_M = {w: i + 1 for i, w in enumerate(
    'paṭhamo dutiyo tatiyo catuttho pañcamo chaṭṭho sattamo aṭṭhamo navamo dasamo ekādasamo '
    'dvādasamo terasamo cuddasamo pannarasamo soḷasamo sattarasamo aṭṭhārasamo ekūnavīsatimo '
    'vīsatimo'.split())}
_ID_SN1 = re.compile(r'SN \d+\.(\d+)(?:-(\d+))?$')


def _vagga_name(w):
    """A vagga's name without diacritics or «vaggo»/«peyyālo»: «Sūriyapeyyālavaggo» and
    «suriyapeyyālo» both give `suriya`."""
    s = ''.join(c for c in unicodedata.normalize('NFD', w.lower()) if not unicodedata.combining(c))
    s = re.sub(r'(peyyalo|peyyala|peyyali)$', '', re.sub(r'(vaggo|vagga)$', '', re.sub(r'[^a-z]', '', s)))
    return re.sub(r'^\w+samyuttassa', '', s)


@functools.lru_cache(maxsize=None)
def _vaggas_vri(fn):
    """{(passage, Burmese page): (saṃyutta, vagga number, name)}: the vagga of each passage,
    by the VRI's titles `N. …vaggo` (the first of each saṃyutta does not carry one: it is 1)."""
    vv, cur, nom, sam = {}, 1, '', None
    for p in vri.paragraphs(fn):
        s = p.heads[-1] if p.heads else ''
        if s != sam:
            sam, cur, nom = s, 1, ''
        start = None
        for k, b in p.layout:
            m = re.match(r'^(\d+)\.\s*(\S+vaggo)', b.strip()) if k == 'title' else None
            if m:
                cur, nom = int(m.group(1)), _vagga_name(m.group(2))
            elif start is None and k not in ('title', 'centre', 'subhead'):
                start = (sam, cur, nom)
        vv[(p.number, p.pages.get('M'))] = start or (sam, cur, nom)
    return vv


@functools.lru_cache(maxsize=None)
def _thai_titles(f):
    """The Thai's titles: (line, 'S' saṃyutta / 'E' its closing / 'V' vagga, number,
    name). A vagga title is a short line, without a full stop, ending in an ordinal after
    `…vaggo`/`…peyyālo` («suriyapeyyālo chaṭṭho»); with a full stop it is its closing, which does not count."""
    out = []
    for k, t in enumerate(_lines(f), 1):
        t = t.replace('ṁ', 'ṃ').strip()
        w = t.split()
        if not w or len(w) > 4:
            continue
        if _END.search(t):
            out.append((k, 'E', 0, ''))
        elif re.search(r'saṃyuttaṃ$', t):
            out.append((k, 'S', 0, ''))
        elif w[-1] in _ORD_M and len(w) >= 2 and re.search(r'(vaggo|peyyālo|peyyāli)$', w[-2]):
            out.append((k, 'V', _ORD_M[w[-1]], _vagga_name(w[-2])))
    return out


def _thai_suttas(f, a, b):
    """The suttas of a Thai vagga, [(first, last line)]: one starts in each paragraph with an
    opening formula (`sāvatthīnidānaṃ`, `evamme sutaṃ`…) and in the one following a paragraph that
    ends in `…pe…` (the contracted sutta of the peyyāla: «yadidaṃ chandasampadā …pe…»), except the
    «kathañca…» that expands it. The uddāna and what follows it are not suttas."""
    L, us, previous_pe = _lines(f), [], False
    for x, y, _ in _blocks(f, a, b):
        t = ' '.join(L[k - 1] for k in range(x, y + 1)).replace('ṁ', 'ṃ').strip()
        if t.startswith(('tassuddānaṃ', 'uddānaṃ')):
            break
        if t.startswith('footnote'):
            continue
        if not us or _OPENING.match(t) or (previous_pe and not t.startswith('kathañca')):
            us.append([x, y])
        else:
            us[-1][1] = y
        previous_pe = t.endswith('…pe…')
    return us


def _pair_vaggas(V, T):
    """The VRI's vaggas with the Thai ones, in order: those with the same name (or one contained in the
    other, of 4 letters or more, which counts half), and between two pairs, the gaps of the same length one
    by one (`dutiyaekadhamma` / `nāhantaekadhamma`, between `ekadhamma` and `gaṅgā`)."""
    def casa(a, b):
        # the same name weighs more than one contained in the other (`ganga` in `dutiyaganga`)
        return 2 if a == b else (1 if min(len(a), len(b)) >= 4 and (a in b or b in a) else 0)
    if len(V) == len(T):
        return [(i, i) for i in range(len(V))]
    n, m = len(V), len(T)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            c = casa(V[i], T[j])
            D[i][j] = max(D[i + 1][j], D[i][j + 1], D[i + 1][j + 1] + c if c else -1)
    anclas, i, j = [], 0, 0
    while i < n and j < m:
        c = casa(V[i], T[j])
        if c and D[i][j] == D[i + 1][j + 1] + c:
            anclas.append((i, j)); i += 1; j += 1
        elif D[i + 1][j] >= D[i][j + 1]:
            i += 1
        else:
            j += 1
    out, pi, pj = [], -1, -1
    for i, j in anclas + [(n, m)]:
        if i - pi == j - pj:
            out += [(pi + k, pj + k) for k in range(1, i - pi)]
        if i < n:
            out.append((i, j))
        pi, pj = i, j
    return sorted(out)


def _vagga_of(r):
    fn, _, n = r['cst_ref'].partition(':')
    if not n:
        return None
    try:
        p = vri.paragraph(fn, n, page=r['page_myanmar'] or None)
    except vri.VRIError:
        p = None
    if p is None:
        cs = vri.candidates(fn, n, rango=True)
        p = cs[0] if len(cs) == 1 else None
    return _vaggas_vri(fn).get((p.number, p.pages.get('M'))) if p else None


def _proposals_by_vagga(rows, current):
    """For each VRI vagga paired with a Thai one carrying **exactly** as many suttas
    as rows (counting the ranges), the list [(row, span)] in order."""
    # per saṃyutta, the vaggas as spans of consecutive rows with the same vagga (the VRI repeats number
    # and name inside the Gaṅgāpeyyāla: rows that are not consecutive are not joined)
    groups, previous = collections.OrderedDict(), None
    for r in rows:
        if r['book'] != 'SN' or not _ID_SN1.match(r['id']):
            continue
        v = _vagga_of(r)
        if not v:
            continue
        sam = groups.setdefault((v[0], r['cst_ref'].split(':')[0]), [])
        if previous != v or not sam:
            sam.append(((v[1], v[2]), []))
        sam[-1][1].append(r)
        previous = v
    out = []
    for vg in groups.values():
        vg = dict(enumerate(vg))
        locations = [C._LOCATION.match(current[r['id']] or '') for _, g in vg.values() for r in g]
        locations = [(m.group(1), int(m.group(2))) for m in locations if m]
        if not locations:
            continue
        f = collections.Counter(x for x, _ in locations).most_common(1)[0][0]
        inis = sorted(a for x, a in locations if x == f)
        TT = _thai_titles(f)
        start = max([k for k, t, _, _ in TT if t == 'S' and k <= inis[len(inis) // 2]], default=0)
        end = min([k for k, t, _, _ in TT if t in 'SE' and k > start] or [len(_lines(f)) + 1])
        Tv = [(k, nm) for k, t, _, nm in TT if t == 'V' and start < k < end]
        if not Tv:
            continue
        edges = [k for k, _ in Tv] + [end]
        for i, j in _pair_vaggas([vg[i][0][1] for i in range(len(vg))], [nm for _, nm in Tv]):
            g = vg[i][1]
            us = _thai_suttas(f, Tv[j][0] + 1, edges[j + 1] - 1)
            ns = [int(m.group(2) or m.group(1)) - int(m.group(1)) + 1
                  for m in (_ID_SN1.match(r['id']) for r in g)]
            if len(us) != sum(ns):
                continue
            k, candidate = 0, []
            for r, n in zip(g, ns):
                candidate.append((r, f'{f}:{us[k][0]}-{us[k + n - 1][1]}'))
                k += n
            out.append(candidate)
    return out


def _by_vagga(rows, out, filled={}):
    """**by vagga** (2026-10-31, Jorge: "there may be more shifted spans"): in the peyyāla vaggas of the
    SN there is no ordinal closing and the formula repeats (SN 45.49–45.76 each carried the span of
    another, 7 suttas further on, and nearly all passed the bar). Both editions title each vagga
    («6. Sūriyapeyyālavaggo» / «suriyapeyyālo chaṭṭho»): they are paired by name and order, and if the
    Thai vagga carries **exactly** as many suttas as the VRI (`_thai_suttas`), each row takes
    its own in order. It is applied only to what is relocated (a span disjoint from the table's, that
    passes the bar) and only if in the vagga **more than half** of the rows prove it (their span does not pass
    the bar or the new one shares at least 0.1 more), or, row by row, if the table's span does not pass and
    the new one does. Afterwards, a row whose span carries lines that now belong to another (SN 45.42-47 reached
    986, SN 18.12-20 into 18.22) is cut before the first of them, if it still passes ("by
    vagga (yields)"). The first line of a row that passes the bar and does not move is never overlapped. The
    edge changes the vagga proposes are not applied: there the count squaring
    may be chance (SN 1.31, SN 4.11 split wrongly; the Thai contracts SN 18.12-20 in
    «…pe…» lines that count as suttas)."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    por_id = {r['id']: r for r in rows}

    def lin(l):
        m = C._LOCATION.match(l or '')
        return {(m.group(1), x) for x in _lines_with_text(m.group(1), int(m.group(2)),
                                                           int(m.group(3)))} if m else set()

    def shared_fraction(row_id, l):
        r = por_id[row_id]
        return _vri_shared_fraction(r['cst_ref'], r['page_myanmar'], l) if l else None

    accept, todas = {}, []
    for candidate in _proposals_by_vagga(rows, current):
        info = [(r['id'], l, lin(current[r['id']]), lin(l), shared_fraction(r['id'], current[r['id']]),
                 shared_fraction(r['id'], l)) for r, l in candidate]
        todas += info
        test = sum(1 for _, _, T, A, so, sn in info if not (T & A) and sn >= C.BAR
                     and (so is None or so < C.BAR or sn >= so + WINS))
        shifted = test * 2 > len(info)
        for row_id, l, T, A, so, sn in info:
            if row_id in filled or T == A or sn < C.BAR or (T & A):
                continue
            if shifted or so is None or so < C.BAR:
                accept[row_id] = l
    # the start of a row that passes the bar and does not move is not overlapped (SN 35.52 was going to fall on
    # SN 35.34): removing its end is, because then it yields (below)
    first = {}
    for r in rows:
        T = lin(current[r['id']])
        if T:
            first[min(T, key=lambda x: x[1])] = r['id']
    change = True
    while change:
        change = False
        for row_id, l in list(accept.items()):
            for x in lin(l):
                otra = first.get(x)
                if otra and otra != row_id and otra not in accept and \
                        (shared_fraction(otra, current[otra]) or 0) >= C.BAR:
                    del accept[row_id]
                    change = True
                    break
    taken = {x: row_id for row_id, l in accept.items() for x in lin(l)}
    caso = dict.fromkeys(accept, 'por vagga')
    for r in rows:
        # the row that carried lines now belonging to another keeps its own: from its first line
        # to the first that belongs to another (SN 18.12-20 reached into 18.22; its text is 7583–7615)
        row_id = r['id']
        T = lin(current[row_id])
        if row_id in accept or row_id in filled or not T or not any(taken.get(x, row_id) != row_id for x in T):
            continue
        f, a, b = C._LOCATION.match(current[row_id]).groups()
        if taken.get((f, min(x for _, x in T)), row_id) != row_id:
            continue
        end = min(x for g, x in T if taken.get((g, x), row_id) != row_id)
        rest = [x for _, x in T if x < end]
        l = f'{f}:{a}-{max(rest)}'
        if shared_fraction(row_id, l) >= C.BAR:
            accept[row_id], caso[row_id] = l, 'por vagga (cede)'
    for row_id, l in accept.items():
        r = por_id[row_id]
        out[row_id] = {'se_antes': out[row_id]['se_antes'] if row_id in out else r['se_loc'], 'se_loc': l,
                    'caso': caso[row_id], 'comparte_antes': shared_fraction(row_id, current[row_id]),
                    'comparte': shared_fraction(row_id, l),
                    'en_cuarentena_antes': out[row_id]['en_cuarentena_antes'] if row_id in out
                    else _in_quarantine(r)}


def _distinctive(rows, out, filled={}, neighboring=3, only=None):
    """**by distinctive vocabulary** (2026-10-31, Jorge: "there may be more shifted spans"): a row
    of SN/AN whose span passes the bar but carries **none** of the words that separate it from its
    twins — those of its VRI that none of the ±`vecinas` rows of the book has (`_en`, which
    also counts a compound's member) — is, in all likelihood, a twin's text
    (it passes by formula, like SN 55.56 with 55.55's). Within ±`WIDTH` lines, the window of 1 to
    `LENGTH` paragraphs with the most distinctive words of its own (exact) and none of the neighbours', covering
    ≥ 0.5 of its vocabulary, with the highest Dice, is searched; it must be unique (no disjoint window with as many
    distinctive ones), pass the bar and not overlap the span of another row that passes it. Then it is extended
    paragraph by paragraph while it stays without the neighbours' words, covers more and does not overlap another row (the
    start of AN 4.238, which the highest-Dice window left out)."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    por_id = {r['id']: r for r in rows}

    @functools.lru_cache(maxsize=None)
    def V(row_id):
        return _folded_vocabulary(C._vri_text(por_id[row_id]) or '')

    def shared_fraction(row_id, l):
        r = por_id[row_id]
        return _vri_shared_fraction(r['cst_ref'], r['page_myanmar'], l)

    def location(row_id):
        m = C._LOCATION.match(current[row_id] or '')
        return (m.group(1), int(m.group(2)), int(m.group(3))) if m else None

    def neighbors(i):
        return [rows[j]['id'] for j in range(i - neighboring, i + neighboring + 1)
                if j != i and 0 <= j < len(rows) and rows[j]['book'] == rows[i]['book']]

    def distinctive(i):
        return V(rows[i]['id']) - frozenset().union(*[V(j) for j in neighbors(i)])

    idx = {r['id']: i for i, r in enumerate(rows)}
    def passes(row_id):
        return por_id[row_id]['book'] in BOOKS and location(row_id) is not None \
            and shared_fraction(row_id, current[row_id]) >= C.BAR

    for row_id in [r['id'] for r in rows if r['id'] not in filled and (only is None or r['id'] in only)]:
        if not passes(row_id):
            continue
        i = idx[row_id]
        D = distinctive(i)
        f, a, b = location(row_id)
        if not D or _en(D, _folded_vocabulary(se.at(current[row_id]))):
            continue
        others = frozenset().union(*[distinctive(idx[j]) for j in neighbors(i)])
        Vi = V(row_id)
        # both editions carry the suttas in the same order: the window falls between the start of the
        # previous row's span and the end of the next one's (SN 55.32: its [1585], not the twin
        # of 55.42, three hundred lines further on)
        lo, hi = max(1, a - WIDTH), b + WIDTH
        for j, cmp in ((i - 1, 'lo'), (i + 1, 'hi')):
            if 0 <= j < len(rows) and rows[j]['book'] == rows[i]['book'] and location(rows[j]['id']) \
                    and location(rows[j]['id'])[0] == f:
                if cmp == 'lo':
                    lo = max(lo, location(rows[j]['id'])[1])
                else:
                    hi = min(hi, location(rows[j]['id'])[2])
        if lo > hi:
            continue
        blq = [(x, y, frozenset(_fold(w) for w in W if w not in _ORDINALS))
               for x, y, W in _blocks(f, lo, hi)]
        candidate = []
        for s0 in range(len(blq)):
            U = set()
            for e in range(s0, min(len(blq), s0 + LENGTH)):
                U |= blq[e][2]
                own = len(D & U)
                if own == 0 or others & U or len(Vi & U) < len(Vi) / 2:
                    continue
                candidate.append((own, _dice_coefficient(Vi, U), s0, e))
        if not candidate:
            continue
        limit = max(c[0] for c in candidate)
        candidate = sorted((c for c in candidate if c[0] == limit), key=lambda c: -c[1])
        _, _, s0, e = candidate[0]
        if any(c[3] < s0 or c[2] > e for c in candidate[1:]):
            continue                                   # another disjoint window carries as many distinctive ones

        def overlapped(x, y):
            return [j for j in por_id if j != row_id and location(j) and location(j)[0] == f
                    and location(j)[1] <= y and x <= location(j)[2] and passes(j)]

        def pisa(x, y):
            return bool(overlapped(x, y))

        # the neighbour that passes the bar with this one's paragraph at one edge yields it (SN 55.33 carried
        # [1585], 55.32's, and [1586], its own), if without it it still passes and keeps its distinctive words
        ceden = {}
        x, y = blq[s0][0], blq[e][1]
        for j in overlapped(x, y):
            fj, aj, bj = location(j)
            Dj = distinctive(idx[j])
            if aj < x <= y < bj:
                # the window falls in the middle of the neighbour: what is before, if it carries no one else's words
                # (the start of the same paragraph, 13036–13038 of [1585]), goes with the window
                pre = frozenset(_fold(w) for w in C._vocabulary(se.at(f'{f}:{aj}-{x - 1}')))
                if not (others & pre) and not _en(Dj, pre):
                    x = aj
            if x <= aj and y < bj:
                rest = [m for m in _lines_with_text(f, y + 1, bj)]
                lj = f'{f}:{min(rest)}-{bj}' if rest else None
            elif aj < x and bj <= y:
                rest = [m for m in _lines_with_text(f, aj, x - 1)]
                lj = f'{f}:{aj}-{max(rest)}' if rest else None
            else:
                lj = None
            if (lj is None or shared_fraction(j, lj) < C.BAR
                    or (Dj and not _en(Dj, _folded_vocabulary(se.at(lj))))):
                ceden = None
                break
            ceden[j] = lj
        if ceden is None:
            continue

        def cover(s1, e1):
            return len(Vi & frozenset().union(*[blq[k][2] for k in range(s1, e1 + 1)]))

        for step in (-1, 1):
            while True:
                s1, e1 = (s0 - 1, e) if step < 0 else (s0, e + 1)
                if s1 < 0 or e1 >= len(blq) or others & blq[s1 if step < 0 else e1][2] \
                        or cover(s1, e1) <= cover(s0, e) or pisa(blq[s1][0], blq[e1][1]):
                    break
                s0, e = s1, e1
        l = f'{f}:{min(x, blq[s0][0])}-{blq[e][1]}' if ceden else f'{f}:{blq[s0][0]}-{blq[e][1]}'
        if shared_fraction(row_id, l) < C.BAR:
            continue
        for j, lj in list(ceden.items()) + [(row_id, l)]:
            r = por_id[j]
            out[j] = {'se_antes': out[j]['se_antes'] if j in out else r['se_loc'], 'se_loc': lj,
                      'caso': 'por vocabulario distintivo' + (' (cede)' if j != row_id else ''),
                      'comparte_antes': shared_fraction(j, current[j]), 'comparte': shared_fraction(j, lj),
                      'en_cuarentena_antes': out[j]['en_cuarentena_antes'] if j in out
                      else _in_quarantine(r)}
            current[j] = lj


# what opens a sutta in the Thai: «evamme sutaṃ…», «sāvatthī.», «ekaṃ samayaṃ…»,
# «rājagahanidānaṃ.» (sometimes after a note's siglum: «ka. sāvatthinidānaṃ.»)
_OPENING = re.compile(r'^(?:\S{1,4}\.\s+)?(?:evaṃ\s*me\s+sutaṃ|evamme\s+sutaṃ|sāvatthī\b|sāvatthiyaṃ\s+viharati|'
                       r'ekaṃ\s+samayaṃ|\S+nidānaṃ\.)')


def _borders(rows, out, filled={}):
    """**border** (2026-10-31): two consecutive rows of the table, both with a span that passes the bar in
    the same file, share a single line, the last of one and the first of the other. If the line
    opens a sutta (`_OPENING`) it belongs to the next and is removed from the previous; if it closes it with its
    ordinal (`_CLOSING`), it belongs to the previous and is removed from the next. If not, the paragraph decides: a
    Thai sutta starts at the beginning of a paragraph and ends at the end of one (in the verified
    rows, 2,571 of 2,821 start so and 2,435 end so), so the first line of a
    paragraph belongs to the next and the last, to the previous («…nāparaṃ itthattāyāti pajānātīti.», SN
    22.53/54). Only if the row that loses it still passes the bar and drops no more than 0.05 (the
    opening repeats words of its own). A line that is a whole paragraph, or in the middle of one, stays
    as it is."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    sn = [r for r in rows if r['book'] in BOOKS and C._LOCATION.match(current[r['id']] or '')]

    def shared_fraction(r, l):
        return C._shared_fraction(C._vri_text(r) or '', se.at(l))

    for r1, r2 in zip(sn, sn[1:]):
        (f, a, b), (f2, a2, b2) = [(m.group(1), int(m.group(2)), int(m.group(3)))
                                   for m in (C._LOCATION.match(current[r1['id']]), C._LOCATION.match(current[r2['id']]))]
        if f != f2 or not (a < a2 <= b < b2):
            continue
        common = _lines_with_text(f, a2, b)
        T1, T2 = _lines_with_text(f, a, b), _lines_with_text(f, a2, b2)
        if len(common) != 1 or max(T1) not in common or min(T2) not in common:
            continue
        k = next(iter(common))
        L = _lines(f)
        t = L[k - 1].replace('ṁ', 'ṃ').strip()
        # a paragraph starts after an empty line **and** an end of sentence: the Thai's empty lines
        # are also page breaks mid-sentence («…bhāsissāmīti», AN 8.82/83)
        before = next((L[j - 1].strip() for j in range(k - 1, 0, -1) if L[j - 1].strip()), '')
        first = (k == 1 or not L[k - 2].strip()) and (not before or before[-1] in '.?!’”')
        ultima = (k == len(L) or not L[k].strip()) and t[-1:] in '.?!’”'
        w = t.split()
        if len(w) <= 6 and t[-1:] not in '.?!’”' and (
                (len(w) >= 2 and w[-1] in _ORD_M and re.search(r'(vaggo|peyyālo|peyyāli)$', w[-2]))
                or t.endswith('saṃyuttaṃ')):
            continue                    # a vagga or saṃyutta title belongs to neither sutta
        if _OPENING.search(t) or _SUTTA_TITLE.match(t) or (first and not ultima):
            r, l = r1, f'{f}:{a}-{max(m for m in T1 if m < k)}' if len(T1) > 1 else None
        elif _CLOSING.search(t) or (ultima and not first):
            r, l = r2, f'{f}:{min(m for m in T2 if m > k)}-{b2}' if len(T2) > 1 else None
        else:
            continue
        if r['id'] in filled:
            continue
        before = shared_fraction(r, current[r['id']])
        # the opening line nearly always carries the words of the other row's («ekaṃ samayaṃ
        # bhagavā rājagahe viharati…»): losing it lowers the shared share somewhat without it being its own
        if l is None or before < C.BAR or shared_fraction(r, l) < max(C.BAR, before - 0.05):
            continue
        out[r['id']] = {'se_antes': out[r['id']]['se_antes'] if r['id'] in out else r['se_loc'],
                        'se_loc': l, 'caso': 'frontera', 'comparte_antes': before, 'comparte': shared_fraction(r, l),
                        'en_cuarentena_antes': out[r['id']]['en_cuarentena_antes'] if r['id'] in out
                        else _in_quarantine(r)}
        current[r['id']] = l


_PHRASE_END = '.?!’”'


_VAGGA_TITLE = re.compile(r'(?:vaggo|vaggā|peyyālo|peyyāli|paṇṇāsako|paṇṇāsakaṃ|saṃyuttaṃ|uddānaṃ|'
                           r'chakkaṃ|chaṭṭhakaṃ)\b')


def _meta(t):
    """A line that belongs to no sutta: page number, note, vagga or saṃyutta title."""
    t = t.replace('ṁ', 'ṃ').strip()
    w = t.split()
    return (not t or t.startswith(('page number', 'footnote')) or
            (len(w) <= 6 and t[-1:] not in _PHRASE_END and not _SUTTA_TITLE.match(t)
             and bool(_VAGGA_TITLE.search(t))))


def _of_content(f, a, b):
    L = _lines(f)
    return [m for m in range(a, b + 1) if 0 < m <= len(L) and not _meta(L[m - 1])]


def _numbered(f, k):
    """Line `k` of `f` starts with the Thai's paragraph number (`[557]`), which the
    normalised text no longer carries."""
    return bool(re.match(r'\[\d+\]', se._raw(f)[k - 1].strip()))


def _open_paragraph(L, k, f=None):
    """Line `k` opens a paragraph: it carries the Thai's paragraph number (if `f` is given), or the
    title of a sutta, or comes after an empty line and an end of sentence — skipping vagga
    titles, page numbers and notes (the empty lines are also page breaks)."""
    if f is not None and _numbered(f, k):
        return True
    t = L[k - 1].replace('ṁ', 'ṃ').strip()
    if _SUTTA_TITLE.match(t):
        return True
    p = k - 1
    while p > 0 and _meta(L[p - 1]):
        p -= 1
    return k > 1 and not L[k - 2].strip() and (p < 1 or L[p - 1].strip()[-1:] in _PHRASE_END
                                              or bool(_SUTTA_TITLE.match(L[p - 1].replace('ṁ', 'ṃ').strip())))


def _close_paragraph(L, k):
    """Line `k` closes a paragraph: it ends in an end of sentence and is followed by an empty line, a vagga
    title or the next sutta's title (the Sagāthāvagga puts it with no blank in between)."""
    if L[k - 1].strip()[-1:] not in _PHRASE_END:
        return False
    if k == len(L):
        return True
    t = L[k].replace('ṁ', 'ṃ').strip()
    return not t or _meta(t) or bool(_SUTTA_TITLE.match(t))


def _edges(rows, out, filled={}):
    """**edge** (2026-10-31): two consecutive rows in the same file that do **not** overlap, whose
    border cuts a paragraph of the Thai. A Thai sutta starts at the beginning of a paragraph
    and ends at the end of one, so the split paragraph belongs wholly to one of the two, and is given to it
    whole:

    - the title of a sutta of the Sagāthāvagga («navamaṃ mānakāmasuttaṃ») heads the next;
    - a paragraph ending with the sutta's ordinal («…paṭilābhoti. sattamaṃ.») or that is the
      «idamavoca…» closing it belongs to the first;
    - if not, the VRI's text decides (`_paragraph_owner`): it belongs to the first if it carries the end of its
      passage («…saṅgahavatthūnīti.», AN 4.256/257; «…saṃvattantīti.», SN 51.1/2), to the second if
      it carries its start (`[460] pañcahi bhikkhave… puriso`, SN 37.1/2); if the extreme is the same in
      both, or is not there, it is not touched. That a paragraph carries a number is not enough: a Thai sutta often has
      several (measured: with that rule, the first row's last numbered paragraph, split, went
      to the second in 365 of 600 fabricated cases).

    The lines of the paragraph that belonged to no one (the start of `[447]`, AN 3.7/8) go too.
    Only if the row that loses lines still passes the bar and drops no more than 0.05."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    sn = [r for r in rows if r['book'] in BOOKS and C._LOCATION.match(current[r['id']] or '')]

    def shared_fraction(r, l):
        return C._shared_fraction(C._vri_text(r) or '', se.at(l))

    def put(r, l):
        if l == current[r['id']]:
            return
        out[r['id']] = {'se_antes': out[r['id']]['se_antes'] if r['id'] in out else r['se_loc'],
                        'se_loc': l, 'caso': 'borde', 'comparte_antes': shared_fraction(r, current[r['id']]),
                        'comparte': shared_fraction(r, l),
                        'en_cuarentena_antes': out[r['id']]['en_cuarentena_antes'] if r['id'] in out
                        else _in_quarantine(r)}
        current[r['id']] = l

    for r1, r2 in zip(sn, sn[1:]):
        if r1['id'] in filled or r2['id'] in filled:
            continue
        (f, a, b), (f2, a2, b2) = [(m.group(1), int(m.group(2)), int(m.group(3)))
                                   for m in (C._LOCATION.match(current[r1['id']]), C._LOCATION.match(current[r2['id']]))]
        if f != f2 or not b < a2:
            continue
        L = _lines(f)
        T1, T2 = _of_content(f, a, b), _of_content(f, a2, b2)
        if len(T1) < 2 or len(T2) < 2:
            continue
        k1, k2 = T1[-1], T2[0]
        gap = [m for m in range(k1 + 1, k2) if not _meta(L[m - 1])]
        if len(gap) > 6:
            continue
        cont = T1 + gap + T2                  # the text lines of both, in order
        abre = lambda m: _open_paragraph(L, m, f)
        close = lambda m: _close_paragraph(L, m)
        if not gap and _SUTTA_TITLE.match(L[k1 - 1].replace('ṁ', 'ṃ').strip()):
            p, e, duena = k1, k1, 2
        else:
            if not abre(k2):
                x = k2                           # the second starts in the middle of a paragraph
            elif not close(k1):
                x = k1                           # the first ends in the middle of one
            else:
                continue                         # the border is in its place (what lies between, apart)
            i = cont.index(x)
            j = i
            while j > 0 and not abre(cont[j]) and not close(cont[j - 1]):
                j -= 1
            h = i
            while h < len(cont) - 1 and not close(cont[h]) and not abre(cont[h + 1]):
                h += 1
            p, e = cont[j], cont[h]
            if not abre(p) or not close(e) or p <= T1[0] or e >= T2[-1]:
                continue
            if '-' in r1['id'] + r2['id']:
                continue                     # group rows: the VRI's extreme is the group's
            duena = _paragraph_owner(r1, r2, f, p, e)
            if duena is None:
                continue
        if duena == 2:
            before1 = [m for m in T1 if m < p]
            if not before1:
                continue
            l1, l2 = f'{f}:{a}-{before1[-1]}', f'{f}:{p}-{b2}'
        else:
            # the second starts at the first paragraph opening after; what lies between (the vagga
            # closing, uddāna) stays with the first, as in the table
            after2 = [m for m in T2 if m > e and abre(m)]
            if not after2:
                continue
            l1 = f'{f}:{a}-{max(m for m in cont if m < after2[0])}'
            l2 = f'{f}:{after2[0]}-{b2}'
        loses, l = (r1, l1) if duena == 2 else (r2, l2)
        if l != current[loses['id']]:
            before = shared_fraction(loses, current[loses['id']])
            if before < C.BAR or shared_fraction(loses, l) < max(C.BAR, before - 0.05):
                continue
        put(r1, l1)
        put(r2, l2)


def _vri_end(r, side, words=6):
    """The first (`lado` < 0) or last `words` words of the row's VRI passage, in letters,
    without the ordinal or the title its editor adds (as in `_ends`)."""
    w = [x for x in (C._vri_text(r) or '').split() if _letters([x])]
    while w and _VRI_CLOSING.match(_letters([w[-1]])):
        w.pop()
    if len(w) < words + 8:
        return None
    return _letters(w[:words] if side < 0 else w[-words:])


def _paragraph_owner(r1, r2, f, p, e):
    """Whose is the Thai paragraph p–e that the border between r1 and r2 splits: r1's if it ends with
    its ordinal, if it is the «idamavoca…» closing it or if it carries the end of its VRI passage; r2's if it carries
    the start of its own. If the extreme is the same in both (formula twins) it does not count; if there is no
    evidence, or there is for both, `None`."""
    from rapidfuzz import fuzz
    L = _lines(f)
    if _CLOSING.search(L[e - 1].replace('ṁ', 'ṃ').strip()) or L[p - 1].lstrip().startswith('idamavoca'):
        return 1
    w = se.at(f'{f}:{p}-{e}').split()
    tail, head = _letters(w[-40:]), _letters(w[:40])
    end1, end2 = _vri_end(r1, 1), _vri_end(r2, 1)
    start1, start2 = _vri_end(r1, -1), _vri_end(r2, -1)
    de1 = bool(end1 and fuzz.partial_ratio(end1, tail) >= 85 and not (end2 and fuzz.partial_ratio(end2, tail) >= 85))
    de2 = bool(start2 and fuzz.partial_ratio(start2, head) >= 85 and not (start1 and fuzz.partial_ratio(start1, head) >= 85))
    if de1 == de2:
        return None
    return 1 if de1 else 2


def _split_paragraph(rows, out, filled={}):
    """**split paragraph** (2026-10-31): two consecutive rows sharing a single line, in the middle of a
    paragraph the first starts with its number (`[557] sāvatthī. ekamantaṃ…`, SN 33.3/4: the
    first ends two lines late). The numbered paragraph belongs to the second: the first ends before
    it and the second starts in it. Only if the first does not start in that paragraph, both still
    pass the bar and the one that loses drops no more than 0.05; only rows of one sutta, and only if the
    paragraph's vocabulary is more in the second's VRI than in the first's."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    sn = [r for r in rows if r['book'] in BOOKS and C._LOCATION.match(current[r['id']] or '')]

    def shared_fraction(r, l):
        return C._shared_fraction(C._vri_text(r) or '', se.at(l))

    for r1, r2 in zip(sn, sn[1:]):
        if r1['id'] in filled or r2['id'] in filled or '-' in r1['id'] + r2['id']:
            continue                        # group rows (AN 1, AN 2): the Thai numbers its own way
        (f, a, b), (f2, a2, b2) = [(m.group(1), int(m.group(2)), int(m.group(3)))
                                   for m in (C._LOCATION.match(current[r1['id']]), C._LOCATION.match(current[r2['id']]))]
        if f != f2 or not (a < a2 <= b < b2):
            continue
        common = _lines_with_text(f, a2, b)
        if len(common) != 1:
            continue
        k = next(iter(common))
        L = _lines(f)
        p = k - 1                           # the nearest paragraph number, with no other paragraph in between
        while p > a and not _numbered(f, p) and not _open_paragraph(L, p + 1, f):
            p -= 1
        if p <= a or not _numbered(f, p) or any(_open_paragraph(L, m, f) for m in range(p + 1, k + 1)):
            continue
        T1 = [m for m in _of_content(f, a, p - 1)]
        if not T1:
            continue
        # the numbered paragraph can also be the first's (in the Aṅguttara the Thai numbers
        # on its own: its [21] is AN 1.20, end of AN 1.11-20): it passes only if its vocabulary is
        # more in the second's VRI than in the first's
        e = k
        while e < b2 and not _close_paragraph(L, e) and not _open_paragraph(L, e + 1, f):
            e += 1
        if _CLOSING.search(L[e - 1].replace('ṁ', 'ṃ').strip()) or L[p - 1].lstrip().startswith('idamavoca'):
            continue                        # it ends with the sutta's ordinal, or it is the «idamavoca…» that
            # closes it: it is the end of the first (SN 42.7, SN 11.11)
        P = C._vocabulary(se.at(f'{f}:{p}-{e}'))
        if not P or (len(P & C._vocabulary(C._vri_text(r2) or '')) <= len(P & C._vocabulary(C._vri_text(r1) or ''))):
            continue
        l1, l2 = f'{f}:{a}-{T1[-1]}', f'{f}:{p}-{b2}'
        before = shared_fraction(r1, current[r1['id']])
        if before < C.BAR or shared_fraction(r1, l1) < max(C.BAR, before - 0.05) or shared_fraction(r2, l2) < C.BAR:
            continue
        for r, l in ((r1, l1), (r2, l2)):
            out[r['id']] = {'se_antes': out[r['id']]['se_antes'] if r['id'] in out else r['se_loc'],
                            'se_loc': l, 'caso': 'párrafo partido', 'comparte_antes': shared_fraction(r, current[r['id']]),
                            'comparte': shared_fraction(r, l),
                            'en_cuarentena_antes': out[r['id']]['en_cuarentena_antes'] if r['id'] in out
                            else _in_quarantine(r)}
            current[r['id']] = l


def edge_ground_truth(n, seed=1):
    """`_edges` against fabricated truth: two consecutive verified rows touching with the border
    in its place (the first ends closing a paragraph, the second starts opening one); the
    border is shifted one line (the second's first goes to the first, or the first's last to the
    second) and it is seen whether it goes back to its place, stays shifted or shifts to another place.
    Control: the pair untouched does not change."""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    position = []
    for i in range(len(rows) - 1):
        r1, r2 = rows[i], rows[i + 1]
        if not all(r['book'] in BOOKS and not _in_quarantine(r) and C._location(r) for r in (r1, r2)):
            continue
        (f, a, b), (f2, a2, b2) = C._location(r1), C._location(r2)
        if f != f2 or not b < a2:
            continue
        L = _lines(f)
        T1, T2 = _of_content(f, a, b), _of_content(f, a2, b2)
        if (len(T1) >= 3 and len(T2) >= 3 and not any(not _meta(L[m - 1]) for m in range(T1[-1] + 1, T2[0]))
                and _close_paragraph(L, T1[-1]) and _open_paragraph(L, T2[0], f)):
            position.append((i, f, a, b2, T1, T2))
    c, bad = collections.Counter(), []
    # the opposite: the second starts at the second line of the first's last numbered paragraph,
    # which is its own; the border must go back to its place, not take the paragraph
    against = []
    for i, f, a, b2, T1, T2 in position:
        L = _lines(f)
        q = next((m for m in reversed(T1[:-1]) if _open_paragraph(L, m, f)), None)
        if q and q > T1[0] and _numbered(f, q) and T1.index(q) + 1 < len(T1) - 0:
            against.append((i, f, a, b2, T1, q))
    for i, f, a, b2, T1, q in random.sample(against, min(n, len(against))):
        g = [dict(rows[i]), dict(rows[i + 1])]
        k = T1[T1.index(q) + 1]
        g[0]['se_loc'], g[1]['se_loc'] = f'{f}:{a}-{q}', f'{f}:{k}-{b2}'
        o = {}
        _edges(g, o)
        new = o.get(g[0]['id'], g[0])['se_loc']
        f1 = _of_content(*C._LOCATION.match(new).groups()[:1], *map(int, C._LOCATION.match(new).groups()[1:]))
        if not o:
            c['contrario: se queda corrida'] += 1
        elif f1 and f1[-1] == T1[-1]:
            c['contrario: vuelve a su sitio'] += 1
        else:
            c['contrario: se lo lleva la segunda'] += 1
            bad.append(('contrario', g[0]['id'], g[1]['id'], [o.get(x['id'], x)['se_loc'] for x in g]))
    for i, f, a, b2, T1, T2 in random.sample(position, min(n, len(position))):
        pair = [dict(rows[i]), dict(rows[i + 1])]
        o = {}
        _edges(pair, o)
        c['control: cambia' if o else 'control: se queda'] += 1
        if o:
            bad.append(('control', pair[0]['id'], pair[1]['id'], o))
        g = [dict(x) for x in pair]
        if random.random() < 0.5:   # the second's first line, to the first
            g[0]['se_loc'], g[1]['se_loc'] = f'{f}:{a}-{T2[0]}', f'{f}:{T2[1]}-{b2}'
        else:                       # the first's last, to the second
            g[0]['se_loc'], g[1]['se_loc'] = f'{f}:{a}-{T1[-2]}', f'{f}:{T1[-1]}-{b2}'
        o = {}
        _edges(g, o)
        if not o:
            c['fabricado: se queda corrida'] += 1
            continue
        new = [o.get(x['id'], x)['se_loc'] for x in g]
        f1 = _of_content(*C._LOCATION.match(new[0]).groups()[:1], *map(int, C._LOCATION.match(new[0]).groups()[1:]))
        if f1 and f1[-1] == T1[-1]:
            c['fabricado: vuelve a su sitio'] += 1
        else:
            c['fabricado: se corre a otro sitio'] += 1
            bad.append((g[0]['id'], g[1]['id'], new))
    return c, bad


def paragraph_ground_truth(n, seed=1):
    """`_split_paragraph` against fabricated truth: two consecutive verified rows touching with the
    border in its place and the second starting with a numbered paragraph of three lines or more; the
    first is extended to the second line of that paragraph and the second starts there. Does the
    border go back to its place? Control: the pair untouched does not change."""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    position = []
    for i in range(len(rows) - 1):
        r1, r2 = rows[i], rows[i + 1]
        if not all(r['book'] in BOOKS and not _in_quarantine(r) and C._location(r) for r in (r1, r2)):
            continue
        (f, a, b), (f2, a2, b2) = C._location(r1), C._location(r2)
        if f != f2 or not b < a2:
            continue
        L = _lines(f)
        T1, T2 = _of_content(f, a, b), _of_content(f, a2, b2)
        if (len(T1) >= 3 and len(T2) >= 4 and _numbered(f, T2[0])
                and not _open_paragraph(L, T2[1], f) and not _close_paragraph(L, T2[1])):
            position.append((i, f, a, b, b2, T2))
    against = []                     # the numbered paragraph at the end of the first, which is its own
    for i in range(len(rows) - 1):
        r1, r2 = rows[i], rows[i + 1]
        if not all(r['book'] in BOOKS and not _in_quarantine(r) and C._location(r) for r in (r1, r2)):
            continue
        (f, a, b), (f2, a2, b2) = C._location(r1), C._location(r2)
        if f != f2 or not b < a2:
            continue
        L = _lines(f)
        T1, T2 = _of_content(f, a, b), _of_content(f, a2, b2)
        if len(T1) < 5 or len(T2) < 3 or not _close_paragraph(L, T1[-1]) or not _open_paragraph(L, T2[0], f):
            continue
        q = next((m for m in reversed(T1[:-2]) if _numbered(f, m)), None)
        if q and q > a and not any(_open_paragraph(L, m, f) for m in range(q + 1, T1[-1] + 1)):
            against.append((i, f, a, b2, T1, q))
    c, bad = collections.Counter(), []
    for i, f, a, b2, T1, q in random.sample(against, min(n, len(against))):
        g = [dict(rows[i]), dict(rows[i + 1])]
        k = T1[T1.index(q) + 1]     # the second starts in the middle of the first's last paragraph
        g[1]['se_loc'] = f'{f}:{k}-{b2}'
        g[0]['se_loc'] = f'{f}:{a}-{k}'
        o = {}
        _split_paragraph(g, o)
        if o:
            c['contrario: se lo lleva la segunda'] += 1
            bad.append(('contrario', g[0]['id'], g[1]['id'], o))
        else:
            c['contrario: no lo mueve'] += 1
    for i, f, a, b, b2, T2 in random.sample(position, min(n, len(position))):
        pair = [dict(rows[i]), dict(rows[i + 1])]
        o = {}
        _split_paragraph(pair, o)
        c['control: cambia' if o else 'control: se queda'] += 1
        g = [dict(x) for x in pair]
        g[0]['se_loc'], g[1]['se_loc'] = f'{f}:{a}-{T2[1]}', f'{f}:{T2[1]}-{b2}'
        o = {}
        _split_paragraph(g, o)
        if not o:
            c['fabricado: se queda'] += 1
        elif o.get(g[1]['id'], {}).get('se_loc') == f'{f}:{T2[0]}-{b2}':
            c['fabricado: vuelve a su sitio'] += 1
        else:
            c['fabricado: a otro sitio'] += 1
            bad.append((g[0]['id'], g[1]['id'], o))
    return c, bad


def border_ground_truth(n, seed=1):
    """`_borders` against fabricated truth: two consecutive verified rows in the same file, that do not
    overlap; one of the two is extended to the first line with text of the other (the previous one
    forward or the next one backward) and it is seen whether the line goes back to its row, stays in both
    or is removed from the one it belonged to. Control: the pair untouched does not change."""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    position = [i for i in range(len(rows) - 1)
           if all(rows[j]['book'] in BOOKS and not _in_quarantine(rows[j]) and C._location(rows[j])
                  for j in (i, i + 1))
           and C._location(rows[i])[0] == C._location(rows[i + 1])[0]
           and C._location(rows[i])[2] < C._location(rows[i + 1])[1]]
    c, bad = collections.Counter(), []
    for i in random.sample(position, min(n, len(position))):
        pair = [dict(rows[i]), dict(rows[i + 1])]
        o = {}
        _borders(pair, o)
        c['control: cambia' if o else 'control: se queda'] += 1
        (f, a, b), (_, a2, b2) = C._location(pair[0]), C._location(pair[1])
        T1, T2 = sorted(_lines_with_text(f, a, b)), sorted(_lines_with_text(f, a2, b2))
        if len(T1) < 2 or len(T2) < 2:
            continue
        g = [dict(x) for x in pair]
        if random.random() < 0.5:
            g[0]['se_loc'], dueña, k = f'{f}:{a}-{T2[0]}', 1, T2[0]
        else:
            g[1]['se_loc'], dueña, k = f'{f}:{T1[-1]}-{b2}', 0, T1[-1]
        o = {}
        _borders(g, o)
        remove = [j for j in (0, 1) if g[j]['id'] in o and
                 k not in _lines_with_text(*C._LOCATION.match(o[g[j]['id']]['se_loc']).groups()[:1],
                                            *map(int, C._LOCATION.match(o[g[j]['id']]['se_loc']).groups()[1:]))]
        if not remove:
            c['fabricado: se queda en las dos'] += 1
        elif remove == [1 - dueña]:
            c['fabricado: vuelve a su fila'] += 1
        else:
            c['fabricado: se le quita a la suya'] += 1
            bad.append((g[0]['id'], g[1]['id'], k, g[0]['se_loc'], g[1]['se_loc']))
    return c, bad


def foreign_ground_truth(n, seed=1):
    """Verified rows: (1) control, with its span it must not move; (2) with the span of a row
    1–3 away in the same file, does it go back to its place, is it not detected, or does it go to other text?"""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    ok = [i for i, r in enumerate(rows) if r['book'] in BOOKS and not _in_quarantine(r) and C._location(r)]
    c, bad = collections.Counter(), []
    for i in random.sample(ok, min(n, len(ok))):
        f, a, b = C._location(rows[i])
        t = C._vri_text(rows[i])
        V = frozenset(C._vocabulary(t or ''))
        if len(V) < 5:
            continue
        d = _foreign(V, t, f, a, b)
        c['control: se mueve' if d else 'control: se queda'] += 1
        if d:
            bad.append(('control', rows[i]['id'], f'{a}-{b}', d))
        j = i + random.choice([-3, -2, -1, 1, 2, 3])
        if not 0 <= j < len(rows) or not C._location(rows[j]) or C._location(rows[j])[0] != f:
            continue
        _, a2, b2 = C._location(rows[j])
        if a2 <= b and a <= b2:
            continue
        d = _foreign(V, t, f, a2, b2)
        if d is None:
            c['fabricado: no se detecta'] += 1
            continue
        T, A = _lines_with_text(f, a, b), _lines_with_text(f, *d)
        if len(T & A) / len(A) >= 0.5:
            c['fabricado: vuelve a su texto'] += 1
        elif len(T & A) / len(T) >= 0.5:
            c['fabricado: vuelve a un tramo que contiene el suyo'] += 1
        else:
            c['fabricado: va a otro texto'] += 1
            bad.append(('fabricado', rows[i]['id'], f'{a}-{b}', d))
    return c, bad


_ID_AN = re.compile(r'AN (\d+)\.(\d+)(?:-(\d+))?$')


def _numbers(rows, out, filled={}):
    """**by number** (2026-10-31): the Thai of the Aṅguttara opens many suttas with their number
    within the nipāta, at the start of a paragraph («83 seyyathāpi bhikkhave gadrabho…»; in the
    verified rows, 359 spans start with their own and 43 with another, nearly all ranges of AN 2, which
    the Thai numbers otherwise: applied to the ranges, the share fell to 0.56; here only
    rows of one sutta). If the span of AN n.k carries, after its first line, the paragraph opening «k »,
    what is before belongs to the previous sutta and is removed; if it carries the one opening «k+1 », from there on
    it belongs to the next. Only if the row still passes the
    bar (the share may drop: the sutta next door is nearly always a twin formula, AN 3.82 and
    3.83; the number is the edition's evidence)."""
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    for r in rows:
        m, l0 = _ID_AN.match(r['id']), C._LOCATION.match(current[r['id']] or '')
        if not m or m.group(3) or not l0 or r['id'] in filled:
            continue
        f, a, b = l0.group(1), int(l0.group(2)), int(l0.group(3))
        k = kf = int(m.group(2))
        L = _lines(f)
        T = sorted(_lines_with_text(f, a, b))
        if len(T) < 2:
            continue

        def abre(n, numero):
            return re.match(rf'^{numero}\s', L[n - 1].strip()) and not L[n - 2].strip()

        x, y = a, b
        suyo = next((n for n in T[1:] if abre(n, k)), None)
        if suyo:
            x = suyo
        sig = next((n for n in T if n > x and abre(n, kf + 1)), None)
        if sig:
            y = max(n for n in T if n < sig)
        if (x, y) == (a, b):
            continue
        t = C._vri_text(r)
        before, l = C._shared_fraction(t, se.at(current[r['id']])), f'{f}:{x}-{y}'
        nueva = C._shared_fraction(t, se.at(l))
        if before < C.BAR or nueva < C.BAR:
            continue
        out[r['id']] = {'se_antes': out[r['id']]['se_antes'] if r['id'] in out else r['se_loc'], 'se_loc': l,
                        'caso': 'por número', 'comparte_antes': before, 'comparte': nueva,
                        'en_cuarentena_antes': out[r['id']]['en_cuarentena_antes'] if r['id'] in out
                        else _in_quarantine(r)}
        current[r['id']] = l


_LETTERS = re.compile(r'[^\W\d_]+')
_VRI_CLOSING = re.compile(r'^(?:' + '|'.join(_ORDINALS) + r'|\w*suttaṃ|\w*vaggo|niṭṭhitaṃ|\d\w*)$')


def _letters(ws):
    return ''.join(''.join(_LETTERS.findall(w)) for w in ws).lower().replace('ṁ', 'ṃ')


def _ends(rows, out, filled={}, words=6, maximum=40, only=None):
    """**extreme** (2026-10-31): the span ends (or starts) mid-sentence and the end (the start)
    of the VRI passage —its last (first) `words` words, without the ordinal or the title
    the VRI's editor adds— is in the lines next to it (AN 3.82: «tibbo no chando bhavissati
    adhipaññāsikkhāsamādāneti. evañhi vo…» at 7653–7655, the span ends at 7652). The edge is extended
    paragraph by paragraph, at most `maximo` lines, until the extreme enters **what is added**
    (`partial_ratio_alignment` ≥ 85 on letters; with 80 over the window, the Thai «sāvatthiyaṃ. tatra kho.»
    of SN 22.20 matched the VRI's «Sāvatthinidānaṃ.» dragging the closing of 22.19); a paragraph opening another sutta is not crossed (it starts with its number or an
    opening formula), nor another row's span — except the edge of a single neighbour, which yields those lines if it
    still passes the bar (SN 55.5: «atha kho āyasmā sārīputto… nisīdi», which the table gave to 55.4).
    If it does not enter, it is not touched."""
    from rapidfuzz import fuzz
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}
    busy = collections.defaultdict(set)
    for r in rows:
        m = C._LOCATION.match(current[r['id']] or '')
        if m:
            for k in range(int(m.group(2)), int(m.group(3)) + 1):
                busy[m.group(1), k].add(r['id'])
    for r in rows:
        m = C._LOCATION.match(current[r['id']] or '')
        if r['book'] not in BOOKS or not m or r['id'] in filled or (only is not None and r['id'] not in only):
            continue
        f, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        t = C._vri_text(r)
        w = [x for x in (t or '').split() if _letters([x])]
        while w and _VRI_CLOSING.match(_letters([w[-1]])):
            w.pop()
        if len(w) < words + 8:
            continue
        before = C._shared_fraction(t, se.at(current[r['id']]))
        if before < C.BAR:
            continue
        L = _lines(f)
        x, y, stolen = a, b, []
        for side, chunk in ((-1, w[:words]), (1, w[-words:])):
            key = _letters(chunk)
            ya = se.at(f'{f}:{a}-{b}').split()
            if fuzz.partial_ratio(key, _letters(ya[:40] if side < 0 else ya[-40:])) >= 80:
                continue
            n, k, hecho, vecina = 0, (a - 1 if side < 0 else b + 1), None, None
            while 0 < k <= len(L) and n < maximum:
                other = [o for o in busy[f, k] if o != r['id']]
                if other:
                    # only the edge of ONE neighbour, which keeps something of its own
                    lo = C._LOCATION.match(current[other[0]])
                    ao, bo = int(lo.group(2)), int(lo.group(3))
                    if len(other) > 1 or (vecina not in (None, other[0])) or \
                            (side < 0 and not (ao < k <= bo < a)) or (side > 0 and not (b < ao <= k < bo)):
                        break
                    vecina = other[0]
                line = L[k - 1].replace('ṁ', 'ṃ').strip()
                if line:
                    # the paragraph opening another sutta: by its number or its opening formula
                    previous = L[k - 2].strip() if side > 0 and k > 1 else ''
                    if side > 0 and not previous and (re.match(r'^\d+\s', line) or _OPENING.search(line)):
                        break
                    if side < 0 and _CLOSING.search(line):
                        break
                n += 1
                if line:
                    # the VRI's extreme must fall in what is added, not in what it already carried
                    new = _letters(se.at(f'{f}:{k}-{a - 1}' if side < 0 else f'{f}:{b + 1}-{k}').split())
                    old = _letters(ya[:10] if side < 0 else ya[-10:])
                    text = new + old if side < 0 else old + new
                    al = fuzz.partial_ratio_alignment(key, text)
                    if al and al.score >= 85 and (al.dest_start < len(new) if side < 0
                                                  else al.dest_end > len(old)):
                        hecho = k
                        break
                k += side
            if hecho is not None:
                if vecina is not None and not any(vecina in busy[f, j] for j in
                                                  (range(hecho, a) if side < 0 else range(b + 1, hecho + 1))):
                    vecina = None
                if vecina is not None:
                    # the neighbour loses those lines: it must still pass the bar if it passed it
                    lo = C._LOCATION.match(current[vecina])
                    ao, bo = int(lo.group(2)), int(lo.group(3))
                    lv = f'{f}:{ao}-{hecho - 1}' if side < 0 else f'{f}:{hecho + 1}-{bo}'
                    rv = next(x2 for x2 in rows if x2['id'] == vecina)
                    tv = C._vri_text(rv)
                    av = C._shared_fraction(tv, se.at(current[vecina]))
                    if av >= C.BAR and C._shared_fraction(tv, se.at(lv)) < C.BAR:
                        continue
                    stolen.append((rv, lv, av, tv))
                if side < 0:
                    x = hecho
                else:
                    y = hecho
        if (x, y) == (a, b):
            continue
        l = f'{f}:{x}-{y}'
        nueva = C._shared_fraction(t, se.at(l))
        if nueva < before:
            continue
        for rv, lv, av, tv in stolen:
            out[rv['id']] = {'se_antes': out[rv['id']]['se_antes'] if rv['id'] in out else rv['se_loc'],
                             'se_loc': lv, 'caso': 'extremo (cede a la vecina)', 'comparte_antes': av,
                             'comparte': C._shared_fraction(tv, se.at(lv)),
                             'en_cuarentena_antes': out[rv['id']]['en_cuarentena_antes'] if rv['id'] in out
                             else _in_quarantine(rv)}
            current[rv['id']] = lv
            for j in range(1, len(L) + 1):
                busy[f, j].discard(rv['id'])
            for j in range(int(lv.split(':')[1].split('-')[0]), int(lv.split('-')[-1]) + 1):
                busy[f, j].add(rv['id'])
        for j in range(x, y + 1):
            busy[f, j].add(r['id'])
        current[r['id']] = l
        out[r['id']] = {'se_antes': out[r['id']]['se_antes'] if r['id'] in out else r['se_loc'], 'se_loc': l,
                        'caso': 'extremo', 'comparte_antes': before, 'comparte': nueva,
                        'en_cuarentena_antes': out[r['id']]['en_cuarentena_antes'] if r['id'] in out
                        else _in_quarantine(r)}


@functools.lru_cache(maxsize=None)
def _thai_paragraphs(f):
    """The Thai's paragraphs in `f`, as (first, last content line): each
    line `_open_paragraph` recognises opens one; the sutta's title ("ordinal + Xsuttaṃ", Sagāthāvagga) goes with
    the paragraph it heads, and vagga titles do not open."""
    L = _lines(f)
    n = len(L)
    abre = [k for k in range(2, n + 1) if L[k - 1].strip() and not _meta(L[k - 1]) and _open_paragraph(L, k, f)]
    start = []
    for k in abre:
        prev = [j for j in range(k - 1, max(1, k - 6), -1) if L[j - 1].strip() and not _meta(L[j - 1])]
        if start and prev and prev[0] == start[-1] and _SUTTA_TITLE.match(L[start[-1] - 1].strip()):
            continue
        start.append(k)
    P = []
    for i, x in enumerate(start):
        y = (start[i + 1] if i + 1 < len(start) else n + 1) - 1
        cont = [k for k in range(x, y + 1) if L[k - 1].strip() and not _meta(L[k - 1])]
        P.append((x, cont[-1]))
    return P


@functools.lru_cache(maxsize=None)
def _thai_letters(f, a, b):
    return _letters(se.at(f'{f}:{a}-{b}').split())


def _fit(rows, out, filled={}, margin=5, floor=80, only=None):
    """**fit** (2026-10-31): a span that neither starts nor ends at a paragraph edge is shifted a few
    lines (the zone SN 48.59–64: each row carries the end of its paragraph and the start of the next).
    The spans of whole paragraphs (up to four consecutive) overlapping at least half of the
    current one are tried, and the one most like the VRI passage **letter by letter** is taken (`rapidfuzz.ratio` without
    spaces: the two editions' spellings differ, `saṃyojanappahānāya` / `saññojanānaṁ
    pahānāya`, and vocabulary does not see them), with four conditions: ≥ `suelo`; `margen` points over the
    current one and over the best one not overlapping it; it starts with the first words of the VRI passage and
    ends with the last (`_vri_end`, within the first / last 12 of the span); and it resembles this
    row 3 points more than the previous and the next (formula twins: SN 56.66, matteyyā,
    fell into the paragraph of 56.67, petteyyā). The neighbour the new span overlaps is tried again, now
    between its neighbours' spans (SN 48.59 and 48.61). Only rows of one sutta; the verified one has
    to still pass the bar. Measured against fabricated shifts of 1 to 4 lines in 300 aligned
    rows (`fit_ground_truth`, seeds 1–3): 98, 97 and 93 come back; those going elsewhere are
    errors of the table (SN 22.106 carried 22.107, AN 4.240 4.239, SN 22.146 the end of 22.145,
    SN 14.30 the colophon of the previous vagga, AN 4.19 paragraph [18], SN 51.25 the end of 51.24) or
    the vagga title left out; none to other text."""
    from rapidfuzz import fuzz
    current = {r['id']: (out[r['id']]['se_loc'] if r['id'] in out else filled.get(r['id'], r['se_loc']))
              for r in rows}

    def V(r):
        return _letters((C._vri_text(r) or '').split())

    def neighboring(i):
        return [j for j in (i - 1, i + 1) if 0 <= j < len(rows) and rows[j]['book'] == rows[i]['book']]

    def location(i):
        m = C._LOCATION.match(current[rows[i]['id']] or '')
        return (m.group(1), int(m.group(2)), int(m.group(3))) if m else None

    def test(i, entre=None):
        r = rows[i]
        f, a, b = location(i)
        Vr = V(r)
        start, end = _vri_end(r, -1), _vri_end(r, 1)
        if not Vr or not (start or end):
            return None
        P = _thai_paragraphs(f)
        if entre:
            idx = [k for k, p in enumerate(P) if entre[0] <= p[0] and p[1] <= entre[1]]
            pairs = [(x, y) for x in idx for y in idx if x <= y <= x + 3]
        else:
            ia = max([k for k, p in enumerate(P) if p[0] <= a], default=0)
            ib = max([k for k, p in enumerate(P) if p[0] <= b], default=0)
            pairs = [(x, y) for x in range(max(0, ia - 2), min(len(P), ia + 3))
                     for y in range(x, min(len(P), x + 4)) if abs(y - ib) <= 2]
        candidate = []
        for x, y in pairs:
            c = (fuzz.ratio(Vr, _thai_letters(f, P[x][0], P[y][1])), P[x][0], P[y][1])
            if not entre and min(c[2], b) - max(c[1], a) + 1 < 0.5 * min(c[2] - c[1] + 1, b - a + 1):
                continue
            w = se.at(f'{f}:{c[1]}-{c[2]}').split()
            if start and fuzz.partial_ratio(start, _letters(w[:12])) < 85:
                continue
            if end and fuzz.partial_ratio(end, _letters(w[-12:])) < 85:
                continue
            if any(v and fuzz.ratio(v, _thai_letters(f, c[1], c[2])) + 3 > c[0]
                   for v in (V(rows[j]) for j in neighboring(i))):
                continue
            candidate.append(c)
        if not candidate:
            return None
        candidate.sort(reverse=True)
        best, cur = candidate[0], fuzz.ratio(Vr, _thai_letters(f, a, b))
        otro = next((c for c in candidate[1:] if c[2] < best[1] or c[1] > best[2]), None)
        if best[0] < floor or best[0] - cur < margin or (otro and best[0] - otro[0] < margin):
            return None
        return f'{f}:{best[1]}-{best[2]}'

    def put(i, l):
        r = rows[i]
        t = C._vri_text(r)
        before, nueva = C._shared_fraction(t, se.at(current[r['id']])), C._shared_fraction(t, se.at(l))
        if not _in_quarantine(r) and nueva < C.BAR:
            return False
        out[r['id']] = {'se_antes': out[r['id']]['se_antes'] if r['id'] in out else r['se_loc'], 'se_loc': l,
                        'caso': 'encaje', 'comparte_antes': before, 'comparte': nueva,
                        'en_cuarentena_antes': out[r['id']]['en_cuarentena_antes'] if r['id'] in out
                        else _in_quarantine(r)}
        current[r['id']] = l
        return True

    def serves(i):
        r = rows[i]
        return (r['book'] in BOOKS and r['id'] not in filled and '-' not in r['id'].rsplit('.', 1)[-1]
                and location(i))

    moved = []
    for i, r in enumerate(rows):
        if (only is not None and i != only) or not serves(i):
            continue
        f, a, b = location(i)
        L = _lines(f)
        if _open_paragraph(L, a, f) or _close_paragraph(L, b):
            continue
        l = test(i)
        if l and put(i, l):
            moved.append(i)
    for i in moved if only is None else ():
        f, a, b = location(i)
        for j in neighboring(i):
            if j in moved or not serves(j):
                continue
            g, x, y = location(j)
            if g != f or y < a or x > b:
                continue
            sides = [location(k) for k in neighboring(j)]
            if len(sides) < 2 or any(not z or z[0] != f for z in sides):
                continue
            (_, _, b1), (_, a2, _) = sorted(sides, key=lambda z: z[1])
            l = test(j, entre=(b1 + 1, a2 - 1))
            if l:
                put(j, l)


def fit_ground_truth(n=300, seed=1):
    """Fabricated shifts for `_fit`: n verified rows of one sutta whose span starts and
    ends at a paragraph edge, shifted d lines (1–4, at random in both directions) where it thus neither
    starts nor ends at an edge. It counts those that go back to their span, those that contain it, those that go to
    another place (with the case, to read it) and those not detected."""
    rng = random.Random(seed)
    rows = [dict(r) for r in csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t')]
    alignment = []
    for i, r in enumerate(rows):
        m = C._location(r)
        if (r['book'] not in BOOKS or not m or _in_quarantine(r) or '-' in r['id'].rsplit('.', 1)[-1]
                or m[2] - m[1] < 2):
            continue
        L = _lines(m[0])
        if _open_paragraph(L, m[1], m[0]) and _close_paragraph(L, m[2]):
            alignment.append(i)
    c, others = collections.Counter(), []
    for i in rng.sample(alignment, min(n, len(alignment))):
        f, a, b = C._location(rows[i])
        d = rng.choice([-1, 1]) * rng.randint(1, 4)
        L = _lines(f)
        if _open_paragraph(L, a + d, f) or _close_paragraph(L, b + d):
            c['el desplazado cae en borde (no cuenta)'] += 1
            continue
        test = [dict(r) for r in rows]
        test[i]['se_loc'] = f'{f}:{a + d}-{b + d}'
        out = {}
        _fit(test, out, only=i)
        l = C._LOCATION.match(out[test[i]['id']]['se_loc']) if test[i]['id'] in out else None
        if not l:
            c['no se detecta'] += 1
        elif (int(l.group(2)), int(l.group(3))) == (a, b):
            c['vuelve'] += 1
        elif int(l.group(2)) <= a and int(l.group(3)) >= b:
            c['lo contiene'] += 1
        else:
            c['a otro sitio'] += 1
            others.append((rows[i]['id'], f'{a}-{b}', out[test[i]['id']]['se_loc']))
    return dict(c), others


def extreme_ground_truth(n, seed=1):
    """`_ends` against fabricated truth: verified SN/AN rows have 1 to 6 lines
    with text removed from an edge (the true span is the table's) and it is seen whether it comes back exact, overshoots
    or stays short. Control: the row with its span, untouched."""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    ok = [i for i, r in enumerate(rows) if r['book'] in BOOKS and not _in_quarantine(r) and C._location(r)]
    c, bad = collections.Counter(), []
    for i in random.sample(ok, min(n, len(ok))):
        row_id = rows[i]['id']
        f, a, b = C._location(rows[i])
        o = {}
        _ends(rows, o, only={row_id})
        c['control: se mueve' if row_id in o else 'control: se queda'] += 1
        if row_id in o:
            bad.append(('control', row_id, f'{a}-{b}', o[row_id]['se_loc']))
            continue                                   # the table is already wrong there: it is no use as truth
        T = sorted(_lines_with_text(f, a, b))
        q = random.randint(1, 6)
        if len(T) <= q + 2:
            continue
        side = random.choice((-1, 1))
        x, y = (T[q], b) if side < 0 else (a, T[-q - 1])
        g = [dict(r) for r in rows]
        g[i]['se_loc'] = f'{f}:{x}-{y}'
        o = {}
        _ends(g, o, only={row_id})
        if row_id not in o:
            c['fabricado: no vuelve'] += 1
            continue
        m = C._LOCATION.match(o[row_id]['se_loc'])
        A = _lines_with_text(f, int(m.group(2)), int(m.group(3)))
        k = 'exacto' if A == set(T) else ('se pasa' if A > set(T) else
                                          ('le falta' if A < set(T) else 'otro borde'))
        c['fabricado: ' + k] += 1
        if k in ('se pasa', 'otro borde'):
            bad.append(('fabricado', row_id, f'{a}-{b}', f'{x}-{y}', o[row_id]['se_loc']))
    return c, bad


def vagga_ground_truth(seed=1):
    """`_by_vagga` against fabricated truth: in each paired vagga, the rows whose table
    span is already the one the in-order split gives them (there the table is the truth; at least 3 in the vagga)
    receive the span of the one 1–3 places after among them (the last ones, those of the first),
    and it is seen how many go back to their text, how many go to another and how many stay (comparing the
    lines with text). Control: the table untouched moves none of them."""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    current = {r['id']: r['se_loc'] for r in rows}

    def lin(l):
        m = C._LOCATION.match(l or '')
        return {(m.group(1), x) for x in _lines_with_text(m.group(1), int(m.group(2)),
                                                           int(m.group(3)))} if m else set()
    c, bad = collections.Counter(), []
    o = {}
    _by_vagga(rows, o)
    for candidate in _proposals_by_vagga(rows, current):
        ids = [r['id'] for r, l in candidate if current[r['id']] and lin(current[r['id']]) == lin(l)]
        if len(ids) < 3:
            continue
        c['control: se mueve' if any(i in o for i in ids) else 'control: se queda'] += len(ids)
        k = random.randint(1, min(3, len(ids) - 1))
        g = [dict(r) for r in rows]
        position = {r['id']: i for i, r in enumerate(g)}
        locations = [current[i] for i in ids]
        for j, i in enumerate(ids):
            g[position[i]]['se_loc'] = locations[(j + k) % len(ids)]
        o2 = {}
        _by_vagga(g, o2)
        for j, i in enumerate(ids):
            if i not in o2:
                c['fabricado: no vuelve'] += 1
            elif lin(o2[i]['se_loc']) == lin(current[i]):
                c['fabricado: vuelve a su texto'] += 1
            else:
                c['fabricado: va a otro'] += 1
                bad.append((i, locations[(j + k) % len(ids)], o2[i]['se_loc'], current[i]))
    return c, bad


def distinctive_ground_truth(n, seed=1):
    """Like `foreign_ground_truth`, for `_distinctive`: control (the row with its span does not move) and the row
    with another's span 1–3 away in the same file."""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    ok = [i for i, r in enumerate(rows) if r['book'] in BOOKS and not _in_quarantine(r) and C._location(r)]
    c, bad = collections.Counter(), []
    for i in random.sample(ok, min(n, len(ok))):
        row_id = rows[i]['id']
        o = {}
        _distinctive(rows, o, only={row_id})
        c['control: se mueve' if row_id in o else 'control: se queda'] += 1
        if row_id in o:
            bad.append(('control', row_id, rows[i]['se_loc'], o[row_id]['se_loc']))
        j = i + random.choice([-3, -2, -1, 1, 2, 3])
        f, a, b = C._location(rows[i])
        if not 0 <= j < len(rows) or not C._location(rows[j]) or C._location(rows[j])[0] != f:
            continue
        _, a2, b2 = C._location(rows[j])
        if a2 <= b and a <= b2:
            continue
        if _vri_shared_fraction(rows[i]['cst_ref'], rows[i]['page_myanmar'], rows[j]['se_loc']) < C.BAR:
            c['fabricado: no pasa la barra (lo ve «ajeno»)'] += 1
            continue
        g = [dict(r) for r in rows]
        g[i]['se_loc'] = rows[j]['se_loc']
        o = {}
        _distinctive(g, o, only={row_id})
        if row_id not in o:
            c['fabricado: no se detecta'] += 1
            continue
        m = C._LOCATION.match(o[row_id]['se_loc'])
        T, A = _lines_with_text(f, a, b), _lines_with_text(f, int(m.group(2)), int(m.group(3)))
        if len(T & A) / len(A) >= 0.5:
            c['fabricado: vuelve a su texto'] += 1
        elif len(T & A) / len(T) >= 0.5:
            c['fabricado: vuelve a un tramo que contiene el suyo'] += 1
        else:
            c['fabricado: va a otro texto'] += 1
            bad.append(('fabricado', row_id, f'{a}-{b}', o[row_id]['se_loc']))
    return c, bad


def ground_truth(n, seed=1):
    """Verified SN/AN rows: the span is erased and searched for among their verified neighbours."""
    random.seed(seed)
    rows = list(csv.DictReader(open(C.TABLE, encoding='utf-8'), delimiter='\t'))
    ok = [i for i, r in enumerate(rows) if r['book'] in BOOKS and not _in_quarantine(r) and C._location(r)]
    position = {i: j for j, i in enumerate(ok)}
    c, bad = collections.Counter(), []
    for i in random.sample(ok, min(n, len(ok))):
        j = position[i]
        if j == 0 or j + 1 >= len(ok):
            continue
        p, q = ok[j - 1], ok[j + 1]
        if len({C._location(rows[x])[0] for x in (p, i, q)}) != 1:
            continue
        f = C._location(rows[i])[0]
        V = frozenset(C._vocabulary(C._vri_text(rows[i]) or ''))
        if len(V) < 5:
            continue
        result, _ = choose(V, f, C._location(rows[p])[2] + 1, C._location(rows[q])[1] - 1)
        if result is None:
            c['rechazada'] += 1; continue
        L = _lines(f)
        _, ta, tb = C._location(rows[i])
        T = {m for m in range(ta, tb + 1) if L[m - 1].strip()}
        A = {m for m in range(result[0], result[1] + 1) if L[m - 1].strip()}
        rec, pre = len(T & A) / len(T), len(T & A) / len(A)
        if pre < 0.5:
            c['otro texto'] += 1; bad.append((rows[i]['id'], f'{ta}-{tb}', f'{result[0]}-{result[1]}'))
        elif rec < 0.5:
            c['dentro, pero corta'] += 1
        elif rec >= 0.9 and pre >= 0.9:
            c['igual'] += 1
        elif rec >= 0.9:
            c['entera, con sobra'] += 1
        else:
            c['le falta un trozo'] += 1
    return c, bad


COLUMNS = ('id', 'causa', 'se_loc', 'comparte_ahora', 'propuesta', 'comparte', 'dice', 'segunda',
            'region', 'vecinas')


if __name__ == '__main__':
    if '--verdad-extremo' in sys.argv:
        c, m = extreme_ground_truth(int(sys.argv[sys.argv.index('--verdad-extremo') + 1]))
        print(dict(c))
        for x in m:
            print(' ', x)
        sys.exit()
    if '--verdad-encaje' in sys.argv:
        k = sys.argv.index('--verdad-encaje')
        seed = int(sys.argv[k + 2]) if len(sys.argv) > k + 2 else 1
        c, m = fit_ground_truth(int(sys.argv[k + 1]), seed)
        print(c)
        for x in m:
            print(' ', x)
        sys.exit()
    if '--verdad-parrafo' in sys.argv:
        c, m = paragraph_ground_truth(int(sys.argv[sys.argv.index('--verdad-parrafo') + 1]))
        print(dict(c))
        for x in m[:30]:
            print(' ', x)
        sys.exit()
    if '--verdad-borde' in sys.argv:
        c, m = edge_ground_truth(int(sys.argv[sys.argv.index('--verdad-borde') + 1]))
        print(dict(c))
        for x in m[:30]:
            print(' ', x)
        sys.exit()
    if '--verdad-frontera' in sys.argv:
        c, m = border_ground_truth(int(sys.argv[sys.argv.index('--verdad-frontera') + 1]))
        print(dict(c))
        for x in m:
            print(' ', x)
        sys.exit()
    if '--verdad-vagga' in sys.argv:
        c, m = vagga_ground_truth()
        print(dict(c))
        for x in m:
            print(' ', x)
        sys.exit()
    if '--verdad-distintivo' in sys.argv:
        c, m = distinctive_ground_truth(int(sys.argv[sys.argv.index('--verdad-distintivo') + 1]))
        print(dict(c))
        for x in m:
            print(' ', x)
        sys.exit()
    if '--verdad-ajeno' in sys.argv:
        c, m = foreign_ground_truth(int(sys.argv[sys.argv.index('--verdad-ajeno') + 1]))
        print(dict(c))
        for x in m:
            print(' ', x)
        sys.exit()
    if '--verdad' in sys.argv:
        c, m = ground_truth(int(sys.argv[sys.argv.index('--verdad') + 1]))
        print(dict(c))
        for x in m:
            print('  otro texto:', x)
        sys.exit()
    rev = review()
    with open(REVISION, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, delimiter='\t')
        w.writerow(COLUMNS)
        for e in rev:
            w.writerow(['; '.join(e[k]) if k == 'vecinas' and k in e else e.get(k, '') for k in COLUMNS])
    k = layer(rev)
    with open(LAYER, 'w', encoding='utf-8') as fh:
        json.dump(k, fh, ensure_ascii=False, indent=1)
    tr = spans(rev)
    with open(SPANS, 'w', encoding='utf-8') as fh:
        json.dump(tr, fh, ensure_ascii=False, indent=1)
    print(len(tr['filas']), 'tramos corregidos →', SPANS, dict(collections.Counter(d['caso'] for d in tr['filas'].values())))
    for cause, n in collections.Counter(e['causa'].split(' (')[0] for e in rev).most_common():
        print(f'{n:4}  {cause}')
    print(len(k['filas']), 'filas →', LAYER)
