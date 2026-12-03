#!/usr/bin/env python3
"""llaves_pts — that the braces `{ }` of the PTS copy are not lost when correcting.

What the copy carries in braces is not in the printed book: it is the form the
base put in place of the printed one (`pts.py`, `Page.without_braces`; `collate.ENTRE_LLAVES`
counts those words without attributing them to the PTS). Jorge (2026-10-23): the braces are a
review mark; **the content inside can be modified, the braces are not
deleted nor replaced whole** (he deleted some by mistake on 13 sheets of the Dīgha).

`restore(copia, libro)` returns the corrected text with the copy's braces
put back around what corresponds to each: the two
versions without braces are aligned letter by letter and the copy's `{…}` pair is taken to where
its content falls in the corrected version. If the content was edited, the braces surround the
edited word; if it was joined or split, they surround what was joined. Braces the
corrected text already keeps are not touched, and a loose brace of the copy without its pair
(`virā
gāya}na`) is not restored: there is nothing to surround.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import difflib


def pairs(text: str) -> tuple:
    """`(pares, sueltas)`: the intervals `(ini, fin)` of each well-formed `{…}`, in the
    coordinates of the text WITHOUT braces, and how many braces were left unpaired."""
    stack, spans, loose, k, plain = [], [], 0, 0, []
    for c in text:
        if c == '{':
            stack.append(k)
        elif c == '}':
            if stack:
                spans.append((stack.pop(), k))
            else:
                loose += 1
        else:
            plain.append(c)
            k += 1
    loose += len(stack)
    return sorted(spans), loose


def without_braces(text: str) -> str:
    return text.replace('{', '').replace('}', '')


def lost(copy: str, libro: str) -> int:
    """How many `{ }` pairs the copy had that the corrected text no longer has."""
    return max(0, len(pairs(copy)[0]) - len(pairs(libro)[0]))


def _mapping(a: str, b: str):
    """`start(i)`, `fin(i)`: where position `i` of `a` falls in `b`. Inside an
    equal piece, the same; in a changed one, its start or its end."""
    blocks = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()

    def where(i: int, end: bool) -> int:
        for tag, i1, i2, j1, j2 in blocks:
            if tag == 'equal' and i1 <= i <= i2:
                return j1 + (i - i1)
            if i1 <= i < i2 or (i == i2 == len(a)):
                return j2 if end else j1
        return len(b)
    return (lambda i: where(i, False)), (lambda i: where(i, True))


def restore(copy: str, libro: str) -> tuple:
    """`(texto, n)`: the corrected text with the braces it was missing, and how many were
    put. If none is missing, the same text and 0."""
    if not lost(copy, libro):
        return libro, 0
    spans_c, _ = pairs(copy)
    spans_l, _ = pairs(libro)
    a, b = without_braces(copy), without_braces(libro)
    start, end = _mapping(a, b)
    finales = list(spans_l)
    placed = 0
    for s, e in spans_c:
        s2, e2 = start(s), end(e)
        if e2 <= s2:
            continue
        if any(s2 < f and e2 > i for i, f in finales):   # there are already braces over that
            continue
        finales.append((s2, e2))
        placed += 1
    if not placed:
        return libro, 0
    abre, close = {}, {}
    for s, e in finales:
        abre[s] = abre.get(s, 0) + 1
        close[e] = close.get(e, 0) + 1
    out = []
    for k, c in enumerate(b):
        out.append('}' * close.get(k, 0))
        out.append('{' * abre.get(k, 0))
        out.append(c)
    out.append('}' * close.get(len(b), 0))
    return ''.join(out), placed
