# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The windows of the Paṭṭhāna, already worked out (docs/PLAN-patthana.md, phase 1).

`data/units/patthana-ventanas.json` says where each **section** of the Paṭṭhāna —a tika or duka,
one chapter (vāra) of it and one mode— begins and ends in the six editions. This module only reads
that file and cuts the texts by it: it searches nothing, estimates nothing and corrects no page.
The file is made by `patthana_windows_build`, which is not part of the collation.

If a source file is not the one the windows were made from, `load` raises `WindowsError`; if the
text cut does not have the words the file records, `text_of` does. Neither works it out again.

A place is written with the edition's own references and, when it is not at the edge of the piece,
the word (from 0) after a `+`:

    vri   abh03m9:1378:0        file, paragraph (its order in the file, from 0) and block
    se    42-Patthana-3.txt:120 file and line
    ke    94-patthana1.txt:812  file and line
    bjt   ap-pat-2:742:3        book, page and entry
    ms    patthana2.1:14.1      segment
    pts   Dukap:64:5            volume, page and line (from 0)
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.patthana_windows')

import functools
import glob
import hashlib
import json
import os
import re

from foureditions.alignment import pali_norm as pn
from foureditions.config.runtime import project_path, workspace_root

PATH = os.path.join(workspace_root(), 'data', 'units', 'patthana-ventanas.json')
EDITIONS = ('vri', 'se', 'ke', 'bjt', 'ms', 'pts')
VRI_FILES = ('abh03m7', 'abh03m8', 'abh03m9', 'abh03m10', 'abh03m11')
SE_VOLUMES = range(40, 46)
KE_FILES = ('94-patthana1.txt', '95-patthana2.txt', '96-patthana3.txt')
BJT_BOOKS = ('ap-pat', 'ap-pat-1-12', 'ap-pat-2', 'ap-pat-2-47', 'ap-pat-2-83', 'ap-pat-3', 'ap-pat-4')
PTS_VOLUMES = ('Tikap I', 'Tikap II', 'Tikap III', 'Dukap')
#: what a section that an edition does not carry is declared to be
NOT_PRINTED, ABBREVIATED, OUT_OF_COPY = 'no impresa', 'abreviada', 'fuera de la copia'
CONTROL = 6                              # words kept at each end of a section


class WindowsError(Exception):
    """The windows do not belong to the texts on disk."""


# ─────────────────────────────────────────────── the texts, in pieces with their place
def _vri():
    from foureditions.sources import vri
    for f in VRI_FILES:
        for k, p in enumerate(vri.paragraphs(f)):
            volume, _, page = (p.pages or {}).get('M', '1.1').partition('.')
            for j, (rend, b) in enumerate(p.layout):
                yield f'{f}:{k}:{j}', f'{volume}.{int(page)}', rend, pn.normalize(b, 'vri')


def _se():
    from foureditions.sources import se
    for v in SE_VOLUMES:
        name, page = se.volume(v).filename, None
        for i, raw in enumerate(se._raw(name), 1):
            s = raw.strip()
            m = se._PAGE_RE.match(s)
            if m:
                page = int(m[1])
            elif s and page is not None and not s.startswith('footnote:') \
                    and not se._SEPARATOR_REGEX.match(s):
                yield f'{name}:{i}', f'{v}:{page}', '', pn.normalize(s, 'se')


def _ke():
    from foureditions.sources import ke
    for name in KE_FILES:
        raw, pages = ke._raw(name), ke._line_pages(name)
        running, headers = ke._headers().get(name, set()), ke._page_headers(name)
        out = []
        for k, line in enumerate(raw):
            s = line.strip()
            if not s or line.startswith(('footnote:', 'page number:')) or ke._SEPARATOR_RE.match(s) \
                    or s in running or k in headers or not pages[k]:
                continue
            if out and ke._BROKEN_RE.search(out[-1][1]):
                out[-1][1] = out[-1][1][:-1] + s
            else:
                out.append([k, s])
        for k, s in out:
            yield f'{name}:{k + 1}', f'{name[:2]}:{int(pages[k])}', '', pn.normalize(s, 'ke')


def _bjt():
    from foureditions.sources import bjt
    for name in BJT_BOOKS:
        for n, p in sorted(bjt._pages(name).items()):
            for j, e in enumerate(p.entries):
                yield f'{name}:{n}:{j}', str(n), 'title' if e.is_title else '', \
                    pn.normalize(bjt.clean(e.text), 'bjt', libro=name)


def _ms():
    from foureditions.sources import ms
    ids = sorted((k for k in ms.archivos() if k.startswith('patthana')),
                 key=lambda s: [int(x) for x in re.findall(r'\d+', s)])
    for sc in ids:
        path, html = ms.archivos()[sc]
        layout = {}
        if html:
            with open(html, encoding='utf-8') as fh:
                layout = json.load(fh)
        for k, t in ms.segments(sc, con_rotulos=True):
            yield k, sc, 'title' if re.search(r'<h\d', layout.get(k, '')) else '', pn.normalize(t, 'ms')


def _pts():
    from foureditions.sources import gretil
    for v in PTS_VOLUMES:
        for n, p in sorted(gretil.paginas(v).items()):
            for i, line in enumerate(p.texto.split('\n')):
                yield f'{v}:{n}:{i}', f'{v} {n}', '', pn.normalize(line, 'pts')


_READERS = {'vri': _vri, 'se': _se, 'ke': _ke, 'bjt': _bjt, 'ms': _ms, 'pts': _pts}


class Stream:
    """An edition's whole Paṭṭhāna: pieces `(place, page, kind, first word)` and its words."""

    def __init__(self, edition: str):
        self.edition, self.pieces, self.words, self.at = edition, [], [], {}
        for place, page, kind, text in _READERS[edition]():
            ws = text.split()
            if ws:
                self.at[place] = len(self.pieces)
                self.pieces.append((place, page, kind, len(self.words)))
                self.words.extend(ws)
        self._first = [p[3] for p in self.pieces]
        self.starts = frozenset(self._first)

    def piece(self, word: int) -> int:
        """The piece that carries word `word`."""
        import bisect
        return bisect.bisect_right(self._first, word) - 1

    def end(self, piece: int) -> int:
        return self._first[piece + 1] if piece + 1 < len(self._first) else len(self.words)

    def place(self, word: int, last: bool = False) -> str:
        """The place of a word; `last`: as the end of a section (no `+` on a piece's last word)."""
        k = self.piece(word)
        edge = self.end(k) - 1 if last else self._first[k]
        return self.pieces[k][0] + ('' if word == edge else f'+{word - self._first[k]}')

    def word(self, place: str, last: bool = False) -> int:
        """The word a place names: the inverse of `place`."""
        name, plus, n = place.partition('+')
        if name not in self.at:
            raise WindowsError(f'{self.edition}: no existe el lugar {place!r}')
        k = self.at[name]
        return self._first[k] + int(n) if plus else (self.end(k) - 1 if last else self._first[k])

    def sha(self) -> str:
        """Of the text as it is read: it also changes if a reader or a layer of corrections does."""
        return hashlib.sha256('\n'.join(f'{p[0]} {p[3]}' for p in self.pieces).encode()
                              + ' '.join(self.words).encode()).hexdigest()


@functools.lru_cache(maxsize=None)
def stream(edition: str) -> Stream:
    return Stream(edition)


# ─────────────────────────────────────────────── the sources and their sums
def source_files(edition: str) -> list:
    """The files an edition's Paṭṭhāna is read from, its layers of corrections included."""
    from foureditions.sources import gretil, ke, ms, se, vri
    if edition == 'vri':
        return [project_path('vri-xml', vri.file(f).filename) for f in VRI_FILES]
    if edition == 'se':
        return [se.volume(v).path for v in SE_VOLUMES]
    if edition == 'ke':
        return [os.path.join(ke.CORPUS, f) for f in KE_FILES] + [project_path('khmer', 'ke-headers.json')]
    if edition == 'bjt':
        return [project_path('bjt-roman', b + '.json') for b in BJT_BOOKS] \
            + [p for p in sorted(glob.glob(project_path('revision-bjt', '*capa.json')))
               if 'ap-pat' in open(p, encoding='utf-8').read()]
    if edition == 'ms':
        return sorted(p for sc, pair in ms.archivos().items() if sc.startswith('patthana')
                      for p in pair if p)
    return [p for v in PTS_VOLUMES for p in gretil.rutas(v)]


def files_sha(edition: str) -> dict:
    """`{file: SHA-256}`; the Mahāsaṅgīti's 1,456 files, as one sum per folder."""
    root, sums = workspace_root(), {}
    for path in source_files(edition):
        with open(path, 'rb') as fh:
            sums[os.path.relpath(path, root)] = hashlib.sha256(fh.read()).hexdigest()
    if edition != 'ms':
        return sums
    folders = {}
    for name in sorted(sums):
        kind = 'data/raw/ms-pli/' + os.path.relpath(name, 'data/raw/ms-pli').split(os.sep)[0]
        folders.setdefault(kind, hashlib.sha256()).update(f'{os.path.basename(name)} {sums[name]}\n'.encode())
    return {k: h.hexdigest() for k, h in folders.items()}


def changed_sources(windows: dict, editions=EDITIONS) -> list:
    """The source files that are not those the windows were made from."""
    out = []
    for e in editions:
        now, then = files_sha(e), windows['ediciones'][e]['archivos']
        out += sorted(f for f in {*now, *then} if now.get(f) != then.get(f))
    return out


# ─────────────────────────────────────────────── what the collation asks
@functools.lru_cache(maxsize=None)
def load(path: str = PATH) -> dict:
    """The windows, once every source has been checked against its sum."""
    with open(path, encoding='utf-8') as fh:
        windows = json.load(fh)
    changed = changed_sources(windows)
    if changed:
        raise WindowsError('las ventanas del Paṭṭhāna no corresponden a estas fuentes: '
                           + ', '.join(changed[:5]) + (f' y {len(changed) - 5} más' if len(changed) > 5 else '')
                           + '. Hay que rehacerlas (patthana_windows_build) y revisarlas.')
    return windows


def sections(unit: str, windows: dict = None) -> list:
    """The sections of a unit, in the order of the base."""
    return [s for s in (windows or load())['secciones'] if s['unidad'] == unit]


def span(section: dict, edition: str) -> tuple:
    """`(first word, last word + 1)` in the edition's stream, or None where it is declared absent."""
    w = section[edition]
    if 'ausente' in w:
        return None
    x = stream(edition)
    return x.word(w['inicio']), x.word(w['fin'], last=True) + 1


def text_of(section: dict, edition: str) -> str:
    """The section's text in an edition, checked against its control words; '' where absent."""
    ab = span(section, edition)
    if ab is None:
        return ''
    ws, w = stream(edition).words[slice(*ab)], section[edition]
    if len(ws) != w['palabras'] or ' '.join(ws[:CONTROL]) != w['primeras'] \
            or ' '.join(ws[-CONTROL:]) != w['últimas']:
        raise WindowsError(f"{section['id']}, {edition}: el texto no tiene las palabras de control")
    return ' '.join(ws)
