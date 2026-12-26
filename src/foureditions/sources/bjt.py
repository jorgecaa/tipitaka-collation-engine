#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""bjt — read the Sinhala Buddha Jayanti edition in Roman script.

Read-only library for `bjt-roman/`, the 285 books of the tipitaka.lk corpus
with Pāḷi text already transliterated. Typical usage:

    import bjt
    p = bjt.at('an-3:264')          # the foureditions bjt_loc locator
    print(p.text)

The original uses Sinhala script; `pali_script` converts it using a verified
reimplementation of the BJT application's own `pali-converter`.
`build_bjt.py` applies this once and stores the result here.

A BJT page is a leaf of the printed edition, not a textual unit: a sutta may
span several pages and a page may contain several suttas.

**The correction layer** (Jorge, 2026-10-18: "they will take time to add them;
can we use a separate layer without touching the JSON files?"):
`revision-bjt/capa.json` contains lines Jorge corrected against scans
(Theragāthā and Therīgāthā, `revisa_bjt.py --capa`), applied ON READING;
`bjt-fuente/` and `bjt-roman/` remain unchanged. Apply each correction only if
the line still matches its original text; if it already has the correction,
count it as **incorporated** by tipitaka.lk; if it differs otherwise, do not
apply it (`layer_state()` reports counts). `page(…, sin_capa=True)` returns
the corpus text unchanged, as used by review tools.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.bjt')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Iterator, Optional

# An unaliased `siglas` import would be shadowed by this module's `siglas()` function.
from foureditions.verification import corruption as _corr
from foureditions.alignment import pali_norm as pn
from foureditions.apparatus import sigla as _sig

CORPUS = project_path('bjt-roman')

# BJT format entry types.
BODY = ('paragraph', 'gatha', 'unindented')
TITLES = ('heading', 'centered')


class BJTError(Exception):
    """Library usage error (missing corpus, invalid book or page)."""


@dataclass(frozen=True)
class Entry:
    # `text` uses **the edition's own notation**, with markup —`**emphasis**`,
    # forced break `↴` and, crucially, calls `{1}`—: a declared exception,
    # not an oversight (Jorge, 2026-08-14). Entries are this edition's STRUCTURAL
    # units, used by `Page.apparatus`, which needs braces to read rather than infer
    # positions, and `enlace_bjt`, which builds spans between two index entries.
    # Request converted Pāli through `Page.text`; request an entire page's raw
    # text through `Page.crudo`.
    type: str
    text: str
    level: int = 0
    no_audio: bool = False

    @property
    def is_body(self) -> bool:
        return self.type in BODY

    @property
    def is_title(self) -> bool:
        return self.type in TITLES


@dataclass(frozen=True)
class Book:
    name: str                      # 'an-3', as cited by foureditions
    title: str
    first_page: int
    last_page: int
    n_pages: int

    def __str__(self) -> str:
        return f'{self.name:12} {self.title}  (pp. {self.first_page}–{self.last_page})'


# ------------------------------------------------- the BJT apparatus
# Sigla used by Buddha Jayanti to cite variant readings. **This glossary
# belongs to THIS edition**: `ka.` denotes manuscript evidence in the Burmese
# apparatus and Cambodian in the Thai apparatus; neither exists here.
#
# Notation is stored in Sinhala in `ce-apparatus-sigla.json`, transliterated
# on reading with the converter used to romanize the corpus.
# This maintains one source of truth without manually copying 75 entries.
SIGLA_PATH = project_path('ce-apparatus-sigla.json')

# This is the ONLY apparatus of the four to report on all three other
# project editions, and by far the richest: 14,990 mentions of the
# Burmese, 6,700 of the Thai and 4,959 of the PTS in our corpus. The
# other apparatuses cover only the PTS; none reports on Buddha Jayanti
# itself, too recent to be cited by them.
EDITION = {'machasaṃ': 'vri', 'syā': 'se', 'syā.pā': 'se', 'pts': 'pts'}


@lru_cache(maxsize=1)
def siglas() -> dict:
    """Romanized siglum → (Sinhala key, occurrence count, witness identity)."""
    if not os.path.exists(SIGLA_PATH):
        return {}
    from foureditions.sources import pali_script as pali_script
    with open(SIGLA_PATH, encoding='utf-8') as fh:
        raw = json.load(fh)
    out = {}
    for key, (sinhala, n, english) in raw.items():
        try:
            r = pali_script.to_roman(key).lower()
        except Exception:
            r = key.lower()
        out[r] = (key, n, english)
    return out


# ------------------------------------------- the edition's own index
# `bjt-tree.json` is the hierarchical index published by the BJT application
# with the corpus (`tipitaka.lk/public/static/data/tree.json`, 16,355 nodes). Copied
# here and versioned, like `ce-apparatus-sigla.json`: reading the neighboring
# installation would tie this project to its path; the rule is extraction.
#
# Each node contains, in order: Pāli name (Sinhala script), Sinhala name,
# level, **[page index, entry index]**, parent key and file. The pair matters:
# **it locates the node at the ENTRY within the page**, not merely the
# page. This is finer than any locator previously available to this
# project for this edition.
#
# Page index is RELATIVE to the file and requires conversion by the file's `step`:
# `first_page + 2*i`, since BJT numbers leaves (see the pagination trap above), except in
# the seven Paṭṭhāna files, numbered in increments of one: there `first_page + i`. Until
# 2026-12-09 the exception was written here and not made: node `ap-pat-4-7` («7. Paccanīya
# tika paṭṭhānaṃ») came out on a page 1546 that does not exist, for the real 1429.
TREE_PATH = project_path('bjt-tree.json')


@lru_cache(maxsize=1)
def tree() -> dict:
    """Key → (name, level, file, actual page, entry index).

    Page numbers are already converted to printed BJT numbering, used
    throughout this module. Nodes without a location —with placeholder
    `[0,0]`— are still returned, with the corresponding page: distinguishing
    "no location" from "on the first page" would require guessing here;
    consumers can inspect the level.
    """
    if not os.path.exists(TREE_PATH):
        return {}
    with open(TREE_PATH, encoding='utf-8') as fh:
        raw = json.load(fh)
    out = {}
    for key, v in raw.items():
        try:
            name, _sinh, level, (pi, ei), _padre, fich = v[:6]
        except (ValueError, TypeError):
            continue
        try:
            b = book(fich)
        except BJTError:
            continue
        out[key] = (name, level, fich, b.first_page + step(fich) * pi, ei)
    return out


def at_tree(clave: str) -> Optional[str]:
    """Text of the entry identified by this key in the edition's index.

    This makes links against that index testable: read the text at the
    location rather than trusting its key.
    """
    n = tree().get(clave)
    if not n:
        return None
    p = page(n[2], n[3])
    if not p or n[4] >= len(p.entries):
        return None
    return clean(p.entries[n[4]].text or '')


# ------------------------------------------- what each Jayanti siglum denotes
# The glossary above comes from the edition and identifies each siglum. It
# does NOT specify its CLASS, essential for citation: 29 of 75 do not name
# a witness. `aṭṭhakathā` and the `a.*` family refer to commentary;
# fourteen more refer to another canonical work —apparatus references to parallel passages.
# Giving them witness sigla would attribute readings that no source
# asserts those witnesses have (Jorge, 2026-08-12).
#
# As in `vri.py` and `se.py`, distinguish the reader from the kind of reading.
# Qualifiers —`katthaci` "in some texts", `sabbattha` "in all",
# `kesuci`, `bahūsu`, and `a.pu` "commentarial or old reading"— do not name
# witnesses: they qualify readings, like `porāṇa` (`po.`)
# in the Thai apparatus.
#
# Distribution: 21 printed editions (31,221 notes), 16 manuscripts (4,542),
# 4 qualifiers (570), 14 references to other works (444), 15 to commentary (820)
# and 5 unexplained by the edition (141). These figures are declared by the
# glossary itself, not counted by us in the corpus; the three main totals
# are reproduced here within ~2 % (see CLAUDE.md).
_WORKS = frozenset({
    'dīni', 'suni', 'sani', 'ani', 'udāna', 'the', 'therī', 'mani', 'jātaka',
    'dhammapada', 'cullavagga', 'visu', 'mava', 'uddāna'})
_QUALIFIERS = frozenset({'katthaci', 'sabbattha', 'kesuci', 'bahūsu', 'a.pu'})

# Three implications for `EDITION` above, not changed here because doing so
# would change behavior:
#
# · Missing `syā.pā` (9 notes) denotes the SAME Thai edition, cited by its
#   Pārājika volume. Added there: the only one of 75 sigla naming one of
#   our witnesses that had been missing.
# · `bujamu` (33) is "Buddha Jayanti printed edition" in the Buddha Jayanti
#   apparatus: self-citation. NOT added. Whether another printing or an
#   oversight by the edition remains unknown; until resolved, making the edition
#   its own witness would present its reading as a fourth observer's.
# · `kām` (125, Cambodian) and `nāgā` (54, Nāgarī) are actual printed editions,
#   but unavailable here: `EDITION` identifies sigla referring to texts THIS
#   project holds, not all editions. The same distinction applies to the
#   Cambodian edition in `vri.EDITION`.
#
# The Sinhala collection —14 printed editions (`sīmu`, `sīmu1`…`sīmu11`,
# `sirimu`, `hemu`) and 16 manuscripts named by library— deliberately receives
# no letter: `Cᵉ` denotes Buddha Jayanti alone, so numbering them
# `Cᵉ₂`… would identify them as that book, which they are not. Jorge's decision
# is pending; meanwhile, cite them by their own sigla.


# --------------------------------------------- each entry's philological siglum
# Jorge's scheme, taken from `../SuttaCAT` (`qmemo/core/footnotes.py`), where
# it was already implemented. Copied rather than imported: each module
# maintains its own glossary; a runtime dependency on the neighboring repository
# would violate the rule that only extraction is permitted.
#
#   C            region: C/B/S/K/E/N
#   Cᵉ           the region's PRINCIPAL edition
#   Cˢᵖ          subedition or manuscript: its own superscript code
#   Cˢ₅          plus a subscript volume number
#
# This resolves the open problem: **`ᵉ` is not a separate mark but another
# value of the superscript slot**, meaning "the region's principal edition".
# Thus `Cᵉ` denotes Buddha Jayanti alone, and the forty-odd other Sinhala
# sources —14 printed editions and 16 manuscripts named by library— fit
# without collisions or invented letters.
#
# **Witnesses only** (Jorge, 2026-08-12). Exclude the 13 sigla referring to
# other canonical works (`the` Theragāthā, `jātaka`, `dhammapada`…,
# 444 notes), 15 commentaries (`aṭṭhakathā` and `a.*`, 820), four
# qualifiers (`katthaci`, `sabbattha`, `kesuci`, `bahūsu`, 570), and
# unexplained `uddāna`, `ho`, `pūjā` (21). None names a reader.
# Covers **40 of 75**; `clase()` still classifies all 75.
_SIGLUM = {
    'machasaṃ':   ('B', '',    True,  'Chaṭṭhasaṅgāyana: la edición del Concilio Sexto'),
    'syā':        ('S', '',    True,  'Syāmaraṭṭha: la edición tailandesa'),
    'syā.pā':     ('S', 'p',   False, 'Siamesa, Pārājika-pāḷi'),
    'pts':        ('E', '',    True,  'Pali Text Society'),
    'kām':        ('K', '',    True,  'Kambūja: la edición camboyana'),
    'nāgā':       ('N', '',    True,  'Edición impresa en escritura nāgarī'),
    # ── C: the principal edition is Buddha Jayanti, our base text
    'bujamu':     ('C', '',    True,  'Buddha Jayanti: la edición cingalesa'),
    # Sinhala printed editions
    'sīmu':       ('C', 's',   False, 'Edición cingalesa'),
    'hemu':       ('C', 'h',   False, 'Hewawitarana'),
    'sirimu':     ('C', 'sr',  False, 'Siripāda Tipiṭaka'),
    'sitri':      ('C', 'st',  False, 'Siripāda'),
    'bausasa':    ('C', 't',   False, 'Buddha Sāsana'),
    # Sinhala palm-leaf manuscripts, by library
    'sī':         ('C', 'ms',  False, 'Tradición manuscrita cingalesa'),
    'sī.pævi':    ('C', 'sp',  False, 'Ms. Pelmadulla'),
    'sī.pavi':    ('C', 'sa',  False, 'Ms. Paramānanda, Galle'),
    'sī.væa':     ('C', 'sv',  False, 'Ms. cingalés hoja de palma'),
    'sī.selu':    ('C', 'ss',  False, 'Ms. Seluttarārāma'),
    'sī.vaṭ':     ('C', 'vt',  False, 'Ms. Vaṭṭārama Vihāra'),
    'sī.vivi':    ('C', 'vv',  False, 'Ms. Vidurupola Vihāra'),
    'sī.vipi':    ('C', 'vp',  False, 'Ms. Vidyālaṅkāra Pirivena'),
    'sī.kayi':    ('C', 'ky',  False, 'Ms. Kayikāvala Vihāra'),
    'sī.pana':    ('C', 'pn',  False, 'Ms. Panaliya Vihāra'),
    'sī.avi':     ('C', 'av',  False, 'Ms. Mahāvihāra, Ambalangoda'),
    'sī.tovi':    ('C', 'tv',  False, 'Ms. Mahāvihāra, Totagamuwa'),
    'sī.mopa':    ('C', 'mp',  False, 'Ms. Pravacanodaya, Molligoda'),
    'sī.javi':    ('C', 'jv',  False, 'Ms. Jananandārāma, Hikkaduwa'),
    'sī.pāsi':    ('C', 'ps',  False, 'Ms. Siri Siddhatthārāma, Panadura'),
    'sī.kaḍa':    ('C', 'kd',  False, 'Ms. Purāṇa Vihāra, Kadawedduwa'),
    'manupa':     ('C', 'mn',  False, 'Ms. Biblioteca Real (Pattirippuwa), Kandy'),
}
# Commentaries are deliberately ABSENT: `aṭṭhakathā` and `a.*`
# —15 sigla, 820 notes— are not witnesses (Jorge, 2026-08-12). The original
# scheme placed them under `C` as Sinhala subeditions; they appeared here that
# way for one commit and are excluded from this one onward. An aṭṭhakathā is
# another work glossing the text, not a copy of it; its lemma does not report
# a canonical edition's printed reading. `a.pu` ("variant readings of old commentaries")
# is excluded for a second reason: it is also a qualifier, not a witness.
#
# **The only national Sinhala edition is `Cᵉ`, Buddha Jayanti; there is no
# second one** (Jorge, 2026-08-12). Other Sinhala table entries —`Cˢ`, `Cʰ`,
# `Cˢʳ`…— are printed editions, not the national edition, hence none takes `ᵉ`.
#
# This supplies the missing association: commentaries **belong to Hewavitarne**
# (`hemu` → `Cʰ`), the only Sinhala commentary available. A
# `Saddhammapajjotikā` is therefore no longer an orphan without an edition:
# cite it as `Cʰ-a`, with its own name alongside. Resolve it through
# `commentary_siglum`, not `visual_siglum`, so `is_witness` still returns
# false: a commentary is citable and is not a witness, simultaneously.
_COMMENT = {
    'aṭṭhakathā': 'Comentario (Aṭṭhakathā)',
    'a.nid':      'Saddhammapajjotikā (com. al Niddesa)',
    'a.the':      'Paramatthadīpanī (com. a Thera-/Therīgāthā)',
    'a.bud':      'Madhuratthavilāsinī (com. al Buddhavaṃsa)',
    'a.jā':       'Comentario al Jātaka',
    'a.paṭi':     'Saddhammapakāsinī (com. al Paṭisambhidāmagga)',
    'a.dhasaṃ':   'Atthasālinī (com. al Dhammasaṅgaṇī)',
    'a.cari':     'Paramatthadīpanī (com. al Cariyāpiṭaka)',
    'a.suni':     'Paramatthajotikā (com. al Sutta Nipāta)',
    'a.pañca':    'Comentario al Pañcappakaraṇa',
    'a.ne':       'Comentario al Nettippakaraṇa',
    'a.dīni':     'Sumaṅgalavilāsinī (com. al Dīgha Nikāya)',
    'a.vibha':    'Sammohavinodanī (com. al Vibhaṅga)',
    'a.aṅgu':     'Manorathapūraṇī (com. al Aṅguttara Nikāya)',
}
COMMENTARY_CODE = 'hemu'          # Hewavitarne: the only Sinhala commentary

# The digit in `sīmuN` becomes a subscript —`Cˢ₅`—; each entry also has **its
# own name**, editor and year, distinguishing it from its siblings.
# Previously `Cˢ₅` appeared simply as "Edición cingalesa", identical for all
# eleven; now the notation shares a series while the name identifies the
# book, just as all fourteen commentaries share `Cʰ-a`.
#
# The original scheme calls this slot "volume", but these are distinct
# editions —`sīmu10` and `sīmu11` are Mahāniddesa in 1916 and 1933; no
# edition has two volumes of the same book—. Retain the slot name while
# correcting what matters: distinguishing
# the entries.
_EXACT_NAME = {
    'sīmu1':  'Ed. cingalesa, ed. Bentara Saddhātissa Thera, 1910-1929',
    'sīmu2':  'Ed. cingalesa, ed. Beruwala Medhāsiri Mahāthera, B.E. 2472',
    'sīmu3':  'Ed. cingalesa, ed. Baṇḍaramulle Amarasīha Thera',
    'sīmu4':  'Ed. cingalesa, ed. Boruggamuwe Sirirevata Thera',
    'sīmu5':  'Ed. cingalesa, B.E. 2484',
    'sīmu6':  'Ed. cingalesa, Theragāthā, ed. Dharmasena',
    'sīmu7':  'Ed. cingalesa, Bauddha Sammelana (Congreso Budista)',
    'sīmu8':  'Ed. cingalesa, Nædunvihāra, Majjhima Nikāya, 1959',
    'sīmu9':  'Ed. cingalesa, Vijjālaṅkāra Tipiṭaka Maṇḍala',
    'sīmu10': 'Ed. cingalesa, Mahāniddesa-pāḷi, 1916',
    'sīmu11': 'Ed. cingalesa, Mahāniddesa-pāḷi, 1933',
}

REGION = _sig.REGION



def visual_siglum(siglum: str, text: str = '') -> Optional[tuple]:
    """`'sīmu5'` → `('Cˢ₅', 'Edición cingalesa', 'Sri Lanka (cingalesa)')`.

    `texto='com'` or `'sub'` formats that witness's commentary or
    subcommentary: `Bᵉ-a` the Burmese aṭṭhakathā, `Bᵉ-ṭ` its ṭīkā (Jorge,
    2026-08-12). **A suffix on a witness, not another witness** —like
    porāṇa's `-p` in the Thai apparatus: it identifies the witness's text,
    not the reader. Thus commentaries are absent from `_SIGLUM`: an unattached
    aṭṭhakathā without an edition identifies no witness.

    Return None for non-witnesses —references to other works, qualifiers,
    unexplained sigla—: no reader is identified, and returning a witness
    siglum would invent one.

    **The trailing digit is read as VOLUME** (`sīmu5` → volume 5 of `sīmu`),
    following the original scheme. The BJT's own glosses contradict this:
    `sīmu1` is Bentara Saddhātissa Thera's edition (1910–29), `sīmu2` is
    Beruwala Medhāsiri Mahāthera's, with a different editor; `sīmu10` and
    `sīmu11` are the SAME work —Mahāniddesa— in 1916 and 1933, not two volumes
    of one edition. Eleven sigla, 1,698 notes. Retained because this is the
    existing scheme and changing it requires Jorge's decision; the distinction
    is preserved because each entry retains its digit.
    """
    v = _sig.visual(_SIGLUM, siglum, text, con_digito=True)
    if v and siglum in _EXACT_NAME:
        return v[0], _sig.describe(_EXACT_NAME[siglum], text), v[2]
    return v


def commentary_siglum(siglum: str) -> Optional[tuple]:
    """`'a.nid'` → `('Cʰ-a', 'Saddhammapajjotikā (com. al Niddesa)', …)`.

    The commentary belongs to Hewavitarne, the only Sinhala commentary
    available, and is written with its suffix. Deliberately separate from
    `visual_siglum`: a commentary is **citable but not a witness**. Returning
    it there would make `is_witness`, defined by having a siglum, return true.
    Both properties must remain expressible simultaneously.

    Return None for anything other than a commentary, including `a.pu`:
    that is a qualifier —"variant readings of old commentaries"—, not a
    specific commentary one can consult.
    """
    name = _COMMENT.get(siglum)
    if name is None:
        return None
    visual, _theirs, region = visual_siglum(COMMENTARY_CODE, 'com')
    return visual, name, region


def clase(siglum: str) -> str:
    """Classify a siglum: what it does and does not permit.

    'edición impresa' and 'manuscrito' name a WITNESS and may carry a reading.
    'calificador' identifies the reading category, not its reader. 'otra obra'
    and 'comentario' are references: the apparatus points to a passage elsewhere,
    not a witness's variant. 'sin glosa' marks what the edition does not explain:
    cite unchanged and state the uncertainty; never guess.
    """
    s = siglas().get(siglum)
    if s is None:
        return 'desconocida'
    gloss = s[2]
    if not gloss.strip():
        return 'sin glosa'
    if siglum in _QUALIFIERS:
        return 'calificador'
    if siglum == 'aṭṭhakathā' or siglum.startswith('a.'):
        return 'comentario'
    if siglum in _WORKS:
        return 'otra obra'
    if 'MS' in gloss or 'manuscript' in gloss.lower():
        return 'manuscrito'
    if re.search(r'\bed(ition|\.)', gloss):
        return 'edición impresa'
    return 'desconocida'


def is_witness(siglum: str) -> bool:
    """Does this siglum name a reader, or refer elsewhere?

    A witness is exactly what the siglum scheme names. Deliberately one
    source of truth: deciding witness status separately from assigning sigla
    could make the answers diverge, and this project has documented the
    cost of measuring with two standards.

    Exclude references to other canonical works (`the` Theragāthā and twelve
    others), commentaries (`aṭṭhakathā` and `a.*`), qualifiers and unexplained
    entries. None names a reader: some point to parallel passages; others
    gloss the text rather than transmit it.
    """
    return visual_siglum(siglum) is not None


_NOTE_REGEX = re.compile(r'^(\*|\d+)\.\s*(.*)$', re.S)


def parse_note(nota: str) -> tuple:
    """"1. Byāpādo – machasaṃ, syā" → ('1', (('Byāpādo', ('machasaṃ','syā')),)).

    The usual form is "number. reading – sigla", with comma-separated
    sigla; 1,565 of 1,572 sampled notes follow it. Notes without a dash are
    editorial statements —"Machasaṃ natthi", absent in Chaṭṭhasaṅgāyana—;
    no reading is available, so return their sigla with an empty reading
    rather than inventing one.
    """
    m = _NOTE_REGEX.match((nota or '').strip())
    if not m:
        return ()
    num, rest = m.group(1), m.group(2).strip()
    known = siglas()
    parts = re.split(r'\s+[–—-]\s+', rest, maxsplit=1)
    if len(parts) == 2:
        reading, tail = parts
    else:
        reading, tail = '', rest
    hallada = tuple(s for s in re.split(r'[,\s]+', tail.strip(' .'))
                    if s.lower() in known)
    if not hallada:
        return ()
    return (num, ((reading.strip(' .‘’\''), tuple(s.lower() for s in hallada)),))


@dataclass(frozen=True)
class Note:
    """A BJT apparatus entry, with its location and attributed witnesses."""
    numero: str                    # footnote call number, '1' or '*'
    palabra: int                   # body word position of the call
    readings: tuple = ()           # ((reading, (sigla,)), …) — ALREADY normalized
    annotated: int = -1
    # **The annotated word's index in the text this module
    # returns** (Jorge, 2026-08-14). All three editions parsing their
    # apparatus provide this field with the same name and meaning, so consumers
    # need not know that this edition attaches calls to words whereas the VRI does not.
    # `palabra` still records what the EDITION prints —the call's position,
    # counting through the annotated word inclusively—, a different quantity,
    # hence the separate fields. -1 if it could not be located.

    @property
    def ediciones(self) -> tuple:
        """Readings attributed to an EDITION held by this project."""
        return tuple((lec, tuple(EDITION[s] for s in sig if s in EDITION))
                     for lec, sig in self.readings
                     if any(s in EDITION for s in sig))

    def __str__(self) -> str:
        return f'[{self.numero} → palabra {self.palabra}] ' + '; '.join(
            f'{lec or "(sin lectura)"} ({" ".join(sig)})' for lec, sig in self.readings)


@dataclass(frozen=True)
class Page:
    book: str
    page_no: int
    entries: tuple[Entry, ...] = field(repr=False, default=())
    footnotes: tuple[str, ...] = ()

    @property
    def crudo(self) -> str:
        """The body as written by the edition, with its own markup.

        `text` already uses common notation, as required by the ground rule.
        Here retain what exists ONLY in the original: emphasis `**…**`,
        highlighting, forced line break `↴` and, crucially, critical apparatus
        calls `{1}` attached to their annotated words, allowing positions
        to be read rather than inferred.
        """
        return '\n'.join(e.text for e in self.entries if e.is_body)

    @property
    def text(self) -> str:
        """Page body —prose and verse, without headings—, **already in common
        notation** (Jorge, 2026-08-14).

        `fold_case=False`: normalize NOTATION at the boundary, not case or
        punctuation. This edition uses initial capitals, which composition
        must preserve.
        """
        t = pn.normalize(self.crudo, 'bjt', fold_case=False, libro=self.book)
        _corr.declare(t, 'bjt')              # before normalization
        return t

    @property
    def headings(self) -> tuple[str, ...]:
        """Headings, also in common notation: they are Pāli, like the body."""
        return tuple(pn.normalize(e.text, 'bjt', fold_case=False)
                     for e in self.entries if e.is_title)

    @property
    def apparatus(self) -> tuple:
        """Page apparatus: each note with its location and readings.

        Of the four editions, this one makes location easiest: the call is
        **attached to its annotated word** —`vyāpādo{1}`—, so the position is
        read rather than inferred or estimated. Braces do not count as a
        word: they are a mark, not text.

        A call without its note, or vice versa, is silently omitted.
        """
        body = clean(self.crudo, keep_anchors=True)
        toks = body.split()
        where = {}
        for k, tok in enumerate(toks):
            marks = _BRACES.findall(tok)
            if not marks:
                continue
            # **Position uses coordinates of this module's RETURNED text**,
            # not the raw text. Braces attach to a word, so their removal
            # does not change the count — but layout markup can:
            # the forced break `↴` is a standalone token.
            # Counting the already normalized prefix is independent of what
            # normalization removes, hence counting this way rather than subtracting.
            #
            # Count INCLUDING the annotated word, the historical meaning of
            # this field: `palabra` is not its index. Jayanti prints
            # `anubaddhā{1} honti` and gives 75 for a note on
            # `anubaddhā`, whose index is 74.
            position = len(pn.normalize(_BRACES.sub('', ' '.join(toks[:k + 1])),
                                   'bjt', fold_case=False).split())
            for m in marks:
                where.setdefault(m.strip('{}'), position)
        out = []
        for note in self.footnotes:
            leida = parse_note(note)
            if not leida:
                continue
            num, readings = leida
            if num in where:
                ls = tuple((pn.lectura(l, 'bjt'), s) for l, s in readings)
                out.append(Note(num, where[num], ls, max(0, where[num] - 1)))
        return tuple(out)

    def __str__(self) -> str:
        return f'{self.book}:{self.page_no}'


# ---------------------------------------------------------------- corpus
def _names() -> list[str]:
    if not os.path.isdir(CORPUS):
        raise BJTError(f'no encuentro el corpus en {CORPUS}. Constrúyelo con '
                       f'`python3 build_bjt.py` (lee ../SuttaCAT/corpus)')
    return sorted(f[:-5] for f in os.listdir(CORPUS) if f.endswith('.json'))


@lru_cache(maxsize=16)
def _book(name: str) -> dict:
    path = os.path.join(CORPUS, f'{name}.json')
    if not os.path.exists(path):
        raise BJTError(f'no conozco el libro {name!r}; prueba con bjt.books()')
    with open(path) as fh:
        return json.load(fh)


#: **A horizontal rule is not text** (Jorge, 2026-11-10): tipitaka.lk has five entries
#: containing only `<hr/>` (Pārājika pp. 204, 224; Kathāvatthu pp. 404, 406, 410); one reached
#: XML as "Cᵉ inserts hr". Keep the entry but empty it: correction layers and review
#: sheets cite its position.
_DASH = '<hr/>'


def _entries(raw: list) -> tuple[Entry, ...]:
    out = []
    for e in raw:
        text = e.get('text', '')
        # a frozen dataclass sets each field through `object.__setattr__`: 250,000 entries a process
        entry = object.__new__(Entry)
        entry.__dict__.update(type=e.get('type', ''), text='' if text.strip() == _DASH else text,
                              level=e.get('level', 0), no_audio=bool(e.get('noAudio')))
        out.append(entry)
    return tuple(out)


LAYER = project_path('revision-bjt', 'capa.json')
#: separate Dhammapada layer (written by `revisa_bjt_dhp.py`, 2026-10-23)
DHP_LAYER = project_path('revision-bjt', 'dhp-capa.json')
#: Dīgha: Ce-only notes Jorge answered "difiere" (`revisa_ce_sola.py`, 2026-10-24)
DN_LAYER = project_path('revision-bjt', 'dn-capa.json')
#: Majjhima: corrections Jorge supplied on 2026-10-27, "until they update them"
MN_LAYER = project_path('revision-bjt', 'mn-capa.json')
#: SN/DN/AN corrections Jorge sent months earlier (2026-10-27, "yes, add to the layer"; `enviadas-antes.tsv`)
SENT_LAYER = project_path('revision-bjt', 'enviadas-capa.json')
#: Majjhima /ce-sola-mn: Jorge's "difiere" answers of 2026-10-27, awaiting submission
MN_ALONE_LAYER = project_path('revision-bjt', 'mn-ce-sola-capa.json')
#: Aṅguttara /ce-sola-an: Jorge's "difiere" answers of 2026-10-28, awaiting submission
AN_ALONE_LAYER = project_path('revision-bjt', 'an-ce-sola-capa.json')
#: Khuddaka /ce-sola-kn: Jorge's "difiere" answers of 2026-10-29, awaiting submission
KN_ALONE_LAYER = project_path('revision-bjt', 'kn-ce-sola-capa.json')
#: Saṃyutta /ce-sola-sn: Jorge's "difiere" answers, added to the layer on 2026-11-02
SN_ALONE_LAYER = project_path('revision-bjt', 'sn-ce-sola-capa.json')
#: /ce-sola-kn2 (Bv, Cp, Ja, Ps, Nett, Peṭ), /ce-sola-vin and /ce-sola-abh: all of Jorge's
#: "difiere" answers with a corrected form, sent or not (Jorge, 2026-11-18)
KN2_ALONE_LAYER = project_path('revision-bjt', 'kn2-ce-sola-capa.json')
VIN_ALONE_LAYER = project_path('revision-bjt', 'vin-ce-sola-capa.json')
ABH_ALONE_LAYER = project_path('revision-bjt', 'abh-ce-sola-capa.json')
#: apply correction layer on reading (`False`: unchanged corpus text)
WITH_LAYER = True


@lru_cache(maxsize=1)
def _layer() -> dict:
    """`{(book, page): {seq: (before, after)}}` from `revision-bjt/capa.json`."""
    out = {}
    for path in (LAYER, DHP_LAYER, DN_LAYER, MN_LAYER, SENT_LAYER, MN_ALONE_LAYER,
                 AN_ALONE_LAYER, KN_ALONE_LAYER, SN_ALONE_LAYER, KN2_ALONE_LAYER,
                 VIN_ALONE_LAYER, ABH_ALONE_LAYER):
        if not os.path.exists(path):
            continue
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
        for x in d.get('correcciones', []):
            from foureditions.review.scan_policy import facsimile
            if not facsimile(f'bjt:{x["archivo"]}:{x["pagina"]}'):
                continue
            pag = out.setdefault((x['archivo'], x['pagina']), {})
            previa = pag.get(x['seq'])
            pag[x['seq']] = (x['antes'], x['despues']) if previa is None \
                else (x['antes'], _junta(previa, (x['antes'], x['despues']), path))
    return out


def _junta(a: tuple, b: tuple, path: str) -> str:
    """Two layers correct the same entry: combine both corrections.

    Each layer stores a whole entry (`before` → `after`), so the second
    formerly overwrote the first: on MN III p. 32 (`mn-3`, entry 2),
    `mn-capa.json` corrects `Ahamaññattra` and `mn-ce-sola-capa.json` corrects
    `aññattra vedanāya`; reading retained only the latter (2026-10-28).
    Apply both sets of word changes to the same `before`; if they modify
    the same words differently, report the conflict without choosing.
    """
    import difflib
    if a[0] != b[0]:
        raise ValueError(f'{os.path.basename(path)}: dos capas corrigen la misma entrada '
                         f'partiendo de textos distintos')
    base = a[0].split(' ')
    changes = []
    for after in (a[1], b[1]):
        d = after.split(' ')
        changes += [(i1, i2, d[j1:j2]) for op, i1, i2, j1, j2 in
                    difflib.SequenceMatcher(None, base, d, autojunk=False).get_opcodes()
                    if op != 'equal']
    unique = sorted(set((i1, i2, tuple(t)) for i1, i2, t in changes))
    for (i1, i2, t), (k1, k2, u) in zip(unique, unique[1:]):
        if k1 < i2 or (k1 == i1 == i2 == k2):
            raise ValueError(f'{os.path.basename(path)}: dos capas corrigen las mismas '
                             f'palabras de una entrada de modo distinto: {t} / {u}')
    out = list(base)
    for i1, i2, t in reversed(unique):
        out[i1:i2] = list(t)
    return ' '.join(out)


def layer_state() -> dict:
    """Count applied layer corrections, corrections already present in the
    corpus (incorporated by tipitaka.lk), and mismatches (line changed
    otherwise): `{'aplicadas': n, 'incorporadas': [...], 'no_casan': [...]}`."""
    out = {'aplicadas': 0, 'incorporadas': [], 'no_casan': []}
    for (name, n), cs in _layer().items():
        crudas = {p['pageNum']: p for p in _book(name)['pages']}.get(n)
        es = (crudas or {}).get('entries', [])
        for seq, (before, after) in cs.items():
            t = es[seq].get('text', '') if seq < len(es) else None
            if t == before:
                out['aplicadas'] += 1
            elif t == after:
                out['incorporadas'].append(f'{name}:{n}:{seq}')
            else:
                out['no_casan'].append(f'{name}:{n}:{seq}')
    return out


def _with_layer(name: str, n: int, raw: list) -> list:
    cs = _layer().get((name, n))
    if not cs:
        return raw
    raw = [dict(e) for e in raw]
    for seq, (before, after) in cs.items():
        if seq < len(raw) and raw[seq].get('text', '') == before:
            raw[seq]['text'] = after
    return raw


#: All 285 books at once (2026-11-01: 197 MB, 2 s to read all): collation schedules
#: the longest units first and jumps between books.
@lru_cache(maxsize=1024)
def _pages(name: str, sin_capa: bool = False) -> dict[int, Page]:
    layer = WITH_LAYER and not sin_capa
    return {p['pageNum']: Page(name, p['pageNum'],
                               _entries(_with_layer(name, p['pageNum'], p.get('entries', []))
                                        if layer else p.get('entries', [])),
                               tuple(e.get('text', '') for e in p.get('footnotes', [])))
            for p in _book(name)['pages']}


@lru_cache(maxsize=None)
def books() -> tuple[Book, ...]:
    """The 285 corpus books, alphabetically by identifier."""
    out = []
    for n in _names():
        ps = _pages(n)
        nums = sorted(ps)
        out.append(Book(n, _title(n), nums[0] if nums else 0,
                        nums[-1] if nums else 0, len(nums)))
    return tuple(out)


def _title(name: str) -> str:
    """Book name, inferred from its first page's headings.

    BJT format has no title: only printed headings, ordered from general
    to specific. Discard the piṭaka name (first, repeated in hundreds of
    books), the "Namo tassa" formula and sutta numbers; join the next
    three headings.
    """
    ps = _pages(name)
    if not ps:
        return ''
    first = ps[sorted(ps)[0]]
    headings = [clean(e.text).strip() for e in first.entries
               if e.is_title and not e.no_audio and e.text.strip()
               and 'namo tassa' not in e.text.lower()]
    return ' · '.join(headings[1:4]) if len(headings) > 1 else (headings[0] if headings else '')


def book(name: str) -> Book:
    n = str(name).strip()
    n = n[:-5] if n.endswith('.json') else n
    for b in books():
        if b.name == n:
            return b
    raise BJTError(f'no conozco el libro {name!r}; prueba con bjt.books()')


@lru_cache(maxsize=None)
def step(name: str) -> int:
    """Step between a file's consecutive page numbers: 2, BJT numbering leaves; 1 in the
    seven Paṭṭhāna files, numbered in increments of one."""
    nums = sorted(_pages(name))
    return nums[1] - nums[0] if len(nums) > 1 else 2


def order_key(name: str) -> tuple:
    """A corpus file's sort key in reading order: an-3, an-3-2, an-3-3.

    The number in the name says where the file starts —`an-3` the third
    nipāta, `kn-jat-22-6` the sixth section of the Mahānipāta— and only sorts if it is
    read AS A NUMBER: as text, `kn-jat-5` goes after `kn-jat-22` and the Jātaka
    would be read backwards. The prefix is not a single word either since there is
    Khuddaka (`kn-jat`), so it is split by the numeric tail and not by a
    letter pattern.
    """
    parts = name.split('-')
    nums = []
    while parts and parts[-1].isdigit():
        nums.insert(0, int(parts.pop()))
    return ('-'.join(parts), tuple(nums))


@lru_cache(maxsize=None)
def following(name: str) -> tuple:
    """The files of the same book after `name`, in reading order.

    The Parivāra is `vp-pv`, `vp-pv-2`, `vp-pv-5`, `vp-pv-14`: `following('vp-pv-2')` is
    `('vp-pv-5', 'vp-pv-14')`. The book is the text prefix of `order_key` —`vp-prj`,
    `vp-pct`, `vp-pv`, `ap-pat`, `an`, `sn`, `kn-jat`—: each khandha of the Vinaya and each
    book of the other collections is a book of its own. Page numbers are not compared:
    they begin again inside a book (`vp-pv-5` opens at page 2).
    """
    pre, propio = order_key(name)
    return tuple(n for n in sorted(_names(), key=order_key)
                 if order_key(n)[0] == pre and order_key(n)[1] > propio)


# ---------------------------------------------------------------- reading
def page(name: str, page_no: int, sin_capa: bool = False) -> Optional[Page]:
    """A BJT page, or None if absent. `sin_capa`: unchanged corpus text,
    without `revision-bjt/capa.json` corrections."""
    return _pages(book(name).name, sin_capa).get(int(page_no))


def pages(name: str, first: Optional[int] = None,
          last: Optional[int] = None) -> Iterator[Page]:
    """Iterate a book's pages in order, optionally bounded."""
    ps = _pages(book(name).name)
    for n in sorted(ps):
        if (first is None or n >= first) and (last is None or n <= last):
            yield ps[n]


def text(name: str, first: Optional[int] = None, last: Optional[int] = None) -> str:
    """Continuous text of a book or page range.

    In common notation, like all text returned here, with no alternative
    available: variant analysis does not need the edition's markup.
    """
    return '\n'.join(p.text for p in pages(name, first, last) if p.text)


def at(location: str) -> Optional[Page]:
    """Resolve a foureditions `book:page` locator ('an-3:264').
    Without a page, return the book's first page."""
    name, _, num = location.partition(':')
    if not num:
        ps = list(pages(name))
        return ps[0] if ps else None
    return page(name, int(num))


def footnotes(name: str, page_no: Optional[int] = None) -> list[str]:
    """Editorial notes for a page or the whole book."""
    if page_no is not None:
        p = page(name, page_no)
        return list(p.footnotes) if p else []
    return [n for p in pages(name) for n in p.footnotes]


# ---------------------------------------------------------------- markup
_MARKS = re.compile(r'\*\*|##|__|~~')
_BRACES = re.compile(r'\{[^}]*\}')
_JUMP = re.compile('↴')


def clean(text: str, keep_anchors: bool = False) -> str:
    """Remove layout markup: emphasis `**…**`, highlighting `##…##`,
    underline `__…__`, strikethrough `~~…~~` and forced line break `↴`.

    Braces `{1}` `{*}` are critical apparatus calls attached to annotated
    words; keep_anchors=True preserves them for locating notes.
    """
    t = _MARKS.sub('', text or '')
    t = _JUMP.sub('\n', t)
    if not keep_anchors:
        t = _BRACES.sub('', t)
    return re.sub(r'[ \t]{2,}', ' ', t).strip()


# ---------------------------------------------------------------- search
@dataclass(frozen=True)
class Hit:
    book: str
    page_no: int
    text: str


def search(pattern: str, name: Optional[str] = None, limit: int = 50,
           regex: bool = False) -> list[Hit]:
    """Search body text, already in Roman script. Default: literal
    substring; regex=True compiles the pattern.

    No index: scans the corpus (285 books, 77 MB), so the first call is
    slower; later calls use the cache of previously read books.
    """
    rx = re.compile(pattern if regex else re.escape(pattern))
    objetivo = [book(name)] if name else list(books())
    out: list[Hit] = []
    for b in objetivo:
        for p in pages(b.name):
            for e in p.entries:
                if e.is_body and rx.search(e.text):
                    out.append(Hit(b.name, p.page_no, e.text))
                    if len(out) >= limit:
                        return out
    return out


def _run_as_main():
    import sys
    args = sys.argv[1:]
    if not args:
        for b in books():
            print(b)
    else:
        p = at(args[0])
        if p is None:
            print(f'no encuentro {args[0]!r}')
        else:
            if p.headings:
                print(' / '.join(clean(h) for h in p.headings))
            print(f'── {p} ──')
            print(clean(p.text))
            if p.footnotes:
                print('\n[notas]\n' + '\n'.join(clean(n) for n in p.footnotes))


if __name__ == '__main__':
    _run_as_main()
