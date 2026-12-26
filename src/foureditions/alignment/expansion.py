#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""expansion — opening a peyyāla by searching for the passage written elsewhere in the canon.

Jorge's idea (2026-08-11). A peyyāla is not an anonymous gap: **it carries its own
key**. The edition writes the opening sentence, puts the mark, and resumes with
the tail; the whole passage is written elsewhere in the canon, almost always in
the same edition. Searching for it by its opening returns it complete.

That moves the problem. Locating the abbreviated stretch was an
alignment problem —and a hard one: when the formula repeats inside the stretch
itself, two rejoins fit equally well—. Expanding it turns it into a
search by content, which does not depend on where the cursor falls.

**What is expanded stays FENCED and is only for comparing.** That text is not
printed at that point of that page: it is taken from elsewhere. It serves so that
the four editions are compared on the same thing —which is what it is about— and not
to attribute to the edition a reading at a place where it does not print it.
`Expansion.zones` says exactly which words are expansion, and whoever uses this
has to respect it.

Two things the canon forces to resolve, measured on the case of MN 14:

1. **The vocative moves.** The opening sentence of MN 14 is `ko ca mahānāma
   kāmānaṃ ādīnavo` and in the whole PTS it appears **only once**: exactly where it is
   abbreviated, because the interlocutor changes from sutta to sutta (`bhikkhave` in
   MN 13). It is searched by the **suffix** of the opening —the part glued to the mark,
   which is the invariable one— shortening it until it appears elsewhere.

2. **What is expanded comes abbreviated in turn.** The passage of M I 87 writes
   `pādam-pi ch.` for `chindanti`, and carries its own marks. That is why the
   expansion is repeated on what it brings, until no marks are left or the
   depth runs out.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.expansion')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import re
from dataclasses import dataclass, field

from foureditions.alignment import pali_norm as pn
from foureditions.alignment import peyyala as peyyala

# Calibration state of these five, said and not hidden (audit phase D,
# 2026-08-11): MINIMO_CLAVE is the only one with an internal justification —a single
# word does not identify a passage; two is the logical minimum—. The other four
# were born of the MN 14 case and are NOT calibrated against the corpus. The known
# risk of each: a short PALABRAS_CLAVE loses specificity and a long one
# drags in the vocative; PAGINAS=4 is ~530 PTS words, and a passage longer
# than that does not fit whole (the largest real stretch measured is 1,184 in
# base words); TOPE=900 rejects legitimate longer passages between key and
# tail; PROFUNDIDAD=2 leaves unopened abbreviation nested three levels deep.
# Calibrating them asks to measure how much is gained raising them against how much false passage
# they let in. It is not done, and this is the record of that debt.
KEY_WORDS = 5          # how many words of the opening are tried as key
MINIMUM_KEY = 2            # below two, the key stops identifying anything
PAGES = 4                 # how many pages are brought after the find
LIMIT = 900                  # words: a peyyāla longer than this is not expanded
DEPTH = 2             # times what is already expanded is expanded again


@dataclass(frozen=True)
class Zone:
    """A stretch of text that is NOT printed there: it comes from elsewhere."""
    desde: int              # in words of the expanded text
    hasta: int
    source: str             # where it was brought from, in that edition's citation

    def __str__(self) -> str:
        return f'{self.desde}-{self.hasta} ← {self.source}'


@dataclass
class Expansion:
    """The text with its peyyāla opened, and which part is borrowed."""
    texto: str
    zones: list = field(default_factory=list)
    unopened: int = 0          # marks not expanded, including the nested ones
    own_unopened: int = 0  # only those of the text that was asked to be expanded

    def is_borrowed(self, i: int) -> bool:
        """Does word `i` of the expanded text come from elsewhere?"""
        return any(z.desde <= i <= z.hasta for z in self.zones)

    @property
    def words(self) -> list:
        return self.texto.split()

    def __str__(self) -> str:
        return (f'{len(self.words)} palabras, {len(self.zones)} zonas '
                f'prestadas, {self.unopened} marcas sin abrir')


# ------------------------------------------------------------------ search
def _by_index(edicion: str):
    """Searching in our own FTS5: fast and **already in the question's notation**.

    It is what makes measuring this viable. Searching against the corpora as they are cost
    half an hour per sample —only the PTS had an index; the other three were walked
    file by file— and it also failed: the key comes from the normalised text and
    the corpora are each in their own notation. The index keeps the already
    normalised text, so both things are fixed at once.
    """
    from foureditions.alignment import index
    return (lambda q, n: index.search(edicion, q, n),
            lambda h: index.neighbors(edicion, h[0], PAGES),
            lambda h: h[1])


def _searcher(edicion: str):
    """Each edition's `search` and how the text of a find is asked for."""
    if edicion == 'pts':
        from foureditions.sources import pts as pts
        return (lambda q, n: pts.search(q, limit=n),
                lambda h: ' '.join(p.text for p in
                                   (pts.page(h.book_no, h.page_no + k)
                                    for k in range(PAGES)) if p),
                lambda h: f'{h.abbr} {h.page_no}')
    if edicion == 'se':
        from foureditions.sources import se as se
        return (lambda q, n: se.search(q, limit=n),
                lambda h: se.text(h.volume, h.page_no, h.page_no + PAGES),
                lambda h: f'Se {h.volume}:{h.page_no}')
    if edicion == 'bjt':
        from foureditions.sources import bjt as bjt
        # its find is called `book`, not `name`, and it paginates two by two
        return (lambda q, n: bjt.search(q, limit=n),
                lambda h: bjt.text(h.book, h.page_no, h.page_no + 2 * PAGES),
                lambda h: f'{h.book}:{h.page_no}')
    from foureditions.sources import vri as vri
    return (lambda q, n: vri.search(q, limit=n),
            lambda h: h.text,
            lambda h: f'{h.file}:{h.number}')


#: **The passage search in C** (`PLAN-cython-colacion.md`, phase 5): `_words` and `_index` go
#: through `accelerators.expand_fast` when it is compiled. `False`, or without the `.so`, the
#: Python below (`*_py`).
SEARCH_IN_C = True
try:
    from foureditions.accelerators import expand_fast as _expand_fast
except ImportError:
    _expand_fast = None


def _words(t: str) -> list:
    if SEARCH_IN_C and _expand_fast is not None:
        return _expand_fast.words((t or '').lower())
    return _words_py(t)


def _words_py(t: str) -> list:
    return re.findall(r'[^\W\d_]+', (t or '').lower())


#: **The expansion's data in C** (Jorge, 2026-12-26: «llevar las estructuras de datos implicadas en
#: todo el proceso de colación de Python a C-Cython»): the pages searched as codes (`Library`), the
#: text being written in one buffer (`Written`), the zones and the result as C records, and the
#: places in the base as an array. `False`, or without the `.so`, the Python below.
DATA_IN_C = True
_LIBRARY = None


def _in_c() -> bool:
    return DATA_IN_C and SEARCH_IN_C and _expand_fast is not None


def _library():
    global _LIBRARY
    if _LIBRARY is None:
        _LIBRARY = _expand_fast.Library()
    return _LIBRARY


# The key is taken from the NORMALISED text —the VRI's notation— but searched
# against the RAW corpus, which is in each edition's. It has to be translated
# back or it finds nothing: the Thai writes the niggahīta `ṁ`, so
# `se.search('sāvatthiyaṃ')` returns **zero** for any word that
# carries it, that is almost all. It is the only letter `pali_norm` unifies, and that is why
# the only one that can be undone exactly.
_TO_ITS_NOTATION = {'se': str.maketrans({'ṃ': 'ṁ'})}


def in_its_notation(clave: str, edicion: str) -> str:
    table = _TO_ITS_NOTATION.get(edicion)
    return clave.translate(table) if table else clave


def keys(before: str) -> list:
    """The keys to try, from the most specific to the most general.

    SUFFIXES of the opening are tried, not prefixes: the part glued to the mark is
    the one identifying the passage, and the one further back is the one carrying the vocative
    that changes from sutta to sutta. With the whole `ko ca mahānāma kāmānaṃ ādīnavo` there
    is only one occurrence in the whole PTS —the abbreviated one—; with `kāmānaṃ
    ādīnavo` six come out, and among them the written passage.
    """
    ws = _words(before)[-KEY_WORDS:]
    return [' '.join(ws[-k:]) for k in range(len(ws), MINIMUM_KEY - 1, -1)]


def search_passage(edicion: str, before: str, after: str,
                 avoid=()) -> tuple:
    """(text of the passage, citation) written whole elsewhere, or (None, '').

    The passage goes from the key to the tail: it starts where the edition writes the
    opening sentence and ends where the ant itself rejoins. If the tail does not
    appear, nothing is returned — not expanding is preferred to expanding
    as far as it may go.
    """
    from foureditions.alignment import index
    ya_normalizado = index.exists()
    buscar, bring, cite = (_by_index(edicion) if ya_normalizado
                            else _searcher(edicion))
    # The tail drags in the vocative just like the opening: the ant resumes with
    # `ayaṃ mahānāma kāmānaṃ ādīnavo` and the written passage says `ayam pi
    # bhikkhave kāmānaṃ ādīnavo`. Searching it literally never finds it, so
    # shifted windows are tried and the first that appears is used,
    # discounting how far it was shifted.
    tail_words = _words(after)[:8]
    colas = [(d, tail_words[d:d + 3]) for d in range(0, 5)
             if len(tail_words[d:d + 3]) == 3]
    if not colas:
        return None, ''
    if ya_normalizado and _in_c():
        return _search_in_c(edicion, keys(before), colas, avoid)
    for key in keys(before):
        try:
            hits = buscar(key if ya_normalizado
                          else in_its_notation(key, edicion), 8)
        except Exception:
            return None, ''
        for h in hits:
            citation = cite(h)
            if citation in avoid:
                continue        # its own stretch: expanding with itself does not
                                # open anything, and gives empty zones
            try:
                bruto = bring(h)
            except Exception:
                continue
            ws = _words(bruto if ya_normalizado
                           else pn.normalize(bruto, edicion))
            k = _index(ws, _words(key))
            if k < 0:
                continue
            startup = k + len(_words(key))
            end = -1
            for shifted, tail in colas:
                j = _index(ws, tail, desde=startup)
                if 0 <= j and j - k <= LIMIT:
                    end = max(startup, j - shifted)
                    break
            if end < 0:
                continue
            body = ws[startup:end]
            # The passage found may be abbreviated at the same point: the
            # index keeps target notation, where the mark is `…pe…`, and on
            # splitting into words the token `pe` remains. Returning it would be «opening»
            # a peyyāla with another peyyāla —it happened to half the hits
            # of the Thai, whose median expansion was ONE word: that one—.
            # The body that is ONLY a mark is rejected, not the one containing it: a
            # written passage may abbreviate further on, and the recursion is there for
            # that. Rejecting them all brought down the MN 14 case, whose
            # passage of M I 85 carries marks inside.
            if body and any(w not in _MARK for w in body):
                return ' '.join(body), citation
    return None, ''


def _search_in_c(edicion: str, wanted: list, colas: list, avoid) -> tuple:
    """`search_passage` over the index, with its pages as codes."""
    from foureditions.alignment import index
    library = _library()
    for key in wanted:
        try:
            hits = index.places(edicion, key, 8)
        except Exception:
            return None, ''
        words = _words(key)
        for row, citation in hits:
            if citation in avoid:
                continue
            try:
                # not through the memory of `neighbors`: the page is kept here, as codes
                page = library.passage((edicion, row), lambda: index.neighbors.__wrapped__(
                    edicion, row, PAGES))
            except Exception:
                continue
            body = library.between(page, words, colas, LIMIT)
            if body and any(w not in _MARK for w in body):
                return ' '.join(body), citation
    return None, ''


# Neither `pe` nor `la` are Pāli words: in the split text they can only be the
# residue of an abbreviation mark.
_MARK = frozenset({'pe', 'la'})


def _index(where: list, que: list, desde: int = 0) -> int:
    if SEARCH_IN_C and _expand_fast is not None:
        return _expand_fast.index_of(where, que, desde)
    return _index_py(where, que, desde)


def _index_py(where: list, que: list, desde: int = 0) -> int:
    n = len(que)
    for i in range(desde, len(where) - n + 1):
        if where[i:i + n] == que:
            return i
    return -1


# ------------------------------------------------------------------ expand
def _marks(text: str, edicion: str, ya_normalizado: bool):
    """The text's marks, searching for them where they really are.

    `peyyala.marks` knows the RAW notation of each edition; on an already
    normalised text the target one has to be searched, because `pali_norm` translated them all to
    `…pe…`. Confusing them is not only miscounting: in DN 2 the raw patterns saw
    29 marks in the PTS's normalised text where there are 19, and the ten extra
    were sentence punctuation one tried to open as if it abbreviated something.
    `colmena` already started from the target notation; this aligns it with it.
    """
    if not ya_normalizado:
        return [(m.start, m.fin) for m in peyyala.marks(text, edicion)]
    from foureditions.alignment import collate as collate
    return [m.span() for m in collate._PEYYALA.finditer(text or '')]


def expand(text: str, edicion: str, avoid=(),
            depth: int = DEPTH, ya_normalizado: bool = True) -> Expansion:
    """Opens the peyyāla of a text and says which part was borrowed.

    `evitar` are the citations of the stretch itself: without them the search finds the
    abbreviated site —which is where the key is, by definition— and returns an
    empty zone instead of opening anything.
    """
    if _in_c():
        return _expand_in_c(text, edicion, avoid, depth, ya_normalizado)
    ms = _marks(text, edicion, ya_normalizado)
    if not ms or depth <= 0:
        return Expansion(text, [], len(ms), len(ms))
    # `unopened` also counts the marks of the BROUGHT material, which are not of
    # this edition here; `propias` counts only those of this text. Declaring the
    # first as if it were the second gave in MN 14 «42 unopened peyyāla» for
    # an edition that only has 13: a figure without its denominator.
    parts, zones, sin_abrir, propias, desde = [], [], 0, 0, 0
    for start, end in ms:
        parts.append(text[desde:start])
        body, source = search_passage(edicion, text[max(0, start - 300):start],
                                      text[end:end + 120], avoid=avoid)
        inside = (expand(body, edicion, tuple(avoid) + (source,),
                          depth - 1) if body else None)
        if inside and inside.words:
            sin_abrir += inside.unopened
            start = len(''.join(parts).split())
            parts.append(' ' + inside.texto + ' ')
            zones.append(Zone(start, start + len(inside.words) - 1, source))
            zones.extend(Zone(start + z.desde, start + z.hasta, z.source)
                         for z in inside.zones)
        else:
            sin_abrir += 1      # without a body there is no zone: an empty one says nothing
            propias += 1
        desde = end
    parts.append(text[desde:])
    return Expansion(re.sub(r'\s+', ' ', ''.join(parts)).strip(), zones,
                     sin_abrir, propias)


def _expand_in_c(text: str, edicion: str, avoid, depth: int, ya_normalizado: bool):
    """`expand` with its data in C: the same marks, searches and zones."""
    record, zone = _expand_fast.Expansion, _expand_fast.Zone
    ms = _marks(text, edicion, ya_normalizado)
    if not ms or depth <= 0:
        return record(text, [], len(ms), len(ms))
    written = _expand_fast.Written(2 * len(text))
    zones, sin_abrir, propias, desde = [], 0, 0, 0
    for start, end in ms:
        written.add(text, desde, start)
        body, source = search_passage(edicion, text[max(0, start - 300):start],
                                      text[end:end + 120], avoid=avoid)
        inside = (_expand_in_c(body, edicion, tuple(avoid) + (source,), depth - 1, True)
                  if body else None)
        first = written.words
        if inside and inside.texto.strip():
            written.cut()
            written.add(inside.texto)
            written.cut()
        if written.words > first:
            sin_abrir += inside.unopened
            zones.append(zone(first, written.words - 1, source))
            for z in inside.zones:
                zones.append(zone(first + z.desde, first + z.hasta, z.source))
        else:
            sin_abrir += 1
            propias += 1
        desde = end
    written.add(text, desde)
    return record(written.text(), zones, sin_abrir, propias)


def _run_as_main():
    import sys

    from foureditions.alignment import collate as collate

    units = collate._units()
    which = sys.argv[1] if len(sys.argv) > 1 else 'MN 14'
    i = next(k for k, x in enumerate(units) if x['id'] == which)
    sheets = {}
    txt = collate.texts(units, i, sheets=sheets)
    for e in ('se', 'pts', 'bjt'):
        if e not in txt:
            continue
        propias = tuple(r for r, _ in sheets.get(e, []))
        x = expand(txt[e], e, propias)
        print(f'{e}: {len(txt[e].split())} → {x}')
        for z in x.zones[:6]:
            print(f'      {z}')


if __name__ == '__main__':
    _run_as_main()


# ------------------------------------------------- the stretch, by content
def spans_in_base(base: list, text: str, edicion: str, avoid=(),
                   report: dict = None) -> list:
    """The base stretches this witness abbreviates, in base words.

    It comes from the CONTENT and not from a rejoin search, which is the difference
    from `colmena`. On expanding, the witness does carry the text it skipped; with
    it in front, aligning it against the base is easy —there is material to pair on
    both sides— and the abbreviated stretch is, simply, where the borrowed
    words fall in the base. Where the swarm had to guess between two equally
    plausible rejoins, here there is nothing to guess.

    What is expanded **does not enter the apparatus**: it is used to site the stretch and
    stays there. What the apparatus will say of that stretch is that the edition abbreviates, not
    that it reads what was brought from another page.
    """
    from foureditions.alignment.anchors import align_places
    from foureditions.alignment.collate import _for_collation, align
    x = expand(text, edicion, avoid)
    if report is not None and x.own_unopened:
        # What could not be opened is declared. Keeping silent would be the usual thing: a
        # silence that looks like a success, because the apparatus will say `om.` without
        # anything warning that there it is known the edition abbreviates.
        report['sin abrir'] = (report.get('sin abrir', 0)
                                + x.own_unopened)
    if not x.zones:
        return []
    words = _for_collation(x.texto).split()
    if not words or not base:
        return []
    found = align_places(words, base) if _in_c() else None
    if found is not None:
        return _expand_fast.stretches(x.zones, found)
    mapa = align(words, base)       # from witness word to base word
    out = []
    for z in x.zones:
        fall = [mapa[i] for i in range(z.desde, min(z.hasta + 1, len(mapa)))
                if mapa[i] is not None]
        if len(fall) >= 3:              # with fewer than three a stretch is not asserted
            out.append((min(fall), max(fall)))
    return sorted(set(out))
