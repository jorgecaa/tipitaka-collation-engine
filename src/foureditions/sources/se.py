#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""se — read the Syāmaraṭṭha edition (Thai Royal Tipiṭaka) from Canonical/.

Read-only library for the 45 canonical plain-text volumes from
../tipitaka.rte. Typical usage:

    import se
    p = se.page('A I', 198)          # or se.page(20, 198)
    print(p.text)
    print(se.at('20-Anguttara-1.txt:5271-5296'))   # foureditions locator

This module implements the corpus format specified in SE-FORMAT.md.
Parsing decisions (BOM, line types, footnote grouping) follow that
specification rather than assumptions.

This edition's stable citation is (volume, page), corresponding to the
printed Syāmaraṭṭha volume and page. `foureditions` also stores a line-based
locator (`se_loc`), resolved by `at()`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.se')

import cython                     # its records are C types when compiled (`cython.cclass`)
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Iterator, Optional, Union

from foureditions.verification import corruption as _corr
from foureditions.alignment import pali_norm as pn
from foureditions.apparatus import sigla as siglas

CORPUS = project_path('Canonical')
#: errors of the digital text that the printed book does not have, each read on its scan
CORRECTIONS = project_path('editorial', 'se', 'correcciones.json')


class SEError(Exception):
    """Library usage error (missing corpus, invalid volume or reference)."""


# ---------------------------------------------------------------- volumes
# Citation siglum → file. Derived from (se_ref, se_file) pairs in
# foureditions.json and verified: each siglum identifies one file, except
# Ja, cited without a volume number, which spans two files (see parse_ref).
_SIGLUM = {
    'vin i': 1, 'vin ii': 2, 'vin iii': 3, 'vin iv': 4,
    'vin v': 5, 'vin vi': 6, 'vin vii': 7, 'vin viii': 8,
    'd i': 9, 'd ii': 10, 'd iii': 11,
    'm i': 12, 'm ii': 13, 'm iii': 14,
    's i': 15, 's ii': 16, 's iii': 17, 's iv': 18, 's v': 19,
    'a i': 20, 'a ii': 21, 'a iii': 22, 'a iv': 23, 'a v': 24,
    'khu i': 25,
    'vv': 26, 'pv': 26, 'thag': 26, 'thīg': 26, 'thig': 26,
    'nidd i': 29, 'nidd ii': 30,
    'khu vii': 31, 'khu viii': 32, 'khu ix': 33, 'bv': 33,
    'dhs i': 34, 'vibh i': 35, 'dhātuk i': 36, 'dhatuk i': 36, 'kv i': 37,
    'yam i': 38, 'yam ii': 39,
    'paṭṭh i': 40, 'paṭṭh ii': 41, 'paṭṭh iii': 42,
    'paṭṭh iv': 43, 'paṭṭh v': 44, 'paṭṭh vi': 45,
}
# Ja is cited without a volume number and spans two files, both starting at
# page 1: the reference alone cannot distinguish them.
_AMBIGUOUS_SIGLA = {'ja': (27, 28)}

# Distribution by piṭaka, following SE-FORMAT.md §1.
_PITAKA = {**{n: 'Vinaya' for n in range(1, 9)},
           **{n: 'Sutta' for n in range(9, 34)},
           **{n: 'Abhidhamma' for n in range(34, 46)}}

@cython.cclass
@dataclass(frozen=True)
class Volume:
    number: int
    filename: str
    title: str
    pitaka: str
    last_page: int
    first_page: int = 1

    @property
    def path(self) -> str:
        return os.path.join(CORPUS, self.filename)

    def __str__(self) -> str:
        return f'{self.number:02d} {self.title} ({self.pitaka}), pp. 1–{self.last_page}'


def _filenames() -> list[str]:
    if not os.path.isdir(CORPUS):
        raise SEError(
            f'no encuentro el corpus en {CORPUS}. Cópialo con '
            f'`cp -r ../tipitaka.rte/Canonical .`')
    return sorted(f for f in os.listdir(CORPUS) if f.endswith('.txt'))


def _title(filename: str) -> str:
    return re.sub(r'^\d+-|\.txt$', '', filename).replace('-', ' ')


@lru_cache(maxsize=None)
def volumes() -> tuple[Volume, ...]:
    """The 45 canonical volumes, in order."""
    out = []
    for f in _filenames():
        n = int(f.split('-')[0])
        out.append(Volume(n, f, _title(f), _PITAKA.get(n, ''), _last_page(f)))
    return tuple(out)


def volume(ref: Union[int, str]) -> Volume:
    """A volume by number (20), filename or citation siglum ('A I')."""
    if isinstance(ref, int):
        n = ref
    else:
        s = str(ref).strip()
        if s.endswith('.txt'):
            n = int(s.split('-')[0])
        else:
            key = s.lower()
            if key in _AMBIGUOUS_SIGLA:
                raise SEError(f'{ref!r} abarca los volúmenes {_AMBIGUOUS_SIGLA[key]}: '
                              f'indica cuál')
            if key not in _SIGLUM:
                raise SEError(f'no conozco el volumen {ref!r}; prueba con se.volumes()')
            n = _SIGLUM[key]
    for v in volumes():
        if v.number == n:
            return v
    raise SEError(f'el volumen {n} no existe en el corpus')


# ---------------------------------------------------------------- reading
_PAGE_RE = re.compile(r'^page number: (\d+)$')
_SEPARATOR_REGEX = re.compile(r'^-{3,}$')
# ------------------------------------------------- the Thai apparatus
# Sigla used by the Syāmaraṭṭha to cite variant readings. **This glossary
# belongs to THIS edition and does not apply to others.** This is a concrete
# distinction: `yu.` denotes the PTS here but does not even exist there, and
# `po.` occurs in none of the other three apparatuses. Mixing them is an actual error.
#
# The former example —"`ka.` means Burmese manuscript there and Cambodian
# here"— was false, specifically in its claim about this edition: **`ka.` means
# the same in both: some Burmese manuscripts** (Jorge, 2026-08-12; this
# module's former statement about `ka.` is incorrect and disregarded). Cambodian
# is `kaṁ.`/`kaṃ.`, a different siglum. The rule remains valid; its former
# illustration does not.
#
# `po.` is NOT a physical medium —the gloss said "old palm leaf", as does
# `SE-FORMAT.md §125`, the source of the error— but a **reading category**:
# `porāṇapāṭha`, "an old, former reading" (CPD s.v. *porāṇa*,
# °-pāṭha; Jorge, 2026-08-12). SE-FORMAT.md remains unchanged: it is a copy of
# the source project's specification, recording what that specification
# says, including its defect.
#
# The measured distribution of 2,378 occurrences confirms this and rules out
# the other possible interpretation —editorial conjecture—: 1,318 of
# them share a reading with another witness (`ma.` 623, `ma.`+`yu.` 411, `yu.`
# 271, `sī.` 12). Burmese manuscripts and the PTS do not jointly attest an
# editorial conjecture; they can attest an old reading, precisely what they
# may have preserved. The remaining 1,060 are readings attributed to it alone.
#
# The siglum pattern and macron spellings come from `utils/aparatus.py`
# in the source project (`../tipitaka.rte`), which already handled them and
# the collision between `i.` and the Roman numeral in `(pts. vin i, 1)`.
SIGLAS = {
    'ma':  'Maramma: tradición manuscrita birmana',
    'yu':  'Yuropa: lectura de la edición europea, la PTS',
    'po':  'Porāṇapāṭha: la lectura antigua, atestiguada',
    'sī':  'Sīhaḷa: tradición manuscrita cingalesa',
    'rā':  'Rāmañña: tradición mon',
    'ka':  'Katthaci Marammapotthake: algunos manuscritos birmanos',
    'kaṁ': 'Kambūja: tradición manuscrita camboyana',
    'kaṃ': 'Kambūja: tradición manuscrita camboyana',
    'cha': 'Chaṭṭhasaṅgīti: la edición del Concilio Sexto',
    'i':   'lectura de la edición inglesa',
    'syā': 'Syāmaraṭṭha: la propia base, que casi nunca se cita a sí misma',
}

# Of these, **only `yu.` names an edition held by this project**: it makes
# 14,112 statements across the 45 volumes, fourteen times the Burmese
# apparatus's count. The others are manuscript traditions.
#
# `cha.` would be our Burmese base, but **it is absent from the canon**:
# of its 22,191 occurrences in the source corpus, 22,190 are in commentaries
# and one in the canon. Chronology explains this —the Syāmaraṭṭha was printed
# in 1925–28, whereas the Sixth Council met in 1954–56, so it could not cite
# that council—; likewise `i.`: 7,719 occurrences, all outside the canon. This
# project does not use commentaries, so neither is useful here.
EDITION = {'yu': 'pts'}

# --------------------------------------------- each entry's philological siglum
# Formatting rules in `siglas.py` are shared by all four editions; this table
# belongs to this edition. Seven of the eleven entries name a witness; the
# other four are central to this glossary, not incidental:
#
# · `po.` (2,378) is `-p`, a SUFFIX: the attested old reading. It identifies
#   the kind of reading, not its witness, so it receives no letter. Alone,
#   the edition itself reports it (`Sᵉ-p`, 1,060 cases); with other sigla,
#   it qualifies those witnesses (`SᵉBᵐˢ-p`, 1,318).
# · `i.` (0 in the canon) receives NO siglum: if it denotes the European edition,
#   it duplicates `yu.`, and no canonical case exists for checking this.
# · `syā.` is the base itself, which almost never cites itself.
#
# `rā.` is simply **`M`** (Jorge, 2026-08-12): a handful of
# Mon manuscripts from one tradition; without a second Mon witness
# to distinguish, no additional code is needed.
#
# And `kaṁ.`/`kaṃ.` denotes **the Cambodian edition**, not a manuscript
# tradition as the former gloss claimed, although it never occurs in the canon.
SIGLUM = {
    'cha': ('B', '',   True,  'Chaṭṭhasaṅgāyana: la edición del Concilio Sexto'),
    'yu':  ('E', '',   True,  'Pali Text Society'),
    'kaṁ': ('K', '',   True,  'Kambūja: la edición camboyana'),
    'kaṃ': ('K', '',   True,  'Kambūja: la edición camboyana'),
    'syā': ('S', '',   True,  'Syāmaraṭṭha: la edición tailandesa'),
    'ma':  ('B', 'ms', False, 'Tradición manuscrita birmana'),
    # Same siglum and meaning as in the VRI apparatus: this module's former
    # gloss —"unspecified manuscript witness"— is incorrect
    # (Jorge, 2026-08-12); the Syāmaraṭṭha copied it from the Burmese.
    'ka':  ('B', 'k',  False, 'Algunos manuscritos birmanos (katthaci)'),
    'sī':  ('C', 'ms', False, 'Tradición manuscrita cingalesa'),
    'rā':  ('M', '',   False, 'Manuscritos mon (Rāmañña)'),
}

# `po.` is not a witness: it adds the suffix `-p` to whoever has that reading.
PORANA = 'po'


def visual_siglum(siglum: str, suffix: str = ''):
    """`'ma'` → `('Bᵐˢ', 'Tradición manuscrita birmana', 'Birmania')`.

    None for entries that do not name a witness: `po.` (a suffix), `ka.`
    (conflicting gloss), `i.` (no canonical occurrence).
    """
    return siglas.visual(SIGLUM, siglum, suffix)


def note_siglum(group) -> tuple:
    """The formatted sigla of an apparatus group, with `-p` applied.

    ('sī', 'ma', 'yu') → ('Cᵐˢ', 'Bᵐˢ', 'Eᵉ')
    ('po', 'ma')       → ('Bᵐˢ-p',)          the old reading, per the Burmese
    ('po',)            → ('Sᵉ-p',)           the old reading, per the edition itself

    `porāṇa` qualifies the accompanying witnesses because the note asserts
    that those witnesses have the old reading. Alone, it is reported by the
    edition itself, the only remaining source supporting it.
    """
    crudas = [s for s in group if s != PORANA]
    antigua = PORANA in group
    if antigua and not crudas:
        crudas = ['syā']
    out = []
    for s in crudas:
        v = visual_siglum(s, 'por' if antigua else '')
        if v:
            out.append(v[0])
    return tuple(out)

_CALL_RE = re.compile(r'(?:(?<=\s)|^)(\d+(?:-\d+)*)-(?!\d)')
# (pts. d i, 2) and the nested Paṭṭhāna form: (pts. pat (dkp), 100)
_PTS_REF_RE = re.compile(r'\(pts\.\s*[a-z]+(?:\s*\([a-z]+\))?(?:\s+[ivxl]+)?,\s*\d+\)')


@lru_cache(maxsize=1)
def corrections() -> dict:
    """`{volume: {page: [correction]}}` of the approved ones (`editorial/se/correcciones.json`): what the
    digital text carries (`de`), what the book prints (`a`) and how many times in the page (`veces`)."""
    try:
        with open(CORRECTIONS, encoding='utf-8') as fh:
            rows = json.load(fh)['correcciones']
    except FileNotFoundError:
        return {}
    out: dict = {}
    for c in rows:
        if c.get('aprobada'):
            if not unicodedata.is_normalized('NFC', c['de'] + c['a']):
                raise SEError(f"corrección de {c['volumen']} {c['pagina']}: no está en NFC")
            out.setdefault(c['volumen'], {}).setdefault(c['pagina'], []).append(c)
    return out


def _corrected(filename: str, lines: tuple) -> tuple:
    """The lines with their corrections, in the text of the page and not in its notes. One that is not
    there exactly as many times as it says is not applied halfway: it complains, as in `gretil`."""
    by_page = corrections().get(int(filename.split('-')[0]))
    if not by_page:
        return lines
    out = list(lines)
    of_page: dict = {}
    page_no, in_notes = None, False
    for i, line in enumerate(lines):
        m = _PAGE_RE.match(line.strip())
        if m:
            page_no, in_notes = int(m.group(1)), False
        elif line.startswith('footnote:'):
            in_notes = True
        elif page_no in by_page and not in_notes:
            of_page.setdefault(page_no, []).append(i)
    for page_no, rows in by_page.items():
        for c in rows:
            where = of_page.get(page_no, ())
            times = sum(out[i].count(c['de']) for i in where)
            if times != c.get('veces', 1):
                raise SEError(f"la corrección de {filename} {page_no} no encaja: {c['de']!r} está {times} veces")
            for i in where:
                out[i] = out[i].replace(c['de'], c['a'])
    return tuple(out)


#: All 45 volumes at once (2026-11-01: 216 MB, 10 s to read all): collation schedules
#: the longest units first and jumps between volumes.
@lru_cache(maxsize=64)
def _raw(filename: str) -> tuple[str, ...]:
    """File lines with the BOM removed and the approved corrections put. Index 0 = line 1: a
    correction stays in its line, so that no locator moves."""
    path = os.path.join(CORPUS, filename)
    if not os.path.exists(path):
        raise SEError(f'no encuentro {path}')
    with open(path, encoding='utf-8-sig') as fh:
        return _corrected(filename, tuple(fh.read().split('\n')))


def _last_page(filename: str) -> int:
    last = 0
    for line in _raw(filename):
        m = _PAGE_RE.match(line.strip())
        if m:
            last = int(m.group(1))
    return last


_SIGLUM_REGEX = re.compile(r'(?<![a-zāīūṁṃṭḍṇñṅḷ])(' +
                       '|'.join(sorted(SIGLAS, key=len, reverse=True)) + r')\.')
_ENTRY_REGEX = re.compile(r'(?:(?<=\s)|^)(\d+(?:-\d+)?)\s+')


def parse_note(line: str) -> tuple:
    """Parse a `footnote:` line into entries: ((number, ((reading, sigla),…)),…).

    A line can contain several entries —"2 ma. yu. nibbuyhāmi. 3 sī.
    samanuññāto." contains two— and **sigla within an entry do not occur only
    at the start**: "1 yu. yadā svāhaṁ āvuso āyūhāmi. ma. yadāhaṁ āyūhāmi."
    has two groups, each followed by its reading. Counting only sigla next
    to the number omits half the apparatus; it took three counts to see this.

    Text after a siglum group and before the next siglum or end is its
    reading. Without a glossary siglum, leave the entry uninterpreted:
    some notes are editorial prose ("…tipi pāṭho dissati", "the reading…
    is also found"), not variants; treating them as readings would invent data.
    """
    out = []
    cuts = [(m.start(), m.group(1)) for m in _ENTRY_REGEX.finditer(line or '')]
    if not cuts:
        cuts = [(0, '')]
    for k, (start, num) in enumerate(cuts):
        end = cuts[k + 1][0] if k + 1 < len(cuts) else len(line)
        body = line[start:end]
        groups, sigla = [], []
        last = 0
        for m in _SIGLUM_REGEX.finditer(body):
            if sigla and m.start() > last:      # intervening text is the reading
                lec = body[last:m.start()].strip(' .')
                if lec:
                    groups.append((lec, tuple(sigla)))
                    sigla = []
            sigla.append(m.group(1))
            last = m.end()
        if sigla:
            lec = body[last:].strip(' .')
            if lec:
                groups.append((lec, tuple(sigla)))
        if groups:
            out.append((num, tuple(groups)))
    return tuple(out)


@cython.cclass
@dataclass(frozen=True)
class Note:
    """A Thai apparatus entry, with its location and attributed witnesses."""
    numero: str                    # footnote call number, '1' or '1-2'
    palabra: int                   # body word position of the call
    readings: tuple = ()           # ((reading, (sigla,)), …) — ALREADY normalized
    annotated: int = -1
    # **The annotated word's index in the text this module
    # returns** (Jorge, 2026-08-14). All three editions parsing their
    # apparatus provide this field with the same name and meaning, so a consumer
    # need not know that this edition attaches calls to words whereas the VRI does not.
    # `palabra` still describes what the EDITION prints —the call's position,
    # counting through the annotated word inclusively—, a different quantity that
    # therefore needs a separate field. -1 if it could not be located.

    @property
    def ediciones(self) -> tuple:
        """Readings this note attributes to an EDITION, not manuscripts."""
        return tuple((lec, tuple(EDITION[s] for s in sig if s in EDITION))
                     for lec, sig in self.readings
                     if any(s in EDITION for s in sig))

    def __str__(self) -> str:
        return f'[{self.numero} → palabra {self.palabra}] ' + '; '.join(
            f'{lec} ({" ".join(sig)})' for lec, sig in self.readings)


@cython.cclass
@dataclass(frozen=True)
class Page:
    volume: int
    page_no: int
    filename: str
    text: str
    footnotes: tuple[str, ...] = ()
    first_line: int = 0
    last_line: int = 0
    body_lines: tuple[str, ...] = field(default=(), repr=False)

    @property
    def crudo(self) -> str:
        """The body as printed by the edition, in its own notation.

        `text` already uses common notation, as required by the ground rule.
        Raw text is retained because some information exists ONLY there:
        footnote calls (`āyūhāmi 1-`), passage numbers (`[492]`) and embedded
        PTS citations —12,784 in the corpus, the independent witness used by
        `test_alignment` to check alignment—. These belong to the edition's
        apparatus, not its Pāli text, and therefore do not travel in `text`;
        they are still the edition's data and the module must expose them.
        """
        return ' '.join(self.body_lines)

    def __str__(self) -> str:
        return f'{self.filename} p.{self.page_no}'

    @property
    def apparatus(self) -> tuple:
        """The page apparatus: each note with its location and readings.

        Unlike Burmese XML, the position need not be inferred: the edition
        marks it in the body with a call —`āyūhāmi 1-`— and gives the note
        the same number. Count words up to the call, excluding the call
        itself, which is not text.

        A call without its note, or vice versa, is silently omitted: these
        are the orphans and ghosts separately inventoried by the source
        project, and deciding their treatment is outside this module's scope.
        """
        raw = ' '.join(self.body_lines)
        toks = raw.split()
        where = {}
        for k, tok in enumerate(toks):
            m = _CALL_RE.fullmatch(tok)
            if m and m.group(1) not in where:
                # **Position uses coordinates of the text this module
                # RETURNS**, already in common notation, rather than raw coordinates. This
                # matters: normalization removes not just the call but also
                # passage numbers `[492]` and citations `(pts. …)`, which count as words
                # in the raw text. Returning text in one coordinate system and
                # positions in another is the trap documented three times in this
                # project — and it would cause no error here:
                # the note would simply point to the adjacent word.
                where[m.group(1)] = len(
                    pn.normalize(' '.join(toks[:k]), 'se',
                                 fold_case=False).split())
        out = []
        for line in self.footnotes:
            for num, readings in parse_note(line):
                if num in where:
                    ls = _readings(readings)
                    if ls:
                        out.append(Note(num, where[num], ls,
                                        max(0, where[num] - 1)))
        return tuple(out)


def _readings(lecturas: tuple) -> tuple:
    """A note's readings, **already in common notation**.

    None leaves in the edition's own notation: this is the ground rule's
    most important case, because comparing a raw reading against a converted
    lemma puts the two halves of an entry in different notations —here,
    `nājjhagamaṁ` against base `nājjhagamaṃ`— without raising an error,
    merely producing a false result.

    Anything rejected by `pali_norm.lectura` IS NOT A READING and is dropped:
    these are embedded citations misparsed as variants —`(pts. a i, 104)`
    with siglum `ma.`—, reduced to nothing by normalization. Returning empty
    readings would assert that the witness lacks the reading, the opposite
    of the note's statement. There are 2 out of 303 in one complete volume.
    """
    out = []
    for lec, sg in lecturas:
        try:
            out.append((pn.lectura(lec, 'se'), sg))
        except ValueError:
            continue                   # not a reading
    return tuple(out)


@lru_cache(maxsize=64)
def _note_goes_on(filename: str) -> frozenset:
    """Lines (0-based) after the first `footnote:` of a page that are not one: they go on with the note before, and
    the source does not mark them. Every place that has them was read (2026-12-28: 82 after the last note, 17 between
    two), and in none are they text: the sentence of the page goes on in the next one. In Vin IV.6 the note on
    `tatiyasāratthadīpanī` was given as a reading."""
    out, seen = set(), False
    for i, raw in enumerate(_raw(filename)):
        s = raw.strip()
        if _PAGE_RE.match(s):
            seen = False
        elif s.startswith('footnote:'):
            seen = True
        elif seen and s and not _SEPARATOR_REGEX.match(s):
            out.add(i)
    return frozenset(out)


def _parse(filename: str) -> dict[int, Page]:
    """Split a volume into pages, from each `page number:` line to the next.
    The first note closes the text of the page: what comes after it is notes (`_note_goes_on`)."""
    n = int(filename.split('-')[0])
    out: dict[int, Page] = {}
    num = None
    body: list[str] = []
    notes: list[str] = []
    start = 0

    def cerrar(end: int):
        if num is not None:
            # **Text leaves in common notation, not the edition's own notation**
            # (Jorge, 2026-08-13). Ground rule: only the module always knows
            # the notation of its own text; once that text is passed on,
            # its provenance is no longer readily available.
            # `fold_case=False` is deliberate: normalize NOTATION at the boundary,
            # not case or punctuation — case belongs to the printed text
            # and must be preserved for anyone composing an edition.
            # Raw text remains in `body_lines`, used by
            # `apparatus` to locate notes through their calls.
            _text = pn.normalize(' '.join(body).strip(), 'se',
                                  fold_case=False)
            _corr.declare(_text, 'se')      # before passing through normalization
            out[num] = Page(n, num, filename, _text,
                            tuple(notes), start, end, tuple(body))

    goes_on = _note_goes_on(filename)
    for i, raw in enumerate(_raw(filename), start=1):
        s = raw.strip()
        m = _PAGE_RE.match(s)
        if m:
            cerrar(i - 1)
            num, body, notes, start = int(m.group(1)), [], [], i
        elif num is None:
            continue
        elif s.startswith('footnote:'):
            notes.append(s[len('footnote:'):].strip())
        elif i - 1 in goes_on:
            notes[-1] += ' ' + s
        elif s and not _SEPARATOR_REGEX.match(s):
            body.append(s)
    cerrar(len(_raw(filename)))
    return out


@lru_cache(maxsize=64)
def _pages(filename: str) -> dict[int, Page]:
    return _parse(filename)


def page(vol: Union[int, str], page_no: int) -> Optional[Page]:
    """A page with its text and apparatus, or None if absent."""
    v = volume(vol)
    return _pages(v.filename).get(page_no)


def pages(vol: Union[int, str], first: Optional[int] = None,
          last: Optional[int] = None) -> Iterator[Page]:
    """Iterate a volume's pages in order, optionally bounded."""
    v = volume(vol)
    ps = _pages(v.filename)
    lo = 1 if first is None else first
    hi = v.last_page if last is None else last
    for n in range(lo, hi + 1):
        if n in ps:
            yield ps[n]


def text(vol: Union[int, str], first: Optional[int] = None,
         last: Optional[int] = None) -> str:
    """Continuous text of a volume or page range, in common notation
    —like all text returned here, with no alternative notation available.
    """
    return '\n'.join(p.text for p in pages(vol, first, last) if p.text)


def _body_of(location: str, keep_markup: bool = True) -> str:
    """A locator's body **in the edition's own notation**.

    The line-based counterpart of `Page.crudo`, used internally by this
    module. Not public; no flag exposes it through `at()` —variant analysis
    does not need these marks (Jorge, 2026-08-14)—. Used by `pali_norm.document`,
    which is the notation converter, not a Pāli consumer, and exists precisely
    to inspect both versions together.
    """
    fichero, _, spec = location.partition(':')
    if not spec:
        raise SEError(f'localizador sin líneas: {location!r}')
    lo, _, hi = spec.partition('-')
    doc = _raw(fichero)
    span = doc[int(lo) - 1:int(hi or lo)]
    goes_on = _note_goes_on(fichero)
    body = [l.strip() for i, l in enumerate(span, start=int(lo) - 1)
              if i not in goes_on and not l.startswith(('footnote:', 'page number:')) and l.strip()
              and not _SEPARATOR_REGEX.match(l.strip())]
    t = ' '.join(body).strip()
    return t if keep_markup else clean(t)


def at(location: str, keep_markup: bool = True) -> str:
    """Resolve a foureditions `file:lines` locator
    ('20-Anguttara-1.txt:5271-5296') and return that span's body,
    **already in common notation**.

    Lines are 1-based and inclusive in the raw file. Discard pagination and
    apparatus lines, as `read` does in the source project; keep_markup=False
    also removes footnote calls.

    Collation requests Thai text through this entry point —the only edition
    cited by LINES rather than pages—, which remained raw when `Page.text`
    was migrated (2026-08-14). This was no deliberate exception: it returned
    passage numbers `[492]` and embedded citations as if they were Pāli.

    **Raw text cannot be requested here** (Jorge, 2026-08-14): variant
    analysis does not need those marks. The necessary raw information
    —PTS citations embedded in the print— is now requested through
    `pts_citations()`, which returns DATA without requiring consumers to
    extract it from text.
    """
    return pn.normalize(_body_of(location, keep_markup), 'se', fold_case=False)


def lines_of(location: str) -> tuple[str, ...]:
    """A locator's raw lines, unfiltered; of the source only the approved corrections change."""
    fichero, _, spec = location.partition(':')
    lo, _, hi = spec.partition('-')
    return _raw(fichero)[int(lo) - 1:int(hi or lo)]


# ---------------------------------------------------------------- marks
def clean(text: str) -> str:
    """Remove footnote calls ('gatā2-' → 'gatā'), which are layout marks.

    Leave `[N]` unchanged: these passage numbers locate the text itself.
    Likewise retain `(pts. …)` references, which carry information. Use
    `strip_pts_refs` to remove those references.
    """
    return re.sub(r'\s{2,}', ' ', _CALL_RE.sub(' ', text or '')).strip()


def strip_pts_refs(text: str) -> str:
    """Remove PTS cross-references, including the nested Paṭṭhāna form
    `(pts. pat (dkp), 100)`, incorrectly split by `\\(pts\\.[^)]*\\)`."""
    return re.sub(r'\s{2,}', ' ', _PTS_REF_RE.sub('', text or '')).strip()


def pts_refs(text: str) -> list[str]:
    """PTS references embedded in the text."""
    return _PTS_REF_RE.findall(text or '')


def pts_citations(loc_o_pagina) -> list[str]:
    """PTS citations PRINTED within this edition's text.

    There are 12,784 in the corpus, inserted by the Thai editor in the
    print, not by this project. This makes them the independent witness
    used by `test_alignment` to check that two locators refer to the same
    passage. Agreement between two distinct provenances is informative;
    repetition of one provenance would not be.

    **These belong to the edition's apparatus, not its Pāli text**, so they
    do not travel in `text`. This entry point exposes them as data without
    requiring consumers to extract them from raw text (Jorge, 2026-08-14).

    Accept a locator (`'10-Digha-2.txt:7723-8400'`) or a `Page`.
    """
    if isinstance(loc_o_pagina, Page):
        return pts_refs(loc_o_pagina.crudo)
    fichero, _, spec = str(loc_o_pagina).partition(':')
    if not spec:
        raise SEError(f'localizador sin líneas: {loc_o_pagina!r}')
    lo, _, hi = spec.partition('-')
    return pts_refs(' '.join(_raw(fichero)[int(lo) - 1:int(hi or lo)]))


def placed_pts_citations(location: str, words: int = 10) -> list:
    """PTS citations in a span, each with the first words following it.

    `[(citation, text)]` in reading order; text is already normalized (as in
    `at`), without footnote calls or other citations. Used to locate a citation
    in another edition: it is printed just before its verse or passage."""
    out = []
    lines = lines_of(location)
    for i, line in enumerate(lines):
        for m in _PTS_REF_RE.finditer(line):
            rest = line[m.end():] + ' ' + ' '.join(lines[i + 1:i + 4])
            rest = strip_pts_refs(clean(rest))
            t = pn.normalize(rest, 'se', fold_case=False)
            out.append((m.group(0), ' '.join(t.split()[:words])))
    return out


def calls(page_or_text: Union[Page, str]) -> list[int]:
    """Footnote numbers called in the body, in reading order, with ranges
    expanded ('3-4-5-' calls notes 3, 4 and 5)."""
    # From RAW text: calls use the edition's notation and are absent from `text`.
    t = page_or_text.crudo if isinstance(page_or_text, Page) else page_or_text
    out: list[int] = []
    for m in _CALL_RE.finditer(t or ''):
        parts = [int(x) for x in m.group(1).split('-')]
        out.extend(range(parts[0], parts[-1] + 1))
    return out


# ---------------------------------------------------------------- search
@cython.cclass
@dataclass(frozen=True)
class Hit:
    volume: int
    page_no: int
    filename: str
    line: str


def search(pattern: str, vol: Union[int, str, None] = None, limit: int = 50,
           regex: bool = False) -> list[Hit]:
    """Search body text. The default is a literal substring; regex=True
    compiles the pattern as a regular expression.

    No index: scans the corpus (45 files, 28 MB), so the first call takes a
    couple of seconds; subsequent calls use the cache.
    """
    rx = re.compile(pattern if regex else re.escape(pattern))
    vols = [volume(vol)] if vol is not None else list(volumes())
    out: list[Hit] = []
    for v in vols:
        for p in pages(v.number):
            for line in p.body_lines:
                if rx.search(line):
                    out.append(Hit(v.number, p.page_no, v.filename, line))
                    if len(out) >= limit:
                        return out
    return out


# ---------------------------------------------------------------- references
_REF_RE = re.compile(r'^\s*(?:\(Se\)\s*)?'
                     r'([A-Za-zĀ-ſṁṅñṭḍṇḷ]+)\s*'
                     r'(?:([IVXLivxl]+)\s+)?'
                     r'(\d+)?', re.UNICODE)


@cython.cclass
@dataclass(frozen=True)
class Ref:
    raw: str
    siglum: str
    kind: str                      # 'page' | 'ambiguous' | 'unknown'
    volume: Optional[int] = None
    page_no: Optional[int] = None
    candidates: tuple[int, ...] = ()

    @property
    def resolvable(self) -> bool:
        return self.kind == 'page' and self.volume is not None and self.page_no is not None


def parse_ref(ref: str) -> Ref:
    """Parse a foureditions Se reference ('(Se) A I 198').

    `kind` indicates how it can be used:
      'page'      volume and page can be located (use page_for_ref)
      'ambiguous' the siglum covers several volumes and the reference does
                  not distinguish them: Ja is cited without a volume number
                  and spans two files, both paginated from 1.
                  Possible volumes are in `candidates`.
      'unknown'   unrecognized siglum
    """
    m = _REF_RE.match(ref or '')
    if not m:
        return Ref(ref, '', 'unknown')
    sig, vol, num = m.group(1), m.group(2), m.group(3)
    key = f'{sig} {vol}'.strip().lower() if vol else sig.lower()
    n = int(num) if num else None

    if sig.lower() in _AMBIGUOUS_SIGLA:
        return Ref(ref, sig, 'ambiguous', page_no=n,
                   candidates=_AMBIGUOUS_SIGLA[sig.lower()])
    if key in _SIGLUM:
        return Ref(ref, sig, 'page', _SIGLUM[key], n)
    return Ref(ref, sig, 'unknown', page_no=n)


def page_for_ref(ref: str) -> Optional[Page]:
    """The page identified by a Se reference, or None if the reference does
    not identify a unique page (see parse_ref) or that page is absent."""
    r = parse_ref(ref)
    return page(r.volume, r.page_no) if r.resolvable else None


def _run_as_main():
    import sys
    args = sys.argv[1:]
    if not args:
        for v in volumes():
            print(f'{v}')
    elif ':' in args[0]:
        print(at(args[0]))
    else:
        p = page_for_ref(' '.join(args))
        if p is None:
            r = parse_ref(' '.join(args))
            print(f'no resoluble: {r.raw!r} → {r.kind}'
                  + (f' {r.candidates}' if r.candidates else ''))
        else:
            print(f'── {p} ──\n{p.text}')
            if p.footnotes:
                print('\n[aparato]\n' + '\n'.join(p.footnotes))


if __name__ == '__main__':
    _run_as_main()
