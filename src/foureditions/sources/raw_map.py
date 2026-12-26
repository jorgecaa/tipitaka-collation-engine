# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Raw (unnormalized) form of the words at a sheet address.

Phase B of `docs/planes/PLAN-direccion-por-palabra.md`, §2.2–2.3: the one
declared exception to the notation rule. Each edition's module gives a
sheet in two forms —the normalized words the collation numbers
(`collate.texts` sheets, 1-based ordinals) and its own raw text— and this
module pairs them: every raw token is normalized on its own with the
module's notation and the per-token words are aligned with the sheet's
words (`sequences.blocks`). A sheet word maps to the raw token it came
from, or to nothing when the pairing is not one to one; `raw_span` answers
only when every word of the span maps and no token is shared with a word
outside it. Nothing here compares or decides with the raw form.

Measured in phase A (prototype `research.word_address.measure.raw_map`):
Eᵉ 14,391 of 15,101 words mapped (95.3 %), Cᵉ 19,263 of 19,273, Sᵉ 11,836
of 11,839. The Eᵉ failures are capitals, `…pe…` and glued punctuation.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.raw_map')

import functools

from foureditions.alignment import pali_norm as pn, sequences


def _align(raw_text: str, sheet_words: list, edition: str, libro=None) -> list:
    """Per sheet word, the index of its raw token, or None."""
    tokens = raw_text.split()
    per_token = []
    for k, tok in enumerate(tokens):
        for w in pn.normalize(tok, edition, fold_case=False, libro=libro).split():
            per_token.append((w.lower(), k))
    out = [None] * len(sheet_words)
    a = [w for w, _ in per_token]
    b = [w.lower() for w in sheet_words]
    for i, j, n in sequences.blocks(a, b):
        for k in range(n):
            out[j + k] = per_token[i + k][1]
    return out


@functools.lru_cache(maxsize=512)
def sheet(sig: str, ref: str):
    """`(sheet_words, raw_tokens, token_of_word)` of the sheet `ref` of the
    witness with XML siglum `sig` (`Ee`, `Ce`, `Se`, `Ms`), built as
    `collate.texts` builds the sheet; `None` if the sheet cannot be read."""
    try:
        if sig == 'Ee' and '/Ja_' in ref:
            # a PTS Jātaka verse (`Ja VI 164/Ja_XXII.10(=547).785`): the
            # collation reads the verses, not the page (`collate.ADDRESS_SHEETS`)
            from foureditions.alignment import pair_ja
            got = pair_ja.piece_of_label(ref.split('/', 1)[1])
            if got is None:
                return None
            n, k = got
            con, _, book = pair_ja.pts_pieces(n)
            printed = pair_ja.printed_pts_verses(n)
            if k >= len(con) or k >= len(printed):
                return None
            words = con[k][1].split()
            raw = printed[k][1]
            return words, raw.split(), _align(raw, words, 'pts', libro=book)
        if sig == 'Ee':
            from foureditions.sources import pts
            bk, n = ref.rsplit(' ', 1)
            p = pts.page(bk, int(n))
            if p is None:
                return None
            raw = p.text                               # the edition's own notation
            # the volume as the collation passes it (`collate.texts`: `pts` book number): the marks
            # declared per volume are keyed by it (`peyyala._BOOK_FORMS['pts'][n]`); with the name
            # Oldenberg's `--pa--.` stayed one word and every later address was read shifted
            # (docs/planes/PLAN-consulta-informe.md, phase 3, defect A)
            libro = pts.book(bk).book_no
            words = pn.normalize(p.text, 'pts', libro=libro).split()
            return words, raw.split(), _align(raw, words, 'pts', libro=libro)
        if sig == 'Ce':
            from foureditions.sources import bjt, layout_kinds
            f, n = ref.rsplit(':', 1)
            p = bjt.page(f, int(n))
            if p is None:
                return None
            from foureditions.alignment import collate as co
            if co.CE_TITLES_IN:
                # titles and colophons are in the sheet (`layout_kinds.bjt_sheet`)
                raw = bjt.clean('\n'.join(e.text for e in p.entries))
                words = pn.normalize(' '.join(layout_kinds.bjt_sheet(f, int(n), True)[0]),
                                     'bjt').split()
            else:
                raw = bjt.clean(p.crudo)
                words = pn.normalize(bjt.clean(p.text), 'bjt').split()
            return words, raw.split(), _align(raw, words, 'bjt')
        if sig == 'Se':
            from foureditions.sources import se
            vol, n = ref.rsplit(':', 1)
            p = se.page(int(vol), int(n))
            if p is None:
                return None
            raw = p.crudo
            words = pn.normalize(raw, 'se').split()
            return words, raw.split(), _align(raw, words, 'se')
        if sig == 'Ke':
            from foureditions.sources import ke
            raw = ke.page_text(ref)
            if raw is None:
                return None
            words = pn.normalize(raw, 'ke').split()
            return words, raw.split(), _align(raw, words, 'ke')
        if sig == 'Ms':
            from foureditions.sources import ms
            sc = ref.split(':')[0]
            raw = dict(ms.segments(sc, raw=True, con_rotulos=True)).get(ref)
            norm = dict(ms.segments(sc, con_rotulos=True)).get(ref)
            if raw is None or norm is None:
                return None
            raw = ms.MARKUP.sub('', raw)
            words = pn.normalize(norm, 'ms').split()
            return words, raw.split(), _align(raw, words, 'ms')
    except (ValueError, KeyError, FileNotFoundError):
        return None
    return None


def raw_span(sig: str, start: tuple, end: tuple):
    """The raw tokens of the words from `start` to `end` (`(ref, ordinal)`,
    1-based, inclusive), joined by one space; `None` when a word has no
    token of its own, a token is shared with a word outside the span, the
    span runs backwards, or the sheets cannot be read. Across two sheets,
    the tail of the first and the head of the second."""
    (r1, o1), (r2, o2) = start, end
    parts = []
    if r1 == r2:
        if o1 > o2:
            return None
        parts.append((r1, o1, o2))
    else:
        parts.append((r1, o1, None))
        parts.append((r2, 1, o2))
    out = []
    for ref, a, b in parts:
        got = sheet(sig, ref)
        if got is None:
            return None
        words, tokens, token_of = got
        b = len(words) if b is None else b
        if not 1 <= a <= b <= len(words):
            return None
        idx = [token_of[k] for k in range(a - 1, b)]
        if any(x is None for x in idx):
            return None
        inside = set(idx)
        if any(token_of[k] in inside for k in range(len(words)) if not a - 1 <= k < b):
            return None
        out.extend(tokens[k] for k in sorted(inside))
    return ' '.join(out)
