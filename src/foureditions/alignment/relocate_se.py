#!/usr/bin/env python3
"""relocaliza_se — where a quarantined unit really is in the Thai edition.

    python3 relocaliza_se.py          # writes revision-se/candidatas.json
    python3 relocaliza_se.py --capa   # writes revision-se/localizaciones.json with what was approved

Why it exists (Jorge, 2026-10-15): SN 35.10 is in quarantine because the Thai
index (`thai-tipitaka.xlsx`, made in another project, not edited) gives it the page
right and the lines wrong —a single line, which is the opening of another sutta—: compared
with that line the vocabulary shares 0.12 with the VRI; with its real text, 0.97.
Measured on the 319 quarantined rows of the four nikāyas with a Thai
locator: in 104 some neighbouring paragraph passes the quarantine's bar, and 66 have a
locator of ONE line (against 2 of the 2,768 that passed).

**This proposes, it does not decide.** For each row it looks at the Thai `[n]` paragraphs
neighbouring what the index cites and measures them with the same yardstick as the quarantine
(`build_foureditions._casan`: half the VRI's vocabulary, words of more than
three letters). In formulaic text that misleads —of the rows that passed, 33.9 %
also have a neighbour that would pass—, so each proposal goes with its signals for
whoever reviews it: whether it is the only neighbour that passes, whether it closes with the same ordinal as
the VRI (`dasamaṃ`), whether another row claims the same paragraph. Jorge decides it in the
review tool (`revisa_se.py`, page `/localizaciones` of the `revisa_pts.py` service);
`--capa` writes only what was approved, and it is the only thing `build_foureditions.py` would read.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import datetime
import json
import os
import re
import sys

ROOT = workspace_root()
FOLDER = project_path('revision-se')
CANDIDATES = os.path.join(FOLDER, 'candidatas.json')
LAYER = os.path.join(FOLDER, 'localizaciones.json')
DECISIONS = project_path('revision-se', 'decisiones.json')     # `revisa_se.py`
THRESHOLD = 0.5            # the quarantine's bar (`build_foureditions._casan`)
NEIGHBORS = 12            # `[n]` paragraphs on each side of what is cited
NIKAYAS = ('DN', 'MN', 'SN', 'AN')


def vocabulary(t: str) -> set:
    """The vocabulary as the quarantine measures it (`build_foureditions._vocabulary`)."""
    t = re.sub(r'[^\w\s]', ' ', t.replace('ṁ', 'ṃ').lower())
    return {w for w in t.split() if len(w) > 3}


def shared_fraction(a: set, b: set) -> float:
    return len(a & b) / len(a) if len(a) >= 5 and len(b) >= 5 else 0.0


_ORDINAL = re.compile(r'(?:^|[\s.;])([^\W\d_]+(?:maṃ|yaṃ|tthaṃ|ṭṭhaṃ))\s*[.;]?\s*$')


def ordinal(t: str) -> str:
    """The ordinal with which the sutta closes (`dasamaṃ`), or ''. In the VRI the paragraph
    carries behind it the next one's title: what goes before it is looked at."""
    t = t.replace('ṁ', 'ṃ').lower()
    t = re.sub(r'\s\d+\.\s[^\s.]+(?:suttaṃ|vaggo)\s*$', '', t.strip())
    m = _ORDINAL.search(t)
    return m.group(1) if m else ''


_LINES = {}


def lineas(file: str) -> list:
    """The raw lines of the Thai file, through its module (`se.lines_of`): only
    to show them and to find the `[n]` paragraphs. What is MEASURED goes through `texto`."""
    if file not in _LINES:
        pass  # Package imports do not depend on the workspace directory.
        from foureditions.sources import se as se
        _LINES[file] = list(se.lines_of(f'{file}:1-100000000'))
    return _LINES[file]


_BLOCKS = {}


def blocks(file: str) -> list:
    """`(first, last)` of each `[n]` paragraph, in lines from 1."""
    if file not in _BLOCKS:
        L = lineas(file)
        start = [i + 1 for i, l in enumerate(L) if re.match(r'\s*\[\d+\]', l)]
        _BLOCKS[file] = [(a, (start[k + 1] - 1) if k + 1 < len(start) else len(L))
                             for k, a in enumerate(start)]
    return _BLOCKS[file]


def texto(file: str, a: int, b: int) -> str:
    """The text of some lines, normalised by `se.at`: the same door through which the
    quarantine (`build_foureditions._verificada`) reads the Thai, to measure the same way."""
    pass  # Package imports do not depend on the workspace directory.
    from foureditions.sources import se as se
    return se.at(f'{file}:{a}-{b}')


_PLAIN = str.maketrans('āīū', 'aiu')


def plain(w: str) -> str:
    """The word without vowel length, to recognise the own word."""
    return w.translate(_PLAIN)


BEFORE = {}      # the proposals of the previous time, by row (loaded by `main`)


def candidates() -> list:
    pass  # Package imports do not depend on the workspace directory.
    from foureditions.sources import vri as vri
    with open(project_path('foureditions.json'), encoding='utf-8') as fh:
        U = json.load(fh)
    out = []
    for u in U:
        # **Those that already left quarantine through the layer are still here**, with the lines
        # the index gave them: otherwise, on redoing the proposals they disappeared, and with
        # them the layer (2026-10-15: it happened, and was restored from the copy)
        relocated = 'se:relocalizada' in (u.get('flags') or [])
        if u['id'].split()[0] not in NIKAYAS or not (
                'quarantine' in (u.get('flags') or []) or relocated):
            continue
        cst, se = u.get('cst') or {}, dict(u.get('se') or {})
        if relocated:
            if u['id'] not in BEFORE:
                continue
            se['lines'] = BEFORE[u['id']]['lineas_indice']
        if not cst.get('paragraph') or not se.get('lines') or not se.get('file'):
            continue
        try:
            p = vri.paragraph(cst['file'], cst['paragraph'],
                              page=((cst.get('pages') or {}).get('myanmar') or {}).get('page'))
        except Exception:
            p = None
        if not p or not p.text or len(vocabulary(p.text)) < 5:
            continue
        a = vocabulary(p.text)
        x, y = (int(v) for v in se['lines'].split('-'))
        citado = shared_fraction(a, vocabulary(texto(se['file'], x, y)))
        if citado >= THRESHOLD and u['id'] not in BEFORE:
            continue                         # what is cited already passes: it is not this
        B = blocks(se['file'])
        if not B:
            continue
        k0 = min(range(len(B)), key=lambda k: abs(B[k][0] - x))
        zone = list(range(max(0, k0 - NEIGHBORS), min(len(B), k0 + NEIGHBORS + 1)))
        vocabularies = {k: vocabulary(texto(se['file'], *B[k])) for k in zone}
        af = {plain(w) for w in a}
        candidates = []
        for k in zone:
            s, e = B[k]
            t = texto(se['file'], s, e)
            # **the own word** (Jorge, in his notes on the SN 56 series: "pay
            # attention to adinnādānā"): the VRI word this paragraph carries and no
            # other of the zone. In a series of formulas it is the only thing that distinguishes a
            # sutta from the one beside it (against only three neighbours, `paṭiviratā` came out
            # «own» of the first of the series). Without vowel length (`itthi-`/`itthī-`)
            others = {plain(w) for j in zone if j != k for w in vocabularies[j]}
            propias = sorted(w for w in vocabularies[k] if plain(w) in af and plain(w) not in others)
            candidates.append({'lineas': f'{s}-{e}', 'comparte': round(shared_fraction(a, vocabularies[k]), 2),
                          'ordinal': ordinal(t), 'propias': propias})
        ov = ordinal(p.text)
        pasan = [c for c in candidates if c['comparte'] >= THRESHOLD]
        if not pasan and u['id'] not in BEFORE:
            continue
        # it is chosen by the VRI's ordinal; if not, by the own words; if not,
        # by the vocabulary. Those not passing the bar only if none passes it (rows
        # already answered, which cannot disappear from the review)
        base = pasan or [c for c in candidates if c['comparte'] > 0]
        if not base:
            continue
        con_ordinal = [c for c in base if ov and c['ordinal'] == ov]
        order = sorted(base, key=lambda c: (not (ov and c['ordinal'] == ov), -len(c['propias']),
                                            -c['comparte']))
        best = order[0]
        caso = {
            'id': u['id'], 'archivo_se': se['file'], 'lineas_indice': se['lines'],
            'comparte_indice': round(citado, 2), 'una_linea': x == y,
            'archivo_vri': cst['file'], 'parrafo_vri': cst['paragraph'],
            'ordinal_vri': ov, 'propuesta': best['lineas'], 'comparte': best['comparte'],
            'ordinal_se': best['ordinal'], 'palabras_propias': best['propias'][:8],
            'mismo_ordinal': bool(ov) and ov == best['ordinal'],
            'pasa': best['comparte'] >= THRESHOLD,
            'unica': len(pasan) == 1,
            'unica_con_su_ordinal': len(con_ordinal) == 1,
            'otras_que_pasan': [c['lineas'] for c in pasan if c is not best][:3],
        }
        before = BEFORE.get(u['id'])
        if before and before['propuesta'] != caso['propuesta']:
            caso['propuesta_antes'] = before['propuesta']
        out.append(caso)
    # the same paragraph proposed for two rows: they cannot both be
    uses = collections.Counter((c['archivo_se'], c['propuesta']) for c in out)
    for c in out:
        c['reclamada_por_otra'] = uses[(c['archivo_se'], c['propuesta'])] > 1
        # strong: it closes with its ordinal, it is the only neighbour that passes with that ordinal and
        # no other row claims it. It is not a verdict: it orders the review
        # (the own word does not enter: outside formula series almost any
        # paragraph carries words its neighbours lack —140 of 160 have one—)
        c['fuerte'] = c['pasa'] and c['mismo_ordinal'] and c['unica_con_su_ordinal'] \
            and not c['reclamada_por_otra']
    return out


def _contracted(d: dict) -> bool:
    """Did Jorge leave this answer with the note that the Thai carries it contracted?"""
    return 'contra' in (d.get('nota') or '').lower()


def layer() -> int:
    """Writes the layer with what Jorge approved in the tool."""
    with open(CANDIDATES, encoding='utf-8') as fh:
        candidates = {c['id']: c for c in json.load(fh)['casos']}
    decision = {}
    if os.path.exists(DECISIONS):
        with open(DECISIONS, encoding='utf-8') as fh:
            decision = json.load(fh)['decisiones']
    out = {}
    lost = sorted(k for k, d in decision.items() if k not in candidates
                      and d.get('estado') in ('coincide', 'difiere'))
    if lost:
        raise SystemExit(f'{len(lost)} respuestas aprobadas sin su propuesta en {CANDIDATES} '
                         f'({lost[:5]}…): no se reescribe la capa, para no vaciarla')
    for k, d in decision.items():
        c = candidates.get(k)
        if not c:
            continue
        if d.get('estado') == 'coincide' or (d.get('estado') == 'dudoso' and _contracted(d)):
            lin = c['propuesta']
        elif d.get('estado') == 'difiere' and re.fullmatch(r'\d+-\d+', d.get('libro') or ''):
            lin = d['libro']
        else:
            continue
        out[c['id']] = {'archivo': c['archivo_se'], 'lineas': lin, 'antes': c['lineas_indice'],
                        'aprobada_por': 'Jorge', 'fecha': d.get('fecha', '')}
        if _contracted(d):
            out[c['id']]['contraida'] = True
    # **What was chosen is checked again here** (Jorge: "I can err"): it passes the bar
    # of the quarantine with the VRI and does not overlap another row's; if not, it is set aside
    from foureditions.web import review_se
    warnings = {}
    for id_ in list(out):
        q = review_se.check(id_, out[id_]['lineas'], decision)
        # **The contracted** (Jorge, 2026-10-16: "the doubtful ones are not so doubtful",
        # note «contraído»): the unit is there, but the Thai abbreviates it, so
        # it cannot pass the vocabulary bar and its stretch may be that of
        # another row. It enters anyway; only the same VRI paragraph stops it. It stays
        # in quarantine: the bar is not touched.
        if out[id_].get('contraida') and not q.get('misma_vri'):
            out[id_]['comparte'] = q['comparte']
            continue
        if q['bloquea']:
            warnings[id_] = q
            del out[id_]
        else:
            out[id_]['comparte'] = q['comparte']
    datum = {'que_es': ('Localizaciones de la edición tailandesa corregidas a mano: el índice '
                       '(`thai-tipitaka.xlsx`) da unas líneas que no son las de la unidad. Solo lo que '
                       'Jorge aprobó en la herramienta de revisión. Hecho por `relocaliza_se.py --capa`.'),
            'hecho': datetime.datetime.now().isoformat(timespec='seconds'),
            'localizaciones': dict(sorted(out.items())),
            'apartadas_por_la_comprobacion': dict(sorted(warnings.items()))}
    os.makedirs(FOLDER, exist_ok=True)
    with open(LAYER, 'w', encoding='utf-8') as fh:
        json.dump(datum, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    print(f'{len(out)} localizaciones aprobadas → {os.path.relpath(LAYER, ROOT)}; '
          f'{len(warnings)} apartadas por la comprobación (no pasan la barra o chocan con otra respuesta)')
    return 0


def main(argv: list) -> int:
    if '--capa' in argv:
        return layer()
    if os.path.exists(CANDIDATES):
        with open(CANDIDATES, encoding='utf-8') as fh:
            BEFORE.update({c['id']: c for c in json.load(fh)['casos']})
    cs = candidates()
    lost = sorted(set(BEFORE) - {c['id'] for c in cs})
    if lost:
        print('aviso: filas que estaban y ya no salen:', lost)
    os.makedirs(FOLDER, exist_ok=True)
    with open(CANDIDATES, 'w', encoding='utf-8') as fh:
        json.dump({'que_es': ('Filas en cuarentena de los cuatro nikāyas cuya unidad parece estar en '
                              'otras líneas del texto tailandés que las del índice. Propuestas para '
                              'revisar, no decisiones. Hecho por `relocaliza_se.py`.'),
                   'hecho': datetime.datetime.now().isoformat(timespec='seconds'),
                   'casos': cs}, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    c = collections.Counter()
    for x in cs:
        c['propuestas'] += 1
        for k in ('fuerte', 'unica', 'mismo_ordinal', 'unica_con_su_ordinal', 'reclamada_por_otra', 'una_linea',
                  'pasa'):
            c[k] += x[k]
        c['con palabras propias'] += bool(x['palabras_propias'])
        c['propuesta cambiada'] += 'propuesta_antes' in x
    print(f'{len(cs)} propuestas → {os.path.relpath(CANDIDATES, ROOT)}', dict(c))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
