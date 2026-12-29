#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""ke — read the Cambodian edition from data/raw/khmer/Canonical/.

The Cambodian corpus is exported in the same plain-text conventions as the
Royal Thai corpus (BOM, page number: NNN, footnote: apparatus, [N] passage
markers), so this module follows se.py for reading while keeping its own
citation scheme: volume number and printed page.

    import ke
    ke.at('14-dn1.txt:9-1971')        # body text, normalized
    ke.parse_ref('(Kh) 14 1')         # volume 14, page 1

The canonical units table (ke-loci.tsv) is built by the Camboya project from
its alignment to the Thai edition; this module only reads the corpus.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.ke')

import cython                     # its records are C types when compiled (`cython.cclass`)
import json
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional, Union

from foureditions.config.runtime import project_path
from foureditions.alignment import elementary
from foureditions.alignment import pali_norm as pn

CORPUS = os.path.join(project_path('khmer'), 'Canonical')
_PAGE_RE = re.compile(r'^page number: (\d+)$')
_SEPARATOR_RE = re.compile(r'^-{3,}$')
# Section headings inside a volume: short lines without sentence punctuation that
# name a vagga, sutta or section. They are structure, not Pali, and must not be
# collated as the edition's reading.
_HEADING_RE = re.compile(
    r'^[^.;!?]*(?:vaggassa|vaggo|sutte|suttaṁ|suttaṃ|paricchedo|nipāto|kaṇḍaṁ|'
    r'kaṇḍo|mūlapaṇṇāsakaṁ|majjhimapaṇṇāsakaṁ|uparipaṇṇāsakaṁ)(?![^\W\d_])[^.;!?]*$')


class KEError(Exception):
    """Library usage error (missing corpus, invalid volume or reference)."""


@cython.cclass
@dataclass(frozen=True)
class Volume:
    number: int
    id: str
    title: str
    file: str

    def __str__(self) -> str:
        return f'{self.number:02d} {self.title} ({self.id})'


def _volume_file() -> str:
    return os.path.join(project_path('khmer'), 'ke-volumes.json')


@lru_cache(maxsize=None)
def volumes() -> tuple[Volume, ...]:
    path = _volume_file()
    if not os.path.exists(path):
        raise KEError(f'no encuentro {path}; copia ke-volumes.json junto al corpus')
    data = json.loads(open(path, encoding='utf-8').read())
    return tuple(Volume(item['number'], item['id'], item['title'], item['file'])
                 for item in data['volumes'])


def volume(ref: Union[int, str]) -> Volume:
    if isinstance(ref, int):
        number = ref
    else:
        text = str(ref).strip()
        match = re.match(r'\(Kh\)\s*(\d+)', text)
        number = int(match.group(1)) if match else int(text)
    for item in volumes():
        if item.number == number:
            return item
    raise KEError(f'no existe el volumen {number}')


@lru_cache(maxsize=64)
def _raw(filename: str) -> tuple[str, ...]:
    """File lines with the BOM removed. Index 0 = line 1."""
    path = os.path.join(CORPUS, filename)
    if not os.path.exists(path):
        raise KEError(f'no encuentro {path}')
    with open(path, encoding='utf-8-sig') as handle:
        return tuple(handle.read().split('\n'))


@lru_cache(maxsize=None)
def _headers() -> dict:
    path = os.path.join(project_path('khmer'), 'ke-headers.json')
    if not os.path.exists(path):
        return {}
    data = json.loads(open(path, encoding='utf-8').read())
    return {name: set(texts) for name, texts in data.items()}


#: A line ending in a letter and a hyphen is a word broken at the line end
#: (84,204 such lines in the corpus, against 22 hyphens inside a line); a digit
#: and a hyphen (`1-`) is a footnote call and is left alone.
_BROKEN_RE = re.compile(r'[^\W\d_]-$')


@lru_cache(maxsize=64)
def _page_headers(filename: str) -> frozenset:
    """Indices of the running headers: the first non-empty line after each
    `page number:` line, unless it carries a passage marker `[N]`, a full stop
    or a line-end hyphen (2026-11-20, defect D3 of `PLAN-khmer-fase3.md`).
    Measured over the corpus: 32,076 such lines; 17,640 are in
    `ke-headers.json`, the rest name the page's section (`devatāsaṁyuttassa
    satullappakāyikavagge pasaṁsitabbappañhā`; 30 of 30 read at random were
    headers); 19 are text and excluded by those three conditions."""
    lines = _raw(filename)
    out = set()
    for i, line in enumerate(lines):
        if not line.startswith('page number:'):
            continue
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines):
            continue
        s = lines[j].strip()
        if s.startswith(('footnote:', 'page number:')) or re.search(r'\[\d+\]', s) \
                or ' .' in s or s.endswith('.') or s.endswith('-'):
            continue
        if TITLES_IN and j + 1 in _unit_starts(filename) and _HEADING_RE.match(s):
            # a unit's own title at the top of its page («catutthaṁ cūḷadukkhakkhandhasuttaṁ»
            # above «[209] evamme sutaṁ», MN 14), not the running head
            continue
        out.add(j)
    return frozenset(out)


@lru_cache(maxsize=None)
def _all_unit_starts() -> dict:
    """`{file: frozenset of 0-based line indices}` where a unit's Kᵉ locator starts."""
    from foureditions.config.runtime import project_path as _pp
    out = {}
    path = os.path.join(os.path.dirname(_pp('khmer')), '..', 'units', 'tipitaka.json')
    path = os.path.normpath(path)
    if not os.path.exists(path):
        return {}
    # with the locators lengthened: a start in the middle of a unit, right under the running head of a page, made a
    # title of it («dukanipāte dutiyo santhavavaggo», Ja 169; 2026-12-29)
    from foureditions.config import unit_table
    for u in unit_table.load(path):
        k = u.get('ke') or {}
        if k.get('file') and k.get('lines'):
            first = str(k['lines']).split(';')[0].split('-')[0]
            if first.isdigit():
                out.setdefault(k['file'], set()).add(int(first) - 1)
    return {f: frozenset(v) for f, v in out.items()}


def _unit_starts(filename: str) -> frozenset:
    return _all_unit_starts().get(filename, frozenset())


@lru_cache(maxsize=64)
def _heading_lines(filename: str) -> frozenset:
    """Indices of the section headings the body leaves out (2026-11-20,
    `PLAN-khmer-fase3.md` §8.5; Jorge: «Sí, corrígelo»).

    `_HEADING_RE` alone took any line without `.;!?` holding `sutte`,
    `suttaṁ`, `vaggo`, `nipāto`… anywhere, also inside a compound, and 911
    lines of the corpus matched: among them text such as AN 4.6 «puggalassa
    appakaṁ sutaṁ hoti suttaṁ geyyaṁ veyyā-» or DN 14 «… sāvakānaṁ sannipāto
    ahosi». Now the keyword must end a word, and a matching line is a heading
    only if the keyword is in its last two words (footnote calls aside), it
    does not end in a word broken by a hyphen (a heading never breaks a word),
    does not carry a passage marker `[N]`, and stands where a heading can: after a
    line that closes a sentence (`.`, `:`, `)`), after another heading, after
    a line of at most three words without a hyphen (a volume or book title),
    or with no body line before it."""
    lines = _raw(filename)
    page_headers = _page_headers(filename)
    running = _headers().get(filename, set())
    out = set()
    prev = None                     # index of the previous body line
    for i, line in enumerate(lines):
        s = line.strip()
        if (not s or line.startswith(('footnote:', 'page number:'))
                or _SEPARATOR_RE.match(s) or i in page_headers or s in running):
            continue
        words = [w for w in s.split() if not elementary.is_number(w)]
        if (_HEADING_RE.match(s) and _HEADING_RE.match(' '.join(words[-2:]))
                and not _BROKEN_RE.search(s) and not re.search(r'\[\d+\]', s)):
            p = lines[prev].strip() if prev is not None else ''
            if (prev is None or prev in out or p.endswith(('.', ':', ')'))
                    or (len(p.split()) <= 3 and not _BROKEN_RE.search(p))):
                out.add(i)
        prev = i
    return frozenset(out)


def _join_broken(lines: list) -> list:
    """Join a word broken at the line end with the next body line
    (`ane-` + `kapariyāyena` → `anekapariyāyena`; defect D2)."""
    out = []
    for line in lines:
        if out and _BROKEN_RE.search(out[-1]):
            out[-1] = out[-1][:-1] + line
        else:
            out.append(line)
    return out


@lru_cache(maxsize=64)
def _line_pages(filename: str) -> tuple:
    """For each line of the file, the page it stands on (the last
    `page number:` before it), as the file writes it (`'243'`), or ''."""
    out, page = [], ''
    for line in _raw(filename):
        m = _PAGE_RE.match(line.strip())
        if m:
            page = m.group(1)
        out.append(page)
    return tuple(out)


#: **Kᵉ's headings reach the collation, marked** (docs/PLAN-titulos.md, phase 2a; 2026-12-12).
#: The lines `_heading_lines` finds were left out of the body, so a VRI title had nothing of the
#: Kᵉ to stand against (MN 13 n 145: «Kᵉ niṭṭhitaṃ» on «cūḷadukkhakkhandhasuttaṃ»). They now
#: stay, also before the first passage marker of a span, and `line_kinds` says what each body line
#: is: a title, a colophon (`layout_kinds.is_colophon`) or body. `False`: left out, as before.
TITLES_IN = True


def line_kind(filename: str, k: int, line: str) -> str:
    """What line `k` of `filename` is: `title`, `colophon` or `body` (`layout_kinds`)."""
    from foureditions.sources import layout_kinds as lk
    if k in _heading_lines(filename):
        # «brahmajālasuttaṁ paṭhamaṁ» opens DN 1: an ordinal after the name is the Kᵉ title's
        # own form; only `niṭṭhita…`/`samatta…` make a heading line a colophon
        return lk.COLOPHON if re.search(r'niṭṭhit|samatt', line) else lk.TITLE
    return lk.COLOPHON if lk.is_colophon(line) and len(line.split()) <= 6 else lk.BODY


def _body_lines(location: str, with_kinds: bool = False) -> list:
    """`(page, line)` of the body of a file:lines locator, without
    pagination or apparatus; a word broken at a line end is joined and kept
    on the page where it starts. `with_kinds`: `(page, line, kind)`, the kind of the
    line where the joined line starts (`line_kind`)."""
    filename, _, spec = location.partition(':')
    if not spec:
        raise KEError(f'localizador sin líneas: {location!r}')
    running = _headers().get(filename, set())
    page_headers = _page_headers(filename)
    headings = _heading_lines(filename)
    raw = _raw(filename)
    pages = _line_pages(filename)
    body = []
    for piece in spec.split(';'):
        low, _, high = piece.partition('-')
        first = int(low) - 1
        # the unit's own title stands just above the line its locator starts on
        # («catutthaṁ cūḷadukkhakkhandhasuttaṁ» above «[209] evamme sutaṁ»): with `TITLES_IN` the
        # span takes the heading lines right above it, over blank and pagination lines
        j = first - 1
        while TITLES_IN and j >= 0:
            x = raw[j].strip()
            if not x or x.startswith(('footnote:', 'page number:')) or j in page_headers \
                    or x in running:
                j -= 1
                continue
            if j in headings:
                first = j
                j -= 1
                continue
            break
        span = [(pages[k], line.strip(), k) for k, line in enumerate(raw[first:int(high or low)], first)
                if not line.startswith(('footnote:', 'page number:'))
                and line.strip() and not _SEPARATOR_RE.match(line.strip())
                and line.strip() not in running
                and k not in page_headers
                and (TITLES_IN or k not in headings)]
        # Titles and section headings before the first passage marker belong to the
        # volume's front matter, not to the unit's Pali. With `TITLES_IN`, the headings
        # just before the marker stay: they are the unit's own title.
        for index, (_, line, _k) in enumerate(span[:12]):
            if re.search(r'\[\d+\]', line):
                start = index
                while TITLES_IN and start > 0 and span[start - 1][2] in headings:
                    start -= 1
                span = span[start:]
                break
        # a heading after the span's last body line is the next unit's title, not this one's
        while TITLES_IN and span and span[-1][2] in headings \
                and not re.search(r'niṭṭhit|samatt', span[-1][1]):
            span = span[:-1]
        joined = []
        for page, line, k in span:
            if joined and _BROKEN_RE.search(joined[-1][1]):
                joined[-1] = (joined[-1][0], joined[-1][1][:-1] + line, joined[-1][2])
            else:
                joined.append((page, line, line_kind(filename, k, line)))
        body.extend(joined)
    return body if with_kinds else [(p_, l_) for p_, l_, _ in body]


def _body_of(location: str) -> str:
    """The body of a file:lines locator, without pagination or apparatus."""
    return ' '.join(line for _, line in _body_lines(location)).strip()


def sheets_of(location: str) -> list:
    """`(ref, raw text)` of the unit's body page by page, `ref` =
    `volume:page` (`15:243`), in the file's own notation (`collate.texts`
    normalizes it; `Kh` keeps it apart from the Thai `volume:page` refs, which
    share the sheet-word index). Only the locator's lines, so that the pieces joined are
    the body `_body_of` gives; a word broken across a page break stays on
    the page where it starts (PLAN-khmer-fase3.md, phase 3)."""
    filename = location.partition(':')[0]
    vol = int(filename.split('-', 1)[0])
    out = []
    for page, line in _body_lines(location):
        ref = f'Kh {vol}:{int(page)}' if page.isdigit() else f'Kh {vol}:?'
        if out and out[-1][0] == ref:
            out[-1] = (ref, out[-1][1] + ' ' + line)
        else:
            out.append((ref, line))
    return out


@lru_cache(maxsize=16)
def _page_bodies(filename: str) -> dict:
    """`{page: raw body}` of a whole file, by the rules of `_body_lines`
    (a word broken at a page end stays on the page where it starts)."""
    out = {}
    for page, line in _body_lines(f'{filename}:1-{len(_raw(filename))}'):
        out[page] = out[page] + ' ' + line if page in out else line
    return out


def _file_of_volume(vol: int) -> str:
    for name in sorted(os.listdir(CORPUS)):
        if name.endswith('.txt') and name.split('-', 1)[0].isdigit() \
                and int(name.split('-', 1)[0]) == vol:
            return name
    raise KEError(f'no hay volumen {vol}')


@lru_cache(maxsize=16)
def _page_kinds(filename: str) -> dict:
    """`{page: kind of each raw token}` of a whole file, parallel to `_page_bodies`."""
    out = {}
    for page, line, kind in _body_lines(f'{filename}:1-{len(_raw(filename))}', with_kinds=True):
        out.setdefault(page, []).extend([kind] * len(line.split()))
    return {k: tuple(v) for k, v in out.items()}


def page_token_kinds(ref: str):
    """The kind of each raw token of `page_text(ref)`, or None."""
    vol, _, page = ref.removeprefix('Kh ').partition(':')
    if not (vol.isdigit() and page.isdigit()):
        return None
    for k, v in _page_kinds(_file_of_volume(int(vol))).items():
        if k.isdigit() and int(k) == int(page):
            return v
    return None


def page_text(ref: str):
    """The raw body of the whole page `ref` (`Kh 15:221`), or None: the sheet
    word addresses count (`collate.ADDRESS_SHEETS`, `raw_map.sheet`)."""
    vol, _, page = ref.removeprefix('Kh ').partition(':')
    if not (vol.isdigit() and page.isdigit()):
        return None
    bodies = _page_bodies(_file_of_volume(int(vol)))
    for k, text in bodies.items():
        if k.isdigit() and int(k) == int(page):
            return text
    return None


@lru_cache(maxsize=8)
def _printed_lines(filename: str) -> dict:
    """`{page: its body lines}` of a whole file, by the rules of `_body_lines`, but each line as
    the file has it: a word broken at a line end stays broken."""
    running, page_headers = _headers().get(filename, set()), _page_headers(filename)
    headings, pages, out = _heading_lines(filename), _line_pages(filename), {}
    for k, line in enumerate(_raw(filename)):
        text = line.strip()
        if text and not line.startswith(('footnote:', 'page number:')) and not _SEPARATOR_RE.match(text) \
                and text not in running and k not in page_headers and (TITLES_IN or k not in headings):
            out.setdefault(pages[k], []).append(text)
    return out


def page_lines(ref: str) -> tuple:
    """The body lines of the page `ref` (`Kh 15:221`), or `()`."""
    vol, _, page = ref.removeprefix('Kh ').partition(':')
    if vol.isdigit() and page.isdigit():
        for k, lines in _printed_lines(_file_of_volume(int(vol))).items():
            if k.isdigit() and int(k) == int(page):
                return tuple(lines)
    return ()


def _page_basis_file() -> str:
    return os.path.join(project_path('khmer'), 'ke-page-basis.json')


@lru_cache(maxsize=None)
def _page_bases() -> dict:
    path = _page_basis_file()
    if not os.path.exists(path):
        return {}
    return json.loads(open(path, encoding='utf-8').read())


def printed_page(ref: str) -> bool:
    """Is page `ref` (`Kh volume:page`) a page number the edition prints? The
    Camboya project's extraction records, per page, whether its number was
    read from the print or inferred from its neighbours
    (`canon/*.json`, `page_number_basis`): 30,921 of the file's page lines
    are printed, 1,102 inferred, 48 without an entry, 5 ambiguous.
    `ke-page-basis.json` lists the ones that are not printed."""
    vol, _, page = ref.removeprefix('Kh ').partition(':')
    if not page.isdigit():
        return False
    return str(int(page)) not in _page_bases().get(str(int(vol)), {})


def build_page_bases() -> dict:
    """`{volume: {page: basis}}` of the pages whose number is not printed,
    from the Camboya project's `canon/*.json` (not versioned here)."""
    from collections import defaultdict
    out = {}
    for v in volumes():
        canon = os.path.join(project_path('khmer'), 'canon',
                             f'{v.id}.json')
        data = json.loads(open(canon, encoding='utf-8').read())
        bases = defaultdict(set)
        for e in data['pali']:
            bases[str(e.get('edition_page'))].add(e.get('page_number_basis') or 'desconocida')
        filename = f'{v.number:02d}-{v.id}.txt'
        if not os.path.exists(os.path.join(CORPUS, filename)):
            continue
        odd = {}
        for line in _raw(filename):
            m = _PAGE_RE.match(line.strip())
            if not m:
                continue
            p = str(int(m.group(1)))
            b = bases.get(p)
            if not b:
                odd[p] = 'sin entrada'
            elif len(b) > 1:
                odd[p] = 'varias'
            elif b != {'printed'}:
                odd[p] = next(iter(b))
        if odd:
            out[str(v.number)] = odd
    return out


def at(location: str, keep_markup: bool = True) -> str:
    """Resolve a file:lines locator and return the body in common notation."""
    return pn.normalize(_body_of(location), 'ke', fold_case=False)


def lines_of(location: str) -> tuple[str, ...]:
    filename, _, spec = location.partition(':')
    out = []
    for piece in spec.split(';'):
        low, _, high = piece.partition('-')
        out.extend(_raw(filename)[int(low) - 1:int(high or low)])
    return tuple(out)


@cython.cclass
@dataclass(frozen=True)
class Ref:
    raw: str
    volume_no: Optional[int]
    page_no: Optional[int]
    kind: str


def parse_ref(ref: str) -> Ref:
    """Parse (Kh) 14 1 into volume 14, page 1."""
    match = re.match(r'^\(Kh\)\s*(\d+)\s+(\d+|\?)\s*$', (ref or '').strip())
    if not match:
        return Ref(ref, None, None, 'unknown')
    return Ref(ref, int(match.group(1)),
               int(match.group(2)) if match.group(2).isdigit() else None,
               'page')


def _run_as_main():
    import sys
    if '--bases' in sys.argv:
        data = build_page_bases()
        with open(_page_basis_file(), 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write('\n')
        print(sum(len(x) for x in data.values()), 'páginas sin número impreso')


if __name__ == '__main__':
    _run_as_main()
