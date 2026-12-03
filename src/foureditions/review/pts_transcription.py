"""Human review of an OCR draft against a compatible PTS scan, by printed page."""
import datetime
import functools
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

from foureditions.config.runtime import project_path
from foureditions.review import persistence, backup as respaldo
from foureditions.review.review_provenance import configured_actor
from foureditions.web import scan_viewer

LOCK = threading.RLock()
STATES = ('', 'coincide', 'difiere', 'dudoso')
FILTERS = ('todos', 'pendientes', 'difieren', 'coinciden', 'dudosos', 'blacklist', 'otros')


class Conflict(ValueError):
    pass


def storage(book):
    if book not in scan_viewer.BOOKS:
        raise ValueError('Libro desconocido')
    return Path(project_path('revision-pts', 'transcripciones', book + '.json'))


@functools.lru_cache(maxsize=8)
def _hash(path, modified, size):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def scan(book, page=None):
    from foureditions.rendering import ocr_pts
    pdf = scan_viewer.source(book)
    if pdf is None:
        raise ValueError('Sin escaneo compatible: revisión bloqueada')
    first, last = ocr_pts.LIMITS[book]
    if page is not None and not first <= page <= last:
        raise ValueError('Página fuera del escaneo')
    stat = pdf.stat()
    return pdf, _hash(str(pdf), stat.st_mtime_ns, stat.st_size), first, last


def load(book):
    try:
        doc = json.loads(storage(book).read_text())
    except FileNotFoundError:
        doc = {'schema_version': 1, 'edicion': 'Ee', 'libro': book, 'hojas': {}}
    if not isinstance(doc.get('hojas'), dict):
        raise ValueError('Documento de transcripción inválido')
    return doc


def version(record):
    return hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def category(record, sha):
    if record and record.get('source_sha256') != sha:
        return 'otros'
    return {'coincide': 'coinciden', 'difiere': 'difieren', 'dudoso': 'dudosos'}.get((record or {}).get('estado'), 'pendientes')


def listing(book):
    _, sha, first, last = scan(book)
    doc = load(book)
    pages = [{'pagina': p, 'categoria': category(doc['hojas'].get(str(p)), sha)} for p in range(first, last+1)]
    counts = {key: sum(p['categoria'] == key for p in pages) for key in FILTERS}
    counts['todos'] = len(pages)
    return {'libro': book, 'titulo': scan_viewer.BOOKS[book][0], 'editor': scan_viewer.BOOKS[book][1],
            'paginas': pages, 'estados': counts, 'unidad': 'páginas de transcripción'}


def case(book, page):
    _, sha, _, _ = scan(book, page)
    saved = load(book)['hojas'].get(str(page))
    current = saved if saved and saved.get('source_sha256') == sha else {}
    return {'libro': book, 'pagina': page, 'source_sha256': sha, 'version': version(saved),
            'texto': current.get('texto', ''), 'texto_ocr': current.get('texto_ocr', ''),
            'estado': current.get('estado', ''), 'revisada': current.get('estado') in ('coincide', 'difiere'),
            'nota': current.get('nota', ''), 'fuente_cambiada': bool(saved and not current)}


def _check(book, page, expected, sha):
    _, current, _, _ = scan(book, page)
    if sha != current:
        raise Conflict('El PDF cambió: vuelve a cargar la página')
    doc = load(book)
    previous = doc['hojas'].get(str(page))
    if version(previous) != expected:
        raise Conflict('La transcripción cambió en otra ventana: vuelve a cargarla')
    return doc, previous


def _write(book, page, doc, previous, data):
    if previous:
        data['historial'] = previous.get('historial', []) + [{k:v for k,v in previous.items() if k != 'historial'}]
    data['fecha'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    doc['hojas'][str(page)] = data
    persistence.write_document(storage(book), doc, backup=respaldo, lock=LOCK)
    _update_html(book)
    return case(book, page)


def _update_html(book):
    """The `.htm` is derived from the JSON already saved: if it fails, the answer is not lost and a warning is given."""
    from foureditions.sources import gretil, transcriptions as transcripciones
    if book not in gretil.TRANSCRIBED:
        return
    try:
        transcripciones.write_html(book)
    except Exception as error:
        print(f'{book}: no se pudo reescribir el HTML: {error}', file=sys.stderr)


def read_ocr(pdf, pdf_page):
    import fitz
    from foureditions.rendering import ocr_auto
    with fitz.open(pdf) as document:
        image = document[pdf_page-1].get_pixmap(dpi=220, colorspace=fitz.csGRAY).tobytes('png')
    result = subprocess.run(['tesseract', 'stdin', 'stdout', '--tessdata-dir', ocr_auto.TESSDATA,
                             '-l', ocr_auto.MODEL_T, '--psm', '6'], input=image,
                            capture_output=True, check=True, timeout=120,
                            env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
    return result.stdout.decode('utf-8')


def ocr(book, page, expected, sha):
    from foureditions.rendering import ocr_pts
    with LOCK:
        doc, previous = _check(book, page, expected, sha)
        if previous and previous.get('source_sha256') == sha and previous.get('texto'):
            raise Conflict('La página ya tiene texto: el OCR no lo sobrescribirá')
        pdf, n = ocr_pts.donde(book, page)
        frozen = ocr_pts.saved(book).get(str(page))
        if frozen and frozen.get('texto'):
            # Mistral's reading already frozen in data/derived/ocr-pts: the API is not called again.
            text, origin = frozen['texto'], 'Mistral OCR (congelado)'
        else:
            text, origin = read_ocr(pdf, n), 'Tesseract IAST'
        _check(book, page, expected, sha)
        return _write(book, page, doc, previous,
                      {'texto': text, 'texto_ocr': text, 'estado': '', 'source_sha256': sha,
                       'pdf_page': n, 'origen': origin, 'revisada_por': None})


def save(book, page, text, state, expected, sha, confirmed=False, note=''):
    if state not in STATES or not isinstance(text, str) or not isinstance(note, str):
        raise ValueError('Revisión inválida')
    if state in ('coincide', 'difiere') and (not confirmed or not text.strip()):
        raise ValueError('Confirma la lectura contra el escaneo antes de aprobarla')
    with LOCK:
        doc, previous = _check(book, page, expected, sha)
        current = previous if previous and previous.get('source_sha256') == sha else {}
        original = current.get('texto_ocr', '')
        if state in ('coincide', 'difiere'):
            state = 'coincide' if text == original else 'difiere'
        from foureditions.rendering import ocr_pts
        return _write(book, page, doc, previous,
                      {'texto': text, 'texto_ocr': original, 'estado': state,
                       'source_sha256': sha, 'pdf_page': ocr_pts.donde(book, page)[1],
                       'origen': current.get('origen', 'Transcripción manual'), 'nota': note,
                       'revisada_por': configured_actor() if state in ('coincide', 'difiere') else None})


def approved_pages(book):
    _, sha, _, _ = scan(book)
    return {page: row['texto'] for page, row in load(book)['hojas'].items()
            if row.get('source_sha256') == sha and row.get('estado') in ('coincide', 'difiere')}


def progress():
    books, states, totals = {}, {}, dict.fromkeys(FILTERS, 0)
    for book in scan_viewer.BOOKS:
        if scan_viewer.source(book) is None:
            continue
        counts = listing(book)['estados']
        done = counts['coinciden']+counts['difieren']+counts['dudosos']
        books[book] = [done, counts['pendientes'], counts['dudosos'], 0]
        states[book] = counts
        for name in FILTERS:
            totals[name] += counts[name]
    return {'libros': books, 'estados_libros': states, 'estados': totals, 'unidad': 'páginas de transcripción',
            'hechos': sum(v[0] for v in books.values()), 'pendientes': totals['pendientes'],
            'total': totals['todos'], 'dudosos': totals['dudosos']}
