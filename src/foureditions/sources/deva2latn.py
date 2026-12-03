"""Port of the VRI converter in VipassanaTech/tipitaka-xml.

Source: Deva2Latn.cs, LatinCapitalizer.cs and App.config under
code/converters/Deva2Latn at eb6870b121c8709ede35f354478c6d9876b63288.
This includes the whitespace and empty-element conventions of XmlDocument.
"""

from codecs import BOM_UTF16_LE
import re

VERSION = '1'

MARK = '\u1244'
PARA = ('p', 'head', 'trailer')
IGNORE = ('note',)
LETTERS = {
    'ं': 'ṃ', 'अ': 'a', 'आ': 'ā', 'इ': 'i', 'ई': 'ī', 'उ': 'u', 'ऊ': 'ū',
    'ए': 'e', 'ओ': 'o', 'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'ṅ',
    'च': 'c', 'छ': 'ch', 'ज': 'j', 'झ': 'jh', 'ञ': 'ñ', 'ट': 'ṭ', 'ठ': 'ṭh',
    'ड': 'ḍ', 'ढ': 'ḍh', 'ण': 'ṇ', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh',
    'न': 'n', 'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y',
    'र': 'r', 'ल': 'l', 'व': 'v', 'स': 's', 'ह': 'h', 'ळ': 'ḷ',
    'ा': 'ā', 'ि': 'i', 'ी': 'ī', 'ु': 'u', 'ू': 'ū', 'े': 'e', 'ो': 'o',
    '्': '', '॰': '.', '\u200c': '', '\u200d': '',
    **{chr(0x966 + i): str(i) for i in range(10)},
}
TOK = re.compile(r'(<[^>]*>)')
LOW = '[a-zñṅṭḍṇḷāīūṃ]'


def mark_capitals(s):
    out = []
    cap = False
    skip = 0
    for tok in TOK.split(s):
        if tok.startswith('<'):
            m = re.match(r'<(/?)([A-Za-z0-9_.:]+)', tok)
            if m and not tok.startswith('<?') and not tok.startswith('<!'):
                close, name = m.group(1), m.group(2)
                self_closing = tok.endswith('/>')
                if skip:
                    if name in IGNORE and not self_closing:
                        skip += -1 if close else 1
                elif not close:
                    if name in PARA:
                        cap = True
                    elif name in IGNORE and not self_closing:
                        skip = 1
            out.append(tok)
            continue
        if skip or not tok:
            out.append(tok)
            continue
        v = []
        for c in tok:
            if cap and 0x0901 <= ord(c) <= 0x094B:
                v.append(MARK)
                cap = False
            elif c in '।?!':
                cap = True
            v.append(c)
        out.append(''.join(v))
    return ''.join(out)


def reserialize(s):
    """What `XmlDocument.LoadXml` + `OuterXml` + the reformatting in
    `LatinCapitalizer.MarkCapitals` do to the text: whitespace between tags
    outside `<body xml:space="preserve">` dropped, empty elements written
    `<x a="v" />`, and line breaks put back before a fixed list of tags."""
    m = re.search(r'<body[^>]*>', s)
    e = s.rfind('</body>')
    head, body, tail = s[:m.end()], s[m.end():e], s[e:]
    head = re.sub(r'>\s+<', '><', head.strip())
    tail = re.sub(r'>\s+<', '><', tail.strip())
    s = head + body + tail
    s = re.sub(r'(?<=[^\s/])/>', ' />', s)
    for t in ('<?xml-stylesheet', '<TEI.2>', '</TEI.2>', '<teiHeader>', '<front>', '<body>',
              '</body>', '<back>', '<text>', '</text>'):
        s = s.replace(t, '\r\n' + t)
    for t in PARA:
        s = s.replace('<' + t + ' ', '\r\n\r\n<' + t + ' ')
    return s


def convert(s):
    s = s.replace('tipitaka-deva.xsl', 'tipitaka-latn.xsl')
    s = mark_capitals(s)
    s = reserialize(s)
    s = s.replace('॰…', '…')
    for _ in range(2):
        s = re.sub('([क-ह])([^ा-्a])', r'\1a\2', s)
    s = ''.join(LETTERS.get(c, c) for c in s)
    s = re.sub(MARK + LOW, lambda m: m.group(0)[1:].upper(), s).replace(MARK, '')
    s = re.sub(r'<p rend="gatha[a-z0-9]*">.+?</p>',
               lambda m: m.group(0).replace('।', ';').replace('॥', '.'), s)
    s = re.sub(r'<p rend="centre">.+?</p>', lambda m: m.group(0).replace('॥', ''), s)
    s = s.replace('।', '.').replace('॥', '.')
    for a in (' ,', ' ?', ' !', ' ;', ' .'):
        s = s.replace(a, a[1])
    return s


def convert_bytes(source: bytes) -> bytes:
    """Convert a VRI XML blob to Latin UTF-16 LE with BOM."""
    return BOM_UTF16_LE + convert(source.decode('utf-16')).encode('utf-16-le')
