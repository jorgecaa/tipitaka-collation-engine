# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The PTS in XML, made on the fly from the page already stripped (`pts_strip`): what the collation reads.

Nothing is stored: a page becomes XML when it is asked for, and `read` gives back its text letter for
letter. The logic is that of `tools/pts_gretil_ng/html2xml.py` of foureditions —the vocabulary of the VRI
(`TEI.2`, `text`, `body`, `div`), extended where the PTS carries what the VRI has no element for—, and so
are `lb` and `pe`. Its XML files are not read.

    <page n="172" vol="I" edition="P">
    <lb n="1"/>sambuddho. Odahatha bhikkhave sotaṃ …
    <lb n="31"/>pubbe evarūpaṃ <corruption type="crux">†vabbhācitam</corruption>-etan-ti. …
    </page>

    page         one printed page (Jorge, 2026-12-25). `n`, its number; `vol`, the volume, in the works that
                 have several; `edition`, the letter the VRI gives the PTS in its page marks (`P`; its `M` is
                 the Burmese). In foureditions it was `<p rend="page"><pb ed="P" n="1.0172"/>`
    lb           a printed line, with its number in the page
    pe           an abbreviation mark, as printed (`peyyala.marks`)
    editorial    what the editor says in English inside the text, «(repeat from p. 85…)»: kept, not collated.
                 With `type="reference"`, a bracket that sends to another place for text not printed here
                 (`[Text as in xxxiii. 2.1 (xvi), ante, 237]`, DN III 277): `read` gives a row of dots for it,
                 the PTS's own abbreviation mark, so that it is not taken for an omission (the rule Jorge set
                 for `As in No. 54`, 2026-10-26)
    folio        a leaf of the edition before, `[F. 14]`; empty, `n`
    corruption   a corrupt stretch; `type`, what was seen (`pts_corruption`); `code`, only for a character
                 XML cannot write, and then the element is empty

The blanks are the page's own (the indentation tells a verse or a title) and count. The braces of GRETIL's
corrections stay in the text, as in foureditions.

Not made, because they need the whole volume or only exist for the four nikāyas: headings, paragraphs,
verses, divisions, `abbr`, `omit` and the records of the corrections, which are already applied.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.pts_xml')

import re
import xml.etree.ElementTree as ET
from typing import NamedTuple

EDITION = 'P'
_FOLIO = re.compile(r'\[F\.([^\]]*)\]')
_VOLUME = re.compile(r'(.*?)[ ]([IVX]+)\Z')
_BRACKETS = re.compile(r'\[[^\]]{0,400}\]')
_REFERENCE = re.compile(r'\b(?:as (?:in|for|before)|same as|repetitions? of verses|are repeated)\b', re.I)
REFERENCE_MARK = ' . . . '
_ENTITY = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '\r': '&#13;'}


def escape(text: str, attribute: bool = False) -> str:
    """`text` as XML writes it. A character XML cannot write has no escape: `page_xml` marks it."""
    if not any(c in text for c in '&<>\r"\n\t'):
        return text
    out = ''.join(_ENTITY.get(c, c) for c in text)
    return out.replace('"', '&quot;').replace('\n', '&#10;').replace('\t', '&#9;') if attribute else out


def volume_of(abbr: str) -> tuple:
    """`('MN', 'I')` of `MN I`; `('Dhp', '')` where the work is one volume."""
    m = _VOLUME.match(abbr)
    return (m.group(1), m.group(2)) if m else (abbr, '')


def editorial_spans(text: str) -> list:
    """Where the editor speaks: `pts.split_editorial`'s parentheses, and square brackets with English in them
    (`[Verses 43-46 are a repetition of verses 3-6.]`, Vv 43), which that rule does not look at: two English
    words at least, since a bracket with one is also Pāli."""
    from foureditions.sources import pts
    out = [m.span() for m in pts._PARENTHESES.finditer(text) if pts._is_editorial(m.group(0))]
    for m in _BRACKETS.finditer(text):
        if len({w.lower() for w in pts._ENGLISH.findall(m.group(0))}) >= 2 \
                and not any(a < m.end() and m.start() < b for a, b in out):
            out.append(m.span())
    return sorted(out)


def page_xml(text: str, abbr: str, number: int, book=None) -> str:
    """One page, already stripped, as a `<page>`."""
    from foureditions.alignment import peyyala
    from foureditions.sources import pts_corruption
    _, vol = volume_of(abbr)
    head = f'<page n="{number}"' + (f' vol="{vol}"' if vol else '') + f' edition="{EDITION}">'
    text = text or ''
    said = editorial_spans(text)
    folios = [(m.start(), m.end(), m.group(1)) for m in _FOLIO.finditer(text)]
    skip = said + [(a, b) for a, b, _ in folios]
    layers = [(a, b, 0, '<editorial type="reference">' if text[a] == '[' and _REFERENCE.search(
        ' '.join(text[a:b].split())) else '<editorial>', '</editorial>') for a, b in said]
    marks = [(m.start, m.fin) for m in peyyala.marks(text, 'pts', book)]
    marks = [(a, b) for a, b in marks if not any(x < b and a < y for x, y in skip)]
    layers += [(a, b, 1, '<pe>', '</pe>') for a, b in marks]
    empty = {a: (b, f'<folio n="{escape(n.strip(' _'), True)}"/>') for a, b, n in folios}
    for s in pts_corruption.segments(text, abbr, skip + marks):
        if s.kind == 'control-character' and s.end == s.start + 1:
            empty[s.start] = (s.end, f'<corruption type="{s.kind}" code="{ord(text[s.start]):04X}"/>')
        else:
            layers.append((s.start, s.end, 2, f'<corruption type="{s.kind}">', '</corruption>'))
    opens, closes = {}, {}
    for a, b, depth, start, end in layers:
        if a < b:
            opens.setdefault(a, []).append((depth, start))
            closes.setdefault(b, []).append((depth, end))
    out, i, number_of_line = [head, '\n'], 0, 0
    lines, at = {}, 0
    for line in text.split('\n'):
        if line.strip():
            number_of_line += 1
            lines[at] = number_of_line
        at += len(line) + 1
    n = len(text)
    points = sorted(set(opens) | set(closes) | set(lines) | set(empty) | {n})
    for p in points:
        if i < p:
            out.append(escape(text[i:p]))
            i = p
        out.extend(tag for _, tag in sorted(closes.get(p, ()), reverse=True))
        if p in lines:
            out.append(f'<lb n="{lines[p]}"/>')
        out.extend(tag for _, tag in sorted(opens.get(p, ())))
        if p in empty:
            i, tag = empty[p]
            out.append(tag)
    out.append('\n</page>')
    return ''.join(out)


class Read(NamedTuple):
    text: str                  # what is collated: without what the editor says nor the folios
    editorial: tuple           # what the editor says, as printed
    corruption: tuple          # `(type, stretch, line)`
    number: int
    volume: str
    edition: str


def read(xml: str) -> Read:
    """The text of a `<page>`, as the collation takes it."""
    root = ET.fromstring(xml)
    if root.tag != 'page':
        raise ValueError(f'no es una página: <{root.tag}>')
    text, said, bad = [root.text or ''], [], []
    line = 0
    for el in root.iter():
        if el.tag == 'lb':
            line = int(el.get('n'))
        elif el.tag == 'corruption':
            bad.append((el.get('type'), ''.join(el.itertext()), line))
        elif el.tag == 'editorial':
            said.append(''.join(el.itertext()))

    def walk(el):
        for ch in el:
            if ch.tag == 'editorial':
                if ch.get('type') == 'reference':
                    text.append(REFERENCE_MARK)
            else:
                text.append(ch.text or '')
                walk(ch)
            text.append(ch.tail or '')
    walk(root)
    body = ''.join(text)[1:-1]
    return Read(body, tuple(said), tuple(bad), int(root.get('n')), root.get('vol') or '',
                root.get('edition') or '')


def document(abbr: str, title: str, pages, attribution: str = '') -> str:
    """The `<page>`s of a volume, or of a stretch of it, as a whole XML document."""
    work, vol = volume_of(abbr)
    ident = re.sub(r'\W+', '-', abbr.lower()).strip('-')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<TEI.2>\n<teiHeader>\n'
            f'<title>{escape(title)}</title>\n'
            + (f'<licence>{escape(attribution)}</licence>\n' if attribution else '')
            + '</teiHeader>\n<text xml:lang="pi">\n<front/>\n<body>\n'
            f'<div id="{escape(ident, True)}" n="{escape(abbr, True)}" type="volume">\n'
            + ''.join(p + '\n' for p in pages)
            + '</div>\n</body>\n<back/>\n</text>\n</TEI.2>\n')
