# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""What each word of a witness's sheet is in the edition's layout: a title, a colophon or body
text (docs/PLAN-titulos.md, phase 2a; Jorge, 2026-12-11: «Primero, el algoritmo debe ser capaz
de detectar títulos»).

The collation numbers each sheet's words (`collate.texts` sheets, 1-based ordinals, the
`at="…"` of the XML); this module gives, for the same sheet built the same way, one kind per
word. A reading is a title, a colophon or body text by the kinds of the words at its address
(`reading_kind`). Colophons are their own category, neither title nor body (D3, 2026-12-12:
«son colofones, son otra categoría»).

How each edition says what a line is:

- Cᵉ (BJT): the entry's type. `heading` is a title; `centered` is a colophon when it closes
  with `niṭṭhita…`, `samatta…` or an ordinal («Mahādukkhakkhandhasuttaṃ tatiyaṃ.»), a title
  otherwise («Ekakaṃ»); numbers alone («1. 2. 4.») are neither and stay body.
- Kᵉ: the lines `ke._heading_lines` finds are titles (colophons when they close as one); any
  other short line that closes as a colophon is one («mahādukkhakkhandhasuttaṁ tatiyaṁ niṭṭhitaṁ .»).
- Sᵉ: a line of its own of at most five words, not broken by a hyphen and with no passage marker,
  is a title when it ends in a heading word (`…suttaṁ`, `…vaggo`), or when the next line opens a
  passage (`[209]`), it has at most three words and it does not end a sentence; a short line that closes as a colophon is one.
- Eᵉ (PTS, GRETIL): each book lays out its titles in its own way (D4 measure, 2026-12-12). A
  centred line of at most eight words is a colophon when it closes as one or carries an ordinal
  in capitals («SABBĀSAVASUTTAṂ DUTIYAṂ.», «DASAMO PURĀBHEDASUTTANIDDESO.»), body when it is a
  number alone («14.», «I.»), the homage, or a verse line (`;`, `,`, `║`, `/`), and a title
  when it bears a title's marks: a number first and a full stop last (a numbered verse has none),
  capitals, a heading word last
  («9. Ayācitabhattajātaka.», «APPAMAÑÑAVIBHAṄGO.»), or a thera's name in the Theragāthā;
  other centred lines are verse. In Feer's Saṃyutta the sutta
  title is a short line of its own after a blank one («Nimokkho.»; GRETIL's bold is not in
  the page text).
- Mᵉ: the segment's template (`ms_books.segment_kind`): a heading is a title, a closing a
  colophon.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.layout_kinds')

import functools
import re

try:
    from foureditions.accelerators import signals_fast as _signals_fast
except ImportError:
    _signals_fast = None

TITLE, COLOPHON, BODY = 'title', 'colophon', 'body'

_ORDINALS = ('paṭham', 'dutiy', 'tatiy', 'catutth', 'pañcam', 'chaṭṭh', 'sattam', 'aṭṭham',
             'navam', 'dasam', 'ekādasam', 'dvādasam', 'terasam', 'cuddasam', 'pannarasam',
             'paṇṇarasam', 'soḷasam', 'sattarasam', 'aṭṭhārasam', 'ekūnavīsatim', 'vīsatim')
_CLOSING = re.compile(
    r'(?:niṭṭhit\w*|samatt\w*|(?:' + '|'.join(_ORDINALS) + r')(?:aṃ|ā|o)'
    r'|\w*(?:vīsat|tiṃsat|cattāḷīsat|cattālīsat|paññāsat)im(?:aṃ|ā|o))'
    r'[\W\d]*$', re.I)
_NUMBERS = re.compile(r'^[\d\s.()\-–]+$')


def is_colophon(text: str) -> bool:
    """Does this line close a text, by its last word (`niṭṭhitaṃ`, `samattaṃ`, an ordinal)?"""
    t = (text or '').strip().replace('ṁ', 'ṃ')
    if _signals_fast is not None:        # the closing word is the last one: nothing before it is tried
        k = _signals_fast.last_word(t)
        return k >= 0 and _CLOSING.search(t, k) is not None
    return bool(t) and not _NUMBERS.match(t) and _CLOSING.search(t) is not None


_HEADING_WORD = re.compile(r'(?:sutta[ṁṃm]?|suttanta[ṁṃm]?|vaggo|vagga[ṁṃm]?|(?<!vi)nipāto|kaṇḍa[ṁṃm]|'
                           r'jātaka[ṁṃm]|vatthu|apadāna[ṁṃm]|cariya[ṁṃm]|kathā|niddeso|pañho|'
                           r'paṇṇāsaka[ṁṃm]|saṁyutta[ṁṃm]|saṃyutta[ṃm])\W*$', re.I)


def se_line_kinds(lines) -> list:
    """`[(line, kind)]` of a Thai page's body lines (see the module's notes)."""
    lines = list(lines)
    out = []
    for i, line in enumerate(lines):
        t = line.strip()
        words = t.split()
        nxt = next((x.strip() for x in lines[i + 1:] if x.strip()), '')
        short = 0 < len(words) <= 5 and not t.endswith('-') and '[' not in t
        if short and is_colophon(t) and len(words) > 1:
            out.append((line, COLOPHON))
        elif short and '.' not in t.rstrip('.') and (
                _HEADING_WORD.search(t) or (nxt.startswith('[') and len(words) <= 3
                                        and not t.endswith(('.', '?', '!')))):
            out.append((line, TITLE))
        elif 0 < len(words) <= 8 and is_colophon(t) and re.search(r'niṭṭhit|samatt', t):
            out.append((line, COLOPHON))
        else:
            out.append((line, BODY))
    return out


_ORDINAL_WORD = re.compile(r'\b(?:' + '|'.join(_ORDINALS) + r')(?:aṃ|o|ā)\b', re.I)
_VERSE = re.compile(r'[;,║|/]|,\s*$')
_ROMAN_OR_NUMBER = re.compile(r'^[\[(]?(?:[IVXLC]+|\d+)[.)\]]*$')
#: a rule's heading in the PTS Suttavibhaṅga, in capitals and closed by its Roman number after a
#: comma («PĀCITTIYA, VIII.», Vin IV 265): the comma made it a verse line (2026-12-12, Jorge:
#: «implementa las dos como regla general»; in all the PTS only these 198 lines change, Vin III
#: and IV: pārājika, saṃghādisesa, aniyata, nissaggiya, pācittiya, pāṭidesaniya)
_RULE_HEADING = re.compile(r',\s*[IVXLC]+\.?\s*$')


def pts_line_kinds(book: str, lines) -> list:
    """`[(line, kind)]` of a PTS page's lines (see the module's notes)."""
    out, prev_blank = [], True
    for line in lines:
        t = line.strip()
        if not t:
            out.append((line, BODY))
            prev_blank = True
            continue
        words = t.split()
        centred = len(line) - len(line.lstrip(' ')) >= 8
        kind = BODY
        if len(words) <= 3 and _RULE_HEADING.search(t) and sum(c.isupper() for c in t if c.isalpha()) \
                > .8 * max(1, sum(c.isalpha() for c in t)):
            # centred or not: at the head of a page the PTS sets it flush (« PĀCITTIYA, IX.»,
            # Vin IV 266)
            kind = TITLE
        elif centred and len(words) <= 8:
            low = t.replace('ṁ', 'ṃ')
            caps = sum(c.isupper() for c in t if c.isalpha()) > .8 * max(1, sum(c.isalpha() for c in t))
            if is_colophon(low) or (caps and _ORDINAL_WORD.search(low.lower())):
                kind = COLOPHON
            elif _ROMAN_OR_NUMBER.match(t) or t.lower().startswith('namo tassa') or _VERSE.search(t):
                kind = BODY
            elif ((re.match(r'^[\[(]?(?:\d+|[IVXLC]+)\b', t) and len(words) <= 5
                   and t.rstrip('*0123456789').endswith(('.', ')', ']')))
                  or caps or _HEADING_WORD.search(low)
                  or (book == 'Th & Th' and len(words) <= 2 and t.endswith(('.', '║')))):
                # a centred line is a title only by a title's marks: a number or a capital
                # numeral first, capitals, a heading word last, or a thera's name in the
                # Theragāthā; other centred lines are verse
                kind = TITLE
        elif book.startswith('SN') and prev_blank and len(words) <= 4 and '║' not in t \
                and not t.endswith('-'):
            kind = TITLE
        out.append((line, kind))
        prev_blank = False
    return out


def _bjt_kind(entry) -> str:
    if entry.is_body:
        return BODY
    t = entry.text.strip()
    if _NUMBERS.match(t):
        return BODY
    if entry.type == 'heading':
        return COLOPHON if is_colophon(t) and len(t.split()) > 1 else TITLE
    return COLOPHON if is_colophon(t) else TITLE


#: **A title the BJT prints after its text is a colophon** (Jorge, 2026-12-12: «Ce usa lógica
#: impar-par para los títulos. Verifica esto»). In the Jātaka the BJT prints each stanza and then
#: its title (entries 7, 9, 11… the stanzas; 8, 10, 12… «1. Apaṇṇakajātakaṃ.», «2. Vaṇṇupatha-
#: jātakaṃ.»…), and tipitaka.lk's tree of titles points at the stanza; the same in parts of the
#: Abhidhamma (Dhs, Yam, Vibh: «Hetugocchakaṃ.» after its mātikā). The VRI puts its title before
#: the text and a colophon after it, where the BJT's title falls. Measured over the tree
#: (2026-12-12): of 15,961 located nodes in files numbered by leaves, 15,069 point at a title,
#: 892 at text. Such a heading, found after the node's entry by the node's own name, is a
#: colophon (`COLOPHON`). `False`: a heading is a title wherever it is.
BJT_CLOSING_TITLES = True


def _letters_of(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize('NFD', (t or '').lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', re.sub(r'\{[^}]*\}', '', t))


@functools.lru_cache(maxsize=None)
def _bjt_closing(f: str) -> frozenset:
    """`(page, entry index)` of the BJT headings of file `f` that close their text: the tree
    node points at a text entry, and its title comes after it, on that page or the next."""
    from foureditions.sources import bjt, pali_script
    out = set()
    for name, _level, f_, page, ei in bjt.tree().values():
        if f_ != f:
            continue
        p = bjt.page(f, page)
        if p is None or ei >= len(p.entries) or p.entries[ei].type in ('heading', 'centered'):
            continue
        want = _letters_of(pali_script.to_roman(name))
        if not want:
            continue
        nxt = bjt.page(f, page + bjt.step(f))
        seq = [(page, j, e) for j, e in enumerate(p.entries) if j > ei] + \
            ([(page + bjt.step(f), j, e) for j, e in enumerate(nxt.entries)] if nxt else [])
        for pg, j, e in seq:
            if e.type in ('heading', 'centered') and _letters_of(e.text) == want:
                out.add((pg, j))
                break
    return frozenset(out)


def bjt_entries(f: str, n: int, titles: bool):
    """`[(entry, kind, words)]` of BJT page `f:n`: the body entries, and with `titles` also the
    headings and centred lines, each normalised and cleaned on its own (the same words as the
    whole page's: 1,328 of 1,328 pages measured, 2026-12-12). `None` if the page cannot be
    read."""
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import bjt
    p = bjt.page(f, n)
    if p is None:
        return None
    out = []
    closing = _bjt_closing(f) if BJT_CLOSING_TITLES and titles else frozenset()
    for j, e in enumerate(p.entries):
        k = _bjt_kind(e)
        if k == TITLE and (n, j) in closing:
            k = COLOPHON
        if not e.is_body and not titles:
            continue
        out.append((e, k, bjt.clean(pn.normalize(e.text, 'bjt', fold_case=False, libro=p.book)).split()))
    return out


@functools.lru_cache(maxsize=1024)
def bjt_sheet(f: str, n: int, titles: bool):
    """`(words, kinds)` of BJT page `f:n` as the collation's sheet (`bjt_entries`, one after
    another). `None` if the page cannot be read."""
    got = bjt_entries(f, n, titles)
    if got is None:
        return None
    return tuple(w for _, _, ws in got for w in ws), tuple(k for _, k, ws in got for _ in ws)


def bjt_text(f: str, n: int, titles: bool) -> str:
    """The page's sheet text (see `bjt_sheet`), or `''`: with `titles`, as the collation asks for it,
    taken from the page's XML (`ce_xml`)."""
    from foureditions.sources import ce_xml
    if titles and ce_xml.FROM_XML:
        got = ce_xml.page(f, n)
        return got.text if got else ''
    got = bjt_sheet(f, n, titles)
    return ' '.join(got[0]) if got else ''


@functools.lru_cache(maxsize=256)
def _ms_by_ref(sc: str) -> dict:
    """`{segment: text}` of a text of Mᵉ, once: `kinds` asks for each of its segments."""
    from foureditions.sources import ms
    return dict(ms.segments(sc, con_rotulos=True))


@functools.lru_cache(maxsize=4096)
def kinds(sig: str, ref: str):
    """One kind per word of the sheet `ref` of the witness with XML siglum `sig`, as the
    collation builds it; `None` when this module does not know the sheet's layout."""
    try:
        if sig == 'Ce':
            from foureditions.alignment import collate as co
            f, n = ref.rsplit(':', 1)
            got = bjt_sheet(f, int(n), co.CE_TITLES_IN)
            return got[1] if got else None
        if sig == 'Ee' and '/Ja_' not in ref:
            from foureditions.sources import pts, raw_map
            bk, n = ref.rsplit(' ', 1)
            p = pts.page(bk, int(n))
            if p is None:
                return None
            tk = tuple(k for line, k in pts_line_kinds(bk, p.text.split('\n'))
                       for _ in line.split())
            return _by_tokens(raw_map.sheet('Ee', ref), tk)
        if sig == 'Se':
            from foureditions.sources import raw_map, se
            vol, n = ref.rsplit(':', 1)
            p = se.page(int(vol), int(n))
            if p is None:
                return None
            tk = tuple(k for line, k in se_line_kinds(p.body_lines) for _ in line.split())
            return _by_tokens(raw_map.sheet('Se', ref), tk)
        if sig == 'Ke':
            from foureditions.sources import ke, raw_map
            tk, got = ke.page_token_kinds(ref), raw_map.sheet('Ke', ref)
            return _by_tokens(got, tk)
        if sig == 'Ms':
            from foureditions.sources import ms_books
            sc = ref.split(':')[0]
            from foureditions.alignment import pali_norm as pn
            norm = _ms_by_ref(sc).get(ref)
            if norm is None:
                return None
            k = ms_books.segment_kind(sc, ref)
            n = len(pn.normalize(norm, 'ms').split())
            kind = {ms_books.HEADING: TITLE, ms_books.CLOSING: COLOPHON}.get(k, BODY)
            return (kind,) * n
    except (ValueError, KeyError, FileNotFoundError):
        return None
    return None


def _by_tokens(got, token_kinds):
    """Per sheet word, the kind of the raw token it came from (`raw_map.sheet`); a word with no
    token of its own takes the kind of the word before it."""
    if got is None or token_kinds is None:
        return None
    words, tokens, token_of = got
    if len(tokens) != len(token_kinds):
        return None
    out, last = [], BODY
    for t in token_of:
        last = token_kinds[t] if t is not None else last
        out.append(last)
    return tuple(out)


def reading_kind(sig: str, start, end):
    """The kind of the words from `start` to `end` (`(ref, ordinal)`, 1-based, inclusive):
    `title` or `colophon` when every word is one, `body` when none is, `mixed` otherwise;
    `None` when a sheet's layout is unknown."""
    (r1, o1), (r2, o2) = start, end
    parts = [(r1, o1, o2)] if r1 == r2 else [(r1, o1, None), (r2, 1, o2)]
    seen = set()
    for ref, a, b in parts:
        ks = kinds(sig, ref)
        if ks is None:
            return None
        b = len(ks) if b is None else b
        if not 1 <= a <= b <= len(ks):
            return None
        seen.update(ks[a - 1:b])
    return seen.pop() if len(seen) == 1 else 'mixed'
