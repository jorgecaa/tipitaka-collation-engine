# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Cᵉ in XML, made on the fly from a page of the BJT: what the collation reads, with the extended peyyālas
marked (docs/PLAN-peyyalas-extendidos-ce.md, phase 2; Jorge, 2026-12-25). As `pts_xml` does for the PTS.

Nothing is stored and the source files are not touched: a page becomes XML when it is asked for, and
`read` gives back its words, the same and in the same order as `layout_kinds.bjt_sheet`.

    <page n="4" vol="vp-cv" edition="C">
    <entry n="1" type="paragraph"/>… vigarahi buddho bhagavā <peyyala-extended ref="vp-cv:4#79">Ananucchavikaṃ
    bhikkhave … akaraṇīyaṃ.</peyyala-extended> Kathaṃ hi nāma …
    </page>

    page               a page as the BJT numbers it. `n`, its number; `vol`, the file; `edition`, `C`
    entry              where an entry of the page begins (paragraph, stanza, heading…); empty. `n`, its
                       order in the page; `type`, the BJT's own
    pe                 an abbreviation mark
    peyyala-extended   a passage written whole where its formula can be abbreviated (`ce_peyyala`). `ref`, the
                       place of its first word, which names it in `data/support/ce-peyyala.json`. A passage
                       that goes on to another page is closed and opened again, with the same `ref` in each
                       part and `part`: `I`, the first; `M`, one between; `F`, the last

**The apparatus is not here**: the notes (`footnotes`) are not read and their calls (`{1}`) are taken out.
**The tags are no words**: they move no address (`file:page#n`).
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.ce_xml')

import functools
import os
import re
import xml.etree.ElementTree as ET
from typing import NamedTuple, Optional

EDITION = 'C'
TAG = 'peyyala-extended'
#: the collation reads the pages of Cᵉ from their XML; False takes the words from the sheet alone
FROM_XML = os.environ.get('FOUREDITIONS_CE_XML', '1') != '0'
FIRST, MIDDLE, LAST = 'I', 'M', 'F'
_MARK = re.compile(r'…pe…|…')


class Passage(NamedTuple):
    """The stretch of an extended peyyāla that is in a page: words `first` to `last`, from 1."""
    ref: str
    first: int
    last: int
    part: str = ''             # '' when the passage is whole in the page


class Read(NamedTuple):
    words: tuple
    passages: tuple
    number: int
    volume: str
    edition: str

    @property
    def text(self) -> str:
        return ' '.join(self.words)


def _word(word: str) -> str:
    from foureditions.sources.pts_xml import escape
    word = escape(word)
    return _MARK.sub(lambda m: f'<pe>{m.group(0)}</pe>', word) if '…' in word else word


def page_xml(file: str, number: int, entries, passages=()) -> str:
    """A page as a `<page>`. `entries`, [(type, words)] in order; `passages`, the `Passage`s of the page,
    none over another."""
    from foureditions.sources.pts_xml import escape
    opens = {p.first: p for p in passages}
    closes = {p.last for p in passages}
    out, n = [f'<page n="{number}" vol="{escape(file, True)}" edition="{EDITION}">'], 0
    for k, (kind, words) in enumerate(entries, 1):
        out.append(f'\n<entry n="{k}" type="{escape(kind, True)}"/>')
        for i, word in enumerate(words):
            n += 1
            if i:
                out.append(' ')
            p = opens.get(n)
            if p is not None:
                part = f' part="{p.part}"' if p.part else ''
                out.append(f'<{TAG} ref="{escape(p.ref, True)}"{part}>')
            out.append(_word(word))
            if n in closes:
                out.append(f'</{TAG}>')
    out.append('\n</page>')
    return ''.join(out)


def read(xml: str) -> Read:
    """The words of a `<page>` and its extended peyyālas."""
    root = ET.fromstring(xml)
    if root.tag != 'page':
        raise ValueError(f'no es una página: <{root.tag}>')
    text, passages = [], []

    def words() -> int:
        return len(''.join(text).split())

    def walk(el):
        text.append(el.text or '')
        for ch in el:
            if ch.tag == TAG:
                before = words()
                walk(ch)
                passages.append(Passage(ch.get('ref'), before + 1, words(), ch.get('part') or ''))
            else:
                walk(ch)
            text.append(ch.tail or '')
    walk(root)
    return Read(tuple(''.join(text).split()), tuple(passages), int(root.get('n')), root.get('vol') or '',
                root.get('edition') or '')


@functools.lru_cache(maxsize=256)
def _by_page(file: str) -> dict:
    """{page: its `Passage`s, in order}: the references of the file that still hold (`ce_peyyala.passages`)."""
    from foureditions.sources import bjt, ce_peyyala
    if file.startswith(ce_peyyala.OUT_OF_SCOPE):
        return {}
    out, numbers = {}, sorted(bjt._pages(file))
    for x in ce_peyyala.passages(file)[0]:
        (_, a, first), (_, b, last) = ce_peyyala.place(x['from']), ce_peyyala.place(x['to'])
        for page in (p for p in numbers if a <= p <= b):
            size = _size(file, page) if page < b else last
            part = '' if a == b else FIRST if page == a else LAST if page == b else MIDDLE
            if size:                                    # a page without words has nothing to mark
                out.setdefault(page, []).append(Passage(x['from'], first if page == a else 1, size, part))
    return out


def _size(file: str, number: int) -> int:
    from foureditions.sources import layout_kinds
    return len(layout_kinds.bjt_sheet(file, number, True)[0])


@functools.lru_cache(maxsize=4096)
def xml(file: str, number: int) -> Optional[str]:
    """The page `file:number` of Cᵉ, with its titles, as a `<page>`; None if absent."""
    from foureditions.sources import layout_kinds
    entries = layout_kinds.bjt_entries(file, number, True)
    if entries is None:
        return None
    return page_xml(file, number, [(e.type, words) for e, _, words in entries], _by_page(file).get(number, ()))


@functools.lru_cache(maxsize=4096)
def page(file: str, number: int) -> Optional[Read]:
    """What the collation takes from a page of Cᵉ: its words and its extended peyyālas."""
    got = xml(file, number)
    return None if got is None else read(got)
