#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""vri — read the VRI edition (Burmese CST) from its XML.

Read-only library for `vri-xml/`, the 61 Tipiṭaka files published by the
Vipassana Research Institute (links to `fuentes/vri/romn/`, its repository submodule:
see `VRI.md`). Typical usage:

    import vri
    p = vri.at('s0201m:1')          # the foureditions cst_ref
    print(p.text)
    print(vri.page('s0201m', '1.0001', ed='M').text)   # printed Burmese page

Mūla only: `.att.xml` (aṭṭhakathā), `.tik.xml` (ṭīkā), `.nrf.xml` and
Visuddhimagga (`e01*`) are excluded — they are not Tipiṭaka.

The XML is TEI.2 **in UTF-16 with CRLF**: reading it as UTF-8 yields garbage.
This module opens it correctly; no other module should open it.

Four paginations coexist in the same text, marked by `<pb ed="…">`:
M = printed Burmese, V = VRI, P = PTS, T = Thai. These correspond to the
four foureditions `page_*` columns.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.vri')

import cython                     # its records are C types when compiled (`cython.cclass`)
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Iterator, Optional
from xml.etree import ElementTree

from foureditions.verification import corruption as _corr
from foureditions.alignment import pali_norm as pn
from foureditions.apparatus import sigla as siglas

CORPUS = project_path('vri-xml')

EDITIONS = {'M': 'birmana impresa', 'V': 'VRI', 'P': 'PTS', 'T': 'tailandesa'}
PITAKA = {'vin': 'Vinaya', 's': 'Sutta', 'abh': 'Abhidhamma'}

# ------------------------------------------------- the VRI apparatus
# Sigla used by the VRI to cite variant readings. Glossary supplied by Jorge
# on 2026-08-11; **it belongs to THIS edition and does not apply to others**,
# which have their own — in the Thai apparatus `yu.` is the PTS, whereas that
# siglum does not even occur in the Burmese apparatus. Mixing them is the error to avoid.
SIGLAS = {
    'pī':  'Pāli Text Society: lectura de la edición PTS en caracteres romanos',
    'sī':  'Sīhaḷa: tradición manuscrita de Sri Lanka',
    'syā': 'Syāmaraṭṭha: tradición manuscrita de Tailandia/Siam',
    'ma':  'Maramma: tradición manuscrita birmana',
    'kaṃ': 'Kambūja: la edición camboyana',
    'kam': 'Kambūja: la edición camboyana',
    'ka':  'Katthaci Marammapotthake: algunos manuscritos birmanos',
}

# **Two of the seven name a printed edition**: `pī.` the PTS and `kaṃ.` the
# Cambodian edition (Jorge, 2026-08-12; formerly this said only `pī.`, and that
# `kaṃ.` was a manuscript tradition — 1,824 misclassified notes). The others are
# MANUSCRIPT traditions; confusing them with modern editions invalidated
# my first measurement: `sī.` is not Buddha Jayanti, nor is
# `syā.` the printed Syāmaraṭṭha, however much the latter descends from the former.
#
# `ka.` is not "an unspecified manuscript" but **Katthaci Marammapotthake**, "in
# some Burmese manuscripts" (Jorge, 2026-08-12). The apparatus distribution
# supports this: `ka.` occurs 6,231 times and `ma.` —the Burmese tradition
# cited as external— only 46. A Burmese edition does not cite Burmese manuscripts
# as an external witness; it refers to its own. This reverses the former gloss
# and affects all 6,231 occurrences.
#
# Note: `EDITION` is unchanged. It identifies sigla referring to texts THIS
# project holds; we do not hold the Cambodian edition. Being a printed edition
# and being available here are different properties.
#
# Buddha Jayanti never occurs, for a reason: it is considerably more recent
# than the apparatus that would cite it.
EDITION = {'pī': 'pts'}

# --------------------------------------------- each entry's philological siglum
# Formatting rules in `siglas.py` are shared by all four editions; this table
# belongs solely to this edition. Six of seven entries name a witness; none
# names the Burmese national edition because **this IS that edition** and does not cite itself.
#
# `sī.` and `syā.` are the Sinhala and Siamese MANUSCRIPT traditions, not the
# printed Buddha Jayanti or Syāmaraṭṭha, however much the latter descends from
# the former: hence `Cᵐˢ` and `Sᵐˢ`, never `Cᵉ` or `Sᵉ`. Confusing them
# invalidated the first measurement of this apparatus.
#
# Notation resolves what raw sigla cannot: `syā.` is `Sᵐˢ` here but
# `Sᵉ` in the Thai apparatus —there it denotes the edition itself—, so the same
# raw spelling yields a different siglum according to its source, exactly
# as required.
SIGLUM = {
    'pī':  ('E', '',   True,  'Pali Text Society'),
    'kaṃ': ('K', '',   True,  'Kambūja: la edición camboyana'),
    'kam': ('K', '',   True,  'Kambūja: la edición camboyana'),
    'ma':  ('B', 'ms', False, 'Tradición manuscrita birmana'),
    'ka':  ('B', 'k',  False, 'Algunos manuscritos birmanos (katthaci)'),
    'sī':  ('C', 'ms', False, 'Tradición manuscrita cingalesa'),
    'syā': ('S', 'ms', False, 'Tradición manuscrita siamesa'),
}


def visual_siglum(siglum: str, suffix: str = ''):
    """`'ka'` → `('Bᵏ', 'Algunos manuscritos birmanos (katthaci)', 'Birmania')`.

    None for entries that do not name a witness. `sufijo='com'`/`'sub'` formats
    the commentary or subcommentary of that same witness (`Bᵏ-a`).
    """
    return siglas.visual(SIGLUM, siglum, suffix)


NIKAYA = {'s01': 'Dīgha', 's02': 'Majjhima', 's03': 'Saṃyutta',
          's04': 'Aṅguttara', 's05': 'Khuddaka'}


class VRIError(Exception):
    """Library usage error (missing corpus, invalid file or reference)."""


# ---------------------------------------------------------------- files
@cython.cclass
@dataclass(frozen=True)
class File:
    name: str                      # 's0201m', as cited by foureditions
    filename: str                  # 's0201m.mul.xml'
    pitaka: str
    nikaya: str
    title: str

    @property
    def path(self) -> str:
        return os.path.join(CORPUS, self.filename)

    def __str__(self) -> str:
        sub = f' · {self.nikaya}' if self.nikaya else ''
        return f'{self.name}  {self.title} ({self.pitaka}{sub})'


#: `.mul.xml` is mūla; `.nrf.xml` is accepted only for two Khuddaka books published by the VRI
#: with that suffix (Milindapañha `s0518m` and Peṭakopadesa `s0520m`). Other `.nrf` files are ṭīkā.
_SUFFIXES = ('.mul.xml', 'm.nrf.xml')


def _name(fn: str) -> str:
    return fn[:-len('.nrf.xml')] if fn.endswith('.nrf.xml') else fn[:-len('.mul.xml')]


def _names() -> list[str]:
    if not os.path.isdir(CORPUS):
        raise VRIError(f'no encuentro el corpus en {CORPUS}; trae el submódulo de la VRI: `sh fuentes/prepara.sh`')
    names = sorted(f for f in os.listdir(CORPUS) if f.endswith(_SUFFIXES))
    if names and not os.path.exists(os.path.join(CORPUS, names[0])):
        # files link to the `fuentes/vri` submodule: without it, the links have no targets
        raise VRIError('falta el submódulo de la VRI (fuentes/vri): `sh fuentes/prepara.sh`')
    return names


@lru_cache(maxsize=None)
def files() -> tuple[File, ...]:
    """The 61 Tipiṭaka files, in order."""
    out = []
    for fn in _names():
        name = _name(fn)
        pref = 'vin' if name.startswith('vin') else ('abh' if name.startswith('abh') else 's')
        out.append(File(name, fn, PITAKA[pref], NIKAYA.get(name[:3], ''),
                        _title(fn)))
    return tuple(out)


def file(name: str) -> File:
    """A file by name ('s0201m'), with or without its extension."""
    n = name.strip()
    n = _name(n) if n.endswith(('.mul.xml', '.nrf.xml')) else n
    for f in files():
        if f.name == n:
            return f
    raise VRIError(f'no conozco el fichero {name!r}; prueba con vri.files()')


# ---------------------------------------------------------------- reading
def crudo(name: str) -> str:
    """File text as stored on disk (decoded from UTF-16), with page marks
    and tags: for consumers needing file positions, such as `referencias`.
    Normally, read by paragraph rather than through this entry point."""
    with open(os.path.join(CORPUS, file(name).filename), encoding='utf-16') as fh:
        return fh.read()


@lru_cache(maxsize=4)
def _tree(filename: str) -> ElementTree.Element:
    path = os.path.join(CORPUS, filename)
    if not os.path.exists(path):
        raise VRIError(f'no encuentro {path}')
    with open(path, encoding='utf-16') as fh:      # UTF-16 with BOM: leave unchanged
        return ElementTree.fromstring(fh.read())


def _title(filename: str) -> str:
    body = _tree(filename).find('.//body')
    for el in body.iter():
        if el.tag in ('head', 'p') and el.get('rend') in ('book', 'nikaya'):
            t = ''.join(el.itertext()).strip()
            if t:
                return t
    return ''


_READING = re.compile(r'([^(),;]+?)\s*\(([^)]*)\)')


def parse_note(text: str) -> tuple:
    """"abbuyheyya (sī.), abbhūṇheyya (syā. kaṃ.)" → ((reading, (sigla,)), …).

    A note can contain several readings, each with supporting sigla. Collect
    only glossary sigla: anything absent from the glossary is left
    uninterpreted —some notes are editorial prose, not variants—; omission
    is preferable to inventing a meaning.
    """
    out = []
    for m in _READING.finditer(text or ''):
        crudas = (x.strip().strip('.') for x in re.split(r'[,\s]+', m.group(2)))
        sigla = tuple(s for s in crudas if s in SIGLAS)
        reading = m.group(1).strip()
        if sigla and reading:
            out.append((reading, sigla))
    return tuple(out)


# How far to search backwards for the word discussed by a note, and the
# required similarity. Both are measured, not round-number choices: across
# 146 notes, the word lies between the call and seven positions earlier;
# below 0.6 similarity, 14 notes have no plausible match and are returned
# unlocated rather than assigned an arbitrary word.
NOTE_WINDOW = 8
NOTE_SIMILARITY = 0.6

_BORDER = '.,;:’‘“”–—()[]!?«»\'"'


def place_note(words: list, call: int, lecturas: tuple,
               window: int = NOTE_WINDOW,
               threshold: float = NOTE_SIMILARITY):
    """The word discussed by a VRI note: its index, or None.

    `llamada` is `Nota.palabra`, a count through the call INCLUSIVELY,
    not an index. The VRI does not attach calls to their annotated words;
    search backwards for the word most similar to the stated reading.

    **Return None rather than guess.** A printed apparatus makes a claim;
    a note attached to the wrong word is indistinguishable from a correct
    note, the failure documented as most costly in this project.

    Break ties in favor of the word nearest the call, where the edition
    places it in 70.5 % of cases.
    """
    if not lecturas or not words:
        return None
    forms = []
    for lec, _sig in lecturas:
        for w in (lec or '').split():
            forms.append(w.strip(_BORDER).lower())
    forms = [f for f in forms if f]
    if not forms:
        return None
    end = min(len(words) - 1, call - 1)
    best, where = 0.0, None
    for j in range(end, max(-1, end - window), -1):
        w = words[j].strip(_BORDER).lower()
        if not w:
            continue
        s = max(_similarity(w, f) for f in forms)
        if s > best:                 # `>` rather than `>=`: ties favor the first
            best, where = s, j       # examined candidate, the nearest one
    return where if best >= threshold else None


def _similarity(a: str, b: str) -> float:
    from foureditions.alignment import sequences
    return sequences.ratio(a, b)


def _readings(lecturas: tuple) -> tuple:
    """A note's readings, **already in common notation**, as in the other two.

    Conversion changes little here —this edition supplies the target
    notation— but is still applied: recipients should never need to identify
    a reading's apparatus to know which notation it uses.
    """
    out = []
    for lec, sg in (lecturas or ()):
        try:
            out.append((pn.lectura(lec, 'vri'), sg))
        except ValueError:
            continue                   # not a reading
    return tuple(out)


@cython.cclass
@dataclass(frozen=True)
class Note:
    """A VRI apparatus entry, with its location and attributed witnesses.

    **`palabra` locates the CALL; `annotated` identifies the discussed word,
    and these are different.** Buddha Jayanti attaches the call to the word
    it annotates —`vyāpādo{1}`—, directly locating it; the VRI places calls
    wherever convenient in the sentence:

        kāmā bahudukkhā bahupāyāsā, ādīnavo <note>bahūpāyāsā (sī. syā. pī.)</note> ettha

    The variant concerns `bahupāyāsā`, but the call is TWO words later.
    Measured across 146 notes: the call is at the word in 70.5 % of cases;
    otherwise, the word occurs up to seven positions earlier.

    Both quantities are deliberately stored separately. `palabra` records
    the print and remains unchanged; `annotated` is this module's inference,
    set to `None` when no nearby word resembles the stated reading —14 of
    146 cases— rather than choosing an arbitrary word.
    """
    palabra: int                   # word position of the CALL within the passage
    texto: str                     # note exactly as printed by the edition
    readings: tuple = ()           # ((reading, (sigla,)), …)
    annotated: Optional[int] = None  # zero-based index of the discussed word, or None

    @property
    def ediciones(self) -> tuple:
        """Readings this note attributes to an EDITION, not manuscripts."""
        return tuple((lec, tuple(EDITION[s] for s in sig if s in EDITION))
                     for lec, sig in self.readings
                     if any(s in EDITION for s in sig))

    def __str__(self) -> str:
        d = '' if self.annotated is None else f' → palabra {self.annotated}'
        return f'[llamada {self.palabra}{d}] {self.texto}'


@cython.cclass
@dataclass(frozen=True)
class Paragraph:
    """A numbered passage, identified by a `cst_ref` such as 's0201m:1'.

    The number labels a passage, NOT a typographic paragraph; it may span
    several `<p>` elements, including subsequent unnumbered ones. Verse is
    the extreme case: the numbered `<p>` is empty and all text lies in the
    following `<p rend="gatha…">` elements. `blocks` preserves these lines.
    """
    file: str
    number: str                    # paranum as written ('1', '352-361', '73.3')
    crudo: str                     # passage as written by the edition
    notes: tuple[str, ...] = ()
    heads: tuple[str, ...] = ()    # titles of containing divisions
    pages: dict = field(default_factory=dict)   # edition → starting 'volume.page'
    note_words: tuple[int, ...] = field(default=(), repr=False)
    # Word position in `text` of each note, parallel to `notes`. XML emits them
    # at their exact locations —within `<p>`, where the editor placed them—,
    # positions formerly discarded when storing only text. This turns a note
    # into an anchor: without it, one can only ask "does this reading occur
    # anywhere in the witness?", a question whose success rate increases
    # with witness length rather than reading accuracy.
    blocks: tuple[str, ...] = field(default=(), repr=False)
    kinds: tuple[str, ...] = field(default=(), repr=False)
    # Each block's `rend`, parallel to `blocks`: 'bodytext' is prose,
    # 'gatha1'…'gathalast' are stanza lines, 'subhead' a heading.
    # This is the VRI's own layout, preserved so it can be respected
    # during composition.

    @property
    def text(self) -> str:
        """The passage **already in common notation** (Jorge, 2026-08-14).

        This principal edition supplies the target notation, so conversion
        changes little —but not nothing: it removes doubled quotation marks
        (`‘‘bhikkhavo’’ti`) and the dash separating formula and lemma
        (`dhammā – ime dhammā`), a standalone token formerly counted as a word.
        Compliance with the ground rule depends on recipients not needing
        to know the source edition, regardless of how much its text changes.

        `fold_case=False`: normalize NOTATION at the boundary, not case or
        punctuation. `blocks` deliberately remains raw: it supplies text for
        COMPOSITION, and a printed edition needs its quotation marks.
        """
        t = pn.normalize(self.crudo, 'vri', fold_case=False)
        _corr.declare(t, 'vri')              # before normalization
        return t

    @property
    def layout(self) -> tuple:
        """Blocks with their type: [(rend, text)]."""
        return tuple(zip(self.kinds or ('bodytext',) * len(self.blocks),
                         self.blocks))

    @property
    def apparatus(self) -> tuple:
        """The passage apparatus: each note with its location and readings.

        Each note records the CALL position as printed and, separately, the
        word it discusses —different positions in this edition (see `Note`).
        """
        # Positions are counted in RAW text —where XML places its calls—
        # and returned in coordinates of this module's OUTPUT. This is
        # substantive: the dash `–` is a raw-text token removed by
        # normalization, so every note after the first dash would otherwise
        # shift one position; a note attached to the adjacent word
        # is indistinguishable from a correct note.
        crudos = self.crudo.split()
        ws = self.text.split()
        out = []
        for p, t in zip(self.note_words or (0,) * len(self.notes), self.notes):
            lec = parse_note(t)
            q = len(pn.normalize(' '.join(crudos[:p]), 'vri',
                                 fold_case=False).split())
            out.append(Note(q, t, _readings(lec), place_note(ws, q, lec)))
        return tuple(out)

    def __str__(self) -> str:
        return f'{self.file}:{self.number}' if self.number else self.file


@cython.cclass
@dataclass(frozen=True)
class Page:
    file: str
    ed: str
    number: str                    # 'volume.page', as written in the XML
    crudo: str                     # page as written by the edition

    @property
    def text(self) -> str:
        """The page **already in common notation**, like `Paragraph.text`.

        It remained raw when passages were migrated (2026-08-14), through
        oversight rather than a deliberate exception: the rule applies to
        both ways of requesting text from this module.
        """
        t = pn.normalize(self.crudo, 'vri', fold_case=False)
        _corr.declare(t, 'vri')              # before normalization
        return t

    def __str__(self) -> str:
        return f'{self.file} {EDITIONS.get(self.ed, self.ed)} {self.number}'


#: **The Abhidhamma's `<head>` and `<trailer>` are read as paragraphs** (Jorge,
#: 2026-11-24, «Sí»; `docs/planes/PLAN-vri-nightly.md`). Upstream's Devanagari master,
#: read since that day, rewrote the thirteen Abhidhamma mūla files from flat `<p>` into
#: `<div>`/`<head>`/`<trailer>`: kathā and section titles that were `<p rend="chapter">`
#: or `<p rend="subhead">`, and colophons that were `<p rend="centre">`, became `<head>`
#: and `<trailer>`. Read as before (`head` closes the passage, `trailer` belongs to none),
#: 1,834 words of those files left the collation base. In these files alone they are
#: walked as `<p>` with their own `rend`, as the same text was read until then; the
#: suttas' `<head>` (book and sutta titles, already there) are untouched.
HEADS_AS_PARAGRAPHS = frozenset({'abh01m', 'abh02m'} | {f'abh03m{i}' for i in range(1, 12)})


def _walk(el, as_p: tuple = ()):
    """Traverse the body in document order, yielding tagged fragments.

    Yield ('texto', s), ('nota', s), ('pb', (ed, n)),
    ('inicio-p'/'fin-p', el) and ('head', s). Order matters: page marks occur
    WITHIN paragraphs, so a printed page is not a single element.

    Yield each element's own text on entry and each child's tail on exit:
    mixed XML stores text in both places; skipping the former loses the
    start of every paragraph that does not begin with a mark.
    """
    if el.text:
        yield 'texto', el.text
    for child in el:
        if child.tag == 'pb':
            yield 'pb', (child.get('ed'), child.get('n'))
        elif child.tag == 'note':
            yield 'nota', ''.join(child.itertext()).strip()
        elif child.tag == 'hi' and child.get('rend') in ('paranum', 'dot'):
            pass                                    # paragraph number: metadata
        elif child.tag == 'p':
            yield 'inicio-p', child
            yield from _walk(child, as_p)
            yield 'fin-p', child
        elif child.tag in as_p:
            yield 'inicio-p', child
            yield from _walk(child, as_p)
            yield 'fin-p', child
        elif child.tag == 'head':
            yield 'head', ''.join(child.itertext()).strip()
        else:
            yield from _walk(child, as_p)
        if child.tail:
            yield 'texto', child.tail


def _blank(s: str) -> str:
    # equivalent to `re.sub(r'\s+', ' ', s).strip()` (verified for all 1,114,112
    # code points), without invoking the regular expression engine: called
    # 160,000 times per 80 collated units
    return ' '.join(s.split())


#: **Khuddakapāṭha numbers by chapter** (2026-10-24). Each of its nine chapters
#: (`<div type="chapter">`) restarts numbering at 1; two —1 (Saraṇattayaṃ) and 3
#: (Dvattiṃsākāro)— have no numbers at all: previously their text belonged to no passage,
#: and the file's "1" denoted seven passages. In these files, prefix passage numbers with the
#: chapter number (from its title, `2. Dasasikkhāpadaṃ`): `2.1`…`2.10`; chapter text
#: preceding its first numbered paragraph becomes passage `N.0` (`1.0`, `3.0`). This
#: numbering belongs to this module, not the printed VRI.
#:
#: **Nettippakaraṇa likewise** (`s0519m`, Jorge, 2026-10-30, option "b"): chapter 1
#: (Saṅgahavāra, ten pādas) has no number and becomes `1.0`. The VRI may also restart
#: numbering at 1 within a chapter (the 26 Hārasaṅkhepa verses after Niddesavāra paragraph 4,
#: on the same Burmese page): a number not advancing beyond the chapter's last number is
#: subordinate to the preceding passage, `3.4.1`…`3.4.26`; the chapter's opening paragraph
#: remains `3.4`. No Khuddakapāṭha chapter restarts numbering, so it is unaffected.
NUMBER_BY_CHAPTER = frozenset({'s0501m', 's0519m'})
_CHAPTER = re.compile(r'(\d+)\.\s')

#: **Milindapañha splits passages at headings** (`s0518m`, Jorge, 2026-10-30: "add subnumbering in
#: vri.py"). The VRI numbers one paragraph per pañha (from 1 in each vagga), but eleven sections
#: lack their own number: ten begin with their title within another section's paragraph (the
#: Milindapañhapucchāvisajjanā and six Meṇḍakapañhārambhakathā sections, all in
#: paragraph 16 on p. 0.0093; Gihipabbajitasammāpaṭipattipañha, whose "[3]" is body text;
#: Dhutaṅgapañha; Nigamana); the eleventh, Opammakathāpañha's Mātikā, precedes its chapter's
#: first number and has no passage. Here, **a run of headings** (`TITLES_THAT_SPLIT`) **followed
#: by unnumbered text opens a passage** subordinate to the preceding one, `N.1`, `N.2`…
#: (`16.1`…`16.7`); a heading followed by a numbered paragraph still closes the preceding passage,
#: as elsewhere in the corpus. Chapter text preceding its first number becomes passage `0`
#: (the Mātikā; its Burmese page disambiguates it). This is module numbering, not printed VRI numbering.
#:
#: **And Vinaya** (`vin01m`, `vin02m1`…`vin02m4`, Jorge, 2026-10-31: "add subnumbering in vri.py"): 44
#: Thai index rows begin within another row's numbered paragraph (the verse uddāna of the
#: vinītavatthu, Mahāvagga "pannarasaka", etc.). This rule raises the five files' passage count from 3,337
#: to 3,374; text formerly belonging to no passage —the formula "Ime kho panāyasmanto … uddesaṃ
#: āgacchanti" opening each section before its first number— is now passage `0` on its
#: page; no passage loses text.
PART_BY_TITLE = frozenset({'s0518m', 'vin01m', 'vin02m1', 'vin02m2', 'vin02m3', 'vin02m4',
                              'abh01m', 'abh02m', 'abh03m1', 'abh03m2', 'abh03m3', 'abh03m4',
                              'abh03m5', 'abh03m6', 'abh03m7', 'abh03m8', 'abh03m9', 'abh03m10',
                              'abh03m11'})
TITLES_THAT_SPLIT = frozenset({'title', 'subhead', 'subsubhead', 'nikaya'})
#: **And Abhidhamma** (`abh01m`…`abh03m11`, 2026-11-01, during the autonomous Abhidhamma task): 21
#: Thai index rows begin within another row's numbered paragraph; the Paṭṭhāna opening text
#: (`abh03m7`, Paccayuddesa), before its first number, becomes passage `0`. No passage
#: loses text (identical word totals per file).

#: **Abhidhamma list labels are not text** (2026-11-01). The VRI labels list items with
#: parenthesized letters —`(Ka) sukhāya vedanāya sampayuttā dhammā. (Kha) …`—, about 9,000
#: in these files' bodies (Yamaka 8,395, Dhammasaṅgaṇī 350, Vibhaṅga 183). These are editorial
#: numbering, like paragraph numbers: absent from Thai and Sinhala, almost always absent from PTS
#: (which uses `(a)`, `(b)`), yet collation produced "Sᵉ Eᵉ Cᵉ omit ka" (361 of 433 variant
#: locations in Dhs I.1). Remove these labels from passage and page text, like paragraph
#: numbers, without changing VRI XML. **Only in these files**: in Paṭṭhāna IV–V
#: (`abh03m10`, `abh03m11`), `(cha)` means six and is retained; outside Abhidhamma, `(na)`
#: (MN 84) and `(sa)` (Ud 1.10) are text. **Also Dasuttarasutta** (DN 34, `s0103m`; Jorge, 2026-11-01:
#: "do all three"): its 100 labels `(Ka)`…`(Ña)` —ten sets of ten, all opening a `bodytext`
#: paragraph, the only labels in the file— each received a note in the published XML (80
#: "Cᵉ Sᵉ omit", 20 "Cᵉ Eᵉ Sᵉ omit").
#: **Numbered form** (2026-11-13, docs/planes/PLAN-defectos-fase4.md phase 5): the Vibhaṅga
#: (`abh02m`) also writes the label with its number, `(5. Ka)`, 32 times and in no other listed
#: file; that «Ka» reached collation as a word (Vibh I.16, «omits ka»). Same label, same rule.
ENUMERATE_WITH_LETTERS = frozenset({'abh01m', 'abh02m', 'abh03m1', 'abh03m2', 'abh03m3', 'abh03m4',
                                'abh03m5', 'abh03m6', 'abh03m7', 'abh03m8', 'abh03m9', 's0103m'})
_ENUMERATOR = re.compile(r'\((?:\d+\.\s*)?(?:k|kh|g|gh|ṅ|c|ch|j|jh|ñ|ṭ|ṭh|ḍ|ḍh|ṇ|t|th|d|dh|n|p|ph|b|bh|m|y|r|l|v|s|h|ḷ)a\)\s?',
                         re.I)

#: **The Dhammasaṅgaṇī mātikā's paragraph cross-references are not text** (Jorge,
#: 2026-11-24, «sí»; `docs/planes/PLAN-vri-nightly.md`). Upstream's Devanagari master, read
#: since that day, closes each mātikā item of `abh01m` with the paragraphs that explain it,
#: `kusalā dhammā. (363, 985, 1384)`: 328 groups, none in any other mūla file nor in the
#: previous `romn`. An editorial aid of the VRI, not Pāli: counted as vocabulary they took
#: Dhs I.1 from 0.849 to 0.309 of shared vocabulary with the Thai and into quarantine.
#: Removed on reading, like the letter enumerators.
CROSS_REFERENCES = frozenset({'abh01m'})
_CROSS_REFERENCE = re.compile(r'\s?\(\d+(?:,\s*\d+)*\)')


#: All files at once (2026-11-01): parsing all 61 takes 4.6 s and 372 MB. With a limit of 4,
#: collation, which schedules the longest units first —jumping between files—,
#: repeatedly reparsed the same file.
@lru_cache(maxsize=64)
def _document(filename: str):
    """Split a file into paragraphs and printed pages of the four editions.

    One pass: `<pb>` marks occur within paragraphs, so paragraphs and
    printed pages do not nest; distribute the same text according to both
    criteria simultaneously.
    """
    body = _tree(filename).find('.//body')
    name = filename[:-len('.mul.xml')]

    passages: list[Paragraph] = []
    por_numero: dict[str, list] = {}
    paginas: dict[str, dict[str, list]] = {e: {} for e in EDITIONS}
    current = {e: None for e in EDITIONS}
    heads: list[str] = []

    bloques: list[str] = []          # <p> elements of the current passage
    clases: list[str] = []           # their rend values, in parallel
    buf: list[str] = []              # <p> currently being read
    rend = ''                        # rend of the current <p>
    notas: list[str] = []
    notas_pos: list[int] = []       # word position in the passage of each note
    numero: Optional[str] = None
    pags: dict = {}
    inside = False
    por_capitulo = os.path.basename(name) in NUMBER_BY_CHAPTER
    chapter: Optional[str] = None
    last: Optional[int] = None     # last main number in the chapter
    sub: Optional[int] = None        # passage to which restarted numbering is subordinate
    part = os.path.basename(name) in PART_BY_TITLE
    racha = None                     # (block, pages, notes) where a run of headings begins
    base: Optional[str] = None       # number to which the parts are subordinate (`16` → `16.1`)
    partes = 0
    enumera = os.path.basename(name) in ENUMERATE_WITH_LETTERS
    referencias = os.path.basename(name) in CROSS_REFERENCES

    def save_page(ed, txt):
        n = current[ed]
        if n is not None and txt:
            paginas[ed].setdefault(n, []).append(txt)

    def close_passage():
        """Store the current passage. Without a number, there is no passage to
        store: its text has already accumulated in the preceding passage."""
        nonlocal bloques, clases, notas, notas_pos, numero, pags
        if numero == '0' and part and set(clases) <= TITLES_THAT_SPLIT:
            bloques = []                      # a headings-only `0` is not a passage (PARTE_POR_TITULO)
        if numero is not None and bloques:
            pair = Paragraph(name, numero, '\n'.join(bloques), tuple(notas),
                            tuple(heads), dict(pags), tuple(notas_pos),
                            tuple(bloques), tuple(clases))
            passages.append(pair)
            por_numero.setdefault(numero, []).append(pair)
        bloques, clases, notas, notas_pos, numero, pags = [], [], [], [], None, {}

    def parte_en_la_racha():
        """See PARTE_POR_TITULO: text from the run of headings starts a new passage."""
        nonlocal bloques, clases, notas, notas_pos, numero, pags, partes, racha
        k, pg, nn = racha
        if k == 0:                            # the run opens the passage: nothing to split
            racha = None
            return
        rest = (bloques[k:], clases[k:], notas[nn:], notas_pos[nn:])
        corridas = len(' '.join(bloques[:k]).split())
        bloques, clases, notas, notas_pos = bloques[:k], clases[:k], notas[:nn], notas_pos[:nn]
        close_passage()
        partes += 1
        bloques, clases, notas = list(rest[0]), list(rest[1]), list(rest[2])
        notas_pos = [x - corridas for x in rest[3]]
        numero, pags, racha = f'{base}.{partes}', dict(pg), None

    as_p = ('head', 'trailer') if os.path.basename(name) in HEADS_AS_PARAGRAPHS else ()
    for kind, datum in _walk(body, as_p):
        if kind == 'pb':
            ed, n = datum
            if ed in current:
                current[ed] = n
                if numero is not None:
                    pags.setdefault(ed, n)
        elif kind == 'inicio-p':
            buf, inside = [], True
            rend = datum.get('rend') or 'bodytext'
            n_attr = datum.get('n')
            if por_capitulo and chapter is not None and (n_attr or numero is None):
                if n_attr and n_attr.isdigit() and (sub is not None or (
                        last is not None and int(n_attr) <= last)):
                    sub = last if sub is None else sub
                    n_attr = f'{chapter}.{sub}.{n_attr}'   # see NUMERA_POR_CAPITULO
                else:
                    if n_attr and n_attr.isdigit():
                        last = int(n_attr)
                    n_attr = f'{chapter}.{n_attr or 0}'      # see NUMERA_POR_CAPITULO
            if part and not n_attr:
                # see PARTE_POR_TITULO: passage `0`; also the opening text of a file
                # before its first number (Paṭṭhāna Paccayuddesa, `abh03m7`)
                if numero is None and (heads or (not passages and rend not in TITLES_THAT_SPLIT
                                                 | {'centre', 'book', 'chapter'})):
                    numero, base, partes, racha = '0', '0', 0, None
                    pags = {e: current[e] for e in EDITIONS if current[e] is not None}
                elif racha is not None and rend not in TITLES_THAT_SPLIT | {'centre'}:
                    parte_en_la_racha()
                if numero is not None and racha is None and rend in TITLES_THAT_SPLIT:
                    racha = (len(bloques), {e: current[e] for e in EDITIONS
                                            if current[e] is not None}, len(notas))
            if n_attr:                        # a new passage starts
                close_passage()
                numero = n_attr
                base, partes, racha = n_attr, 0, None
                for e in EDITIONS:
                    if current[e] is not None:
                        pags[e] = current[e]
        elif kind == 'fin-p':
            t = _blank(''.join(buf))
            if t and numero is not None:
                bloques.append(t)
                clases.append(rend)
            buf, inside = [], False
        elif kind == 'head':
            close_passage()
            racha = None
            heads.append(datum)
            m = _CHAPTER.match(datum) if por_capitulo else None
            if m:
                chapter, last, sub = m.group(1), None, None
            for e in EDITIONS:
                save_page(e, datum)
        elif kind == 'nota':
            if numero is not None:
                notas.append(datum)
                # position: closed text plus text already read in the current <p>
                notas_pos.append(len(' '.join(bloques).split())
                                 + len(_blank(''.join(buf)).split()))
        elif kind == 'texto':
            if enumera:
                datum = _ENUMERATOR.sub('', datum)       # see ENUMERA_CON_LETRAS
            if referencias:
                datum = _CROSS_REFERENCE.sub('', datum)  # see CROSS_REFERENCES
            if inside:
                buf.append(datum)
            for e in EDITIONS:
                save_page(e, datum)
    close_passage()

    txt_pages = {e: {n: _blank(''.join(t)) for n, t in d.items()}
                   for e, d in paginas.items()}
    return tuple(passages), por_numero, txt_pages


# ---------------------------------------------------------------- access
def paragraphs(name: str) -> Iterator[Paragraph]:
    """A file's paragraphs, in order."""
    yield from _document(file(name).filename)[0]


_RANGE = re.compile(r'(\d+)-(\d+)')


def _container(d: dict, n: str) -> tuple:
    """The passage whose PRINTED range contains number `n`, if any.

    The VRI folds consecutive passages into a numbered range: where the
    table cites 618, XML prints `617-621`. This is the reverse of the default
    `candidates` operation —splitting the query—; without it, these references
    appear absent when they are actually contained within another passage.
    """
    m = re.fullmatch(r'(\d+)', n)
    if not m:
        return ()
    x = int(m.group(1))
    for key, passages in d.items():
        r = _RANGE.fullmatch(str(key or ''))
        if r and int(r.group(1)) <= x <= int(r.group(2)):
            return tuple(passages)
    return ()


def candidates(name: str, number: str, rango: bool = False) -> tuple[Paragraph, ...]:
    """All passages with this number. Usually one, but in Jātaka and Apadāna
    the VRI restarts numbering in each section, so the same number identifies
    several passages: "1" in `s0513m` denotes sixteen.

    `rango=True` also searches for the passage whose printed range contains
    the requested number. Deliberately **disabled by default**: enabling it
    resolves previously unresolved references, and some consumers depend on
    those failures —the `build_foureditions.py` quarantine uses them—, so
    callers must request this behavior explicitly.
    """
    d = _document(file(name).filename)[1]
    n = str(number).strip()
    if n in d:
        return tuple(d[n])
    base = n.split('.')[0].split('-')[0]      # '73.3' → '73'; '188-234' → '188'
    if base != n and base in d:
        return tuple(d[base])
    return _container(d, n) if rango else ()


def paragraph(name: str, number: str, page: Optional[str] = None,
              ed: str = 'M', rango: bool = False) -> Optional[Paragraph]:
    """The passage with this number, or None if absent or ambiguous.

    **`file:number` is not always a unique address.** In Jātaka and Apadāna,
    numbering restarts in each section, so 1,215 of the 5,469 foureditions
    `cst_ref` values (22 %) identify several passages at once. There, `page`,
    the printed page already stored in the table, is needed to distinguish
    them; without it, return None rather than the first candidate, which
    would be correct once in sixteen cases.

    `page` uses 'volume.page' ('1.0123' or '1.123'); `ed` selects pagination:
    M Burmese (`page_myanmar`), V, P or T.

    Two foureditions forms are absent verbatim from XML and resolve to their
    base passage, where their text occurs: dotted numbers ('73.3'), the
    table's own subdivision, and ranges ('188-234'), folded groups. Inspect
    `Paragraph.number` to identify this fallback.

    Conversely, `rango=True` finds numbers folded by the VRI into a printed
    range ('618' within `617-621`). Disabled by default — see `candidates`.
    """
    cs = candidates(name, number, rango=rango)
    if not cs:
        return None
    if len(cs) == 1:
        return cs[0]
    if page is None:
        return None
    objetivo = _norm_page(page)
    m = [c for c in cs if c.pages.get(ed) == objetivo]
    return m[0] if len(m) == 1 else None


def at(ref: str, page: Optional[str] = None, ed: str = 'M') -> Optional[Paragraph]:
    """Resolve a foureditions `cst_ref` ('s0201m:1'), or a file alone.

    Accept the same page hint as `paragraph`, required in Jātaka and Apadāna.
    """
    fichero, _, num = ref.partition(':')
    if not num:
        ps = list(paragraphs(fichero))
        return ps[0] if ps else None
    return paragraph(fichero, num, page, ed)


def text(name: str) -> str:
    """Continuous text of a file, without the variant apparatus."""
    return '\n'.join(p.text for p in paragraphs(name))


def _norm_page(number: str) -> str:
    """'1.123' → '1.0123'. XML uses four digits for the page number."""
    n = str(number).strip()
    m = re.fullmatch(r'(\d+)\.(\d+)', n)
    return f'{m.group(1)}.{int(m.group(2)):04d}' if m else n


def page(name: str, number: str, ed: str = 'M') -> Optional[Page]:
    """Text of a printed page. `ed`: M Burmese, V VRI, P PTS, T Thai.

    Numbering follows XML: 'volume.page' with four page digits, e.g.
    '1.0001'. '1.1' is also accepted.
    """
    if ed not in EDITIONS:
        raise VRIError(f'edición {ed!r} desconocida; usa una de {list(EDITIONS)}')
    d = _document(file(name).filename)[2][ed]
    n = str(number).strip()
    if n not in d:
        n = _norm_page(n)
    return Page(file(name).name, ed, n, d[n]) if n in d else None


def pages(name: str, ed: str = 'M') -> Iterator[Page]:
    """A file's printed pages in one of the four editions."""
    f = file(name)
    for n, t in sorted(_document(f.filename)[2][ed].items()):
        yield Page(f.name, ed, n, t)


def notes(name: str, number: Optional[str] = None) -> list[str]:
    """Variant readings (`<note>`) of a paragraph or the entire file."""
    if number is not None:
        p = paragraph(name, number)
        return list(p.notes) if p else []
    return [n for p in paragraphs(name) for n in p.notes]


# ---------------------------------------------------------------- search
@cython.cclass
@dataclass(frozen=True)
class Hit:
    file: str
    number: str
    text: str


def search(pattern: str, name: Optional[str] = None, limit: int = 50,
           regex: bool = False) -> list[Hit]:
    """Search text. Default: literal substring; with regex=True, a pattern.

    No index: scans XML (59 files, 68 MB), so the first call is slower;
    later calls use the cache of previously read files.
    """
    rx = re.compile(pattern if regex else re.escape(pattern))
    objetivo = [file(name)] if name else list(files())
    out: list[Hit] = []
    for f in objetivo:
        for p in paragraphs(f.name):
            if rx.search(p.text):
                out.append(Hit(f.name, p.number, p.text))
                if len(out) >= limit:
                    return out
    return out


def _run_as_main():
    import sys
    args = sys.argv[1:]
    if not args:
        for f in files():
            print(f)
    else:
        ref = args[0]
        p = at(ref)
        if p is None:
            print(f'no encuentro {ref!r}')
        else:
            if p.heads:
                print(' / '.join(p.heads[-3:]))
            print(f'── {p} ──')
            if p.pages:
                print('   ' + ', '.join(f'{EDITIONS[e]} {n}'
                                        for e, n in sorted(p.pages.items())))
            print(p.text)
            if p.notes:
                print('\n[variantes]\n' + '\n'.join(f'· {n}' for n in p.notes))


if __name__ == '__main__':
    _run_as_main()


# ---------------------------------------------------------------- the commentaries
#: **The VRI commentaries (aṭṭhakathā), for their lemmata** (Jorge, 2026-11-27: «un documento que
#: vincule las palabras claves del vri a su entrada vri de comentario. usa el vri nightly»). The
#: 49 `.att.xml` files sit in `vri-extra/`, linked like the mūla to the nightly
#: (`data/derived/vri-romn/`). Read here so that no other module opens VRI XML.
COMMENTARY = project_path('vri-extra')


def commentary_files() -> tuple[str, ...]:
    """The commentary files (`s0201a`, `s0513a2`…), in order."""
    if not os.path.isdir(COMMENTARY):
        raise VRIError(f'no encuentro los comentarios en {COMMENTARY}')
    return tuple(sorted(f[:-len('.att.xml')] for f in os.listdir(COMMENTARY)
                        if f.endswith('.att.xml')))


def commentary_title(name: str) -> str:
    """The commentary's book title (`Papañcasūdanī`… as the VRI heads it)."""
    for el in _commentary_tree(name).find('.//body').iter():
        if el.tag in ('head', 'p') and el.get('rend') == 'book':
            t = ''.join(el.itertext()).strip()
            if t:
                return t
    return ''


@lru_cache(maxsize=4)
def _commentary_tree(name: str) -> ElementTree.Element:
    path = os.path.join(COMMENTARY, f'{name}.att.xml')
    if not os.path.exists(path):
        raise VRIError(f'no encuentro {path}')
    with open(path, encoding='utf-16') as fh:
        return ElementTree.fromstring(fh.read())


@cython.cclass
@dataclass(frozen=True)
class Lemma:
    """A word or phrase the commentary sets in bold: as a rule the words of the root text it
    goes on to explain (`<hi rend="bold">Assutavā puthujjano</hi>ti`). Not every bold span is
    one: the opening verses and the names of other books are bold too."""
    file: str                      # the commentary (`s0201a`)
    ordinal: int                   # 1-based, in the file
    number: Optional[str]          # paragraph number in force (`2`, `5-7`), inherited by unnumbered ones
    pages: dict                    # edition → 'volume.page' in force at the lemma (the commentary's own)
    crudo: str                     # as printed
    after: str                     # what is glued after it, up to the first space (`ti`, `nti`, `tiādimāha`)
    heads: tuple = ()              # the divisions it stands under
    kind: str = ''                 # the `rend` of its paragraph (`bodytext`, `gatha1`, `subhead`…)

    @property
    def text(self) -> str:
        """The lemma in common notation, like `Paragraph.text`."""
        t = pn.normalize(self.crudo, 'vri', fold_case=False)
        _corr.declare(t, 'vri')
        return t

    @property
    def follows(self) -> str:
        return pn.normalize(self.after, 'vri', fold_case=False)


def lemmata(name: str) -> tuple[Lemma, ...]:
    """The bold spans of a commentary, in order, each with the paragraph number and page in force."""
    body = _commentary_tree(name).find('.//body')
    out: list[Lemma] = []
    state = {'n': None, 'pages': {}, 'heads': [], 'rend': ''}

    def text_of(el) -> str:
        parts = [el.text or '']
        for c in el:
            if c.tag != 'note':
                parts.append(text_of(c))
            parts.append(c.tail or '')
        return ''.join(parts)

    def walk(el):
        for c in el:
            if c.tag == 'pb':
                if c.get('ed') in EDITIONS:
                    state['pages'][c.get('ed')] = c.get('n')
            elif c.tag == 'head':
                state['heads'] = state['heads'][-3:] + [_blank(''.join(c.itertext()))]
            elif c.tag == 'p':
                state['rend'] = c.get('rend') or 'bodytext'
                if c.get('n'):
                    state['n'] = c.get('n')
                if c.get('rend') in ('chapter', 'title', 'subhead', 'book'):
                    state['heads'] = state['heads'][-3:] + [_blank(text_of(c))]
                walk(c)
            elif c.tag == 'hi' and c.get('rend') == 'bold':
                t = _blank(text_of(c))
                if t:
                    tail = (c.tail or '')
                    after = '' if tail[:1].isspace() else tail.split()[0] if tail.split() else ''
                    out.append(Lemma(name, len(out) + 1, state['n'], dict(state['pages']), t,
                                     after, tuple(state['heads']), state['rend']))
                walk(c)                                 # page marks inside a bold span
            elif c.tag == 'note':
                continue
            else:
                walk(c)

    walk(body)
    return tuple(out)
