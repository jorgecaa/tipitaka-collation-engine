"""Local access to supplied PTS facsimiles that lack a digital PTS witness."""
from pathlib import Path
from urllib.parse import urlencode
import html

BOOKS = {
    'Kv': ('Kathāvatthu · tomos I y II', 'Arnold C. Taylor, PTS, reimpresión conjunta de 1979', 'kathavatthu-I-II.pdf'),
    'Yam I': ('Yamaka · tomo I', 'C. A. F. Rhys Davids, PTS', 'yamaka-I.pdf'),
    'Yam II': ('Yamaka · tomo II', 'C. A. F. Rhys Davids, PTS', 'yamaka-II.pdf'),
    'Dhātuk': ('Dhātukathā', 'E. R. Gooneratne, PTS, 1987 (con comentario)', 'dhatukatha-con-comentario.pdf'),
    'Pp': ('Puggalapaññatti', 'Richard Morris, PTS, 1883', 'puggalapannatti.pdf'),
    'Vibh': ('Vibhaṅga', 'C. A. F. Rhys Davids, PTS, 1904 (reimpresión 1978)', 'vibhanga.pdf'),
    'Peṭ': ('Peṭakopadesa', 'Arabinda Barua, PTS, 1949', 'petakopadesa.pdf'),
    'Nett': ('Nettippakaraṇa', 'E. Hardy, PTS, 1902', 'netti.pdf'),
}


def link(book):
    return '/escaneos/pts?' + urlencode({'libro': book})


def source(book):
    from foureditions.rendering import ocr_pts
    if book not in BOOKS or book in ocr_pts.WITHDRAWN:
        return None
    pair = ocr_pts.donde(book, 1)
    if not pair or not Path(pair[0]).is_file():
        return None
    return Path(pair[0])


def get(path, query):
    if path not in ('/escaneos/pts', '/escaneos/pts/pdf', '/escaneos/pts/imagen'):
        return None
    book = query.get('libro', '')
    pdf = source(book)
    if pdf is None:
        return 'Escaneo no disponible', 'text/plain; charset=utf-8', 404, {}
    from foureditions.rendering import ocr_pts, facsimile
    first, last = ocr_pts.LIMITS[book]
    title, editor, filename = BOOKS[book]
    if path.endswith('/pdf'):
        disposition = 'attachment' if query.get('descargar') == '1' else 'inline'
        return pdf.read_bytes(), 'application/pdf', 200, {'Content-Disposition': f'{disposition}; filename="{filename}"'}
    try:
        page = int(query.get('pagina', first))
    except (ValueError, TypeError):
        return 'Página inválida', 'text/plain; charset=utf-8', 400, {}
    if not first <= page <= last:
        return 'Página fuera del escaneo', 'text/plain; charset=utf-8', 404, {}
    if path.endswith('/imagen'):
        key = facsimile.pts_key('Yam', book.split()[1], page) if book.startswith('Yam ') else facsimile.pts_key(book, 0, page)
        image = Path(facsimile.image_path(key))
        if not image.is_file() or facsimile.state(key).get('estado') != 'local':
            return 'Imagen no disponible', 'text/plain; charset=utf-8', 404, {}
        return image.read_bytes(), 'image/jpeg', 200, {}
    def url(route='', **values):
        return html.escape('/escaneos/pts' + route + '?' + urlencode({'libro': book, **values}), quote=True)
    volumes = ' · '.join(f'<a href="{html.escape(link(v), quote=True)}">Tomo {v.split()[1]}</a>' for v in ('Yam I', 'Yam II')) if book.startswith('Yam ') else ''
    if book == 'Kv':
        volumes = f'<a href="{url(pagina=1)}">Tomo I</a> · <a href="{url(pagina=317)}">Tomo II</a>'
    previous = f'<a href="{url(pagina=page-1)}">← Anterior</a>' if page > first else '<span>← Anterior</span>'
    following = f'<a href="{url(pagina=page+1)}">Siguiente →</a>' if page < last else '<span>Siguiente →</span>'
    body = f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · PTS</title>
<style>body{{margin:0;font:16px system-ui;background:#eee;color:#222}}header{{background:white;padding:14px 24px;position:sticky;top:0;box-shadow:0 1px 4px #bbb}}h1{{font-size:22px;margin:10px 0 3px}}nav,form{{display:flex;align-items:center;gap:16px;flex-wrap:wrap}}nav{{margin-top:12px}}a{{color:#225c91}}input{{font:inherit;width:5em}}button{{font:inherit}}main{{padding:15px;text-align:center;overflow:auto}}img{{max-width:100%;width:950px;height:auto;background:white}}.nota{{font-size:14px;color:#555;margin:8px 0}}nav span{{color:#999}}</style>
<header><a href="/">← Libros</a><h1>{html.escape(title)} · PTS</h1><div>{html.escape(editor)}</div>
<p class="nota">Puedes revisar y corregir la transcripción de esta edición contra el escaneo.</p>
<nav>{volumes}<a href="{url().replace('/escaneos/pts?', '/ee-transcripcion?')}">Revisar transcripción Eᵉ</a>{previous}<form action="/escaneos/pts"><input type="hidden" name="libro" value="{html.escape(book, quote=True)}"><label>Página impresa <input aria-label="Página impresa" name="pagina" type="number" min="{first}" max="{last}" value="{page}"></label><span>de {last}</span><button>Ir</button></form>{following}<a href="{url('/pdf')}">Abrir PDF completo</a><a href="{url('/pdf', descargar=1)}">Descargar PDF</a></nav></header>
<main><a href="{url('/imagen', pagina=page)}" target="_blank" rel="noopener" title="Abrir imagen a tamaño completo"><img src="{url('/imagen', pagina=page)}" alt="{html.escape(title)} PTS, página impresa {page}"></a></main></html>'''
    return body, 'text/html; charset=utf-8', 200, {}
