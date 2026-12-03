#!/usr/bin/env python3
"""word_index — the «Word Index to the Pāli Tipiṭaka and Other Pāli Texts» as a
source of located lexical evidence (Jorge, 2026-11-15: «Quiero hacer más
revisiones usando la fuente de índice… Necesito una API para esta labor con esa
fuente»; everything inside foureditions, a library and HTTP routes, the whole
index).

The index (three PDFs, 4,453 pages, in `PDF_DIR`, outside the repository, read
only) lists every form of the PTS editions it covers with the places where it
stands: `’aho Ap: 65-28; 147-3; 500-27`. It is **an index, not a text**: it
gives no order of words inside a line, and its presence or absence proves
nothing by itself — the scan of the book decides (see `INFO.md` beside the
PDFs, §19).

`python -m foureditions.sources.word_index --construir` (~1 min) reads the PDFs
and writes `data/derived/word-index.sqlite` (derived, not versioned; the index
is © its compilers, so nothing of it goes into the repository). Everything
else here reads that file, read-only.

What is read off the PDF, measured over the three files (2026-11-15):

- two columns; an entry starts at the column's left edge and its continuation
  lines are indented; an entry runs on over columns, pages and files;
- **bold** is the work siglum (`Ap:`, `Vin: I.`) and the volume (`II.`),
  nothing else; the form is what stands before the entry's first bold span;
- locators: `124-18` page-line, `-22` another line of the same page, `94-#4`
  and `#129` a `#` number (kept as `marca`: its convention is not verified —
  not assumed to be a line), `15.17` page.line in the verse books (Sn, Th,
  Thī, Dhp), where every token is a whole locator;
- inside Sn, Th, Thī and Dhp, references to another work (`; Th-#130 -#237`):
  kept as `remite` with that work's siglum, not interpreted;
- a token cut by the line end (`347-` / `#22`, `Th-` / `#202`) is one token.

Anything that fits none of this is kept as `tipo='sin_interpretar'` with its
raw text: nothing is dropped and nothing is guessed.

**Notation**: `forma` is the form as the index prints it (the declared
exception to the no-raw-pali rule for this module: an index entry is a
citation key, and changing it would break the lookup); `letras` is the
comparison key (NFC, lower case, letters only), the same as
`review.ps_word_index.letters`.

The binding of each siglum to our PTS volumes (`BINDING`) is by name. Whether
the edition the index cites is the one of our copy is **not verified** here;
`agreement()` measures it page by page for whoever asks.
"""
from __future__ import annotations

import collections
import hashlib
import os
import re
import sqlite3
import sys
import unicodedata

from foureditions.config.runtime import project_path

PDF_DIR = os.environ.get('FOUREDITIONS_WORD_INDEX', os.path.join('..', 'wordindex'))
PDFS = tuple(f'WIToPaliTiPitaka_Part{n}.pdf' for n in (1, 2, 3))
DB = project_path('word-index.sqlite')
SCHEMA = 1

#: index siglum -> the name of our PTS volume (`pts.books()`), with `{v}` for the
#: Roman volume. By name only; `None`: we hold no such volume.
BINDING = {
    'Vin': 'Vin {v}', 'D': 'DN {v}', 'M': 'MN {v}', 'S': 'SN {v}', 'A': 'AN {v}',
    'Khp': 'Khp', 'Dhp': 'Dhp', 'Ud': 'Ud', 'It': 'It', 'Sn': 'Sn', 'Vv': 'Vv', 'Pv': 'Pv',
    'Th': 'Th & Th', 'Thī': 'Th & Th', 'Ja': 'Ja {v}', 'NiddI': 'Nidd I',
    'PaṭisI': 'Patis I', 'PaṭisII': 'Patis II', 'Ap': 'Ap', 'Bv': 'Bv', 'Cp': 'Cp',
    'Dhs': 'Dhs', 'Vibh': 'Vibh', 'Dhātuk': 'Dhātuk', 'Pp': 'Pp', 'Kv': 'Kv',
    'Dukap': 'Dukap', 'Tikap': 'Tikap {v}', 'Mil': 'Mil', 'Vism': None,
}
#: works whose locators are whole tokens (`15.17`, `#129`), not page + lines
_VERSE_BOOKS = ('Sn', 'Th', 'Thī', 'Dhp')


def letters(s: str) -> str:
    """Lower-case letters only, NFC: the comparison key."""
    return ''.join(c for c in unicodedata.normalize('NFC', s.lower()) if c.isalpha() and c != 'º')


# ───────────────────────────────────────────────────────────── reading the PDF

_WORK = re.compile(r'([^\W\d_]+):')
_VOLUME = re.compile(r'\b([IVX]+)\.')
_PAGE_LINE = re.compile(r'^(\d+)-(\d+)$')
_LINE = re.compile(r'^-(\d+)$')
_PAGE_MARK = re.compile(r'^(\d+)-#(\d+)$')
_MARK = re.compile(r'^-?#(\d+)$')
_DOT = re.compile(r'^-?(\d+)\.(\d+)$')
_OTHER = re.compile(r'^([^\W\d_]+)-(.+)$')


def _lines(page) -> list:
    """The page's text lines in reading order (left column, then right), each
    `(x, [(bold, text), …])`. PyMuPDF sometimes gives one printed line in
    several pieces: pieces of the same column and height are one line."""
    mid = page.rect.width / 2
    rows = collections.defaultdict(list)
    for b in page.get_text('dict')['blocks']:
        for ln in b.get('lines', []):
            spans = [s for s in ln['spans'] if s['text']]
            if not spans or all('Italic' in s['font'] for s in spans):
                continue                                  # the running head
            x, y = ln['bbox'][0], ln['bbox'][1]
            rows[(x >= mid - 2, round(y))].append((x, [('Bold' in s['font'], s['text']) for s in spans]))
    out = []
    for (right, y) in sorted(rows):
        pieces = sorted(rows[(right, y)])
        out.append((right, pieces[0][0], [sp for _, sps in pieces for sp in sps]))
    return out


def _form(spans: list) -> str:
    """The form of an entry from its regular spans (`'\n'` marks a line end). A
    justified line prints a long form letter by letter (`a n a n u k u l a …`):
    there the spaces are the printer's. A form that runs over the line is
    joined as printed, hyphen included (the index writes compounds with one)."""
    out = []
    for line in ''.join(spans).split('\n'):
        parts = line.split()
        if len(parts) > 3 and sum(len(p) <= 3 for p in parts) >= 0.8 * len(parts):
            out.append(''.join(parts))
        elif parts:
            out.append(' '.join(parts))
    return ''.join(out)


class _Parser:
    """The state the index's abbreviated references need: the entry, its work,
    volume and page, and a token left open by a line end."""

    def __init__(self, db):
        self.db = db
        self.entry = None
        self.in_form = False
        self.form_spans = []
        self.work = self.volume = ''
        self.page = None
        self.other = ''              # the other work a verse book refers to
        self.open = ''               # a token cut by the line end
        self.seq = 0
        self.where = None            # (part, pdf page, column) of what is being read
        self.n_entries = self.n_refs = self.n_raw = 0

    # entries
    def start(self):
        self._close()
        self.in_form, self.form_spans = True, []
        self.work = self.volume = self.other = ''
        self.page = None
        self.seq = 0
        self.entry_where = self.where

    def _open_entry(self):
        form = _form(self.form_spans)
        part, pdf_page, column = self.entry_where
        cur = self.db.execute(
            'INSERT INTO entrada (forma, letras, parte, pagina_pdf, columna) VALUES (?,?,?,?,?)',
            (form, letters(form), part, pdf_page, column))
        self.entry = cur.lastrowid
        self.in_form = False
        self.n_entries += 1

    def _close(self):
        if self.in_form and self.form_spans:      # an entry with no reference at all
            self._open_entry()
        self.flush()
        self.entry = None

    # spans
    def bold(self, t: str):
        if self.in_form:
            self._open_entry()
        self.flush()
        m = _WORK.search(t)
        if m:
            self.work, self.volume, self.page, self.other = m.group(1), '', None, ''
        v = _VOLUME.search(t[m.end():] if m else t)
        if v:
            self.volume, self.page = v.group(1), None

    def regular(self, t: str):
        if self.in_form:
            self.form_spans.append(t)
            return
        for tok in t.split():
            if self.open:
                tok, self.open = self.open + tok, ''
            if tok.endswith('-'):
                self.open = tok
                continue
            self.token(tok)

    def flush(self):
        if self.open:
            self._ref('sin_interpretar', self.open)
            self.open = ''

    def token(self, raw: str):
        if raw == ';':
            self.other = ''
            return
        tok = raw.rstrip(';')
        end = raw.endswith(';')
        if self.entry is None:
            return self._orphan(raw)
        m = _OTHER.match(tok)
        if m and self.work in _VERSE_BOOKS + tuple('ABN'[i] + w for i in range(3) for w in _VERSE_BOOKS):
            self.other = m.group(1)
            tok = m.group(2)
            if not tok.startswith(('#', '-')) and not tok[0].isdigit():
                self._ref('sin_interpretar', raw)
                return
        if self.other:
            mm, md = _MARK.match(tok), _DOT.match(tok)
            if mm:
                self._ref('remite', raw, other=self.other, mark=int(mm.group(1)))
            elif md:
                self._ref('remite', raw, other=self.other, page=int(md.group(1)), line=int(md.group(2)))
            else:
                self._ref('sin_interpretar', raw, other=self.other)
        elif (m := _PAGE_LINE.match(tok)):
            self.page = int(m.group(1))
            self._ref('pagina_linea', raw, page=self.page, line=int(m.group(2)))
        elif (m := _LINE.match(tok)) and self.page is not None:
            self._ref('pagina_linea', raw, page=self.page, line=int(m.group(1)))
        elif (m := _PAGE_MARK.match(tok)):
            self.page = int(m.group(1))
            self._ref('pagina_marca', raw, page=self.page, mark=int(m.group(2)))
        elif (m := _MARK.match(tok)):
            if self.page is not None and self.work not in _VERSE_BOOKS:
                self._ref('pagina_marca', raw, page=self.page, mark=int(m.group(1)))
            else:
                self._ref('marca', raw, mark=int(m.group(1)))
        elif (m := _DOT.match(tok)):
            self._ref('pagina_linea', raw, page=int(m.group(1)), line=int(m.group(2)))
        else:
            self._ref('sin_interpretar', raw)
        if end and self.work not in _VERSE_BOOKS:
            self.page = None

    def _orphan(self, raw: str):
        self.n_raw += 1
        self.db.execute('INSERT INTO huerfano (parte, pagina_pdf, columna, texto) VALUES (?,?,?,?)',
                        (*self.where, raw))

    def _ref(self, kind: str, raw: str, page=None, line=None, mark=None, other=''):
        if self.entry is None:
            return self._orphan(raw)
        if kind == 'sin_interpretar':
            self.n_raw += 1
        self.seq += 1
        self.n_refs += 1
        part, pdf_page, column = self.where
        self.db.execute(
            'INSERT INTO referencia (entrada, orden, obra, volumen, pagina, linea, marca, tipo, remite, '
            'crudo, parte, pagina_pdf, columna) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (self.entry, self.seq, self.work, self.volume, page, line, mark, kind, other, raw,
             part, pdf_page, column))


_DDL = """
CREATE TABLE info (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE entrada (
    id INTEGER PRIMARY KEY, forma TEXT NOT NULL, letras TEXT NOT NULL,
    parte INTEGER, pagina_pdf INTEGER, columna INTEGER);
CREATE TABLE referencia (
    id INTEGER PRIMARY KEY, entrada INTEGER NOT NULL REFERENCES entrada(id), orden INTEGER,
    obra TEXT, volumen TEXT, pagina INTEGER, linea INTEGER, marca INTEGER,
    tipo TEXT, remite TEXT, crudo TEXT, parte INTEGER, pagina_pdf INTEGER, columna INTEGER);
CREATE TABLE huerfano (id INTEGER PRIMARY KEY, parte INTEGER, pagina_pdf INTEGER, columna INTEGER, texto TEXT);
"""
_INDEXES = """
CREATE INDEX entrada_forma ON entrada(forma);
CREATE INDEX entrada_letras ON entrada(letras);
CREATE INDEX referencia_entrada ON referencia(entrada);
CREATE INDEX referencia_sitio ON referencia(obra, volumen, pagina, linea);
"""


def build(pdf_dir: str = PDF_DIR, db_path: str = DB) -> dict:
    """Reads the three PDFs and writes the database anew (the old one is
    replaced only when the new one is complete). Returns the counts."""
    import fitz
    tmp = db_path + '.nuevo'
    if os.path.exists(tmp):
        os.remove(tmp)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(_DDL)
    p = _Parser(db)
    hashes, pages = {}, 0
    for part, name in enumerate(PDFS, 1):
        path = os.path.join(pdf_dir, name)
        with open(path, 'rb') as fh:
            hashes[name] = hashlib.sha256(fh.read()).hexdigest()
        doc = fitz.open(path)
        edges = {}
        for n in range(doc.page_count):
            pages += 1
            rows = _lines(doc[n])
            for right in (False, True):       # the entry edge of each column, on this page
                xs = [x for r, x, _ in rows if r == right]
                edges[right] = min(xs) if xs else 0
            for right, x, spans in rows:
                p.where = (part, n + 1, 2 if right else 1)
                # a column that holds only continuation lines has its minimum
                # at the indented edge: the entry edge is known from the page
                # width (left 57, right 306 of 595 points; indent ~14)
                entry_x = 57 if not right else 306
                if abs(x - entry_x) < 5:
                    p.start()
                elif p.in_form:
                    p.form_spans.append('\n')
                for is_bold, t in spans:
                    (p.bold if is_bold else p.regular)(t)
    p._close()
    db.executescript(_INDEXES)
    info = {'schema': SCHEMA, 'paginas': pages, 'entradas': p.n_entries, 'referencias': p.n_refs,
            'sin_interpretar': p.n_raw, **{f'sha256:{k}': v for k, v in hashes.items()}}
    db.executemany('INSERT INTO info VALUES (?,?)', [(k, str(v)) for k, v in info.items()])
    db.commit()
    db.close()
    os.replace(tmp, db_path)
    _CONNECTIONS.clear()
    return info


# ───────────────────────────────────────────────────────────────── the queries

class NoIndex(RuntimeError):
    """The database has not been built (or is of another schema)."""


_CONNECTIONS = {}


def connect(db_path: str = DB) -> sqlite3.Connection:
    """A read-only connection, one per thread."""
    import threading
    key = (db_path, threading.get_ident())
    if key not in _CONNECTIONS:
        if not os.path.exists(db_path):
            raise NoIndex(f'{db_path} no existe: python -m foureditions.sources.word_index --construir')
        c = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
        c.row_factory = sqlite3.Row
        if (c.execute("SELECT valor FROM info WHERE clave='schema'").fetchone() or [''])[0] != str(SCHEMA):
            raise NoIndex(f'{db_path} es de otro esquema: reconstrúyelo')
        _CONNECTIONS[key] = c
    return _CONNECTIONS[key]


def info() -> dict:
    """What the database holds and what it was built from."""
    c = connect()
    d = {r['clave']: r['valor'] for r in c.execute('SELECT * FROM info')}
    d['obras'] = {r[0]: r[1] for r in c.execute(
        'SELECT obra, COUNT(*) FROM referencia GROUP BY obra ORDER BY 2 DESC')}
    return d


def volume_name(work: str, volume: str = '') -> str | None:
    """Our PTS volume for an index siglum and volume (by name; see `BINDING`)."""
    b = BINDING.get(work)
    return b.format(v=volume) if b else None


def index_place(volume_name_: str) -> tuple | None:
    """The index's (siglum(s), volume) for one of our PTS volumes: `'DN II'` ->
    `(('D',), 'II')`, `'Th & Th'` -> `(('Th', 'Thī'), '')`."""
    works, vol = [], ''
    for w, b in BINDING.items():
        if not b:
            continue
        if b == volume_name_:
            works.append(w)
        elif '{v}' in b and volume_name_.startswith(b.split('{v}')[0]):
            works.append(w)
            vol = volume_name_[len(b.split('{v}')[0]):]
    return (tuple(works), vol) if works else None


def _row(r) -> dict:
    return {k: r[k] for k in r.keys()}


def lookup(form: str, exact: bool = True, work: str = '', limit: int = 5000) -> list:
    """The entries for a form, each with its references in the index's order.
    `exact`: the form as printed; otherwise by letters (case, hyphens,
    apostrophes and spaces do not count). `work` keeps one siglum's references."""
    c = connect()
    rows = c.execute('SELECT * FROM entrada WHERE forma = ?' if exact else
                     'SELECT * FROM entrada WHERE letras = ?',
                     (unicodedata.normalize('NFC', form) if exact else letters(form),)).fetchall()
    out = []
    for e in rows:
        q, a = 'SELECT * FROM referencia WHERE entrada = ?', [e['id']]
        if work:
            q, a = q + ' AND obra = ?', a + [work]
        refs = [_row(r) for r in c.execute(q + ' ORDER BY orden LIMIT ?', a + [limit])]
        out.append({**_row(e), 'referencias': refs})
    return out


def forms_at(work, volume: str = '', page: int | None = None, line: int | None = None) -> list:
    """The forms the index places at a page (or a line) of a work, as
    `{forma, letras, lineas: [..], marcas: [..]}` sorted by form. **No order
    inside the line is implied** — the index has none. `work` is a siglum or a
    tuple of them."""
    works = (work,) if isinstance(work, str) else tuple(work)
    q = (f"SELECT e.forma, e.letras, r.linea, r.marca FROM referencia r JOIN entrada e ON e.id = r.entrada "
         f"WHERE r.obra IN ({','.join('?' * len(works))}) AND r.volumen = ? AND r.pagina = ? AND r.remite = ''")
    a = [*works, volume, page]
    if line is not None:
        q, a = q + ' AND r.linea = ?', a + [line]
    out = {}
    for r in connect().execute(q, a):
        d = out.setdefault(r['forma'], {'forma': r['forma'], 'letras': r['letras'], 'lineas': [], 'marcas': []})
        if r['linea'] is not None:
            d['lineas'].append(r['linea'])
        if r['marca'] is not None:
            d['marcas'].append(r['marca'])
    for d in out.values():
        d['lineas'].sort()
        d['marcas'].sort()
    return sorted(out.values(), key=lambda d: d['forma'])


def pages_of(work, volume: str = '') -> list:
    """The pages of a work's volume the index has any reference to."""
    works = (work,) if isinstance(work, str) else tuple(work)
    return [r[0] for r in connect().execute(
        f"SELECT DISTINCT pagina FROM referencia WHERE obra IN ({','.join('?' * len(works))}) "
        "AND volumen = ? AND pagina IS NOT NULL AND remite = '' ORDER BY 1", [*works, volume])]


def attestation(form: str, work='', volume: str = '', page: int | None = None,
                near: int = 1) -> dict:
    """Where the index knows a form, by letters, seen from a place:
    `exacta` (that page), `cercana` (within `near` pages), `en_otra_parte`
    (elsewhere in the index), `sin_atestiguar`. Never «wrong»: the index only
    attests."""
    key = letters(form)
    works = (work,) if isinstance(work, str) else tuple(work)
    c = connect()
    ids = [r[0] for r in c.execute('SELECT id FROM entrada WHERE letras = ?', (key,))]
    if not ids:
        return {'forma': form, 'estado': 'sin_atestiguar', 'referencias': 0}
    marks = ','.join('?' * len(ids))
    total = c.execute(f'SELECT COUNT(*) FROM referencia WHERE entrada IN ({marks})', ids).fetchone()[0]
    state, pages = 'en_otra_parte', []
    if work and page is not None:
        pages = [r[0] for r in c.execute(
            f"SELECT DISTINCT pagina FROM referencia WHERE entrada IN ({marks}) AND obra IN "
            f"({','.join('?' * len(works))}) AND volumen = ? AND pagina BETWEEN ? AND ? AND remite = ''",
            [*ids, *works, volume, page - near, page + near])]
        state = 'exacta' if page in pages else 'cercana' if pages else 'en_otra_parte'
    return {'forma': form, 'estado': state, 'referencias': total, 'paginas_cercanas': sorted(pages)}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if '--construir' in argv:
        for k, v in build().items():
            print(k, v)
        return 0
    if argv:
        for e in lookup(argv[0], exact=False):
            print(e['forma'], ' '.join(f"{r['obra']} {r['volumen']}{'.' if r['volumen'] else ''}{r['crudo']}"
                                        for r in e['referencias'][:40]))
        return 0
    print(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main())
