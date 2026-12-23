"""verify_ce — does Cᵉ's printed page bear out a reading the collation set aside?

Jorge, 2026-12-09: «lo que muestre Ee, debe mostrar Ce»; «es copiar lógica y procedimiento según
sea posible»; and of the printed page as one more route: «Hazlo». It is the validator of Eᵉ
(`ee_validators`: its validator 1, `variant`) on the pages of Cᵉ: the same question, the same
verdicts, the same deterministic check (`locate`, `order`) and the same file of confirmations
(`CONFIRMED`), which the collation and the verification read by edition (`collated.PRINTED_PAGE`,
`verify.PRINTED_PAGE`). Three things come from elsewhere than in Eᵉ:

- the reading: from the note's card (`Ce:variant`) or from the unreliable reading the note
  already carries (`<rdg wit="Ce" … unreliable="true"/>`, `unknown.UNRELIABLE`);
- the page: every note of Eᵉ has the VRI's P mark, no note of Cᵉ has one. Cᵉ takes the page the
  collation gives the lemma on (`paginas`, kept beside the reading in the record of the XML:
  `apartan.pagina`, `file:page`) and reads it by that file and page, since one volume of the
  BJT can hold several files; a record written before 2026-12-09 keeps no page, and the unit
  is composed again for it;
- the books: none is left out (`ee_validators.out_of_scope` names those of Eᵉ).

Reads only: nothing here changes what is published. With `--confirmadas`, the `validada`
readings that the collation set aside for their score or because one route alone rebuilt them
enter `CONFIRMED` beside those of Eᵉ: the collation lets them in (`collated.PRINTED_PAGE`), and
the verification counts the printed page as one more route (`verify.PRINTED_PAGE`). Not
`validada-inicio`, not the ones no route rebuilt, nor the deliberate set-asides (spelling,
structure, foreign letters).

    python -m foureditions.verification.verify_ce [--out PATH] [--sidecar PATH] [--xml DIR]
                                                  [--workers N] [--unidades U …] [--confirmadas]
"""
from __future__ import annotations

import collections
import functools
import html
import io
import json
import os
import re
import sys
from pathlib import Path

from foureditions.config.runtime import workspace_root
from foureditions.verification.ee_validators import (CONFIRMED, NEAR, SIDE, _ADMISSIBLE, _attribute,
                                                     _claims, _letters, _same, _UNIT, finished,
                                                     locate, order)

#: the edition read, as the card, the record and `CONFIRMED` name it
EDITION = 'Ce'
SIGLUM = 'Cᵉ'
CATEGORIES = ('variant',)
OUT = ('informes', 'ce-validador-variant.json')
_RDG = re.compile(r'<rdg ([^>]*/>)')
_DESCRIPTION = ('Validador 1 de Cᵉ (`verify_ce`): qué trae la página de Cᵉ donde la ficha dice '
                'Ce:variant o la nota lleva una lectura no fiable de Cᵉ. Solo lectura.')
_CONFIRMED_DESCRIPTION = ('Lecturas de Eᵉ (`ee_validators`) y de Cᵉ (`verify_ce`) que el cotejo '
                          'apartó (por puntaje o por un solo camino) y que su página impresa trae '
                          'en su sitio, con comprobación determinista. El cotejo las deja entrar y '
                          'la verificación cuenta la página como un camino más.')


def _inside(path: str, folder: Path, what: str) -> Path:
    """`path` resolved, if it lies inside `folder`; nothing is read or written outside it."""
    target = Path(path).resolve()
    if not target.is_relative_to(folder.resolve()):
        raise SystemExit(f'{what} must be inside {folder}')
    return target


def population(xml_dir: str, sidecar: dict, category: str = 'variant') -> list:
    """The notes whose card says `Ce:<category>` (with or without `-like-`) or that carry an
    unreliable reading of Cᵉ: file, unit, note number, its record key, lemma, the set-aside
    reading with where it was kept, and the page the collation gives the lemma on (`file:page`)."""
    rows = []
    for fname in sorted(os.listdir(xml_dir)):
        if not fname.endswith('.mul.xml'):
            continue
        with open(os.path.join(xml_dir, fname), 'rb') as fh:
            raw = io.StringIO(fh.read().decode('utf-16'), newline=None).read()
        unit = ''
        for m in _UNIT.finditer(raw):
            if m.group(1):
                unit = m.group(1)
                continue
            a, body = m.group(2), m.group(3)
            card = dict(x.split(':', 1) for x in _attribute(a, 'unknown').split() if ':' in x)
            unrel = next((html.unescape(_attribute(' ' + r.group(1), 'reading'))
                          for r in _RDG.finditer(body)
                          if f'wit="{EDITION}"' in r.group(1) and 'unreliable="true"' in r.group(1)
                          and ' reading="' in r.group(1)), '')
            if card.get(EDITION, '').split('-like-')[0] != category and not unrel:
                continue
            n = int(_attribute(a, 'n'))
            e = sidecar.get(f'{unit}|{n}') or {}
            kept = ((e.get('apartan') or {}).get(EDITION) or {})
            read = dict(x.split(':', 1) for x in _attribute(a, 'unknown-reading').split('|') if ':' in x)
            if (kept.get('que') or {}).get('lectura'):
                text, source = kept['que']['lectura'], 'apartada: ' + (kept.get('por') or '')
            elif unrel:
                text, source = unrel, 'no fiable en la nota (unreliable)'
            elif (e.get('callan_texto') or {}).get(EDITION):
                text, source = e['callan_texto'][EDITION], 'texto propio sin lectura (callan: otro)'
            elif read.get(EDITION):
                text, source = read[EDITION], 'leída en la página (unknown-reading)'
            else:
                text, source = '', 'sin texto guardado'
            lemma = re.search(r'<app lemma="([^"]*)"', body)
            place = re.search(r'<app\b[^>]*\bbase-position="(\d+)"', body)
            rows.append({'archivo': fname[:-len('.mul.xml')], 'unidad': unit, 'n': n, 'k': e.get('k'),
                         'posicion': int(place.group(1)) if place else None,
                         'lema': html.unescape(lemma.group(1)) if lemma else '', 'apartada': text,
                         'origen': source, 'pagina': kept.get('pagina') or ''})
    return rows


@functools.lru_cache(maxsize=32)
def _paginas(unit: str) -> dict:
    """`{record key: the page of the lemma in Cᵉ}` for a unit whose record beside the XML keeps
    no page (written since 2026-12-09): the unit is composed again, as `silence._unit_verdicts`
    does for the omissions."""
    from foureditions.apparatus import collated as C
    try:
        return {nt['_k']: (nt.get('paginas') or {}).get(EDITION)
                for nt in C.aparato(unit, review=False)['acta']['notas']}
    except Exception:                       # no collation for the unit: the page is not had
        return {}


def page_of(row: dict) -> str:
    """The page the collation gives the lemma of this note on, in Cᵉ (`file:page`), or ''."""
    return row.get('pagina') or _paginas(row['unidad']).get(row.get('k')) or ''


def site(row: dict) -> dict:
    """`classify` at the note's place on Cᵉ's page, and what `locate` needs: the page, the VRI
    words around the lemma, the engine's site (`hint`). `{'kind': NOT_FOUND, …}` when the note or
    its page cannot be had."""
    from foureditions.apparatus import collated as C, xml_notes
    from foureditions.verification import silence as S
    from foureditions.verification import verify as ve
    no = lambda why: {'kind': S.NOT_FOUND, 'reading': '', 'why': why}
    p = _claims(row['archivo']).get((row['unidad'], row['n']))
    if not p:
        return no('sin la nota del XML')
    lw = ve.words(row['lema'])
    W, wi = p['_W'], p['_wi']
    if not lw or [ve.letters(x) for x in W[wi - len(lw):wi]] != [ve.letters(x) for x in lw]:
        return no('el lema no casa con la VRI')
    cita = page_of(row)
    file, _, pag = cita.rpartition(':')
    ref = C.bjt_page(cita)
    if not (file and pag.isdigit() and ref):
        return no('sin página de Cᵉ')
    q = ve.Claim(dict(p))
    q.update(sigla=SIGLUM, edicion=EDITION, clausula=f'{SIGLUM} absent', texto=f'{SIGLUM} absent',
             clase='omisión', lectura=None, aparato=False, direccion={},
             referencias={**p['referencias'], EDITION: ref})
    t = xml_notes.page({'edicion': EDITION, 'nikaya': q['nikaya'], 'unidad': q['unidad'],
                        'referencias': {EDITION: ref}, 'cita_ce': file, 'aparato': False})
    page = '' if t.get('falta') else ' '.join(t.get(k) or '' for k in ('anterior', 'texto', 'siguiente'))
    if not page:
        return no('la página no se pudo leer')
    span, ia, ip = ve.tramo(q)
    n = len(lw)
    if ia < 1 or ip > len(span):
        return no('el lema no está en el tramo de la VRI')
    if S.TITLES and S.in_title(q, ' '.join(W[wi - n:wi])):
        return {'kind': S.TITLE, 'reading': '', 'why': 'título o colofón de la VRI', 'ref': cita}
    hint = S.hint_of(span, ia, ip, page)
    got = S.classify(W[max(0, wi - n - S.CONTEXT):wi - n], W[wi - n:wi], W[wi:wi + S.CONTEXT], page,
                     EDITION, hint, S.bounds_of(span, ia, ip, page))
    return {**got, 'ref': cita, 'hint': hint, 'page': page,
            'left': [S.canon(w) for w in W[max(0, wi - n - SIDE):wi - n]],
            'right': [S.canon(w) for w in W[wi:wi + SIDE]]}


def validate_variant(row: dict) -> dict:
    """Validator 1 for one note, as `ee_validators.validate_variant`, on the page of Cᵉ."""
    from foureditions.verification import silence as S
    s = site(row)
    kind, read, said = s['kind'], s.get('reading') or '', row['apartada']
    out = {**row, 'testigo': EDITION, 'pagina': kind, 'pagina_lee': read, 'por_pagina': s.get('why', ''),
           'ref': s.get('ref', '')}
    if kind == S.OTHER:
        if not said:
            verdict = 'leída'
        elif _same(read, said):
            verdict = 'validada'
        elif _same(read, ' '.join(t for t, _ in S.tokens(said)[:len(S.tokens(read))])):
            verdict = 'validada-inicio'
        else:
            verdict = 'otra'
    elif kind == S.HAS:
        verdict = ('grafía' if said and _same(said, row['lema']) else 'base' if not said else 'base-contra')
    else:
        verdict = {S.ABBREVIATES: 'abrevia', S.TITLE: 'título', S.OMITS: 'omite'}.get(kind, 'sin sitio')
    out['veredicto'] = verdict
    if verdict in ('validada', 'validada-inicio'):
        lett = _letters(s['page'])
        places = locate(lett, s['left'], _letters(read), s['right'])
        if not places:
            # one neighbour on each side when two do not stand tal cual (a neighbour's spelling or
            # sandhi): still the reading between its two nearest VRI words, on word boundaries
            places = locate(lett, s['left'][-1:], _letters(read), s['right'][:1])
            out['vecinas'] = 1
        for side, left, right in (('izquierda', s['left'][-1:], []), ('derecha', [], s['right'][:1])):
            if places:
                break
            # the variant reaches a neighbour on one side: the reading against the other side's
            # neighbour alone
            places = locate(lett, left, _letters(read), right)
            out['vecinas'] = side
        out['lugares'] = places
        out['motor'] = s.get('hint')
        if len(places) != 1:
            out['comprobacion'] = 'el texto con sus vecinas no está una sola vez en la página' \
                if places else 'el texto con sus vecinas no está tal cual en la página'
        elif s.get('hint') is None or abs(places[0] - s['hint']) > NEAR:
            out['comprobacion'] = 'lejos del sitio que da el alineamiento del motor'
        else:
            out['comprobacion'] = ''
            out['lugar'] = places[0]
    return out


def confirmed(rows: list) -> list:
    """The rows of `CONFIRMED` for Cᵉ: `validada`, set aside for their score or one route alone."""
    return [{'nota': f"{r['unidad']}|{r['n']}", 'unidad': r['unidad'], 'n': r['n'], 'k': r.get('k'),
             'posicion': r['posicion'], 'testigo': EDITION, 'lema': r['lema'], 'lectura': r['apartada'], 'pagina_lee': r['pagina_lee'],
             'ref': r['ref'], 'por': r['origen'][len('apartada: '):]}
            for r in rows if r['veredicto'] == 'validada' and _ADMISSIBLE.match(r['origen'])
            and r.get('posicion') is not None]


def _file_job(rows: list) -> list:
    out = []
    for r in rows:
        try:
            out.append(validate_variant(r))
        except Exception as e:             # one bad page does not stop the file
            out.append({**r, 'testigo': EDITION, 'pagina': 'NOT_FOUND', 'pagina_lee': '',
                        'por_pagina': f'error: {e!r}'[:200], 'ref': '', 'veredicto': 'sin sitio'})
    return out


def validate(rows: list, workers: int = 3) -> list:
    """The validated rows, in file, unit and note order, after the order check."""
    by = collections.defaultdict(list)
    for r in rows:
        by[r['archivo']].append(r)
    jobs = sorted(by.values(), key=len, reverse=True)
    import multiprocessing
    out = []
    with multiprocessing.get_context('fork').Pool(min(workers, max(1, len(jobs)))) as pool:
        for k, rs in enumerate(pool.imap_unordered(_file_job, jobs), 1):
            out += rs
            print(f'{k}/{len(jobs)} archivos · {len(out)} notas', file=sys.stderr, flush=True)
    order(out)
    return finished(sorted(out, key=lambda r: (r['archivo'], r['unidad'], r['n'])))


def write_report(out: list, to: str) -> Path:
    """The report of the validated rows, in `to` (a file inside the project)."""
    report = _inside(to, Path(workspace_root()), 'the report')
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open('w', encoding='utf-8') as fh:
        json.dump({'descripcion': _DESCRIPTION, 'notas': out}, fh, ensure_ascii=False, indent=1)
    return report


def write_confirmed(out: list) -> tuple:
    """Rewrite the Cᵉ rows of `CONFIRMED` with the readings validated now, keeping every row of
    the other editions and those of Cᵉ no longer set aside (a reading the page confirmed before
    and that entered since is not among today's notes: without its row the next collation would set
    it aside again). `(path, rows of Cᵉ, rows kept)`."""
    from foureditions.config.runtime import project_path
    target = _inside(project_path(*CONFIRMED.split(os.sep)),
                     Path(workspace_root()) / 'editorial' / 'cotejo', 'the confirmations')
    old = []
    if target.exists():
        with target.open(encoding='utf-8') as fh:
            old = json.load(fh).get('lecturas') or []
    seen = {(r['unidad'], r['posicion']) for r in out if r.get('posicion') is not None}
    kept = [x for x in old if x.get('testigo') != EDITION or (x.get('unidad'), x.get('posicion')) not in seen]
    rows = confirmed(out)
    with target.open('w', encoding='utf-8') as fh:
        json.dump({'descripcion': _CONFIRMED_DESCRIPTION, 'lecturas': kept + rows}, fh,
                  ensure_ascii=False, indent=1)
    return target, rows, kept


def run(xml_dir: str, sidecar: str, out_path: str, workers: int = 3, only: list = None,
        confirm: bool = False) -> list:
    """Validate every note of the population (`only`: of these units) and write the report; with
    `confirm`, `CONFIRMED` too. Returns the validated rows."""
    record = _inside(sidecar, Path(workspace_root()), 'the record of the XML')
    with record.open(encoding='utf-8') as fh:
        side = json.load(fh)
    rows = population(xml_dir, side)
    if only:
        rows = [r for r in rows if r['unidad'] in set(only)]
    out = validate(rows, workers)
    report = write_report(out, out_path)
    print(report, len(out), dict(collections.Counter(r['veredicto'] for r in out).most_common()))
    if confirm:
        path, rows, kept = write_confirmed(out)
        print(path, f'{EDITION}: {len(rows)} · kept of the other editions: {len(kept)}')
    return out


def main(argv: list = None) -> None:
    import argparse
    from foureditions.apparatus import collated as C
    from foureditions.config.runtime import output_path
    ap = argparse.ArgumentParser(prog='python -m foureditions.verification.verify_ce')
    ap.add_argument('--out', default=output_path(*OUT))
    ap.add_argument('--sidecar', default=C.XML_NOTES)
    ap.add_argument('--xml', default=output_path('tipitaka-collated'))
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--unidades', nargs='+', help='only the notes of these units')
    ap.add_argument('--confirmadas', action='store_true',
                    help=f'write the readings of Cᵉ the page confirmed into {CONFIRMED}, '
                         'keeping those of the other editions, for the collation')
    a = ap.parse_args(argv)
    run(a.xml, a.sidecar, a.out, a.workers, a.unidades, a.confirmadas)


if __name__ == '__main__':
    main()
