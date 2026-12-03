"""The *Dictionary of Pāli* in marked pieces, and its dump to JSON Lines (Jorge, 2026-11-10).

The DOP's StarDict keeps each article as an HTML page. Here each article section is
turned into a list of pieces `{'t': type, 'x': text}`, with the types the dictionary prints:

- `roman`: roman type (Pāli forms and also the English definitions);
- `editorial`: italics (editions, «so», «wr» and the author's words);
- `bold`: bold;
- `line`: the line number of a citation, in subscript.

Joining the pieces gives the same text as `ptslib._text`. It is what lets `dop_notas` read a note
by its marks without losing the link with the plain text.

`python3 -m foureditions.alignment.dop_volcado` writes the whole dictionary to `PATH`, one line
per section, with its citations. The file is not versioned: it is the whole work, and weighs about 620 MB.
"""
from __future__ import annotations

import gzip
import html
import json
import os
import re
import sys

from foureditions.config.runtime import project_path

PATH = project_path('var', 'dop', 'dop-volcado.jsonl')
_TAG = re.compile(r'<(/?)([!a-zA-Z0-9]*)([^>]*?)(/?)>', re.S)
_EMPTY = {'br', 'hr', 'img', 'meta', 'link', 'input'}
_KIND = re.compile(r'class="([^"]*)"')
_USEFUL = {'super', 'lemsuper', 'blue', 'dop-sep', 'highlight', 'lemma', 'morph'}
_NUMBER_AND_MORE = re.compile(r'^(\s*\d+[*´\']*)(\s+\S.*)$', re.S)
_BEFORE = re.compile(r'(?:(?<![\w’-])(?P<b>[A-Z][a-zāīūṭḍṇṅñḷṃ]*(?:-[a-zṭ]+)?)\s+)?'
                    r'(?:(?<![\w’-])(?P<v>[IVX]+)\s+)?(?P<p>\d+)\s*,\s*$')


def _kind(stack: list) -> str:
    if any('subscript' in cs for _, cs in stack):
        return 'line'
    labels = [t for t, _ in stack]
    if 'i' in labels or 'em' in labels:
        return 'editorial'
    if 'b' in labels or 'strong' in labels:
        return 'bold'
    return 'roman'


def _raw_items(htm: str) -> list:
    """The pieces as they come in the HTML, without `<head>` or `<style>`."""
    h = re.sub(r'<head>.*?</head>|<style>.*?</style>', ' ', htm, flags=re.S)
    out, stack, i = [], [], 0

    def text(s):
        if s:
            d = {'t': _kind(stack), 'x': html.unescape(s)}
            cs = sorted({c for _, xs in stack for c in xs} & _USEFUL)
            if cs:
                d['c'] = cs
            out.append(d)

    for m in _TAG.finditer(h):
        text(h[i:m.start()])
        i = m.end()
        close, name, attribute, alone = m.group(1), m.group(2).lower(), m.group(3), m.group(4)
        if close:
            for k in range(len(stack) - 1, -1, -1):
                if stack[k][0] == name:
                    del stack[k:]
                    break
        elif not alone and name not in _EMPTY and not name.startswith('!'):
            c = _KIND.search(attribute)
            stack.append((name, c.group(1).split() if c else []))
    text(h[i:])
    return out


def trozos(htm: str) -> list:
    """The pieces of a section: without those that only carry spaces and with contiguous ones of the same
    type joined. The subscript sometimes extends over what follows (`20 is wr for x`): only the
    number is a line."""
    separated = []
    for d in _raw_items(htm):
        m = _NUMBER_AND_MORE.match(d['x']) if d['t'] == 'line' else None
        if m:
            separated += [{**d, 'x': m.group(1)}, {'t': 'roman', 'x': m.group(2)}]
        else:
            separated.append(d)
    out = []
    for d in separated:
        if not d['x'].strip():
            if out:
                out[-1]['x'] += d['x']
            continue
        if (out and out[-1]['t'] == d['t'] and out[-1].get('c') == d.get('c')
                and not out[-1]['x'].rstrip().endswith('~')
                and (out[-1]['x'][-1].isspace() or d['x'][0].isspace())):
            out[-1]['x'] += d['x']
        else:
            out.append(dict(d))
    return out


def plain(ts: list) -> tuple:
    """`(texto, origen)`: the text of the pieces with the rules of `ptslib._text` and the spaces
    normalised; `origen[i]` is the piece of character `i` (-1 if it is a space between pieces)."""
    cs, original = [], []
    for i, d in enumerate(ts):
        k = len(cs)
        while k and cs[k - 1].isspace():
            k -= 1
        if k and cs[k - 1] == '~':
            if not d['x'].strip():
                continue
            del cs[k:], original[k:]
        else:
            cs.append(' ')
            original.append(-1)
        for c in d['x']:
            cs.append(c)
            original.append(i)
    t = list(''.join(cs))
    for m in re.finditer(r'\[[^\]]*\]', ''.join(cs)):
        t[m.start():m.end()] = ' ' * (m.end() - m.start())
    out, oo, previous = [], [], True
    for c, o in zip(t, original):
        if c.isspace():
            if not previous:
                out.append(' ')
                oo.append(-1)
            previous = True
        else:
            out.append(c)
            oo.append(o)
            previous = False
    while out and out[-1] == ' ':
        out.pop()
        oo.pop()
    return ''.join(out), oo


def span(ts: list, text: str, origin: list, ini: int, end: int) -> list:
    """`[[type, text]]` of `texto[ini:fin]`, with consecutive pieces of the same type joined."""
    out = []
    for j in range(ini, end):
        tipo = ts[origin[j]]['t'] if origin[j] >= 0 else None
        if tipo is None and out:
            out[-1][1] += text[j]
        elif out and out[-1][0] == tipo:
            out[-1][1] += text[j]
        else:
            out.append([tipo or 'roman', text[j]])
    return out


def citations(ts: list) -> tuple:
    """`(filas, sin_cita)`: one row per line number, with book and volume inherited from the previous
    citation; `sin_cita` counts the subscripts whose context is not recognised as a citation."""
    out, book, vol, sin_cita = [], None, None, 0
    for i, d in enumerate(ts):
        if d['t'] != 'line':
            continue
        m = _BEFORE.search(ts[i - 1]['x'][-60:]) if i else None
        n = re.fullmatch(r'\s*(\d+)\s*([*´\']?)\s*', d['x'])
        if not m or not n:
            sin_cita += 1
            continue
        if m.group('b'):
            book, vol = m.group('b'), m.group('v')
        elif m.group('v'):
            vol = m.group('v')
        out.append({'piece': i, 'book': book, 'volume': vol, 'page': int(m.group('p')),
                    'line': int(n.group(1)), 'mark': n.group(2)})
    return out, sin_cita


def escribe(path: str = PATH) -> dict:
    """Writes the dump and checks, section by section, that the text is that of `ptslib._text`."""
    from foureditions.alignment import ptslib as P
    base = os.path.join(P.DICTIONARIES, P.SOURCES[1][1])
    body = gzip.open(base + '.dict.dz').read()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    seen, report = set(), {'secciones': 0, 'distintas': [], 'citas': 0, 'sin_cita': 0}
    temporal = path + '.tmp'
    with open(temporal, 'w', encoding='utf-8') as fh:
        for entry, o, s in P._index(base + '.idx'):
            if (o, s) in seen:
                continue
            seen.add((o, s))
            htm = body[o:o + s].decode('utf-8', 'replace')
            m = re.search(r'id="gd3form_lem" class="lemma">(.*?)</span>', htm)
            article = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else ''
            for k, (lemma, head, chunk) in enumerate(P._dop_sections(htm, P._All())):
                ts = trozos(chunk)
                report['secciones'] += 1
                if ' '.join(P._text(chunk).split()) != plain(ts)[0]:
                    report['distintas'].append((entry, k))
                rows, sin = citations(ts)
                report['citas'] += len(rows)
                report['sin_cita'] += sin
                fh.write(json.dumps({'source': 'dop', 'entry': entry, 'offset': o, 'section': k,
                                     'article': article, 'lemma': lemma or head,
                                     'pieces': ts, 'citations': rows}, ensure_ascii=False) + '\n')
    os.replace(temporal, path)
    report['articulos'] = len(seen)
    return report


if __name__ == '__main__':
    r = escribe(sys.argv[1] if len(sys.argv) > 1 else PATH)
    print(r['articulos'], 'artículos;', r['secciones'], 'secciones;', r['citas'], 'citas;',
          r['sin_cita'], 'subíndices sin cita;', len(r['distintas']), 'secciones con otro texto')
