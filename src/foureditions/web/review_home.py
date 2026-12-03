"""revisa_inicio — the main page of the review service: what is left, one row per book.

    http://127.0.0.1:8200/

Jorge, 2026-11-01: "I need a main page showing all the ones I have pending,
with a progress bar". Then, the same day: "there are books that overlap, giving an
artificially very inflated figure… Redesign everything minimally. A book cannot be in
more than one item at a time", and, of the options he was given, **"a single review per book"**.

So the home page has **one row per book**, in canonical order, and counts **a single
review**: the XML notes with a single witness (`/ce-sola…`, `/ee-sola…`), against the
scan; Cᵉ and Eᵉ are that same review in its two editions, and the row links to each page
filtered to that book (`?libro=`). Pending = unanswered, and without those Geiger or
the Sutta Nipāta explain (the `pendiente` of the page's JavaScript). The other reviews —the
words of the PTS and BJT copies, the abbreviations, the alignment— leave the
home page and the count; their pages stay at their address. The Abhidhamma does not appear (no further
review, same day).
"""
from __future__ import annotations
from foureditions.web.resources import template
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import importlib
import re

#: the books, in canonical order; each case of each page goes to only one (Jorge,
#: 2026-11-01: "A book cannot be in more than one item at a time"). Of the Abhidhamma, only
#: the Dhammasaṅgaṇī (2026-11-02); the others are not reviewed yet.
#: **The Khuddaka goes in the official order of the Sinhala edition** (Jorge, 2026-11-10: "the
#: Ce sub-books of the khuddaka nikaya… the official order"): that of its index (`bjt-tree.json`, children
#: of `kn`) and its printed volumes 28–44 (`scanned-pages.mjs`). The Milindapañha, which the BJT
#: does not carry, goes at the end, as in the VRI.
BOOKS = (('Vin', 'Vinaya'), ('DN', 'Dīgha Nikāya'), ('MN', 'Majjhima Nikāya'),
          ('SN', 'Saṃyutta Nikāya'), ('AN', 'Aṅguttara Nikāya'), ('Khp', 'Khuddakapāṭha'),
          ('Dhp', 'Dhammapada'), ('Ud', 'Udāna'), ('Iti', 'Itivuttaka'), ('Snp', 'Sutta Nipāta'),
          ('Vv', 'Vimānavatthu'), ('Pv', 'Petavatthu'), ('Thag', 'Theragāthā'),
          ('Thig', 'Therīgāthā'), ('Ja', 'Jātaka'),
          ('Nidd I', 'Mahāniddesa'), ('Nidd II', 'Cūḷaniddesa'), ('Ps', 'Paṭisambhidāmagga'),
          ('Tha-ap', 'Thera-apadāna'), ('Thī-ap', 'Therī-apadāna'),
          ('Bv', 'Buddhavaṃsa'), ('Cp', 'Cariyāpiṭaka'),
          ('Nett', 'Nettippakaraṇa'), ('Peṭ', 'Peṭakopadesa'), ('Mil', 'Milindapañha'),
          ('Dhs', 'Dhammasaṅgaṇī'), ('Vibh', 'Vibhaṅga'), ('Dhātuk', 'Dhātukathā'),
          ('Pp', 'Puggalapaññatti'), ('Kv', 'Kathāvatthu'), ('Yam', 'Yamaka'), ('Paṭṭh', 'Paṭṭhāna'))
_ALIAS = {'Thī': 'Thig', 'It': 'Iti', 'Sn': 'Snp', 'Patis I': 'Ps', 'Patis II': 'Ps',
          }


def unit_book(u: str) -> str:
    """`SN 36.28` → `SN`, `Nidd I 16` → `Nidd I`, `Vin II.80` → `Vin`, `Dhp 334-359` → `Dhp`."""
    if u.startswith('retirada:'):
        u = u.split(':', 2)[-1]
    u = u.split('|')[0].strip()
    # The Thai volume shares the siglum Dhātuk; §§16–26 are Pp.
    if re.fullmatch(r'Dhātuk I\.(?:1[6-9]|2[0-6])', u):
        return 'Pp'
    li = u.rsplit(' ', 1)[0] if ' ' in u else u
    return _ALIAS.get(li, li)


def _count(xs, libro, hecho, dudoso=lambda x: False, pendiente=None, nota: str = '') -> dict:
    """The progress of a page, in total and per book: `xs` its cases, `libro(x)` the book of each
    one, `done(x)`; `pendiente(x)` when not everything not done is pending (Geiger…)."""
    pendiente = pendiente or (lambda x: not hecho(x))
    por = {}
    for x in xs:
        h = bool(hecho(x))
        p = not h and bool(pendiente(x))
        if not (h or p):
            continue
        k = por.setdefault(libro(x), [0, 0, 0])
        k[0] += h
        k[1] += p
        k[2] += bool(h and dudoso(x))
    facts, pending = sum(v[0] for v in por.values()), sum(v[1] for v in por.values())
    return {'hechos': facts, 'total': facts + pending, 'pendientes': pending,
            'dudosos': sum(v[2] for v in por.values()), 'nota': nota, 'libros': por}


# ───────────────────────────────────────────── the notes with a single witness
def _alone(module: str):
    def f(_e):
        m = importlib.import_module(module)
        if not m.FILES:
            return _count([], None, None, nota='su XML aún no está publicado')
        lista = m.lista()
        resultado = _count(lista['casos'] + lista.get('retiradas', []), lambda c: unit_book(c['id']),
                       lambda c: bool(c['estado']), lambda c: c['estado'] == 'dudoso',
                       lambda c: not c.get('geiger') and not c.get('snp'))
        # An enabled review stays visible even if it has no countable cases.
        from foureditions.rendering import facsimile
        for file in m.FILES:
            book = facsimile.file_nikaya(file)
            if file == 's0510m2':
                book = 'Thī-ap'
            resultado['libros'].setdefault(book, [0, 0, 0])
        # The notes withdrawn from the XML by blacklist still count as such.
        bold = {}
        for key, respuesta in m._crudas().items():
            if respuesta.get('estado') == 'blacklist':
                book = unit_book(key)
                bold[book] = bold.get(book, 0) + 1
        for book in bold:
            resultado['libros'].setdefault(book, [0, 0, 0])
        for book, counts in resultado['libros'].items():
            counts.append(bold.get(book, 0))
        resultado['blacklist'] = sum(bold.values())
        from foureditions.web.review_states import count, FILTERS
        resultado['estados'], resultado['estados_libros'] = count(
            lista['casos'] + lista.get('retiradas', []), lambda c: unit_book(c['id']))
        for book in resultado['libros']:
            resultado['estados_libros'].setdefault(book, dict.fromkeys(FILTERS, 0))
        return resultado
    return f


# ───────────────────────────────────────────── the register
def _entries() -> list:
    """`[(edition, route, progress function)]`: only the notes with one witness. Jorge,
    2026-11-01: "A book cannot be in more than one item at a time", and among the options,
    "a single review per book": each book is reviewed in its notes with a single witness
    (Cᵉ and Eᵉ, the same review in its two editions), and the rest —the words of the
    PTS and BJT copies, the abbreviations, the alignment— leaves the home page and the
    count. Those pages stay at their address."""
    from foureditions.web import review_pts
    from foureditions.review import pts_transcription
    return [(importlib.import_module(m).SIGLUM, '/' + path, _alone(m))
            for path, m in review_pts._ALONE.items()] + [('Eᵉ', '/ee-transcripcion', lambda _: pts_transcription.progress())]


_CACHE: list | None = None


def entradas() -> list:
    global _CACHE
    if _CACHE is None:
        _CACHE = _entries()
    return _CACHE


def lista() -> dict:
    from foureditions.sources import gretil as gretil
    import os
    volumes = {k for k in gretil.FILES
                 if all(os.path.isfile(p) for p in gretil.rutas(k))}
    equivalences = {'Thag': 'Th & Th', 'Thig': 'Th & Th', 'Snp': 'Sn',
                     'Iti': 'It', 'Tha-ap': 'Ap', 'Thī-ap': 'Ap', 'Ps': 'Patis'}
    disponibles = [k for k, _ in BOOKS if any(
        v == equivalences.get(k, k) or v.startswith(equivalences.get(k, k) + ' ')
        for v in volumes)]
    from foureditions.review.scan_policy import book
    scans = {k: {edition: book(edition, k) for edition in ('Ce', 'Ee')} for k, _ in BOOKS}
    return {'libros': BOOKS, 'ee_disponibles': disponibles, 'escaneos': scans,
            'ce_disponibles': [k for k, _ in BOOKS if k != 'Mil'],
            'entradas': [{'sigla': g, 'ruta': r} for g, r, _ in entradas()]}


def progress(path: str, state) -> dict:
    """The progress of a page, per book; `state` is that of the PTS review."""
    for _, r, f in entradas():
        if r == path:
            try:
                return f(state)
            except Exception as e:          # a broken page does not bring down the main one
                return {'error': f'{type(e).__name__}: {e}'}
    return {'error': 'sin progreso que contar'}


PAGE = template('revisa_inicio-pagina.html')
