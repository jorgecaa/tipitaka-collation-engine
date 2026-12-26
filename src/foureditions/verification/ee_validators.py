# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""ee_validators — does Eᵉ's printed page bear out what a note's card says of Eᵉ?

Jorge, 2026-12-08: «el objetivo es que estén todas las entradas presentes y validadas para Ee»;
«mi idea es crear un validador para cada categoría». The card (`unknown`, `apparatus/unknown.py`)
gives a cause for every edition a note does not cite; for Eᵉ (Yamaka, the Paṭṭhāna without a PTS
page and the Cūḷaniddesa left out) that was ~23,000 notes on 2026-12-08. Each category asks the
page a different question; all share the reading of the page at the note's place
(`silence.classify`: anchors around the lemma, word alignment) and a deterministic check of that
place (`locate`, `order`).

**Validator 1, `variant`** («lee otra cosa, y la lectura se apartó»; 5,985 notes): the page's
words at the place, against the reading the collation composed and set aside (`apartan`, or the
text it kept, `callan_texto`, or the page text already read, `unknown-reading`):

    validada          the page has the set-aside reading (spelling aside)
    validada-inicio   the page's words at the lemma are the reading's first words
    grafía            the page has the lemma, and the set-aside reading was the lemma, spelled otherwise
    base              the page has the lemma; nothing was set aside to compare (no text)
    base-contra       the page has the lemma, against another reading the collation composed
    otra              the page has other words: given in `pagina_lee` (a Pāli judgment: Jorge's)
    leída             the page's words where nothing was kept to compare
    abrevia | título | omite | sin sitio    what `classify` says there instead

**The deterministic check** of a `validada`: the VRI's two words on each side with the reading
between them (failing that, one on each side; failing that, the one on one side only, where the
variant reaches the other: `vecinas`) stand exactly once on the page (spelling-blind, on word boundaries: `locate`); that
place is within `NEAR` words of where the engine's own alignment of the VRI with the page puts the
site (`silence.hint_of`); and on one page the places of a unit's notes go in the order of the
notes (`order`). A `validada` that fails one of them is `validada-sin-comprobar`, with the reason.

Reads only: nothing here changes what is published. **Stage 2** (Jorge, 2026-12-08: «inicia la
etapa 2»): `--confirmadas` writes `CONFIRMED`, the `validada` readings the collation set aside for
their score or because one verification route alone rebuilt them; the collation lets them in
(`collated.PRINTED_PAGE`), and the verification counts the printed page as one more route
(`verify.PRINTED_PAGE`): with one other route they stand with `agree2`, as any reading does. Not
`validada-inicio` (only the reading's start is on the page), not the ones no route rebuilt (the
page alone is one route), nor the deliberate set-asides (DoP forms, structure, foreign letters).

    python -m foureditions.verification.ee_validators [--out PATH] [--sidecar PATH] [--workers N]
                                                     [--confirmadas]
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.ee_validators')

import collections
import functools
import io
import json
import os
import re
import sys

#: the editions' cause names in `unknown`, by validator
CATEGORIES = ('variant',)
#: the place found by `locate` and the engine's alignment agree within this many page words
NEAR = 25
#: VRI words on each side that `locate` requires around the reading
SIDE = 2
OUT = ('informes', 'ee-validador-variant.json')
#: the readings the printed page confirmed, for the collation and the verification (stage 2)
CONFIRMED = os.path.join('editorial', 'cotejo', 'pagina-confirmada.json')
#: why the collation set aside a reading that may enter by the page: its score, or one route alone
_ADMISSIBLE = re.compile(r'^apartada: (puntaje |solo la reconstruye un camino)')

_UNIT = re.compile(r'<note type="collation-unit"[^>]*unit="([^"]+)"'
                   r'|<note type="collation"([^>]*)>(.*?)</note>', re.S)


def out_of_scope(unit: str, attributes: str = '') -> bool:
    """The works left out of every Eᵉ measurement (Jorge, 2026-12-07): all the Yamaka, all the
    Paṭṭhāna and all the Cūḷaniddesa (`collate.EE_OUT_OF_SCOPE`; `docs/rules.md`, «Where Eᵉ is
    out of scope»): since 2026-12-24 Eᵉ is there by its own path (`own_path`), which none of these
    validators measures. `attributes` is not read: the test was once that the note had no `Ee`, and
    it let the whole Paṭṭhāna in when the notes began to carry `Ee="absent"`."""
    from foureditions.alignment.collate import ee_out_of_scope
    return ee_out_of_scope(unit or '')


def _attribute(attributes: str, name: str) -> str:
    m = re.search(rf' {name}="([^"]*)"', attributes)
    return m.group(1) if m else ''


def population(xml_dir: str, sidecar: dict, category: str = 'variant') -> list:
    """The notes whose card says `Ee:<category>` (with or without `-like-`), in scope: file, unit,
    note number, its record key, lemma, and the set-aside reading with where it was kept."""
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
            if card.get('Ee', '').split('-like-')[0] != category or out_of_scope(unit, a):
                continue
            n = int(_attribute(a, 'n'))
            e = sidecar.get(f'{unit}|{n}') or {}
            kept = ((e.get('apartan') or {}).get('Ee') or {})
            read = dict(x.split(':', 1) for x in _attribute(a, 'unknown-reading').split('|') if ':' in x)
            if (kept.get('que') or {}).get('lectura'):
                text, source = kept['que']['lectura'], 'apartada: ' + (kept.get('por') or '')
            elif (e.get('callan_texto') or {}).get('Ee'):
                text, source = e['callan_texto']['Ee'], 'texto propio sin lectura (callan: otro)'
            elif read.get('Ee'):
                text, source = read['Ee'], 'leída en la página (unknown-reading)'
            else:
                text, source = '', 'sin texto guardado'
            lemma = re.search(r'<app lemma="([^"]*)"', body)
            place = re.search(r'<app\b[^>]*\bbase-position="(\d+)"', body)
            rows.append({'archivo': fname[:-len('.mul.xml')], 'unidad': unit, 'n': n, 'k': e.get('k'),
                         'posicion': int(place.group(1)) if place else None,
                         'lema': lemma.group(1) if lemma else '', 'apartada': text, 'origen': source})
    return rows


@functools.lru_cache(maxsize=2)
def _claims(name: str) -> dict:
    """(unit, note number) → the XML note's claim (`verify.Claim`), for one file."""
    from foureditions.apparatus import xml_notes
    from foureditions.verification import silence as S
    from foureditions.verification import verify as ve
    out = {}
    for p in ve._enrich(xml_notes.population_of(name + '.mul.xml', S._raw(name + '.mul.xml'))):
        if not p['aparato']:
            out.setdefault((p['unidad'], p['nota']), p)
    return out


def _letters(text: str) -> list:
    from foureditions.verification import silence as S
    return [c for _, c in S.tokens(text) if c]


def locate(page_letters: list, left: list, reading: list, right: list) -> list:
    """Every place (the index of the reading's first word among the page's lettered words) where the
    VRI words `left`, the `reading` and the VRI words `right` follow one another on word boundaries,
    each part's letters equal (all canonical forms: spelling-blind)."""
    parts = [''.join(left), ''.join(reading), ''.join(right)]
    found = []
    for j in range(len(page_letters)):
        k, starts = j, []
        for part in parts:
            starts.append(k)
            got = ''
            while k < len(page_letters) and len(got) < len(part):
                got += page_letters[k]
                k += 1
            if got != part:
                break
        else:
            found.append(starts[1])
    return found


def site(row: dict) -> dict:
    """`classify` at the note's place on Eᵉ's page, and what `locate` needs: the page, the VRI
    words around the lemma, the engine's site (`hint`). `{'kind': NOT_FOUND, …}` when the note or
    its page cannot be had."""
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
    raw = S._raw(row['archivo'] + '.mul.xml')
    m = re.search(r'page-P="([^"]+)"', raw[p['_ini']:p['_fin'] + 2000])
    if not m or '.' not in m.group(1) or not m.group(1).split('.', 1)[1].isdigit():
        return no('sin página de Eᵉ')
    vol, pg = m.group(1).split('.', 1)
    ref = f'{vol}.{int(pg)}'
    q = ve.Claim(dict(p))
    q.update(sigla='Eᵉ', edicion='Ee', clausula='Eᵉ absent', texto='Eᵉ absent', clase='omisión',
             lectura=None, aparato=False, direccion={}, referencias={**p['referencias'], 'Ee': ref})
    page = S.page_text('Ee', q['nikaya'], q['unidad'], ref)
    if not page:
        return no('la página no se pudo leer')
    span, ia, ip = ve.tramo(q)
    n = len(lw)
    if ia < 1 or ip > len(span):
        return no('el lema no está en el tramo de la VRI')
    if S.TITLES and S.in_title(q, ' '.join(W[wi - n:wi])):
        return {'kind': S.TITLE, 'reading': '', 'why': 'título o colofón de la VRI', 'ref': ref}
    hint = S.hint_of(span, ia, ip, page)
    got = S.classify(W[max(0, wi - n - S.CONTEXT):wi - n], W[wi - n:wi], W[wi:wi + S.CONTEXT], page,
                     'Ee', hint, S.bounds_of(span, ia, ip, page))
    return {**got, 'ref': ref, 'hint': hint, 'page': page,
            'left': [S.canon(w) for w in W[max(0, wi - n - SIDE):wi - n]],
            'right': [S.canon(w) for w in W[wi:wi + SIDE]]}


def _same(x: str, y: str) -> bool:
    return bool(x) and ''.join(_letters(x)) == ''.join(_letters(y))


def validate_variant(row: dict) -> dict:
    """Validator 1 for one note (see the module's table)."""
    from foureditions.verification import silence as S
    s = site(row)
    kind, read, said = s['kind'], s.get('reading') or '', row['apartada']
    out = {**row, 'pagina': kind, 'pagina_lee': read, 'por_pagina': s.get('why', ''),
           'ref': s.get('ref', '')}
    if kind == S.OTHER and '&c' in read:
        # the PTS's «&c» (et cetera) is its abbreviation, not a reading: Vibh I.1 265, «c»
        kind = S.ABBREVIATES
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
            # the variant reaches a neighbour on one side (MN 36, «dukkhā tippā kaṭukā» where the VRI
            # has «dukkhā tibbā kharā kaṭukā»): the reading against the other side's neighbour alone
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


def order(rows: list) -> int:
    """On one page, the places of one unit's validated notes go in the order of the notes; a note
    whose place breaks it gets `comprobacion`. Returns how many broke it."""
    by = collections.defaultdict(list)
    for r in rows:
        if 'lugar' in r:
            by[(r['unidad'], r['ref'])].append(r)
    bad = 0
    for rs in by.values():
        rs.sort(key=lambda r: r['n'])
        for a, b in zip(rs, rs[1:]):
            if b['lugar'] <= a['lugar']:
                for r in (a, b):
                    if not r['comprobacion']:
                        r['comprobacion'] = 'fuera de orden con la nota vecina en la página'
                        bad += 1
    return bad


def finished(rows: list) -> list:
    """`validada`/`validada-inicio` that failed the deterministic check become
    `validada-sin-comprobar`."""
    for r in rows:
        if r['veredicto'] in ('validada', 'validada-inicio') and r.get('comprobacion'):
            r['veredicto'] = 'validada-sin-comprobar'
        r.pop('lugares', None)
    return rows


def confirmed(rows: list) -> list:
    """The rows of `CONFIRMED`: `validada`, set aside for their score or one route alone."""
    return [{'nota': f"{r['unidad']}|{r['n']}", 'unidad': r['unidad'], 'n': r['n'], 'k': r.get('k'),
             'posicion': r['posicion'], 'testigo': 'Ee', 'lema': r['lema'], 'lectura': r['apartada'], 'pagina_lee': r['pagina_lee'],
             'ref': r['ref'], 'por': r['origen'][len('apartada: '):]}
            for r in rows if r['veredicto'] == 'validada' and _ADMISSIBLE.match(r['origen'])
            and r.get('posicion') is not None]


def _file_job(rows: list) -> list:
    out = []
    for r in rows:
        try:
            out.append(validate_variant(r))
        except Exception as e:             # one bad page does not stop the file
            out.append({**r, 'pagina': 'NOT_FOUND', 'pagina_lee': '', 'por_pagina': f'error: {e!r}'[:200],
                        'ref': '', 'veredicto': 'sin sitio'})
    return out


def main(argv: list = None) -> None:
    import argparse
    import multiprocessing
    from foureditions.apparatus import collated as C
    from foureditions.config.runtime import output_path
    ap = argparse.ArgumentParser(prog='python -m foureditions.verification.ee_validators')
    ap.add_argument('--out', default=output_path(*OUT))
    ap.add_argument('--sidecar', default=C.XML_NOTES)
    ap.add_argument('--xml', default=output_path('tipitaka-collated'))
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--confirmadas', action='store_true',
                    help=f'write {CONFIRMED}: the readings the page confirmed, for the collation')
    a = ap.parse_args(argv)
    with open(a.sidecar, encoding='utf-8') as fh:
        side = json.load(fh)
    rows = population(a.xml, side)
    by = collections.defaultdict(list)
    for r in rows:
        by[r['archivo']].append(r)
    jobs = sorted(by.values(), key=len, reverse=True)
    out = []
    with multiprocessing.get_context('fork').Pool(a.workers) as pool:
        for k, rs in enumerate(pool.imap_unordered(_file_job, jobs), 1):
            out += rs
            print(f'{k}/{len(jobs)} archivos · {len(out)} notas', file=sys.stderr, flush=True)
    broke = order(out)
    out = finished(sorted(out, key=lambda r: (r['archivo'], r['unidad'], r['n'])))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump({'descripcion': 'Validador 1 de Eᵉ (`ee_validators`): qué trae la página PTS donde '
                   'la ficha dice Ee:variant. Solo lectura.', 'notas': out}, fh, ensure_ascii=False, indent=1)
    print(a.out, len(out), dict(collections.Counter(r['veredicto'] for r in out).most_common()),
          f'fuera de orden: {broke}')
    if a.confirmadas:
        from foureditions.config.runtime import project_path
        rows = confirmed(out)
        path = project_path(*CONFIRMED.split(os.sep))
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'descripcion': 'Lecturas de Eᵉ que el cotejo apartó (por puntaje o por un solo '
                       'camino) y que la página PTS trae en su sitio, con comprobación determinista '
                       '(`ee_validators`). El cotejo las deja entrar y la verificación cuenta la '
                       'página como un camino más.', 'lecturas': rows}, fh, ensure_ascii=False, indent=1)
        print(path, len(rows))


def _run_as_main():
    main()


if __name__ == '__main__':
    _run_as_main()
