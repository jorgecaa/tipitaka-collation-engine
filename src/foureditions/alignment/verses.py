"""Verses of the Dhammapada, Sutta Nipāta, Theragāthā and Therīgāthā for the reference table.

Reads the verse equivalence tables (verse-by-verse alignment of the VRI with the other
four editions, made in `../metric-analyzer`; copies in `versos-metric/` and our own
`revision-th/equivalencias_th.tsv`). Here they are only read and linked with the verse marks of
the VRI itself (`<p rend="hangnum" n="N">`, which opens each verse). No
alignment is computed: what comes out is what the table says, with its confidence.
"""
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import csv
import os
import re

ROOT = workspace_root()

#: VRI file → (table, value of the `libro` column or None, native prefix of each edition)
SOURCES = {
    's0502m': ('versos-metric/equivalencias_dhp.tsv', None, dict(be='Dhp', ee='Dhp', ce='Dhp')),
    's0505m': ('versos-metric/equivalencias_snp.tsv', None, dict(be='Snp', ee='Sn', ce='')),
    's0508m': ('revision-th/equivalencias_th.tsv', 'Thag', dict(be='Thag', ee='Th', ce='Thag')),
    's0509m': ('revision-th/equivalencias_th.tsv', 'Thī', dict(be='Thig', ee='Thī', ce='Thig')),
}

HANGNUM = re.compile(r'<p\b(?=[^>]*\brend="hangnum")[^>]*\bn="([^"]+)"')


def verse_marks(raw: str) -> list:
    """[(position in characters, number printed in the VRI)] in document order."""
    return [(m.start(), m.group(1)) for m in HANGNUM.finditer(raw)]


def _rows(file: str) -> list:
    path, book, _ = SOURCES[file]
    with open(project_path(path), encoding='utf-8', newline='') as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    return [f for f in rows if book is None or f['libro'] == book]


def _vri_label(f: dict) -> str:
    return f['verso_vri']


def pair(file: str, marcas: list) -> tuple:
    """(list of row-or-None, one per mark, rows of the table without a mark in the VRI).

    Walks the marks and the rows together, in order: the row is the next one whose label
    is the mark's number or that number followed by «(…vez…)» (numbers repeated in the VRI).
    Rows that are not a numbered verse (Nidānagāthā, uddāna, Pārāyanānugītigāthā) have
    no mark and are returned apart."""
    rows = _rows(file)
    out, sin_marca, k = [], [], 0
    for _, n in marcas:
        j = k
        while j < len(rows):
            e = _vri_label(rows[j])
            if e == n or e.startswith(n + ' ('):
                break
            j += 1
        if j >= len(rows) or j - k > 60:
            out.append(None)
            continue
        sin_marca += rows[k:j]
        out.append(rows[j])
        k = j + 1
    sin_marca += rows[k:]
    return out, sin_marca


def _range(t: str, separator: str = '–') -> str:
    return t.replace('-', separator) if t else ''


def celdas(file: str, mark: str, f: dict) -> dict:
    """The verse cells of a table row, with each edition's native notation."""
    _, _, pre = SOURCES[file]
    snp = file == 's0505m'
    sin = [nom for nom, k in (('Ee', 'verso_pts'), ('Ce', 'verso_bjt'),
                              ('Se', 'localizador_tailandes' if snp else 'tramo_tailandes'),
                              ('Ms', 'segmento_ms')) if not f.get(k)]
    warnings = []
    if f['verso_vri'] != mark:
        warnings.append('número repetido en la VRI: ' + f['verso_vri'])
    if sin:
        warnings.append('sin pareja en: ' + ', '.join(sin))
    if f.get('motivo') and not f['motivo'].startswith('sin pareja'):
        warnings.append(f['motivo'])
    if f['tipo_correspondencia'] not in ('1:1', 'falta'):
        warnings.append('correspondencia ' + f['tipo_correspondencia'])
    ce = f['verso_bjt']
    return {
        'Verso Be': f'{pre["be"]} {mark}',
        'Verso Ee': f'{pre["ee"]} {f["verso_pts"]}' if f['verso_pts'] else '',
        'Verso Se': ((f['localizador_tailandes'] if snp else f'líneas {_range(f["tramo_tailandes"])}')
                     if f.get('localizador_tailandes' if snp else 'tramo_tailandes') else ''),
        'Verso Ce': (ce if snp else f'{pre["ce"]} {ce}') if ce else '',
        'Verso Ms': f['segmento_ms'],
        'Verso, confianza': f.get('confianza', ''),
        'Verso, aviso': '; '.join(warnings),
    }
