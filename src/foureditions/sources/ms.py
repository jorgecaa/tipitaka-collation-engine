"""ms — SuttaCentral's Mahāsaṅgīti, fifth witness of the collation.

Reads the copy in `ms-pli/` (Pāli root text and layout of the four nikāyas, the Sutta Nipāta,
the Theragāthā/Therīgāthā and the Dhammapada, CC0;
provenance in `ms-pli/LEEME.md`) and **delivers the text already normalised** to the VRI's
notation, like the other four modules (the ground rule: no raw Pāli leaves
a module). The only raw output is `segments(…, crudo=True)`.

Why it exists (Jorge, 2026-10-15: "integrating it as a witness would be optimal, and I think it is
necessary"): measured against the VRI in the four nikāyas (`medir_mahasangiti.py`), the
Mahāsaṅgīti starts from it and differs in about 600–700 readings of 841,441 words, nearly
all of spelling, many looking like corrections of the VRI's errata.

What the module knows of this edition:

- **It is cited by segment, not by page**: `mn1:3.2` —sutta, section, sentence—. It is its
  way of referring to itself, and the one that will be used in the notes.
- **Titles and closings are not text.** The `:0.x` segments are the sutta's
  header; inside, the layout (`html/…_html.json`) marks with `<h1>`…`<h6>` the
  section headings (`1. Sīlakkhandha`, which carry the number) and with `end…` the
  section and book closings. They are left out, as the VRI's titles are left
  out. **The sutta's closing (`endsutta`, its ordinal: `Dasamaṁ.`) stays**: the
  VRI also writes it in the text.
- **Its notation**: niggahīta `ṁ`, curly quotes, dash —which `pali_norm` evens out— and its
  abbreviation marks, declared in `peyyala` as its own (`…pe…`, `…`, `(…)`).
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import functools
import json
import os
import re

from foureditions.verification import corruption as _corr
from foureditions.alignment import pali_norm as pn

ROOT = workspace_root()
DATA = project_path('ms-pli')
EDITION = 'ms'


class MSError(Exception):
    """An id that does not exist in this copy."""


@functools.lru_cache(maxsize=1)
def archivos() -> dict:
    """`{SuttaCentral id: (text, layout)}` of the copy in `ms-pli/`."""
    out = {}
    base = os.path.join(DATA, 'root')
    for d, _, fs in os.walk(base):
        for f in fs:
            if f.endswith('_root-pli-ms.json'):
                sc = f[:-len('_root-pli-ms.json')]
                path = os.path.join(d, f)
                html = path.replace(os.sep + 'root' + os.sep, os.sep + 'html' + os.sep) \
                           .replace('_root-pli-ms.json', '_html.json')
                out[sc] = (path, html if os.path.exists(html) else None)
    return out


def hay(sc: str) -> bool:
    return sc in archivos()


def file_of(sc: str) -> str:
    """The Mahāsaṅgīti file where an id is: itself if it exists, or the range file that
    contains it (`dhp1` is in `dhp1-20`, `sn35.33` in `sn35.33-42`). `''` if there is none. A segment
    citation (`dhp1:1`) carries the sutta's id, not that of the file grouping it."""
    return sc if sc in archivos() else _container(sc)


#: The bold marks of the digital text: layout, not words. Without this, `b` reached the collation.
MARKUP = re.compile(r'</?b>')
_PE_SPLIT = re.compile(r'^\s*pe\b\s*…?')
_EXCLUDED = ('<header', '<li', '<h1', '<h2', '<h3', '<h4', '<h5', '<h6', 'uddana')


def is_text(clave: str, template: str, con_rotulos: bool = False) -> bool:
    """Is this segment text, according to its key and the layout? With `con_rotulos`,
    also the section headings and closings: it is what the VRI collates, which carries its
    own in its text; the sutta header (`:0.x`) is always left out."""
    if ':0.' in clave or clave.endswith(':0'):
        # `dhp2:0` is the title of the story of each Dhammapada verse (`Maṭṭhakuṇḍalīvatthu`):
        # the VRI does not carry it in its text
        return False
    if con_rotulos:
        return True
    p = (template or '').split('{')[0]
    if any(x in p for x in _EXCLUDED):
        return False
    return 'end' not in p or 'endsutta' in p


@functools.lru_cache(maxsize=4096)
def _segments(sc: str, raw: bool, con_rotulos: bool = False) -> tuple:
    if sc not in archivos():
        raise MSError(f'{sc!r} no está en la copia del Mahāsaṅgīti (ms-pli/)')
    path, html = archivos()[sc]
    with open(path, encoding='utf-8') as fh:
        segment = json.load(fh)
    templates = {}
    if html:
        with open(html, encoding='utf-8') as fh:
            templates = json.load(fh)
    out, previous = [], ''
    for k, v in segment.items():
        if not is_text(k, templates.get(k, ''), con_rotulos):
            continue
        # **The mark split between two segments**: SuttaCentral sometimes cuts `… pe…`
        # by sentence, and one segment ends in `…` and the next is `pe…` (DN 1, 32
        # times in the four nikāyas). It is ONE mark: the back half is removed, and
        # the previous one's `…` already represents it. Without this a loose `pe` reached the collation.
        if previous.rstrip().endswith('…') and _PE_SPLIT.match(v):
            v = _PE_SPLIT.sub('', v, count=1)
            if not v.strip():
                previous = '…'
                continue
        previous = v
        if raw:
            out.append((k, v))
            continue
        t = pn.normalize(MARKUP.sub('', v), EDITION, fold_case=False)
        _corr.declare(t, EDITION)
        if t:
            out.append((k, t))
    return tuple(out)


def segments(sc: str, raw: bool = False, con_rotulos: bool = False) -> list:
    """`[(segment, text)]` of the sutta's body, in order, already normalised.
    `crudo=True`, the text as SuttaCentral has it (the only raw output).
    `con_rotulos=True` also keeps the section headings and closings, as the collation
    needs to compare it with the VRI, which collates its own."""
    return list(_segments(sc, raw, con_rotulos))


def texto(sc: str) -> str:
    """The sutta's body, normalised, in one string."""
    return ' '.join(t for _, t in _segments(sc, False))


_RANGE = re.compile(r'^([a-z]+[\d.]*?)(\d+)-(\d+)$')


def of_unit(sc: str) -> list:
    """The Mahāsaṅgīti ids that make up a table unit. An id that exists as
    is goes alone; a range (`an1.71-81`) that does not exist as a file is looked up as the
    files that cover it (`an1.71-80`, `an1.81`…), and if it is not covered whole, nothing."""
    if sc in archivos():
        return [sc]
    m = _RANGE.match(sc or '')
    if not m:
        return []
    pref, a, b = m.group(1), int(m.group(2)), int(m.group(3))
    chunks = []
    for k in archivos():
        mk = re.match(r'^' + re.escape(pref) + r'(\d+)(?:-(\d+))?$', k)
        if mk:
            x, y = int(mk.group(1)), int(mk.group(2) or mk.group(1))
            if a <= x and y <= b:
                chunks.append((x, y, k))
    chunks.sort()
    cover, n = [], a
    for x, y, k in chunks:
        if x != n:
            return []
        cover.append(k)
        n = y + 1
    return cover if n == b + 1 else []


def _container(sc: str) -> str:
    """The Mahāsaṅgīti range file containing a single id (`sn35.33` is in
    `sn35.33-42`), or ''."""
    m = re.match(r'^(.*\D)(\d+)$', sc or '')
    if not m:
        return ''
    pref, n = m.group(1), int(m.group(2))
    for k in archivos():
        mk = re.match(r'^' + re.escape(pref) + r'(\d+)-(\d+)$', k)
        if mk and int(mk.group(1)) <= n <= int(mk.group(2)):
            return k
    return ''


def link(u: dict, units: list) -> tuple:
    """`([Mahāsaṅgīti ids], how)` of a table row (Jorge, 2026-10-15,
    phase 2). The numberings are not mixed: it links by the row's SuttaCentral id
    (`sc`), never by its project id, which follows the Thai index.

    1. its SuttaCentral id, as is or as a range covered by several files;
    2. if it has none, that of the ONLY other row with the same VRI paragraph
       (`colacionada.sc_por_parrafo`, the same rule);
    3. if the id has no file of its own, the range file containing it (the
       Mahāsaṅgīti sometimes groups abbreviated suttas: `sn35.33-42`).
    Without a link, `([], reason)`."""
    sc, como = _cited(u, units)
    if not sc:
        return [], como
    ids = of_unit(sc)
    if ids:
        return ids, como
    k = _container(sc)
    if k:
        return [k], como + ', dentro del rango ' + k
    return [], f'el id {sc} no tiene texto en el Mahāsaṅgīti'


def _cited(u: dict, units: list) -> tuple:
    """`(id, how)`: the row's SuttaCentral id, or, without one, that of the ONLY other row
    with the same VRI paragraph (`colacionada.sc_por_parrafo`, the same rule)."""
    sc = (u.get('sc') or {}).get('id')
    como = 'id de SuttaCentral'
    if sc:
        return sc, como
    cst = u.get('cst') or {}
    ids = {(x.get('sc') or {}).get('id') for x in units
           if x['id'] != u['id'] and cst.get('paragraph')
           and (x.get('cst') or {}).get('file') == cst.get('file')
           and (x.get('cst') or {}).get('paragraph') == cst['paragraph']} - {None, ''}
    if len(ids) != 1:
        return '', 'sin id de SuttaCentral ni fila gemela que lo tenga'
    return ids.pop(), 'id de SuttaCentral de la fila gemela'


#: **Read to where the unit ends** (phase 1 of docs/planes/PLAN-ediciones-sin-decir.md).
#: `link` gives the row's id, and `collate.texts` read its segments alone. Where several units
#: hang from one id (Dhs I.1–I.3 from `ds2.1.1`, 5,025 words) or the id is a subunit of the
#: VRI's (Paṭṭh I.1–I.3 from `patthana1.1`, 2,673), the edition's text ends inside the unit and
#: the notes beyond it have no Mᵉ. Measured (phase 0a, `research/precision/measure_unsaid.py`):
#: 43 units read short, 4,620 published notes past what is read, 134 ids (129,538 words) in
#: the copy and never read; 61 units linked whose link is too short for the gate. The rule is
#: the pages' (`collate._until_the_next`): from the unit's own citation to the one the next
#: unit cites, with a top derived from the unit's length — in the units that are short.
#:
#: **Only a unit read short is extended.** Mahāsaṅgīti words per base word: median 1.00, first
#: decile 0.97 (the 6,182 units where it is collated: the edition runs word for word with the
#: VRI). A unit whose linked ids bring less than `SHORT` of its base words is short: 43 of
#: them, all told above; every other unit is read as today, so that nothing else moves. (In
#: the 10 % of units where the edition brings fewer words than the VRI —it abbreviates—,
#: the lowest ratios besides those 43 are 0.81 and 0.87.) Measured on the base's words: the
#: collation's own measure of a unit takes the Thai's lines when they are longer, and 804
#: units more seemed short by it.
SHORT = 0.8
#:
#: How far to read: a quarter above the median, as the page windows take more pages than
#: theirs need (`collate.limit`): the collation trims the excess; a shortfall is read as
#: omission.
WORDS_PER_BASE = 1.25
MARGIN = 300                    # words, as the pages' two


def order(sc: str) -> tuple:
    """Order of SuttaCentral ids as they run: the letters, then each number written with the
    same width, so that `ds2.1.9` comes before `ds2.1.10` and any two ids compare."""
    m = re.match(r'^([a-z]+)(.*)$', sc or '')
    if not m:
        return (sc or '', '')
    return (m.group(1), tuple(f'{int(t):06d}' if t.isdigit() else t
                              for t in re.split(r'(\d+)', m.group(2)) if t))


@functools.lru_cache(maxsize=1)
def _in_order() -> tuple:
    """Every id of the copy, in its order."""
    return tuple(sorted(archivos(), key=order))


@functools.lru_cache(maxsize=1024)
def _words(sc: str) -> int:
    """Words of an id's text as the collation reads it (headings and closings included)."""
    return sum(len(x.split()) for _, x in _segments(sc, False, True))


def next_citation(units: list, i: int, own) -> str:
    """The id the next unit cites that is another one: where the citation of unit `i` ends
    (`''` when no later unit cites one). A unit without an id does not bound the span, and
    one citing the same id shares it."""
    for u in units[i + 1:]:
        sc = (u.get('sc') or {}).get('id')
        if sc and sc != own:
            return sc
    return ''


def limit(words: int) -> int:
    """Mahāsaṅgīti words to read past the linked id for a unit of `words` base words."""
    return int(words * WORDS_PER_BASE) + MARGIN


def following(ids: list, stop: str, needed: int) -> list:
    """The Mahāsaṅgīti ids that follow `ids` in the copy, in their order: up to `stop` (the
    next unit's citation, included: a unit ends where the next begins, as a page does), and
    while the words read past `ids` have not reached `needed`. A `stop` that does not come
    after `ids` in the copy's order is no bound (another book: the units between cite
    nothing) and only `needed` remains. Only what the copy has: an id it lacks is not
    invented."""
    last = max((order(k) for k in ids), default=None)
    if last is None:
        return []
    end = order(stop) if stop and last < order(stop) else None
    out, got = [], 0
    for k in _in_order():
        here = order(k)
        if here <= last or (end is not None and end < here):
            continue
        if got >= needed:
            break                       # the unit is covered: the rest is the next one's
        out.append(k)
        got += _words(k)
    return out


def span(u: dict, units: list, i: int, words: int) -> tuple:
    """`([ids], how)` of a table row read to where its unit ends: its `link` and, only when
    the unit is read short (`SHORT`), the ids that follow it (`following`) under the top of
    `limit` (`collate.MS_SPAN`). `words`: the unit's base words — the VRI's, which is what
    the edition is read against."""
    ids, how = link(u, units)
    if not ids or sum(_words(k) for k in ids) >= SHORT * words:
        return ids, how
    own = _cited(u, units)[0]
    more = following(ids, next_citation(units, i, own), limit(words))
    if more:
        how += f', y {len(more)} ids más hasta la cita de la unidad siguiente'
    return ids + more, how
