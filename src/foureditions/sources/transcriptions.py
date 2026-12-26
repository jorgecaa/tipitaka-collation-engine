# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""PTS text of the works GRETIL lacks, read from the transcriptions
reviewed by Jorge (`editorial/pts/transcripciones/<libro>.json`, the tool
`/ee-transcripcion`): Nettippakaraṇa and Peṭakopadesa.

It is a LAYER, not a connected source: it delivers `gretil.Page` (body, running head,
footnotes, in the conventions of the base) and nothing else. It is not plugged into `pts`,
nor into the collation, nor into the XML; whoever uses it decides when.

Rules:
- **Only what Jorge has reviewed counts**: state «coincide» or «difiere» and a scan
  still current (the PDF's fingerprint). An unreviewed draft —also the AI's— does not leave
  here; «dudoso» and «pendiente» neither.
- **A work is complete only if all its pages are**: `state()` says so;
  this layer does not tell the complete from the incomplete by itself, so whoever
  consumes the text must look at it before taking a collation for granted.
- The running head (the first line or lines up to the one carrying `Nett.`/`Peṭ.` or that is a
  bare number) goes to `encabezado`; the sheet signature (`Nettipakaraṇa. 8`) is
  removed; the margin stars (`*`, `✶`), which are the editor's signs, are removed
  from the body. No other letter is touched (it is put in NFC, which is the same letter).
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.transcriptions')

import json
import os
import re
import unicodedata

from foureditions.config.runtime import project_path
from foureditions.sources import gretil

#: Printed page range of each PTS scan read page by page (moved here from
#: `ocr_pts.LIMITS`, 2026-11-14, so that `pts` does not import the OCR module).
SCAN_LIMITS = {'Kv': (1, 628), 'Yam I': (1, 378), 'Yam II': (1, 215), 'Dhātuk': (1, 113), 'Pp': (1, 74), 'Vibh': (1, 436), 'Khp': (1, 9), 'Peṭ': (1, 260), 'Nidd I': (1, 535), 'Nett': (1, 289), 'Vv': (1, 135), 'Pv': (1, 95)}

#: work → what its running head announces
RUNNING_HEAD = {'Nett': r'\bNett\b', 'Peṭ': r'\bPeṭ\b|\bPet\b|\bPe[ṭt]akopadesa\b'}
_NUMBER_ONLY = re.compile(r'^\s*\d+\s*$')
_SHELFMARK = re.compile(r'^\s*(Nettipakaraṇa|Peṭakopadesa)\.?\s*\d*\s*$')
_STAR = re.compile(r'(?:(?<=\s)|^)[*✶](?=\s|$)')
VALID_STATES = ('coincide', 'difiere')
# Books whose unreviewed draft also enters the collation (Jorge, 2026-11-05: "put
# netti into the collation and regenerate that xml"): the Eᵉ review is done on what comes out of the collation,
# so the draft, with its errors, has to be collated for them to be seen. A page
# 'dudosa' does not enter; a pending one (empty state) does, only in these books.
WITH_DRAFT = {'Nett', 'Peṭ'}
#: Pages of the book that are text of the book. What stays out is not the Nett: in Hardy
#: (1902) pp. 194-249 are «Extracts from the Commentary» and 250-289, appendices;
#: those pages are transcribed and reviewed like the others, but do not leave here as
#: text of the work (measured on the transcription, 2026-11-11); the `.htm` and the tagged
#: copy do carry them, because they are the record of the review. Of the Peṭ it is not measured.
TEXT = {'Nett': (1, 193)}
#: **Barua's edition (Peṭ) lays out something else than Hardy's** (2026-11-10). At the foot: the
#: sources with a letter or sign (`(a) Cf. M.I. 294`, `*S.N. 807.`) and the variants with a number and
#: full stop (`1. S. dve.`), not superscript. In the body: the calls to those sources (`uppādāya⁽ᵃ⁾`,
#: `adhigamāya.(a)`, `na passati.*`), which are the editor's and not the text's. Only in this book.
#: Mistral gives as a table (`| 1. S. om. | 8. B1. … |`) the notes of 19 pages.
#: A call `(a)` can also open a line of the text: it is a note only if a citation follows it.
_BARUA_FOOTER = re.compile(
    r'^\s*(?:\||\(\s*[a-z]\s*\)\s*(?:[Cc]f\b|[Ss]ee\b|ante\b|Dhs\b|[^\s.,]{1,6}[.,])'
    r'|[*†‡§]\s*\S|\d{1,2}\s*\.\s*\S|[1I]\s*\.?\s+(?:S|B[\d1īr]?|MSS)\b)')
_BARUA_CALL = re.compile(r'⁽\s*[a-zᵃ-ᶻʰʲʳʷˡˢˣ]+\s*⁾|\(\s*[a-zᵃ-ᶻʰʲʳʷˡˢˣ]\s*\)|(?<=\S)[*†‡§]+')
_MARKDOWN = re.compile(r'^\s*#+\s*')


def _load(libro: str) -> dict:
    try:
        with open(project_path('revision-pts', 'transcripciones', libro + '.json'),
                  encoding='utf-8') as fh:
            return json.load(fh)['hojas']
    except FileNotFoundError:
        return {}


def _fingerprint(libro: str):
    from foureditions.review import pts_transcription as rev
    return rev.scan(libro)          # (pdf, sha, first, last)


def _part(libro: str, text: str) -> tuple:
    """`(running head, rest)`: the running head is the first lines up to the last, among
    the first four, that announces it."""
    lines = [r.rstrip() for r in unicodedata.normalize('NFC', text).replace('\r', '').split('\n')]
    lines = [r for r in lines if r.strip()]
    notice = re.compile(RUNNING_HEAD[libro])
    end = -1
    for i, r in enumerate(lines[:4]):
        if notice.search(r) or _NUMBER_ONLY.match(r):
            end = i
    head = ' '.join(l.strip() for l in lines[:end + 1])
    rest = [r for r in lines[end + 1:] if not _SHELFMARK.match(r)]
    rest = [_STAR.sub('', r).rstrip() for r in rest]
    return head, rest


_INITIAL_CALL = re.compile(r'^\s*([⁰¹²³⁴⁵⁶⁷⁸⁹]+)')
_SUPERSCRIPTS = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')


def _where_footer(renglones: list, i: int) -> int:
    """Where the footnotes start. A body line can also open with the
    call glued to its first word (`¹⁷Akkharaṃ padaṃ…`, `¹Desanā vicayo…`): the
    foot starts at the last line opening with call 1, which numbers the foot from
    the start of each page (Jorge, 2026-11-05: "here it cuts the last two lines of the
    text as if it were critical apparatus"). Without call 1, the first that opens with one."""
    candidatos = [k for k in range(i, len(renglones)) if gretil._FOOTER.match(renglones[k])]
    if not candidatos:
        return len(renglones)
    some = [k for k in candidatos
            if int(_INITIAL_CALL.match(renglones[k]).group(1).translate(_SUPERSCRIPTS)) == 1]
    return some[-1] if some else candidatos[0]


def _block(libro: str, numero: int, text: str, state: str = 'draft') -> str:
    """The sheet written in the format of GRETIL's files (`gretil.to_html`)."""
    if libro == 'Peṭ':
        text = '\n'.join(_MARKDOWN.sub('', r) for r in text.split('\n'))
    head, rest = _part(libro, text)
    calls = []

    def _source(m):
        calls.append(m.group(0))
        return gretil.SOURCE_CALL.format(len(calls) - 1)

    if libro == 'Peṭ':
        j = next((k for k, r in enumerate(rest) if _BARUA_FOOTER.match(r)), len(rest))
        rest = [_BARUA_CALL.sub(_source, r) if k < j else r for k, r in enumerate(rest)]
    else:
        j = _where_footer(rest, 0)
    # a call opening a body line is marked apart: without this it would be glued to the
    # previous line and `22` + `17Akkharaṃ` would be `2217Akkharaṃ`
    rest = [_INITIAL_CALL.sub(
        lambda m: gretil.INITIAL_CALL.format(m.group(1).translate(_SUPERSCRIPTS)), r) if k < j else r
             for k, r in enumerate(rest)]
    arriba, body, footer = gretil.distribute_sheet(numero, '\n'.join(rest), lambda _r, _i: j)
    return gretil.to_html(numero, head, body, footer, titles=arriba, calls=calls, state=state)


def page(libro: str, numero: int, text: str) -> 'gretil.Pagina':
    return gretil.read_block(_block(libro, numero, text), numero)


def _stamp(libro: str):
    """What changes when a page is reviewed or corrected: the transcriptions file."""
    try:
        e = os.stat(project_path('revision-pts', 'transcripciones', libro + '.json'))
        return (e.st_mtime_ns, e.st_size)
    except OSError:
        return None


_MEMO = {}


def reviewed(libro: str) -> dict:
    """`{page: Pagina}` of the pages reviewed by Jorge on the current scan."""
    stamp = _stamp(libro)
    if libro in _MEMO and _MEMO[libro][0] == stamp:
        return _MEMO[libro][1]
    desde, hasta = TEXT.get(libro, (1, 10 ** 6))
    out = {p: page(libro, p, r['texto']) for p, r in _current(libro) if desde <= p <= hasta}
    _MEMO[libro] = (stamp, out)
    return out


def _current(libro: str) -> list:
    """`[(page, sheet)]` of those that count today, in page order."""
    out = []
    for p, r in _load(libro).items():
        valido = r.get('estado') in VALID_STATES or (libro in WITH_DRAFT and not r.get('estado'))
        if valido and r.get('texto'):
            out.append((int(p), r))
    return sorted(out, key=lambda x: x[0])


#: The pages of a GRETIL volume that were read whole from the scan.
HTML_REVIEWED = {'SN II': 'SN-II-109-116'}
_HTML_NOTE = ('Generated by foureditions from {}. Do not edit by hand. A page marked '
              'page-status: draft has not been reviewed against the scan.')


def _html_path(name: str) -> str:
    return project_path('revision-pts', 'transcripciones', name + '.htm')


def book_html(libro: str) -> str:
    """The whole file of a transcribed work, in GRETIL's format."""
    blocks = [_block(libro, p, r['texto'], 'reviewed' if r.get('estado') in VALID_STATES else 'draft')
               for p, r in _current(libro)]
    return gretil.html_document(f'{libro}: PTS edition, transcribed from the scan',
                                 _HTML_NOTE.format(libro + '.json'), blocks)


def volume_html(volume: str) -> str:
    return gretil.html_document(f'{volume}: pages transcribed from the scan',
                                 _HTML_NOTE.format('hojas.json'), gretil.html_reviewed(volume))


def _save(name: str, content: str) -> None:
    path = _html_path(name)
    temporal = path + '.tmp'
    with open(temporal, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(content)
    os.replace(temporal, path)


def write_html(libro: str) -> None:
    """Rewrites a work's `.htm`; the `.json` is still the record of the review."""
    _save(libro, book_html(libro))


def main() -> int:
    for book in gretil.TRANSCRIBED:
        write_html(book)
    for volume, name in HTML_REVIEWED.items():
        _save(name, volume_html(volume))
    return 0


def _run_as_main():
    raise SystemExit(main())


if __name__ == '__main__':
    _run_as_main()


def state(libro: str) -> dict:
    """How much of the work is reviewed: `{total, revisadas, pendientes, dudosas,
    obsoletas, completa}`."""
    first, ultima = SCAN_LIMITS[libro]
    sheets = _load(libro)
    c = {'total': ultima - first + 1, 'revisadas': 0, 'dudosas': 0, 'obsoletas': 0}
    for p in range(first, ultima + 1):
        r = sheets.get(str(p))
        if r and r.get('estado') in VALID_STATES and r.get('texto'):
            c['revisadas'] += 1
        elif r and r.get('estado') == 'dudoso':
            c['dudosas'] += 1
    c['pendientes'] = c['total'] - c['revisadas'] - c['dudosas'] - c['obsoletas']
    c['completa'] = c['revisadas'] == c['total']
    return c
