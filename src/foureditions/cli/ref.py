#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""ref — where a unit of the Canon is in each edition, from its
VRI reference (that of the Burmese CST).

    python3 ref.py AN-4.27
    python3 ref.py "SN 12.1"      python3 ref.py mn1      python3 ref.py DN-22
    python3 ref.py "M I 92"       python3 ref.py "A IV 179"

It also accepts a PTS citation and answers the question the other way round: which unit
is on that page. Since the table keeps where each unit STARTS, it returns
the last one starting on that page or before — any page almost
always falls in the middle of a unit, not on its first line.

Reads foureditions.json and shows, in Spanish, the name of the unit and its
location in the four editions plus SuttaCentral, the Digital Pali Reader and
the commentary. The quality caveats (`flags`) are shown explained, not in
code.

Consults the pts and se modules to say whether that edition's reference really leads
to the text or only names it: some citations are a verse number and not a
page, and others whose work is not in the base.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.cli.ref')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os
import re
import sys

ROOT = workspace_root()
TABLE = project_path('foureditions.json')

# ---------------------------------------------------------------- help
FLAGS = {
    'quarantine':
        'EN CUARENTENA: la alineación de esta unidad no está verificada — o el '
        'cotejo del texto entre la VRI y la tailandesa no cuadra, o no hay con '
        'qué cotejarla. No dice que la fila esté mal, dice que nadie la ha '
        'comprobado',
    'quarantine-released':
        'salió de la cuarentena (editorial/cotejo/cuarentena-liberada.json): se coteja porque '
        'dos ediciones o más tienen su texto, pero su página no acota a las filas que nunca estuvieron en ella',
    'pts:not-collated':
        'la referencia PTS no está cotejada contra el texto (obra sin colación)',
    'name-differs':
        'el nombre difiere entre fuentes más allá de variantes de sandhi',
    'se:suspect':
        'identificador tailandés dudoso: hay un testigo que lo contradice',
    'se:series':
        'identificador tailandés por serie: el mejor de su serie, no certificado uno a uno',
    'se:position':
        'identificador tailandés deducido por posición',
    'pts-numbering-divergent':
        'la PTS numera esta unidad de un modo que no existe en la numeración maestra',
    'se:relocalizada':
        'las líneas del texto tailandés no son las del índice: las corrigió Jorge a '
        'mano contra el texto (revision-se/localizaciones.json; en el Sutta Nipāta, '
        'revision-snp/decisiones.json)',
    'se:ausente':
        'la unidad no está en la edición tailandesa: lo comprobó Jorge a mano '
        '(revision-snp/decisiones.json; en el Thera-apadāna, revision-thap/unidades.json; '
        'el Milinda, el Nettippakaraṇa y el Peṭakopadesa enteros, que el canon tailandés no '
        'trae; el Milinda lo imprime la edición fuera del canon, y ese texto no entra en este '
        'proyecto, 2026-12-09); por eso no tiene tramo tailandés',
    'bjt:ausente':
        'la unidad no está en la edición cingalesa: lo comprobó Jorge a mano '
        '(revision-thap/unidades.json; el Milinda entero, 2026-12-09); por eso no tiene '
        'página del BJT',
    'pts:ausente':
        'la unidad no está en la edición de la PTS: lo comprobó Jorge a mano '
        '(revision-thap/unidades.json); por eso no tiene referencia PTS',
    'ke:ausente':
        'la unidad no tiene texto en la edición camboyana: por eso la tabla no le pone tramo '
        'de Kᵉ, y la tarjeta la nombra como ausente (2026-12-09)',
    'bjt:corregida':
        'la página del BJT se corrigió contra el texto: la que traía la tabla era la de otra '
        'entrada del índice cingalés',
    'bjt:pagina-añadida':
        'el índice cingalés traía la entrada, pero la tabla no tenía su página: se añadió',
    'thap:revisada':
        'los enlaces de esta fila del Thera-apadāna los alineó Jorge a mano en las cuatro '
        'ediciones, o se aprobaron solos porque el nombre casa en las cuatro y en las filas '
        'de al lado (revision-thap/unidades.json, 2026-10-26)',
    'vri:revisada':
        'el párrafo de la VRI lo propuso el título y lo aprobó Jorge a mano '
        '(revision-snp/parrafos.json); la tabla maestra no traía ninguno',
    'enlace:revisado':
        'algún enlace de esta fila se corrigió tras comprobarlo verso a verso contra las otras '
        'ediciones (revision-th/enlaces.json, de metric-analyzer)',
    'bjt:sin-etiqueta':
        'la etiqueta del BJT que traía la tabla era de otro poema u otra obra, y la buena no '
        'está en la tabla: se dejó vacía (el archivo y la página del BJT sí son los buenos)',
    'bjt:revisada':
        'la página del BJT la puso Jorge a mano contra el texto (revision-snp/decisiones.json)',
    'verificado:versos':
        'el poema se verifica por sus versos: el título y el colofón no los imprime igual la '
        'tailandesa, así que el texto entero no llega a la mitad del vocabulario '
        '(Thag/Thig, 2026-10-18)',
    'se-numbering-divergent':
        'la edición tailandesa numera esta unidad de un modo que no existe en la maestra',
}
FOLDED = re.compile(r'^(pts|se):(\d+)-units-folded$')

EDITIONS = {
    'myanmar': 'birmana (CST)', 'vri': 'VRI', 'pts': 'PTS', 'thai': 'tailandesa',
}


def explain(flag: str) -> str:
    if flag in FLAGS:
        return FLAGS[flag]
    if flag.startswith('duplicada:'):
        return (f'esta fila repite el poema de {flag.split(":", 1)[1]}: la tabla sigue la '
                'numeración tailandesa y lo cuenta dos veces; los enlaces son los del poema')
    m = FOLDED.match(flag)
    if m:
        who = 'la PTS' if m.group(1) == 'pts' else 'la edición tailandesa'
        return (f'{who} numera por separado {m.group(2)} unidades que aquí van '
                f'agrupadas; su referencia se da como rango «primera – última»')
    return flag


# ---------------------------------------------------------------- search
def normalize(query: str, books: dict | None = None) -> str:
    """'an-4.27', 'AN4.27', 'an 4.27' → 'AN 4.27'.

    The case of the book's name comes from the books in the table, not from
    an invented rule: so 'vin i' is shown as 'Vin I' and 'an 4.27' as
    'AN 4.27', each as it is really written.
    """
    s = query.strip().replace('_', ' ')
    m = re.fullmatch(r'([A-Za-zĀ-ſṭḍṇḷṃāīū&\s.]*?[A-Za-zĀ-ſṭḍṇḷṃāīū])'
                     r'[\s\-.]*([\dIVXL].*)?', s)
    if not m:
        return s
    book = re.sub(r'\s+', ' ', m.group(1)).strip()
    rest = (m.group(2) or '').strip()
    book = (books or {}).get(book.lower(),
                               book.upper() if len(book) <= 3 else book.title())
    return f'{book} {rest}'.strip()


def _contains(uid: str, searched: str) -> bool:
    """Is the id `uid` a range that includes `buscado`? ('AN 4.24-27' ⊃ 'AN 4.27')"""
    a = re.fullmatch(r'(.+?)(\d+)-(\d+)', uid)
    b = re.fullmatch(r'(.+?)(\d+)', searched)
    return bool(a and b and a.group(1) == b.group(1)
                and int(a.group(2)) <= int(b.group(2)) <= int(a.group(3)))


def books_of(units: list[dict]) -> dict:
    return {u['book'].lower(): u['book'] for u in units if u.get('book')}


def search(units: list[dict], query: str) -> tuple[list[dict], str]:
    """Returns (matches, how they were found)."""
    q = normalize(query, books_of(units))
    exactas = [u for u in units if u['id'].lower() == q.lower()]
    if exactas:
        return exactas, 'exacta'

    by_sc = [u for u in units
             if u.get('sc', {}).get('id', '').lower() == query.strip().lower().replace(' ', '')]
    if by_sc:
        return by_sc, 'por su código de SuttaCentral'

    ranges = [u for u in units if _contains(u['id'], q)]
    if ranges:
        return ranges, 'dentro de un grupo (la maestra agrupa esas unidades)'

    prefix = [u for u in units if u['id'].lower().startswith(q.lower())]
    if prefix:
        return prefix, 'por prefijo'

    # Last, because it is the question the other way round and there are form collisions: a
    # `Vin I.2` is a canonical identifier and a `Vin III 1` a PTS
    # citation. Trying the canonical reference first, nothing that already
    # worked changes meaning.
    return search_pts(units, query)


def _pts_page(ref: str):
    """(book, page) of a PTS citation, or None if it is not a page."""
    try:
        from foureditions.sources import pts as pts
        r = pts.parse_ref((ref or '').split(' – ')[0])
    except Exception:
        return None
    return (r.book_no, r.page_no) if r.kind == 'page' and r.book_no else None


def search_pts(units: list[dict], query: str) -> tuple[list[dict], str]:
    """Which unit is on a PTS page: `M I 92`, `A IV 179`, `D III 58`.

    It is the question the other way round from all the others of this program: not «where
    is this unit» but «what is on this page». And so **it cannot be
    answered with an exact match**: the table keeps where each unit
    STARTS, and any page almost always falls in the middle of one. The
    last one starting on that page or before is looked for, within the same volume
    — which is exactly the criterion by which the collation bounds the windows.

    Citations that are not of a page are answered by equality, which is all
    they mean: `Dhp 1` or `Thag 12` name a verse, not a page, and the
    edition prints them so (`pts.parse_ref` separates them by their `kind`).
    """
    try:
        from foureditions.sources import pts as pts
        r = pts.parse_ref(query.strip())
    except Exception:
        return [], ''
    if r.kind == 'absent':
        return [], (f'la obra que nombra «{query.strip()}» no está en nuestra '
                    f'copia de la PTS (el Nettippakaraṇa y el '
                    f'Peṭakopadesa no están)')
    if r.kind == 'unit':
        iguales = [u for u in units
                   if (u.get('pts') or {}).get('ref', '').strip().lower()
                   == query.strip().lower()]
        return iguales, ('por cita de la PTS, que aquí nombra un verso o un '
                         'sutta y no una página')
    if r.kind != 'page' or not r.book_no:
        return [], ''

    # Those starting in that volume, with their page, in table order.
    enel = []
    for u in units:
        pg = _pts_page((u.get('pts') or {}).get('ref', ''))
        if pg and pg[0] == r.book_no:
            enel.append((pg[1], u))
    if not enel:
        return [], ''
    # A page the volume does not have does not fall «inside» anything: without this,
    # `M I 5000` returned the last unit of Majjhima I as if it contained it.
    try:
        ultima = pts.book(r.book_no).last_page
    except Exception:
        ultima = None
    if ultima and r.page_no > ultima:
        return [], (f'el volumen que nombra «{query.strip()}» acaba en la '
                    f'página {ultima}')

    fits = [x for x in enel if x[0] <= r.page_no]
    if not fits:
        first = min(x[0] for x in enel)
        return [], (f'esa página es anterior a la primera que cita este volumen '
                    f'(la {first})')
    limit = max(x[0] for x in fits)
    inside = [u for page, u in fits if page == limit]
    como = ('por cita de la PTS' if limit == r.page_no else
            f'por cita de la PTS: la página {r.page_no} cae dentro del tramo de '
            f'una unidad que empieza en la {limit}')
    return inside, como


# ---------------------------------------------------------------- output
def line(label: str, value: str, nota: str = '') -> str:
    return f'  {label:22} {value}{f"   ← {nota}" if nota else ""}'


def informe(u: dict) -> str:
    out = [f"\n{u['id']}   {u.get('title') or '(sin nombre)'}"]
    if u.get('title_en'):
        out.append(f"          «{u['title_en']}»")
    out.append(f"  {u.get('pitaka','?')} · {u.get('book','?')}")
    out.append('')

    cst = u.get('cst', {})
    if cst:
        ref = cst.get('file', '')
        if cst.get('paragraph'):
            ref += f":{cst['paragraph']}"
        out.append(line('Birmana (CST/VRI)', ref, 'fichero XML de VRI y párrafo'))
        pg = cst.get('pages', {})
        if pg:
            pages = ', '.join(f"{EDITIONS[k]} {v['volume']}.{v['page']}"
                                for k, v in pg.items())
            out.append(line('  páginas impresas', pages,
                             'según las marcas del XML birmano'))

    if 'pts' in u:
        note = ''
        try:
            from foureditions.sources import pts as pts
            r = pts.parse_ref(u['pts']['ref'].split(' – ')[0])
            note = {'page': 'cita de página; el texto se lee con pts.page_for_ref()',
                    'unit': 'es número de verso o sutta, NO de página',
                    'absent': 'obra que la base de la PTS no contiene',
                    'unknown': 'no se ha reconocido'}[r.kind]
        except Exception:
            pass
        out.append(line('PTS (Ee)', u['pts']['ref'], note))

    se_ = u.get('se', {})
    if se_:
        note = ''
        try:
            from foureditions.sources import se as se_mod
            r = se_mod.parse_ref(se_.get('ref', ''))
            note = {'page': 'cita de página',
                    'ambiguous': 'el Jātaka se cita sin volumen: dos candidatos',
                    'unknown': 'no se ha reconocido'}[r.kind]
        except Exception:
            pass
        out.append(line('Tailandesa (Se)', se_.get('ref', '—'), note))
        if se_.get('file'):
            location = se_['file'] + (f":{se_['lines']}" if se_.get('lines') else '')
            out.append(line('  texto', location, 'se.at() lo devuelve entero'))

    bjt = u.get('bjt', {})
    if bjt:
        location = bjt.get('file', '')
        if bjt.get('page'):
            location += f":{bjt['page']}"
        out.append(line('Cingalesa (BJT)', bjt.get('id', '—'),
                         f'fichero {location}' if location else ''))

    sc = u.get('sc', {})
    if sc:
        out.append(line('SuttaCentral', sc.get('id', '—')))
        if sc.get('link'):
            out.append(line('', sc['link']))
    if u.get('dpr', {}).get('link'):
        out.append(line('Digital Pali Reader', u['dpr']['link']))

    for c in u.get('commentary', []):
        out.append(line('Comentario', f"{c.get('vannana','')}",
                         f"{c.get('file','')}:{c.get('lines','')}"))

    out.append('')
    sources = {'cst': 'birmana', 'sc': 'SuttaCentral', 'bjt': 'cingalesa',
               'se': 'tailandesa', 'pts': 'PTS'}
    out.append(line('Respaldada por', ', '.join(sources.get(s, s)
                                                 for s in u.get('sources', [])) or '—'))
    if u.get('flags'):
        out.append('  Reservas de calidad:')
        for f in u['flags']:
            out.append(f'    · {explain(f)}')
    return '\n'.join(out)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip())
        return 2
    if not os.path.exists(TABLE):
        print(f'falta {TABLE}: genéralo con `python3 build_json.py`', file=sys.stderr)
        return 1

    query = ' '.join(argv)
    units = json.load(open(TABLE))
    found, como = search(units, query)

    if not found:
        print(f'No hay ninguna unidad para «{query}» (interpretado como '
              f'«{normalize(query, books_of(units))}»).')
        if como:
            print(como[0].upper() + como[1:] + '.')
        print('Prueba con la referencia VRI del CST: AN-4.27, SN-12.1, DN-22, MN-1, '
              'Vin-I.2, con el código de SuttaCentral (an4.27), o con una cita de '
              'la PTS: "M I 92", "A IV 179".')
        return 1

    if como != 'exacta':
        print(f'Sin coincidencia exacta con «{normalize(query, books_of(units))}»; '
              f'encontrada {como}:')
    if len(found) > 12:
        print(f'{len(found)} unidades coinciden; muestro las 12 primeras.')
        found = found[:12]
    for u in found:
        print(informe(u))
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
