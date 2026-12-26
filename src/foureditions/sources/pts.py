#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""pts — read the PTS (Pali Text Society) edition from tipitaka.sqlite.

Read-only library giving project scripts access to the Roman-script PTS
text without repeating SQL or encountering database pitfalls.
Typical usage:

    import pts
    p = pts.page('MN I', 1)          # or pts.page(9, 1)
    print(p.text)
    for hit in pts.search('mettā', limit=10):
        print(hit.abbr, hit.page_no)

The database (tipitaka.sqlite, 718 MB) is NOT versioned: it is copied from
../tipitaka-pts-browser/data/. Its schema is documented in the versioned
DATABASE.md; this module simply wraps it.

Two editions coexist in the file: 'mula' is the PTS canon, 'atthakatha' its
commentaries. The default is always 'mula'.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.pts')

import cython                     # its records are C types when compiled (`cython.cclass`)
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import functools
import os
import re
import sqlite3
from dataclasses import dataclass
from typing import Iterator, Optional, Union

from foureditions.verification import corruption as _corr
from foureditions.alignment import pali_norm as pn

DB_PATH = project_path('tipitaka.sqlite')
MULA = 'mula'
ATTHAKATHA = 'atthakatha'


class PTSError(Exception):
    """Library usage error (missing database, invalid book or reference)."""


# ---------------------------------------------------------------- source
#: **PTS source** (`PLAN-gretil.md`, phase 3): `base`, the existing database,
#: or `gretil`, GRETIL files —the same digital input under a free license—.
#: **GRETIL has been the source since 2026-10-11**; environment variable
#: `FOUREDITIONS_PTS=base` restores database access while it remains on disk.
#: The module keeps its interface; the rest of the project is unaffected.
#:
#: Reading from GRETIL provides only the 16 volumes of the four nikāyas
#: (Jorge's decision), without a correction layer (left behind) or database
#: facilities —search, table of contents, page concordances,
#: translations—.
SOURCE = os.environ.get('FOUREDITIONS_PTS', 'gretil')


def _of_gretil() -> bool:
    return SOURCE == 'gretil'


def source_available() -> bool:
    """Is this module's source available on disk? GRETIL files, or the
    database if requested. Tests must ask this before running, rather than
    "does `tipitaka.sqlite` exist?": the database was set aside (2026-10-12)."""
    if _of_gretil():
        from foureditions.sources import gretil as gretil
        return os.path.isdir(gretil.FOLDER)
    return os.path.exists(DB_PATH)


def fingerprint(exclude: tuple = ()) -> dict:
    """A cheap source signature so the text index detects underlying changes:
    for GRETIL, files and counts of corrections and reviewed pages; for the
    database, size and amendments. `excluir`: volumes not used by the caller
    (the index excludes Sutta Nipāta)."""
    if _of_gretil():
        from foureditions.sources import gretil as gretil
        fs = [r for v in gretil.FILES if v not in exclude for r in gretil.rutas(v)]
        return {'fuente': 'gretil', 'ficheros': len(fs),
                'bytes': sum(os.path.getsize(f) for f in fs),
                'correcciones': sum(len(v) for v in gretil.corrections().values()),
                'revisadas': len(gretil.reviewed()),
                'transcritas': {v: len(gretil.numbers(v)) for v in gretil.TRANSCRIBED}}
    e = emendations()
    return {'bytes': os.path.getsize(DB_PATH), 'enmiendas': e.total,
            'ultima_enmienda': e.last}


def _in_gretil(book_no: int) -> bool:
    from foureditions.sources import gretil as gretil
    return gretil.hay(_BOOKS.get(book_no, ('',))[0])


#: the collation reads GRETIL from the preprocessed files, without note calls (`pts_clean`);
#: False goes back to taking the calls out by the rule of `clean` alone (`_FOOTNOTE_DIGITS`)
CLEAN_FILES = os.environ.get('FOUREDITIONS_PTS_LIMPIO', '1') != '0'
#: …and takes the text of each page from its XML (`pts_xml`), made on the fly from those files, where
#: what the editor says and the corrupt stretches are marked; False reads the files alone
FROM_XML = os.environ.get('FOUREDITIONS_PTS_XML', '1') != '0'


@functools.lru_cache(maxsize=4096)
def page_xml(abbr: str, page_no: int) -> Optional[str]:
    """The page of a volume as a `<page>`, without apparatus, calls nor running head; None if absent."""
    from foureditions.sources import pts_clean, pts_xml
    pg = pts_clean.page(abbr, page_no)
    return None if pg is None else pts_xml.page_xml(pg.texto, abbr, page_no, _BY_ABBR[abbr.lower()])


@functools.lru_cache(maxsize=4096)
def _from_xml(abbr: str, page_no: int):
    from foureditions.sources import pts_xml
    xml = page_xml(abbr, page_no)
    return None if xml is None else pts_xml.read(xml)


def xml(bk: Union[int, str], first: Optional[int] = None, last: Optional[int] = None) -> str:
    """A volume, or a stretch of its pages, as an XML document (`pts_xml.document`). Nothing is written."""
    from foureditions.sources import gretil, pts_xml
    b = book(bk)
    lo, hi = b.first_page if first is None else first, b.last_page if last is None else last
    found = (page_xml(b.abbr, n) for n in range(lo, hi + 1))
    return pts_xml.document(b.abbr, b.title, [p for p in found if p], gretil.ATTRIBUTION)


def corruptions(bk: Union[int, str], first: Optional[int] = None, last: Optional[int] = None) -> list:
    """`(volume, page, line, type, stretch)` of what `<corruption>` marks in those pages."""
    return [(p.abbr, p.page_no, line, kind, what)
            for p in pages(bk, first, last) for kind, what, line in p.corruption]


def _gretil_row(book_no: int, page_no: int, cruda: bool = False,
                limpia: bool = False) -> Optional[dict]:
    """A GRETIL page with database column names. `cruda`: without approved
    corrections (`gretil.corrections`) — a layer is useful because it can
    be removed, and `raw=True` exposes the text without it.

    `limpia`: from the preprocessed files (`pts_clean`), its text without the note calls,
    taken out where GRETIL marks them (Jorge, 2026-11-23). What the collation reads; the
    laid-out page (`maquetada`), which is checked and edited against the scan, keeps them."""
    from foureditions.sources import gretil as gretil
    abbr = _BOOKS.get(book_no, ('',))[0]
    if not gretil.hay(abbr):
        return None
    if limpia and not cruda:
        from foureditions.sources import pts_clean
        pg = pts_clean.page(abbr, page_no)
        if pg is not None and FROM_XML:
            got = _from_xml(abbr, page_no)
            text = got.text
            if any(x.startswith('(') for x in got.editorial):
                # as `split_editorial` leaves it: tables that place a sign by its column count on it
                # (`collate._feer_groups`)
                text = re.sub(r'[ \t]{2,}', ' ', text)
            return {'page_no': pg.numero, 'head': pg.encabezado, 'unitext': text,
                    'apparatus': pg.aparato, 'editorial': got.editorial, 'corruption': got.corruption}
    else:
        pg = (gretil.reviewed().get((abbr, page_no)) or gretil.paginas(abbr).get(page_no)) \
            if cruda and abbr not in gretil.TRANSCRIBED else gretil.page(abbr, page_no)
    return None if pg is None else {'page_no': pg.numero, 'head': pg.encabezado,
                                    'unitext': pg.texto, 'apparatus': pg.aparato}


# ---------------------------------------------------------------- connection
_connection: Optional[sqlite3.Connection] = None


def connect(path: Optional[str] = None) -> sqlite3.Connection:
    """Return the read-only connection, opening it on first use."""
    global _connection
    if _of_gretil() and not path:      # do not open the database when reading GRETIL
        raise PTSError('la PTS se lee de GRETIL: la base de datos no se abre '
                       '(FOUREDITIONS_PTS=base para volver a ella)')
    if _connection is None or path:
        p = path or DB_PATH
        if not os.path.exists(p):
            raise PTSError(
                f'no encuentro la base en {p}. Se apartó el 2026-10-12 (la PTS se '
                f'lee de GRETIL, `PLAN-gretil.md`): está en `.trash/`, y para '
                f'volver a ella hay que traerla y poner FOUREDITIONS_PTS=base')
        _connection = sqlite3.connect(f'file:{p}?mode=ro', uri=True)
        _connection.row_factory = sqlite3.Row
    return _connection


def close() -> None:
    global _connection
    if _connection is not None:
        _connection.close()
        _connection = None


def _q(sql: str, args: tuple = ()) -> list[sqlite3.Row]:
    if _of_gretil():                 # return no database data when reading GRETIL
        raise PTSError('esto era de la base de datos y no está en GRETIL: la '
                       'búsqueda, el índice de contenidos, las concordancias de '
                       'página y las traducciones')
    return connect().execute(sql, args).fetchall()


# ---------------------------------------------------------------- books
# Correct names by book_no. Do NOT use books.s_name: two of 53 are incorrect
# (7 says "DN I" but is DN II; 30 repeats "Th & Th" but is Jātaka I), and
# 45 contains a spurious glyph. See DATABASE.md §12.
_BOOKS = {
    1: ('Vin I', 'Vinaya — Mahāvagga'),          2: ('Vin II', 'Vinaya — Cullavagga'),
    3: ('Vin III', 'Vinaya — Suttavibhaṅga I'),  4: ('Vin IV', 'Vinaya — Suttavibhaṅga II'),
    5: ('Vin V', 'Vinaya — Parivāra'),
    6: ('DN I', 'Dīgha Nikāya I'),               7: ('DN II', 'Dīgha Nikāya II'),
    8: ('DN III', 'Dīgha Nikāya III'),
    9: ('MN I', 'Majjhima Nikāya I'),           10: ('MN II', 'Majjhima Nikāya II'),
    11: ('MN III', 'Majjhima Nikāya III'),
    12: ('SN I', 'Saṃyutta Nikāya I'),          13: ('SN II', 'Saṃyutta Nikāya II'),
    14: ('SN III', 'Saṃyutta Nikāya III'),      15: ('SN IV', 'Saṃyutta Nikāya IV'),
    16: ('SN V', 'Saṃyutta Nikāya V'),
    17: ('AN I', 'Aṅguttara Nikāya I'),         18: ('AN II', 'Aṅguttara Nikāya II'),
    19: ('AN III', 'Aṅguttara Nikāya III'),     20: ('AN IV', 'Aṅguttara Nikāya IV'),
    21: ('AN V', 'Aṅguttara Nikāya V'),
    22: ('Khp', 'Khuddakapāṭha'),               23: ('Dhp', 'Dhammapada'),
    24: ('Ud', 'Udāna'),                        25: ('It', 'Itivuttaka'),
    26: ('Sn', 'Suttanipāta'),                  27: ('Vv', 'Vimānavatthu'),
    28: ('Pv', 'Petavatthu'),                   29: ('Th & Th', 'Theragāthā & Therīgāthā'),
    30: ('Ja I', 'Jātaka I (con Nidānakathā)'), 31: ('Ja II', 'Jātaka II'),
    32: ('Ja III', 'Jātaka III'),               33: ('Ja IV', 'Jātaka IV'),
    34: ('Ja V', 'Jātaka V'),                   35: ('Ja VI', 'Jātaka VI'),
    36: ('Nidd I', 'Mahāniddesa'),              37: ('Nidd II', 'Cūḷaniddesa'),
    38: ('Patis I', 'Paṭisambhidāmagga I'),     39: ('Patis II', 'Paṭisambhidāmagga II'),
    40: ('Ap', 'Apadāna'),                      41: ('Bv', 'Buddhavaṃsa'),
    42: ('Cp', 'Cariyāpiṭaka'),                 43: ('Dhs', 'Dhammasaṅgaṇī'),
    44: ('Vibh', 'Vibhaṅga'),                   45: ('Dhātuk', 'Dhātukathā'),
    46: ('Pp', 'Puggalapaññatti'),              47: ('Kv', 'Kathāvatthu'),
    48: ('Yam I', 'Yamaka I'),                  49: ('Yam II', 'Yamaka II'),
    50: ('Dukap', 'Duka-Paṭṭhāna'),             51: ('Tikap I', 'Tika-Paṭṭhāna I'),
    52: ('Tikap II', 'Tika-Paṭṭhāna II'),       53: ('Tikap III', 'Tika-Paṭṭhāna III'),
    54: ('Mil', 'Milindapañha'),
    55: ('Nett', 'Nettippakaraṇa'),   # from reviewed transcriptions, not GRETIL
    56: ('Peṭ', 'Peṭakopadesa'),      # like Nett (Jorge, 2026-11-10)
}


# ------------------------------------------------- the PTS apparatus
# CATALOG IN PROGRESS. Record, volume by volume, **the sigla used by each
# editor and their declared meanings**, read from that editor's preface. Only
# that: no conversion to project notation or combination across volumes.
#
# **PTS has no single glossary: it has one per volume.** This is concrete:
# almost every book had a different editor, decade and manuscript set; the
# first two cataloged volumes share no witness. Feer explicitly states
# —"If I had had the opportunity of using the Burmese MS. of the India Office
# Library, it would be B²"—, and that India Office manuscript is precisely
# Trenckner's `M`. Thus a single table for "the PTS" would already be false
# at the second volume.
#
# Letters belong to the editor and **are not project sigla**. Record them
# unchanged: `S` is Sinhala in Feer, Thai in our notation; `C` is commentary
# in Feer, Ceylon in ours; `M` is the Phayre manuscript in Trenckner,
# the Mon tradition in ours. Conversion remains undecided;
# the present task is cataloging.
#
# `reserve` records the editor's caveats about their own collation. This is
# substantive: if a witness is collated only for part of a volume, its
# silence elsewhere is evidence of nothing.
@cython.cclass
@dataclass(frozen=True)
class Apparatus:
    """Sigla of ONE PTS volume, according to its own preface."""
    editor: str
    year: int
    siglas: dict                   # editor's letter → declared meaning
    reserve: str = ''              # editor's caveats about their own collation
    source: str = ''               # source consulted

    def __str__(self) -> str:
        s = ' · '.join(f'{k} = {v}' for k, v in self.siglas.items())
        return f'{self.editor} {self.year}: {s}'


APPARATUS = {
    6: Apparatus(                                     # DN I
        editor='Rhys Davids y Carpenter', year=1890,
        siglas={
            'Sc': 'MS cingalés de J. E. Carpenter — la tabla de ESTE volumen '
                  'no lo define y remite a la Sumaṅgala Vilāsinī; se identifica '
                  'con la lista de DN III, que sí lo define',
            'Sd': 'SIN DEFINIR aquí. DN III lo da como el MS cingalés de T. W. '
                  'Rhys Davids, pero este volumen lista además `Sm` con esa '
                  'misma descripción: sin resolver',
            'St': 'MS cingalés, Colección Turnour, India Office — no lo define '
                  'este volumen; coincide en DN III y en el Majjhima de Chalmers',
            'Bm': 'MS birmano, Colección Real de Mandalay, India Office — no lo '
                  'define este volumen; coincide en DN III y en Chalmers',
            'Sm': 'MS en caracteres cingaleses propiedad del Prof. Rhys Davids',
            'Bp': 'el MS en caracteres birmanos de la Colección Phayre, India '
                  'Office — el mismo que Trenckner llama `M` en MN I',
        },
        reserve='CATASTRO INCOMPLETO Y ASÍ SE DECLARA: cuatro de las seis siglas '
                'no se definen en este volumen. Su tabla remite a otro libro —la '
                'introducción de la Sumaṅgala Vilāsinī, el comentario, publicado '
                'aparte—, que no se ha leído. O sea que el aparato de este '
                'volumen no se puede interpretar con este volumen. `Bp` sí '
                'consta: es el Phayre del India Office, el mismo códice que '
                'Trenckner llama `M`, así que un manuscrito vuelve a llevar dos '
                'letras, esta vez entre editores distintos. CORRECCIÓN: esta '
                'primera sigla se leyó «Se» en el escaneo, que es malo, y se '
                'advirtió de una colisión con el `Sᵉ` de este proyecto. Es `Sc`, '
                'el manuscrito de Carpenter, coeditor de los dos volúmenes, según '
                'la lista de DN III, que sí la define. La colisión no existe.\n'
                'De las cuatro sin definir, tres se identifican con la lista de '
                'DN III y con el Majjhima de Chalmers, que coinciden entre sí. '
                'La cuarta, `Sd`, NO se resuelve: DN III la da como el MS de '
                'Rhys Davids, y este mismo volumen lista aparte `Sm` con esa '
                'misma descripción. O Rhys Davids tenía dos cingaleses, o una de '
                'las dos siglas sobra. Hace falta la introducción de la Sumaṅgala '
                'Vilāsinī, que es donde este volumen dice que están definidas.',
        source='The Dīgha Nikāya, Vol. 1 … 1890.pdf, «Table of MSS. collated»'),
    7: Apparatus(                                     # DN II
        editor='Rhys Davids y Carpenter', year=1903,
        siglas={
            'Sc': 'MS cingalés de J. E. Carpenter',
            'Sd': 'MS cingalés de T. W. Rhys Davids',
            'St': 'MS cingalés, Colección Turnour, India Office',
            'Bm': 'MS birmano, Colección Real de Mandalay, India Office',
            'Sm': 'MS cingalés propiedad del Prof. Rhys Davids',
            'Bp': 'MS birmano de la Colección Phayre, India Office',
            'K':  'la edición IMPRESA siamesa; sus lecturas son las de MSS en '
                  'carácter kamboyano (jemer), según los editores',
        },
        reserve='«The MSS. we have used are the same as those used for the first '
                'volume», dicho por los propios editores: los mismos que DN I. '
                'Lo NUEVO es `K`, la edición siamesa, «whose readings (the '
                'readings of MSS. written in the Kambojian character) we have '
                'distinguished by the letter K». Y sus addenda dan las lecturas '
                'siamesas TAMBIÉN para el volumen I, «in passages where they '
                'seemed of particular interest or importance» — o sea que el '
                'volumen I acaba teniendo un testigo que su propia tabla no '
                'lista, y solo en los pasajes que a ellos les parecieron '
                'interesantes.',
        source='The Dīgha Nikāya, Vol. 2 … 1903.pdf, prefacio p. viii'),
    8: Apparatus(                                     # DN III
        editor='Carpenter', year=1910,
        siglas={
            'Sc': 'MS cingalés de J. E. Carpenter',
            'Sd': 'MS cingalés de T. W. Rhys Davids',
            'St': 'MS cingalés, Colección Turnour, India Office',
            'Bm': 'MS birmano, Colección Real de Mandalay, India Office, nº 40',
            'Br': 'texto IMPRESO birmano, Rangún',
            'K':  'texto IMPRESO siamés, edición del Rey de Siam',
            'Sum Scd': 'los MSS correspondientes de la Sumaṅgala Vilāsinī',
            'Sum Br':  'el texto correspondiente de la Sumaṅgala Vilāsinī',
        },
        reserve='NO son los mismos testigos que DN I y II, aunque el nikāya sea '
                'el mismo: Carpenter deja fuera `Sm` y `Bp` y mete `Br`, un texto '
                'impreso birmano de Rangún. Y este volumen SÍ define su tabla '
                'entera, en la cabecera del texto, a diferencia de DN I, que '
                'remitía a otro libro. Usa además siglas COMPUESTAS de forma '
                'sistemática, visibles en sus notas: `Bmr` es el acuerdo de `Bm` '
                'y `Br`, `Scd` el de `Sc` y `Sd`, `Sdt` el de `Sd` y `St`, y `SS` '
                'el de los cingaleses. Una sigla compuesta no es un testigo: es '
                'la coincidencia de varios, y contarla como uno los duplicaría.',
        source='PTS-Digha-Nikaya-Vol-III-Carpenter-1910.pdf, cabecera del texto'),
    9: Apparatus(                                     # MN I
        editor='Trenckner', year=1888,
        siglas={
            'A': 'MS de Copenhague nº VI (carácter cingalés)',
            'M': 'MS Phayre, India Office Library (carácter birmano)',
        },
        reserve='Lo que dice de M vale para los dos primeros tercios; el último '
                'paṇṇāsaka quedó sin cotejar.',
        source='PTS-Majjhima-Nikaya-Vol-I-Trenckner-1888.pdf, prefacio'),
    10: Apparatus(                                    # MN II
        editor='Chalmers', year=1898,
        siglas={
            'Sk': 'MS de Copenhague nº VI (cingalés) — el mismo que en el '
                  'volumen I se llamó «A»',
            'St': 'MS Turnour (cingalés), India Office Library; «intimately '
                  'related to Sk»',
            'Bm': 'MS de Mandalay (birmano), India Office Library',
            'Si': 'la edición IMPRESA del Rey de Siam (carácter siamés)',
            'Bu': 'el comentario de Buddhaghosa (Papañca-Sūdanī), citado de un '
                  'MS cingalés en poder del editor',
        },
        reserve='El movimiento inverso al de Feer, y también declarado: allí una '
                'letra pasa a nombrar dos manuscritos; aquí un manuscrito pasa a '
                'llevar dos letras — el Copenhague nº VI es `A` en el volumen I y '
                '`Sk` en el II, y la propia lista lo dice. Su `Bm` tampoco es la '
                '`M` de Trenckner: los dos son birmanos del India Office, pero '
                'aquel es el Phayre y este el de Mandalay. Y `Si` es la primera '
                'EDICIÓN IMPRESA que aparece en este catastro, la del Rey de Siam '
                '(Chulalongkorn); NO consta que sea el Syāmaraṭṭha que este '
                'proyecto tiene, que es posterior, y darlas por la misma sin '
                'comprobarlo sería inventar un testigo. La página consultada trae '
                'solo la lista de manuscritos: el editor y el año no salen de '
                'ella.',
        source='2015.56926.Majjhima-nikaya-Vol2.pdf, «Manuscripts consulted» '
               '(el editor y el año, de otra fuente)'),
    11: Apparatus(                                    # MN III
        editor='Chalmers', year=1899,
        siglas={
            'Sk': 'MS de Copenhague nº VI (cingalés) — «as defined at the '
                  'beginning of Volume II»',
            'St': 'MS Turnour (cingalés), India Office Library',
            'Bm': 'MS de Mandalay (birmano), India Office Library',
            'Si': 'la edición IMPRESA del Rey de Siam (carácter siamés)',
            'Bu': 'el comentario de Buddhaghosa (Papañca-Sūdanī)',
            'Sy': 'MS cingalés de la Kandy Oriental Library, prestado por J. B. '
                  'Yatawara de Gampola; «closely related to Sk and St»',
        },
        reserve='El PRIMER volumen estable del catastro: no redefine nada, se '
                'remite explícitamente al volumen II y añade un testigo. Firma '
                '«R. C.» —Robert Chalmers—, lo que corrobora desde dentro la '
                'atribución del volumen II, que allí hubo que traer de fuera. '
                'Y trae un dato sobre INDEPENDENCIA de testigos que no había '
                'salido: sus tres cingaleses están emparentados entre sí —`St` '
                'es «intimately related» a `Sk` y `Sy` «closely related» a los '
                'dos—, así que su acuerdo pesa menos de lo que sugiere el '
                'recuento. Tres manuscritos de una familia no son tres testigos.',
        source='2015.318636.Majjhima-nikaya-.pdf, «Manuscripts consulted»'),
    17: Apparatus(                                    # AN I
        editor='Morris', year=1885,
        siglas={
            'T':   'MS Turnour (carácter cingalés), India Office Library — el '
                   'mismo que Chalmers y el Dīgha llaman `St`',
            'Ba':  'nº 2276 (escritura cingalesa) de los MSS orientales de la '
                   'Biblioteca del British Museum',
            'Bb':  'nº 2412 (carácter cingalés) de la misma colección',
            'Ph':  'MS Phayre (escritura birmana), India Office Library — el '
                   'mismo que Trenckner llama `M` y Rhys Davids `Bp`',
            'Com (1)': 'el comentario de Buddhaghosa (colección Turnour), India '
                       'Office Library',
            'Com (2)': 'otro MS de esa misma obra, de la colección del propio '
                       'editor; «of the same type as the Turnour copy», así que '
                       'no es un testigo independiente del anterior',
        },
        reserve='El MS Phayre lleva ya TRES letras en tres editores: `M` en '
                'Trenckner, `Bp` en Rhys Davids y `Ph` aquí. Y el Turnour, dos: '
                '`St` en el Dīgha y el Majjhima, `T` aquí. Morris declara además '
                'que existe una edición ANTERIOR de la PTS de los dos primeros '
                'nipātas (1883), retirada de hecho: «it was not well received on '
                'account of the numerous contractions used in the text» — o sea '
                'que hay dos textos PTS distintos del mismo material, y este los '
                'sustituye.',
        source='PTS-Anguttara-Nikaya-part-I-Morris-1885.pdf, «Preliminary remarks»'),
    18: Apparatus(                                    # AN II
        editor='Morris', year=1888,
        siglas={
            'S. T.':   'MS Turnour (escritura cingalesa) — el mismo que en AN I '
                       'llamó `T`',
            'S. D.':   'MS de la propia colección del editor (cingalés)',
            'S. M.':   'otro MS de su propia colección (cingalés) — se distingue '
                       'de `S. D.` solo por la letra: la descripción es idéntica',
            'S. Com.': 'el comentario (cingalés), de su propia colección',
            'S. Tr.':  'el MS de Copenhague, PERO A TRAVÉS de la transcripción '
                       'del Dr. Trenckner — no el códice, sino su copia',
            'B. K.':   'los MSS birmanos 122 Y 123 de la King\'s Collection, '
                       'India Office: UNA sigla para DOS manuscritos',
        },
        reserve='El mismo editor cambia su sistema entero entre un volumen y el '
                'siguiente: de letras sueltas (`T`, `Ba`, `Ph`) a formas '
                'compuestas `S.`/`B.` Desaparecen el Phayre y los dos del '
                'British Museum; el Turnour sigue, con otra forma. Dos cosas de '
                'fondo: (1) `S. Tr.` es un testigo MEDIADO —el Copenhague leído '
                'en la transcripción de Trenckner, que es quien lo edita en MN I '
                'como `A`—, así que un acuerdo entre aquel `A` y este `S. Tr.` '
                'NO son dos testigos: es el mismo códice a través del mismo '
                'hombre. Y (2) `B. K.` es una sigla para DOS manuscritos, sin '
                'declararse como acuerdo: cuando aparece no se sabe si leen los '
                'dos o uno.',
        source='PTS-Anguttara-Nikaya-part-II-Morris-1888.pdf, «Abbreviations»'),
    19: Apparatus(                                    # AN III
        editor='Hardy', year=1895,
        siglas={
            'M':  'los MSS de la colección Mandalay nos. 125 Y 130 (birmano), '
                  'India Office Library: UNA sigla para DOS manuscritos',
            'Ph': 'MS Phayre (caracteres birmanos), India Office Library — el '
                  'mismo códice que Trenckner llama `M`, Rhys Davids `Bp` y '
                  'Morris `Ph`. Cfr. JPTS 1882, p. 60 nº 14',
            'T':  'MS Turnour (caracteres cingaleses), fol. ṭi sqq., India '
                  'Office Library. Cfr. JPTS 1882, p. 72 nº 29',
            'M6': 'MS Morris (escritura cingalesa), fol. jṛ1 sqq.',
            'M7': 'MS Morris (caracteres cingaleses), fol. ṭhu sqq.',
            'M8': 'MS Morris (escritura BIRMANA). Solo contiene varias hojas NO '
                  'CONSECUTIVAS del Chakka-Nipāta',
            'S':  'la edición siamesa, hecha por orden del actual rey de Siam',
        },
        reserve='La lista formal que AN IV y AN V delegan aquí; leída, cierra esa '
                'delegación. Cuatro cosas que declara: (1) `M` cubre DOS '
                'manuscritos, como el `B. K.` de Morris. (2) APARTA un testigo '
                'por redundante —los Mandalay 124 y 126, «being but a duplicate '
                'of the former, OR VICE VERSA»—, y el «or vice versa» dice que ni '
                'él sabía cuál copia a cuál. (3) Las signaturas que da son las '
                'VIEJAS: el catálogo nuevo de los Mandalay, de Fausböll, aún no '
                'se había presentado, así que 125/130/124/126 no son las '
                'referencias de hoy. (4) `M8` solo trae hojas sueltas del '
                'Chakka-Nipāta, así que su silencio fuera de ahí no es '
                'testimonio: es que ese códice no llega. Los `M6`-`M8` están ya '
                'en la Royal Asiatic Society, que es de donde AN IV los toma como '
                '`Ms`, y `M8` es el «sexto MS» que AN V dice haber tenido solo '
                'para parte del nipāta sexto: las dos declaraciones cuadran.',
        source='PTS-Anguttara-Nikaya-part-III-Hardy-1895.pdf, prefacio'),
    20: Apparatus(                                    # AN IV
        editor='Hardy', year=1899,
        siglas={
            'Ms': 'el «Morris-MS.» en la Royal Asiatic Society: los manuscritos '
                  'personales de Morris, que a su muerte fueron a parar allí. '
                  'Solo sirvió para los dos primeros nipātas',
        },
        reserve='DELEGA: «I have made use of the same MSS. that had been '
                'previously employed (see Preface to Part III)», y ese prefacio '
                'SÍ está catastrado, así que la delegación queda cerrada: son '
                '`M`, `Ph`, `T`, `M6`, `M7`, `M8` y `S`. La única sigla '
                'que define aquí es `Ms`, y es la que más dice: los manuscritos '
                'de la colección privada de Morris —los `S. D.`, `S. M.` y '
                '`S. Com.` de AN II— acaban en la Royal Asiatic Society y Hardy '
                'los usa desde allí. La continuidad física entre volúmenes existe '
                'y las siglas la ocultan del todo. Además avisa de que ese '
                'testigo solo le sirvió para dos nipātas.',
        source='PTS-Anguttara-Nikaya-part-IV-Hardy-1899.pdf, prefacio (firmado '
               'solo «The Editor»; la atribución a Hardy la aporta Jorge: Morris '
               'murió antes del volumen IV)'),
    21: Apparatus(                                    # AN V
        editor='Hardy', year=1900,
        siglas={
            'T':  'MS Turnour — el mismo que Morris llamó `T` y `S. T.`',
            'M6': 'MS 6 de la colección Morris (cingalés)',
            'M7': 'MS 7 de la colección Morris (cingalés)',
            'M8': 'MS 8 de la colección Morris, este BIRMANO; «agrees more '
                  'conspicuously with the Sinhalese MSS. than any other of our '
                  'Burmese MSS.»',
        },
        reserve='Las siglas de arriba son las que se le ven en uso en este '
                'prefacio; la lista formal está en el de AN III («the same five '
                'MSS. … sub 1—5»), que SÍ está catastrado: son `M`, `Ph`, `T`, '
                '`M6`, `M7` —los cinco— y `M8` el sexto. Declara que esos cinco son '
                'IDÉNTICOS a los que usó Morris en I y II, más un sexto para parte '
                'del nipāta VI y todo el VII y VIII, más la edición siamesa. Y '
                'declara lo que NO cotejó: los dos del British Museum que sí usó '
                'Morris, «it was impossible for me to make a longer stay in London '
                'to collate them» — o sea que en III-V esos dos testigos callan '
                'por no haberse mirado. TRES VERSIONES, dice: cingalesa, birmana y '
                'siamesa, esta última «represented only by the edition of the '
                'present King of Siam» y «representing in itself a whole set of '
                'MSS», en posición intermedia entre las otras dos. Los dos grupos '
                'difieren más entre sí que cualquiera de ellos de la siamesa. Y un '
                'aviso textual de fondo: en los birmanos «a remedy against such '
                'perplexities was employed … by borrowing an expression from the '
                'commentary» — contaminación desde el comentario hacia el texto, '
                'así que un acuerdo birmano-comentario puede no ser testimonio '
                'independiente. Contra Morris, que prefería los cingaleses, Hardy '
                'se niega a generalizar: «there are numerous passages where the '
                'Burmese MSS. have preserved the correct reading».',
        source='PTS-Anguttara-Nikaya-part-V-Hardy1900.pdf, prefacio pp. III-XI'),
    12: Apparatus(                                    # SN I
        editor='Feer', year=1884,
        siglas={
            'B':  'MS de la Bibliothèque Nationale, París (birmano)',
            'S1': 'MS de Copenhague (cingalés)',
            'S2': 'MS del British Museum (cingalés)',
            'S3': 'MS del Dr. Morris (cingalés)',
            'SS': 'el acuerdo de S1, S2 y S3 — no es un testigo, es su suma',
            'C':  'MS de la Sāratthappakāsinī, el comentario (siamés)',
        },
        reserve='Cinco manuscritos en total. No usó el birmano del India Office '
                '—el que Trenckner llama M—: «it would be B², the Parisian MS. '
                'being B¹». Declara además que no recoge todas las lecturas: '
                'descarta las meramente ortográficas, y en particular la '
                'cantidad de a, i, u.',
        source='PTS-Samyutta-Nikaya-Vol-1-Feer-1884.pdf, introducción p. xii'),
    13: Apparatus(                                    # SN II
        editor='Feer', year=1888,
        siglas={
            'B':  'MS birmano de la Bibliothèque Nationale (nº 71 del «Fonds Pāli»)',
            'S1': 'MS cingalés de la Biblioteca Real de Copenhague',
            'S3': 'MS cingalés de la Bibliothèque Nationale (nº 634 del «Fonds Pāli»)',
            'C':  'comentario al Nidāna-vagga, MS cingalés de la Bibliothèque '
                  'Nationale (nº 73 del «Fonds Pāli», nº 146 del catálogo de Burnouf)',
        },
        reserve='Cuatro manuscritos, no cinco: `S2` no se usa en este volumen. '
                'Y el propio Feer avisa de que REUTILIZA la letra `C` para otro '
                'manuscrito distinto del que así llamó en el volumen I — «although '
                'the two MSS. are very different from each other, the first being '
                'Siamese and the second Singhalese». Su `S3` también nombra aquí '
                'otro códice que allí (allí «el MS del Dr. Morris», aquí el nº 634 '
                'de la Bibliothèque Nationale), y eso NO lo advierte él: es '
                'observación de este catastro y queda sin resolver.',
        source='PTS-Samyutta-Nikaya-Vol-2-Feer-1888.pdf, introducción p. xii'),
    14: Apparatus(                                    # SN III
        editor='Feer', year=1890,
        siglas={
            'B':  'MS birmano de París',
            'S1': 'MS cingalés de Copenhague',
            'S3': 'MS cingalés de París',
        },
        reserve='«The MSS. which I used are the same as before», pero con dos '
                'ausencias que declara: `S2` —el cingalés de Londres, British '
                'Museum— «I could not reach», y del comentario no tuvo ningún '
                'manuscrito, así que `C` no existe en este volumen: «The useful '
                'help of the commentary… has unfortunately failed me for this '
                'one». Avisa además de que prefiere «the shortest abbreviation» '
                'y de que en `S1` las secciones Kilesa- y Nāga- están revueltas '
                'por un copista hasta ser ininteligibles.',
        source='PTS-Samyutta-Nikaya-Vol-3-Feer-1890.pdf, introducción pp. xii-xiii'),
    15: Apparatus(                                    # SN IV
        editor='Feer', year=1894,
        siglas={
            'S1': 'MS cingalés de Copenhague — impreso «C1» en las notas',
            'S3': 'MS cingalés de París (Bibl. nat.) — impreso «C3» en las notas',
            'B1': 'MS birmano de París (Bibl. nat.)',
            'B2': 'MS birmano propiedad del propio Feer',
        },
        reserve='`B` se desdobla: Feer consigue un segundo manuscrito birmano, el '
                'suyo. No es el del India Office que había reservado como `B2` en '
                'el volumen I. Sigue sin `S2` —el cingalés de Londres— y sin '
                'comentario. De `B2` advierte que está mutilado y le faltan hojas '
                '(ga–gā = 25,26 y ṅe–ṅai = 55,56), que **solo contiene la segunda '
                'mitad** de la compilación (Saḷāyatana- y Mahā-vaggos), que «the '
                'blunders are not scarce» y que un dueño anterior le hizo '
                'correcciones a lápiz. CUIDADO AL LEER SUS NOTAS: en esta edición '
                'corregida el aparato imprime `C` donde Feer escribió `S` —«I have '
                'changed S to C in the notes throughout, in accordance with '
                'present-day convention. PJ»—, así que la lista de la introducción '
                'y las siglas del pie no coinciden.',
        source='SNIVcorrected.pdf, introducción pp. viii-ix'),
    16: Apparatus(                                    # SN V
        editor='Feer', year=1898,
        siglas={
            'S1': 'MS cingalés de Copenhague',
            'S3': 'MS cingalés de la Bibliothèque nationale (París)',
            'B1': 'MS birmano de la misma (París)',
            'B2': 'MS birmano propiedad del propio Feer',
        },
        reserve='Los mismos cuatro del volumen IV, los cuatro con lagunas en '
                'esta parte. `S1` tiene «an avowed gap»: la cuarta parte de la '
                'hoja nai, la hoja no entera y la primera mitad de nau se '
                'dejaron en blanco. `B2` está «very deficient in this part, as '
                'many sheets are wanting», y sus cuatro últimas hojas son de '
                'otra mano y de tan poco fiar que apenas las usó. Sigue sin '
                '`S2` —solo pudo consultarlo en las pp. 1-144 del volumen I— y '
                'solo tuvo el comentario para los vaggas Sagātha y Nidāna. '
                'Declara además que NO tuvo ni un manuscrito siamés: «especially '
                'Siamese MSS., which were wanting altogether». Su regla: no '
                'insertar en el texto ninguna palabra que no esté en los '
                'manuscritos, y dar todas las lecturas aunque sean erratas '
                'evidentes — aunque admite haber omitido alguna «exceptionally '
                'and unwillingly».',
        source='PTS-Samyutta-Nikaya-Vol-5-Feer-1898.pdf, introducción pp. VII-VIII'),
}

# Footnote sigla do not always match those declared in the introduction.
# In SN IV, a modern corrector changed `S` to `C` throughout the apparatus
# and stated this in a footnote; interpreting those notes through the
# introduction's list misreads every occurrence. Record separately from `siglas`:
# this is the edition's practice, not the editor's declaration.
IN_NOTES = {
    15: {'S1': 'C1', 'S3': 'C3'},
}

# NUMBERING differences declared by an editor. Separate from sigla, but
# relevant to this project's alignment by canonical identifier:
# if two sources number a vagga's suttas differently,
# `AN 7.17` does not identify the same text in both.
# Pages with apparatus in each `tipitaka.sqlite` volume, measured on
# 2026-08-12 for the four principal nikāyas. Around 90 % in fifteen of
# sixteen volumes… but ZERO in MN I, 0 of 524.
#
# No failure or loss: **Trenckner placed his apparatus at the book's end**,
# not at each page's foot (Jorge, 2026-08-12); the database model —a note
# tied to its page— cannot represent it. Documented because the gap is real
# for consumers querying MN I variants, and because this project has worked
# most extensively on this volume: all its Majjhima examples
# come from it.
#
# PENDING Jorge's decision: recovery requires reading and locating the printed
# appendix, a separate task outside this catalog.
WITHOUT_FOOTER_APPARATUS = {
    9: 'MN I (Trenckner): 0 de 524 páginas con aparato en la base. Su aparato '
       'va al FINAL del libro, no al pie. Pendiente.',
}

NUMBERING = {
    20: 'Hardy (AN IV): el comentario y esta edición no numeran igual. «In the '
        'Sattaka-Nipāta, Vagga II the Commentary counts No. XVII as sattame, '
        'aṭṭhame, navame» — donde esta edición pone un sutta, el comentario '
        'pone tres, así que a partir de ahí sus números se separan hasta '
        'reencontrarse al final del vagga: los XXVIII-XXX de esta edición son '
        'el XXX del comentario. Y la regla general: «In every Vagga the '
        'Commentary counts from one to ten or eleven». Hardy sigue su propia '
        'numeración, no la del comentario, y lo declara.',
    21: 'Hardy (AN V) lo detalla más y juzga: en el Dasaka-Nipāta el comentario '
        'parte su nº XXXI en dos desde el §4, con lo que «our No. XXXII '
        'corresponds with No. XXXIII of the commentary, and our No. XXXIII with '
        'its No. XXXIV», y las dos numeraciones no vuelven a cuadrar hasta el '
        'XL. En el Ekādasaka-Nipāta el comentario une sus nos. VII y VIII y '
        'cuenta diez suttas en el primer vagga, no once. «The divisions of the '
        'commentary are apparently wrong», dice, y sigue la suya.',
}

# A work's unit count is not stable either, and this project counts units.
# Record each editor's declaration without adjudicating.
COUNT = {
    21: 'Hardy (AN V): un «versus memorialis» atribuye al Aṅguttara 9.557 '
        'suttas, y de hecho hay «at most about 2344», que es lo que ya conocía '
        'Buddhaghosa en el siglo V. Añade además un apéndice con los suttas que '
        'aparecen DOS O MÁS VECES dentro del propio Aṅguttara, y otra lista '
        'aparte con los que tratan el mismo asunto una vez en breve y otra en '
        'extenso. Un recuento de unidades del AN depende de qué se haga con '
        'esas repeticiones, y las repeticiones están declaradas.',
}

# ------------------------------------------------- whose peyyāla it is
# From the SN III preface (Feer 1890, §VII), a substantive printing detail:
#
#   «the symbols ‖pa‖ ‖la‖, PECULIAR TO THE BURMESE MS., point out the
#    abridgments AS THEY ARE IN THAT MS., the text being complete or less
#    abbreviated in the Simhalese ones»
#
# Thus in Feer's Saṃyutta, **`pa` and `la` are not PTS printing policy:
# they reproduce the Burmese manuscript's abbreviations**, exactly as
# written there; at those locations the Sinhala manuscripts have full
# or less abbreviated text.
#
# This affects interpretation of an Eᵉ `abbr.` in this nikāya. The project
# had measured Feer's isolated `pe`/`la` without any ellipsis and treated
# this as editorial practice across those volumes; the editor attributes
# it to ONE manuscript. Its effect on the apparatus remains unmeasured;
# no change follows: the finding is recorded where it can be found.
PEYYALA_DECLARED = {
    14: 'Feer: ‖pa‖ y ‖la‖ son del manuscrito birmano, no de la edición; los '
        'cingaleses traen el texto completo o menos abreviado (SN III, §VII).',
    15: 'Feer, con dos birmanos ya en la mano, lo confirma y lo precisa: «the '
        'Singhalese mss, on one side, and the Burmese, on the other, have '
        'respectively their special and peculiar mode of abridging», y las '
        'abreviaturas de los dos birmanos no difieren esencialmente entre sí. '
        'Añade que la discrepancia entre sus dos birmanos es mayor que entre '
        'sus dos cingaleses (SN IV, §II).',
    17: 'Morris declara su POLÍTICA y por qué la cambió: la edición PTS de 1883 '
        'de los dos primeros nipātas «was not well received on account of the '
        'numerous contractions used in the text. In the present work only a few '
        'pe\'s or . . . . have been employed». Dos cosas que se siguen de ahí: '
        'las formas de AN I son `pe` Y las series de puntos, las dos declaradas '
        'por el editor; y la cantidad de abreviación en la PTS es una DECISIÓN '
        'editorial que cambió por la reacción de sus lectores, no una propiedad '
        'del texto. Cuadra con lo medido por volumen en CLAUDE.md: AN I 140,7 '
        '«. . . pe . . .» por 10.000 palabras frente a 11,2 de puntos sueltos, y '
        'AN II al revés, 25,3 frente a 94,8.',
    16: 'Feer dicta la GRAMÁTICA completa (SN V, §III): «As the singhalese MSS. '
        'note abridgments by the sign pe, the burmese by la or pa, these tokens, '
        'in the present book, when isolated, are enough to assign abridgments to '
        'their respective MSS.; when joined, to show that the abridgments are '
        'common to all the MSS. Abridgments between brackets, and without either '
        'pe, la, or pa, exist in the MSS., but have none of those 3 marks.»',
}

# Feer's declared grammar for SN V, written as rules rather than prose,
# specifying what a future measurement would need to test.
#
# **`pe` and `la`/`pa` are NOT variants of one mark**: they identify WHICH
# manuscript FAMILY abbreviates. The project currently treats them as one PTS
# vocabulary —`peyyala.FORMAS` groups `pe` and `la` under `pts`—, consistent
# with corpus measurements made without the preface. With that preface,
# each Saṃyutta mark is an attribution.
#
# NO CHANGE FOLLOWS. Project rule: document the defect, do not fix it.
# Two concrete reasons to leave it here: Feer states the grammar applies
# "in the present book", volume V; extending it to the other four would
# repeat precisely the glossary mixing this catalog exists to prevent;
# and its effect on the apparatus is unmeasured.
PEYYALA_GRAMMAR = {
    16: {
        'pe':        'abrevian los manuscritos CINGALESES',
        'la':        'abrevian los BIRMANOS',
        'pa':        'abrevian los BIRMANOS',
        'juntas':    'la abreviación es común a TODOS los manuscritos',
        'corchetes': 'la abreviación existe en los manuscritos pero NO lleva '
                     'ninguna de las tres marcas',
    },
}


def sigla_of(libro) -> Optional[Apparatus]:
    """A volume's declared apparatus, or None if not yet cataloged.

    None means "preface not read", **not** "has no sigla". Confusing these
    states would interpret an uncataloged volume's silence as an editor
    citing no witnesses.
    """
    n = libro if isinstance(libro, int) else book(libro).book_no
    return APPARATUS.get(n)
_BY_ABBR = {a.lower(): n for n, (a, _) in _BOOKS.items()}


@cython.cclass
@dataclass(frozen=True)
class Book:
    book_no: int
    abbr: str
    title: str
    first_page: int
    last_page: int
    edition: str = MULA

    def __str__(self) -> str:
        return f'{self.abbr} ({self.title}), pp. {self.first_page}–{self.last_page}'


_BOOK_TABLE: dict = {}


def books(edition: str = MULA) -> list[Book]:
    """All edition volumes, in order. Cached by edition and source
    (2026-11-01): `book()` rebuilt them on every call, traversing each GRETIL
    volume's pages for its first and last page."""
    k = (edition, _of_gretil())
    if k not in _BOOK_TABLE:
        _BOOK_TABLE[k] = tuple(_books(edition))
    return list(_BOOK_TABLE[k])


def _books(edition: str = MULA) -> list[Book]:
    if _of_gretil():
        from foureditions.sources import gretil as gretil
        if edition != MULA:
            return []
        out = []
        for no in sorted(_BOOKS):
            abbr, title = _BOOKS[no]
            if gretil.hay(abbr):
                ns = gretil.numbers(abbr)
                if abbr in gretil.TRANSCRIBED:      # scan range, whether or not pages have been reviewed
                    from foureditions.sources import transcriptions
                    ns = list(transcriptions.SCAN_LIMITS[abbr])
                    # …but only book text (`transcripciones.TEXT`: Nett ends on
                    # p. 193). Previously the last unit's window extended beyond p. 193, saw
                    # "unreviewed" pages and excluded all PTS text (Nett 37, 2026-11-11).
                    if abbr in transcriptions.TEXT:
                        a, b = transcriptions.TEXT[abbr]
                        ns = [max(ns[0], a), min(ns[-1], b)]
                out.append(Book(no, abbr, title, min(ns), max(ns), edition))
        return out
    rows = _q('SELECT book_no, beg_page, end_page FROM books WHERE edition=? '
              'ORDER BY book_no', (edition,))
    out = []
    for r in rows:
        abbr, title = _BOOKS.get(r['book_no'], (f'#{r["book_no"]}', ''))
        if edition != MULA:                     # commentaries have no name
            abbr, title = f'#{r["book_no"]}', ''
        out.append(Book(r['book_no'], abbr, title, r['beg_page'], r['end_page'], edition))
    return out


def book(ref: Union[int, str], edition: str = MULA) -> Book:
    """A volume by number (9) or abbreviation ('MN I', case-insensitive)."""
    no = ref if isinstance(ref, int) else _BY_ABBR.get(str(ref).strip().lower())
    if no is None:
        raise PTSError(f'no conozco el volumen {ref!r}; prueba con pts.books()')
    for b in books(edition):
        if b.book_no == no:
            return b
    raise PTSError(f'el volumen {no} no existe en la edición {edition!r}')


# ---------------------------------------------------------------- text
# Footnote calls attach to the end of a WORD, so lookbehind requires a
# letter, not a "word character": with (?<=\w), 30 in "[330]" follows 3,
# also a \w, and stanza 330 becomes stanza 3.
_FOOTNOTE_DIGITS = re.compile(r'(?<=[^\W\d_])\d+')
_FOLIO = re.compile(r'\[F\.[^\]]*\]')
_BRACES = re.compile(r'[{}]')
# **Braced text is NOT in the printed book** (Jorge, 2026-10-11:
# "this must be verifiable against a scan, but the errors do not appear
# in the scan… treat them as nonexistent"). The database braces the
# CORRECTED form instead of the print: MN I 4 prints `mā maññi … mā abhinandi`,
# while the database has `mā {maññī} … mā {abhinandī}` (seen in the Trenckner
# 1888 scan; one case, called a "variant reading" by database documentation).
# The printed form is absent from the database, so it cannot be returned;
# removing the word would falsely assert "PTS omits" where print has text.
# Instead, `Page.text` retains the word, `Page.without_braces` removes it, and
# their difference tells `collate` which words cannot be attributed to PTS.
# There are 2,426 braces across the 16 volumes of the four nikāyas
# (DN I 602, DN II 623, DN III 380).
_BRACE = re.compile(r'\{[^{}]*\}')
# **`{cross}` and `{dblcross}` are editorial daggers, not words** (2026-11-02): GRETIL uses
# these for † and ‡ marking corrupt passages (40 in GRETIL: MN I 172, Nidd I,
# Ap, Yam). Treating braces as readings (`collate.LLAVES_SON_LECTURA`) sent them into
# collation attached to words (`Eᵉ coditocross`); render the actual signs, as in
# Jorge's corrected Sutta Nipāta (`† to †`).
_CROSS = re.compile(r'\{(dbl)?cross\}')


def clean(text: str, sin_llaves: bool = False) -> str:
    """Remove `unitext` layout: footnote calls (digits attached to words),
    folio marks [F.n] and variant-reading braces {like this}.

    Retain brace contents —or remove them entirely with `without_braces`— and
    stanza numbers [123], which are text, not layout. Normalize newlines
    to '\\n'.
    """
    if not text:
        return ''
    text = _CROSS.sub(lambda m: ' ‡ ' if m.group(1) else ' † ', text)
    if sin_llaves:
        text = _BRACE.sub(' ', text)
    text = _FOLIO.sub('', text)
    text = _FOOTNOTE_DIGITS.sub('', text)
    text = _BRACES.sub('', text)
    return text.replace('\r\n', '\n').replace('\r', '\n')


# The edition prints editorial instructions within its text, always in
# parentheses and English: "(repeat from p. 85, l.30 to p. 87, l.26, with Mahānāma
# substituted for bhikkhave)", "(the same three cases are repeated here)". This is
# the editor speaking, not Pāli or a reading. Readers should be able to obtain
# text without these instructions and request them separately.
#
# Two signals, neither sufficient alone: letters or digits absent from Pāli
# —f, w, q, x, z and digits—, plus a few English words spelled using letters
# also found in Pāli, which the first test misses.
_NO_PALI = re.compile(r'[fwqxz0-9]')
_ENGLISH = re.compile(
    r'\b(the|and|are|is|as|in|of|to|for|from|with|here|above|below|same|each|'
    r'three|times|case|cases|repeat|repeated|read|omitted|substituted|being|'
    r'remaining|again|made|alternate|invariable|reply|then|replaces|see|note|'
    r'page|line|first|second|last|following|preceding|succession|turn|but|'
    r'omit|adds|add|instead|rest|end|whole|down)\b', re.IGNORECASE)
_PARENTHESES = re.compile(r'\([^)]{0,400}\)')


def _is_editorial(parentheses: str) -> bool:
    return bool(_NO_PALI.search(parentheses) or _ENGLISH.search(parentheses))


def split_editorial(text: str) -> tuple:
    """(text without editorial notes, notes). See `_is_editorial`."""
    notes = [m.group(0) for m in _PARENTHESES.finditer(text or '')
             if _is_editorial(m.group(0))]
    if not notes:
        return (text or ''), ()
    limpio = _PARENTHESES.sub(lambda m: '' if _is_editorial(m.group(0)) else m.group(0),
                             text or '')
    return re.sub(r'[ \t]{2,}', ' ', limpio), tuple(notes)


# Hardy's Nettippakaraṇa (PTS, 1902) labels sections with non-Pāli headings absent from
# other editions: "§ 1. Desanā-hāra.", letters "a)", "b)"…"p)", doubled letters
# "aa)", "bb)" at the next level at paragraph starts, and isolated capitals ("A.", "B.", "C." above
# Hāravibhaṅga, Hārasampāta, Nayasamuṭṭhāna). Measured on pp. 1–193 (2026-11-11): about 90 labels,
# 32 "§" signs and 3 capitals entered collation as words. Remove only in this book (Jorge, 2026-11-11:
# "clean it and then we will see what remains"), along with other editorial notes.
_NETT_HEADINGS = re.compile(r'(?m)^[ \t]*([a-z])\1?\)[ \t]+|§[ \t]*\d+[ \t]*\.?[ \t]*|^[ \t]*[A-H]\.[ \t]*$')


def _without_headings(abbr: str, body: str, notas: tuple) -> tuple:
    if abbr != 'Nett':
        return body, notas
    quitados = tuple(m.group(0).strip() for m in _NETT_HEADINGS.finditer(body))
    if not quitados:
        return body, notas
    return _NETT_HEADINGS.sub('', body), tuple(notas) + quitados


_L_BEFORE_VELAR = re.compile(r'[ḷḶ](?=([kKgG]))')


def fix_head(head: str) -> str:
    """Repair printed headers: ḷ → ṅ, but only before k/g.

    In 915 pages, `head` mistransliterates ṅ as ḷ (AḷGUTTARA). Replacement
    must be conditional: Pāli ṅ occurs only before velars; of 931 field
    occurrences of ḷ, 911 precede k/g (corrupt), 20 do not (CŪḶA-, legitimate).
    Unconditional replacement turns Cūḷagosiṅga into Cūṅagosiṅga.
    See DATABASE.md §4.1.

    Headers use capitals, with corrupt lowercase ḷ embedded among them;
    determine ṅ's case from the next letter: AḷGUTTARA → AṄGUTTARA;
    lowercase saṅgha is repaired as saṅgha.
    """
    return _L_BEFORE_VELAR.sub(
        lambda m: 'Ṅ' if m.group(1).isupper() else 'ṅ', head or '')


# ---------------------------------------------- editorial amendments
# PTS text consists of TWO files. Its editor corrects through the neighboring
# project's viewer; corrections go to a separate `correcciones.sqlite` layer,
# not `tipitaka.sqlite`, so refreshing the database with `cp` does not erase
# that work. Its reader sees database PLUS layer. Reading the database alone
# —as this module formerly did— means reading text already amended by
# its own editor.
#
# The layer is optional: if absent, preserve the module's existing behavior.
# Not silently: `emendations()` reports its presence and contents.
CORRECTIONS_PATH = project_path('correcciones.sqlite')

# `edition=mula|book_no=9|page_no=26`. Edition is part of the key and NOT ignored:
# the neighboring project uses it to distinguish canonical book 1 from
# commentary book 1, separate works. Unexpected key formats are not applied
# and are counted separately: no guessing here.
_EMENDATION_KEY = re.compile(r'^edition=([^|]+)\|book_no=(\d+)\|page_no=(\d+)$')

_EMENDATION = None                     # None = not examined yet


@cython.cclass
@dataclass(frozen=True)
class Emendations:
    """Correction layer contents, available for inspection."""
    hay: bool                   # does the file exist?
    total: int = 0              # rows in the layer
    applicable: int = 0         # rows this module can locate
    last: str = ''            # latest amendment date
    by_column: tuple = ()     # (('pages.unitext', 202), …)

    def __str__(self) -> str:
        if not self.hay:
            return 'sin capa de enmiendas'
        detail = ', '.join(f'{c} {n}' for c, n in self.by_column)
        return (f'{self.total} enmiendas ({self.applicable} aplicables), '
                f'última {self.last} — {detail}')


def _emendation_table() -> dict:
    """Layer loaded into memory: (table, edition, book, page, column) → value."""
    global _EMENDATION
    if _EMENDATION is not None:
        return _EMENDATION[0]
    if _of_gretil() or not os.path.exists(CORRECTIONS_PATH):
        _EMENDATION = ({}, Emendations(hay=False))
        return _EMENDATION[0]
    con = sqlite3.connect(f'file:{CORRECTIONS_PATH}?mode=ro', uri=True)
    try:
        rows = con.execute('SELECT tabla, clave, columna, valor_nuevo, fecha '
                            'FROM correcciones').fetchall()
    finally:
        con.close()
    table, count, ultima = {}, {}, ''
    for t, key, col, value, date in rows:
        ultima = max(ultima, date or '')
        m = _EMENDATION_KEY.match(key or '')
        if not m:
            continue                        # unexpected format: do not locate
        ed, libro, pagina = m.group(1), int(m.group(2)), int(m.group(3))
        table[(t, ed, libro, pagina, col)] = value
        count[f'{t}.{col}'] = count.get(f'{t}.{col}', 0) + 1
    _EMENDATION = (table, Emendations(True, len(rows), len(table), ultima,
                             tuple(sorted(count.items(), key=lambda x: -x[1]))))
    return _EMENDATION[0]


def emendations() -> Emendations:
    """Which editorial amendments are active. Applying corrections without
    exposing what was applied would be worse than not applying them."""
    _emendation_table()
    return _EMENDATION[1]


def _emended(edition: str, book_no: int, page_no: int,
               head: str, unitext: str, apparatus) -> tuple:
    """(header, text, apparatus) with editorial amendments applied.

    **Apply here, to raw database values before the module's repairs**
    —`fix_head`, footnote call cleanup, editorial filtering—. Order matters:
    each amendment stores the `valor_original` it corrected, the raw database
    value. Applying it after transformation would compare against text the
    neighboring project never saw.
    """
    e = _emendation_table()
    if not e:
        return head, unitext, apparatus
    return (e.get(('pages', edition, book_no, page_no, 'head'), head),
            e.get(('pages', edition, book_no, page_no, 'unitext'), unitext),
            e.get(('footnotes', edition, book_no, page_no, 'unitext'), apparatus))


# Origins of both files. Inspect, never write: the project rule is extraction
# from neighboring repositories without modifying them.
NEIGHBOR = os.path.normpath(project_path('..', 'tipitaka-pts-browser', 'data'))
MANIFEST_PATH = project_path('enmiendas-pts.json')


def _layer_summary(path: str) -> Optional[dict]:
    """Amendment count, dates and affected volumes in a layer."""
    if not os.path.exists(path):
        return None
    con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    try:
        rows = con.execute('SELECT clave, columna, tabla, fecha '
                            'FROM correcciones').fetchall()
    finally:
        con.close()
    por_columna, por_volumen, ultima = {}, {}, ''
    for key, col, t, date in rows:
        ultima = max(ultima, date or '')
        por_columna[f'{t}.{col}'] = por_columna.get(f'{t}.{col}', 0) + 1
        m = _EMENDATION_KEY.match(key or '')
        if m:
            # volume is text: the manifest is JSON, which has no numeric keys;
            # integer keys here would make the file and measurements disagree
            # even when describing the same data
            v = m.group(2)
            por_volumen[v] = por_volumen.get(v, 0) + 1
    return {'total': len(rows), 'ultima': ultima,
            'por_columna': dict(sorted(por_columna.items(), key=lambda x: -x[1])),
            'por_volumen': dict(sorted(por_volumen.items(), key=lambda x: int(x[0])))}


def manifest() -> dict:
    """Our layer copy's declarations, suitable for versioning.

    The manifest commits to keeping "applied" and "measured" together:
    copying the layer again without remeasuring is detected by the test
    suite. Its git diff records which amendments were adopted and when,
    information unreadable in the layer's binary file.
    """
    r = _layer_summary(CORRECTIONS_PATH) or {'total': 0, 'ultima': '',
                                             'por_columna': {}, 'por_volumen': {}}
    r['nota'] = ('Enmiendas del editor de la PTS que rigen en esta copia. '
                 'Se regenera con `python3 pts.py --manifiesto`.')
    return r


# **This layer copy deliberately differs from the neighboring project's in
# two rows** (Jorge, 2026-10-11). Word-by-word inspection of the Majjhima I scan
# (Trenckner 1888): of seven amendments for that volume, five restore printed
# readings incorrectly stored in the database (pp. 26, 36, 38, 39, 43); two
# do not. Correct those two HERE, not in the neighboring project:
#
#   p. 31  database `harīyati` matches print; withdraw amendment `hariyati`.
#          Retain the row WITHOUT EFFECT (new value equals database value),
#          preserving agreement with the neighboring count and preventing
#          a false alert from the new-amendment guard (`news`)
#   p. 30  database `piṭikulyatā`, amendment `pāṭikulyatā`, printed
#          `paṭikulyatā`: change the amendment to the printed form
#
# Jorge's criterion: collated PTS text must be verifiable against the scan.
# The original layer is set aside in `.trash/`. The 277 Sutta Nipāta
# amendments have not been checked against any scan.
OWN = {'edition=mula|book_no=9|page_no=30': 'paṭikulyatā (antes pāṭikulyatā)',
           'edition=mula|book_no=9|page_no=31': 'sin efecto: la base ya trae harīyati'}


def news() -> Optional[dict]:
    """What the neighboring project has that we lack. None if unavailable.

    This check makes drift visible: the editor continues correcting there;
    otherwise we would discover changes by chance, as happened initially.
    """
    suya = _layer_summary(os.path.join(NEIGHBOR, 'correcciones.sqlite'))
    if suya is None:
        return None
    ours = _layer_summary(CORRECTIONS_PATH) or {'total': 0, 'ultima': '',
                                                   'por_volumen': {}}
    base_neighboring = os.path.join(NEIGHBOR, 'tipitaka.sqlite')
    base_moved = False
    if os.path.exists(base_neighboring) and os.path.exists(DB_PATH):
        a, b = os.stat(DB_PATH), os.stat(base_neighboring)
        base_moved = (a.st_size, int(a.st_mtime)) != (b.st_size, int(b.st_mtime))
    nuevos = {v: n - ours['por_volumen'].get(v, 0)
              for v, n in suya['por_volumen'].items()
              if n > ours['por_volumen'].get(v, 0)}
    return {'nuestras': ours['total'], 'suyas': suya['total'],
            'nuevas': suya['total'] - ours['total'],
            'ultima_nuestra': ours['ultima'], 'ultima_suya': suya['ultima'],
            'volumenes_con_novedad': nuevos, 'base_movida': base_moved}


@cython.cclass
@dataclass(frozen=True)
class Collation:
    """How the amendment layer matches its underlying database.

    The two files can become unsynchronized in the opposite direction:
    refreshing `tipitaka.sqlite` in the neighboring project —the declared
    plan is `cp`— and copying the new database here with an old layer, or
    vice versa, would apply amendments to changed text. This is the only
    link tying the two files together.
    """
    match: int = 0          # database contains the amendment's corrected valor_original
    merged: int = 0       # database already contains valor_nuevo: layer redundant here
    absent: int = 0       # amended cell is absent from the database
    mismatch: tuple = ()  # neither: indicates mismatched refreshes

    @property
    def sound(self) -> bool:
        return not self.mismatch

    def __str__(self) -> str:
        parts = [f'{self.match} casan']
        if self.merged:
            parts.append(f'{self.merged} ya fundidas en la base')
        if self.absent:
            parts.append(f'{self.absent} sin celda en la base')
        if self.mismatch:
            parts.append(f'{len(self.mismatch)} DESCUADRAN')
        return ', '.join(parts)


def collate_emendations() -> Collation:
    """Check that each amendment still refers to its underlying text.

    Three outcomes per amendment; only the third is a problem:

    - database contains the amendment's `valor_original`: matches;
    - database already contains `valor_nuevo`: the correction was merged
      upstream and the layer is redundant, useful information but harmless;
    - database contains something else: one file was refreshed without the
      other, and the amendment now corrects text that no longer exists.
    """
    if not os.path.exists(CORRECTIONS_PATH):
        return Collation()
    con = sqlite3.connect(f'file:{CORRECTIONS_PATH}?mode=ro', uri=True)
    try:
        rows = con.execute('SELECT tabla, clave, columna, valor_nuevo, '
                            'valor_original FROM correcciones').fetchall()
    finally:
        con.close()

    casan = merged = absent = 0
    mismatch, cache = [], {}
    for t, key, col, new, original in rows:
        m = _EMENDATION_KEY.match(key or '')
        if not m:
            absent += 1
            continue
        ed, libro, pagina = m.group(1), int(m.group(2)), int(m.group(3))
        if (ed, libro, pagina) not in cache:
            cache[(ed, libro, pagina)] = _page_row(libro, pagina, ed)
        r = cache[(ed, libro, pagina)]
        if r is None:
            absent += 1
            continue
        field = {('pages', 'head'): 'head', ('pages', 'unitext'): 'unitext',
                 ('footnotes', 'unitext'): 'apparatus'}.get((t, col))
        if field is None:
            absent += 1
            continue
        base = r[field]
        if base == original:
            casan += 1
        elif base == new:
            merged += 1
        else:
            mismatch.append(f'{t}.{col} · libro {libro} · página {pagina}')
    return Collation(casan, merged, absent, tuple(mismatch))


@cython.cclass
@dataclass(frozen=True)
class Page:
    book_no: int
    page_no: int
    abbr: str
    text: str
    # **The ONLY edition of the four whose text is NOT returned normalized**,
    # deliberately (Jorge, 2026-08-14). Some notation spans more than one page:
    # a word split by a line-end hyphen may finish on the next page;
    # normalizing a page alone leaves both halves permanently separated.
    # Measured: pagewise normalization changed 45 of 128 texts.
    #
    # Normalization therefore belongs in `text(bk, first, last)`, where the
    # window is already joined. Consumers assembling a pagewise window must
    # normalize it themselves — `collate` does —; consumers needing only text
    # should request it through that function.
    head: str
    apparatus: str
    edition: str = MULA
    editorial: tuple = ()          # editorial notes originally on the page
    without_braces: str = ''           # `text` without material braced by the database
    corruption: tuple = ()             # `(type, stretch, line)`: what its XML marks (`pts_xml`)

    @property
    def is_blank(self) -> bool:
        """A page without text. There are 24 in 'mula'; none loses text: 19 are
        printed blank pages, and 2 Petavatthu pages merely have misplaced
        headers (DATABASE.md §4.1)."""
        return not self.text.strip()

    def __str__(self) -> str:
        return f'{self.abbr} {self.page_no}'


def _page_row(book_no: int, page_no: int, edition: str,
              cruda: bool = False, limpia: bool = False) -> Optional[sqlite3.Row]:
    if _of_gretil():
        return _gretil_row(book_no, page_no, cruda, limpia) if edition == MULA else None
    rows = _q('SELECT p.head, p.unitext, f.unitext AS apparatus FROM pages p '
              'LEFT JOIN footnotes f USING (edition, book_no, page_no) '
              'WHERE p.edition=? AND p.book_no=? AND p.page_no=?',
              (edition, book_no, page_no))
    return rows[0] if rows else None


def page(bk: Union[int, str], page_no: int, edition: str = MULA,
         raw: bool = False, laid_out: bool = False) -> Optional[Page]:
    """A page with its critical apparatus, or None if absent.

    Default text has layout removed and **editorial amendments applied**;
    raw=True returns `unitext` exactly as stored, without cleanup or
    amendments.

    Deliberately leave `raw` unamended: a layer's value is that it can be
    removed. Applying it here too would prevent inspection of the database's
    original text or verification that the layer still matches it.

    `maquetada=True` supplies the intermediate form: **amended but uncleaned**,
    as checked against scans —footnote call numbers, braces, folio marks and
    editorial instructions— (`revisa_pts.py`, 2026-10-11). Only line endings
    are normalized.
    """
    b = book(bk, edition) if not isinstance(bk, int) else None
    no = b.book_no if b else int(bk)
    r = _page_row(no, page_no, edition, cruda=raw, limpia=CLEAN_FILES and not (raw or laid_out))
    if r is None:
        return None
    abbr = _BOOKS.get(no, (f'#{no}', ''))[0] if edition == MULA else f'#{no}'
    if raw:
        return Page(no, page_no, abbr, r['unitext'],
                    fix_head(r['head']), r['apparatus'] or '', edition)
    head, unitext, apparatus = _emended(edition, no, page_no,
                                        r['head'], r['unitext'], r['apparatus'])
    if laid_out:
        return Page(no, page_no, abbr,
                    (unitext or '').replace('\r\n', '\n').replace('\r', '\n'),
                    fix_head(head), apparatus or '', edition)
    body, notes = _without_headings(abbr, *split_editorial(clean(unitext)))
    return Page(no, page_no, abbr, body,
                fix_head(head), apparatus or '', edition, _of_xml(r, 'editorial') + notes,
                _without_headings(abbr, split_editorial(clean(unitext, sin_llaves=True))[0], ())[0],
                _of_xml(r, 'corruption'))


def _of_xml(row, field: str) -> tuple:
    """What the page's XML says besides its text; nothing in a row of the database."""
    return tuple(row.get(field) or ()) if isinstance(row, dict) else ()


def pages(bk: Union[int, str], first: Optional[int] = None, last: Optional[int] = None,
          edition: str = MULA, raw: bool = False) -> Iterator[Page]:
    """Iterate a volume's pages in order, optionally bounded."""
    b = book(bk, edition)
    lo = b.first_page if first is None else first
    hi = b.last_page if last is None else last
    if _of_gretil():
        rows = [f for f in (_gretil_row(b.book_no, n, raw, CLEAN_FILES and not raw)
                            for n in range(lo, hi + 1)) if f]
    else:
        rows = _q('SELECT p.page_no, p.head, p.unitext, f.unitext AS apparatus FROM pages p '
                  'LEFT JOIN footnotes f USING (edition, book_no, page_no) '
                  'WHERE p.edition=? AND p.book_no=? AND p.page_no BETWEEN ? AND ? '
                  'ORDER BY p.page_no', (edition, b.book_no, lo, hi))
    for r in rows:
        if raw:
            yield Page(b.book_no, r['page_no'], b.abbr, r['unitext'],
                       fix_head(r['head']), r['apparatus'] or '', edition)
            continue
        head, unitext, apparatus = _emended(edition, b.book_no, r['page_no'],
                                            r['head'], r['unitext'], r['apparatus'])
        body, notes = _without_headings(b.abbr, *split_editorial(clean(unitext)))
        yield Page(b.book_no, r['page_no'], b.abbr, body,
                   fix_head(head), apparatus or '', edition, _of_xml(r, 'editorial') + notes,
                   _without_headings(b.abbr, split_editorial(clean(unitext, sin_llaves=True))[0], ())[0],
                   _of_xml(r, 'corruption'))


def text(bk: Union[int, str], first: Optional[int] = None, last: Optional[int] = None,
         edition: str = MULA, signs: bool = False) -> str:
    """Continuous text of a span, **already in common notation**.

    Normalization happens HERE, NOT IN `Page.text`: the sole distinction
    from the other three editions (Jorge, 2026-08-14). The ground rule
    requires normalized output, but this edition cannot normalize pagewise:
    **some notation spans multiple pages.** A word split by a line-end
    hyphen finishes on the next page, so normalizing pages separately leaves
    its halves permanently separated. Measured: pagewise normalization
    changed 45 of 128 witness texts.

    Place the boundary where notation actually operates —the WINDOW—,
    rather than at the object boundary. `Page.text` retains the edition's
    notation with that exception documented locally; consumers assembling
    windows manually must normalize them, hence this entry point.

    Pass the volume to conversion because notation is PER VOLUME: `pa` is
    an abbreviation mark in Feer's Saṃyutta, absent from the other eleven.
    This module alone always knows the volume.

    No option returns the edition's own notation: variant analysis does not
    need its `║` marks or attached footnote calls.

    `signos=True` preserves elision apostrophes and compound hyphens where
    printed (`pali_norm.SIGNS`), for recording a reading as printed.
    """
    b = book(bk, edition) if not isinstance(bk, int) else None
    no = b.book_no if b else int(bk)
    t = '\n'.join(p.text for p in pages(bk, first, last, edition)
                  if not p.is_blank)
    t = pn.normalize(t, 'pts', libro=no, fold_case=False, signs=signs)
    _corr.declare(pn.for_comparison(t) if signs else t, 'pts')   # before normalization
    return t


# ---------------------------------------------------------------- search
@cython.cclass
@dataclass(frozen=True)
class Hit:
    book_no: int
    page_no: int
    abbr: str
    kind: str
    edition: str


def search(query: str, limit: int = 50, edition: str = MULA,
           kind: str = 'page') -> list[Hit]:
    """Full-text search (FTS5). Accept FTS5 syntax, including quoted phrases
    and operators such as 'sammā NEAR diṭṭhi'.

    kind: 'page' (body text), 'preface' or 'appendix'; None for all.
    """
    if _of_gretil():
        raise PTSError('la búsqueda a texto completo era de la base de datos; '
                       'leyendo de GRETIL se busca por `indice`')
    sql = ('SELECT book_no, page_no, kind, edition FROM pali_fts '
           'WHERE pali_fts MATCH ? AND edition=?')
    args: tuple = (query, edition)
    if kind:
        sql += ' AND kind=?'
        args += (kind,)
    sql += ' LIMIT ?'
    args += (limit,)
    return [Hit(r['book_no'], r['page_no'],
                _BOOKS.get(r['book_no'], (f'#{r["book_no"]}', ''))[0]
                if r['edition'] == MULA else f'#{r["book_no"]}',
                r['kind'], r['edition'])
            for r in _q(sql, args)]


# ---------------------------------------------------------------- structure
def contents(bk: Union[int, str]) -> list[dict]:
    """A volume's sutta index: seq, starting page, section and title.
    Available only for 15 'mula' volumes (the nikāyas); elsewhere return
    an empty list."""
    b = book(bk)
    return [dict(r) for r in _q('SELECT seq, page_no, section, title FROM contents '
                                'WHERE book_no=? ORDER BY seq', (b.book_no,))]


def toc(bk: Union[int, str], edition: str = MULA) -> list[dict]:
    """A volume's section index. `end_page` 0 means unknown."""
    b = book(bk, edition)
    return [dict(r) for r in _q('SELECT name, beg_page, end_page FROM toc '
                                'WHERE edition=? AND book_no=? ORDER BY beg_page',
                                (edition, b.book_no))]


def xref(bk: Union[int, str], page_no: int) -> Optional[dict]:
    """VRI (CST) and Thai references associated with a PTS page in the database."""
    b = book(bk) if not isinstance(bk, int) else None
    no = b.book_no if b else int(bk)
    rows = _q('SELECT vri, thai FROM pts_xref WHERE book_no=? AND page_no=?', (no, page_no))
    return dict(rows[0]) if rows else None


def translations(bk: Union[int, str], page_no: int) -> list[dict]:
    """English translations aligned with a page: `translation_en` (with
    author) and Bhikkhu Sujato's translation."""
    b = book(bk) if not isinstance(bk, int) else None
    no = b.book_no if b else int(bk)
    out = [dict(r) for r in _q('SELECT author, text FROM translation_en '
                               'WHERE book_no=? AND page_no=?', (no, page_no))]
    out += [{'author': 'Bhikkhu Sujato', 'text': r['text']}
            for r in _q('SELECT text FROM translation_sujato '
                        'WHERE book_no=? AND page_no=?', (no, page_no))]
    return out


# ---------------------------------------------------------------- references
# Sigla as used in foureditions.tsv/.json (pts_ref column).
#
# NOTE: not every PTS reference denotes volume+page. Works cited by unit
# (verse, sutta, apadāna) use a UNIT NUMBER, not a page, and therefore
# cannot resolve through `pages`. Distinguish by siglum, not form:
# 'Kvu 3' is page 3; 'Khp 1' is sutta 1.
_SIGLUM_PAGED = {                 # siglum → book_no (or dict volume→book_no)
    'vin': {1: 1, 2: 2, 3: 3, 4: 4, 5: 5},
    'd': {1: 6, 2: 7, 3: 8},
    'm': {1: 9, 2: 10, 3: 11},
    's': {1: 12, 2: 13, 3: 14, 4: 15, 5: 16},
    'a': {1: 17, 2: 18, 3: 19, 4: 20, 5: 21},
    'ja': {1: 30, 2: 31, 3: 32, 4: 33, 5: 34, 6: 35},
    'nidd': {1: 36, 2: 37},
    'patis': {1: 38, 2: 39},
    'ap': {1: 40, 2: 40},        # both Apadāna volumes share one book_no
    'yam': {1: 48, 2: 49},
    'dhs': 43, 'vbh': 44, 'dhtk': 45, 'pug': 46, 'kvu': 47,
    'nett': 55,                  # Hardy's Nettippakaraṇa, from reviewed transcriptions
    'pet': 56, 'peṭ': 56,        # Barua's Peṭakopadesa, from transcriptions (2026-11-10)
    'mil': 54,                   # Trenckner's Milindapañha, from GRETIL (2026-10-30)
}
# Sigla numbering units, not pages: cannot resolve through `pages`.
_SIGLUM_UNIT = {'khp', 'dhp', 'ud', 'it', 'iti', 'sn', 'snp', 'vv', 'pv', 'th', 'thag',
               'thī', 'thi', 'thig', 'th-ap', 'thī-ap', 'thi-ap', 'bv', 'cp', 'ps'}
# Works absent from the database (outside this file's PTS canon). Milindapañha is available
# in GRETIL (Trenckner 1890, `gretil.ARCHIVOS['Mil']`), cited by page since 2026-10-30.
_SIGLUM_ABSENT = {'ne'}   # Nettippakaraṇa and Peṭakopadesa are read from transcriptions

_ROMAN = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6}
_REF_RE = re.compile(r'^\s*([A-Za-zĀ-ſ&.\-]+(?:[ -](?:ap))?)\s*'
                     r'(?:([ivxIVX]+)\s+)?'
                     r'(\d+)?(?:\s*,\s*(\d+))?', re.UNICODE)


@cython.cclass
@dataclass(frozen=True)
class Ref:
    raw: str
    siglum: str
    kind: str                    # 'page' | 'unit' | 'absent' | 'unknown'
    book_no: Optional[int] = None
    page_no: Optional[int] = None
    line: Optional[int] = None

    @property
    def resolvable(self) -> bool:
        return self.kind == 'page' and self.book_no is not None and self.page_no is not None


def parse_ref(ref: str) -> Ref:
    """Parse a foureditions PTS reference ('A i 156,2', 'Vin III 1').

    Always return a Ref; `kind` indicates how it can be used:
      'page'    volume and page locatable in the database (use page_for_ref)
      'unit'    number identifies a unit (verse, sutta, apadāna), NOT a page
      'absent'  work absent from this file (Nettippakaraṇa, Peṭakopadesa)
                — and, when reading GRETIL, anything GRETIL lacks
      'unknown' unrecognized siglum
    Preserve the line ('156,2' → line 2) in `line`, but the database does not
    index lines: only the page can be located.
    """
    m = _REF_RE.match(ref or '')
    if not m:
        return Ref(ref, '', 'unknown')
    sig, vol, num, line = m.group(1), m.group(2), m.group(3), m.group(4)
    key = sig.lower().rstrip('.')
    n = int(num) if num else None
    ln = int(line) if line else None

    if key in _SIGLUM_ABSENT:
        return Ref(ref, sig, 'absent', line=ln)
    if key in _SIGLUM_UNIT:
        return Ref(ref, sig, 'unit', page_no=n, line=ln)
    if key in _SIGLUM_PAGED:
        target = _SIGLUM_PAGED[key]
        if isinstance(target, int):
            if _of_gretil() and not _in_gretil(target):
                return Ref(ref, sig, 'absent', line=ln)
            return Ref(ref, sig, 'page', target, n, ln)
        v = _ROMAN.get((vol or '').lower())
        if v is None or v not in target:
            return Ref(ref, sig, 'unknown', line=ln)
        if _of_gretil() and not _in_gretil(target[v]):
            return Ref(ref, sig, 'absent', line=ln)
        return Ref(ref, sig, 'page', target[v], n, ln)
    return Ref(ref, sig, 'unknown', page_no=n, line=ln)


def page_for_ref(ref: str) -> Optional[Page]:
    """The page identified by a PTS reference, or None if the reference
    does not designate a page (see parse_ref) or that page is absent from
    the database."""
    r = parse_ref(ref)
    return page(r.book_no, r.page_no) if r.resolvable else None


def _run_as_main():
    import sys
    args = sys.argv[1:]
    if args[:1] == ['--manifiesto']:
        import json as _json
        print(_json.dumps(manifest(), ensure_ascii=False, indent=1))
    elif args[:1] == ['--novedades']:
        n = news()
        if n is None:
            print('el proyecto vecino no está a mano; no hay con qué comparar')
        elif not n['nuevas'] and not n['base_movida']:
            print(f"al día: {n['nuestras']} enmiendas, la última {n['ultima_suya']}")
            print(f'  (en número: {len(OWN)} de las nuestras difieren de las '
                  'suyas a propósito; ver `PROPIAS`)')
        else:
            if n['nuevas']:
                print(f"el editor tiene {n['nuevas']} enmiendas nuevas "
                      f"({n['suyas']} frente a nuestras {n['nuestras']}), "
                      f"hasta {n['ultima_suya']}")
                print(f"  volúmenes con novedad: {n['volumenes_con_novedad']}")
            if n['base_movida']:
                print('  y su tipitaka.sqlite ya no es el que copiamos')
            print('  OJO: esta copia de la capa ya NO es igual a la del vecino a '
                  'propósito (ver `PROPIAS`): copiarla encima deshace dos '
                  'correcciones hechas aquí contra el escaneo.')
            print(f'  para ponerse al día: cp {NEIGHBOR}/tipitaka.sqlite '
                  f'{NEIGHBOR}/correcciones.sqlite . && python3 pts.py --manifiesto '
                  f'> enmiendas-pts.json')
    elif not args:
        for b in books():
            print(f'{b.book_no:3}  {b}')
    else:
        p = page_for_ref(' '.join(args))
        if p is None:
            r = parse_ref(' '.join(args))
            print(f'no resoluble: {r.raw!r} → {r.kind}')
        else:
            print(f'── {p} ── {p.head}\n{p.text}')
            if p.apparatus:
                print(f'\n[aparato]\n{p.apparatus}')


if __name__ == '__main__':
    _run_as_main()
