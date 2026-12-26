#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""indice — an FTS5 of the four editions, in a single notation, for fast searching.

`expansion` asks for it: opening a peyyāla is searching for its opening sentence in the
rest of the canon, and doing it against the corpora as they are is very costly and also
fails. Two problems, one only of performance and the other of substance:

1. **Speed.** The PTS has its own FTS5 and answers instantly, but the
   Thai, the BJT and the VRI are searched by walking files: with a thousand marks per
   unit, measuring a sample took over half an hour.

2. **Notation.** The key comes from the already normalised text —the VRI's— and the
   corpora are each in their own. The Thai writes the niggahīta `ṁ`, so
   searching it for `sāvatthiyaṃ` returns **zero** for almost any word; the
   PTS splits words at line breaks (`bhikkhu-saṃgha`) and marks elision
   with an apostrophe, junctions the normaliser joins and the corpus does not have.

Keeping the **already normalised** text here solves both at once: it is searched
in the same notation it is asked in, and it is searched in an index.

The index is **derived**: it is rebuilt with `python3 indice.py --construir` and
not versioned. The corpora are read only through their modules, as the house rule says; what
is kept here is their normalised text and the citation of each chunk.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.index')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import functools
import json
import os
import sqlite3

from foureditions.alignment import pali_norm as pn

ROOT = workspace_root()
PATH = project_path('peyyala-fts.sqlite')
MANIFEST_PATH = project_path('indice-fts.json')
EDITIONS = ('vri', 'se', 'pts', 'bjt')

_connection = None


def connect(path: str = None) -> sqlite3.Connection:
    global _connection
    if _connection is None:
        _connection = sqlite3.connect(path or PATH)
    return _connection


def exists() -> bool:
    return os.path.exists(PATH) and os.path.getsize(PATH) > 0


# ---------------------------------------------------------------- build
#: PTS volumes the index does NOT collect (Jorge, 2026-10-16, option «A»):
#: the Sutta Nipāta, the Khuddaka GRETIL carries (2026-10-23) and the Theragāthā are read, but for now only to review them; put in here, the
#: collation could open abbreviations of the four nikāyas with their text.
PTS_EXCLUDED = ('Sn', 'Th & Th', 'Khp', 'Ud', 'It', 'Vv', 'Pv', 'Ja I', 'Ja II', 'Ja III', 'Ja IV',
             'Ja V', 'Ja VI', 'Nidd I', 'Nidd II', 'Patis I', 'Patis II', 'Ap', 'Bv', 'Cp', 'Mil',
             'Vin I', 'Vin II', 'Vin III', 'Vin IV', 'Vin V',
             'Dhs', 'Vibh', 'Dhātuk', 'Pp', 'Kv', 'Yam I', 'Yam II', 'Dukap', 'Tikap I', 'Tikap II',
             'Tikap III')


def _chunks(edicion: str):
    """(citation, raw text) of each page or passage, through its own module."""
    if edicion == 'pts':
        from foureditions.sources import pts as pts
        for b in pts.books():
            if b.abbr in PTS_EXCLUDED:
                continue
            for p in pts.pages(b.book_no):
                if p.text:
                    yield f'{b.abbr} {p.page_no}', p.text
    elif edicion == 'se':
        from foureditions.sources import se as se
        for v in se.volumes():
            for p in se.pages(v.number):
                if p.text:
                    yield f'Se {v.number}:{p.page_no}', p.text
    elif edicion == 'bjt':
        from foureditions.sources import bjt as bjt
        for b in bjt.books():
            for p in bjt.pages(b.name):
                t = bjt.clean('\n'.join(e.text for e in p.entries if e.is_body))
                if t:
                    yield f'{b.name}:{p.page_no}', t
    else:
        from foureditions.sources import vri as vri
        for f in vri.files():
            for p in vri.paragraphs(f.name):
                if p.text:
                    yield f'{f.name}:{p.number}', p.text


def construye(path: str = None, editions=EDITIONS, warning=print) -> dict:
    """Rebuilds the index from the corpora. Returns how many chunks per edition."""
    target = path or PATH
    if os.path.exists(target):
        os.remove(target)
    con = sqlite3.connect(target)
    con.execute('CREATE VIRTUAL TABLE trozos USING fts5('
                'edicion UNINDEXED, cita UNINDEXED, texto, tokenize="unicode61")')
    count = {}
    for e in editions:
        n = 0
        rows = []
        for citation, bruto in _chunks(e):
            rows.append((e, citation, pn.normalize(bruto, e)))
            n += 1
            if len(rows) >= 500:
                con.executemany('INSERT INTO trozos VALUES (?,?,?)', rows)
                rows = []
        if rows:
            con.executemany('INSERT INTO trozos VALUES (?,?,?)', rows)
        con.commit()
        count[e] = n
        if warning:
            warning(f'   {e}: {n} trozos')
    con.close()
    global _connection, _READER
    _connection = None
    _READER = None
    return count


# ---------------------------------------------------------------- search
#: **The two queries through SQLite's C API** (`PLAN-cython-colacion.md`, phase 5):
#: `accelerators.expand_fast.Fts`, a read-only connection to the same file with the same
#: statements. `False`, or without the `.so`, Python's `sqlite3`.
SEARCH_IN_C = True
_READER = None
_READER_PID = None
_INHERITED = []


def _reader():
    global _READER, _READER_PID
    if not SEARCH_IN_C:
        return None
    if _READER is None or _READER_PID != os.getpid():
        # a connection is not carried across `fork` (SQLite's rule): each process opens its own
        _READER_PID = os.getpid()
        if _READER:
            _INHERITED.append(_READER)      # the parent's: left open, never closed here
        try:
            from foureditions.accelerators import expand_fast
            _READER = expand_fast.Fts(PATH)
        except (ImportError, RuntimeError):
            _READER = False
    return _READER or None


def search(edicion: str, phrase: str, limite: int = 8) -> list:
    """[(rowid, citation, normalised text)] where that phrase appears, in that edition.

    The `rowid` travels with the hit **on purpose**: it is the only cheap key
    an FTS5 table has. `cita` and `edicion` are declared UNINDEXED —the
    opposite would make the index much bigger without serving to search text—, so
    locating a chunk again by its citation sweeps the 113,087 rows. Measured: it was
    99 % of the cost of opening a peyyāla, 30 seconds per sixty marks.

    The phrase goes in quotes: in FTS5 that is a sequence search, not a search of
    loose words — which is what is needed, because a peyyāla's key
    only identifies the passage if its words go together and in order.
    """
    if not exists():
        return []
    phrase = ' '.join(phrase.split())
    if not phrase:
        return []
    escaped = '"' + phrase.replace('"', '') + '"'
    reader = _reader()
    if reader is not None:
        return reader.search(edicion, escaped, limite)
    try:
        cur = connect().execute(
            'SELECT rowid, cita, texto FROM trozos WHERE edicion=? AND '
            'trozos MATCH ? LIMIT ?', (edicion, escaped, limite))
    except sqlite3.OperationalError:
        return []
    return cur.fetchall()


@functools.lru_cache(maxsize=16384)
def places(edicion: str, phrase: str, limite: int = 8) -> tuple:
    """`((rowid, citation), …)`: `search` without the text, for whoever only asks where. The same
    rows in the same order, and each phrase asked for once: a formula's key repeats at every one
    of its marks, and the search was a third of the longest units (Dhs I.3)."""
    reader = _reader()
    if reader is None:
        return tuple((row, citation) for row, citation, _text in search(edicion, phrase, limite))
    phrase = ' '.join(phrase.split())
    if not phrase or not exists():
        return ()
    return tuple(reader.places(edicion, '"' + phrase.replace('"', '') + '"', limite))


@functools.lru_cache(maxsize=4096)
def neighbors(edicion: str, row: int, cuantos: int = 4) -> str:
    """The text of that chunk and the following ones, looked up by `rowid`.

    A peyyāla often spans more than one page, so keeping only the chunk
    where the key falls would return the passage cut and the tail would not be found.

    By `rowid` and not by citation: it is the table's natural index and the range
    resolves it instantly, while the citation forces sweeping it whole. And with
    memory, because formulas repeat and the same chunk is asked for again and again
    inside the same unit.
    """
    reader = _reader()
    if reader is not None:
        return ' '.join(reader.neighbors(edicion, row, row + cuantos - 1))
    cur = connect().execute(
        'SELECT texto FROM trozos WHERE rowid BETWEEN ? AND ? AND edicion=? '
        'ORDER BY rowid', (row, row + cuantos - 1, edicion))
    return ' '.join(t for (t,) in cur.fetchall())


# ---------------------------------------------------------------- manifest
def fingerprint() -> dict:
    """A cheap seal of each corpus, to notice whether it moved underneath.

    Only `stat`: how many files and how many bytes. It is not a cryptographic
    fingerprint and does not claim to be — what it has to detect is that
    someone recopies a corpus, which is how things change here, and that moves
    size or number of files. Reading them whole would cost more than rebuilding
    the index, and then nobody would run it.
    """
    def seal(directory, patron):
        import glob
        fs = sorted(glob.glob(os.path.join(directory, patron)))
        return {'ficheros': len(fs),
                'bytes': sum(os.path.getsize(f) for f in fs)}

    from foureditions.sources import bjt as bjt
    from foureditions.sources import pts as pts
    from foureditions.sources import se as se
    from foureditions.sources import vri as vri
    out = {}
    try:
        out['vri'] = seal(vri.CORPUS, '*.xml')
    except Exception:
        pass
    try:
        out['se'] = seal(se.CORPUS, '*.txt')
    except Exception:
        pass
    try:
        out['bjt'] = seal(bjt.CORPUS, '*.json')
        # the BJT corrections layer changes the text that is indexed (2026-10-18)
        if os.path.exists(bjt.LAYER):
            out['bjt']['capa'] = os.path.getsize(bjt.LAYER)
    except Exception:
        pass
    try:
        # the PTS says itself what it is sealed with: it depends on where it is read from
        out['pts'] = pts.fingerprint(exclude=PTS_EXCLUDED)
    except Exception:
        pass
    return out


def _chunks_by_edition() -> dict:
    if not exists():
        return {}
    cur = connect().execute('SELECT edicion, count(*) FROM trozos GROUP BY edicion')
    return dict(cur.fetchall())


def manifest() -> dict:
    """What our index declares, to leave it versioned.

    The index weighs hundreds of megabytes and is derived, so it is not versioned — but
    then **nothing says which corpus it came from**. If tomorrow the text of
    an edition is recopied, the FTS5 keeps serving the old one and expansion would open peyyāla
    with outdated material, silently. It is exactly the problem already
    solved for the PTS amendments, and with the same piece: a versioned
    manifest whose git diff is the history of what was indexed and when.

    It is regenerated with `python3 indice.py --manifiesto`.
    """
    return {'trozos': _chunks_by_edition(),
            'huella': fingerprint(),
            'nota': ('De qué corpus salió el índice FTS5 que usa `expansion`. '
                     'Se regenera con `python3 indice.py --manifiesto`; el '
                     'índice mismo, con `--construir`.')}


def declared() -> dict:
    """What the versioned manifest says, or {} if it is not there."""
    try:
        with open(MANIFEST_PATH) as fh:
            return json.load(fh)
    except Exception:
        return {}


def news() -> dict:
    """How today differs from what was declared. {} if everything matches.

    Two different questions and both matter: whether the INDEX is no longer the one
    declared (someone rebuilt it without updating the manifest) and whether some
    CORPUS moved underneath (and then the index is old even if it matches
    its manifest). Neither is a failure of the code: they mean
    there is work to decide whether to adopt.
    """
    witness_claim = declared()
    if not witness_claim:
        return {'sin manifiesto': True}
    excluded = {}
    current_chunks, current_fingerprint = _chunks_by_edition(), fingerprint()
    if exists() and current_chunks != witness_claim.get('trozos'):
        excluded['el índice no es el declarado'] = {
            'declarado': witness_claim.get('trozos'), 'ahora': current_chunks}
    movidos = {e: {'declarado': witness_claim.get('huella', {}).get(e), 'ahora': v}
               for e, v in current_fingerprint.items()
               if witness_claim.get('huella', {}).get(e) != v}
    if movidos:
        excluded['corpus movido bajo el índice'] = movidos
    return excluded


def _run_as_main():
    import sys
    import time

    if '--manifiesto' in sys.argv:
        m = manifest()
        with open(MANIFEST_PATH, 'w') as fh:
            json.dump(m, fh, ensure_ascii=False, indent=1)
            fh.write('\n')
        print(f'{MANIFEST_PATH}: {sum(m["trozos"].values())} trozos')
    elif '--novedades' in sys.argv:
        n = news()
        if not n:
            print('el índice coincide con lo declarado y ningún corpus se movió')
        else:
            print(json.dumps(n, ensure_ascii=False, indent=1))
            print('\nreconstruir y redeclarar:\n'
                  '   python3 indice.py --construir && python3 indice.py --manifiesto')
    elif '--construir' in sys.argv:
        t0 = time.time()
        print(f'construyendo {PATH}')
        c = construye()
        tam = os.path.getsize(PATH) / 1e6
        print(f'\n{sum(c.values())} trozos, {tam:.0f} MB, {time.time()-t0:.0f} s')
    else:
        q = sys.argv[1] if len(sys.argv) > 1 else 'kāmānaṃ ādīnavo'
        for e in EDITIONS:
            r = search(e, q, 4)
            print(f'{e}: {len(r)} → {[c for _, c, _ in r]}')


if __name__ == '__main__':
    _run_as_main()
