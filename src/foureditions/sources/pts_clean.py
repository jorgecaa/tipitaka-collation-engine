# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The PTS text of GRETIL, preprocessed into plain files (Jorge, 2026-11-23: «el módulo debe
omitir el aparato crítico completo y sus notas respectivas. Y limpiar manteniendo solo las tags de
interés y el n° línea»; «aparato en fichero aparte, solo fuera de la colación»).

For each volume `gretil` reads, two plain UTF-8 files in `data/derived/pts-limpio/` (derived,
not versioned; rebuilt by themselves when an input changes):

- `<volume>.txt`, **the text the collation reads**: per page its number and running head, and
  per line of the body its number in the page and its text. No HTML, no critical apparatus, no
  note calls: each call is taken out where GRETIL marks it (`gretil.clean_page`), after the
  approved corrections are applied, so Jorge's layers are read as they are.
- `<volume>.notas.txt`, **the apparatus, apart**: per page the footnotes as GRETIL carries them
  and where each call stood (line, column in the clean line, number). For what is not the
  collation: the PTS sub-variants of the PDF, the review pages, the exports.

Format (one directive or one line per line; the first tab separates the number from the text,
which is kept exactly, indentation included):

    # <description>
    @clave <sha256 of the inputs>
    @pagina 3
    @cabecera D. i. 1. 7]             OF PRAISE AND BLAME.                 3
    1\tavaṇṇaṃ bhāseyyuṃ, tatra tumhehi na āghāto na ap-
    \t                       (an empty line: no number)
    @fin

    @pagina 3
    @llamada 7 21 1              (line, column, number)
    @sin-marcas                  (a page read from the scan or transcribed: calls not known)
    @quitado llamada: †          (what `pts_strip.strip` took out besides, and of what kind)
    \t     1 BB viharanti for 1-1.

What is read back is `gretil.clean_page` after `pts_strip.strip`, letter for letter
(`tests/test_pts_xml.py`). The column of a call is counted before `strip`.

    python -m foureditions.sources.pts_clean            # build what is missing or stale
    python -m foureditions.sources.pts_clean --all      # rebuild every volume
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.pts_clean')

import functools
import hashlib
import json
import os
import sys
import tempfile

from foureditions.config.runtime import project_path, module_file
from foureditions.sources import gretil, pts_strip

FOLDER = project_path('pts-limpio')
#: version of the format: changing it makes every file stale
SCHEMA = 1
_CODE = ('foureditions.sources.gretil', 'foureditions.sources.pts_clean', 'foureditions.sources.pts_strip',
         'foureditions.sources.transcriptions')


def volumes() -> list:
    """The volumes `gretil` reads."""
    return [v for v in list(gretil.FILES) + list(gretil.TRANSCRIBED) if gretil.hay(v)]


def _name(volume: str) -> str:
    return volume.replace(' ', '-').replace('&', 'y')


def paths(volume: str) -> tuple:
    """`(text file, apparatus file)` of a volume."""
    return (os.path.join(FOLDER, _name(volume) + '.txt'),
            os.path.join(FOLDER, _name(volume) + '.notas.txt'))


def _sha_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def key(volume: str) -> str:
    """What the files of `volume` are made from: the code that makes them, the GRETIL file (or the
    reviewed transcription), the approved corrections of its pages and its pages read from the
    scan and reviewed. Another key: the files are stale."""
    h = hashlib.sha256(f'esquema {SCHEMA}\n'.encode())
    for name in _CODE:
        h.update(name.encode() + _sha_file(module_file(name)).encode())
    if volume in gretil.TRANSCRIBED:
        from foureditions.sources import transcriptions
        pages = transcriptions.reviewed(volume)
        h.update(json.dumps(sorted((p, pg.encabezado, pg.texto, pg.aparato)
                                   for p, pg in pages.items()), ensure_ascii=False).encode())
        return h.hexdigest()
    for path in gretil.rutas(volume):
        h.update(_sha_file(path).encode())
    corrections = sorted((k[1], json.dumps(c, ensure_ascii=False, sort_keys=True))
                         for k, cs in gretil.corrections(None).items() if k[0] == volume for c in cs)
    h.update(json.dumps(corrections, ensure_ascii=False).encode())
    sheets = sorted((p, s) for (v, p), s in gretil._reviewed_sheets().items() if v == volume)
    h.update(json.dumps(sheets, ensure_ascii=False).encode())
    return h.hexdigest()


def _write(path: str, lines: list) -> None:
    """Atomic: a half-written file is never read as good."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.pts-limpio-', suffix='.tmp', dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('\n'.join(lines) + '\n')
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def build(volume: str) -> str:
    """Write the two files of `volume`; their key."""
    k = key(volume)
    text = [f'# PTS {volume}, de GRETIL ({gretil.ATTRIBUTION}): texto sin aparato ni '
            f'llamadas, con las correcciones aprobadas. Derivado: no se edita.', f'@clave {k}']
    notes = [f'# PTS {volume}: aparato crítico y sitio de cada llamada. Derivado: no se edita.',
             f'@clave {k}']
    for n in gretil.numbers(volume):
        pg, calls = gretil.clean_page(volume, n)
        if pg is None:
            continue
        body, removed = pts_strip.strip(pg.texto, volume)
        text += [f'@pagina {n}', f'@cabecera {pg.encabezado}']
        number = 0
        for line in body.split('\n'):
            if line.strip():
                number += 1
                text.append(f'{number}\t{line}')
            else:
                text.append(f'\t{line}')
        text.append('@fin')
        notes.append(f'@pagina {n}')
        if calls is None:
            notes.append('@sin-marcas')
        else:
            notes += [f'@llamada {ln} {col} {label}' for ln, col, label in calls]
        notes += [f'@quitado {kind}: {what}' for kind, what in removed]
        notes += [f'\t{line}' for line in pg.aparato.split('\n')] if pg.aparato else []
        notes.append('@fin')
    t, a = paths(volume)
    _write(a, notes)
    _write(t, text)
    return k


def _stored_key(path: str):
    try:
        with open(path, encoding='utf-8') as fh:
            fh.readline()
            first = fh.readline().rstrip('\n')
        return first[len('@clave '):] if first.startswith('@clave ') else None
    except OSError:
        return None


def _read(path: str) -> dict:
    """`{page: (directives, lines)}` of one file, lines without their number."""
    out, cur = {}, None
    with open(path, encoding='utf-8') as fh:
        for raw in fh:
            line = raw[:-1] if raw.endswith('\n') else raw
            if line.startswith('@pagina '):
                cur = (int(line.split()[1]), [], [])
            elif cur is None:
                continue
            elif line == '@fin':
                out[cur[0]] = (cur[1], cur[2])
                cur = None
            elif line.startswith('@'):
                cur[1].append(line)
            else:
                cur[2].append(line.split('\t', 1)[1])
    return out


@functools.lru_cache(maxsize=None)
def _volume(volume: str) -> dict:
    """`{page: (gretil.Page, calls)}`, from the files, rebuilt first if missing or stale."""
    t, a = paths(volume)
    k = key(volume)
    if _stored_key(t) != k or _stored_key(a) != k:
        build(volume)
    text, notes = _read(t), _read(a)
    out = {}
    for n, (directives, lines) in text.items():
        head = next((d[len('@cabecera '):] for d in directives if d.startswith('@cabecera ')), '')
        nd, nl = notes.get(n, ([], []))
        calls = None if '@sin-marcas' in nd else tuple(
            (int(x[1]), int(x[2]), x[3] if len(x) > 3 else '')
            for x in (d.split(' ', 3) for d in nd if d.startswith('@llamada ')))
        out[n] = (gretil.Page(n, head, '\n'.join(lines), '\n'.join(nl)), calls)
    return out


def page(volume: str, numero: int):
    """The page without apparatus in its text nor note calls (`gretil.Page`, its `aparato` read
    from the apparatus file), or `None`."""
    got = _volume(volume).get(numero)
    return got[0] if got else None


def calls(volume: str, numero: int):
    """Where each call of the page stood, `(line, column, number)`; `None` if not known."""
    got = _volume(volume).get(numero)
    return got[1] if got else None


def main(argv: list) -> int:
    every = '--all' in argv
    for v in volumes():
        t, a = paths(v)
        k = key(v)
        if every or _stored_key(t) != k or _stored_key(a) != k:
            build(v)
            print(f'{v}: written', file=sys.stderr)
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
