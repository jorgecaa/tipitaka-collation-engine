#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""facs — facsimile keys and scan manifest.

A **facsimile key** says which page of which edition to open, without
saying where the file is on this machine:

    pts:DN:I:30          PTS, Dīgha I, page 30
    pts:Thag:0:88        PTS, Theragāthā, page 88 (single volume)
    bjt:dn-1:2           BJT, file dn-1, page 2

The XML keeps the citation and, generated with it, its key (`Ee="1.30"
Ee-facs="pts:DN:I:30"`); this module parses the key and resolves it against
`escaneos.json` (versioned, with rules and relative paths) and
`escaneos.local.json` (ignored by git, with the roots of this machine).
Never the other way round: paths do not go into the XML.

The manifest has no entry per page: it has rules per volume or per
file, and exceptions (`faltan`, `falta`). So a key that does not resolve and is not
declared is an error, not a silence.

Stdlib only. The editorial context (which nikāya, which BJT file
a volume corresponds to) is supplied by the caller.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.rendering.facsimile')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os
import re
from urllib.parse import quote

ROOT = workspace_root()
MANIFEST = project_path('escaneos.json')
LOCAL = project_path('escaneos.local.json')

#: the VRI file prefix → the nikāya with which the PTS is cited
NIKAYA = {'s01': 'DN', 's02': 'MN', 's03': 'SN', 's04': 'AN',
          's05': 'Snp', 's0501': 'Khp', 's0502': 'Dhp', 's0503': 'Ud', 's0504': 'Iti', 's0505': 'Snp', 's0506': 'Vv', 's0507': 'Pv', 's0508': 'Thag', 's0509': 'Thig', 's0510': 'Tha-ap', 's0511': 'Bv', 's0512': 'Cp', 's0513': 'Ja', 's0514': 'Ja',
          's0515': 'Nidd I', 's0516': 'Nidd II', 's0517': 'Ps', 's0519': 'Nett', 's0520': 'Peṭ', 's0518': 'Mil',
          'vin': 'Vin',   # the Vinaya, 2026-11-01; `s05` first: they are not the Sutta Nipāta
          # the Abhidhamma, 2026-11-01: by whole file (`abh03m1` is not `abh03m10`)
          'abh01m': 'Dhs', 'abh02m': 'Vibh', 'abh03m1': 'Dhātuk', 'abh03m2': 'Pp', 'abh03m3': 'Kv',
          'abh03m4': 'Yam', 'abh03m5': 'Yam', 'abh03m6': 'Yam', 'abh03m7': 'Paṭṭh', 'abh03m8': 'Paṭṭh',
          'abh03m9': 'Paṭṭh', 'abh03m10': 'Paṭṭh', 'abh03m11': 'Paṭṭh',
          }
BOOKS = ('DN', 'MN', 'SN', 'AN', 'Khp', 'Dhp', 'Ud', 'Iti', 'Snp', 'Vv', 'Pv', 'Thag', 'Thig', 'Tha-ap', 'Bv', 'Cp',
          'Nidd', 'Ps', 'Ja', 'Mil', 'Vin', 'Dhs', 'Vibh', 'Pp', 'Dhātuk', 'Kv', 'Yam', 'Peṭ', 'Nett')     # Ja and Mil since 2026-10-31, Vin since 2026-11-01, and Dhs, Dhātuk and Kv the same day (`ocr_pts`: measured offsets)
#: the Mahāniddesa (Jorge, 2026-10-29: "give it a scan key"): `pts:Nidd:I:<page>`, which
#: looks up the manifest's rule `Nidd I`. Its two printed volumes have continuous
#: pagination (1–510), so the citation's volume (`Ee="2.510"`) does not go into the key.
_NIDDESA = {'Nidd I': 'I'}
#: the table's book → the volume name in `escaneos.json`, when it is not the same
_IN_SCANS = {'Iti': 'It', 'Peṭ I': 'Peṭ', 'Nett I': 'Nett',
                #: the Paṭisambhidāmagga (2026-10-30): `pts:Ps:I:30`, Taylor's two volumes
                'Ps I': 'Patis I', 'Ps II': 'Patis II',
                #: Lilley's Apadāna (2026-11-21): one page sequence, one rule
                'Tha-ap I': 'Ap', 'Tha-ap II': 'Ap'}
_ROMAN_NUMERALS = ('I', 'II', 'III', 'IV', 'V', 'VI')       # VI: the sixth volume of the Jātaka
_BOOK_U = {x.upper(): x for x in BOOKS}


class FacsimileKeyError(ValueError):
    """A key that cannot be read."""


def file_nikaya(name: str) -> str:
    """`s0101m` → `DN`; `s0508m` → `Thag`; `''` if not recognised."""
    b = os.path.basename(name or '')
    for ext in ('.mul.xml', '.xml'):
        if b.endswith(ext):
            b = b[:-len(ext)]
            break
    if b in NIKAYA:
        return NIKAYA[b]
    if b[:5] in NIKAYA:
        return NIKAYA[b[:5]]
    return NIKAYA.get(b[:3], '')


def pts_key(libro: str, volume, pagina: int, line: int = None) -> str:
    """The key of a PTS page. `volumen` can be `1` or `I`; `0` is
    the single volume of Snp/Thag/Thig."""
    libro = _BOOK_U.get(str(libro).upper())
    if not libro:
        raise FacsimileKeyError(f'libro PTS desconocido: {libro!r}')
    if isinstance(volume, int):
        if volume == 0:
            vol = '0'
        elif 1 <= volume <= len(_ROMAN_NUMERALS):
            vol = _ROMAN_NUMERALS[volume - 1]
        else:
            raise FacsimileKeyError(f'volumen PTS fuera de I–VI: {volume!r}')
    else:
        vol = str(volume).upper()
        if vol not in _ROMAN_NUMERALS and vol != '0':
            raise FacsimileKeyError(f'volumen PTS desconocido: {volume!r}')
    if not isinstance(pagina, int) or pagina < 0:
        raise FacsimileKeyError(f'página PTS inválida: {pagina!r}')
    out = f'pts:{libro}:{vol}:{pagina}'
    if line is not None:
        out += f':{int(line)}'
    return out


def bjt_key(file: str, pagina: int) -> str:
    """The key of a BJT page. `archivo` is the corpus's (`dn-1`)."""
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', file or ''):
        raise FacsimileKeyError(f'archivo BJT inválido: {file!r}')
    if not isinstance(pagina, int) or pagina < 0:
        raise FacsimileKeyError(f'página BJT inválida: {pagina!r}')
    return f'bjt:{file}:{pagina}'


def citation_pts_key(nikaya: str, cita: str) -> str:
    """The key corresponding to an `Ee` citation.

    It accepts the two forms found in the XML: `1.30` (note) and `D i 1,7`
    (unit). In Snp/Thag/Thig the unit is cited by sutta or verse (`Sn 1.1`,
    `Th 1`), not by page: it returns `''`.
    """
    cita = (cita or '').strip()
    if not cita:
        return ''
    m = re.fullmatch(r'(\d+)\.(\d+)', cita)
    if m:
        try:
            if nikaya in ('Vibh', 'Pp', 'Dhātuk', 'Kv'):
                return pts_key(nikaya, 0, int(m.group(2)))
            if nikaya in _NIDDESA:
                return pts_key('Nidd', _NIDDESA[nikaya], int(m.group(2)))
            return pts_key(nikaya, int(m.group(1)), int(m.group(2)))
        except FacsimileKeyError:
            return ''
    if nikaya == 'Yam':
        m = re.fullmatch(r'Yam\s+(I{1,2})\s+(\d+)', cita)
        if m:
            return pts_key('Yam', m.group(1), int(m.group(2)))
    if nikaya in ('DN', 'MN', 'SN', 'AN'):
        m = re.match(r'([DMSA])\s+([IVX]+)\s+(\d+)', cita, re.I)
        if m:
            book = {'D': 'DN', 'M': 'MN', 'S': 'SN', 'A': 'AN'}[m.group(1).upper()]
            try:
                return pts_key(book, m.group(2), int(m.group(3)))
            except FacsimileKeyError:
                return ''
    return ''


def parse(clave: str) -> dict:
    """Splits a key; raises `FacsimileKeyError` if it is not valid."""
    if not isinstance(clave, str):
        raise FacsimileKeyError(f'clave no es texto: {clave!r}')
    if clave.startswith('pts:'):
        parts = clave.split(':')
        if len(parts) not in (4, 5):
            raise FacsimileKeyError(f'clave PTS con campos de más o de menos: {clave!r}')
        _, book, vol, pag = parts[:4]
        book = _BOOK_U.get(book.upper())
        if not book:
            raise FacsimileKeyError(f'libro PTS desconocido: {clave!r}')
        vol = vol.upper()
        if vol not in _ROMAN_NUMERALS and vol != '0':
            raise FacsimileKeyError(f'volumen PTS desconocido: {clave!r}')
        try:
            page = int(pag)
            line = int(parts[4]) if len(parts) == 5 else None
        except ValueError:
            raise FacsimileKeyError(f'página o línea no entera: {clave!r}') from None
        if page < 0 or (line is not None and line < 0):
            raise FacsimileKeyError(f'página o línea negativa: {clave!r}')
        return {'edicion': 'pts', 'libro': book, 'volumen': vol,
                'pagina': page, 'linea': line}
    if clave.startswith('bjt:'):
        parts = clave.split(':')
        if len(parts) != 3:
            raise FacsimileKeyError(f'clave BJT con campos de más o de menos: {clave!r}')
        _, file, pag = parts
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', file):
            raise FacsimileKeyError(f'archivo BJT inválido: {clave!r}')
        try:
            page = int(pag)
        except ValueError:
            raise FacsimileKeyError(f'página BJT no entera: {clave!r}') from None
        if page < 0:
            raise FacsimileKeyError(f'página BJT negativa: {clave!r}')
        return {'edicion': 'bjt', 'archivo': file, 'pagina': page}
    raise FacsimileKeyError(f'clave sin edición conocida: {clave!r}')


_CACHE = {}


def load_manifest(path: str = None, reload: bool = False) -> dict:
    """The versioned manifest. Cached by absolute path."""
    path = os.path.abspath(path or MANIFEST)
    if reload or path not in _CACHE:
        with open(path, encoding='utf-8') as fh:
            _CACHE[path] = json.load(fh)
    return _CACHE[path]


_ROOTS = None


def roots(manifest: dict = None, reload: bool = False) -> dict:
    """The local roots: `repo` by default, and `pts`/`bjt` from
    `escaneos.local.json` or from the environment variables. They are cached: the viewer
    resolves tens of thousands of keys in one run."""
    global _ROOTS
    if _ROOTS is not None and not reload:
        return _ROOTS
    out = {'repo': ROOT}
    try:
        with open(LOCAL, encoding='utf-8') as fh:
            out.update(json.load(fh).get('roots') or {})
    except (OSError, ValueError, AttributeError):
        pass
    for name, var in (('pts', 'FOUREDITIONS_SCANS_PTS'),
                        ('bjt', 'FOUREDITIONS_SCANS_BJT'),
                        ('repo', 'FOUREDITIONS_SCANS_REPO')):
        if os.environ.get(var):
            out[name] = os.environ[var]
    clean = {}
    for k, v in out.items():
        if not v:
            continue
        clean[k] = os.path.abspath(os.path.expanduser(str(v)))
    _ROOTS = clean
    return _ROOTS


def _part(rule: dict, pagina: int) -> dict:
    """The part of a PTS rule that contains the page, or None."""
    if pagina < int(rule.get('desde', 1)):
        return None
    if rule.get('hasta') is not None and pagina > int(rule['hasta']):
        return None
    if 'partes' not in rule:
        return rule
    parts = [p for p in rule.get('partes') or ()
              if int(p.get('desde', 1)) <= pagina
              and (p.get('hasta') is None or pagina <= int(p['hasta']))]
    return parts[-1] if parts else None


def image_path(clave: str, roots_: dict = None) -> str:
    """The rendered image of a PTS page, or ''.

    `pts:DN:I:30` → `<pts_img>/DN/I/30.jpg`. It does not check that it exists.
    """
    d = parse(clave)
    if d['edicion'] != 'pts':
        return ''
    roots_ = roots_ if roots_ is not None else roots()
    base = roots_.get('pts_img')
    if not base:
        return ''
    return os.path.join(base, d['libro'], d['volumen'], f"{d['pagina']}.jpg")


def state(clave: str, manifest: dict = None, roots_: dict = None) -> dict:
    """`{'clave', 'estado', 'uri', 'motivo'}`. States: `local`, `url`,
    `falta`, `sin_archivo`, `sin_regla`, `sin_raiz`, `sin_manifiesto`,
    `clave_invalida`."""
    try:
        d = parse(clave)
    except FacsimileKeyError as e:
        return {'clave': clave, 'estado': 'clave_invalida', 'uri': '',
                'motivo': str(e)}
    if d['edicion'] == 'pts' and d['libro'] == 'Tha-ap':
        from foureditions.rendering import ocr_pts
        if 'Ap' in ocr_pts.WITHDRAWN:
            return {'clave': clave, 'estado': 'falta', 'uri': '',
                    'motivo': ocr_pts.WITHDRAWN['Ap']}
    if manifest is None:
        try:
            manifest = load_manifest()
        except (OSError, ValueError) as e:
            return {'clave': clave, 'estado': 'sin_manifiesto', 'uri': '',
                    'motivo': f'{type(e).__name__}: {e}'}
    roots_ = roots_ if roots_ is not None else roots(manifest)
    if clave in set(manifest.get('faltan') or ()):
        return {'clave': clave, 'estado': 'falta', 'uri': '',
                'motivo': 'declarada en faltan'}

    if d['edicion'] == 'pts':
        name = f"{d['libro']} {d['volumen']}" if d['volumen'] != '0' else d['libro']
        rule = (manifest.get('pts') or {}).get(name) or \
            (manifest.get('pts') or {}).get(_IN_SCANS.get(name, ''))
        if not rule:
            return {'clave': clave, 'estado': 'sin_regla', 'uri': '',
                    'motivo': f'sin regla PTS para {name}'}
        if rule.get('falta'):
            return {'clave': clave, 'estado': 'falta', 'uri': '',
                    'motivo': rule.get('motivo') or f'sin escaneo de {name}'}
        if d['pagina'] in set(rule.get('faltan') or ()):
            return {'clave': clave, 'estado': 'falta', 'uri': '',
                    'motivo': f'página {d["pagina"]} ausente del escaneo'}
        part = _part(rule, d['pagina'])
        if not part:
            return {'clave': clave, 'estado': 'falta', 'uri': '',
                    'motivo': 'página fuera de las partes del volumen'}
        root = roots_.get(part.get('raiz', 'pts'))
        if not root:
            return {'clave': clave, 'estado': 'sin_raiz', 'uri': '',
                    'motivo': 'falta la raíz pts en escaneos.local.json'}
        try:
            n = d['pagina'] + int(part.get('desfase', 0))
            file = part['archivo']
        except (KeyError, TypeError, ValueError) as e:
            return {'clave': clave, 'estado': 'sin_regla', 'uri': '',
                    'motivo': f'regla PTS incompleta: {e}'}
        if n < 1:
            return {'clave': clave, 'estado': 'falta', 'uri': '',
                    'motivo': f'página de PDF fuera del archivo: {n}'}
        imagen = image_path(clave, roots_)
        if imagen and os.path.exists(imagen):
            return {'clave': clave, 'estado': 'local',
                    'uri': 'file://' + quote(imagen),
                    'motivo': f'imagen renderizada: {imagen}'}
        path = os.path.join(root, file)
        if not os.path.exists(path):
            # the scan is declared; only this copy lacks its file: the key is written
            return {'clave': clave, 'estado': 'sin_archivo', 'uri': '',
                    'motivo': f'no está el PDF: {path}'}
        return {'clave': clave, 'estado': 'local',
                'uri': 'file://' + quote(path) + f'#page={n}',
                'motivo': f'{file}, página {n} del PDF'}

    rule = (manifest.get('bjt') or {}).get(d['archivo'])
    if not rule:
        return {'clave': clave, 'estado': 'sin_regla', 'uri': '',
                'motivo': f'sin regla BJT para {d["archivo"]}'}
    try:
        n = d['pagina'] + int(rule.get('desfase', 0))
        book = rule['bookId']
        prefix = rule['prefijo']
    except (KeyError, TypeError, ValueError) as e:
        return {'clave': clave, 'estado': 'sin_regla', 'uri': '',
                'motivo': f'regla BJT incompleta: {e}'}
    if n < 1:
        return {'clave': clave, 'estado': 'falta', 'uri': '',
                'motivo': f'imagen fuera del libro: {n}'}
    root = roots_.get(rule.get('raiz', 'bjt'))
    if root:
        path = os.path.join(root, str(book), f'{prefix}{n:03d}.jpg')
        if os.path.exists(path):
            return {'clave': clave, 'estado': 'local',
                    'uri': 'file://' + quote(path),
                    'motivo': f'{path}'}
    url = manifest.get('url_bjt')
    if url:
        try:
            return {'clave': clave, 'estado': 'url',
                    'uri': url.format(bookId=book, prefijo=prefix, pagina=n),
                    'motivo': 'respaldo público del BJT'}
        except (KeyError, ValueError):
            pass
    return {'clave': clave, 'estado': 'falta', 'uri': '',
            'motivo': 'no está la imagen local ni hay URL de respaldo'}


def resolver(clave: str, manifest: dict = None, roots_: dict = None) -> str:
    """The page's URI, or `''` if there is no scan. Raises `FacsimileKeyError`
    only if the key cannot be read."""
    return state(clave, manifest, roots_).get('uri') or ''
