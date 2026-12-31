#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""collated — VRI XML for the Tipiṭaka with our apparatus inserted.

    python3 -m foureditions.apparatus.collated s0201m                # one file
    python3 -m foureditions.apparatus.collated --all                 # full corpus
    python3 -m foureditions.apparatus.collated --all --files s0103m,s0202m
    python3 -m foureditions.apparatus.collated --all --no-review     # without the reviewer
    python3 -m foureditions.apparatus.collated --all --no-filter     # include unproved claims, marked
    python3 -m foureditions.apparatus.collated --all --with-subvariants  # include apparatus reports
    python3 -m foureditions.apparatus.collated --all --no-mark       # skip agree3/agree2 and post-marking
    python3 -m foureditions.apparatus.collated --all --review-all    # ignore cached verdicts
    python3 -m foureditions.apparatus.collated --all --no-cache      # disable collation and inter-round caches
    python3 -m foureditions.apparatus.collated --all --progress      # units and phases on stderr

The reviewer caches verdicts by unit (`informes/veredictos-por-unidad.json`).
Subsequent passes reuse them for units whose notes are unchanged, reviewing
only changed units. `--review-all` ignores the cache.

With the reviewer (the default), claims contradicted by `revision.py` and
lacking literal witness support are NOT written: they go to
`REVISION-MANUAL.tsv`, with counts in `REVISION.md`, both beside the XML.

Copy each `vri-xml/<file>.mul.xml` to `tipitaka-collated/<file>.mul.xml`
**without changing the original**, adding `<note>` elements like the VRI's
own apparatus; viewers display them in braces. The added format is fixed in
`tipitaka-collated/plantilla.xml`. Two kinds:

- `<note type="collation" n="…" q="…">`, one per apparatus entry, **attached
  to the last word of its lemma**. Minimal entry text: a bracketed lemma if
  longer than one word (`ayañhi … aññamaññassa] Eᵉ absent`), sigla and reading,
  with the COMPLETE word (not intended for print). `q` is the reliability
  score; attributes cite each edition's page (`Be="1.72" Ce="1.136" Ee="1.56"`).
  `inserts …pe…` has its own note, without lemma, after the word preceding
  the witness's mark. Subvariants (`Xᵉ ᵛ·ˡ·`) come from VRI, PTS and BJT
  apparatuses; the Thai apparatus is unused.
- `<note type="collation-unit">`, one per unit, before its first word:
  the unit's location in each edition and its collation/quarantine status.

**Note placement.** The `tex.py` apparatus locates entries by base collation
word positions (`lema_base` in the record). Traverse raw XML outside tags
and VRI `<note>` elements, normalizing each word as collation does
(`pali_norm.normalize` and `collate._for_collation`), then seek the entire
base as a contiguous sequence. If absent or out of order, leave the unit
unchanged and report it. Each note thus receives an exact original character
position.

**Guarantee.** Removing all additions recovers the original byte for byte;
check before writing each file and refuse to write on failure.
"""
from __future__ import annotations
# Runs compiled by Cython when its compiled copy is sealed to this very source
# (`PLAN-cython-colacion.md`, phase 7; `accelerators/pure.py`).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.collated')
from foureditions.alignment import own_path
from foureditions.config.runtime import workspace_root, project_path, output_path, module_file, resource_path, kept_in_run, code_files, logical_name, dependency_files

from foureditions.config.runtime import keep_to_cores, workers as workers_of_the_run
from foureditions.config import ram

import bisect
import collections
import functools
import hashlib
import itertools
import json
import os
import pickle
import re
from . import printed_text
from .publication import _publish, _publish_copy
import shutil
import sys
import tempfile
import time
import unicodedata
from xml.etree import ElementTree

ROOT = workspace_root()
SOURCE = project_path('vri-xml')
# Output location. `COLACIONADA_DESTINO` overrides it for a complete trial
# run without changing the edition (environment inherited by processes).
# **Regeneration works separately** (Jorge, 2026-10-27: "review depends directly
# on the current JSON files… regeneration can proceed while work continues
# with existing data"): `main` writes to `.regeneracion/` (`FOUREDITIONS_SALIDAS`,
# inherited by processes), publishing to `tipitaka-collated/` and `informes/` only on success.
OUTPUTS = os.environ.get('FOUREDITIONS_SALIDAS') or ROOT
TARGET = os.environ.get('COLACIONADA_DESTINO') or output_path('tipitaka-collated')


#: `--progreso`: report units and phases on stderr, without affecting the fingerprint
#: or generated output.
PROGRESS = False


def _progress(mensaje: str) -> None:
    """Unbuffered progress message on stderr, only with `--progreso`."""
    if PROGRESS:
        print(f'[{time.strftime("%H:%M:%S")}] {mensaje}', file=sys.stderr, flush=True)
# Also Sutta Nipāta (Jorge, 2026-10-16: "Sutta Nipāta MUST be collated, like
# the four nikāyas"), VRI file `s0505m`; and Thag/Thig (Jorge,
# 2026-10-18), `s0508m`/`s0509m`, already released from quarantine.
# Also Dhammapada (Jorge, 2026-10-23: "add Dhammapada to collation and XML
# generation"), `s0502m`: 26 units, one per vagga; Khuddakapāṭha (Jorge, 2026-10-24:
# "the three steps"), `s0501m`: 9 units, one per chapter; Udāna (Jorge, 2026-10-26:
# "start with Udāna"), `s0503m`: 80 suttas; Itivuttaka (Jorge, 2026-10-26:
# "continue with Itivuttaka"), `s0504m`: 112 suttas; Vimānavatthu (Jorge, 2026-10-26:
# "continue with Vimānavatthu"), `s0506m`: 85 vimānas; Thera-apadāna (Jorge, 2026-10-26:
# "continue with Thera-apadāna"), `s0510m1`/`s0510m2`: 563 apadānas (Therī-apadāna,
# sharing `s0510m2`, followed later: Jorge, 2026-10-26, "continue with Thī-apadāna", 40 rows);
# Petavatthu (Jorge, 2026-10-26: "the three steps"), `s0507m`: 51 petavatthus; both
# Niddesas (Jorge, 2026-10-26: "release Cūḷaniddesa and Mahāniddesa from quarantine"), `s0515m`
# (16 niddesas), `s0516m` (19 rows, excluding 4 duplicates); Cariyāpiṭaka (Jorge,
# 2026-10-29: "work on Cariyāpiṭaka", "all three"), `s0512m`: 35 cariyas; Jātaka
# (Jorge, 2026-10-29: "verses only"), `s0513m`/`s0514m`: 547 jātakas, PTS verses only; Buddhavaṃsa (Jorge,
# 2026-10-29: "work on Buddhavaṃsa"), `s0511m`: 29 chapters; Paṭisambhidāmagga
# (Jorge, 2026-10-29: "continue with Paṭisambhidāmagga"), `s0517m`: mātikā plus 30 kathās;
# Nettippakaraṇa (Jorge, 2026-10-30: "continue with XML"), `s0519m`: 37 sections, no Thai or
# PTS (witnesses are Sinhala and Ms); likewise Peṭakopadesa (Jorge, 2026-10-30), `s0520m`
# (VRI `.nrf.xml`, see `_source`): 9 bhūmis plus Pakiṇṇakaniddesa split from the seventh;
# Milindapañha (Jorge, 2026-10-30: "yes" to XML), `s0518m` (`.nrf.xml`): 248 sections,
# no Thai or Sinhala (witnesses are GRETIL PTS and Ms).
NIKAYAS = ('DN', 'MN', 'SN', 'AN', 'Khp', 'Dhp', 'Ud', 'Iti', 'Snp', 'Vv', 'Pv', 'Thag', 'Thig', 'Tha-ap',
           'Thī-ap', 'Bv', 'Cp', 'Ja', 'Nidd I', 'Nidd II', 'Ps', 'Nett', 'Peṭ', 'Mil', 'Vin',
           'Dhs', 'Vibh', 'Dhātuk', 'Kv', 'Yam', 'Paṭṭh')
PREFIXES = ('s01', 's02', 's03', 's04', 's0501', 's0502', 's0503', 's0504', 's0505', 's0506', 's0507',
            's0508', 's0509', 's0510', 's0511', 's0512', 's0513', 's0514', 's0515', 's0516', 's0517', 's0519', 's0520', 's0518',
            'vin',   # Vinaya (2026-11-01: "do the whole list"): `vin01m`, `vin02m1`…`m4`, 811 sections
            'abh')   # Abhidhamma (2026-11-01: "the same work… with Abhidhamma"): `abh01m`…`abh03m11`

os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')

from foureditions.alignment import collate as co                 # noqa: E402
from foureditions.verification import visual_criterion as cvis       # noqa: E402
from foureditions.rendering import facsimile                          # noqa: E402
from foureditions.alignment import pali_norm as pn               # noqa: E402
from foureditions.alignment import sequences                    # noqa: E402
from foureditions.alignment import elementary                   # noqa: E402
from foureditions.alignment.elementary import quoteattr, escape    # noqa: E402
from foureditions.alignment import dop_references as rd         # noqa: E402

_LABEL = re.compile(r'<[^>]+>|[^<]+')
#: compiled here, not at each call: asked once or more per note and witness
_RAW_WORD = re.compile(r'\S+')
_PLAIN_WORD = re.compile(r'(\w+)\W*')
_SPACES = re.compile(r'\s+')
_TEX_ENTRY = re.compile(r'^\\entrada\w+\{[^}]*\}\{')
_TEX_VL = re.compile(r'\\textsuperscript\{\\,v\.l\.\}')
_TEX_RAISED = re.compile(r'\\textsuperscript\{([a-z]+)\}')
_TEX_ITALIC = re.compile(r'\\emph\{([^}]*)\}')
_ATTRIBUTE = re.compile(r' (\w+)="([^"]*)"')
_ATTRIBUTE_NAME = re.compile(r' (\w+)="')
_KE_SHEET = re.compile(r'Kh (\d+):(\d+)')
_NUMBER_OF = re.compile(r'n="([^"]*)"')
_LEMMA_OF = re.compile(r'(?:lemma|after)="([^"]*)"')
_PB = re.compile(r'<pb\s+ed="(\w)"\s+n="([^"]+)"')
#: **Erroneously regressive VRI page marks to ignore** (D4, Jorge, 2026-10-26:
#: "correct this through exceptions in the corresponding algorithms"). Leave VRI
#: unchanged; its page reader skips these two `(edition, previous mark, current mark)` cases.
#: Checked against Thai text (each page starts where its opening matches VRI):
#:  · AN 4.194 (`s0402m3`, word 37080): after `T 2.0266` —text starts at 37065— reverts
#:    to `T 2.0265`, starting at 36922; page 267 starts at 37193. Discard the mark at 37080.
#:  · Vv (`s0506m`, word 333): after `T 0.0005` —page 5 text starts at word 313—
#:    reverts to `T 0.0004`, starting at 223; page 4 opening repeats at 332
#:    (repeated vimāna formula), page 6 is marked at 405. Discard the mark at 333.
PB_IGNORED = {('T', '2.0266', '2.0265'), ('T', '0.0005', '0.0004')}


def ignore_pb(ed: str, anterior, n: str) -> bool:
    """Is this an erroneously regressive VRI page mark (`PB_IGNORED`)?"""
    return (ed, anterior, n) in PB_IGNORED
_TAIL = re.compile(r'(?:…pe…|…|[^\w])+$')
_APP = re.compile(r'<app [^>]*>(?:<rdg[^>]*/>)*</app>')
_OURS = re.compile(r'<note type="collation(?:-unit|-sources|-dop)?"[^>]*>.*?</note>'
                       r'|<seg type="collation(?:-sub)?" n="\d+"(?: wit="[^"]*")?>|</seg>', re.S)
#: **Notes within another note** (Jorge, 2026-10-16: "note numbers per segment
#: and subsegment"; "for all cases"; "at the end, under the same number… °word°").
#: When one note's lemma was wholly contained in another, composition discarded
#: one. With `NEST` (`tex.NEST`, XML only; PDF unchanged), place the inner note
#: within the outer note, sharing its number, enclosing its reading in `°`:
#: `Sᵉ vītarāgassa …; Ms °vigatacchandassa°` (`Ms omits °lema°` for an
#: omission). Mark its words within the outer lemma using
#: `<seg type="collation-sub" n="N">`. Partial overlaps remain unchanged.
#: **Superseded by `HARMONIZE`** (2026-10-28): inactive when that is enabled.
NEST = True
#: **Overlapping notes harmonized into one** (Jorge, 2026-10-28: "notes should
#: not overlap; harmonize them in one tag spanning the whole lemma with one
#: underline"; "that single rule is simpler and more intuitive"): notes sharing
#: a word —including Ms notes and contained notes— become one over their
#: combined lemmas (`tex.HARMONIZE`; PDF unchanged).
HARMONIZE = True
#: **The lemma is trimmed to what the witnesses left in the note need** (Jorge,
#: 2026-11-21: "repara el mecanismo"). The collation groups touching differences
#: of several witnesses under one lemma (DN 7: Sᵉ `passati na` and Kᵉ omitting
#: `yo so āvuso bhikkhu evaṃ jānāti evaṃ passati`), and so does `HARMONIZE`; when
#: the quality control sets a witness aside, the others kept its lemma and their
#: readings carried the base words around their own difference (the published
#: XML of 2026-11-20 had 424 such notes, 3,070 words too many). After the claims
#: are decided, each note keeps only the words where some remaining witness
#: differs: the words that every remaining reading shares with the lemma at its
#: start and its end go (exact word equality, in collation form); a pure
#: insertion hangs from the word before it; a silence keeps its lemma. Nothing is
#: decided anew: scores, rules and set-aside claims are those of the wide lemma.
#: Not applied where it is undefined: `throughout`, `inserts …pe…`, `in full`.
#: XML only (the PDF does not set witnesses aside).
TRIM_LEMMA = True
#: **No `throughout`** (Jorge, 2026-10-28: "throughout can be removed if we
#: simply mark a little more"): one note per occurrence (`tex.COLLAPSE_ALWAYS`).
THROUGHOUT = False
#: **Mark annotated words** (Jorge, 2026-10-15: "add an XML tag to
#: pathaviṃ pathavito and annotated words, for underlining or coloring…
#: keep information short, since it is digital"). Enclose each reading note's
#: lemma in `<seg type="collation" n="N">`, using its note number;
#: omit the lemma from the note. Where wrapping would break XML —crossing
#: another tag boundary or partially overlapping another lemma— retain it
#: in the note as before (`visible_lemma`). VRI has no `<seg>`; removing them restores it.
MARKED_LEMMA = True
COMPLETE = True     # True: each entry retains its <app> data block
# (Jorge, 2026-10-19: XML contains elided text, with the complete reading
#  in <rdg>'s `reading`; without <app>, it has nowhere to go)


# ─────────────────────────────────────────────── XML, word by word
def walk(raw: str, corrige: bool = True, marcas: dict = None,
            file: str = '') -> list:
    """Collation words from raw XML, in order, each with the ending character
    of its containing raw word and the four VRI paginations at that point.
    Exclude tags and `<note>` elements.

    `corrige` (normally enabled) applies misplaced VRI page marks
    (`MOVED_MARKS`). If `marks` (a dict) is supplied, populate it with
    `{(edition, <pb> tag position in raw): corrected raw position}` for moved
    marks, supporting independent page-mark readers (`verifica`)."""
    # VRI extraction omits these list labels only in documented files.
    # Mask rather than remove them to preserve original XML offsets.
    from foureditions.sources import vri
    enumera = file in vri.ENUMERATE_WITH_LETTERS
    if XML_IN_C and _xml_fast is not None and type(raw) is str:
        out, pb_site = _xml_fast.walk(raw, vri._ENUMERATOR if enumera else None, _parsed, pn.SIGNS,
                                      pn.APOSTROPHE_BY_SITE, _PB.match, ignore_pb)
    else:
        out, pb_site = _walk_py(raw, vri._ENUMERATOR if enumera else None)
    if corrige:
        _move_marks(out, pb_site, marcas)
    return out


def _walk_py(raw: str, enumerator) -> tuple:
    """The reference of `xml_fast.walk`."""
    out, en_nota, pags, pb_site, now = [], 0, {}, {}, {}
    for m in _LABEL.finditer(raw):
        s = m.group(0)
        if s.startswith('<'):
            if s.startswith('<note'):
                en_nota += 0 if s.endswith('/>') else 1
            elif s.startswith('</note'):
                en_nota -= 1
            else:
                pb = _PB.match(s)
                if pb and not ignore_pb(pb.group(1), pags.get(pb.group(1)), pb.group(2)):
                    pags[pb.group(1)] = pb.group(2)
                    now = dict(pags)
                    pb_site[(pb.group(1), pb.group(2), len(out))] = m.start()
            continue
        if en_nota:
            continue
        if enumerator is not None:
            s = enumerator.sub(lambda m: ' ' * len(m.group()), s)
        for w in _RAW_WORD.finditer(s):
            for c, end in _parsed(w.group(0), pn.SIGNS, pn.APOSTROPHE_BY_SITE):
                out.append((c, m.start() + w.start(), m.start() + w.start() + end, now))
    return out, pb_site


#: **PTS and Thai page marks misplaced in VRI**
#: (Jorge, 2026-10-25: "correct this and related problems", after SN 4.19 cited
#: SN I 116 for a reading printed on 115). `corrige_marcas.py` finds and writes
#: them (`revision-marcas/marcas-vri.json`): the actual previous-page end and
#: marked-page start in that edition's text. Leave VRI unchanged;
#: relocate marks during reading, only while words at the original and
#: destination positions still match the measured text.
VRI_MARKS = project_path('revision-marcas',
                          'marcas-vri.json')


@functools.lru_cache(maxsize=1)
def _moved_marks(signature: float) -> dict:
    if not signature:
        return {}
    with open(VRI_MARKS, encoding='utf-8') as fh:
        cs = json.load(fh)['correcciones']
    out = collections.defaultdict(list)
    for c in cs:
        out[(c['ed'], c['n'], c['antes'])].append(c)
    return dict(out)


def MOVED_MARKS() -> dict:
    return _moved_marks(os.path.getmtime(VRI_MARKS) if os.path.exists(VRI_MARKS) else 0)


def _move_marks(out: list, pb_site: dict, marcas: dict = None) -> int:
    """Apply `MOVED_MARKS` to `walk` output. Return the number moved."""
    moved = MOVED_MARKS()
    if not moved:
        return 0
    done = 0
    for (ed, n, i0), site in pb_site.items():
        if i0 >= len(out) or i0 == 0:
            continue
        before = out[i0 - 1][3].get(ed)
        for c in moved.get((ed, n, before), ()):
            b = i0 + c['desvio']
            k = len(c['marca'])
            if [x[0] for x in out[i0:i0 + k]] != c['marca'] or \
                    [x[0] for x in out[b:b + len(c['destino'])]] != c['destino']:
                continue
            if b > i0:              # page starts later: intervening text belongs to the previous page
                for i in range(i0, b):          # the words between two marks share their pages
                    if out[i][3].get(ed) == n:
                        out[i] = (*out[i][:3], {**out[i][3], ed: before})
            else:                   # page starts earlier: intervening text already belongs to the marked page
                for i in range(b, i0):
                    if out[i][3].get(ed) == before:
                        out[i] = (*out[i][:3], {**out[i][3], ed: n})
            if marcas is not None:
                marcas[(ed, site)] = out[b][1]
            done += 1
            break
    return done


@functools.lru_cache(maxsize=1 << 18)
def _parsed(cruda: str, signs: bool, apostrophe: bool) -> tuple:
    """A raw VRI word's collation words with their end positions (`_finales`): depends only
    on the word and on `pali_norm`'s two switches, which are in the key. Kept (2026-11-22):
    `walk` normalised each word and every prefix of it, 5.2 million calls over the corpus,
    while raw words repeat."""
    words = co._for_collation(pn.normalize(cruda, 'vri')).split()
    return tuple(zip(words, _finales(cruda, words)))


def _finales(cruda: str, words: list) -> list:
    """Ending position within a raw word of each collation word it produces:
    the shortest prefix whose collation normalization contains that whole
    word. Place notes immediately after words regardless of attached marks
    or punctuation (`āpaṃ…pe…`, `adhibhoti…pe.`); within hyphenated compounds,
    place them after the relevant part (`…vivāda-tuvaṃtuvaṃ` + note + `-pesuñña…`)."""
    sencilla = _PLAIN_WORD.fullmatch(cruda)
    if len(words) == 1 and sencilla:
        return [len(sencilla.group(1))]
    out, k = [], 0
    for p in range(1, len(cruda) + 1):
        if k >= len(words):
            break
        w = co._for_collation(pn.normalize(cruda[:p], 'vri')).split()
        if len(w) > k and w[k] == words[k]:
            out.append(p)
            k += 1
    return out + [len(cruda)] * (len(words) - len(out))


MINIMUM_PAIRED = 0.95   # minimum proportion of base words required to modify a unit


#: What splits a word in two pieces: tags, and before them the marks that close a quotation. The VRI writes
#: `<hi rend="bold">‘‘… sikkhā karaṇīyā’’</hi>ti`, and the collation reads `karaṇīyāti`: without the marks the word was
#: not found, and its notes were lost (93 in the canon, 84 of them in Vin II; 2026-12-27).
_LABELS_ONLY = re.compile(r'[’”]*(?:<[^>]*>)+')


#: **Placement in C** (`PLAN-cython-colacion.md`, phase 7): `_joined` and `_lemmas_that_fit`
#: go through `accelerators.xml_fast` when it is compiled; `False`, or without the `.so`, the
#: Python (`*_py`).
XML_IN_C = True
try:
    from foureditions.accelerators import xml_fast as _xml_fast
except ImportError:
    _xml_fast = None


#: the last stream joined: the units of a file ask for the same one, and none changes it
_LAST_JOINED = (None, None, None)


def _joined(flow: list, raw: str) -> tuple:
    global _LAST_JOINED
    if _LAST_JOINED[0] is not flow or _LAST_JOINED[1] is not raw:
        _LAST_JOINED = (flow, raw, _join_stream(flow, raw))
    return _LAST_JOINED[2]


def _join_stream(flow: list, raw: str) -> tuple:
    if XML_IN_C and _xml_fast is not None:
        return _xml_fast.joined(flow if type(flow) is list else list(flow), raw)
    return _joined_py(flow, raw)


def _joined_py(flow: list, raw: str) -> tuple:
    """`(words, first, last)`: stream words rejoined across splitting tags,
    plus each word's first and last fragment indices in the stream. Both
    Niddesas bold the lemma but exclude its particle
    (`<hi rend="bold">Tare loke visattika</hi>nti`), and so do others after a closing
    quotation mark (`_LABELS_ONLY`); `walk` splits at tags,
    yielding `visattika` + `nti` where collation has `visattikanti`
    (2026-10-26: 1,830 in `s0515m`, 1,700 in `s0516m`, none in other collated books)."""
    cs, pri, ult = [], [], []
    for i, x in enumerate(flow):
        if raw and cs and x[1] != flow[i - 1][1] \
                and _LABELS_ONLY.fullmatch(raw[flow[i - 1][2]:x[1]] or ''):
            cs[-1] += x[0]
            ult[-1] = i
        else:
            cs.append(x[0])
            pri.append(i)
            ult.append(i)
    return cs, pri, ult


def place(flow: list, base: list, desde: int = 0, raw: str = ''):
    """`{base word: stream index}` for a unit, or `None`.

    Find the opening —first eight words—, then align the base with XML word
    by word (`difflib`). Usually identity; the measured exception is the
    last unit of a group, where `vri` returns colophons in another order
    than XML (DN 34: 5,964 of 5,988 contiguous words). Leave the unit
    unchanged below `MINIMUM_PAIRED`."""
    if not base:
        return None
    # with `raw`, compare tag-split words jointly (`_joined`); map each word
    # to its final fragment (notes follow it), except the first word,
    # mapped to its initial fragment (the unit starts there)
    cs, pri, ult = _joined(flow, raw)
    desde = next((j for j, k in enumerate(pri) if k >= desde), len(cs))
    n, header = len(base), base[:8]
    best = None
    for i in range(desde, len(cs) - len(header) + 1):
        if cs[i] != header[0] or cs[i:i + len(header)] != header:
            continue
        mapa = {a + k: i + b + k for a, b, t in sequences.blocks(base, cs[i:i + n + 200])
                for k in range(t)}
        if best is None or len(mapa) > len(best):
            best = mapa
        if len(mapa) == n:
            break
    if best is None or len(best) < MINIMUM_PAIRED * n:
        return None
    return {a: (pri[b] if a == 0 else ult[b]) for a, b in best.items()}


# ─────────────────────────────────────────────── unit apparatus
_SUPERSCRIPT = str.maketrans('abcdefghijklmnoprstuvwxyz', 'ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ')


def plain(latex: str) -> str:
    """Convert a `tex._note` entry from LaTeX to plain text: Unicode superscript
    sigla (`Sᵉ`, `ᵛ·ˡ·`), without italics or nonbreaking spaces."""
    t = _TEX_ENTRY.sub('', latex)
    t = t[:-1] if t.endswith('}') else t
    t = _TEX_VL.sub(' ᵛ·ˡ·', t)
    t = _TEX_RAISED.sub(lambda m: m.group(1).translate(_SUPERSCRIPT), t)
    t = _TEX_ITALIC.sub(r'\1', t)
    t = t.replace('~', ' ').replace('\\dots', '…').replace('--', '–').replace('\\,', '')
    return _SPACES.sub(' ', t).strip()


# The reviewer sets aside contradicted claims; `--sin-revisar` disables it.
# Use the environment rather than a module variable because collation runs
# across processes reimporting this module (`forkserver`).
REVIEW = os.environ.get('COLACIONADA_REVISA', '1') != '0'
#: Reviewer verdicts by unit from the latest complete pass.
VERDICTS = output_path('informes', 'veredictos-por-unidad.json')
_SAVED = None
#: For each retained XML note, by unit and number: record key, whether it is
#: `inserts …pe…`, and the reviewer's verdict for each witness. Read by
#: `verifica.py`, which works on XML and needs to recover the corresponding record.
XML_NOTES = output_path('informes', 'notas-del-xml.json')
#: **Only demonstrated claims enter XML** (Jorge, 2026-10-11: "the heart of
#: the project is truth, what is demonstrated, as in mathematics").
#: Beyond the score, a claim enters only if `verifica.py` returns VERDAD,
#: using the same rule as `VERDAD.tsv`. `--todos` makes two passes:
#: generate, verify, then regenerate excluding unproved claims,
#: recording their reasons for manual review
#: (`--sin-filtrar`: one pass, all included and marked `proved`).
#: The second pass reads exclusions here.
NOT_DEMONSTRATED = output_path('informes', 'no-demostradas.json')
#: Latest generation's per-file reports, allowing a filter round regenerating only files
#: with exclusions (`--archivos`) to write corpus-wide `REVISION-MANUAL.tsv`,
#: `REVISION.md` and `notas-del-xml.json`. Written by each `--todos` run.
REPORTS_BY_FILE = output_path('informes', 'informes-por-archivo.pkl')
VERDAD = os.environ.get('COLACIONADA_VERDAD') == '1'
#: maximum repetitions of "verify and regenerate without unproved claims"
ROUNDS = 5


@functools.lru_cache(maxsize=1)
def _undemonstrated() -> dict:
    if not VERDAD or not os.path.exists(NOT_DEMONSTRATED):
        return {}
    with open(NOT_DEMONSTRATED, encoding='utf-8') as fh:
        return json.load(fh)


MATCH = 0.9     # unit notes used to validate cached verdicts
#: **Units without independent review** (2026-11-01): runtime grows much faster than unit
#: length. Measured in Vinaya: 300 words, 3 s; 1,000, 14 s; 1,500, 20 s; 3,500 (Vin I.7,
#: 184 notes), 9 min. The four units exceeding 4,000 words (largest: Vin VIII.56, almost
#: all Parivāra in one Thai index row: 39,855) are collated, composed, quality-checked
#: and verified normally; only the reviewer verdict is absent. It no longer enters
#: scores and decides only additions (like DN 16, also lacking it).
WITHOUT_REVIEWER = {'Vin VIII.56', 'Vin VII.1', 'Vin I.13', 'Vin VIII.38',
               # 30 Abhidhamma units above 4,000 words (2026-11-01; up to 73,008, Paṭṭh II.1)
               'Paṭṭh II.1', 'Paṭṭh IV.1', 'Paṭṭh I.3', 'Yam II.5', 'Paṭṭh III.1', 'Yam I.7',
               'Paṭṭh V.1', 'Paṭṭh V.2', 'Yam I.3', 'Dhs I.3', 'Yam II.3', 'Yam I.5', 'Vibh I.1',
               'Vibh I.17', 'Kv I.1', 'Yam I.2', 'Dhs I.9', 'Yam I.6', 'Vibh I.6', 'Dhs I.7',
               'Yam II.1', 'Vibh I.16', 'Paṭṭh VI.11', 'Paṭṭh VI.2', 'Vibh I.18', 'Dhātuk I.20',
               'Dhs I.11', 'Vibh I.12', 'Kv I.6', 'Vibh I.4'}


#: what the reviewer reads from the editions (`revision.py`): every call is recorded while a unit
#: is reviewed, and the verdicts are reused only while those calls give the same (2026-11-23:
#: verdicts judged on another text of the witness survived when only the text changed)
_REVIEWER_READS = (('bjt', 'page'), ('pts', 'page'), ('pts', 'parse_ref'), ('se', 'at'),
                   ('se', '_body_of'), ('vri', 'at'), ('vri', 'paragraph'))


def _digest(x, h=None):
    """A stable fingerprint of what a source accessor returns: every dataclass field (also those
    its `repr` leaves out), never an object's address."""
    import dataclasses
    top = h is None
    h = h or hashlib.sha256()
    if x is None or isinstance(x, (bool, int, float)):
        h.update(repr(x).encode())
    elif isinstance(x, str):
        h.update(b's' + str(len(x)).encode() + b':' + str(x).encode())
    elif isinstance(x, (bytes, bytearray)):
        h.update(b'b' + bytes(x))
    elif dataclasses.is_dataclass(x) and not isinstance(x, type):
        h.update(b'D' + type(x).__name__.encode())
        for f in dataclasses.fields(x):
            h.update(f.name.encode())
            _digest(getattr(x, f.name), h)
    elif isinstance(x, dict):
        h.update(b'{')
        for k in sorted(x, key=repr):
            _digest(k, h)
            _digest(x[k], h)
        h.update(b'}')
    elif isinstance(x, (list, tuple, set, frozenset)):
        h.update(b'[')
        for y in (sorted(x, key=repr) if isinstance(x, (set, frozenset)) else x):
            _digest(y, h)
        h.update(b']')
    elif hasattr(x, '__dict__'):
        h.update(b'O' + type(x).__name__.encode())
        _digest(vars(x), h)
    else:
        raise TypeError(f'sin huella estable: {type(x).__name__}')
    return h.hexdigest() if top else h


def _reads_fingerprint(reads) -> str:
    """Replays the recorded reads (`[[module, function, args, kwargs], …]`) and fingerprints what
    they give now."""
    import importlib
    h = hashlib.sha256()
    for mod, fn, args, kwargs in reads:
        r = getattr(importlib.import_module(f'foureditions.sources.{mod}'), fn)(*args, **kwargs)
        h.update(json.dumps([mod, fn, args, kwargs], ensure_ascii=False).encode())
        _digest(r, h)
    return h.hexdigest()


def _recording_reviewer_reads(fn):
    """`fn()` with the reviewer's source accessors recorded; returns `(result, reads)`, the reads
    unique and in a fixed order."""
    import importlib
    seen = {}
    originals = []
    for mod, name in _REVIEWER_READS:
        m = importlib.import_module(f'foureditions.sources.{mod}')
        f = getattr(m, name)
        originals.append((m, name, f))

        def wrapper(*args, _f=f, _mod=mod, _name=name, **kwargs):
            try:
                key = json.dumps([_mod, _name, list(args), kwargs], ensure_ascii=False, sort_keys=True)
            except TypeError:           # an argument that cannot be replayed: nothing is kept
                key = None
            seen[key] = None
            return _f(*args, **kwargs)
        setattr(m, name, wrapper)
    try:
        result = fn()
    finally:
        for m, name, f in originals:
            setattr(m, name, f)
    if None in seen:
        return result, None
    return result, [json.loads(k) for k in sorted(seen)]


class _VerdictFile:
    """The verdicts file read one unit at a time (2026-11-24). Loaded whole it took ~295 MB of
    dicts and strings in every collating process (measured over 300 units); here the file is
    mapped (shared page cache, one copy for every process) and only a byte range per unit is
    kept, decoded on `get`. Read-only, like the dict it replaces."""

    def __init__(self, path: str):
        import mmap
        with open(path, 'rb') as fh:
            self._map = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        text = self._map[:].decode('utf-8')
        dec, ws = json.JSONDecoder(), re.compile(r'[ \t\n\r]*')
        spans = {}
        pos = ws.match(text, 0).end()
        if text[pos] != '{':
            raise ValueError(f'{path}: not a JSON object')
        pos = ws.match(text, pos + 1).end()
        last_char, last_byte = 0, 0

        def byte_at(c):
            nonlocal last_char, last_byte
            last_byte += len(text[last_char:c].encode('utf-8'))
            last_char = c
            return last_byte
        while text[pos] != '}':
            key, pos = dec.raw_decode(text, pos)
            pos = ws.match(text, pos).end()
            if text[pos] != ':':
                raise ValueError(f'{path}: expected ":" at {pos}')
            start = ws.match(text, pos + 1).end()
            _, end = dec.raw_decode(text, start)
            spans[key] = (byte_at(start), byte_at(end))
            pos = ws.match(text, end).end()
            if text[pos] == ',':
                pos = ws.match(text, pos + 1).end()
        self._spans = spans

    def raw(self, uid: str) -> bytes:
        a, b = self._spans[uid]
        return self._map[a:b]

    def get(self, uid, default=None):
        return json.loads(self.raw(uid)) if uid in self._spans else default

    def __getitem__(self, uid):
        return json.loads(self.raw(uid))

    def __contains__(self, uid):
        return uid in self._spans

    def __len__(self):
        return len(self._spans)

    def __iter__(self):
        return iter(self._spans)

    def keys(self):
        return self._spans.keys()


def _saved_verdicts():
    """`{unit: [{texto, pe, veredictos}, …]}` from the latest pass, or `{}` — read per unit
    (`_VerdictFile`)."""
    global _SAVED
    if _SAVED is None:
        _SAVED = {}
        if os.environ.get('COLACIONADA_VEREDICTOS', '1') != '0' \
                and os.path.exists(VERDICTS):
            _SAVED = _VerdictFile(VERDICTS)
    return _SAVED


def _write_verdicts(saved, new_rows: dict, ids) -> None:
    """Write `saved` updated with `new_rows` (for `ids`), byte for byte what
    `json.dump(dict(saved) | updates, ensure_ascii=False)` wrote, without building that dict:
    unchanged units are copied as bytes. Written beside and renamed (the old file may be mapped)."""
    updates = {}
    for uid in ids:
        if uid in new_rows:
            updates[uid] = new_rows[uid]
    keys = list(saved.keys()) + [u for u in updates if u not in saved]
    if not keys:
        return
    os.makedirs(os.path.dirname(VERDICTS), exist_ok=True)
    tmp = VERDICTS + '.tmp'
    with open(tmp, 'wb') as fh:
        fh.write(b'{')
        for i, k in enumerate(keys):
            if i:
                fh.write(b', ')
            fh.write(json.dumps(k, ensure_ascii=False).encode('utf-8') + b': ')
            if k in updates:
                fh.write(json.dumps(updates[k], ensure_ascii=False).encode('utf-8'))
            elif isinstance(saved, _VerdictFile):
                fh.write(saved.raw(k))
            else:
                fh.write(json.dumps(saved[k], ensure_ascii=False).encode('utf-8'))
        fh.write(b'}')
    os.replace(tmp, VERDICTS)


def _kind(nota: dict, s: str) -> str:
    """The kind of claim made about witness `s` in this note, in words."""
    t = nota['testigos'].get(s)
    if not t:
        return ''
    if '-vl' in s:
        return 'declarada por un aparato (v.l.)'
    if t.get('silencio') == 'abbr.':
        return 'inserts …pe…'
    if t.get('silencio'):
        return 'omisión'
    if t.get('completa'):
        return 'in full'
    if (t.get('lectura') or '').startswith(nota['lema'] + ' '):
        return 'adición (inserts X)'
    return 'lectura'


_EDITION = {'Ce': 'bjt', 'Ee': 'pts', 'Se': 'se', 'Ke': 'ke'}
#: **The Mahāsaṅgīti's claims are checked in its text** (Jorge, 2026-12-11: «1»). Its text is
#: in `co.texts` (`ms`), but it was not in `_EDITION`: no literal check ran for it, and its
#: score was its class's mean, with «no aplica: lo declara el aparato de la edición». On the
#: 2026-12-11 record, 1,715 Ms claims fell below the threshold that way (1,199 additions at
#: 0.92, 516 omissions at 0.81), and its 5,982 readings in the XML entered at 0.931 unchecked.
MS_CHECKED = True
if MS_CHECKED:
    _EDITION['Ms'] = 'ms'
#: **…but its section headings are not text** (Jorge, 2026-12-11: «1»). Checked, the
#: Mahāsaṅgīti's headings and closings, which its text carries (`ms.segments(…, con_rotulos=True)`),
#: passed as additions: Dhs I.11, «abyākatā» → «abyākatā vedanāttika», 20 of the 26 Ms claims
#: that entered. As `MS_TITLES` (2026-10-15) says, they are editorial labels. An Ms claim whose
#: words beyond the lemma are exactly one to three consecutive heading segments of its file is
#: set aside, with `MS_HEADING` as its reason.
MS_HEADINGS_OUT = True
MS_HEADING = 'rótulo de sección del Mahāsaṅgīti, no texto'


@functools.lru_cache(maxsize=512)
def _ms_headings(sc: str) -> tuple:
    """The heading and closing segments of a Mahāsaṅgīti file, in order, in contiguous letters:
    those its text carries only with `con_rotulos`."""
    from foureditions.sources import ms as _ms
    try:
        body = {k for k, _ in _ms.segments(sc)}
        allx = _ms.segments(sc, con_rotulos=True)
    except _ms.MSError:
        return ()
    return tuple(''.join(letters(x.split())) for k, x in allx if k not in body)


def _ms_heading_runs(sc: str) -> frozenset:
    h = [x for x in _ms_headings(sc) if x]
    return frozenset(''.join(h[i:i + n]) for n in (1, 2, 3) for i in range(len(h) - n + 1))


def _set_aside_ms_headings(notes: list, excluded: dict, counts: dict):
    """Set aside the Ms claims that add only a heading of the Mahāsaṅgīti (`MS_HEADINGS_OUT`)."""
    def files(note):
        a = (note.get('direcciones') or {}).get('Ms') or {}
        return {str(p[0]).split(':')[0] for p in (a.get('start'), a.get('end')) if p}
    every = set().union(*(files(n) for n in notes)) if notes else set()
    for note in notes:
        t = (note.get('testigos') or {}).get('Ms')
        if t is None or (note['_k'], 'Ms') in excluded:
            continue
        L_, R_ = note['lema'].split(), (t.get('lectura') or '').split()
        if len(R_) <= len(L_):
            continue
        added = ''.join(letters(R_[len(L_):]))
        if added and any(added in _ms_heading_runs(f) for f in (files(note) or every)):
            excluded[(note['_k'], 'Ms')] = (MS_HEADING, '', (note.get('puntajes') or {}).get('Ms'),
                                            _form(note['lema'], t.get('lectura') or ''))
            k = f"calidad|{_kind(note, 'Ms')}|{MS_HEADING}"
            counts[k] = counts.get(k, 0) + 1


#: **A reading that is not on the page it cites is set aside** (Jorge, 2026-12-28: «no sirve para
#: afirmar, sino para descartar»). That it is there proves nothing. Only the claims whose words were not
#: found at their very address are looked for, on the page cited and the ones beside it, in letters
#: alike for what is only spelling (`_page_letters`), and set aside only if a word is missing. Not looked
#: at: the Paṭṭhāna, proved on its own path, whose tables the PTS prints in two columns; the Jātaka of
#: the PTS, read by verses amid the page's commentary; what an edition's own apparatus reports; the
#: claims read one by one; and a claim without a page, or whose page, or one beside it, is not
#: in the copy. `False`: as before.
NOT_ON_PAGE_OUT = True
NOT_ON_PAGE = 'no está en la página que cita'
_PE_MARK = re.compile(r'[-–]?\s*(?:…|\.{2,})\s*(?:pe|la|pa)\s*(?:…|\.{2,})\s*\.?\s*[-–]?|\bpe\b|\.pe\.')
#: pages from one to the next: the BJT numbers only those of the Pāli, two by two
_PAGE_STEP = {'Ce': 2}


def _page_letters(text: str) -> tuple:
    """The letters of a text without its abbreviation marks, one for all nasals, no long `ā`, no `a`
    before another vowel and no letter doubled: what only the joining or the spelling of two words
    changes («satta anusayā», «sattānusayā»). Twice: as they are, and with `ññ` as `ṃy`, which would
    take the `y` of a word after a nasal («dukkhaṃ yāvatā») if it were the only one."""
    t = ''.join(letters(_PE_MARK.sub(' ', text).split()))
    t = re.sub('[ṅñṇnmṁ]', 'ṃ', t).replace('ā', 'a')
    return tuple(re.sub(r'(.)\1+', r'\1', re.sub('a(?=[aiīuūeo])', '', x)) for x in (t, re.sub('ṃ+y?', 'ṃ', t)))


def _on_the_page(text: str, there: tuple) -> bool:
    """Whether `text` is in the page `there` (`_letters_around`). Its last `a` is dropped where the next
    word of the page begins with a vowel."""
    return any(a.rstrip('a') in b for a, b in zip(_page_letters(text), there))


@functools.lru_cache(maxsize=512)
def _letters_around(sig: str, ref: str):
    """`_page_letters` of the page `ref` with the ones before and after, or None if one of the
    three is not in the copy: a text of Cᵉ goes on in another file (SN 22.102, Vin VIII.38)."""
    from foureditions.sources import raw_map
    m = re.match(r'^(.*?)(\d+)$', ref)
    got = raw_map.sheet(sig, ref) if m else None
    if not got:
        return None
    step, text = _PAGE_STEP.get(sig, 1), []
    for d in (-step, 0, step):
        try:
            there = raw_map.sheet(sig, f'{m.group(1)}{int(m.group(2)) + d}') if d else got
        except Exception:                       # no such page: the first or the last of its file
            there = None
        if not there:
            return None
        text += list(there[0])
    return _page_letters(' '.join(text))


def _set_aside_not_on_page(uid: str, notes: list, variants: dict, excluded: dict, grafia: dict,
                           disputed: dict, counts: dict) -> None:
    """Set aside the readings that are not on the page they cite (`NOT_ON_PAGE_OUT`). Each is judged as
    it is published, over the lemma its note needs (`trimmed_variant`): the words of a long lemma that
    are taken out of it are the base's («uppādavāraṃ niṭṭhitaṃ», Yam I.2)."""
    for note in notes:
        key, short = note['_k'], None
        for s, t in (note.get('testigos') or {}).items():
            sig = sigla(s)
            if not (t or {}).get('lectura') or t.get('completa') or (key, s) in excluded or '-vl' in s \
                    or sig not in _EDITION or sig == 'Ms' or sig == 'Ee' and uid.startswith('Ja ') \
                    or (note.get('citas') or {}).get(s):
                continue
            where = (note.get('direcciones') or {}).get(s) or {}
            ref = (note.get('paginas') or {}).get(s) or (where.get('start') or [None])[0]
            if where.get('check') in ('literal', 'division') or not ref or _one_by_one(uid, note, s):
                continue
            there = _letters_around(sig, ref)
            if there is None:
                continue
            if short is None:
                v = variants[key][0]
                short = trimmed_variant(v, [x for x in v.readings if (key, x) not in excluded]
                                        + list(grafia.get(key) or {}))[0].readings
            reading = short.get(s) or t['lectura']
            # as a whole or word by word: words that are all there, apart or in another order, are the
            # edition's (it abbreviates between them)
            if _on_the_page(reading, there) or all(_on_the_page(w, there) for w in reading.split()):
                continue
            excluded[(key, s)] = (NOT_ON_PAGE, '', (note.get('puntajes') or {}).get(s),
                                  _form(note['lema'], reading))
            disputed.pop((key, s), None)
            counts['lectura|' + NOT_ON_PAGE] = counts.get('lectura|' + NOT_ON_PAGE, 0) + 1


#: **The last check** (Jorge, 2026-12-28: «necesitamos detectar agresivamente las lecturas falsas que pasen a nuevo
#: estilo»). The base with all the notes of an edition is set against its text, once every rule has spoken
#: (`last_check`). It only sets aside. The editions compared by paragraphs, and the Paṭṭhāna, are asked only whether
#: some notes together are the base again, which needs no text. `False`: as before.
LAST_CHECK = True
LAST_CHECK_WORSE = 'sin esta nota, la edición queda mejor explicada'
LAST_CHECK_PRINTED = 'la edición imprime ahí la frase sin esta diferencia'
LAST_CHECK_CANCEL = 'con las notas de al lado, vuelve a dar el texto de la VRI'
LAST_CHECK_CROSSES = 'lo que añade trae el comienzo de otro sutta'


def _set_aside_by_the_last_check(uid: str, record: dict, excluded: dict, disputed: dict, counts: dict,
                                 printed: dict) -> None:
    """Set aside the claims that `last_check` finds false. Those set aside before are read with the rest, for they too
    say what the edition has, and keep their reason; not those the text belies: an absence belied would lend its words
    to the note beside it that tells them again (SN 3.13)."""
    from foureditions.apparatus import last_check
    claims, notes, whole = {}, {n['_k']: n for n in record['notas']}, own_path.whole(uid)
    for note in record['notas']:
        for s, t in note['testigos'].items():
            if _is_vri_vl(s) or '-vl' in s or t.get('completa') or t.get('silencio') not in (None, 'om.') \
                    or not t.get('lectura') and not t.get('silencio') \
                    or (excluded.get((note['_k'], s)) or ('',))[0] in (PRESENT, NOT_ON_PAGE):
                continue
            a, b, said = _said_there(note, s)
            if 0 <= a and b <= len(record['lema_base']):
                claims.setdefault(s, []).append((a, b, said.lower().split(), note['_k']))
    for s, said in claims.items():
        if all((c[3], s) in excluded for c in said):
            continue
        words = (printed or {}).get(sigla(s))
        text = None if whole or not words or isinstance(words, printed_text.Paragraphs) else words
        check = last_check.Check(record['lema_base'], text or [], said, uid)
        found, cancel = check.false() if text else ({}, check.cancelling())
        why = {k: LAST_CHECK_WORSE if how[1] else LAST_CHECK_PRINTED for k, how in found.items()}
        why.update((k, LAST_CHECK_CANCEL) for keys, _ in cancel for k in keys)
        if text:
            why.update((k, LAST_CHECK_CROSSES) for k in check.crossing())
        for k, reason in why.items():
            if (k, s) in excluded:
                continue
            excluded[(k, s)] = (reason, '', (notes[k].get('puntajes') or {}).get(s),
                                _form(notes[k]['lema'], notes[k]['testigos'][s].get('lectura') or ''))
            disputed.pop((k, s), None)
            counts['última comprobación|' + reason] = counts.get('última comprobación|' + reason, 0) + 1


#: **A heading beside the lemma is no reading** (2026-12-28). `HEADING_ONLY` asks for the lemma letter by letter in what
#: is left, so a spelling besides let the heading through: `upāli khiṇāsavasahassehi` for `khīṇāsavasahassehi` (Tha-ap
#: 43, Eᵉ), `cakkavaggo cattārīmāni` for `cattārimāni` (AN 4.31, Kᵉ). Here what is left may differ in spelling, and the
#: words added, all before or all after, are a heading by the edition's layout, by what they say (`_CLOSING`), or because
#: they stand before the first word of the unit or after its last. `False`: as before.
HEADING_BESIDE_OUT = True
_CLOSING = re.compile(r'(?:\S+ ){0,3}(?:niṭṭhit|samatt)(?:aṃ|o|ā)|(?:\S+ )?\S*(?:vaggo|paṇṇāsako)(?:ti)?(?: \S+)?|'
                      r'\S*(?:bhāṇavār(?:aṃ|o)|suttanta|mūlakaṃ|saṃyuttaṃ|vāraniddeso|uddānaṃ)')
#: what an edition prints before a sutta that is text: where it was given
_WHERE_GIVEN = re.compile(r'sāvatth|nidāna|tatra|bhagavā|voca|^evaṃ$|^me$|^sutaṃ$|viharati|samay')


def _heading_beside(note: dict, s: str, reading: str, first: bool, last: bool) -> bool:
    """Whether the reading of `s` is its lemma, spelling aside, with a heading before or after it (`HEADING_BESIDE_OUT`).
    `first`, `last`: whether the lemma begins or ends the unit."""
    from foureditions.apparatus.last_check import letters as plainly
    words, lemma = reading.lower().replace('ṁ', 'ṃ').split(), ''.join(map(plainly, note['lema'].lower().split()))
    for i in range(1, len(words)):
        for before in (True, False):
            more, rest = (words[:i], words[i:]) if before else (words[i:], words[:i])
            if ''.join(map(plainly, rest)) != lemma:
                continue
            if _CLOSING.fullmatch(' '.join(more)) or (first if before else last) \
                    and not any(_WHERE_GIVEN.search(w) for w in more):
                return True
            flags = _heading_words(note, s, words)
            if all(flags[:i] if before else flags[i:]) and not all(flags) \
                    and any(_names(w) or printed_text.has_a_title(w) for w in more):
                return True
    return False


def _set_aside_headings_beside(record: dict, excluded: dict, disputed: dict, counts: dict) -> None:
    """Set aside the readings that only add a heading to their lemma (`HEADING_BESIDE_OUT`)."""
    for note in record['notas']:
        size, end = len(note['lema'].split()), note['posicion']
        for s, t in note['testigos'].items():
            reading, key = t.get('lectura') or '', (note['_k'], s)
            if key in excluded or _of_the_vri(s) or '-vl' in s or t.get('completa') \
                    or len(reading.split()) < 2 \
                    or not _heading_beside(note, s, reading, end - size <= 0, end >= len(record['lema_base'])):
                continue
            why = f'{TITULO}: {HEADING_ONLY}'
            excluded[key] = (why, '', (note.get('puntajes') or {}).get(s), _form(note['lema'], reading))
            disputed.pop(key, None)
            counts['lectura|' + why] = counts.get('lectura|' + why, 0) + 1


_INDICES = {}


def _occurs_in(seq: list, words: list) -> bool:
    """Does `seq` occur contiguously in `words`? Index word positions once
    per list: literal checks apply to every unit claim, not just those
    contradicted by the reviewer."""
    n = len(seq)
    if not n:
        return False
    idx = _INDICES.get(id(words))
    if idx is None or idx[0] is not words:
        where = {}
        for i, w in enumerate(words):
            where.setdefault(w, []).append(i)
        if len(_INDICES) > 16:
            _INDICES.clear()
        idx = _INDICES[id(words)] = (words, where)
    return any(words[i:i + n] == seq for i in idx[1].get(seq[0], ()))


def second(nota: dict, s: str, base: list, sin: list, con: list) -> str:
    """Second check for a contradicted clause: literal, without alignment.
    Does the witness contain the claimed text CONTIGUOUSLY with surrounding
    base words (`apoyada`)? Or the base reading contiguously (`contradicha`)?
    `ambas` if both —a repeated formula—; `indeterminada` if neither —different
    witness context—.

    `sin` and `con` contain witness words without and with abbreviation marks,
    in collation comparison form (`canonica_sandhi`). Measured on 289 randomly
    selected contradictions (2026-10-10): 47 supported, 65 contradicted,
    48 both, 129 indeterminate."""
    def can(ws):
        return [co.canonical_sandhi(w) for w in ws]
    length = len(nota['lema'].split())
    b = nota['posicion']
    a = b - length
    lemma, tras = can(base[a:b]), can(base[b:b + 2])
    before, before3 = can(base[max(0, a - 2):a]), can(base[max(0, a - 3):a])
    t = nota['testigos'][s]
    if t.get('silencio') == 'abbr.':
        # The claim places the witness mark after these three words:
        # their contiguous occurrence followed by the mark supports it, even if
        # another formula repetition continues in full (not a contradiction).
        si = _occurs_in(before3 + [co._SENTINEL], con)
        no = not si and _occurs_in(before + lemma[:2], con)
    elif t.get('silencio'):
        si = len(tras) == 2 and _occurs_in(before + tras, sin)
        no = _occurs_in(before + lemma + tras[:1], sin)
    elif t.get('completa'):
        si = _occurs_in(before[-1:] + can((t.get('lectura') or '').split()), con)
        no = _occurs_in(lemma[-1:] + [co._SENTINEL], con) and not si
    else:
        si = _occurs_in(before + can((t.get('lectura') or '').split()) + tras[:1], sin)
        no = _occurs_in(before + lemma + tras[:1], sin)
    return 'ambas' if si and no else 'apoyada' if si else \
        'contradicha' if no else 'indeterminada'


#: Minimum claim score for XML inclusion (Jorge, 2026-10-10). The measured
#: curve's elbow: 98.2 % valid among included claims, excluding 5 % of valid
#: claims; up to 0.95, each tenth of a point costs three times as much.
THRESHOLD = 0.93
# **Two reading forms enter below threshold if witness text literally supports
# them** (Jorge, 2026-10-11; `informe.md`, §38): word-for-word entries
# —a lemma of two or more words against equally many, usually one varying:
# `sañcayo belaṭṭhaputto` → `sañjayo velaṭṭhaputto`— and double notes.
# The reliability table scores their form poorly; measured against the
# independently revised Saṃyutta IV edition (Jackson), excluded notes
# of these types agree as often as included notes:
# 86 % and 86 % (word-for-word 59 of 69, double notes 13 of 14).
# **Do not alter scores**: notes retain their own scores below 0.93,
# visible in `q`. "Different word count (±1)" remains excluded:
# agreement is 73 %.
#: **No shortcuts: a reading enters by its own score and the verification rounds, nothing else**
#: (Jorge, 2026-12-13: «desactiva la búsqueda literal como ganar puntos y todos los medios
#: indirectos para ganar puntos. solo deja la regeneración normal + las rondas»). Off, here:
#: `RECOVER_CHECKED`, `TWIN_READINGS` (attestation), `NIDANA_FORMS`, `PRINTED_PAGE`,
#: `SECOND_CHANCE`; in `verify`: `DETERMINISTIC`, `PRINTED_PAGE`, `NIDANA_ROUTE`. What they let
#: in is published as `unreliable`. The score itself (`puntaje`) is unchanged.
#: One way in was opened after that, on 2026-12-26: `PRINTED_TEXT`.
RECOVER_CHECKED = False
RECOVERED = ('palabra por palabra',
               'nota doble (una palabra varía y otra se añade)')
CHECKED = 'el testigo trae la lectura'


RECOVER = 'calidad|lectura|entra bajo el umbral, por comprobada en el testigo'


#: **Twin readings** (2026-12-07, Jorge: «Sí»). A reading set aside only for its score enters when
#: another edition's reading in the same note, which entered, has the same letters (spaces and
#: punctuation aside): SN 24.5, Sᵉ and Kᵉ «parammaraṇā» were set aside at 0.74 («otro número de
#: palabras (±1)») while Eᵉ «param maraṇā» entered. Measured on the 2026-12-07 XML: ~1,790 rows of
#: the review record, 1,221 distinct cases. Not when the reading is a piece of the lemma (Vibh I.3,
#: «cāti» → Cᵉ «ti»: the twin may be the same misalignment), nor for silences or deliberate
#: set-asides (spelling, form, verification paths).
#: **Off since 2026-12-13** (see `RECOVER_CHECKED`).
TWIN_READINGS = False
#: **The nidāna's abbreviated forms** (2026-12-07, Jorge: «Sí, aplica la regla de forma»). The VRI
#: abbreviates the opening as «Sāvatthinidānaṃ»; each edition prints its own short form: Eᵉ
#: «Sāvatthi», Sᵉ and Kᵉ «Sāvatthī», Cᵉ «Sāvatthiyaṃ». At a unit's opening the truth verification
#: reconstructs it by one path only, so it was set aside (SN 25: Eᵉ in five suttas; corpus, ~330
#: rows). A reading that is exactly one of these forms, on that lemma, enters by form; a reading
#: with other words attached (a neighbour sutta's last word, «rūpa sāvatthi») does not. Also the
#: PTS's printed introductions with the words of their line («sāvatthiyaṃ viharati», «sāvatthi
#: jetavane»), and Sᵉ/Kᵉ «sāvatthīnidānaṃ» (`_NIDANA_PRINTED`). The note says which editions entered so:
#: `declared="Ee Ke"` (`entry_note`; Jorge, 2026-12-08: «variantes comunes, pre-declaradas»).
#: **Off since 2026-12-13** (see `RECOVER_CHECKED`).
NIDANA_FORMS = False
NIDANA = 'lectura|entra por forma: abreviatura del nidāna'
_NIDANA = {'sāvatthinidānaṃ': {'sāvatthi', 'sāvatthī', 'sāvatthiyaṃ'}}
#: the PTS Saṃyutta's printed introductions (`collate.NIDANA_OPENING`, Jorge 2026-12-07: «(b)»):
#: a form of Sāvatthi, as printed (also without macron), and the words of its line
_NIDANA_PRINTED = re.compile(r's[āa]vatth(?:i|ī|iyaṃ|iyam|īnidānaṃ)'
                             r'(?: (?:nidānaṃ|nidānam|ārāme|viharati|viharatī|jetavane|anāthapiṇḍikassa))*')


def _nidana_form(note: dict, s: str) -> bool:
    lemma = ''.join(letters(note.get('lema', '').lower().split()))
    raw = ((note.get('testigos') or {}).get(s, {}).get('lectura') or '').lower()
    reading = ''.join(letters(raw.split()))
    if reading in _NIDANA.get(lemma, ()):
        return True
    return lemma in _NIDANA and bool(_NIDANA_PRINTED.fullmatch(' '.join(raw.split())))
TWIN = 'calidad|{}|entra: atestiguada por otra edición que entró'
#: **The printed page** (Jorge, 2026-12-08: «inicia la etapa 2», after «acepto» to the plan): a
#: reading set aside for its score that the edition's printed page has at the note's place, checked
#: deterministically (`verification/ee_validators.py`, `CONFIRMED_BY_PAGE`: Eᵉ, 540 on
#: 2026-12-08), enters; the verification then counts the page as one more route
#: (`verify.PRINTED_PAGE`), so it stands with `agree2` only if one other route rebuilds it too.
#: Matched on the unit, the place (base position of the lemma's last word: until 2026-12-22, the
#: note's order in the unit, which every change of the engine moves) and the witness, with the
#: reading's letters equal: anything else changed leaves it out.
#: **Off since 2026-12-13** (see `RECOVER_CHECKED`).
PRINTED_PAGE = False
PRINTED = 'calidad|lectura|entra: la página impresa la trae'
CONFIRMED_BY_PAGE = project_path('editorial', 'cotejo', 'pagina-confirmada.json')


@functools.lru_cache(maxsize=1)
def confirmed_by_page() -> dict:
    """(unit, base position, siglum) → the confirmed reading's letters. A row without `posicion`
    could not be placed (`research/precision/place_verdicts.py`) and is not used."""
    if not os.path.exists(CONFIRMED_BY_PAGE):
        return {}
    with open(CONFIRMED_BY_PAGE, encoding='utf-8') as fh:
        return {(x['unidad'], x['posicion'], x['testigo']): ''.join(letters(x['lectura'].lower().split()))
                for x in json.load(fh)['lecturas'] if x.get('posicion') is not None}


def _by_page(uid: str, note: dict, s: str) -> bool:
    want = confirmed_by_page().get((uid, note['posicion'], sigla(s)))
    raw = ((note.get('testigos') or {}).get(s, {}).get('lectura') or '').lower()
    return bool(want) and want == ''.join(letters(raw.split()))


#: **Checked one by one on the page** (Jorge, 2026-12-23): the short list of readings read each
#: on the image of its page. Only these rows enter, whatever set them aside; `PRINTED_PAGE`, which
#: would let in the whole list made by program, stays off, and the threshold is the same.
CHECKED_BY_HAND = 'calidad|lectura|entra: comprobada una por una en la página'
ONE_BY_ONE = project_path('editorial', 'cotejo', 'pagina-una-por-una.json')


@functools.lru_cache(maxsize=1)
def confirmed_one_by_one() -> dict:
    """(unit, base position, siglum) → the reading; '' where the edition omits the lemma."""
    if not os.path.exists(ONE_BY_ONE):
        return {}
    with open(ONE_BY_ONE, encoding='utf-8') as fh:
        return {(x['unidad'], x['posicion'], x['testigo']): x['lectura'] for x in json.load(fh)['lecturas']}


def _one_by_one(uid: str, note: dict, s: str) -> bool:
    want = confirmed_one_by_one().get((uid, note['posicion'], sigla(s)))
    if want is None:
        return False
    said = (note.get('testigos') or {}).get(s) or {}
    if not want:
        return said.get('silencio') == 'om.'
    a, b = (''.join(letters(x.lower().split())) for x in (want, said.get('lectura') or ''))
    return a == b


#: **False, checked one by one against the edition's text** (2026-12-28): the few that no rule of `last_check` tells
#: from a good one. They are set aside last, whatever let them in; a row that no longer matches does nothing.
FALSE_BY_HAND = 'comprobada una por una: la edición no la trae'
FALSE_ONE_BY_ONE = project_path('editorial', 'cotejo', 'falsas-una-por-una.json')


@functools.lru_cache(maxsize=1)
def false_one_by_one() -> dict:
    """(unit, base position, siglum) → (the lemma, the reading; '' for an absence)."""
    if not os.path.exists(FALSE_ONE_BY_ONE):
        return {}
    with open(FALSE_ONE_BY_ONE, encoding='utf-8') as fh:
        return {(x['unidad'], x['posicion'], x['testigo']): (x['lema'], x['lectura'])
                for x in json.load(fh)['lecturas']}


def _set_aside_one_by_one(uid: str, record: dict, excluded: dict, disputed: dict, counts: dict) -> None:
    rows = {k[1:]: v for k, v in false_one_by_one().items() if k[0] == uid}
    for note in record['notas'] if rows else ():
        for s, t in note['testigos'].items():
            lemma, reading = rows.get((note['posicion'], sigla(s))) or (None, None)
            said = t.get('lectura') or ''
            if lemma != note['lema'] or '-vl' in s or (note['_k'], s) in excluded \
                    or (said.lower() != reading if reading else said or t.get('silencio') != 'om.'):
                continue
            excluded[(note['_k'], s)] = (FALSE_BY_HAND, '', (note.get('puntajes') or {}).get(s),
                                         _form(note['lema'], said))
            disputed.pop((note['_k'], s), None)
            counts['última comprobación|' + FALSE_BY_HAND] = counts.get('última comprobación|' + FALSE_BY_HAND, 0) + 1


#: **Second chance** (Jorge, 2026-12-12: «un sistema de second_chance, donde la lectura que no
#: alcanza el puntaje se somete a un proceso con un switch, donde la lectura recibe ciertas
#: reparaciones para ser reingresada a la evaluación otra vez»; «empieza por la 1 y la 4»). A
#: reading set aside for its score only is repaired and scored again, with the witness check
#: redone on the repaired reading; it enters only at `THRESHOLD` or above.
#:
#: * `división` (4): the reading has another number of words than the lemma but nearly the same
#:   letters without spaces (≤ `SECOND_CHANCE_RATE` edits per letter): its form is the one it has
#:   divided as the lemma is; the reading published is the edition's, as printed.
#: * `recorte` (1): the reading is longer than the lemma and what it has over, at its end or its
#:   start, is letter for letter the base's next (previous) words: CollateX joined the
#:   neighbouring words to it. The rest is scored and published. Not done when that witness has
#:   an omission claimed on those very words next door (the words belong there: counted apart).
#: **Off since 2026-12-13** (see `RECOVER_CHECKED`).
SECOND_CHANCE = False
SECOND_CHANCE_RATE = 0.25
SECOND_CHANCE_IN = 'segunda oportunidad|{}|entra'
SECOND_CHANCE_OUT = 'segunda oportunidad|{}|sigue fuera'


#: **A reading set aside stands if it gives what the edition prints** (Jorge, 2026-12-26: «escribe esa
#: regla en el código del cotejo»; `printed_text`). A reading, omission or addition of an edition
#: that only its score or its routes set aside (`PRINTED_TEXT_REASONS`) is reliable when the base, with it
#: and with the readings of that witness that are reliable without this rule, gives letter by letter the
#: witness's text at the place. It is asked once the score and the routes have spoken, so that every
#: later rule (crossed pairs, visual confusion of Cᵉ, spelling, titles…) weighs it as any other, and
#: again at the end, with the readings left; the verification takes it (`verify.put_printed`). Of a claim
#: said `throughout`, only its own place is shown, and only that is said.
#: Mᵉ is in it since later that day (Jorge: «Añade Mᵉ a la regla nueva»), but for the readings with a word of
#: one of its section labels (`ms.has_a_label`, by the address), or whose address is not known.
#: Left out: what brings or drops a word of a title or a digit, an abbreviation taken for a word (`pe`,
#: `…pe… saṅkhittaṃ`), the places at the edge of a unit, and Eᵉ in the Cūḷaniddesa. In the Yamaka and the Paṭṭhāna
#: (`PRINTED_TEXT_APART`), where the PTS cuts words short, Eᵉ is compared part by part, and only the letters it
#: prints count for the margins.
#: This is a way in besides the score and the rounds, which the decision of 2026-12-13 had closed (see
#: `RECOVER_CHECKED`); `False`: as from then on.
#:
#: **Two proofs more** (Jorge, 2026-12-26, on the false negatives: «Sí»). `PRINTED_TOGETHER`: a reading set aside
#: whose neighbours of the same witness are set aside as well is asked with all of them, for one hid the other;
#: the words must also be well shared out among the notes, and the base's own words not stand there too
#: (`Printed.stands_together`). `PRINTED_IN_FULL`: a passage said `in full` is reliable when the edition has its
#: first words after the mark's word and, as many words on as the note says, goes on as the base after its mark
#: (`Printed.stands_in_full`). Until then every `in full` but `in full in part` was unreliable for want of a
#: method (2026-12-24).
#:
#: **And a third, beside an abbreviation or an edge** (Jorge, the same day: «si»). `PRINTED_OPEN`: a reading, never an
#: omission, with less than 15 letters on one side, for a `…pe…` or the end of a text cuts it there, stands if the two
#: sides give 30 between them (`Printed.stands_open`), and none of the notes leant on is left unproved. Not in
#: the Yamaka (`PRINTED_OPEN_NOT_IN`), where two of those seen were badly paired, until its cases are read.
#:
#: **A title beside a reading does not keep it out** (Jorge, the same day: «Sí, escribe el filtro»). `PRINTED_TITLES`:
#: what brings or drops a word of a title is asked too if, the titles, closings and ordinals taken away from both
#: sides, each has text left and it differs (`printed_text.titles_alone`): «abhisamitoti aṭṭhamaṃ», «abhisametoti». The
#: formula of the place (`sāvatthinidānaṃ`, `sāvatthī`) is text. Not in the Yamaka and the Paṭṭhāna, nor with a digit.
PRINTED_TEXT = True
PRINTED_TOGETHER = True
PRINTED_IN_FULL = True
PRINTED_OPEN = True
PRINTED_OPEN_NOT_IN = ('Yam ',)
PRINTED_TITLES = True
PRINTED_TITLES_NOT_IN = ('Yam ', 'Paṭṭh ')
#: **Two proofs more of a reading set aside** (Jorge, 2026-12-27: «Sí a todo»), asked of those the others leave out.
#: `PRINTED_PLAINLY`: the same proofs with the neighbours compared without what the editions write now one way now
#: another (length, dots, doubling, nasals), for one spelling of which there is no note hid the reading beside it; the
#: reading itself must be printed letter by letter, in whole words. `PRINTED_PAIRED`: the two texts, compared directly,
#: have there just what the note says, between neighbours that agree (`left_out.paired`). Neither of a word the edition
#: has a few words off (a change of order), nor of an elision.
PRINTED_PLAINLY = True
PRINTED_PAIRED = True
PRINTED_TEXT_REASONS = ('puntaje ', 'solo la reconstruye un camino', 'ningún camino la reconstruye',
                        'no hay página, lema o vecinas con que reconstruirla', own_path.UNPROVED)
PRINTED_IN_FULL_REASONS = ('no hay método que demuestre «escribe entero» en su sitio',
                           'no pasa los tres caminos del pasaje escrito en parte', own_path.NO_ROUTE)
PRINTED_TEXT_OF = ('Ce', 'Ee', 'Se', 'Ke', 'Ms')
PRINTED_TEXT_APART = ('Yam ', 'Paṭṭh ')
PRINTED_TEXT_IN = 'texto impreso|{}|entra'
PRINTED_TEXT_OUT = 'texto impreso|{}|vuelve a quedar fuera'


def _said_there(note: dict, s: str) -> tuple:
    """`(first base word, the one after the last, what the witness has there)`; '' where it has nothing."""
    said = note['testigos'][s]
    return (note['posicion'] - max(len(note['lema'].split()), 1), note['posicion'],
            '' if said.get('silencio') else said.get('lectura') or '')


def _stand_by_the_text(notes: list, asked, excluded: dict, held, printed) -> set:
    """Which of the claims `asked`, `(note key, witness)`, stand (`PRINTED_TEXT`). `held`: claims that are
    not to be leant on, besides the `excluded`, but where they are proved together (`PRINTED_TOGETHER`,
    `PRINTED_OPEN`)."""
    by_witness = {}
    for k, s in asked:
        by_witness.setdefault(s, set()).add(k)
    out, leant = set(), {}
    for s, keys in by_witness.items():
        reliable = _Beside(_said_there(n, s) for n in notes if s in n['testigos']
                           and (n['_k'], s) not in excluded and (n['_k'], s) not in held)
        every = _Beside(_said_there(n, s) for n in notes if s in n['testigos']
                        and n['testigos'][s].get('silencio') in (None, 'om.')) if PRINTED_TOGETHER else None
        opened = _Open(notes, s) if PRINTED_OPEN and sigla(s) in printed.marks else None
        for note in notes:
            if note['_k'] not in keys or s not in note['testigos']:
                continue
            claim, said = _said_there(note, s), note['testigos'][s]
            a, b, reading = claim
            near = reliable.near(a, b)
            beside = [o for o in every.near(a, b) if o != claim] if every is not None else None
            if said.get('completa'):
                count = int((said.get('extension') or {}).get('words') or 0)
                stands = any(o is not None and printed.stands_in_full(sigla(s), a, b, reading, count, o)
                             for o in (near, beside))
            else:
                stands = printed.stands(sigla(s), a, b, reading, near) or \
                    beside is not None and printed.stands_together(sigla(s), a, b, reading, beside)
            if stands:
                out.add((note['_k'], s))
            elif opened is not None and _kind(note, s) in ('lectura', 'adición (inserts X)'):
                on = printed.stands_open(sigla(s), a, b, reading, opened.said.near(a, b), opened.stops.near(a, b))
                if on is not None:
                    leant[note['_k'], s] = {(k, s) for o in on for k in opened.keys[o]}
    # the note of the unit's own title (`collate.TITLE_NOTE_APART`) is set aside for being a title, not for being
    # unproved: the letters compared had it in them («vedanā sāvatthi tatra voca», SN 45.29, Eᵉ)
    titles = {(n['_k'], s) for n in notes if n['posicion'] == 1 for s in n['testigos']
              if printed_text.of_a_title(n['lema'], _said_there(n, s)[2])} if leant and co.TITLE_NOTE_APART else ()
    while leant:                # what leans on a note still unproved does not stand, nor what leans on that
        fall = [c for c, on in leant.items()
                if any((o in excluded or o in held) and o not in out and o not in leant and o not in titles
                       for o in on)]
        if not fall:
            break
        for c in fall:
            del leant[c]
    return out | set(leant)


def _stand(notes: list, asked, excluded: dict, held, printed) -> set:
    """`_stand_by_the_text`, and of what does not stand by it, by `PRINTED_PLAINLY` and `PRINTED_PAIRED`."""
    from foureditions.alignment import left_out
    out = _stand_by_the_text(notes, asked, excluded, held, printed)
    left = {}
    by_key = {n['_k']: n for n in notes}
    for k, s in set(asked) - out:
        said = by_key[k]['testigos'].get(s) or {}
        if said.get('completa') or said.get('silencio') not in (None, 'om.'):
            continue
        a, b, reading = claim = _said_there(by_key[k], s)
        lemma = ' '.join(printed.base[a:b])
        if a < 0 or b > len(printed.base) or printed.moves(sigla(s), a, b, reading) \
                or printed_text.has_a_title(reading) \
                or reading and (is_elision(lemma, reading) or left_out.cut_or_strange(lemma.split(), reading.split())
                                or not printed.prints(sigla(s), a, b, reading)):
            continue
        left[k, s] = claim
    if left and PRINTED_PLAINLY:
        with printed_text.plainly():
            got = _stand_by_the_text(notes, set(left), excluded, held, printed.anew())
        out |= got
        left = {c: x for c, x in left.items() if c not in got}
    if left and PRINTED_PAIRED:
        for (k, s), (a, b, reading) in left.items():
            near = printed.near(sigla(s), a, b, 5 * left_out.WIDE)
            if near and left_out.paired(printed.base, printed.words[sigla(s)], a, b, reading, near):
                out.add((k, s))
    return out


class _Open:
    """The notes of one witness as `Printed.stands_open` asks for them: what it `said` (`keys`: in which notes), and
    where it `stops`, for it abbreviates. A passage `in full` is neither."""

    def __init__(self, notes, s):
        self.keys, stops = {}, []
        for n in notes:
            said = n['testigos'].get(s)
            if said is None:
                continue
            if said.get('silencio') not in (None, 'om.'):
                stops.append(_said_there(n, s))
            elif not said.get('completa'):
                self.keys.setdefault(_said_there(n, s), []).append(n['_k'])
        self.said, self.stops = _Beside(self.keys), _Beside(stops)


class _Beside:
    """What one witness has in its notes, `(start, end, reading)`, to ask for those near a place."""

    def __init__(self, claims):
        self.claims = sorted(claims)
        self.starts = [a for a, _, _ in self.claims]
        self.ends = list(itertools.accumulate((b for _, b, _ in self.claims), max))    # an inner note ends before its outer one

    def near(self, a: int, b: int) -> list:
        return self.claims[bisect.bisect_left(self.ends, a - printed_text.AROUND):
                           bisect.bisect_right(self.starts, b + printed_text.AROUND)]


#: letters no Pāli word has: a reading with one is a remark of the editors («for rūpaṃ reading», Kv I.1)
_NOT_PALI = re.compile(r'[fqwxz]')


def _left_to_the_titles(uid: str, lemma: str, reading: str) -> bool:
    """Whether the rules on titles, and not the edition's text, decide on what changes there (`PRINTED_TITLES`)."""
    if not printed_text.of_a_title(lemma, reading):
        return False
    return not PRINTED_TITLES or uid.startswith(PRINTED_TITLES_NOT_IN) or any(c.isdigit() for c in reading) \
        or printed_text.titles_alone(lemma, reading, _names)


def _not_a_reading(note: dict, s: str) -> bool:
    """Whether what the witness has there is an abbreviation or, in Mᵉ, has a label of its editors."""
    reading = _said_there(note, s)[2]
    added = set(reading.split()) - set(note['lema'].split())
    if added & {'pe', 'pa', 'la'} or added and added <= {'saṅkhittaṃ', 'saṃkhittaṃ'} \
            or any(_NOT_PALI.search(w.lower()) for w in added):
        return True
    if s != 'Ms' or not reading:
        return False
    at = (note.get('direcciones') or {}).get(s) or {}
    if not at.get('start') or not at.get('end'):
        return True
    from foureditions.sources import ms
    return ms.has_a_label(str(at['start'][0]), str(at['end'][0])) is not False


def _let_in_by_the_text(uid: str, record: dict, excluded: dict, counts: dict, words: dict, marks: dict) -> tuple:
    """Take out of `excluded` the claims that stand. `({claim: why it was set aside}, the texts)`."""
    printed = printed_text.Printed(record['lema_base'], words, None, marks,
                                   printed_text.OVER if uid.startswith(printed_text.OVER_IN) else 0.0)
    asked = set()
    for note in record['notas']:
        for s in note['testigos']:
            got, kind = excluded.get((note['_k'], s)), _kind(note, s)
            if not got or sigla(s) not in words:
                continue
            if kind == 'in full':
                if not PRINTED_IN_FULL or not str(got[0]).startswith(PRINTED_IN_FULL_REASONS):
                    continue
            elif kind not in ('lectura', 'omisión', 'adición (inserts X)') \
                    or not str(got[0]).startswith(PRINTED_TEXT_REASONS) \
                    or _left_to_the_titles(uid, note['lema'], _said_there(note, s)[2]) or _not_a_reading(note, s):
                continue
            asked.add((note['_k'], s))
    stand = _stand(record['notas'], asked, excluded, (), printed)
    by_key = {note['_k']: note for note in record['notas']}
    was = {}
    for claim in stand:
        was[claim] = excluded.pop(claim)
        k = PRINTED_TEXT_IN.format(_kind(by_key[claim[0]], claim[1]))
        counts[k] = counts.get(k, 0) + 1
    return was, printed


def _still_stand(record: dict, was: dict, excluded: dict, counts: dict, printed) -> None:
    """Ask again of the claims let in, once every rule has spoken: one that leant on a reading set aside
    since goes back. Those that stay are named in their note (`impreso`)."""
    asked = {c for c in was if c not in excluded}
    stand = _stand(record['notas'], asked, excluded, was, printed)
    for note in record['notas']:
        for s in list(note['testigos']):
            claim = (note['_k'], s)
            if claim in stand:
                note.setdefault('impreso', []).append(sigla(s))
            elif claim in asked:
                excluded[claim] = was[claim]
                k = PRINTED_TEXT_OUT.format(_kind(note, s))
                counts[k] = counts.get(k, 0) + 1


def _edits(a: str, b: str) -> int:
    from rapidfuzz.distance import Levenshtein
    return Levenshtein.distance(a, b)


def _divided_as(lemma: list, reading: list) -> list:
    """The reading's letters cut where the lemma's words end, through an alignment of the two
    letter strings: as many pieces as the lemma has words."""
    L, R = ''.join(letters(lemma)), ''.join(letters(reading))
    ends, k = [], 0
    for w in letters(lemma)[:-1]:
        k += len(w)
        ends.append(k)
    ops = sequences.opcodes(L, R)
    cut = []
    for e in ends:
        for tag, i1, i2, j1, j2 in ops:
            if i1 <= e <= i2:
                cut.append(j1 + (round((e - i1) * (j2 - j1) / (i2 - i1)) if i2 > i1 else 0))
                break
    pieces, prev = [], 0
    for c in cut + [len(R)]:
        c = max(prev, min(c, len(R)))
        pieces.append(R[prev:c])
        prev = c
    return pieces


def _second_chance_repair(lemma: list, reading: list, base: list, position: int):
    """`(how, reading to publish, form to score, words given back)` or None."""
    def near(a, b):
        x, y = ''.join(letters(a)), ''.join(letters(b))
        return bool(x and y) and _edits(x, y) <= SECOND_CHANCE_RATE * max(len(x), len(y))
    L, R = lemma, reading
    if not R:
        return None
    if len(R) != len(L) and near(L, R):
        from foureditions.alignment import sandhi as _sandhi
        if (len(R) < len(L) and _sandhi.phrase_sandhi(L, R)) or \
                (len(L) < len(R) and _sandhi.phrase_sandhi(R, L)):
            return None                  # phrase sandhi: a convention, not a variant to rescue
        pieces = _divided_as(L, R)
        return 'división', ' '.join(R), _form(' '.join(letters(L)), ' '.join(pieces)), None
    if len(R) > len(L):
        first = position - len(L)          # 0-based index of the lemma's first word
        for t in range(1, len(R)):
            tail, core = R[-t:], R[:-t]
            if letters(tail) == letters(base[position:position + t]) and near(L, core):
                form = _form(' '.join(letters(L)), ' '.join(letters(core)))
                if len(core) != len(L):
                    form = _form(' '.join(letters(L)), ' '.join(_divided_as(L, core)))
                return 'recorte', ' '.join(core), form, ('después', t)
            head, core = R[:t], R[t:]
            if first - t >= 0 and letters(head) == letters(base[first - t:first]) and near(L, core):
                form = _form(' '.join(letters(L)), ' '.join(letters(core)))
                if len(core) != len(L):
                    form = _form(' '.join(letters(L)), ' '.join(_divided_as(L, core)))
                return 'recorte', ' '.join(core), form, ('antes', t)
    return None


def _second_chance(record: dict, excluded: dict, counts: dict, table: dict, txt: dict,
                   heat_of) -> None:
    base = record['lema_base']
    base = base.split() if isinstance(base, str) else [str(w) for w in base]
    by_place = {}
    for note in record['notas']:
        by_place.setdefault(note['posicion'], []).append(note)
    for note in record['notas']:
        for s in list(note.get('testigos') or ()):
            got = excluded.get((note['_k'], s))
            if not got or not str(got[0]).startswith('puntaje ') or _of_the_vri(s):
                continue
            kind, ed = _kind(note, s), sigla(s)
            if kind != 'lectura' or ed not in _EDITION or _EDITION[ed] not in txt:
                continue
            reading = note['testigos'][s].get('lectura') or ''
            L = note['lema'].split()
            fix = _second_chance_repair(L, reading.split(), base, note['posicion'])
            if fix is None:
                continue
            how, new_reading, form, given = fix
            if given:
                side, t = given
                at = note['posicion'] + t if side == 'después' else note['posicion'] - len(L)
                if any((other.get('testigos') or {}).get(s, {}).get('silencio')
                       for other in by_place.get(at, ()) if other is not note):
                    k = f'segunda oportunidad|{how}|la sobra es una omisión de al lado'
                    counts[k] = counts.get(k, 0) + 1
                    continue
            como = heat_of(note, ed, new_reading)
            q = puntaje(kind, form, como, table)
            if q < THRESHOLD:
                k = SECOND_CHANCE_OUT.format(how)
                counts[k] = counts.get(k, 0) + 1
                continue
            del excluded[(note['_k'], s)]
            note.setdefault('puntajes', {})[s] = round(q, 3)
            if new_reading != reading:
                note['testigos'][s]['lectura'] = new_reading
            k = SECOND_CHANCE_IN.format(how)
            counts[k] = counts.get(k, 0) + 1


#: **Attestation by the parallel editions** (Jorge, 2026-12-13: «nuevo criterio de puntaje: para
#: segunda y tercera ronda: Si una posible lectura X aparece igual en otra edición paralela Y en
#: el mismo contexto, entonces gana puntaje x atestiguamiento x cada edición paralela donde
#: aparece aprobada»). A reading set aside only for its score gains by each other edition that
#: has the same letters in the same note and entered: each one divides what is left of doubt by
#: `ATTESTED_BY`, always from the reading's own first score. Round 2 counts the editions that
#: entered by their own score; round 3, after the second chance, also those entered in round 2.
#: It replaces the twin rule of 2026-12-07 (entry outright). Fabricated readings below the
#: threshold: 14 of 14 valid with an approved edition beside them, 35 % without.
#: **Silences never gain** (Jorge, 2026-12-13: «las lecturas que señalan supresión, no deben ser
#: bonificadas con puntaje y deben cruzar el umbral de 0.93 y las rondas»): an omission or an
#: abbreviation enters by its own score or not at all. Nor does a reading that is a piece of the
#: lemma (it may be the same misalignment).
ATTESTED_BY = 10


def attested(q: float, editions: int) -> float:
    """The score `q` once `editions` approved parallel editions have the same reading."""
    return 1 - (1 - q) / ATTESTED_BY ** editions


def _attest(notes: list, excluded: dict, counts: dict) -> None:
    """One round of attestation (`ATTESTED_BY`): what it admits counts from the next round on."""
    for note in notes:
        key = note['_k']
        mine = {s: ''.join(letters((t.get('lectura') or '').split()))     # '' for a silence
                for s, t in (note.get('testigos') or {}).items()
                if not t.get('silencio') and not _of_the_vri(s) and '-vl' not in s}
        approved = {s for s in mine if mine[s] and (key, s) not in excluded}
        if not approved:
            continue
        for s, said in mine.items():
            got = excluded.get((key, s))
            if not said or not got or not str(got[0]).startswith('puntaje ') or got[2] is None \
                    or got[3] == 'la lectura es un trozo del lema':
                continue
            editions = sum(mine[x] == said for x in approved)
            q = attested(got[2], editions)
            if editions and q >= THRESHOLD:
                del excluded[(key, s)]
                note.setdefault('puntajes', {})[s] = round(q, 3)
                k = TWIN.format(_kind(note, s))
                counts[k] = counts.get(k, 0) + 1


#: **False absences** (Jorge, 2026-12-13: «hay ausentes que están presentes», «veo muchos absent
#: falsos»; «Sí» to the rule). A silence (omission or abbreviation) is not published when the
#: edition's own text has the lemma at the place: the edition counts as reading the base (the
#: card's `base`), and the claim stays in the manual review with this reason. The test ignores
#: spelling (nasals, `b`/`v`, `ḷ`/`l`, double consonants) and word division:
#:
#: * `sides`: the lemma between two to seven base words on each side, the stretch being the only
#:   one in the base or, repeated seven words wide, no rarer in the edition than in the base;
#: * `one side`: the lemma with three to eight base words on one side, the only such stretch:
#:   taken only where the collation's own check had found the lemma (`REFUTED_OMISSION`);
#: * neither where the edition also has the three words of each side together without the lemma.
#:
#: Fabricated: `sides` found the lemma in 49 of 7,673 true omissions (0.6 %) and in 71 % of the
#: words present. Corpus, XML of 2026-12-13, before the largest Paṭṭhāna units: 1,682 by `sides`.
FALSE_ABSENCES_OUT = True
PRESENT = 'la edición trae las palabras en su sitio'
REFUTED_OMISSION = 'el testigo la trae'
_PRESENCE_NASAL = re.compile('[ṃṁŋṅñṇnm]')
_PRESENCE_DOUBLE = re.compile(r'([^aāiīuūeo])\1+')


def _presence_word(w: str) -> str:
    w = _PRESENCE_NASAL.sub('n', elementary.only_letters(w.lower()))
    return _PRESENCE_DOUBLE.sub(r'\1', w.replace('b', 'v').replace('ḷ', 'l'))


def _presence_join(words) -> str:
    return _PRESENCE_DOUBLE.sub(r'\1', ''.join(words))


class _Presence:
    """Where a text has the base's words, for `FALSE_ABSENCES_OUT`."""

    def __init__(self, base: list):
        self.words = [_presence_word(w) for w in base]
        self.base = _presence_join(self.words)
        self.texts, self.seen = {}, {}

    def add(self, ed: str, text: str) -> None:
        self.texts[ed] = _presence_join(_presence_word(w) for w in text.split())

    def _count(self, where: str, x: str) -> int:
        """0, 1 or 2 (several) occurrences of `x` in the base (`''`) or an edition's text."""
        got = self.seen.get((where, x))
        if got is None:
            t = self.texts[where] if where else self.base
            i = t.find(x)
            got = 0 if i < 0 else 1 if t.find(x, i + 1) < 0 else 2
            self.seen[(where, x)] = got
        return got

    def _times(self, where: str, x: str) -> int:
        got = self.seen.get((where, x, 'all'))
        if got is None:
            got = (self.texts[where] if where else self.base).count(x)
            self.seen[(where, x, 'all')] = got
        return got

    def find(self, ed: str, start: int, end: int) -> str:
        """`'sides'`, `'one side'` or `''` for the base words `[start, end)` in `ed`."""
        B = self.words
        lemma = B[start:end]
        if not _presence_join(lemma):
            return ''
        before, after = B[max(0, start - 3):start], B[end:end + 3]
        if before and after and self._count(ed, _presence_join(before + after)):
            return ''
        for k in range(2, 8):
            before, after = B[max(0, start - k):start], B[end:end + k]
            if not before or not after:
                break
            x = _presence_join(before + lemma + after)
            if not self._count(ed, x):
                break                   # nor is a longer stretch
            n = self._count('', x)
            if not n:
                break
            if n == 1 or (k == 7 and self._times(ed, x) >= self._times('', x)):
                return 'sides'
        for side in (0, 1):
            for k in range(3, 9):
                x = _presence_join(B[max(0, start - k):start] + lemma if side == 0
                                   else lemma + B[end:end + k])
                if len(x) < 14:
                    continue
                if not self._count(ed, x):
                    break
                if self._count('', x) == 1:
                    return 'one side'
        return ''


def _set_aside_false_absences(record: dict, txt: dict, excluded: dict, disputed: dict,
                              counts: dict) -> None:
    """Set aside with the reason `PRESENT` the silences of `FALSE_ABSENCES_OUT`."""
    base = record['lema_base']
    base = base.split() if isinstance(base, str) else [str(w) for w in base]
    where = None
    for note in record['notas']:
        lemma = note['lema'].split()
        end = note['posicion']
        start = end - len(lemma)
        for s, t in (note.get('testigos') or {}).items():
            key, ed = (note['_k'], s), _EDITION.get(sigla(s))
            if not t.get('silencio') or _of_the_vri(s) or not isinstance(txt.get(ed), str) \
                    or not txt[ed] or start < 0 or base[start:end] != lemma:
                continue
            got = excluded.get(key)
            if got and not str(got[0]).startswith('puntaje '):
                continue
            if where is None:
                where = _Presence(base)
            if ed not in where.texts:
                where.add(ed, txt[ed])
            how = where.find(ed, start, end)
            if how == 'sides' or (how == 'one side' and got and got[1] == REFUTED_OMISSION):
                excluded[key] = (PRESENT, got[1] if got else '', (note.get('puntajes') or {}).get(s),
                                 got[3] if got else 'silencio')
                disputed.pop(key, None)
                k = f"ausencia falsa|{_kind(note, s)}|{'dos lados' if how == 'sides' else 'un lado'}"
                counts[k] = counts.get(k, 0) + 1


def recovered(kind: str, forma: str, como: str) -> bool:
    return RECOVER_CHECKED and kind == 'lectura' and forma in RECOVERED and como == CHECKED
RELIABILITY = project_path('fiabilidad.json')
_RELIABILITY_TABLE = None


def _reliability_table() -> dict:
    """Frozen table written by `medir_fiabilidad.py --tabla`: fabricated and
    valid claim counts for each signal combination. Without it, quality
    control cannot be applied; report that explicitly."""
    global _RELIABILITY_TABLE
    if _RELIABILITY_TABLE is None:
        if not os.path.exists(RELIABILITY):
            raise RuntimeError(f'falta {RELIABILITY}: `python3 medir_fiabilidad.py '
                               '--tabla` la escribe (o `--sin-revisar`)')
        with open(RELIABILITY, encoding='utf-8') as fh:
            _RELIABILITY_TABLE = json.load(fh)
    return _RELIABILITY_TABLE


FEW = 30      # fewer fabricated cases: a combination cannot decide alone
#: **An addition the literal check does not confirm is not scored with those it confirms**
#: (Jorge, 2026-12-13). Its own combinations have few fabricated cases, and the fallback to the
#: whole class gave it the score of the confirmed ones (111 of 140): 0.924 with the table of
#: 2026-10-10, 0.964 with the one of 2026-12-13, so 4,040 of them crossed the threshold.
#: Fabricated, 24 of the 29 unconfirmed were valid (83 %).
CONFIRMED_APART = ('adición (inserts X)',)


def puntaje(kind: str, forma: str, literal: str, table: dict = None) -> float:
    """Claim reliability: valid proportion among fabricated claims with the
    same signals, shrunk toward the mean to avoid trusting sparse combinations.

    **If the exact combination has few cases** (`FEW`), do not let it
    decide: use its class with the same witness check, ignoring form; if
    still insufficient, use the entire class. Previously, fallback to the
    overall mean, just below threshold, excluded 231 corpus `in full` claims
    from a combination with only 21 fabricated cases, and 170 from one with
    none, although 97 % of `in full` claims were valid. An entirely unfabricated
    class retains the mean: unmeasured cases are not accepted by default."""
    table = table or _reliability_table()
    if '_respaldo' not in table:
        r = {}
        for k_, (n_, v_) in table['celdas'].items():
            cl, _fo, li = k_.split('|')
            for level in (f'{cl}||{li}', f'{cl}||') + (
                    (f'{cl}||*',) if li != CHECKED else ()):     # `*`: not confirmed
                a_, b_ = r.get(level, (0, 0))
                r[level] = (a_ + n_, b_ + v_)
        table['_respaldo'] = r
    k = table['suavizado']
    for level, (n, valid) in (
            ('cell', table['celdas'].get(f'{kind}|{forma}|{literal}', (0, 0))),
            ('check', table['_respaldo'].get(f'{kind}||{literal}', (0, 0))),
            ('class', table['_respaldo'].get(f'{kind}||', (0, 0)))):
        if n >= FEW:
            return (valid + k * table['media']) / (n + k)
        if level == 'check' and kind in CONFIRMED_APART and literal != CHECKED:
            # however few, its own cases and not the confirmed ones decide
            n, valid = table['_respaldo'].get(f'{kind}||*', (0, 0))
            return (valid + k * table['media']) / (n + k) if n else 0.0
    return table['media']


def _form(lemma: str, reading: str) -> str:
    """Formal relationship between lemma and reading, visible without consulting
    the witness and the strongest predictor of validity: one word replacing
    another is valid 98.6 % of the time; a reading comprising part of the
    lemma, never (11,699 fabricated claims, 2026-10-10)."""
    L, R = lemma.split(), reading.split()
    if not R:
        return 'silencio'
    if ''.join(L) == ''.join(R):
        return 'las mismas letras, otra división'
    if len(L) == 1 and len(R) == 1 and len(R[0]) < len(L[0]) \
            and (L[0].endswith(R[0]) or L[0].startswith(R[0])):
        return 'la lectura es un trozo del lema'
    if co.canonical_sandhi(''.join(L)) == co.canonical_sandhi(''.join(R)):
        return 'solo cambia la juntura'
    # the engine's sandhi enriched with Geiger's (Jorge, 2026-12-13: «el sandhi actualizado
    # debería enriquecer el sandhi del motor»): the same words joined by phrase sandhi
    from foureditions.alignment import sandhi as _sandhi
    if (len(R) < len(L) and _sandhi.phrase_sandhi(L, R)) or \
            (len(L) < len(R) and _sandhi.phrase_sandhi(R, L)):
        return 'solo cambia la juntura'
    if len(R) - len(L) >= 2:
        return 'lectura dos o más palabras más larga que el lema'
    if len(L) - len(R) >= 2:
        return 'lectura dos o más palabras más corta que el lema'
    if len(L) == len(R) and len(L) > 1 and any(a == b for a, b in zip(L, R)):
        return 'lema con palabras que no varían'
    if len(L) != len(R):
        return 'otro número de palabras (±1)'
    return 'palabra por palabra' if len(L) > 1 else 'una palabra por otra'


# ─────────────────────────────────────────────── omission similarity
# Jorge's idea (2026-10-10): "sometimes it reports omission but the word
# may be present in a compound or with apostrophes; alignment may also
# be wrong". Normalize both sides identically, removing punctuation and
# spaces; fuzzy-search the resulting strings: comparison yields
# a similarity score rather than a binary answer.
#
# Without spaces, each edition's word boundaries cease to matter. Three
# safeguards prevent misleading searches: seek the word with its neighbors
# (`kho` alone occurs inside many strings); search near the expected
# position rather than throughout a formulaic witness, widening only
# when necessary; failure to find it does not prove absence:
# locate both neighbors and inspect the intervening text.
HEAT_CONTEXT = 30           # base letters on each side of the lemma
RADIOS = (500, 2000, 8000)    # witness letters around the expected position
PLACED = 0.80                # minimum neighbor similarity for accepting a location


def letters(words) -> list:
    """Each word reduced to lowercase letters, without punctuation,
    apostrophes or digits. Joining yields the unspaced string."""
    return [elementary.only_letters(w.lower()) for w in words]


HEAT = 0.90    # minimum similarity for accepting a hypothesis (Jorge, 2026-10-10)


def omission_heat(k: dict) -> str:
    """One of four similarity-based omission outcomes. Valid in the fabricated truth, by the
    reliability table in force (`fiabilidad.json`, omissions of 2026-12-22, 3,325): 95.5 % for
    "skips it", 68.6 % for "contains it", 46.3 % for intermediate cases. Most of the rest are true
    omissions cut where another edition's note begins (docs/PLAN-omisiones.md, phase 4)."""
    if k is None:
        return 'sin contexto'
    if k['salta'] >= HEAT and k['salta'] >= k['trae'] - 0.01:
        return 'el testigo la salta'
    if k['trae'] >= HEAT and k['trae'] > k['salta'] + 0.01:
        return 'el testigo la trae'
    return 'ni una ni otra'


def moorings(base: list, witness: list) -> tuple:
    """Search bounds: words occurring exactly ONCE in both base and witness
    (`collate.anclas`), unlikely to be mismatched, plus the witness letter
    count preceding each word. `base` and `witness` are letter-only word lists."""
    accumulated = [0]
    for w in witness:
        accumulated.append(accumulated[-1] + len(w))
    return co.anchors(base, witness), accumulated


def zone_of(a: int, b: int, anchored: tuple) -> tuple:
    """Witness letter span corresponding to base `[a, b)`: from the last
    preceding anchor to the first following one, allowing room for neighbors.
    Formulaic text without nearby anchors gives a wide span, necessarily,
    but never the entire witness."""
    import bisect
    pairs, accumulated = anchored
    bs = [x for x, _ in pairs]
    i = bisect.bisect_left(bs, a) - 1
    j = bisect.bisect_left(bs, b)
    start = accumulated[pairs[i][1]] if i >= 0 else 0
    end = accumulated[pairs[j][1] + 1] if j < len(pairs) else accumulated[-1]
    return max(0, start - 2 * HEAT_CONTEXT), end + 2 * HEAT_CONTEXT


def witness_letters(text: str) -> list:
    """Witness words reduced to letters for similarity checks. Deliberately
    **bypass `collate._for_collation`**: that filter removes standalone Roman
    numerals, including similar two-letter Pāli words (`vi`, `ci`, `mi`;
    defect recorded in `CLAUDE.md`). Witness `vi lokite` reaches collation
    as `lokite`, and the note reports that reading; here inspect the actual
    print, including `vi`. Remove only abbreviation marks, which are not text."""
    return [w for w in letters(co._PEYYALA.sub(' ', text or '').split()) if w]


def heat(a: int, b: int, base: list, accumulated: list, witness: str,
          zone: tuple = None) -> dict:
    """Witness content corresponding to base words `[a, b)`.

    `base` contains letter-only base words; `acum`, their preceding letter
    counts; `witness`, the witness's unspaced letter string. Find letters
    preceding the lemma, then those following it; text BETWEEN those
    neighbors is the witness's counterpart. Return:

    - `before`, `after`: similarity (0–1) for each located neighbor;
    - `lemma`: similarity between lemma and intervening witness text —0 for
      absence, 1 for identity, intermediate for another form—;
    - `hueco`: number of intervening letters.

    `zona` bounds the search to a witness span (`zone_of`).

    `None` if context is missing (lemma touches the unit boundary) or the
    fuzzy-search library is unavailable."""
    try:
        from rapidfuzz import fuzz
    except ImportError:
        return None
    lemma = ''.join(base[a:b])
    before = ''.join(base[max(0, a - 15):a])[-HEAT_CONTEXT:]
    after = ''.join(base[b:b + 15])[:HEAT_CONTEXT]
    if len(before) < 10 or len(after) < 10 or not lemma or not witness:
        return None
    center = int(accumulated[a] / max(1, accumulated[-1]) * len(witness))
    best = None
    # with anchors, search only between them; otherwise search around the
    # proportionally expected location, widening on failure
    spans = [zone] if zone else [(max(0, center - r), center + r) for r in RADIOS]
    for start, hasta in spans:
        txt_zone = witness[start:hasta]
        x = fuzz.partial_ratio_alignment(before, txt_zone)
        if x is None:
            continue
        before_end = start + x.dest_end
        rest = witness[before_end:before_end + 2 * len(lemma) + 4 * HEAT_CONTEXT]
        y = fuzz.partial_ratio_alignment(after, rest)
        if y is None:
            continue
        middle = rest[:y.dest_start]
        # …and both complete hypotheses against the same span: the witness
        # SKIPS the lemma (contiguous neighbors) or CONTAINS it (neighbors around
        # the lemma). The better-fitting hypothesis has the higher similarity.
        short = lemma if len(lemma) <= 2 * HEAT_CONTEXT else \
            lemma[:HEAT_CONTEXT] + lemma[-HEAT_CONTEXT:]
        r = {'antes': x.score / 100, 'despues': y.score / 100,
             'lema': fuzz.ratio(lemma, middle) / 100 if middle else 0.0,
             'hueco': len(middle), 'letras_lema': len(lemma),

             'salta': fuzz.partial_ratio(before + after, txt_zone) / 100,
             'trae': fuzz.partial_ratio(before + short + after, txt_zone) / 100}
        if best is None or min(r['antes'], r['despues']) > \
                min(best['antes'], best['despues']):
            best = r
        if min(r['antes'], r['despues']) >= PLACED:
            break               # found near its expected position: do not widen
    return best


CHUNK = 'la lectura es un trozo del lema'
SIMILARITY = 60       # minimum similarity (0–100) matching a reading word
                    # to a lemma word when splitting a double note


def double_part(lemma: list, reading: list) -> tuple:
    """Separate a reading with MORE words than its lemma into variation and
    addition. Used to CHECK note halves; print the complete note (splitting
    into two notes was tested and performed worse on the web).

    `upagacchi` → `upagañchi saddhiṃ` asserts two things: the witness reads
    `upagañchi` and adds `saddhiṃ`. Match each lemma word to the most similar
    reading word, in order; remaining words are additions. Return
    `(variant, additions)`: `variante` contains reading words matched to
    lemma words one by one; `añadidos` lists `(after which lemma word
    —-1 = before the first—, words)`. Return `None` if any lemma word lacks
    a match: this is then not a double note and remains unchanged."""
    from rapidfuzz import fuzz
    n, m = len(lemma), len(reading)
    if not 0 < n < m:
        return None
    # ordered alignment maximizing total similarity, computed from the end without recursion
    # (2026-12-12: a 3,003-word Cᵉ reading in Paṭṭh I.3 exceeded Python's recursion depth and
    # aborted the whole publication); same values and the same tie rule (take on a tie)
    NEG = -1e9
    val = [[0.0] * (m + 1) for _ in range(n + 1)]
    take = [[False] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row, nxt = val[i], val[i + 1]
        for j in range(m, -1, -1):
            if m - j < n - i:
                row[j] = NEG
                continue
            p = fuzz.ratio(lemma[i], reading[j])
            a, b = p + nxt[j + 1], row[j + 1]
            if a >= b:
                row[j], take[i][j] = a, True
            else:
                row[j] = b
    pares, i, j = [], 0, 0
    while i < n and j < m:
        if take[i][j]:
            pares.append(j)
            i += 1
        j += 1
    parejas = tuple(pares)
    if len(parejas) != n or any(fuzz.ratio(lemma[i], reading[j]) < SIMILARITY
                                for i, j in enumerate(parejas)):
        return None
    añadidos, previous = [], -1
    for i, j in list(enumerate(parejas)) + [(n, m)]:
        if j - previous > 1:
            añadidos.append((i - 1, reading[previous + 1:j]))
        previous = j
    return [reading[j] for j in parejas], añadidos


NEAR = 12      # base letters on each side for resolving a "lemma fragment"


def reading_heat(a: int, b: int, base: list, reading: str, witness: str,
                  zone: tuple, otra: str = None) -> str:
    """Omission-style similarity check for any READING —one word, several,
    or with an extra word—: attach adjoining base letters on both sides
    to the note reading and, separately, the lemma, then compare their fits
    within the witness span. Compare letters, not words: edition-specific
    divisions and combined variation/addition notes do not matter.

    `base` is letter-only by word; `lectura`, contiguous letters. `otra`
    changes the comparison target: normally the base lemma; for half of a
    double note, the reading without that half."""
    try:
        from rapidfuzz import fuzz
    except ImportError:
        return 'sin contexto'
    before = ''.join(base[max(0, a - 8):a])[-NEAR:]
    after = ''.join(base[b:b + 8])[:NEAR]
    # At unit boundaries —heading or ending— one side is missing: use twice
    # the available context. Only absence of both prevents comparison
    # (requiring both excluded 1,530 corpus readings).
    if len(before) < 6 and len(after) >= 6:
        before, after = '', ''.join(base[b:b + 16])[:2 * NEAR]
    elif len(after) < 6 and len(before) >= 6:
        before, after = ''.join(base[max(0, a - 16):a])[-2 * NEAR:], ''
    elif len(before) < 6 and len(after) < 6:
        return 'sin contexto'
    txt_zone = witness[zone[0]:zone[1]]
    if otra is None:
        otra = ''.join(base[a:b])
    lect = fuzz.partial_ratio(before + reading + after, txt_zone) / 100
    lemma = fuzz.partial_ratio(before + otra + after, txt_zone) / 100
    if lect >= HEAT and lect > lemma:
        return 'el testigo trae la lectura'
    if lemma >= HEAT and lemma > lect:
        return 'el testigo trae lo de la base'
    if lect >= HEAT and lemma >= HEAT:
        return 'empate caliente'
    return 'ni una ni otra'


def refine_form(forma: str, a: int, b: int, base: list, reading: str,
                witness: str, zone: tuple) -> str:
    """Distinguish two meanings of `_form`'s "lemma fragment" by consulting
    the witness (2026-10-10). Combine adjacent base letters with the LEMMA
    and, separately, the note READING; compare their witness-span fits. If
    lemma wins, the witness has it whole —split or fused with its neighbor—
    while the note supplies only part: retain fragment status. If reading
    wins, the witness genuinely has a shorter form (`tumhe` for `tumhehi`),
    a one-word replacement. Ties or poor fits retain fragment status:
    undemonstrated claims stay excluded. Without this check, calibration
    on split words removed 2,763 corpus readings.

    `base` contains letter-only words; `lectura`, letters."""
    if forma != CHUNK:
        return forma
    try:
        from rapidfuzz import fuzz
    except ImportError:
        return CHUNK
    before = ''.join(base[max(0, a - 8):a])[-NEAR:]
    after = ''.join(base[b:b + 8])[:NEAR]
    txt_zone = witness[zone[0]:zone[1]]
    con_lema = fuzz.partial_ratio(before + ''.join(base[a:b]) + after, txt_zone)
    con_lectura = fuzz.partial_ratio(before + reading + after, txt_zone)
    if con_lectura > con_lema and con_lectura >= 100 * HEAT:
        return 'una palabra por otra'
    return CHUNK


# ─────────────────────────────────────────────── apparatus reports
# A `v.l.` clause cites an apparatus: "this edition reports this reading
# at this word". Reading text comes from its footnote; the possible error
# is LOCATION, associating a footnote with the wrong word. The harness
# fabricates no footnotes, so this class formerly entered without a score,
# bypassing the rule (Jorge, 2026-10-10: "if they bypass it, the rule is broken").
#
# Score measurable evidence: the footnote call attaches to a witness word.
# Find that word on the cited page and ask the same question as for any
# reading: does the witness have THAT word where the base has the lemma?
# Use the same similarity check, table and threshold. If the call cannot
# be found, or attaches to a word unlike the lemma,
# no score is available and the clause is excluded.
NEAR_CALL = 3       # words to inspect backwards from the call
RESEMBLES = 70             # minimum similarity (0–100) between that word and the lemma


def _words_before(text: str, end: int, normalize) -> list:
    """Final words of `texto[:fin]`, reduced to letters."""
    chunk = re.sub(r'-\s*\r?\n\s*', '', text[max(0, end - 160):end])
    return [w for w in letters(normalize(chunk).split()) if w][-NEAR_CALL:]


def call_words(edicion: str, cita: str, reading: str) -> list:
    """Witness words near the footnote call containing `lectura`, on the page
    identified by `cita` (`16:420` PTS, `mn-1:134` BJT), reduced to letters.
    Empty if the footnote or call cannot be found."""
    search = ''.join(letters(reading.split()))
    if not search or ':' not in (cita or ''):
        return []
    where, _, pag = cita.rpartition(':')
    out = []
    try:
        if edicion == 'pts':
            from foureditions.sources import pts as pts
            p = pts.page(int(where), int(pag), raw=True)
            if not p:
                return []
            for m in re.finditer(r'(?m)^\s*(\d+)\s+(.*(?:\n(?!\s*\d+\s).*)*)',
                                 p.apparatus or ''):
                if search in ''.join(letters(pn.normalize(m.group(2), 'pts').split())):
                    for c in re.finditer(r'(?<=[^\W\d_])' + m.group(1) + r'(?!\d)',
                                         p.text):
                        out += _words_before(p.text, c.start(),
                                         lambda t: pn.normalize(t, 'pts'))
        elif edicion == 'bjt':
            from foureditions.sources import bjt as bjt
            p = bjt.page(where, int(pag))
            if not p:
                return []
            for note in p.apparatus:
                if any(search == ''.join(letters((l or '').split()))
                       for l, _ in note.readings):
                    for c in re.finditer(r'\{' + re.escape(str(note.numero).split('-')[0])
                                         + r'\}', p.crudo):
                        out += _words_before(p.crudo, c.start(),
                                         lambda t: pn.normalize(bjt.clean(t), 'bjt'))
    except Exception:
        return []
    return out


def vri_call_words(span: list, cita: str, reading: str) -> list:
    """Likewise for the VRI base: paragraph words through the call of the
    note containing `lectura`. The VRI places calls according to sentence
    structure, up to seven words after the annotated word, so inspect
    that distance backwards."""
    search = ''.join(letters(reading.split()))
    out = []
    for pair in span or ():
        if f'{pair.file}:{pair.number}' != cita:
            continue
        ws = pair.text.split()
        for note in pair.apparatus:
            for l, _ in note.readings:
                try:
                    limpia = pn.lectura(l, 'vri') if l else ''
                except Exception:
                    continue
                if search and search == ''.join(letters(limpia.split())):
                    out += [w for w in letters(
                        co._for_collation(' '.join(ws[max(0, note.palabra - 8):
                                                     note.palabra + 1])).split()) if w]
    return out


def _collation_cache(uid: str):
    """Cache location for unit `uid` during this execution, or `None` if no
    directory exists (`main` creates it only for `--todos` with the unproved
    claim filter; otherwise collation proceeds normally)."""
    folder = os.environ.get('COLACIONADA_CACHE')
    if not folder or not os.path.isdir(folder):
        return None
    return os.path.join(folder, re.sub(r'\W', '_', uid) + '.pkl')


def _note_order(x: dict) -> tuple:
    """Record notes by position; an unnumbered inner note precedes an outer
    note ending on the same word."""
    return (x['posicion'], x['id'] if x['id'] is not None else -1)


#: Cached outcome for a unit rejected by `collate.blocks`.
_NOT_COLLATED = '__no_se_coteja__'

#: **The collation kept by unit** (`docs/planes/PLAN-cache-por-unidad.md`, phase 2): with `1`,
#: the cache folder is named by a global key without the editions' readers and data
#: (`collation_fingerprint`), and each acta is reused only while `unit_key` —what the unit's
#: collation receives— is the one stored beside it (`<unit>.pkl.clave`). On by default since the
#: identity proof of phase 3; `0` goes back to one folder per whole fingerprint.
PER_UNIT = os.environ.get('COLACIONADA_CACHE_POR_UNIDAD', '1') != '0'


#: set by `main` when the by-unit inputs are those the folder's actas were checked against
#: (`by_unit_inputs`): every acta with its key is then valid and no key is computed
TRUSTED_KEYS = 'COLACIONADA_CLAVES_VALIDAS'
#: in the cache folder: `by_unit_inputs` of the last complete execution that ended well
BY_UNIT_MARK = 'entradas-por-unidad'


def _unit_key_of_run(uid: str) -> str:
    """`unit_key(uid)`, computed once per execution: the filter rounds read it from the rounds
    folder (inputs do not change between rounds)."""
    folder = os.environ.get(ROUNDS_FOLDER)
    if not folder or not os.path.isdir(folder):
        return unit_key(uid)
    path = os.path.join(folder, re.sub(r'\W', '_', uid) + '.clave')
    try:
        with open(path, encoding='utf-8') as fh:
            return fh.read().strip()
    except OSError:
        pass
    k = unit_key(uid)
    with open(path + f'.{os.getpid()}', 'w', encoding='utf-8') as fh:
        fh.write(k)
    os.replace(path + f'.{os.getpid()}', path)
    return k


def _stored_unit_key(cache: str):
    try:
        with open(cache + '.clave', encoding='utf-8') as fh:
            return fh.read().strip()
    except OSError:
        return None


def _write_cached(cache: str, data, ukey) -> None:
    """The acta and, after it, its unit key: a half-written pair never matches."""
    if ukey is not None:
        try:
            os.unlink(cache + '.clave')
        except OSError:
            pass
    with open(cache + f'.{os.getpid()}', 'wb') as fh:
        pickle.dump(data, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(cache + f'.{os.getpid()}', cache)
    if ukey is not None:
        with open(cache + f'.clave.{os.getpid()}', 'w', encoding='utf-8') as fh:
            fh.write(ukey + '\n')
        os.replace(cache + f'.clave.{os.getpid()}', cache + '.clave')


def aparato(uid: str, review: bool = None) -> dict:
    """The record and entry texts for a unit, composed normally by `tex.py`
    (without LaTeX: `--solo-tex` in a temporary directory).

    **Then the reviewer** (Jorge, 2026-10-10: "add post-processing to correct
    or remove false claims"). `revision.review` checks each clause against
    sources; CONTRADICTED clauses are excluded from XML and recorded with
    reasons under `revision` → `apartadas`, the manual-review report source.
    Correct nothing: the reviewer supplies a location and its witness text,
    not a twice-verified reading; substituting it would merely replace one
    aligner with another. Confirmed and inconclusive claims remain; counts
    go to `revision` → `counts`.

    In two halves: `_weighed` reviews and scores the claims, that no filter round changes, and
    `_composed` sets aside what is not demonstrated and composes what stays."""
    if review is None:
        return _composed(uid, REVIEW, _weighed_of_round(uid)[0])
    return _composed(uid, review, _weighed(uid, review))


def _weighed(uid: str, review: bool) -> dict:
    """The unit's claims reviewed and scored, before anything of the filter rounds
    (`_undemonstrated`) is read: what `_composed` starts from."""
    from foureditions.rendering import tex as tex
    import dataclasses
    variants, calls = {}, []
    original = tex._note

    def spy(v, clave=None, n=None, first=False):
        calls.append((v, clave, n, first))
        return original(v, clave, n, first)

    # **Collate each unit once per `--todos` execution** (Jorge,
    # 2026-10-15: "I cannot wait half an hour for each change"). Filter rounds
    # formerly repeated complete collation of 2,768 units with identical
    # results: only claims removed AFTERWARD change between rounds,
    # not collation. Cache in a directory created for this execution and
    # removed on completion: no execution reads another's collation,
    # preventing stale results.
    cache = _collation_cache(uid)
    ukey = None
    trusted = os.environ.get(TRUSTED_KEYS) == '1'
    if cache and PER_UNIT and not (trusted and os.path.exists(cache + '.clave')):
        try:
            ukey = _unit_key_of_run(uid)
        except Exception:
            cache = None        # what cannot be keyed is collated and not kept
    if cache and os.path.exists(cache) and (
            ukey is None or _stored_unit_key(cache) == ukey):
        with open(cache, 'rb') as fh:
            calls, record = pickle.load(fh)
        if calls == _NOT_COLLATED:
            # **Do not retry uncollatable units either** (Jorge,
            # 2026-11-01: "the collation algorithm must NOT recollate already collated
            # material requiring no new collation between rounds"): rejection by
            # `collate.blocks` depends only on fingerprinted inputs;
            # repeating it each round cost minutes per unit.
            from foureditions.alignment import collate as collate
            raise collate.TooBigBlock(record)
    else:
        tex._note = spy
        nest, tex.NEST = tex.NEST, NEST
        harmonize, tex.HARMONIZE = tex.HARMONIZE, HARMONIZE
        collapse, tex.COLLAPSE_ALWAYS = tex.COLLAPSE_ALWAYS, THROUGHOUT
        prune_g, tex.PRUNE_SPELLING = tex.PRUNE_SPELLING, not DOUBLE_VYA_SPELLING
        cruza, tex.CROSS_BLOCK = tex.CROSS_BLOCK, CROSS_BLOCK
        # extract each edition's apparatus only when it will be written:
        # otherwise it merely wastes time (Jorge, 2026-10-28)
        vl_ed, tex.VL_EDITIONS = tex.VL_EDITIONS, \
            (('vri',) if VRI_VL else ()) + (('pts', 'bjt') if SUBVARIANTS else ())
        try:
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, 'u')
                devnull = open(os.devnull, 'w')
                old, sys.stdout = sys.stdout, devnull
                try:
                    tex.main([uid, '--tex-only', '-o', path])
                except Exception as e:
                    from foureditions.alignment import collate as collate
                    # cache only this deterministic rejection: memory or
                    # machine errors are retried
                    if cache and isinstance(e, collate.TooBigBlock):
                        _write_cached(cache, (_NOT_COLLATED, str(e)), ukey)
                    raise
                finally:
                    sys.stdout = old
                    devnull.close()
                record = json.load(open(path + '.acta.json'))
        finally:
            tex._note = original
            tex.NEST = nest
            tex.HARMONIZE = harmonize
            tex.COLLAPSE_ALWAYS = collapse
            tex.PRUNE_SPELLING = prune_g
            tex.CROSS_BLOCK = cruza
            tex.VL_EDITIONS = vl_ed
        if cache:       # all or nothing: write separately, then replace
            _write_cached(cache, (calls, record), ukey)

    # **Identify each note by ORDER, not key.** Record keys (`passage.N`)
    # are absent for notes outside numbered passages; multiple keyless
    # notes shared this dictionary entry and all received the last note's
    # text (2026-10-10; SN 17.5 has three). `tex` composes and records notes
    # in the same order, checked here.
    if len(calls) != len(record['notas']) or any(
            v.base.strip() != note['lema']
            for (v, _, _, _), note in zip(calls, record['notas'])):
        raise RuntimeError(f'{uid}: las notas compuestas y las del acta no '
                           'van en el mismo orden')
    others = others_in_unit(record.get('cotejados'))
    for k, ((v, key, n, first), note) in enumerate(zip(calls, record['notas'])):
        note['_k'] = k
        note['_otras'] = others
        variants[k] = (v, key, n, first)
    sin_clave = sum(1 for note in record['notas'] if note.get('clave') is None)

    # excluded claims: (note, witness) → reason
    excluded, counts, disputed, rows, witness_claim = {}, {}, {}, None, {}
    sources = None          # what the reviewer read (`_recording_reviewer_reads`)
    again = False           # do the rows, once saved, say all this again?
    printed, marks = {}, {}     # each witness's words (`PRINTED_TEXT`), and where it abbreviates (`PRINTED_OPEN`)
    if review:
        from foureditions.apparatus import revision as revision
        por_clave = {n['_k']: n for n in record['notas']}
        U = co._units()
        sheets = {}
        txt = co.texts(U, co.locate(U, uid), sheets=sheets)
        if PRINTED_TEXT:
            own = own_path.covers(uid, 'Ee')
            texts_of = {s: _EDITION[s] for s in PRINTED_TEXT_OF if s != 'Ee' or not own}
            printed = printed_text.words_printed(txt, sheets, texts_of)
            if PRINTED_OPEN and not uid.startswith(PRINTED_OPEN_NOT_IN):
                marks = printed_text.marks_printed(txt, sheets, texts_of, printed, record['lema_base'])
            if own and uid.startswith(PRINTED_TEXT_APART):
                printed['Ee'] = printed_text.paragraphs(uid, record['lema_base']) if uid.startswith('Yam ') \
                    else printed_text.sections(uid)
        words = {}

        def del_testigo(ed):
            if ed not in words:
                con = [w if w == co._SENTINEL else co.canonical_sandhi(w)
                       for w in co.text_with_marks(txt[_EDITION[ed]], txt['vri'])]
                words[ed] = ([w for w in con if w != co._SENTINEL], con)
            return words[ed]
        # **Cached or newly computed verdicts.** Corpus review takes ninety
        # minutes and verdicts depend only on the record: cache per unit
        # (`VERDICTS`), reusing while unit notes match the judged sequence
        # exactly, one by one. If any differs,
        # review the unit again.
        def parte_de(k, keys):
            v, key, n_, first = variants[k]
            return original(dataclasses.replace(
                v, readings={s: v.readings[s] for s in keys}), key, n_, first)
        esperadas = []
        for note in sorted(record['notas'], key=_note_order):
            v = variants[note['_k']][0]
            # (exclude VRI notes, absent when the reviewed notes were composed;
            # including them would prevent every match)
            vivas = [s for s in v.readings if not _is_vri_vl(s)]
            pe = [s for s in vivas if not v.readings[s] and v.silent(s) == 'abbr.']
            for mark, keys in ((True, pe), (False, [s for s in vivas
                                                       if s not in pe])):
                if keys:
                    esperadas.append((note['_k'], keys, mark, (
                        '' if mark else visible_lemma(note['lema']))
                        + plain(parte_de(note['_k'], keys))))
        guardadas = _saved_verdicts().get(uid)
        sources = None
        # the saved verdicts count only while the editions read to reach them say the same; a
        # list without its reads (the file's format before 2026-11-23) counts as not reviewed
        if isinstance(guardadas, dict):
            sources = guardadas.get('fuentes')
            guardadas = guardadas.get('filas')
            try:
                if not sources or _reads_fingerprint(sources['lecturas']) != sources['huella']:
                    guardadas, sources = None, None
            except Exception:
                guardadas, sources = None, None
        else:
            guardadas = None
        verdicts = []         # (key, witness, verdict, detail)
        # Match notes by text in sequence. Require almost all (`MATCH`), not
        # every note: occasional composition differs between passes (DN 16,
        # note 130: `bhagavāti pi` in one pass, `bhagavati pi` in the next,
        # unexplained). One note must not trigger a thousand-note review.
        # Leave unmatched notes without verdicts
        # and count them.
        matched = []
        if guardadas is not None:
            matched = [(a + k, b + k) for a, b, n_ in sequences.blocks(
                [(t, m) for _, _, m, t in esperadas],
                [(f['texto'], f['pe']) for f in guardadas]) for k in range(n_)]
        if uid in WITHOUT_REVIEWER or own_path.whole(uid) or uid in os.environ.get('COLACIONADA_NO_REVISAR', '').split('|'):
            counts['sin revisar|unidad excluida'] = len(esperadas)
        elif guardadas is not None and len(matched) >= MATCH * len(esperadas):
            verdicts = _verdicts_of_rows(esperadas, guardadas, matched)
            if len(matched) < len(esperadas):
                counts['sin revisar|nota que cambió desde la revisión'] = \
                    len(esperadas) - len(matched)
        else:
            # reviewer returns notes in record order
            reviewed, reads = _recording_reviewer_reads(lambda: revision.review(record))
            try:
                sources = {'lecturas': reads, 'huella': _reads_fingerprint(reads)} if reads is not None else None
            except Exception:       # what cannot be fingerprinted is reviewed again next time
                sources = None
            for k, n in enumerate(reviewed['notas']):
                for x in n['veredictos']:
                    verdicts.append((k, x['testigo'], x['veredicto'],
                                       x.get('detalle', '')))
        complete = not any(k.startswith('sin revisar|') for k in counts)
        rows = None if not complete else [{'texto': t, 'pe': m, 'veredictos': [
            {'testigo': sigla(s), 'veredicto': verdict_by_key, 'detalle': det}
            for c, s, verdict_by_key, det in verdicts if c == key and s in keys]}
            for key, keys, m, t in esperadas]
        # the next round reads these rows instead of what was read here: it finds the same if
        # they give the same verdicts and the same rows
        if rows is not None and sources:
            read = _verdicts_of_rows(esperadas, rows, [(i, i) for i in range(len(rows))])
            known = [x for x in verdicts if x[0] in por_clave and x[1] in por_clave[x[0]]['testigos']]
            again = read == known and rows == [{'texto': t, 'pe': m, 'veredictos': [
                {'testigo': sigla(s), 'veredicto': y, 'detalle': det}
                for c, s, y, det in read if c == key and s in keys]}
                for key, keys, m, t in esperadas]
        # (Thai apparatus unused by Jorge's editorial decision,
        # 2026-10-10: "partly copied from Be… we will not use Se v.l.".)
        for key_n, s, verdict, detail in verdicts:
            note = por_clave.get(key_n)
            if note is None or s not in note['testigos'] or _of_the_vri(s):
                continue
            witness_claim[(key_n, s)] = (verdict, detail)
            k = f"{_kind(note, s)}|{verdict}"
            counts[k] = counts.get(k, 0) + 1

        # **Quality control: one reliability score per claim and one threshold**
        # (Jorge, 2026-10-10). Score is the proportion of philologically VALID
        # entries among fabricated cases sharing its signals —class, entry form,
        # literal check—, measured against known truth (`medir_fiabilidad.py`,
        # frozen in `fiabilidad.json`). Include only claims reaching
        # `THRESHOLD` in XML.
        #
        # Reviewer verdicts do NOT affect scores: measurements show weak separation
        # (confirmed 92.3 % valid, inconclusive 88.3 %); removing them leaves the
        # curve unchanged. Retain them for classes beyond fabricated ground truth
        # —apparatus reports, `in full`, additions—, using the previous rule:
        # exclude contradicted claims lacking literal textual support.
        table = _reliability_table()
        _span = []

        def vri_span():
            if not _span:
                _span.append(co._vri_span(U, co.locate(U, uid)) or [])
            return _span[0]
        base_letters = letters(record['lema_base'])
        base_accumulated = [0]
        for w in base_letters:
            base_accumulated.append(base_accumulated[-1] + len(w))
        _en_letras = {}

        def en_letras(ed):
            """Witness in contiguous letters, with its base anchors."""
            if ed not in _en_letras:
                tl = witness_letters(txt[_EDITION[ed]])
                _en_letras[ed] = (''.join(tl), moorings(base_letters, tl))
            return _en_letras[ed]
        from foureditions.alignment.bounds import _whole_title
        # what each edition has for the unit's title, where that is a note of its own (`collate.TITLE_NOTE_APART`)
        titles = {s: '' if t.get('silencio') else t.get('lectura') or ''
                  for n in record['notas'] if n['posicion'] == 1 and _whole_title(n['lema'])
                  for s, t in n['testigos'].items() if '-vl' not in s and t.get('silencio') != 'abbr.'} \
            if co.TITLE_NOTE_APART else {}

        def after_its_title(note, s, ed):
            """The score of the claim on what follows the title, measured with the title before it, as when the two were one
            note: a word alone at the head of the unit («sāvatthi», SN 22.10, Eᵉ) has too few letters to be told by."""
            words = f"{titles[s]} {note['testigos'][s].get('lectura') or ''}".split()
            chain, am = en_letras(ed)
            zone, together = zone_of(0, note['posicion'], am), ''.join(letters(words))
            form = refine_form(_form(' '.join(record['lema_base'][:note['posicion']]), ' '.join(words)), 0,
                               note['posicion'], base_letters, together, chain, zone)
            heat_ = reading_heat(0, note['posicion'], base_letters, together, chain, zone)
            return puntaje('lectura', form, heat_, table), heat_
        for note in record['notas']:
            key = note['_k']
            for s in list(note['testigos']):
                if _of_the_vri(s):
                    continue
                kind = _kind(note, s)
                form = _form(note['lema'], note['testigos'][s].get('lectura', ''))
                ed = sigla(s)
                if own_path.covers(uid, ed):
                    # its own collation says how many routes reach the claim at its place
                    q, reason = own_path.score(variants[key][0].proof, s, kind, uid)
                    if q is not None:
                        note.setdefault('puntajes', {})[s] = q
                    enters = q is not None and q >= THRESHOLD
                    k = f"calidad|{kind}|{'entra' if enters else 'fuera'}"
                    counts[k] = counts.get(k, 0) + 1
                    if not enters:
                        excluded[(key, s)] = (reason, '', q, form)
                    continue
                como = ''
                if form == CHUNK and ed in _EDITION and _EDITION[ed] in txt:
                    a_ = note['posicion'] - len(note['lema'].split())
                    anchor_chain, am = en_letras(ed)
                    form = refine_form(
                        form, a_, note['posicion'], base_letters,
                        ''.join(letters((note['testigos'][s].get('lectura') or '').split())),
                        anchor_chain, zone_of(a_, note['posicion'], am))
                if ed in _EDITION and _EDITION[ed] in txt:
                    if kind == 'omisión':
                        # an omission has no complete word to seek: compare
                        # similarity of "skips it" versus "contains it"
                        a_ = note['posicion'] - len(note['lema'].split())
                        anchor_chain, am = en_letras(ed)
                        como = omission_heat(heat(
                            a_, note['posicion'], base_letters, base_accumulated, anchor_chain,
                            zone_of(a_, note['posicion'], am)))
                    elif kind == 'inserts …pe…' or '-vl' in s:
                        # the witness's mark is visible only in its marked
                        # text, word by word
                        como = second(note, s, record['lema_base'],
                                       *del_testigo(ed))
                    else:
                        # any reading form: compare letter-level similarity of
                        # "contains the reading" against "contains the base".
                        # Measured validity: 98 % when the witness has the reading;
                        # 41 % when it has the base. Whole-word checks gave
                        # 94.5 % and 82 %.
                        a_ = note['posicion'] - len(note['lema'].split())
                        anchor_chain, am = en_letras(ed)
                        como = reading_heat(
                            a_, note['posicion'], base_letters,
                            ''.join(letters((note['testigos'][s].get('lectura') or '').split())),
                            anchor_chain, zone_of(a_, note['posicion'], am))
                verdict, detail = witness_claim.get((key, s), ('', ''))
                # **Double notes** —variation plus addition in one reading
                # (`upagacchi` → `upagañchi saddhiṃ`)— are CHECKED in halves
                # and WRITTEN whole (Jorge, 2026-10-10: two separate notes
                # were worse for the web; "the earlier form was better and
                # clearer"). Score each half as its own class, reading or
                # addition; the note receives its weaker half's score.
                double = None
                if kind == 'lectura' and ed in _EDITION and _EDITION[ed] in txt:
                    L_, R_ = note['lema'].split(), \
                        (note['testigos'][s].get('lectura') or '').split()
                    parts = double_part(L_, R_) if len(R_) > len(L_) else None
                    a_ = note['posicion'] - len(L_)
                    if parts and not any(i < 0 and a_ == 0 for i, _ in parts[1]):
                        anchor_chain, am = en_letras(ed)
                        zone = zone_of(a_, note['posicion'], am)
                        entera = ''.join(letters(R_))
                        halves = []
                        # Test each half with the OTHER present: complete reading
                        # versus the same reading without that half,
                        # measuring one claim at a time.
                        if parts[0] != L_:
                            # does the word vary? complete reading versus complete
                            # reading with base words replacing witness words
                            sin_variar, j_ = list(R_), 0
                            for k_, w in enumerate(R_):
                                if j_ < len(parts[0]) and w == parts[0][j_]:
                                    sin_variar[k_] = L_[j_]
                                    j_ += 1
                            li = reading_heat(
                                a_, note['posicion'], base_letters, entera, anchor_chain,
                                zone, otra=''.join(letters(sin_variar)))
                            halves.append((puntaje(
                                'lectura', _form(note['lema'], ' '.join(parts[0])),
                                li, table), li))
                        # is anything added? complete reading versus reading without the addition
                        li = reading_heat(
                            a_, note['posicion'], base_letters, entera, anchor_chain, zone,
                            otra=''.join(letters(parts[0])))
                        anchor = L_[-1]
                        lect = f"{anchor} {' '.join(w for _, ws in parts[1] for w in ws)}"
                        halves.append((puntaje(
                            'adición (inserts X)', _form(anchor, lect), li,
                            table), li))
                        double = min(halves)
                        form = 'nota doble (una palabra varía y otra se añade)'
                        counts['notas dobles comprobadas por mitades'] = \
                            counts.get('notas dobles comprobadas por mitades', 0) + 1
                if s in titles and note['posicion'] - len(note['lema'].split()) == 1 and kind in ('lectura', 'omisión') \
                        and ed in _EDITION and _EDITION[ed] in txt:
                    with_it = after_its_title(note, s, ed)
                    if with_it[0] >= THRESHOLD > (double[0] if double else puntaje(kind, form, como, table)):
                        double = with_it
                        counts['puntuadas con el título delante'] = counts.get('puntuadas con el título delante', 0) + 1
                if double is not None:
                    q, como = double
                    note.setdefault('puntajes', {})[s] = round(q, 3)
                    enters = q >= THRESHOLD or recovered(kind, form, como)
                    if enters and q < THRESHOLD:
                        counts[RECOVER] = counts.get(RECOVER, 0) + 1
                    k = f"calidad|{kind}|{'entra' if enters else 'fuera'}"
                    counts[k] = counts.get(k, 0) + 1
                    if not enters:
                        excluded[(key, s)] = (
                            f'puntaje {q:.2f}, bajo el umbral {THRESHOLD} (la peor '
                            'de sus dos mitades)', como, q, form)
                    elif verdict == 'desmentida':
                        disputed[(key, s)] = (detail, como, q, form)
                elif kind in table['clases']:
                    q = puntaje(kind, form, como, table)
                    note.setdefault('puntajes', {})[s] = round(q, 3)
                    enters = q >= THRESHOLD or recovered(kind, form, como)
                    if enters and q < THRESHOLD:
                        counts[RECOVER] = counts.get(RECOVER, 0) + 1
                    k = f"calidad|{kind}|{'entra' if enters else 'fuera'}"
                    counts[k] = counts.get(k, 0) + 1
                    if not enters:
                        excluded[(key, s)] = (
                            f'puntaje {q:.2f}, bajo el umbral {THRESHOLD}', como,
                            q, form)
                    elif verdict == 'desmentida':
                        disputed[(key, s)] = (detail, como, q, form)
                else:
                    # Apparatus reports. **Nothing enters without a score.**
                    # Exclude readings not found by the reviewer in the cited
                    # apparatus. If found, establish that the footnote concerns
                    # THIS word: locate the call word and score it
                    # like any other reading.
                    q, reason = None, ''
                    if ''.join(letters((note['testigos'][s].get('lectura') or '').split())) == \
                            ''.join(letters(note['lema'].split())):
                        # apparatus agrees with the base (`evampi` on
                        # `Evampi`): no variant to record
                        reason = 'sin puntaje: la lectura es la misma que el lema'
                    elif verdict == 'desmentida':
                        reason = 'lo desmiente el revisor: ' + detail
                    elif ed.split('-')[0] != 'Be' and (
                            ed.split('-')[0] not in _EDITION
                            or _EDITION[ed.split('-')[0]] not in txt):
                        reason = 'sin puntaje: no hay texto de esa edición'
                    else:
                        e0 = ed.split('-')[0]
                        L_ = note['lema'].split()
                        a_ = note['posicion'] - len(L_)
                        citation_ = (note.get('citas') or {}).get(s)
                        if e0 == 'Be':
                            near = vri_call_words(
                                vri_span(), citation_, (note['testigos'][s].get('lectura') or ''))
                        else:
                            near = call_words(
                                _EDITION[e0], citation_, (note['testigos'][s].get('lectura') or ''))
                        from rapidfuzz import fuzz
                        ll = letters(L_)
                        # calls may attach to one compound member
                        # (`uppatha-gamanaṃ`): a word comprising part of
                        # the lemma also qualifies
                        def parecido(w, x):
                            return max(fuzz.ratio(w, x), fuzz.partial_ratio(w, x)
                                       if min(len(w), len(x)) >= 4 else 0)
                        best = max(((parecido(w, x), i, w)
                                     for w in near for i, x in enumerate(ll)),
                                    default=(0, 0, ''))
                        if not near:
                            reason = ('sin puntaje: no se halla la llamada de la '
                                      'nota al pie en la página citada')
                            como = 'sin contexto'
                        elif best[0] < RESEMBLES:
                            reason = ('sin puntaje: la llamada de la nota al pie '
                                      'cae en otra palabra')
                            como = 'ni una ni otra'
                        else:
                            if e0 == 'Be':
                                # VRI is the base: the call word IS
                                # the base word; no other text to consult
                                como = 'empate caliente'
                            else:
                                anchor_chain, am = en_letras(e0)
                                con_ella = list(ll)
                                if fuzz.ratio(best[2], ll[best[1]]) >= RESEMBLES:
                                    con_ella[best[1]] = best[2]
                                como = reading_heat(
                                    a_, note['posicion'], base_letters,
                                    ''.join(con_ella), anchor_chain,
                                    zone_of(a_, note['posicion'], am))
                            q = puntaje('lectura', 'una palabra por otra', como,
                                        table)
                            note.setdefault('puntajes', {})[s] = round(q, 3)
                            if q < THRESHOLD:
                                reason = f'puntaje {q:.2f}, bajo el umbral {THRESHOLD}'
                    enters = q is not None and q >= THRESHOLD
                    k = f"calidad|{kind}|{'entra' if enters else 'fuera'}"
                    counts[k] = counts.get(k, 0) + 1
                    if not enters:
                        excluded[(key, s)] = (reason, como, q, form)

    if TWIN_READINGS:
        _attest(record['notas'], excluded, counts)              # round 2
    if NIDANA_FORMS:
        for note in record['notas']:
            for s in list(note.get('testigos') or ()):
                got = excluded.get((note['_k'], s))
                if got and str(got[0]).startswith('puntaje ') and _nidana_form(note, s):
                    del excluded[(note['_k'], s)]
                    counts[NIDANA] = counts.get(NIDANA, 0) + 1
    if PRINTED_PAGE:
        for note in record['notas']:
            for s in list(note.get('testigos') or ()):
                got = excluded.get((note['_k'], s))
                if got and str(got[0]).startswith('puntaje ') and _by_page(uid, note, s):
                    del excluded[(note['_k'], s)]
                    counts[PRINTED] = counts.get(PRINTED, 0) + 1
    if any(u == uid for u, _, _ in confirmed_one_by_one()):
        for note in record['notas']:
            for s in list(note.get('testigos') or ()):
                if (note['_k'], s) in excluded and _one_by_one(uid, note, s):
                    del excluded[(note['_k'], s)]
                    counts[CHECKED_BY_HAND] = counts.get(CHECKED_BY_HAND, 0) + 1
    if SECOND_CHANCE:
        def heat_of(note, ed, reading):
            L_ = note['lema'].split()
            a_ = note['posicion'] - len(L_)
            anchor_chain, am = en_letras(ed)
            return reading_heat(a_, note['posicion'], base_letters,
                                ''.join(letters(reading.split())), anchor_chain,
                                zone_of(a_, note['posicion'], am))
        _second_chance(record, excluded, counts, table, txt, heat_of)
    if TWIN_READINGS:
        _attest(record['notas'], excluded, counts)              # round 3
    if MS_CHECKED and MS_HEADINGS_OUT:
        _set_aside_ms_headings(record['notas'], excluded, counts)
    if FALSE_ABSENCES_OUT and review and not own_path.whole(uid):
        _set_aside_false_absences(record, txt, excluded, disputed, counts)
    return {'record': record, 'variants': variants, 'excluded': excluded, 'counts': counts,
            'disputed': disputed, 'rows': rows, 'sources': sources, 'witness_claim': witness_claim,
            'sin_clave': sin_clave, 'again': again, 'printed': printed,
            'marks': marks}


def _verdicts_of_rows(expected: list, saved: list, matched: list) -> list:
    """`[(note key, witness, verdict, detail)]` the saved rows give for the expected notes."""
    out = []
    for a, b in matched:
        key, keys = expected[a][0], expected[a][1]
        for x in saved[b]['veredictos']:
            s = next((s for s in keys if sigla(s) == x['testigo']), None)
            if s is not None:
                out.append((key, s, x['veredicto'], x.get('detalle', '')))
    return out


def _composed(uid: str, review: bool, state: dict) -> dict:
    """The unit's record and entries from its weighed claims (`_weighed`), without what the
    verification of an earlier round did not demonstrate."""
    from foureditions.rendering import tex as tex
    import dataclasses
    original = tex._note
    record, variants, excluded, counts = (state[x] for x in ('record', 'variants', 'excluded', 'counts'))
    disputed, rows, sources, witness_claim = (state[x] for x in ('disputed', 'rows', 'sources', 'witness_claim'))
    sin_clave = state['sin_clave']
    por_clave = {n['_k']: n for n in record['notas']}

    # **Truth verification** (second `--todos` pass): set aside claims not rated
    # VERDAD by `verifica.py` in first-pass XML, retaining their reasons.
    # Do not delete them: include them in manual-review reports like score exclusions.
    no = _undemonstrated().get(uid) or {}
    sin_siempre = set()     # (key, witness): remove its `throughout` (`THROUGHOUT_SITE_ONLY`)
    if no:
        for note in record['notas']:
            key = note['_k']
            v = variants[key][0]
            for s in list(note['testigos']):
                if (key, s) in excluded or s not in v.readings:
                    continue
                sg = sigla(s)
                pe = not v.readings[s] and v.silent(s) == 'abbr.'
                reason = no.get(f"{key}|{int(pe)}|{sg.split('-')[0]}|{int('-vl' in sg)}")
                # **A `throughout` unproved at every occurrence remains at its
                # own location** (Jorge, 2026-10-16, option "b"): without
                # `throughout`, the note asserts only its demonstrated location;
                # other occurrences remain unannotated. Previously the whole note was excluded.
                if reason and NIDANA_FORMS and _nidana_form(note, s):
                    counts[NIDANA] = counts.get(NIDANA, 0) + 1
                    continue
                if stays_in_place(reason, s, v.always):
                    sin_siempre.add((key, s))
                    counts['verdad|throughout no demostrado: queda solo en su sitio'] = \
                        counts.get('verdad|throughout no demostrado: queda solo en su sitio', 0) + 1
                    continue
                if reason:
                    excluded[(key, s)] = (reason, '', (note.get('puntajes') or {}).get(s), '')
                    disputed.pop((key, s), None)
                    k = f"verdad|{_kind(note, s)}|fuera"
                    counts[k] = counts.get(k, 0) + 1

    # What the score and the routes set aside, and gives what the witness prints (`PRINTED_TEXT`)
    let_in, printed = {}, None
    if PRINTED_TEXT and state['printed']:
        let_in, printed = _let_in_by_the_text(uid, record, excluded, counts, state['printed'],
                                               state['marks'])
        for key, s in let_in:
            if s in (variants[key][0].always or ()):
                sin_siempre.add((key, s))

    # **Crossed pairs** (Jorge, 2026-10-11): exclude both notes.
    if CROSSED_PAIRS:
        empieza, ends = {}, {}
        for note in record['notas']:
            k = len(note['lema'].split())
            ends.setdefault(note['posicion'], []).append(note)
            empieza.setdefault(note['posicion'] - k, []).append(note)
        for a in record['notas']:
            va = variants[a['_k']][0]
            ka = len(a['lema'].split())
            for b in empieza.get(a['posicion'], []) + \
                    ends.get(a['posicion'] - ka, []):
                if b is a:
                    continue
                vb = variants[b['_k']][0]
                for t in va.readings:
                    if _of_the_vri(t) or '-vl' in sigla(t) or not va.readings[t] \
                            or t not in vb.readings or vb.readings[t] \
                            or vb.silent(t) != 'om.' \
                            or (a['_k'], t) in excluded or (b['_k'], t) in excluded:
                        continue
                    if crossed(va.readings[t], a['lema'], b['lema']):
                        for n_, otra in ((a, b), (b, a)):
                            excluded[(n_['_k'], t)] = (
                                'pareja cruzada con la nota de al lado '
                                f"(«{otra['lema']}»): la lectura se parece a la "
                                'palabra que la otra da por omitida', '',
                                (n_.get('puntajes') or {}).get(t), '')
                            disputed.pop((n_['_k'], t), None)
                        counts['parejas cruzadas|afirmaciones apartadas'] = \
                            counts.get('parejas cruzadas|afirmaciones apartadas',
                                        0) + 2

    # **Form-based exclusion** (Jorge, 2026-10-15): exclude one-word readings
    # differing from VRI only in form (`DISCARD_BY_FORM`).
    grafia = {}         # key → {witness: change type}: excluded spelling
    if DISCARD_BY_FORM:
        pairs = _discard_pairs()
        for note in record['notas']:
            key = note['_k']
            v = variants[key][0]
            lemma = note['lema'].lower()
            if len(lemma.split()) != 1:
                continue
            for t, lec in v.readings.items():
                if _of_the_vri(t) or '-vl' in sigla(t) or not lec or (key, t) in excluded:
                    continue
                lec = a_word(lec, sigla(t).startswith('Ee'))
                if not lec:
                    continue
                reason = pairs.get(f'{lemma}>{lec.lower()}')
                # **Like Jackson** (2026-10-16): record spelling variants when
                # all three other collated editions agree against the base
                # ("when Be Ce Se agree against Ee", preface, p. xi). Exclude
                # errata and niggahīta, which are not spelling variants.
                if reason and SPELLING_IF_ALL and reason in SPELLING_REASONS \
                        and _all_against_the_base(v, lec, note.get('_otras')):
                    counts['descarte por forma|se queda: las otras tres la traen igual'] = \
                        counts.get('descarte por forma|se queda: las otras tres la traen igual', 0) + 1
                    continue
                if reason and FIRST_SPELLING and reason in SPELLING_REASONS:
                    grafia.setdefault(key, {})[t] = spelling_kind(lemma, lec)
                if reason:
                    excluded[(key, t)] = ('diferencia de forma, no de sentido: ' + reason, '',
                                         (note.get('puntajes') or {}).get(t), '')
                    disputed.pop((key, t), None)
                    counts['descarte por forma|afirmaciones apartadas'] = \
                        counts.get('descarte por forma|afirmaciones apartadas', 0) + 1

    # **Doubled consonants and `vya`/`bya` as spelling variants** (Jorge, 2026-10-16,
    # option "c"): XML composition no longer prunes them (`tex.PRUNE_SPELLING`);
    # exclude them here under the form rule, admitting them likewise: first
    # of each type per witness and book (`FIRST_SPELLING`), or when all three
    # other witnesses agree (`SPELLING_IF_ALL`).
    if DOUBLE_VYA_SPELLING:
        from foureditions.rendering import tex as _tex
        for note in record['notas']:
            key = note['_k']
            v = variants[key][0]
            for t_, lec in v.readings.items():
                if _of_the_vri(t_) or '-vl' in sigla(t_) or not lec or (key, t_) in excluded:
                    continue
                which = 'vya/bya' if _tex._vyabya_only(v.base, lec) else \
                    'consonante doblada' if _tex._geminates_only(v.base, lec) else None
                if not which:
                    continue
                if SPELLING_IF_ALL and _all_against_the_base(v, lec, note.get('_otras')):
                    counts['grafía (' + which + ')|se queda: las otras tres la traen igual'] = \
                        counts.get('grafía (' + which + ')|se queda: las otras tres la traen igual', 0) + 1
                    continue
                if FIRST_SPELLING:
                    grafia.setdefault(key, {})[t_] = spelling_kind(v.base.lower(), lec.lower())
                excluded[(key, t_)] = ('grafía: ' + which, '', (note.get('puntajes') or {}).get(t_), '')
                disputed.pop((key, t_), None)
                counts['grafía (' + which + ')|afirmaciones apartadas'] = \
                    counts.get('grafía (' + which + ')|afirmaciones apartadas', 0) + 1

    # **Attestation** (Jorge, 2026-10-15): long/short vowel or dental/retroflex
    # variants must occur in their own edition's corpus.
    if ATTESTATION:
        sin_atestiguar = _unattested()
        for note in record['notas']:
            key = note['_k']
            v = variants[key][0]
            lemma = note['lema'].lower()
            if len(lemma.split()) != 1:
                continue
            for t, lec in v.readings.items():
                if _of_the_vri(t) or '-vl' in sigla(t) or not lec or (key, t) in excluded:
                    continue
                lec = a_word(lec, sigla(t).startswith('Ee'))
                ed_ = 'Ms' if sigla(t) == 'Ms' else f'{sigla(t)[0]}ᵉ'
                reason = sin_atestiguar.get(f'{lemma}>{lec.lower()}|{ed_}') if lec else None
                if reason:
                    excluded[(key, t)] = ('variante de vocal larga/breve o retrofleja ' + reason, '',
                                         (note.get('puntajes') or {}).get(t), '')
                    disputed.pop((key, t), None)
                    counts['sin atestiguar en su edición|afirmaciones apartadas'] = \
                        counts.get('sin atestiguar en su edición|afirmaciones apartadas', 0) + 1

    # **Elision sandhi is not a reading** (Jorge, 2026-10-16: "so agāravo =
    # s'agāravo = sagāravo"; "a contraction is not worth recording when we
    # have its expanded reading"): exclude witness forms joining what the VRI
    # separates, eliding a word-final vowel before the next initial vowel.
    # Previously measured: 434 among exclusions, 1 in XML.
    if ELISION:
        for note in record['notas']:
            key = note['_k']
            for s, t_ in note['testigos'].items():
                if (key, s) in excluded or _is_vri_vl(s) or not t_.get('lectura'):
                    continue
                if is_elision(note['lema'], (t_.get('lectura') or '')):
                    excluded[(key, s)] = ('sandhi de elisión: la misma lectura que la VRI, '
                                         'contraída', '', (note.get('puntajes') or {}).get(s), '')
                    disputed.pop((key, s), None)
                    counts['sandhi de elisión|afirmaciones apartadas'] = \
                        counts.get('sandhi de elisión|afirmaciones apartadas', 0) + 1
                elif UNION and only_juncture(note['lema'], (t_.get('lectura') or '')):
                    excluded[(key, s)] = ('unión o división: la misma lectura que la VRI, '
                                         'junta o separada', '',
                                         (note.get('puntajes') or {}).get(s), '')
                    disputed.pop((key, s), None)
                    counts['unión o división|afirmaciones apartadas'] = \
                        counts.get('unión o división|afirmaciones apartadas', 0) + 1

    # **A reading with a character outside the Pāli alphabet is not written**
    # (Jorge, 2026-11-14: "Ee has no capacity to detect garbage, like strange
    # characters"): measured on the published XML, 67 Eᵉ readings (61 of the
    # Peṭakopadesa and the Nettippakaraṇa transcriptions: `gopālakōpame`,
    # `kuṣalamūlaṃ`), 18 Cᵉ (glued note digits), 1 Sᵉ.  Set aside with its
    # reason; the VRI's own apparatus is not touched (it always enters).
    if FOREIGN_CHARACTERS:
        for note in record['notas']:
            key = note['_k']
            for s, t_ in note['testigos'].items():
                if (key, s) in excluded or _is_vri_vl(s) or not t_.get('lectura'):
                    continue
                bad = foreign_characters(t_['lectura'])
                if bad:
                    excluded[(key, s)] = ('carácter ajeno al alfabeto pali en la lectura: '
                                         + ' '.join(bad), '',
                                         (note.get('puntajes') or {}).get(s), '')
                    disputed.pop((key, s), None)
                    counts['carácter ajeno|afirmaciones apartadas'] = \
                        counts.get('carácter ajeno|afirmaciones apartadas', 0) + 1

    # **Do not write `inserts …pe…`** (Jorge, 2026-10-28: "remove things like
    # Ce insert pe; they are irrelevant"): abbreviation where VRI writes full
    # text is not a reading. Set aside with reason; PDF unchanged.
    if not ABBREVIATION:
        for note in record['notas']:
            key = note['_k']
            for s, t_ in note['testigos'].items():
                if (key, s) in excluded or _is_vri_vl(s) or t_.get('silencio') != 'abbr.':
                    continue
                excluded[(key, s)] = ('abreviación del testigo (`inserts …pe…`): no se '
                                     'escribe en el XML', '',
                                     (note.get('puntajes') or {}).get(s), '')
                disputed.pop((key, s), None)
                counts['abreviación del testigo|afirmaciones apartadas'] = \
                    counts.get('abreviación del testigo|afirmaciones apartadas', 0) + 1

    # **Visual confusion (criterion (a))** (Jorge, 2026-10-18): exclude BJT
    # readings differing from the other four through visually similar Sinhala
    # glyph pairs. Only 4–1 cases: retain readings outside that pattern.
    # The pair list is closed (`criterio_visual`).
    if CONFUSION_VISUAL:
        for note in record['notas']:
            key = note['_k']
            if (key, 'Ce') in excluded:
                continue
            entry = _confusion_visual(variants[key][0], note)
            if entry is None:
                continue
            excluded[(key, 'Ce')] = entry
            disputed.pop((key, 'Ce'), None)
            counts['confusión visual|afirmaciones apartadas'] = \
                counts.get('confusión visual|afirmaciones apartadas', 0) + 1

    # Compose entries from parts rather than trimming composed text, allowing
    # `tex._note` to handle grouping and agreement:
    #  · VRI apparatus reports (`Bᵉ ᵛ·ˡ·`) enter if `VRI_VL`; the original
    #    <note> remains alongside;
    #  · `inserts …pe…` is separate because the witness mark occurs BEFORE
    #    the lemma, after the preceding word;
    #  · contradicted claims are excluded.
    # **XML readings are COMPLETE** (Jorge, 2026-10-10: "the whole word must
    # appear, since it is not for print"). Hyphenation retaining only changed
    # letters (`-o`) saves space in a printed footnote; write the whole word
    # here. Disable `tex._note` elision while composing these notes;
    # PDF unchanged.
    # **Retain the complete original VRI apparatus** (Jorge, 2026-10-16: "keep
    # them in XML, even with a legacy attribute"): its reports (`Bᵉ ᵛ·ˡ·`)
    # are excluded by neither rules nor lack of proof. Unproved claims do not
    # appear in `proved`; their note carries
    # `legacy="Be-vl"` (`entry_note`).
    # sigla for VRI apparatus reports (`VRI_SIGLA`)
    _tr = []
    sin_siglas = set()
    sin_sustituir = set()
    for note in record['notas']:
        for s in note['testigos']:
            if _is_vri_vl(s):
                if not _tr:
                    _tr.append(co._vri_span(co._units(), co.locate(co._units(), uid)) or [])
                ss_ = vri_sigla(_tr[0], (note.get('citas') or {}).get(s, ''),
                                 note['testigos'][s].get('lectura') or '')
                note.setdefault('siglas_vri', {})[s] = list(ss_)
                if not ss_:
                    sin_siglas.add((note['_k'], s))
                    counts['aparato de la VRI|sin sigla que escribir (solo pī., syā. u otras marcas)'] = \
                        counts.get('aparato de la VRI|sin sigla que escribir (solo pī., syā. u otras marcas)', 0) + 1
    if VRI_VL_ALWAYS:
        for k_ in [k_ for k_ in excluded if _is_vri_vl(k_[1])]:
            del excluded[k_]
            counts['aparato de la VRI|entra aunque se apartaría'] = \
                counts.get('aparato de la VRI|entra aunque se apartaría', 0) + 1
    # **Blacklist** (Jorge, 2026-10-19): listed forms do not reach final XML,
    # **but only in 4–1 cases**: one principal witness differs with a listed
    # reading. Retain forms outside 4–1 (potentially valid: `bhagava` vocative,
    # `saṅkhara` imperative). Witnesses only: VRI is the base and unchanged.
    # If the prohibited reading is the note's only reading, remove the note;
    # record its reason in `REVISION-MANUAL.tsv` and count in
    # `REVISION.md`.
    locales = blacklist_local()
    for note in record['notas']:
        key = note['_k']
        v = variants[key][0]
        for s_, t_ in note['testigos'].items():
            if (key, s_) in excluded:
                continue
            if locales and local_key(t_.get('lectura') or '', record['unidad'],
                                       site_of(note)) in locales:
                excluded[(key, s_)] = ('forma errónea (blacklist local): '
                                      f"{t_.get('lectura')} en {site_of(note)}", '',
                                      (note.get('puntajes') or {}).get(s_), '')
                disputed.pop((key, s_), None)
                counts['blacklist local|afirmaciones apartadas'] = \
                    counts.get('blacklist local|afirmaciones apartadas', 0) + 1
                continue
            m = _blacklist_set_aside(v, s_, t_.get('lectura') or '')
            if m is None:
                continue
            excluded[(key, s_)] = (f'forma errónea (blacklist): {m[0]}' + (f' → {m[1]}' if m[1] else ''), '',
                                  (note.get('puntajes') or {}).get(s_), '')
            disputed.pop((key, s_), None)
            counts['blacklist|afirmaciones apartadas'] = \
                counts.get('blacklist|afirmaciones apartadas', 0) + 1
    # **Additions exceeding three words are not variants** (Jorge, 2026-10-23:
    # "maximum three words for additions; beyond that, the difference is
    # structural and remains unannotated"). Count witness words beyond the
    # lemma, whether `inserts X` or a longer reading (MN 82, §297:
    # `pabbajjāya` → `pabbajjāyāti atha kho … jānāsi`). Witnesses only.
    for note in record['notas']:
        key = note['_k']
        for s_, t_ in note['testigos'].items():
            if (key, s_) in excluded or '-vl' in s_ or t_.get('silencio') or t_.get('completa'):
                continue
            more = extra_words(note, s_)
            if more <= MAXIMUM_ADDITION:
                continue
            excluded[(key, s_)] = (f'diferencia estructural: {more} palabras de más '
                                  f'(una adición llega a {MAXIMUM_ADDITION})', '',
                                  (note.get('puntajes') or {}).get(s_), '')
            disputed.pop((key, s_), None)
            counts['diferencia estructural|afirmaciones apartadas'] = \
                counts.get('diferencia estructural|afirmaciones apartadas', 0) + 1
    # **DoP/CPD lists** (Jorge, 2026-10-19): Ce, Ee and Se, **without requiring
    # 4–1**. Judgment belongs to the dictionary concerning that edition;
    # literal checking concerns the witness reading in our copy. Retain 4–1
    # for the personal blacklist. Witnesses only; base unchanged.
    volume = _VOLUME.get(_book_by_unit().get(record['unidad']))
    if volume:
        for note in record['notas']:
            key = note['_k']
            for s_, t_ in note['testigos'].items():
                if s_ not in ('Ee', 'Ce', 'Se') or (key, s_) in excluded:
                    continue
                m = _dop_set_aside(s_, volume, t_.get('lectura') or '')
                if m is None:
                    # uncorrected errors Jorge marked in /dop, by page
                    site = _dop_site(s_, (note.get('paginas') or {}).get(s_), t_.get('lectura') or '')
                    if site is not None:
                        excluded[(key, s_)] = (
                            f"forma errónea (DOP, Jorge en /dop): {site['forma']} "
                            f"[{site.get('cita', '')}]", '', (note.get('puntajes') or {}).get(s_), '')
                        disputed.pop((key, s_), None)
                        counts['errores /dop Ee|afirmaciones apartadas'] = \
                            counts.get('errores /dop Ee|afirmaciones apartadas', 0) + 1
                    continue
                e, o, f = m
                corr = (e.get('correcciones') or [None])[0]
                if not corr and e.get('remisiones'):
                    corr = f"lema {e['remisiones'][0]}"
                excluded[(key, s_)] = (
                    f'forma errónea (DoP {s_}): {f} → {corr or "—"} '
                    f'[{o.get("referencia", "")}]', '',
                    (note.get('puntajes') or {}).get(s_), '')
                disputed.pop((key, s_), None)
                counts[f'errores DoP {s_}|afirmaciones apartadas'] = \
                    counts.get(f'errores DoP {s_}|afirmaciones apartadas', 0) + 1
    # **A reading set aside only by an editorial rule is a reading like any other** (Jorge,
    # 2026-12-11: «que sean lecturas como cualquier otra, solo indicar si son unreliables en el
    # tag. es la única limitación»): one the rules above set aside for its kind (spelling, juncture,
    # elision, abbreviation, structure, the DoP's lists), with its score at the threshold or none,
    # comes back to the note and goes through verification like the rest. The score, the
    # verification and the alphabet still set aside; what they set aside goes in as `unreliable`.
    if CRITERION_AS_READINGS:
        for k_, x in list(excluded.items()):
            why_ = x[0] if isinstance(x, tuple) and x and isinstance(x[0], str) else ''
            q_ = x[2] if isinstance(x, tuple) and len(x) > 2 else None
            if why_.startswith(CRITERION_REASONS) and (q_ is None or q_ >= THRESHOLD or k_ in let_in):
                del excluded[k_]
                (grafia.get(k_[0]) or {}).pop(k_[1], None)
                counts['apartadas por criterio que vuelven a ser lecturas|afirmaciones'] = \
                    counts.get('apartadas por criterio que vuelven a ser lecturas|afirmaciones', 0) + 1
    # **Split variant** (Jorge, 2026-11-22: «apartar ambas»; PLAN-consulta-informe, phase 5):
    # the collation splits one variant of a witness in two entries, a reading on a word that is
    # the word plus something (`pānena] Sᵉ pānenapi`) and an omission of the next word (`ca]
    # Sᵉ omits`). When the reading is set aside, the omission alone says the witness prints
    # nothing where it prints the `pi`: both go. Not when the something is the base word after
    # the omitted one (`ye] yekeci` + `hi] omits`: a division; the omission holds).
    if SPLIT_VARIANT:
        _split_variant(record, variants, excluded, disputed, counts)
    _join_repeated(record, variants, excluded, grafia, sin_siempre, counts,
                   (disputed, witness_claim if review else {}))
    if let_in:
        _still_stand(record, let_in, excluded, counts, printed)
    if NOT_ON_PAGE_OUT and not own_path.whole(uid):
        _set_aside_not_on_page(uid, record['notas'], variants, excluded, grafia, disputed, counts)
    if LAST_CHECK:
        _set_aside_by_the_last_check(uid, record, excluded, disputed, counts, state['printed'])
    if HEADING_BESIDE_OUT:
        _set_aside_headings_beside(record, excluded, disputed, counts)
    _set_aside_one_by_one(uid, record, excluded, disputed, counts)
    elide = tex.elide
    tex.elide = tex.elide_xml  # module: survives multiprocessing without recursion
    # **Plain `throughout`** (Jorge, 2026-10-15): no `similarly …, except as
    # noted`, nor splitting witnesses into groups. Witnesses with separately
    # annotated exceptions appear in attribute `except` (`EXCEPTO`).
    excepto_en_la_nota = tex.EXCEPT_IN_NOTE
    tex.EXCEPT_IN_NOTE = False
    exceptions = {}
    entries, apartadas, como_titulo, con_grafia = {}, {}, {}, {}
    titulo_capa = {}
    por_k = {note['_k']: note for note in record['notas']}
    trims = {}          # key → (front, back): `TRIM_LEMMA`, applied to the record below
    for key, (v, record_key, n, first) in variants.items():
        v = without_throughout(v, key, sin_siempre)
        con_excepciones = {a[0] for a in v.reach if len(a) > 2 and a[2]}
        exceptions[key] = [s for s in v.readings if s in v.always
                              and tex.sigla(s) in con_excepciones]
        # the claims set aside keep the lemma they were made against (`full`);
        # what stays is composed over the lemma its witnesses need
        v_full = v
        v, front, back = trimmed_variant(v, [
            s for s in v.readings if (key, s) not in excluded] + list(grafia.get(key) or {}))
        if front or back:
            trims[key] = (front, back)
            counts['lema recortado a lo que piden los testigos que quedan|notas'] = \
                counts.get('lema recortado a lo que piden los testigos que quedan|notas', 0) + 1
            counts['lema recortado a lo que piden los testigos que quedan|palabras'] = \
                counts.get('lema recortado a lo que piden los testigos que quedan|palabras', 0) \
                + front + back

        def part(keys, full=False):
            w = v_full if full or any(s not in v.readings for s in keys) else v
            return original(dataclasses.replace(
                w, readings={s: w.readings[s] for s in keys}),
                record_key, n, first) if keys else None
        # **No `Bᵉ ᵛ·ˡ·` in XML** (Jorge, 2026-10-23): if actual supporting
        # sigla cannot replace it, it merely duplicates VRI's original note;
        # set it aside.
        for s in v.readings:
            if (_is_vri_vl(s) and (key, s) not in excluded and (key, s) not in sin_siglas
                    and por_k.get(key)
                    and _VL_VRI in with_vri_sigla(plain(part([s])), por_k[key])):
                sin_siglas.add((key, s))
                sin_sustituir.add((key, s))
                counts['aparato de la VRI|queda como «Bᵉ ᵛ·ˡ·», repite la nota de la VRI'] = \
                    counts.get('aparato de la VRI|queda como «Bᵉ ᵛ·ˡ·», repite la nota de la VRI', 0) + 1
        vivas = [s for s in v.readings
                 if not _of_the_vri(s) and (key, s) not in excluded
                 and (key, s) not in sin_siglas]
        pe = [s for s in vivas if not v.readings[s] and v.silent(s) == 'abbr.']
        entries[key] = (part(pe), part([s for s in vivas if s not in pe]))
        # retain excluded spelling in case it is first of its type in the book
        # (`FIRST_SPELLING`, decided by `make_file`, which traverses the book)
        for s in (grafia.get(key) or {}):
            con_grafia.setdefault(key, {})[s] = part(
                [x for x in vivas if x not in pe] + [s])
        if len(grafia.get(key) or {}) > 1:
            con_grafia[key]['*'] = part([x for x in vivas if x not in pe]
                                           + list(grafia[key]))
        # …and the alternative if the lemma proves to be a VRI HEADING (known
        # during file assembly, not here): only witnesses with another heading.
        # No omissions, `inserts …pe…` or body words.
        de_titulo = [s for s in vivas if s not in pe
                     and (MS_TITLES or s != 'Ms')
                     and title_against_title(v.base, v.readings[s])]
        como_titulo[key] = (part(de_titulo), de_titulo) if de_titulo else None
        if TITLES_BY_LAYOUT:
            # …and the alternative by the witnesses' layout (`title_claim`), used by the file
            # assembly when the lemma proves to be a VRI title
            nk = por_k.get(key) or {}
            libro_ = _book_by_unit().get(record['unidad'])
            capa_ = {}
            for site_ in ('title', 'colophon'):
                fuera_ = {}
                for s_ in vivas:
                    if s_ in pe:
                        continue
                    t_ = {'lectura': v.readings[s_]} if v.readings[s_] else \
                        {'silencio': v.silent(s_) or 'om.'}
                    why = title_claim(nk, s_, t_, libro_, v.base, site_)
                    if why:
                        fuera_[s_] = why
                quedan_ = [s_ for s_ in vivas if s_ not in pe and s_ not in fuera_]
                if fuera_:
                    capa_[site_] = (part(quedan_), quedan_, fuera_)
            if HEADINGS_NOT_VARIANTS and nk:
                # …and what each claim needs of the lemma to differ in headings alone, with the
                # texts of what would stay: which words are the VRI's headings is known there
                need_ = {s_: x for s_ in vivas if s_ not in pe
                         and (x := heading_need(nk, s_, v.readings[s_], v.base)) is not None}
                if need_:
                    n_ = len(v.base.split())
                    texts_ = {}
                    for site_ in (None, 'title', 'colophon'):
                        off_ = set((capa_.get(site_) or (None, None, {}))[2])
                        for a_ in {i for i, _ in need_.values()} | {0}:
                            for z_ in {j for _, j in need_.values()} | {n_}:
                                stay_ = tuple(s_ for s_ in vivas if s_ not in pe and s_ not in off_
                                              and not (s_ in need_ and need_[s_][0] <= a_ and need_[s_][1] >= z_))
                                if stay_ not in texts_:
                                    texts_[stay_] = part(list(stay_))
                    capa_['heading'] = (need_, texts_)
            titulo_capa[key] = capa_ or None
        for s in v.readings:
            if (key, s) in sin_siglas:
                # VRI apparatus reports supported only by `pī.`, `syā.` or other
                # excluded sigla are not written (`VRI_SIGLA`); report that here
                apartadas.setdefault(key, []).append({
                    'estado': 'apartada', 'testigo': sigla(s), 'dice': plain(part([s])),
                    'motivo': ('aparato de la VRI: no se logra escribir con las siglas de '
                               'quien firma; repite la nota de la VRI'
                               if (key, s) in sin_sustituir else
                               'aparato de la VRI: lo firman solo pī., syā. u otras '
                               'marcas, que no se escriben'),
                    'segunda': '', 'puntaje': None, 'forma': '', 'pe': False})
                continue
            for lista, state in ((excluded, 'apartada'), (disputed, 'se queda')):
                if (key, s) in lista:
                    reason, como, q, form = lista[(key, s)]
                    stated = plain(part([s]))
                    if _is_vri_vl(s) and por_k.get(key):
                        stated = with_vri_sigla(stated, por_k[key])
                    apartadas.setdefault(key, []).append({
                        'estado': state, 'testigo': sigla(s),
                        'dice': stated,
                        'motivo': reason if state == 'apartada'
                        else 'lo desmiente el revisor: ' + reason,
                        'segunda': como, 'puntaje': q, 'forma': form,
                        'pe': not v.readings[s] and v.silent(s) == 'abbr.'})
    tex.elide = elide
    tex.EXCEPT_IN_NOTE = excepto_en_la_nota
    for note in record['notas']:
        if exceptions.get(note['_k']):
            note['excepto'] = exceptions[note['_k']]
        for (key, s) in list(excluded) + list(disputed):
            if key == note['_k']:
                note.setdefault('clases', {})[sigla(s)] = _kind(note, s)
        for (key, s) in excluded:
            if key == note['_k']:
                note.setdefault('apartados', {})[s] = _kind(note, s)
        for s in note.get('apartados', {}):
            # retain excluded spelling: if readmitted (`FIRST_SPELLING`),
            # its note needs its page and score
            if s in (grafia.get(note['_k']) or {}) and s in note['testigos']:
                note.setdefault('grafia_testigos', {})[s] = note['testigos'][s]
            # **What was composed of the witness, and why it is set aside**: kept for the
            # note to tell it (`unknown`, PLAN-ediciones-sin-decir.md). Until 2026-11-26 the
            # witness left no trace in the acta, and the note could say nothing of it.
            # With the word address the collation has for it on its page, and the page of the
            # lemma in its edition (2026-12-09): an unreliable reading of Cᵉ cites the address
            # (`unknown.address_of`), and the validator of Cᵉ reads that page (`verify_ce`).
            note.setdefault('apartan', {})[s] = {
                'que': note['testigos'].get(s),
                'por': (excluded.get((note['_k'], s)) or ('',))[0],
                # what the check of the witness's text found (`omission_heat`, `_second`), for
                # `unknown.with_refuted` (2026-12-22)
                'como': (excluded.get((note['_k'], s)) or ('', ''))[1],
                'direccion': (note.get('direcciones') or {}).get(s),
                'pagina': (note.get('paginas') or {}).get(s)}
            note['testigos'].pop(s, None)
        if note['_k'] in trims:
            trim_note(note, *trims[note['_k']])
    if sin_clave:
        counts['notas sin clave en el acta'] = sin_clave
    # reviewer verdicts for every witness in every note, for `verifica.py`
    for (key, s), (verdict, _) in (witness_claim if review else {}).items():
        if key in por_clave:
            por_clave[key].setdefault('revisor', {})[sigla(s)] = verdict
    return {'acta': record, 'entradas': entries, 'como_titulo': como_titulo,
            'titulo_capa': titulo_capa,
            'grafia': {k: {sigla(s): (s, tp) for s, tp in d.items()} for k, d in grafia.items()},
            'con_grafia': con_grafia,
            'revision': {'cuentas': counts, 'apartadas': apartadas,
                         'filas': rows, 'fuentes': sources}}


# ─────────────────────────────────────────────── notes
_VL_SIGLUM = {'vri': 'Be', 'se': 'Se', 'pts': 'Ee', 'bjt': 'Ce'}


def sigla(clave: str) -> str:
    """Readable witness siglum: `Se`, or `Ee-vl` / `Ee-vl2` for that edition's
    apparatus reports (`pts-vl`, `pts-vl2` in the record)."""
    n = elementary.apparatus_key(clave)
    return _VL_SIGLUM.get(clave[:n], clave[:n]) + clave[n:] if n else clave


#: **VRI subvariants enter as our notes** (Jorge,
#: 2026-10-10). Together with PTS and Sinhala, these are the three apparatuses
#: used; Thai is excluded by editorial decision as partly copied from Burmese.
#: Sigla are not interpreted and witnesses not named: these are subvariants,
#: `Xᵉ ᵛ·ˡ·`; readings agreeing with a principal edition remain. Triangulation
#: —one apparatus reporting another of the four editions' readings— is
#: already excluded by `testimonio` (`FUERA_VRI`, `FUERA_BJT`).
#: VRI reports were previously removed from XML because
#: they repeated the adjacent original <note>; that original
#: had no score or threshold check, exempting VRI from quality control.
#: Restore them as our scored notes, `Bᵉ ᵛ·ˡ·`, like other claims.
#: **Disabled on 2026-10-28** (Jorge: "only VRI subvariants remain because
#: they are untouchable; remove our contribution that creates duplication,
#: the Bᵉ ᵛ·ˡ· form"): retain VRI's intact original `<note>` elements
#: without duplicating them as our notes. Do not even extract them (`tex.VL_EDITIONS`).
VRI_VL = False

#: **Subvariants disabled** (Jorge, 2026-10-11: "Bᵉ, Cᵉ, Sᵉ and Eᵉ without
#: their variants… XML only… a switch"). Do not write each edition's apparatus
#: reports (`Bᵉ ᵛ·ˡ·`, `Cᵉ ᵛ·ˡ·`, `Eᵉ ᵛ·ˡ·`) in XML: they rely on our
#: unverified footnote copies and accurate separation of readings from
#: editorial commentary. XML retains claims from comparing the four texts;
#: PDF output (`tex.py`) is unchanged.
#: Enable with `--con-subvariantes`. **Since
#: 2026-10-15, VRI subvariants are exempt**, always expanded
#: (`_of_the_vri`, `VRI_VL`).
SUBVARIANTS = os.environ.get('COLACIONADA_SUBVARIANTES') == '1'


#: do not write elision sandhi (`so agāravo` / `sagāravo`) (Jorge, 2026-10-16)
ELISION = True
#: **`inserts …pe…` in XML** (Jorge, 2026-10-28: "irrelevant"): no.
ABBREVIATION = False
#: set aside readings with a character outside the Pāli alphabet (2026-11-14)
FOREIGN_CHARACTERS = True
#: what a reading may carry: the Pāli letters (both niggahīta conventions),
#: the space, the hyphen, the elision apostrophe and the abbreviation mark
PALI_READING = set('aāiīuūeokgṅcjñṭḍṇtdnpbmyrlḷvshṃṁ') | set(" -'’…")


def foreign_characters(reading: str) -> list:
    """The characters of `reading` outside the Pāli alphabet (case folded),
    in order of first appearance; empty when there is none."""
    return list(dict.fromkeys(c for c in reading.lower() if c not in PALI_READING))

_VOWELS = 'aāiīuūeo'


#: do not write joins/splits differing only through the joining process (Jorge,
#: 2026-10-16: "never print a contracted reading against the same full VRI
#: reading"; measurement rule 3: 619 XML notes)
UNION = True
_NASALS_J = set('ṃmṅñn')


def only_juncture(lemma: str, reading: str) -> bool:
    """Is `lectura` a joined or split `lemma`, changing only junction effects
    within one letter on each side: nasal (`ṃ m ṅ ñ n`), doubled consonant
    or junction vowel? `dibbaṃ vaṇṇaṃ` / `dibbavaṇṇaṃ`, `ca pime` / `cāpime`.
    Another junction difference (`ayampi` / `ayaṃ hi`) is another word and
    does not qualify. All other unspaced letters must be identical; vowel
    length outside the junction counts (`mayāva` / `mayā vā`)."""
    L = co._for_collation(lemma).split()
    R = co._for_collation(reading).split()
    if abs(len(L) - len(R)) != 1:
        return False
    more, less = (L, R) if len(L) > len(R) else (R, L)
    a, b = ''.join(more), ''.join(less)
    juntas, n = [], 0
    for w in more[:-1]:
        n += len(w)
        juntas.append(n)
    for op, i1, i2, j1, j2 in sequences.opcodes(a, b):
        if op == 'equal':
            continue
        if not any(j - 1 <= i1 and i2 <= j + 1 for j in juntas):
            return False
        x, y = a[i1:i2], b[j1:j2]
        if not ((set(x + y) <= _NASALS_J)
                or (len(x) + len(y) == 1 and (x + y) not in 'aāiīuū')
                or (len(x) == len(y) == 1 and {x, y} in ({'a', 'ā'}, {'i', 'ī'}, {'u', 'ū'}))
                or (set(x + y) <= _NASALS_J | set('aāiīuū') and len(x) + len(y) <= 2)):
            return False
    return True


#: **Not every vowel permits elision** (Jorge, 2026-10-19, consulting Geiger):
#: initial vowels disappear only where grammar permits —pronouns and
#: particles—, not privative `a-` or arbitrary verbs/nouns.
#: `ahaṃ` → `'haṃ` qualifies; `akusalā` → `kusalā` and `apucchi` →
#: `pucchi` do not. Inspect word starts because elision also affects
#: compounds (`ayamāyasmā` → `yamāyasmā`, `etampi` → `tampi`).
_ELIDABLE = ('api', 'iti', 'eva', 'iva', 'ahaṃ', 'aham', 'ayaṃ', 'ayam',
              'eso', 'etaṃ', 'etam', 'idāni', 'idha', 'assa', 'imaṃ', 'imam',
              'ime', 'imā', 'idaṃ', 'idam')


def _elidable(word: str) -> bool:
    return word.lower().startswith(_ELIDABLE)


def _final_nasal(word: str) -> str:
    """Final niggahīta written `m` or `ṃ`: the same letter in sandhi."""
    return word[:-1] + 'ṃ' if word.endswith('m') else word


#: **Blacklist** (Jorge, 2026-10-19): erroneous forms excluded from XML.
#: `forma_errónea[*] (wr) forma_correcta[*] (fuente)`; trailing `*`
#: matches prefixes, including inflections; without it, exact forms. Leading
#: hyphen `-tva`, without `(wr)`, matches word endings. Case-insensitive.
#: Applies to witnesses, never VRI base text.
BLACKLIST = project_path('blacklist.txt')
_BLACKLIST = None


def blacklist() -> tuple:
    """`((incorrect_form, correct_form), …)` from `blacklist.txt`; reread each run."""
    global _BLACKLIST
    if _BLACKLIST is not None:
        return _BLACKLIST
    out = []
    if os.path.exists(BLACKLIST):
        with open(BLACKLIST, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith('#') or _DOP_LINE.search(line):
                    continue
                wrong, _, tail = line.partition('(wr)')
                if not tail and not wrong.strip().startswith('-'):
                    continue
                wrong = unicodedata.normalize('NFC', wrong.strip().lower())
                is_ok = tail.strip().split()[0].strip('()') if tail.strip() else ''
                is_ok = unicodedata.normalize('NFC', is_ok.lower())
                if wrong:
                    out.append((wrong, is_ok))
    _BLACKLIST = tuple(out)
    return _BLACKLIST


#: **Local blacklist** (Jorge, 2026-10-24: "make the blacklist local using
#: LECTURA:ID_NOTA"): a `lectura:UNIDAD|SITIO` line in `blacklist.txt`
#: excludes that reading **only in that note**. `SITE` identifies the VRI
#: passage and, after `@`, the lemma's final word position in the unit base
#: (`310@11`); outside numbered passages, use only `@186`. Neither XML note
#: number nor ordinal within its passage is stable: both change with the
#: note population. Until 2026-10-28, the site was the record key,
#: `310.4` = **fourth note in passage 310**, not the word as assumed.
#: That day's regeneration removed `throughout`, `inserts …pe…` and
#: subvariants, shifting ordinals: 471 of 770 lines stopped excluding their
#: notes. Rematched by `recasa_blacklist.py`. Use the entire record reading
#: (`vatthuparikammaṃ vatthuparikiraṇaṃ` for `inserts`). No 4–1 requirement:
#: the entry already specifies the site.
_BLACKLIST_LOCAL = None


def blacklist_local() -> frozenset:
    """`{(reading, unit, site)}` from local `blacklist.txt` lines."""
    global _BLACKLIST_LOCAL
    if _BLACKLIST_LOCAL is not None:
        return _BLACKLIST_LOCAL
    out = set()
    if os.path.exists(BLACKLIST):
        with open(BLACKLIST, encoding='utf-8') as fh:
            for line in fh:
                m = _LOCAL_LINE.match(line.strip())
                if m:
                    out.add(local_key(m.group(1), m.group(2), m.group(3)))
    _BLACKLIST_LOCAL = frozenset(out)
    return _BLACKLIST_LOCAL


#: **The Dictionary of Pāli in the blacklist** (Jorge, 2026-11-24: «vaciar blacklist.txt y
#: llenarla con las entradas del diccionario DOP en los puntos donde no da corrección»;
#: `cli/build_dop_blacklist.py`): `forma (wr) ? (DoP grado) @ ediciones cita`. The reading of
#: those editions matching `forma`, where the note's Eᵉ page is the PTS page Cone cites
#: (`D I 11, 19` → `DN I 11`), is **not set aside but annotated** (Jorge, same day: «no omitir
#: esa información, pero dejarlo en un campo note="" en el xml»; option 2): its `<rdg>` carries
#: `note="DoP perhaps wr: D I 11, 19"` (`entry_note`). No 4–1.
#: `eds` (Cone: «eds») stands for every collated witness; `Be` is the base and is never touched.
_DOP_LINE = re.compile(r'\(wr\)\s+\?\s+\(DoP ')
#: (Lines of the Dictionary of Pāli are never set aside here: `apparatus/dop_marks.py` annotates
#: them on the written XML, 2026-11-24.)


# `310@11` and `@186`; old ordinal form `310.4` is read only by `recasa_blacklist.py`
_LOCAL_LINE = re.compile(r'^([^#:()]+):\s*([^|:]+?)\s*\|\s*([\d.\-]*@\d+|[\d.\-]+\.\d+)$')


def local_key(reading: str, unit: str, site: str) -> tuple:
    return (' '.join(unicodedata.normalize('NFC', reading or '').lower().split()),
            unit.strip(), str(site).strip())


def site_of(nota: dict) -> str:
    """A record note's stable site: `passage@position` (`310@11`), or `@position`
    outside numbered passages. Base positions remain stable when other notes
    change; ordinal record keys (`310.4`) do not."""
    key = nota.get('clave')
    return f"{key.rsplit('.', 1)[0]}@{nota['posicion']}" if key else f"@{nota['posicion']}"


def _set_aside_blacklist(reading: str):
    """`(incorrect_form, correct_form)` if the reading is listed, or None.
    Inspect multiword readings one word at a time."""
    t = unicodedata.normalize('NFC', reading or '').strip().lower()
    if not t:
        return None
    words = re.findall(r"[^\W\d_']+", t) or [t]
    for wrong, is_ok in blacklist():
        if wrong.startswith('-'):
            # word ending (`-tva` covers `bhavitva`, `katva`…), nothing else
            if any(p.endswith(wrong[1:]) for p in words):
                return wrong, is_ok
        elif wrong.endswith('*'):
            # literal prefix (`cattar*` covers `cattaro`, `cattarassa`…)
            pre = wrong[:-1]
            if any(p.startswith(pre) for p in words):
                return wrong, is_ok
        elif t == wrong or wrong in words:
            return wrong, is_ok
    return None


def _blacklist_set_aside(v, s: str, reading: str):
    """`(incorrect_form, correct_form)` if the reading is listed **and** the
    site is 4–1 with `s` the outlier; otherwise None. Apply 4–1 to all list
    entries (Jorge, 2026-10-19), except suffix entries (`-tva`), always
    erroneous and excluded at any site."""
    m = _set_aside_blacklist(reading)
    if m is None:
        return None
    if m[0].startswith('-'):    # hyphen marks a general rule: no 4–1 requirement (Jorge, 2026-10-23)
        return m
    return m if _blacklist_4_1(v, s) else None


def _blacklist_4_1(v, s: str) -> bool:
    """Is this a 4–1 site with `s` the reading outlier? Count the base and
    every principal witness —Kᵉ too where the unit has it (DECIDE 2 of
    PLAN-khmer-fase3.md)—: exactly one differing reading."""
    principales = {k for k in v.readings if k in ('Ee', 'Se', 'Ce', 'Ms', 'Ke')}
    return len(principales) == 1 and next(iter(principales)) == s


#: foureditions book → project volume key.
_VOLUME = {'DN': 'dn', 'MN': 'mn', 'SN': 'sn', 'AN': 'an', 'Khp': 'khp', 'Dhp': 'dhp', 'Ud': 'ud', 'Iti': 'iti', 'Snp': 'snp', 'Vv': 'vv', 'Pv': 'pv', 'Tha-ap': 'tha-ap', 'Thī-ap': 'thi-ap', 'Bv': 'bv', 'Cp': 'cp', 'Ja': 'ja', 'Nidd I': 'nidd-i', 'Nidd II': 'nidd-ii',
            'Thag': 'thag', 'Thig': 'thig', 'Ps': 'ps', 'Nett': 'nett', 'Peṭ': 'pet', 'Mil': 'mil', 'Vin': 'vin',
            'Dhs': 'dhs', 'Vibh': 'vibh', 'Dhātuk': 'dhatuk', 'Kv': 'kv', 'Yam': 'yam', 'Paṭṭh': 'patth'}


@functools.lru_cache(maxsize=1)
def _book_by_unit():
    """`{unit id: book}` from `foureditions.json`, once per process."""
    with open(project_path('foureditions.json'), encoding='utf-8') as fh:
        return {u['id']: u.get('book') for u in json.load(fh)}


@functools.lru_cache(maxsize=1)
def _dop_lists():
    """The three DoP/CPD lists filtered to active volumes."""
    from foureditions.sources import ce_errors
    from foureditions.sources import ee_errors
    from foureditions.sources import se_errors
    return (('Ee', ee_errors.for_volumes()),
            ('Ce', ce_errors.for_volumes()),
            ('Se', se_errors.for_volumes()))


@functools.lru_cache(maxsize=1)
def _dop_errors() -> dict:
    """`{'DN I 22': [entry, …]}`: uncorrected /dop errors
    (`data/derived/dop-errores.json`, from `construye_capa_dop`)."""
    path = project_path('data', 'derived', 'dop-errores.json')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        out = {}
        for e in json.load(fh)['errores']:
            out.setdefault(f"{e['volumen']} {e['pagina']}", []).append(e)
        return out


def _dop_site(s: str, pagina: str, reading: str):
    """The /dop entry if Eᵉ's reading on that page matches Jorge's uncorrected
    error designation (Jorge, 2026-11-05); otherwise None."""
    if s != 'Ee' or not pagina or not reading:
        return None
    for e in _dop_errors().get(pagina, ()):
        if rd.matches(reading, e['forma']):
            return e
    return None


def _dop_set_aside(s: str, volume: str, reading: str):
    """`(entry, work, form)` if witness `s`'s reading is listed for its edition
    and volume and passes literal checking; otherwise None. **No 4–1
    requirement**: DoP/CPD judges the edition, not the site."""
    for ed, lista in _dop_lists():
        for e in lista:
            if s not in (e.get('ediciones') or []):
                continue
            for o in e['obras']:
                if o.get('volumen') != volume:
                    continue
                for f in e['formas_erroneas']:
                    if rd.matches(reading, f):
                        return e, o, f
    return None


def is_elision(lemma: str, reading: str) -> bool:
    """Is `lectura` the `lemma` with sandhi vowel elision?

    Two corpus-attested forms (Jorge, 2026-10-16 and 2026-10-19):

    - **final**, written joined: `so agāravo` → `sagāravo`,
      `yena upaṭṭhānasālā` → `yenupaṭṭhānasālā`;
    - **initial**, with or without apostrophe: `ahaṃ` → `'ham` / `ham`,
      `bho ayaṃ` → `bho yaṃ`. The apostrophe merely marks the lost vowel;
      the reading is equivalent and excluded.

    Ignore apostrophes and final niggahīta written `m` or `ṃ`: the same
    sandhi letter (`ahaṃ` / `aham`).
    """
    L = co._for_collation(elementary.remove(elementary.remove(lemma, "'"), '’')).split()
    R = co._for_collation(elementary.remove(elementary.remove(reading, "'"), '’')).split()
    if len(R) == len(L):
        # word-initial vowel elision: `ahaṃ` → `'ham`. (Separate final-vowel elision
        # with apostrophe, `kir' āvuso`, was excluded here on October 27–28;
        # Jorge, 2026-10-28: that applied to verification, not XML.)
        elided = False
        for a, b in zip(L, R):
            if a == b:
                continue
            if not a or a[0] not in _VOWELS or not _elidable(a) \
                    or _final_nasal(a[1:]) != _final_nasal(b):
                return False
            elided = True
        if elided:
            return True
    if len(R) != len(L) - 1:
        return False
    for i in range(len(L) - 1):
        a, b = L[i], L[i + 1]
        if len(a) > 1 and a[-1] in _VOWELS and b and b[0] in _VOWELS \
                and L[:i] + [a[:-1] + b] + L[i + 2:] == R:
            return True
    return False


def stays_in_place(motivo: str, witness: str, always) -> bool:
    """Retain this unproved claim as a site-specific note without `throughout`,
    rather than excluding it? Only if `throughout` alone failed (the site
    was demonstrated) and the witness asserted it (`THROUGHOUT_SITE_ONLY`)."""
    return bool(THROUGHOUT_SITE_ONLY and motivo and motivo.startswith('`throughout`')
                and witness in (always or ()))


def without_throughout(v, clave, sin_siempre: set):
    """Variant with `throughout` removed for `sin_siempre` witnesses at this
    key; other witnesses retain it. Return unchanged if none apply."""
    import dataclasses
    if not any(k_ == clave for k_, _ in sin_siempre):
        return v
    return dataclasses.replace(v, always=tuple(
        x for x in (v.always or ()) if (clave, x) not in sin_siempre))


def lemma_trim(base: str, readings: list) -> tuple:
    """Words `(front, back)` of the lemma `base` that no reading in `readings`
    needs (`TRIM_LEMMA`).

    A reading needs the lemma words between what it shares with the lemma at its
    start and at its end; a silence (`''` or `None`) needs the whole lemma; a pure
    insertion (the reading is the lemma with words added inside or at the end)
    needs the word before the insertion. An insertion before the lemma's first
    word needs that word, which is kept. `(0, 0)` when nothing can go."""
    L = base.split()
    if len(L) < 2 or not readings:
        return 0, 0
    start, end = len(L), -1
    for r in readings:
        R = (r or '').split()
        if not R:
            return 0, 0
        if R == L:                  # says nothing here: needs no word
            continue
        p = 0
        while p < len(L) and p < len(R) and L[p] == R[p]:
            p += 1
        s = 0
        while s < len(L) - p and s < len(R) - p and L[-1 - s] == R[-1 - s]:
            s += 1
        a, b = p, len(L) - 1 - s
        if a > b:                   # pure insertion after word b (= a - 1)
            if a == 0:
                return 0, 0         # before the first word: not trimmed
            a = b = a - 1
        start, end = min(start, a), max(end, b)
    if end < start:                 # every reading equals the lemma
        return 0, 0
    return start, len(L) - 1 - end


def trim_words(text: str, front: int, back: int) -> str:
    """`text` without its first `front` and last `back` words."""
    w = (text or '').split()
    return ' '.join(w[front:len(w) - back])


def trim_address(d, front: int, back: int, words: int):
    """A witness's word address (`{'start': (ref, ord), 'end': …, 'check': …}`)
    narrowed by `front`/`back` words, or `None` when the address does not map one
    to one onto the `words` words of its reading (other sheet at the end, a
    division): then the trimmed claim has no address rather than a wrong one."""
    if not d:
        return d
    st, en = d.get('start'), d.get('end')
    if not st or not en or st[0] != en[0] or en[1] - st[1] + 1 != words:
        return None
    if not front and not back:
        return d
    kind = type(st)
    return {**d, 'start': kind((st[0], st[1] + front)),
            'end': kind((en[0], en[1] - back))}


def trimmed_variant(v, keep: list):
    """`(variant, front, back)`: `v` narrowed to what its witnesses `keep` need,
    with only those witnesses' readings (`TRIM_LEMMA`). Unchanged —`(v, 0, 0)`—
    where trimming is undefined or nothing goes."""
    import dataclasses
    keep = [s for s in keep if s in v.readings]
    # (a witness set aside —an `inserts …pe…` the XML does not write— does not
    # stop the others' trim: only what stays counts)
    if (not TRIM_LEMMA or not keep
            or any(s in (v.always or ()) or s in (v.mark or ()) or s in (v.complete or ())
                   or s in (v.unfolded or {})
                   or not v.readings[s] for s in keep)):
        return v, 0, 0
    front, back = lemma_trim(v.base, [v.readings[s] for s in keep])
    if not front and not back:
        return v, 0, 0
    address = None
    if v.address:
        address = {}
        for s, d in v.address.items():
            if s in keep:
                n = trim_address(d, front, back, len(v.readings[s].split()))
                if n:
                    address[s] = n
        address = address or None
    only = lambda t: tuple(s for s in (t or ()) if s in keep)
    return dataclasses.replace(
        v, position=v.position - back, base=trim_words(v.base, front, back),
        readings={s: trim_words(v.readings[s], front, back) for s in keep},
        always=only(v.always), mark=only(v.mark), complete=only(v.complete),
        partial=only(v.partial),
        extent={s: x for s, x in (v.extent or {}).items() if s in keep} or None,
        abbreviate=only(v.abbreviate), address=address), front, back


def wide_lemma(note: dict) -> dict:
    """What the note's entry in `notas-del-xml.json` keeps of the trim (`trim_note`): the lemma the
    collation compared, to which the readings set aside still answer, and the witnesses whose
    reading is of the short lemma already (`_sin_recortar`). `{}` for a note not trimmed."""
    if '_lema_cotejo' not in note:
        return {}
    out = {'lema_cotejo': note['_lema_cotejo']}
    if note.get('_sin_recortar'):
        out['sin_recortar'] = [sigla(s) for s in note['_sin_recortar']]
    return out


def trim_note(note: dict, front: int, back: int) -> None:
    """The record note narrowed like its variant (`trimmed_variant`): lemma,
    end position, its witnesses' readings and word addresses. The collation's lemma
    and position stay in `_lema_cotejo`/`_posicion_cotejo`, for the rows of the
    claims set aside, which were made against them."""
    if not front and not back:
        return
    note['_lema_cotejo'] = note['lema']
    note['_posicion_cotejo'] = note['posicion']
    note['lema'] = trim_words(note['lema'], front, back)
    note['posicion'] -= back
    for field in ('testigos', 'grafia_testigos'):
        for s, t in (note.get(field) or {}).items():
            if t.get('lectura') and s not in (note.get('_sin_recortar') or ()):
                n = len(t['lectura'].split())
                t['lectura'] = trim_words(t['lectura'], front, back)
                d = (note.get('direcciones') or {}).get(s)
                if d:
                    new = trim_address(d, front, back, n)
                    if new:
                        note['direcciones'][s] = new
                    else:
                        note['direcciones'].pop(s, None)


#: a `throughout` unproved at all occurrences remains a site-specific note
#: without `throughout` (Jorge, 2026-10-16, option "b")
THROUGHOUT_SITE_ONLY = True

def extra_words(nota: dict, s: str) -> int:
    """Witness `s`'s word count beyond the lemma (0 for silence)."""
    t = nota['testigos'].get(s) or {}
    if t.get('silencio') or t.get('completa'):
        return 0
    return len((t.get('lectura') or '').split()) - len(nota['lema'].split())


#: XML additions allow at most 3 extra words; more indicates structural
#: difference and remains unannotated (Jorge, 2026-10-23)
MAXIMUM_ADDITION = 3

#: VRI apparatus always enters XML, demonstrated or not (Jorge, 2026-10-16)
VRI_VL_ALWAYS = True

#: **VRI apparatus sigla in XML** (Jorge, 2026-10-16: "remove Be v.l.; let
#: new sigla operate independently, integrated into our apparatus").
#: Replace `Bᵉ ᵛ·ˡ·` reports with actual supporting sigla,
#: as witnesses in the entry. Exclude `pī.` (PTS) and `syā.` (Thai?),
#: handled separately for evaluating collation. Reports supported only
#: by those or non-witness marks (`?`, `sabbattha`…) are excluded.
#: PDF retains `Bᵉ ᵛ·ˡ·`.
VRI_SIGLA = {'sī': 'C¹', 'ka': 'B¹', 'ma': 'B²'}
#: `kaṃ.`/`kam.` (the Cambodian printed edition) set apart since Kᵉ is
#: collated from its own text (Jorge, 2026-11-20, DECIDE 1 of
#: PLAN-khmer-fase3.md): `Kᵉ` in the XML is the collated witness only.
#: Notes affected in the published XML: 0 (`VRI_VL` is off since 2026-10-28).
#: A siglum is set apart by not being in `VRI_SIGLA`; this list documents them.
APART_VRI_SIGLA = ('pī', 'syā', 'kaṃ', 'kam')
#: siglum order within a clause
SIGLA_ORDER = ('B¹', 'B²', 'Bᵉ', 'Cᵉ', 'C¹', 'Eᵉ', 'Kᵉ', 'Ms', 'Sᵉ')


def vri_sigla(span: list, cita: str, reading: str) -> tuple:
    """Our sigla for supporters of `lectura` in the VRI note at paragraph
    `cita` (`file:number`), ordered; empty for support solely from `pī.`,
    `syā.` or non-witness marks."""
    search = ''.join(letters(reading.split()))
    out = set()
    for pair in span or ():
        if f'{pair.file}:{pair.number}' != cita:
            continue
        for note in pair.apparatus:
            for l, ss in note.readings:
                try:
                    limpia = pn.lectura(l, 'vri') if l else ''
                except Exception:
                    continue
                if search and search == ''.join(letters(limpia.split())):
                    out.update(VRI_SIGLA[s.rstrip('.')] for s in ss
                               if s.rstrip('.') in VRI_SIGLA)
    return tuple(sorted(out, key=SIGLA_ORDER.index))


def _is_vri_vl(clave: str) -> bool:
    """Is this a VRI apparatus report (`vri-vl`, `vri-vl2`…)?"""
    return clave.startswith('vri-vl') and elementary.apparatus_key(clave) > 0


def _of_the_vri(clave: str) -> bool:
    """Exclude an edition's apparatus report? VRI reports if `VRI_VL` is
    false; BJT and PTS reports if `SUBVARIANTS` is false.

    **Always retain the original VRI apparatus** (Jorge, 2026-10-15:
    "policy change for native XML apparatus: leave it untouched; expand
    completely even if redundant… in XML"). Its original `<note>` elements
    remain intact; their reports also appear as our `Bᵉ ᵛ·ˡ·` notes despite
    repetition, passing score and verification checks like all others."""
    if _is_vri_vl(clave):
        return not VRI_VL
    return not SUBVARIANTS and elementary.apparatus_key(clave) > 0


# ─────────────────────────────────────────────── headings
#: **VRI headings and colophons are not text; handle them separately in
#: XML** (Jorge, 2026-10-10; `informe.md`, §27). VRI identifies these
#: paragraphs (`subhead`, `centre`, `title`); inspecting 61 random notes
#: whose lemma falls within them found three categories:
#:
#:  1. **"Other witnesses omit"** a VRI-only subheading —262 Dīgha section
#:     labels (`yaññakathā`, `natthikavādo`)—: an addition by the base editor,
#:     like Sinhala `[bhagavā:]`. **Do not collate**,
#:     even where only some witnesses omit it;
#:  2. **heading against heading** —`vatthasuttaṃ` → `vatthūpamasuttaṃ`, PTS
#:     lacking `-suttaṃ` (`gaggarāsuttaṃ` → `gaggarā`), different vagga counts—:
#:     **include with `part="heading"`**;
#:  3. **heading against body text** —`gaṇakamoggallānasuttaṃ` →
#:     `evaṃ`—, since the witness has no heading there: **exclude**.
#:
#: XML only; collation and PDF continue comparing headings.
#:
#: Distinguish 2 from 3 through **heading cores**: strip initial ordinals
#: and suffixes (`-suttaṃ`, `-vaggo`, `niṭṭhitaṃ`…) from both sides;
#: heading pairs share openings or high similarity, or are both ordinals.
#: All 42 randomly inspected clear cases were classified correctly;
#: exclude 21 uncertain cases sharing only a fragment. Suffix and ordinal
#: lists are manual: a missing suffix misclassifies
#: a heading as body text.
PART_TITLE = 'heading'
#: why a claim is left out of a note on a title or a colophon of the VRI: only a title
#: against a title is annotated (`REVISION.md`)
TITULO = 'título o colofón de la VRI: solo se anota un título contra otro título'
APART_TITLES = True      # switch permits generation under previous behavior
#: see `aparato`: readings set aside only by an editorial rule are readings (2026-12-11)
CRITERION_AS_READINGS = True
TITLES_AS_READINGS = True
CRITERION_REASONS = ('grafía', 'variante de vocal', 'diferencia de forma', 'unión o división',
                     'sandhi de elisión', 'abreviación del testigo', 'diferencia estructural',
                     'forma errónea')

#: **Every reading goes into the XML** (Jorge, 2026-12-11: «es por transparencia, todas deben ir,
#: todas llevan su referencia para encontrar su scan»). A note whose every edition reading was set
#: aside —by the reviewer, the score, the routes, or the title rule— is no longer dropped: it is
#: written with no reading of its own and an empty text, and `unknown` puts each set-aside reading
#: in it as `<rdg … unreliable="true">`, as in the notes that keep some. Before (XML of
#: 2026-12-11): 82,647 notes dropped whole and 13,798 on a title. A note that only repeated the
#: VRI's own apparatus, with no edition set aside, is still not written. Such a note keeps no inner
#: note: those stand alone, as when the outer note was dropped. `False`: as before.
ALL_READINGS = True


#: **On a VRI title, only a title of the edition** (docs/PLAN-titulos.md, phase 2c; 2026-12-12).
#: Each witness word knows what it is in its edition's layout (`sources.layout_kinds`): a reading
#: on a VRI title enters only if its words are a title of the edition; body text or a colophon
#: there is set aside (`TITULO`). Where the address is unknown, `title_against_title` decides, as
#: before 2026-12-11. An omission enters («Eᵉ omits», D1), save in the books where the edition
#: prints no sutta title (`NO_SUTTA_TITLES`; D1, Jorge 2026-12-12: «no recibe omits, porque son
#: ediciones diferentes, prácticas editoriales diferentes y nombres válidamente diferentes»).
#: Two titles with different names are a reading. VRI colophons and closing ordinals are not
#: touched (their collation is not decided). `False`: every witness stays, as on 2026-12-11.
TITLES_BY_LAYOUT = True
NO_TITLE_PRINTED = 'la edición no imprime títulos de sutta en este libro'
#: **On a VRI colophon, only a colophon of the edition** (2026-12-12; D3: colophons are another
#: category): where a window runs past the colophon, the next sutta's title of the edition fell
#: on the VRI's closing word (MN 13 n 142: «niṭṭhitaṃ» against «Cᵉ cūḷadukkhakkhandhasuttaṃ»;
#: AN 4.141 «paṭhamaṃ» against «Cᵉ pabhāsuttaṃ», where the BJT prints no closing ordinal), and
#: body text too (AN 4.148 «aṭṭhamaṃ» against «Cᵉ Eᵉ cattārimāni»). On a colophon or a closing
#: ordinal of the VRI, a reading that is all title or all body text of the edition is set aside; a
#: colophon of the edition, an omission, or a reading without address stay as before. How
#: colophons are collated otherwise is not decided.
TITLE_ON_COLOPHON = 'título de la edición sobre un colofón'
#: the ends of the reasons `title_claim` gives: what they set aside is not published by
#: `unknown` either (the edition has no title or colophon of its own there)
LAYOUT_REASONS = ('cuerpo de texto', 'colofón', TITLE_ON_COLOPHON, NO_TITLE_PRINTED)
#: **Titles, labels and closings are not variants** (Jorge, 2026-12-22: «si», to «no publicar como
#: variante los títulos, rótulos y fórmulas de cierre», after the review of 704 places in
#: research/precision/auto_bounds_revision_filologica.md): what an edition names, heads or closes
#: a unit with is its own practice. A claim is set aside when, the headings of both sides taken
#: away (the VRI's titles, colophons and closing ordinals; the edition's by its layout), what is
#: left reads the same: «kāṇamātusikkhāpadaṃ» against «pācittiya», «paṭhamaṃ» against «samattaṃ»,
#: a title one of the two does not print. A claim with a difference in the text besides stays
#: whole. What is set aside keeps its place in the note, marked, with the form the edition prints
#: (`unknown`: `heading`, `absent-heading`). It replaces, for what is published as a variant, the
#: second half of D1 («dos títulos con nombres distintos se anotan como lectura», 2026-12-12) and
#: `TITLES_AS_READINGS` on titles. `False`: as before.
HEADINGS_NOT_VARIANTS = True
#: the end of the reason given (not in `LAYOUT_REASONS`: the card says `heading`)
HEADING_ONLY = 'solo difieren los títulos, rótulos o cierres'
#: books whose sutta titles an edition does not print, by siglum (D4 measure, 2026-12-12): the
#: PTS opens a sutta with its number alone (MN, AN), with number and reference (Iti), or with
#: nothing (Ud), and closes it with a colophon at most (MN, Nidd I, Thag, Thig, Tha-ap, Thī-ap,
#: Vin). The Mahāsaṅgīti's sutta title is collated since 2026-12-12 (`ms.SUTTA_TITLE_IN`), so it
#: is not in this list.
NO_SUTTA_TITLES = {
    'Ee': ('MN', 'AN', 'Iti', 'Ud', 'Nidd I', 'Thag', 'Thig', 'Tha-ap', 'Thī-ap', 'Vin'),
}


def vri_kind(raw: str, site: int) -> str:
    """What the VRI position is: `title` (a heading `<p>`), `colophon` (`centre`, `<trailer>`)
    or `body`."""
    trailer, i = _around(raw, site)
    if TRAILER_IS_TITLE and trailer:
        return 'colophon'
    m = _P_REND.match(raw, i) if i >= 0 else None
    if not m or m.group(1) not in TITLES:
        return 'body'
    return 'colophon' if m.group(1) == 'centre' else 'title'


_ORDINAL_ONLY = re.compile(r'^(paṭham|dutiy|tatiy|catutth|pañcam|chaṭṭh|sattam|aṭṭham|navam|dasam|'
                           r'ekādasam|dvādasam|terasam|cuddasam|pannarasam|paṇṇarasam|soḷasam)(o|ā|aṃ)$')


def title_claim(note: dict, s: str, t: dict, book: str, lemma: str = None,
                site: str = 'title'):
    """Why witness `s`'s claim `t` on a VRI title (`site` 'title') or colophon ('colophon') is
    set aside, or None when it enters."""
    if _of_the_vri(s) or '-vl' in s or not isinstance(t, dict):
        return None
    if site == 'colophon':
        d = (note.get('direcciones') or {}).get(s)
        if t.get('silencio') or not t.get('lectura') or not (d and d.get('start') and d.get('end')):
            return None
        from foureditions.sources import layout_kinds
        try:
            kind = _fact('clase', (sigla(s), tuple(d['start']), tuple(d['end'])),
                         layout_kinds.reading_kind)
        except Exception:          # an unreadable sheet: the reading stays
            return None
        if kind == 'title':
            return f'{TITULO}: {TITLE_ON_COLOPHON}'
        return f'{TITULO}: cuerpo de texto' if kind == 'body' else None
    if site != 'title':
        return None
    if t.get('silencio'):
        if t.get('silencio') == 'abbr.':
            return None
        books = NO_SUTTA_TITLES.get(sigla(s), ())
        return f'{TITULO}: {NO_TITLE_PRINTED}' if books == '*' or book in books else None
    reading = t.get('lectura') or ''
    if not reading:
        return None
    d = (note.get('direcciones') or {}).get(s)
    kind = None
    if d and d.get('start') and d.get('end'):
        from foureditions.sources import layout_kinds
        try:
            kind = _fact('clase', (sigla(s), tuple(d['start']), tuple(d['end'])),
                         layout_kinds.reading_kind)
        except Exception:          # an unreadable sheet: decide by the words, never guess
            kind = None
    if kind is None:
        return None if title_against_title(lemma or note.get('lema') or '', reading) \
            else f'{TITULO}: cuerpo de texto'
    if kind == 'title':
        # a vagga's heading or its number is not the unit's title (SN 56.11, Kᵉ «dhammacakka-
        # ppavattanavaggo dutiyo» on «dhammacakkappavattanasuttaṃ»: «Kᵉ dutiyo»)
        words = reading.split()
        if words and (all(_ORDINAL_ONLY.match(w) for w in words)
                      or (words[-1].endswith(('vaggo', 'vaggā', 'vagga'))
                          and not (lemma or note.get('lema') or '').endswith(('vaggo', 'vagga')))):
            return f'{TITULO}: {TITLE_ON_COLOPHON}'
        return None
    return f'{TITULO}: {"colofón" if kind == "colophon" else "cuerpo de texto"}'


#: the endings of the words that name, number or close a text, for a reading whose place on the
#: sheet is not known («paṃsukūlasaññakattherassāpadānaṃ samattaṃ», Tha-ap 483, Eᵉ)
_NAMING = re.compile(r'(?:sutt(?:aṃ|a|āni)|vagg[oa]|jātaka(?:ṃ|)|sikkhāpada(?:ṃ|)|[aā]padān(?:aṃ|a)|vimān(?:aṃ|a)|'
                     r'(?:kath|gāth)ā|vatthu|bhāṇavār(?:o|aṃ)|samatt(?:aṃ|o|ā)|niṭṭhit(?:aṃ|o|ā))$')


def _names(word: str) -> bool:
    """Whether a word, by its ending or for being an ordinal, names, numbers or closes a text."""
    w = letters([word])[0].replace('ṁ', 'ṃ')
    return w in _LOOSE_ORDINAL or bool(_NAMING.search(w))


def _kinds_between(sig: str, ref: str, a: int, b):
    """The kinds (`layout_kinds.kinds`) of the words `a` to `b` of a sheet, or None."""
    from foureditions.sources import layout_kinds
    ks = layout_kinds.kinds(sig, ref)
    return None if ks is None or not 1 <= a <= (b or len(ks)) <= len(ks) else tuple(ks[a - 1:b])


def _heading_words(note: dict, s: str, words: list) -> list:
    """Per word of the reading of `s`, whether the edition lays it out as a title or a colophon;
    by the word itself (`_names`) where its address or its sheet is not known word by word. That
    is no risk for the text: the lemma's words it stands for must be headings of the VRI's."""
    d = (note.get('direcciones') or {}).get(s)
    none = [_names(w) for w in words]
    for i in range(len(words) - 2, -1, -1):
        # «sakacittaniyattherassa apadānaṃ samattaṃ» (Tha-ap 63, Sᵉ, Kᵉ)
        none[i] = none[i] or none[i + 1] and bool(re.search(r'ther(?:assa|iyā)$', letters([words[i]])[0]))
    if not (d and d.get('start') and d.get('end')):
        return none
    from foureditions.sources import layout_kinds
    (r1, o1), (r2, o2) = tuple(d['start']), tuple(d['end'])
    got = []
    try:
        for ref, a, b in ([(r1, o1, o2)] if r1 == r2 else [(r1, o1, None), (r2, 1, o2)]):
            ks = _fact('clases', (sigla(s), ref, a, b), _kinds_between)
            if ks is None:
                return none
            got += ks
    except Exception:              # an unreadable sheet: nothing is known of its words
        return none
    if len(set(got)) == 1:
        return [got[0] in ('title', 'colophon')] * len(words)
    return [k in ('title', 'colophon') for k in got] if len(got) == len(words) else none


def heading_need(note: dict, s: str, reading: str, lemma: str):
    """`(i, j)`: the claim of `s` differs from the lemma only in headings if the lemma's words
    outside `i:j` are headings of the VRI; None when it differs in the text too. An omission or a
    reading that is all heading needs the whole lemma to be one: `(n, n)`."""
    # letter by letter, but for the closing nasal: a spelling of the text's («…parāyaṇoti
    # dutiyaṃ», «…parāyanoti dutiyaṃ», SN 48.2) is no difference of headings
    def form(ws):
        out = [w.replace('ṁ', 'ṃ') for w in letters(ws)]
        return ''.join([w[:-1] + 'ṃ' if w.endswith('m') else w for w in out])
    base, words = lemma.split(), (reading or '').split()
    rest = [w for w, h in zip(words, _heading_words(note, s, words)) if not h]
    if not form(rest):
        return len(base), len(base)
    want = form(rest)
    for size in range(len(base), 0, -1):
        for i in range(0, len(base) - size + 1):
            if form(base[i:i + size]) == want:
                # the same words with no heading on either side: another rule's difference
                return None if size == len(base) and len(rest) == len(words) else (i, i + size)
    return None


def _claimed(texts: dict) -> tuple:
    """Every witness of the texts composed for `heading_need`, in their order: the longest."""
    return max(texts, key=len, default=())


def heading_claims(needs: dict, flags: list) -> list:
    """The witnesses of `needs` (`heading_need`) whose lemma words outside theirs are all headings
    (`flags`, one per word of the lemma)."""
    return [s for s, (i, j) in needs.items() if all(flags[:i]) and all(flags[j:])]


def set_aside_editions(note: dict) -> list:
    """The editions (not the VRI's apparatus) whose reading the note set aside (`apartan`); not
    those that read the base there (`PRESENT`): there is nothing of theirs to publish."""
    return [s for s, x in (note.get('apartan') or {}).items()
            if not _of_the_vri(s) and (x or {}).get('por') != PRESENT]

# **Crossed pairs** (Jorge, 2026-10-11: "set them aside"; `informe.md`, §34).
# Collation sometimes divides one variant between crossed adjacent notes for
# one witness: VRI `pana mayaṃ` becomes "Eᵉ mayam" on `pana` and
# "Eᵉ omits" on `mayaṃ`. The witness lacks `pana` and reads `mayam`;
# each note alone is false. Detect when the reading resembles its adjacent
# "omitted" word more than its own lemma, then exclude BOTH.
# Do not uncross them: that would compose an unproduced collation note.
# Counted in XML: 22 pairs; all 8 inspected were genuine cases.
CROSSED_PAIRS = True

# **Exclude Mahāsaṅgīti headings from XML** (2026-10-15). SuttaCentral labels
# sections with uninflected stems (`pūraṇakassapavāda` against VRI `…vādo`)
# and sometimes combines headings: these are editorial labels, not text;
# treating them as heading variants would fill XML with them. PDF still compares all headings.
MS_TITLES = False

# **Form-based exclusion** (Jorge, 2026-10-15: "discard purely phonetic
# differences, not meaningful ones"). Set aside one-word readings differing
# from VRI only by retroflex↔dental or a preconsonantal/final nasal,
# beyond the first three letters (`errata/descarte_muestra.py`),
# with reasons in `REVISION-MANUAL.tsv`. Pair decisions are frozen in
# `revision-pts/descarte-pares.json`: retain forms supported by two or
# more editions, dictionary support exclusive to the witness spelling,
# and differences Jorge judged meaningful. Sample accuracy:
# 85 of 88 pairs. XML only; PDF unchanged. Pairs appearing later and
# absent from the list
# remain included.
DISCARD_BY_FORM = True
#: record spelling when the other three editions agree against the base
#: (Jackson, revised Saṃyutta IV preface, p. xi; Jorge, 2026-10-16)
SPELLING_IF_ALL = True
#: **record the first spelling of each type per witness and book**
#: (Jorge, 2026-10-16, option "b": "a rough picture of the sorts of variants
#: found", Jackson, p. xi): expose each edition's spelling habits
#: (`n` → `ṇ`, `ṭ` → `t`…) without listing every word
FIRST_SPELLING = True
#: include entries whose lemma crosses a paragraph opening in XML
#: (`tex.CROSS_BLOCK`; Jorge, 2026-10-16)
CROSS_BLOCK = True
#: treat doubled consonants and `vya`/`bya` as spelling in XML (Jorge,
#: 2026-10-16, option "c") rather than always pruning (`tex.PRUNE_SPELLING`)
DOUBLE_VYA_SPELLING = True
#: form-rule reasons classed as spelling, not errata or nasals
SPELLING_REASONS = ('los diccionarios solo tienen la grafía de la VRI',
                  'el DPD las da por variantes fonéticas', 'regla de forma, sin preguntar',
                  'Jorge: no cambia el sentido')


def spelling_kind(lemma: str, reading: str) -> str:
    """Spelling-change type between word forms: `n→ṇ`, `ṭ→t`, `ṇ→n + ṃ→m`…
    (changed letters in order)."""
    ops = []
    for op, i1, i2, j1, j2 in sequences.opcodes(lemma, reading):
        if op != 'equal':
            ops.append(f'{lemma[i1:i2] or "∅"}→{reading[j1:j2] or "∅"}')
    return ' + '.join(ops)


def _all_against_the_base(v, reading: str, others: tuple = None) -> bool:
    """Do all the other collated editions (Cᵉ, Eᵉ, Sᵉ, and Kᵉ where the unit
    has it: `others_in_unit`) have the same reading in this entry? PTS joins
    its `-n` and particle through `a_word`."""
    others = others or THE_OTHERS
    vistas = {}
    for s, l in v.readings.items():
        e = sigla(s)
        if e in others and l:
            vistas[e] = a_word(l, e == 'Ee').lower()
    return len(vistas) == len(others) and set(vistas.values()) == {reading.lower()}
DISCARD_PAIRS = project_path('revision-pts', 'descarte-pares.json')


# **Attestation** (Jorge, 2026-10-15: "variants must be attested at least in
# their own corpus"). Exclude one-word readings differing from VRI only in
# vowel length or dental/retroflex when absent elsewhere in their edition:
# require two occurrences, including the note site. Counts are frozen in
# `revision-pts/atestiguacion.json` (`errata/atestiguacion.py`). XML only.
ATTESTATION = True
ATTESTATION_JSON = project_path('revision-pts', 'atestiguacion.json')

# **Visual confusion** (criterion (a); Jorge, 2026-10-18). Exclude an edition's
# reading differing from all four others —and ONLY that pattern— when
# visually similar glyphs in its script explain the difference: VRI Burmese
# or, especially, BJT Sinhala. Jorge supplied a closed pair list;
# exclude particles, monosyllables, omissions, additions and apparatus
# reports from this criterion. Outside 4–1 sites, retain the reading.
# XML only; PDF unchanged.
CONFUSION_VISUAL = True


def _confusion_visual(v, nota: dict):
    """A `fuera` entry for BJT's reading at a 4–1 site differing through a
    Sinhala visual pair; otherwise `None`.

    **Only 4–1** (Jorge, 2026-10-18): one of five principal editions differs
    (one of six where the unit has Kᵉ, DECIDE 2 of PLAN-khmer-fase3.md)
    while the other four agree —three absent from `v.readings` agree with
    the base—. Otherwise leave the reading unchanged. The closed pair set
    lives in `criterio_visual`, including particle and syllable conditions.

    VRI is the collation base: its reading is the lemma and is not excluded
    from a note. Apply the criterion to BJT (`Ce`); do not alter VRI readings
    differing from all four others here.
    """
    principales = {s: l for s, l in v.readings.items()
                   if s in ('Ee', 'Se', 'Ce', 'Ms', 'Ke')}
    if len(principales) != 1:
        return None
    odd, reading = next(iter(principales.items()))
    if odd not in ('Ee', 'Se', 'Ce') or not reading:
        return None
    p = cvis.descarta(v.base, reading, odd)
    if p is None:
        return None
    return (f'confusión visual de la escritura {cvis.HYPHEN[odd]} ({odd}): '
            f'{p[0]}~{p[1]}', '', (nota.get('puntajes') or {}).get(odd), '')


@functools.lru_cache(maxsize=1)
def _unattested() -> dict:
    """`lemma>reading|Eᵉ` → reason for unattested-reading exclusions."""
    if not os.path.exists(ATTESTATION_JSON):
        return {}
    with open(ATTESTATION_JSON, encoding='utf-8') as fh:
        return {k: v['motivo'] for k, v in json.load(fh)['pares'].items()
                if v['decision'] == 'aparta'}


#: PTS particles left separate after final nasals (`sassatasaman ti`,
#: `tadūpiyan ca`): most frequent after GRETIL words ending in n or ñ
#: (`errata/lecturas_imposibles.py`)
PTS_PARTICLES = ('ti', 'nu', 'ca', 'ce', 'cā', 'cāti', 'hi')


def a_word(reading: str, pts: bool) -> str:
    """Reading as ONE word, or '' otherwise (Jorge, 2026-10-15: "missing
    support for -n"). PTS writes final niggahīta as `n`/`ñ`, separating the
    particle (`sassatasaman ti`); VRI joins it (`sassatisamanti`, `tadūpiyañca`).
    PTS only, its notation, and only `PTS_PARTICLES` particles: join using
    VRI's nasal before that consonant (`n` before t/d/n, `ñ` before c/j/h).
    Leave final `-n` without a following particle unchanged."""
    ws = reading.split()
    if len(ws) == 1:
        return ws[0]
    if pts and len(ws) == 2 and ws[1] in PTS_PARTICLES and ws[0][-1:] in ('n', 'ñ', 'm', 'ṃ') \
            and len(ws[0]) > 1:
        nasal = 'ñ' if ws[1][0] in 'cjh' else 'n'
        return ws[0][:-1] + nasal + ws[1]
    return ''


@functools.lru_cache(maxsize=1)
def _discard_pairs() -> dict:
    """`lemma>reading` → reason for excluded pairs."""
    if not os.path.exists(DISCARD_PAIRS):
        return {}
    with open(DISCARD_PAIRS, encoding='utf-8') as fh:
        return {k: v['motivo'] for k, v in json.load(fh)['pares'].items()
                if v['decision'] == 'descarta'}
CROSSED_SIMILARITY = 70      # out of 100


SPLIT_VARIANT = True
_NASAL_ONLY = ('m', 'ṃ', 'n', 'ṅ', 'ñ')


def _letters_only(t: str) -> str:
    return elementary.only_letters(t or '').lower()


def split_suffix(reading: str, lemma: str):
    """The letters a one-word reading adds after its whole one-word lemma (`pānenapi` /
    `pānena` → `pi`), or None: 1 to 8 letters, not a final nasal alone (notation)."""
    if len(lemma.split()) != 1 or len((reading or '').split()) != 1:
        return None
    r, l = _letters_only(reading), _letters_only(lemma)
    if not l or not r.startswith(l) or not 1 <= len(r) - len(l) <= 8:
        return None
    suf = r[len(l):]
    return None if suf in _NASAL_ONLY else suf


def _join_repeated(record: dict, variants: dict, excluded: dict, grafia: dict,
                   sin_siempre, counts: dict, by_claim: tuple) -> None:
    """One note where the Ms note and the others' would stand on the same lemma (2026-12-22).

    The Mahāsaṅgīti is collated apart and joined to the note on its very lemma
    (`collate._junta_ms`). When the others' lemma was longer and what stays of them is trimmed
    to that of Ms (`trimmed_variant`), the XML had two notes on one word: Kv I.76 «dasamavaggo»,
    154 places in the XML of 2026-12-22. Ms goes into the others' note with its reading, score,
    page and address as they are; its own note is dropped. `by_claim`: the maps keyed by
    (note, witness) besides `excluded`."""
    import dataclasses
    notes = {note['_k']: note for note in record['notas']}
    # the place is the note's: `v.position` counts from the paragraph
    alone = {(notes[key]['posicion'], v.base): key for key, (v, *_) in variants.items()
             if key in notes and set(v.readings) == {'Ms'} and not (v.always or v.mark or v.complete
                                                                   or v.abbreviate)}
    if not alone:
        return
    gone = set()
    for key, (v, *rest) in list(variants.items()):
        if key not in notes or 'Ms' in v.readings or 'Ms' in notes[key]['testigos']:
            continue
        kept, front, back = trimmed_variant(without_throughout(v, key, sin_siempre), [
            s for s in v.readings if (key, s) not in excluded] + list(grafia.get(key) or {}))
        ms = alone.get((notes[key]['posicion'] - back, kept.base)) if front or back else None
        if ms is None or ms in gone:
            continue
        w = variants[ms][0]
        lemma = v.base.split()
        # over the whole lemma, so that the trim gives back the reading as it was
        reading = ' '.join(lemma[:front] + w.readings['Ms'].split() + lemma[len(lemma) - back:])
        if trim_words(reading, front, back) != w.readings['Ms']:
            continue
        mine, its = notes[key], notes[ms]
        variants[key] = (dataclasses.replace(
            v, readings={**v.readings, 'Ms': reading},
            page={**(v.page or {}), **(w.page or {})} or None), *rest)
        for field in ('testigos', 'direcciones', 'paginas', 'puntajes'):
            if 'Ms' in (its.get(field) or {}):
                mine[field] = {**(mine.get(field) or {}), 'Ms': its[field]['Ms']}
        for field in ('callan', 'callan_texto', 'paginas_concuerda'):
            if mine.get(field):
                mine[field] = {s: x for s, x in mine[field].items() if s != 'Ms'}
        mine['concuerda'] = [s for s in mine.get('concuerda') or () if s != 'Ms']
        mine['_sin_recortar'] = ('Ms',)
        for claims in (excluded, *by_claim):
            if (ms, 'Ms') in claims:
                claims[key, 'Ms'] = claims.pop((ms, 'Ms'))
        if 'Ms' in (grafia.get(ms) or {}):
            grafia.setdefault(key, {})['Ms'] = grafia.pop(ms)['Ms']
        gone.add(ms)
        del variants[ms]
        counts['Ms: notas unidas a la de las demás, sobre el mismo lema'] = \
            counts.get('Ms: notas unidas a la de las demás, sobre el mismo lema', 0) + 1
    if gone:
        record['notas'] = [note for note in record['notas'] if note['_k'] not in gone]


def _split_variant(record: dict, variants: dict, excluded: dict, disputed: dict, counts: dict):
    """`SPLIT_VARIANT`: set aside a witness's omission of the word after a set-aside reading of
    that witness which is the previous word plus something (`split_suffix`)."""
    base = record.get('lema_base') or []
    starts = {}
    for note in record['notas']:
        starts.setdefault(note['posicion'] - len(note['lema'].split()), []).append(note)
    for a in record['notas']:
        va = variants[a['_k']][0]
        for t, rd in va.readings.items():
            if (a['_k'], t) not in excluded or not rd or _of_the_vri(t) or '-vl' in sigla(t):
                continue
            suf = split_suffix(rd, a['lema'])
            if not suf:
                continue
            for b in starts.get(a['posicion'], []):
                vb = variants[b['_k']][0]
                if t not in vb.readings or vb.readings[t] or vb.silent(t) != 'om.' \
                        or (b['_k'], t) in excluded:
                    continue
                nxt = _letters_only(str(base[b['posicion']])) if b['posicion'] < len(base) else ''
                if nxt and (nxt.startswith(suf) or nxt[1:].startswith(suf)):
                    continue        # a division: the something is the next base word
                    # (`athaññataro`: its first vowel elided)
                excluded[(b['_k'], t)] = (
                    f"variante partida: la lectura «{rd}» de la palabra anterior, apartada, "
                    f"trae en este sitio «{suf}»", '', (b.get('puntajes') or {}).get(t), '')
                disputed.pop((b['_k'], t), None)
                counts['variante partida|omisiones apartadas'] = \
                    counts.get('variante partida|omisiones apartadas', 0) + 1


def crossed(reading: str, lemma: str, neighbor_lemma: str) -> bool:
    """Does this note's reading belong to the adjacent word "omitted" by
    the same witness? Require similarity ≥ `CROSSED_SIMILARITY` and greater
    similarity to that word than its own lemma. Letters only, no spaces or marks."""
    from rapidfuzz import fuzz

    def only(t):
        return elementary.only_letters(t or '').lower()
    r, suyo, ajeno = only(reading), only(lemma), only(neighbor_lemma)
    if not r or not ajeno:
        return False
    pa = fuzz.ratio(r, ajeno)
    return pa >= CROSSED_SIMILARITY and pa > fuzz.ratio(r, suyo)
TITLES = ('subhead', 'centre', 'title', 'chapter', 'nikaya', 'book')
_ORDINALS = ('paṭhama', 'dutiya', 'tatiya', 'catuttha', 'pañcama', 'chaṭṭha',
              'sattama', 'aṭṭhama', 'navama', 'dasama', 'ekādasama', 'dvādasama',
              'terasama', 'cuddasama', 'pannarasama')
_LOOSE_ORDINAL = {o[:-1] + f for o in _ORDINALS for f in ('a', 'o', 'aṃ', 'ā')} \
    | {'pathamo', 'pathamaṃ', 'pathama'}
_TITLE_TAILS = ('suttantaṃ', 'suttaṃ', 'sutta', 'vaggo', 'vagga', 'kathā',
                 'vaṇṇanā', 'niṭṭhitaṃ', 'niṭṭhito', 'paṇṇāsakaṃ', 'paṇṇāsako',
                 'saṃyuttaṃ')
_P_REND = re.compile(r'<p\b[^>]*\brend="([^"]*)"')


def _title_core(t: str) -> str:
    t = ''.join(letters(t.split()))
    for o in sorted(_ORDINALS, key=len, reverse=True):
        if t.startswith(o) and len(t) > len(o) + 3:
            t = t[len(o):]
            break
    for c in _TITLE_TAILS:
        if t.endswith(c) and len(t) > len(c) + 2:
            return t[:-len(c)]
    return t


def title_against_title(lemma: str, reading: str) -> bool:
    """Does the witness have ANOTHER HEADING at this site rather than body
    text? Treat uncertain cases as negative."""
    from rapidfuzz import fuzz
    if not reading or reading.startswith(lemma.strip() + ' '):
        return False                        # silence or addition
    l, r = ''.join(letters(lemma.split())), ''.join(letters(reading.split()))
    if l in _LOOSE_ORDINAL and r in _LOOSE_ORDINAL:
        return True
    n, m = _title_core(lemma), _title_core(reading)
    common = 0
    for a, b in zip(n, m):
        if a != b:
            break
        common += 1
    return common >= 4 or (len(n) >= 4 and fuzz.ratio(n, m) >= 75)


#: **A quarantined unit inside a collated one gets no unit note** (2026-12-10: «No escribir esa
#: cabecera»). The table has rows whose VRI text starts where, or inside where, a collated unit's
#: text is: 20 rows from the PTS numbering alone (`AN 7.22-27` over `AN 7.22`), and others that
#: point to another unit's paragraph (`SN 35.43` at paragraph 43, inside `SN 35.34`, 43-51). Their
#: `status="quarantine"` note fell among the collated unit's entries (23 units, 341 entries in the
#: XML of 2026-12-10), and a reader taking each entry for the unit note before it took them for
#: a quarantined unit's. Such a unit gets no note; the file's report names it. The table is not
#: changed. `True`: the note is written, as before.
OVERLAPPED_QUARANTINE_HEADER = False

#: **The VRI's `<trailer>` is a colophon** (2026-12-10: «Tratar <trailer> como colofón»). Its
#: closing lines (`Vibhaṅgapakaraṇaṃ niṭṭhitaṃ`) do not stand in a `<p>`: the test below found
#: the paragraph BEFORE the trailer and took them for body text (35 notes of the XML of
#: 2026-12-10 inside a `<trailer>`, 32 of them without `part="heading"`).
TRAILER_IS_TITLE = True


_LAST_PLACES = (None, None)


def _around(raw: str, site: int) -> tuple:
    """`(inside a <trailer>?, where the <p> before it opens or -1)` at a file position."""
    global _LAST_PLACES
    if XML_IN_C and _xml_fast is not None and type(raw) is str:
        if _LAST_PLACES[0] is not raw:
            _LAST_PLACES = (raw, _xml_fast.Places(raw))
        return _LAST_PLACES[1].in_trailer(site), _LAST_PLACES[1].paragraph(site)
    t = raw.rfind('<trailer', 0, site)
    return t >= 0 and raw.rfind('</trailer>', 0, site) < t, raw.rfind('<p ', 0, site)


#: **The labels of the Yamaka are headings** (Jorge, 2026-12-26): the VRI closes a group of questions with its
#: name in brackets, `(Ghānāyatanamūlakaṃ)`, at the end of a paragraph of text. Only this form, one word and
#: nothing else in the brackets, and it is only in the Yamaka: elsewhere they have a stop, or say more.
LABELS_ARE_TITLES = True
_LABEL_IN_BRACKETS = re.compile(r'\([^\W\d_]+mūlakaṃ\s*\)')


def _in_label(raw: str, site: int) -> bool:
    i = raw.rfind('(', max(0, site - 80), site)
    m = _LABEL_IN_BRACKETS.match(raw, i) if i >= 0 else None
    return bool(m) and site < m.end()


def _in_title(raw: str, site: int) -> bool:
    """Is the VRI `<p>` containing this file position a heading, or is the position inside a
    `<trailer>` (`TRAILER_IS_TITLE`) or a label in brackets (`LABELS_ARE_TITLES`)?"""
    if LABELS_ARE_TITLES and _in_label(raw, site):
        return True
    trailer, i = _around(raw, site)
    if TRAILER_IS_TITLE and trailer:
        return True
    m = _P_REND.match(raw, i) if i >= 0 else None
    return bool(m) and m.group(1) in TITLES


# **VRI's sutta-closing ordinal** (`…vussatī’’ti. navamaṃ;`) is equivalent
# to its subheadings and treated likewise (Jorge, 2026-10-11; `informe.md`,
# §38). It ends a body paragraph rather than occupying a heading paragraph,
# escaping the rule above: 687 claims had these ordinals as lemmas —375
# "others omit", 223 paired with the witness's next-sutta word
# (`sāvatthiyaṃ`, `evaṃ`), 89 with another form of the same ordinal—.
# Found through comparison with Jackson. Identify by position, not word:
# `dutiyaṃ jhānaṃ` is text.
_CLOSING = re.compile(r'[^\w<]*(?:<pb\b[^>]*>[^\w<]*)*</p>')


def closing_ordinal(raw: str, end: int, lemma: str) -> bool:
    """Is the lemma a VRI sutta-closing ordinal? One ordinal word, followed
    from `fin` by only punctuation through the paragraph end."""
    return ''.join(letters(lemma.split())) in _LOOSE_ORDINAL \
        and len(lemma.split()) == 1 and bool(_CLOSING.match(raw, end))


def visible_lemma(lemma: str) -> str:
    """Prefix a multiword lemma and bracket to an entry: notes follow the
    last word, so this identifies the start. Two words: both; three or
    more: first and last (`ayañhi … aññamaññassa]`). One word needs no
    prefix: it is the preceding word."""
    w = lemma.split()
    if len(w) < 2:
        return ''
    return (' '.join(w) if len(w) == 2 else f'{w[0]} … {w[-1]}') + '] '


# **When the base stands alone** (Jorge, 2026-10-11). Inspired by majority
# text selection in `collatex_critical` (D. Dhaval): our base remains fixed
# as VRI, but majority identifies ITS divergence. If all three other
# editions agree —identical readings or all silent— add `alone="Be"`.
# Only readings, omissions and additions: all three abbreviating full
# VRI text does not constitute a reading. Require all three still
# present in the note: if quality control excluded one,
# make no such claim.
THE_OTHERS = ('Ce', 'Ee', 'Se')


def others_in_unit(collated_sigla) -> tuple:
    """The other editions a rule of «all the others» asks for in a unit
    (DECIDE 2 of PLAN-khmer-fase3.md, Jorge, 2026-11-20: «la primera opción»):
    Cᵉ, Eᵉ, Sᵉ, and Kᵉ when the unit's collation had it (present and not set
    aside by the gate: `cotejados` of the acta). Without a Cambodian text, the
    three as always."""
    return THE_OTHERS + (('Ke',) if 'Ke' in (collated_sigla or ()) else ())


def base_alone(witnesses: dict, others: tuple = None) -> bool:
    """Do all the other editions (`others_in_unit`) agree against VRI?"""
    others = others or THE_OTHERS
    suyo = {}
    for s, t in witnesses.items():
        if sigla(s) in others:
            if t.get('silencio') == 'abbr.' or t.get('completa'):
                return False
            suyo[sigla(s)] = ('lee', (t.get('lectura') or '')) if 'lectura' in t \
                else ('calla', t.get('silencio'))
    return len(suyo) == len(others) and len(set(suyo.values())) == 1


_SIGLA_AHEAD = re.compile(r'^((?:(?:[BCES]ᵉ|Kᵉ|Mᵉ|Ms|[BC][¹²])(?: ᵛ·ˡ·)?\s+)+)(.*)$')
_ALWAYS_TAIL = re.compile(r'(\s+(?:similarly\s+)?throughout(?:,\s*except as noted)?)$')


def with_degrees(text: str, lemma: str) -> str:
    """Inner-note clauses with readings enclosed in `°` (Jorge, 2026-10-16):
    `Ms vigatacchandassa` → `Ms °vigatacchandassa°`; omissions include omitted
    words, `Ms absent °vigatachandassa°`; additions include added words,
    `Sᵉ inserts °ca°`. Keep `throughout` outside the degree signs."""
    out = []
    for cl in text.split('; '):
        m = _SIGLA_AHEAD.match(cl)
        if not m:
            out.append(cl)
            continue
        sigla_, rest = m.group(1), m.group(2)
        mc = _ALWAYS_TAIL.search(rest)
        tail = mc.group(1) if mc else ''
        core = rest[:len(rest) - len(tail)]
        mo = re.fullmatch(r'(omits?|absent)', core)
        mi = re.fullmatch(r'(inserts?) (.+)', core)
        if mo:
            core = f'{mo.group(1)} °{lemma}°'
        elif mi and mi.group(2) != 'pe':
            core = f'{mi.group(1)} °{mi.group(2)}°'
        else:
            core = f'°{core}°'
        out.append(sigla_ + core + tail)
    return '; '.join(out)


_VL_VRI = 'Bᵉ ᵛ·ˡ·'
_ONE_SIGLUM = re.compile(r'(?:[BCES]ᵉ|Kᵉ|Mᵉ|Ms|[BC][¹²])(?: ᵛ·ˡ·)?')


def with_vri_sigla(text: str, nota: dict) -> str:
    """Note text with `Bᵉ ᵛ·ˡ·` replaced by actual supporters' VRI apparatus
    sigla (`VRI_SIGLA`), ordered among the clause's other sigla."""
    from foureditions.rendering import tex as tex
    nuevas = {}
    for s, ss in (nota.get('siglas_vri') or {}).items():
        if s in nota['testigos']:
            nuevas[tex._nasal((nota['testigos'][s].get('lectura') or '').strip())] = ss
    if not nuevas:
        return text
    lemma, separator, body = text.rpartition('] ')
    out = []
    for cl in body.split('; '):
        m = _SIGLA_AHEAD.match(cl)
        if not m or _VL_VRI not in m.group(1):
            out.append(cl)
            continue
        rest = m.group(2)
        reading = _ALWAYS_TAIL.sub('', rest).strip()
        ss = nuevas.get(tex._nasal(reading))
        if ss is None:
            out.append(cl)
            continue
        lista = [x for x in _ONE_SIGLUM.findall(m.group(1)) if x != _VL_VRI] + list(ss)
        lista = sorted(set(lista), key=lambda x: (SIGLA_ORDER.index(x.split()[0])
                                                  if x.split()[0] in SIGLA_ORDER else 99, x))
        if lista:
            out.append(' '.join(lista) + ' ' + rest)
    return (lemma + separator if separator else '') + '; '.join(out)


def concord_refs(nota: dict, pags: dict, nikaya: str = '') -> dict:
    """The witnesses the collation gives as reading the lemma as the base
    (`concuerda`, phase 3 of PLAN-concordancia-con-la-base.md), each with the
    page reference of its edition at this note, in the form `referencia`
    writes it for a cited witness (`{'Ce': {'Ce': '1.136'}, 'Ee': {'Ee': '1.56'}}`):
    for the data sidecar, where `verification/concord.py` reads them. Not XML."""
    out = {}
    for s in nota.get('concuerda') or ():
        fake = {'testigos': {s: {'lectura': nota.get('lema') or ''}},
                'paginas': {s: (nota.get('paginas_concuerda') or {}).get(s)}, 'citas': {}}
        refs = dict(_ATTRIBUTE.findall(referencia(fake, pags, False, nikaya)))
        e = sigla(s)
        # without its page it is still the collation's word (`unknown` names it `base`); the
        # verification skips it (`concord.population`: no reference, no claim) (2026-11-27:
        # 283 Thai witnesses of the Yamaka were left with nothing said)
        out[e] = ({k: v for k, v in refs.items() if k in ('Be', 'Ce', 'Ee', 'Se', 'Ms', 'Ke')}
                  if refs.get(e) else {})
    return out


def stood_by_the_text(note: dict) -> dict:
    """For the data sidecar, the editions whose claim is in the note by `PRINTED_TEXT`."""
    said = [e for e in note.get('impreso') or () if any(sigla(s) == e for s in note.get('testigos') or {})]
    return {'impreso': said} if said else {}


def readings_of(nota: dict) -> dict:
    """COMPLETE readings for every witness in the note, for the data sidecar
    (`informes/notas-del-xml.json`): consumed by `verifica`/`notas_xml`, not XML."""
    out = {}
    for s, t in (nota.get('testigos') or {}).items():
        out[sigla(s)] = {
            'lectura': t.get('lectura') or '',
            'clase': ('silencio' if t.get('silencio') else
                      ('in full' if t.get('completa') else 'lectura')),
            'aparato': '-vl' in s,
        }
    # VRI apparatus reports also use supporters' sigla (`C¹`, `Kᵉ`…),
    # as written in `agree3`/`agree2` (`verifica.concordant`): the tipitaka.app reader
    # joining these keys could not find `Be-vl` (2026-10-28). Omit sigla supporting
    # two different readings in one note: their referent would be ambiguous.
    por_sigla, doubles = {}, set()
    for s, ss in (nota.get('siglas_vri') or {}).items():
        if s not in (nota.get('testigos') or {}):
            continue
        for g in ss:
            if g in por_sigla and por_sigla[g]['lectura'] != out[sigla(s)]['lectura']:
                doubles.add(g)
            por_sigla.setdefault(g, {**out[sigla(s)], 'de': sigla(s)})
    for g, x in por_sigla.items():
        if g not in doubles and g not in out:
            out[g] = x
    return out


#: **PTS readings as printed** (2026-10-31; XML only, like all apparatus policy).
#: Comparison removes marks (`pali_norm.for_comparison`: `tath’ eva` → `tath eva`,
#: `suci-bhūtena` → `sucibhūtena`); notes formerly printed those unprinted forms:
#: `Eᵉ ssa`, `Eᵉ ten`, `Eᵉ kho haṃ`. Seek the reading on its cited page,
#: preserving marks (`pts.text(..., signos=True)`), and print its actual form:
#: `Eᵉ kho ’haṃ`, `Eᵉ jānāti ti ’ssa`, retaining compound hyphens (Jorge, 2026-10-31:
#: "internal ones are fine"). Search words or joined letters (collation may join/split
#: differently from the base, and its sandhi splitter restores elided vowels:
#: `kho 'haṃ` → `kho ahaṃ`, `collate._by_sandhi`) on the cited page, then neighboring
#: pages if absent. Apply only to PTS-only clauses, complete nonelided readings,
#: and identically printed occurrences; otherwise retain the previous form.
#: `<rdg reading>`, `proved` and verification retain comparison forms.
PRINTED_FORM = True

#: **An empty reading is an omission** (2026-12-10). A witness whose reading the record keeps
#: as an empty text prints `omits` in the note, like every omission, but its `<rdg>` said
#: `reading=""` (3 in the XML of 2026-12-10: DN 23 n 343 Sᵉ, SN 53.45-54 n 5 Mᵉ, Vv 74 n 3 Mᵉ)
#: where the other 28,746 say `silence="omits"`. `False`: it is written as they are.
EMPTY_READING_IS_READING = False

#: **Word address and raw form in the XML** (phase B of
#: PLAN-direccion-por-palabra.md; Jorge, 2026-11-12). `<rdg at="…"
#: at-check="literal|division" raw="…">`, only for readings whose address
#: the collation checked against the sheet (`collate._addresses`): `literal`
#: (the sheet has the same words) or `division` (the same letters, divided
#: otherwise). `transformed` and readings without provenance are counted
#: in the collation report and get no attribute. Silences get none
#: (DECIDE 2). `raw` is the sheet's unnormalized tokens at the address, from
#: each module's own raw text (`raw_map`), only when every word maps to one
#: token. Only the XML; the PDF does not change.
WORD_ADDRESS = True
ADDRESS_CHECKS_WRITTEN = ('literal', 'division')


def address_text(start: tuple, end: tuple) -> str:
    """`mn-1:136#4`, `mn-1:136#4-6`, `mn-1:136#30..mn-1:138#2`."""
    (r1, o1), (r2, o2) = start, end
    if r1 == r2:
        return f'{r1}#{o1}' if o1 == o2 else f'{r1}#{o1}-{o2}'
    return f'{r1}#{o1}..{r2}#{o2}'


def full_attributes(t: dict) -> dict:
    """The attributes of a passage written out where the base abbreviates, from a witness's claim:
    `full` (`true`, or `partial` with a mark of the edition's own further on) and, where they are
    known, `full-words`, `full-from` and `full-to` (docs/PLAN-peyyalas-ce.md, 3b), the pages as
    `at` writes them."""
    out, extent = {'full': 'partial' if t.get('parcial') else 'true'}, t.get('extension') or {}
    for key in ('words', 'from', 'to'):
        if extent.get(key):
            out[f'full-{key}'] = str(extent[key])
    return out


def _raw_at(sig: str, start: tuple, end: tuple):
    try:
        from foureditions.sources import raw_map
        return raw_map.raw_span(sig, start, end)
    except Exception:          # a module that cannot read the sheet: no `raw`, never a guess
        return None


def word_address_attrs(nota: dict, s: str) -> dict:
    """The `at`, `at-check` and `raw` attributes of witness `s`'s reading, or
    `{}` when the collation did not check the address (see `WORD_ADDRESS`)."""
    d = (nota.get('direcciones') or {}).get(s)
    if not d or d.get('check') not in ADDRESS_CHECKS_WRITTEN:
        return {}
    start, end = tuple(d['start']), tuple(d['end'])
    out = {'at': address_text(start, end), 'at-check': d['check']}
    raw = _fact('literal', (sigla(s), start, end), _raw_at)
    if raw:
        out['raw'] = raw
    return out
_PRINTED_WORD = re.compile(r"’?[^\W\d_](?:[^\W\d_]|’|-(?=[^\W\d_]))*")


@functools.lru_cache(maxsize=4096)
def _printed_words(libro: str, pag: int, neighboring: int = 0) -> tuple:
    """(comparison letters, printed form) for each word of PTS page `pag`
    and `vecinas` pages on either side."""
    from foureditions.sources import pts as pts
    from foureditions.rendering import tex as tex
    try:
        t = pts.text(libro, max(1, pag - neighboring), pag + neighboring, signs=True)
    except Exception:
        return ()
    out = []
    t = t.lower()
    for m in _PRINTED_WORD.finditer(t):
        w = m.group(0)
        # a word wrapped in hyphens is the edition's abbreviation mark
        # (Oldenberg's `--pa--`), not a printed word (PLAN-auditoria-tipitaka-app F1)
        if t[max(0, m.start() - 1):m.start()] == '-' and t[m.end():m.end() + 1] == '-':
            continue
        c = tex._nasal(_letters_only(w))
        if c:
            out.append((c, tex._nasal(w)))
    return tuple(out)


def _letters_only(w: str) -> str:
    from foureditions.alignment import pali_norm as pn
    return re.sub(r'[^\w]|\d|_', '', pn.for_comparison(w))


def pts_printed_form(reading: str, cita: str) -> str | None:
    """`_pts_printed_form`, read once per execution (`_Facts`)."""
    return _fact('impresa', (reading, cita), _pts_printed_form)


def _pts_printed_form(reading: str, cita: str) -> str | None:
    """PTS reading as printed on page `cita` (`MN I 469`), or None if identical
    to comparison form or not found unambiguously."""
    from foureditions.rendering import tex as tex
    m = re.match(r'^(.*\S)\s+(\d+)$', cita or '')
    ws = [tex._nasal(_letters_only(w)) for w in (reading or '').lower().split()]
    ws = [w for w in ws if w]
    if not m or not ws:
        return None
    for neighboring in (0, 1):
        form = _printed_in(_printed_words(m.group(1), int(m.group(2)), neighboring), ws)
        if form is not False:
            return form if form != ' '.join(ws) else None
    return None


def _printed_in(pals: tuple, wants: list):
    """Printed form of `quiere` in `pals`: None if ambiguous, False if absent."""
    vistas = set()
    # same words
    for i in range(len(pals) - len(wants) + 1):
        if [c for c, _ in pals[i:i + len(wants)]] == wants:
            vistas.add(' '.join(d for _, d in pals[i:i + len(wants)]))
    if not vistas:
        # same letters with different division, or elided vowel at the printed
        # apostrophe (`kho ’haṃ` for collation `kho ahaṃ`)
        juntas = {''.join(wants)}
        elididas = _with_elision(wants) - juntas
        for n in range(1, len(wants) + 3):
            for i in range(len(pals) - n + 1):
                span = pals[i:i + n]
                letters = ''.join(c for c, _ in span)
                if letters in juntas or (letters in elididas and any('’' in d for _, d in span)):
                    vistas.add(' '.join(d for _, d in span))
    if not vistas:
        return False
    return vistas.pop() if len(vistas) == 1 else None


_VOWEL = set('aāiīuūeo')


def _with_elision(ws: list) -> set:
    """Joined `ws` words, eliding a final or initial vowel at a junction."""
    forms = {ws[0]}
    for w in ws[1:]:
        nuevas = set()
        for f in forms:
            if f[-1:] in _VOWEL:
                nuevas.add(f[:-1] + w)
            if w[:1] in _VOWEL:
                nuevas.add(f + w[1:])
        forms = nuevas
    return forms


def _printed_chunk(elided: str, impresa: str) -> str | None:
    """Abbreviated XML reading (`-sampanno`, `suci-`, `-ana-`; `tex.elide_xml`)
    with marks present inside that printed fragment, or None. Single word only."""
    if ' ' in elided.strip('-') or not elided.strip('-') or '-' not in (elided[0], elided[-1]):
        return None
    core = elided.strip('-')
    position = [i for i, c in enumerate(impresa) if c.isalpha()]
    letters = ''.join(impresa[i] for i in position)
    if ' ' in impresa:
        return None
    if elided.startswith('-') and not elided.endswith('-'):
        k = len(letters) - len(core) if letters.endswith(core) else -1
    elif elided.endswith('-') and not elided.startswith('-'):
        k = 0 if letters.startswith(core) else -1
    else:
        k = letters.find(core) if letters.count(core) == 1 else -1
    if k < 0:
        return None
    chunk = impresa[position[k]:position[k + len(core) - 1] + 1]
    if chunk == core:
        return None
    return ('-' if elided.startswith('-') else '') + chunk + ('-' if elided.endswith('-') else '')


def with_printed_form(text: str, nota: dict) -> str:
    """Note text with the PTS reading as printed (`PRINTED_FORM`)."""
    from foureditions.rendering import tex as tex
    if not PRINTED_FORM:
        return text
    changes = {}
    for s, t in (nota.get('testigos') or {}).items():
        if sigla(s) != 'Ee' or not t.get('lectura'):
            continue
        f = pts_printed_form(t['lectura'], (nota.get('paginas') or {}).get(s))
        if f:
            changes[tex._nasal(t['lectura'].strip())] = f
    if not changes:
        return text
    lemma, separator, body = text.rpartition('] ')
    out = []
    for cl in body.split('; '):
        m = _SIGLA_AHEAD.match(cl)
        if m and m.group(1).split() == ['Eᵉ']:
            tail = _ALWAYS_TAIL.search(m.group(2))
            lect = m.group(2)[:tail.start()] if tail else m.group(2)
            f = changes.get(tex._nasal(lect.strip()))
            if not f and len(changes) == 1:
                f = _printed_chunk(lect.strip(), next(iter(changes.values())))
            if f:
                cl = m.group(1) + f + (tail.group(1) if tail else '')
        out.append(cl)
    return (lemma + separator if separator else '') + '; '.join(out)


#: **A reading over a mark of the witness is written with the mark, as `…pe…`** (Jorge,
#: 2026-11-22: «es mejor estandarizar los peyyalas …pe… en estos casos»;
#: docs/planes/PLAN-consulta-informe.md, phase 3, defect B). When a witness's reading spans an
#: abbreviation mark of its sheet (`dutiyampi kho -…pe…- tatiyampi`, `na -…pe…- tabbo`), the
#: collation, which works without marks, gave it as running text (`dutiyampi kho tatiyampi`, `na
#: tabbo`). The visible clause now carries `…pe…` where the sheet prints the mark, found by the
#: reading's word address (`at-check="literal"` only); a mark at the edge of the span is not
#: written. `<rdg reading>` keeps the comparison form, so verification does not change. Only the
#: XML.
MARKED_READING = True
_MARK_WORD = re.compile(r'…|--pa--|^-?(?:pe|la|pa)-?$')
_VISIBLE_SIGLUM = {'Ce': ('Cᵉ',), 'Ee': ('Eᵉ',), 'Se': ('Sᵉ',), 'Ke': ('Kᵉ',),
                   'Ms': ('Ms', 'Mᵉ')}     # `Mᵉ` is written after this step (`SIGLA_MS_XML`)
_ADDITION = re.compile(r'^(inserts? )(.*)$')


def _letters(t: str, fold: bool = False) -> str:
    t = unicodedata.normalize('NFC', t).lower()
    out = ''.join(ch for ch in t if unicodedata.category(ch)[0] in 'LM'
                  and unicodedata.category(ch) != 'Lm')
    return re.sub('[ṃṅṁ]', 'm', out) if fold else out


def _span_words(sig: str, start: tuple, end: tuple):
    """The sheet words of an address (`raw_map.sheet`, the collation's numbering), or None."""
    from foureditions.sources import raw_map
    (r1, o1), (r2, o2) = start, end
    a = raw_map.sheet(sig, r1)
    if a is None:
        return None
    if r1 == r2:
        return a[0][o1 - 1:o2] if o1 <= o2 else None
    b = raw_map.sheet(sig, r2)
    return None if b is None else a[0][o1 - 1:] + b[0][:o2]


def mark_offsets(nota: dict, s: str):
    """`(letters before each inner mark, letters of the span without marks)` of witness `s`'s
    reading, or None when its address spans no mark of the sheet (see `MARKED_READING`)."""
    d = (nota.get('direcciones') or {}).get(s)
    if not d or d.get('check') != 'literal':
        return None
    return _fact('marcas', (sigla(s), tuple(d['start']), tuple(d['end'])), _mark_offsets_at)


def _mark_offsets_at(sig: str, start: tuple, end: tuple):
    """`mark_offsets` at an address of the sheet."""
    try:
        words = _span_words(sig, start, end)
    except Exception:              # a module that cannot read the sheet: nothing is written
        return None
    if not words or not any(_MARK_WORD.search(w) for w in words):
        return None
    offsets, n, plain = [], 0, []
    for w in words:
        if _MARK_WORD.search(w):
            offsets.append(n)
        else:
            n += len(_letters(w))
            plain.append(w)
    offsets = tuple(sorted({o for o in offsets if 0 < o < n}))
    return (offsets, _letters(' '.join(plain), fold=True)) if offsets else None


def with_marks(reading: str, offsets: tuple) -> str:
    """`reading` with ` …pe… ` after the given numbers of letters."""
    out, n, todo = [], 0, list(offsets)
    if todo and todo[0] == 0:
        out.append('…pe… ')
        todo.pop(0)
    for ch in reading:
        if todo and n == todo[0] and _letters(ch):
            out.append(' …pe… ')
            todo.pop(0)
        out.append(ch)
        n += len(_letters(ch))
    return re.sub(r'\s+', ' ', ''.join(out)).strip()


def with_marked_readings(text: str, nota: dict) -> str:
    """Note text with each witness's reading over a mark of its sheet written with `…pe…`; a clause
    shared by witnesses that differ in this is split, in the order of its sigla."""
    if not MARKED_READING:
        return text
    marks = {}
    for s, t in (nota.get('testigos') or {}).items():
        if t.get('lectura') and sigla(s) in _VISIBLE_SIGLUM:
            m = mark_offsets(nota, s)
            if m:
                for v in _VISIBLE_SIGLUM[sigla(s)]:
                    marks[v] = m
    if not marks:
        return text
    lemma, separator, body = text.rpartition('] ')
    out = []
    for cl in body.split('; '):
        m = _SIGLA_AHEAD.match(cl)
        if not m or not any(x in marks for x in m.group(1).split()):
            out.append(cl)
            continue
        tail = _ALWAYS_TAIL.search(m.group(2))
        lect = m.group(2)[:tail.start()] if tail else m.group(2)
        # an addition shows only what is added, the tail of the witness's reading: the marks
        # inside it, or right before it (between the lemma and what is added), are written
        add = _ADDITION.match(lect)
        verb, shown = (add.group(1), add.group(2)) if add else ('', lect)
        groups = {}                      # visible form → sigla, in order
        for x in m.group(1).split():
            form = shown
            if x in marks:
                offsets, whole = marks[x]
                k = _letters(shown, fold=True)
                if not add and k == whole:
                    form = with_marks(shown, offsets)
                elif add and k and whole.endswith(k):
                    head = len(whole) - len(k)
                    inner = tuple(o - head for o in offsets if o >= head)
                    if inner:
                        form = with_marks(shown, inner)
            groups.setdefault(form, []).append(x)
        out.extend(' '.join(sg) + ' ' + (('inserts ' if len(sg) == 1 else 'insert ') if verb else '')
                   + form
                   + (tail.group(1) if tail else '')
                   for form, sg in groups.items())
    return (lemma + separator if separator else '') + '; '.join(out)


def entry_note(n: int, nota: dict, text: str, pags: dict,
                 mark: bool = False, tras: str = '', parte: str = '',
                 con_lema: bool = True, inside: list = (),
                 nikaya: str = '') -> str:
    """An entry note. With `mark`, an `inserts …pe…` note containing only
    abbreviating witnesses, placed after word `tras` —before the lemma,
    where the witness mark occurs—, without a lemma since the abbreviation's
    extent is unspecified. Without `mark`, all other claims follow the lemma."""
    lect = []
    text = with_marked_readings(with_printed_form(with_vri_sigla(text, nota), nota), nota)
    if not mark and con_lema:
        text = visible_lemma(nota['lema']) + text
    for s_ in inside:
        text += '; ' + with_degrees(with_vri_sigla(s_['texto'], s_['nota']), s_['nota']['lema'])
    for s, t in sorted(nota['testigos'].items(), key=lambda x: sigla(x[0])):
        if _of_the_vri(s) or (t.get('silencio') == 'abbr.') != mark:
            continue
        attribute = {'wit': sigla(s)}
        if 'lectura' in t and (EMPTY_READING_IS_READING or (t.get('lectura') or '').strip()):
            attribute['reading'] = (t.get('lectura') or '')
        elif 'lectura' in t:
            attribute['silence'] = 'absent'
        else:
            attribute['silence'] = {'om.': 'absent', 'abbr.': 'absent'}.get(
                t.get('silencio'), t.get('silencio', ''))
        if t.get('completa'):
            attribute.update(full_attributes(t))
        citation = (nota.get('citas') or {}).get(s)
        if citation:
            attribute['source'] = citation
        if WORD_ADDRESS and 'reading' in attribute:
            attribute.update(word_address_attrs(nota, s))
        lect.append('<rdg' + ''.join(f' {k}={quoteattr(v)}' for k, v in attribute.items()) + '/>')
    # COMPLETE readings for every witness, including those absent from
    # visible note text: text contains elided forms for viewers,
    # `<rdg reading>` complete forms for `verifica` comparison.
    for s, t in sorted(nota['testigos'].items(), key=lambda x: sigla(x[0])):
        if 'lectura' not in t:
            continue
        ya = f'wit={quoteattr(sigla(s))}' in ' '.join(lect)
        if ya:
            continue
        if not EMPTY_READING_IS_READING and not (t['lectura'] or '').strip():
            lect.append(f'<rdg wit={quoteattr(sigla(s))} silence="absent"/>')
            continue
        # a passage written out keeps saying so here (AN 4.273, 2026-12-24): without `full`, the
        # `inserts …pe…` half of a note gave it as an ordinary reading
        full = ''.join(f' {k}={quoteattr(v)}' for k, v in full_attributes(t).items()) if t.get('completa') else ''
        lect.append(f'<rdg wit={quoteattr(sigla(s))} reading={quoteattr(t["lectura"] or "")}{full}/>')
    location = ''.join(f' page-{e}={quoteattr(pags[e])}' for e in 'MVPT' if e in pags)
    if mark:
        where = (f'after={quoteattr(tras)} '
                 f'base-position="{nota["posicion"] - len(nota["lema"].split())}"')
    else:
        where = f'lemma={quoteattr(nota["lema"])} base-position="{nota["posicion"]}"'
    qs = [q for x in [nota] + [s_['nota'] for s_ in inside]
          for s, q in (x.get('puntajes') or {}).items()
          if s in x['testigos'] and not _of_the_vri(s)
          and (x['testigos'][s].get('silencio') == 'abbr.') == mark]
    reliability = f' q="{min(qs):.2f}"' if qs else ''
    de = f' part="{parte}"' if parte else ''
    if not mark and base_alone(nota['testigos'], nota.get('_otras')):
        de += ' alone="Be"'
    legacy = sorted({g for x in [nota] + [s_['nota'] for s_ in inside]
                     for s, ss in (x.get('siglas_vri') or {}).items()
                     if s in x['testigos'] for g in ss}, key=SIGLA_ORDER.index)
    if not mark and legacy:
        de += f' legacy="{" ".join(legacy)}"'
    excepto = sorted(sigla(s) for s in nota.get('excepto') or ()
                     if s in nota['testigos'] and not _of_the_vri(s)
                     and (nota['testigos'][s].get('silencio') == 'abbr.') == mark)
    if excepto:
        de += f' except="{" ".join(excepto)}"'
    # **Forms declared beforehand** (Jorge, 2026-12-08: «como variantes comunes, pre-declaradas»):
    # the editions whose reading entered by its form (`NIDANA_FORMS`: the opening «Sāvatthinidānaṃ»
    # as each edition writes it), not by double or triple concordance. Without this mark the note
    # cited them and nothing told a reader why they stand without `agree2`/`agree3`.
    declared = sorted(sigla(s) for s in nota['testigos']
                      if NIDANA_FORMS and not _of_the_vri(s) and _nidana_form(nota, s))
    if not mark and declared:
        de += f' declared="{" ".join(declared)}"'
    where_ = nota
    if inside:
        # references for every cited edition, including nested notes
        where_ = {**nota}
        for k_ in ('testigos', 'paginas', 'citas', 'direcciones'):
            where_[k_] = {}
            for x in [s_['nota'] for s_ in inside] + [nota]:
                where_[k_].update(x.get(k_) or {})
    return (f'<note type="collation" n="{n}"{reliability}{de}'
            f'{with_six(referencia(where_, pags, mark, nikaya), nota, nikaya)}>'
            f'{escape(MS_XML_SIGLUM.sub("Mᵉ", text))}<app {where}{location}>' + ''.join(lect)
            + '</app></note>')


#: **Write Mahāsaṅgīti as `Mᵉ` in visible XML note text** (Jorge, 2026-10-30:
#: "Mahāsaṅgīti siglum should be Mᵉ", "XML", "visible text only"). Only there:
#: attributes retain `Ms` (`Ms="mn1:3.2"`, `proved="… Ms"`, `<rdg wit="Ms">`);
#: `tex.py` PDF, review pages and all earlier composition retain `Ms`.
#: XML text readers accept both (`notas_xml`, `verifica`, `visor`). In
#: `siglas.py` grammar, `M` is the Mon region and `ᵉ` its national edition.
MS_XML_SIGLUM = re.compile(r'(?<!\w)Ms(?!\w)')


# VRI <pb> pagination by edition: its own (V), PTS (P), Thai (T).
# No BJT pagination is supplied.
_PAGE_OF = {'Be': 'V', 'Ee': 'P', 'Se': 'T'}


def _vp(p: str) -> str:
    """`1.0056` → `1.56`."""
    return f'{p.split(".", 1)[0]}.{int(p.split(".", 1)[1])}' if p and '.' in p else ''


def bjt_group(file: str) -> str:
    """BJT file group sharing pagination: nikāya (`mn-1-2` → `mn`), with
    Sutta Nipāta separate from the remaining Khuddaka (`kn-snp-3` → `kn-snp`)."""
    return ('kn-snp' if file.startswith('kn-snp') else 'kn-ap' if file.startswith('kn-ap') else file if file in ('kn-dhp', 'kn-khp', 'kn-ud', 'kn-iti', 'kn-vv', 'kn-pv', 'kn-bv', 'kn-cp')
            else 'kn-jat' if file.startswith('kn-jat')
            else 'kn-ps' if file.startswith('kn-ps')
            else 'kn-nett' if file.startswith('kn-nett')
            else 'kn-petk' if file.startswith('kn-petk')
            else 'kn-mn' if file.startswith('kn-mn') else 'kn-nc' if file.startswith('kn-nc')
            # Thag (`kn-thag`, `kn-thag-11`, one printed volume) and Thig (`kn-thig`):
            # until 2026-10-31 both fell under volumeless `kn`, omitting `Ce=` and
            # `Ce-facs` from notes (`PLAN-kn-alineacion.md`, phase 3)
            else 'kn-thag' if file.startswith('kn-thag')
            else 'kn-thig' if file.startswith('kn-thig')
            # Abhidhamma (2026-11-01): one group per book (`ap-kvu-11` → `ap-kvu`)
            else '-'.join(file.split('-')[:2]) if file.startswith('ap-')
            else file.split('-')[0])


def bjt_volumes() -> dict:
    """A copy of `_bjt_volumes()`, computed once per process (2026-11-22: verification called
    it per page; each call listed the BJT corpus 22 times and opened its books)."""
    return dict(_bjt_volumes())


@functools.lru_cache(maxsize=1)
def _bjt_volumes() -> dict:
    return kept_in_run('tomos-bjt', _bjt_volumes_read)


def _bjt_volumes_read() -> dict:
    """Printed volume for each BJT file (`an-3-2` → 1). Files subdivide volumes;
    Aṅguttara filenames instead identify nipātas. Count pagination restarts
    among each nikāya's ordered files: DN, MN, SN, AN yield 3 · 3 · 6 · 6
    (Saṃyutta's sixth is the second part of volume 5)."""
    from foureditions.sources import bjt as bjt
    out = {}
    for nik in ('dn', 'mn', 'sn', 'an', 'kn-snp', 'kn-khp', 'kn-dhp', 'kn-ud', 'kn-iti', 'kn-vv', 'kn-pv', 'kn-bv', 'kn-cp', 'kn-jat', 'kn-ap', 'kn-mn', 'kn-nc', 'kn-ps', 'kn-nett', 'kn-petk', 'kn-thag', 'kn-thig'):
        vol, end = 0, None
        for n in sorted((x for x in bjt._names() if bjt_group(x) == nik),
                        key=lambda x: [int(y) for y in x.split('-')[1:] if y.isdigit()]):
            b = bjt.book(n)
            if end is None or b.first_page < end:
                vol += 1
            end = b.last_page
            out[n] = vol
    # **Vinaya** (2026-11-01): 24 `vp-*` files span nine printed volumes; pagination cannot
    # identify them (Mahāvagga volumes 4 and 5 share continuous pagination). Use tipitaka.lk
    # scan `bookId` (`escaneos.json`): 1 Pārājika, 2–3 Pācittiya, 4–5 Mahāvagga,
    # 6–7 Cullavagga, 8–9 Parivāra, making `Ce="5.756"` unambiguous within Vinaya.
    with open(project_path('escaneos.json'), encoding='utf-8') as fh:
        rules = json.load(fh)['bjt']
    for n in bjt._names():
        if n.startswith('vp-') and n in rules:
            out[n] = rules[n]['bookId']
    # **Abhidhamma** (2026-11-01): likewise use scan `bookId`; volume is its ordinal
    # within the book (Kathāvatthu `bookId` 48–50 means volumes 1–3), since pagination
    # restarts inconsistently (Paṭṭhāna runs continuously from 1 to 1661 across three
    # volumes). Dhātukathā and Puggalapaññatti share a volume (`bookId` 51).
    ids = {}
    for n in bjt._names():
        if n.startswith('ap-') and n in rules:
            ids.setdefault(bjt_group(n), set()).add(rules[n]['bookId'])
    for n in bjt._names():
        if n.startswith('ap-') and n in rules:
            out[n] = sorted(ids[bjt_group(n)]).index(rules[n]['bookId']) + 1
    return out


_VOL_BJT = {}


def ke_page(cita) -> str:
    """`volume.page` of a Cambodian sheet reference (`Kh 15:221` → `15.221`),
    or None when the page is unknown (`Kh 15:?`)."""
    m = _KE_SHEET.fullmatch(cita or '')
    return f'{int(m.group(1))}.{int(m.group(2))}' if m else None


def ke_printed(value: str) -> bool:
    """Does the Cambodian edition print the number of page `vol.page`?"""
    from foureditions.sources import ke
    return ke.printed_page('Kh ' + value.replace('.', ':', 1))


def bjt_page(cita: str) -> str:
    """`mn-1-2:156` → `1.156`: printed BJT volume and page."""
    if not _VOL_BJT:
        _VOL_BJT.update(bjt_volumes())
    file, _, pag = (cita or '').rpartition(':')
    return f'{_VOL_BJT[file]}.{int(pag)}' if file in _VOL_BJT and pag.isdigit() \
        else ''


_CE_FILES = None


def _ce_files() -> list:
    from foureditions.sources import bjt as bjt
    out = []
    for a, v in bjt_volumes().items():
        b = bjt.book(a)
        out.append((bjt_group(a), v, b.first_page, b.last_page, a))
    return out


def file_for_ce(nikaya: str, ref: str) -> str:
    """BJT `1.136` → corpus file (`mn-1`), or `''`.

    XML notes cite volume.page without a file; resolve using `bjt`
    pagination, building the map once per process.
    """
    global _CE_FILES
    if _CE_FILES is None:
        _CE_FILES = kept_in_run('hojas-bjt', _ce_files)
    try:
        vol, pag = (int(x) for x in (ref or '').split('.'))
    except (TypeError, ValueError):
        return ''
    g = {'Snp': 'kn-snp', 'Khp': 'kn-khp', 'Dhp': 'kn-dhp', 'Ud': 'kn-ud', 'Iti': 'kn-iti', 'Vv': 'kn-vv', 'Pv': 'kn-pv', 'Bv': 'kn-bv', 'Cp': 'kn-cp', 'Ja': 'kn-jat', 'Nidd I': 'kn-mn', 'Nidd II': 'kn-nc', 'Tha-ap': 'kn-ap', 'Ps': 'kn-ps', 'Nett': 'kn-nett', 'Peṭ': 'kn-petk', 'Thag': 'kn-thag', 'Thig': 'kn-thig', 'Vin': 'vp', 'Dhs': 'ap-dhs', 'Vibh': 'ap-vbh', 'Dhātuk': 'ap-dhk', 'Pp': 'ap-pug', 'Kv': 'ap-kvu', 'Yam': 'ap-yam', 'Paṭṭh': 'ap-pat'}.get(nikaya, nikaya.lower())
    for gr, v, start, end, a in _CE_FILES:
        if gr == g and v == vol and start <= pag <= end:
            return a
    return ''


@functools.lru_cache(maxsize=None)
def _scan_missing(key: str) -> bool:
    """The manifest declares no scan for this page: the scanned book is another
    edition or the page is a declared gap (`faltan`). (Vv and Pv have had a scan of
    their edition since 2026-11-29.) No key is written
    there; the page citation (`Ee=`) stays (PLAN-auditoria-tipitaka-app, F2)."""
    return facsimile.state(key)['estado'] == 'falta'


def facsimile_attribute(nikaya: str, ee: str = '', ce: str = '') -> dict:
    """A note's `Ee-facs`/`Ce-facs` keys at writing time."""
    out = {}
    if ee:
        key = facsimile.citation_pts_key(nikaya, ee)
        if key and not _scan_missing(key):
            out['Ee-facs'] = key
    if ce:
        if ':' in ce:
            file, _, pag = ce.rpartition(':')
            if file and pag.isdigit():
                try:
                    out['Ce-facs'] = facsimile.bjt_key(file, int(pag))
                except facsimile.FacsimileKeyError:
                    pass
        else:
            file = file_for_ce(nikaya, ce)
            if file:
                try:
                    out['Ce-facs'] = facsimile.bjt_key(file, int(ce.rpartition('.')[2]))
                except (ValueError, facsimile.FacsimileKeyError):
                    pass
    return out


#: **Books whose VRI P marks differ from the pagination of collated PTS text**
#: (2026-10-29, Jorge: "Ee= from collation"): Cariyāpiṭaka VRI marks pp. 73–102
#: but GRETIL (Jayawickrama 1974) runs 1–37; mark-based `Ee=` cited nonexistent pages,
#: causing exclusion of all 203 PTS claims ("no page"). Obtain `Ee=` from collation,
#: like `Ce=`: the GRETIL page supplying the word.
#: **Jātaka likewise** (2026-10-29): VRI has no P marks in 547 jātakas (measured across
#: 6,369 verses matched with PTS). Read PTS by verse, each with GRETIL volume and
#: page (`emparejar_ja.piezas_pts`, citation `Ja IV 123`).
#: **Dhammapada likewise** (2026-12-26): the VRI marks the edition of 1914, and the text collated and the scan
#: are of that of 1995. The verification opened another page and found 218 of the 248 readings of Eᵉ nowhere.
EE_FROM_COLLATION = ('Cp', 'Ja', 'Bv', 'Yam', 'Dhp')   # Yamaka (2026-11-01): VRI has no P marks
_EE_ROMAN_NUMERAL = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6}


def referencia(nota: dict, pags: dict, mark: bool = False, nikaya: str = '') -> str:
    """Minimal page-locating references for each cited edition:
    `Be="1.77" Ce="1.136" Ee="1.56" Se="1.105"`, edition = volume.page.
    Always include VRI and every entry witness. Volumes are edition-specific
    within the nikāya (Ee 1 of Majjhima = M I).

    Be, Ee and Se come from VRI <pb> marks at that point. VRI supplies no
    BJT pages: obtain Ce from collation, tracing each Sinhala word to its
    source page (`collate.witness_pages`), or, for apparatus reports,
    from the apparatus citation."""
    eds = {'Be': None}
    for s, t in nota['testigos'].items():
        if _of_the_vri(s) or (t.get('silencio') == 'abbr.') != mark:
            continue
        e = sigla(s).split('-')[0]
        if e == 'Ce':
            citation = (nota.get('citas') or {}).get(s) if '-vl' in s else \
                (nota.get('paginas') or {}).get(s)
            eds.setdefault('Ce', bjt_page(citation))
            eds['Ce'] = eds['Ce'] or bjt_page(citation)
        elif e == 'Ee' and nikaya in EE_FROM_COLLATION and '-vl' not in s:
            # `Cp 12` (one volume: 0) or `Ja IV 123` (Roman volume numeral)
            m = re.search(r'(?:\b([IVX]+)\s+)?(\d+)$', (nota.get('paginas') or {}).get(s) or '')
            if not eds.get('Ee'):
                eds['Ee'] = f'{_EE_ROMAN_NUMERAL.get(m.group(1), 0)}.{int(m.group(2))}' if m else None
        elif e == 'Ke':
            # Cambodian page from the collation (`15:221`, volume:page), as Ce:
            # the VRI carries no Cambodian page marks (PLAN-khmer-fase3.md, phase 3)
            if not eds.get('Ke'):
                eds['Ke'] = ke_page((nota.get('paginas') or {}).get(s))
        elif e == 'Ms':
            # Mahāsaṅgīti segment citation (`dn2:13.3`) supplied by collation
            segment = (nota.get('paginas') or {}).get(s)
            if segment:
                eds['Ms'] = segment
        elif e in _PAGE_OF:
            eds.setdefault(e, None)
    # Eᵉ sends the reader elsewhere for this passage («repeat from Vol. I p. 163 … to p. 167»):
    # its page here is the one that prints the instruction, the scan the reader is shown
    if 'Ee' in (nota.get('pasaje_remitido') or ()):
        eds.setdefault('Ee', None)
    vals = {}
    for e in sorted(eds):
        if e in ('Ce', 'Ms', 'Ke') or (e == 'Ee' and nikaya in EE_FROM_COLLATION):
            v = eds[e]
        else:
            p = pags.get(_PAGE_OF[e]) or ''
            v = f'{p.split(".", 1)[0]}.{int(p.split(".", 1)[1])}' if '.' in p else ''
        if v:
            vals[e] = v
    out = ''.join(f' {e}="{v}"' for e, v in vals.items())
    if vals.get('Ke') and not ke_printed(vals['Ke']):
        # the edition does not print that page's number: the Camboya
        # project inferred it from the neighbouring ones
        out += ' Ke-page="inferred"'
    out += ''.join(f' {k}="{v}"'
                   for k, v in facsimile_attribute(nikaya, vals.get('Ee', ''),
                                        vals.get('Ce', '')).items())
    return out


#: **The six editions in every note, each with its page** (Jorge, 2026-12-11: «debe haber 6 en
#: cada tag, y esas 6 deben llevar su referencia para encontrar el scan»; «si el texto no está, no
#: puedes ponerlo. se pone, pero como ausente»). `referencia` writes the page of the editions the
#: note cites; the others are added after them, each from the first of:
#:   page     its page at this very note: the VRI's marks (Bᵉ, Eᵉ, Sᵉ), or the page the collation
#:            gave it here (agreeing with the base, set aside, or silent with a page);
#:   nearest  the page of the nearest note of the same unit that has one (only an edition the
#:            unit collates);
#:   unit     the page where the unit starts in that edition, from the unit table;
#:   absent   the edition does not contain the text (the table's `…:ausente`), or no page is known.
#: `ref-from` names each added edition with where its page came from: `Ce:nearest Ms:unit`. What
#: reads a note's pages to verify a claim (`xml_notes`, `dop_marks`) skips those: the verification
#: sees the pages it saw before. Eᵉ and Cᵉ take their scan key (`Ee-facs`, `Ce-facs`) as always.
#: Mᵉ has no printed scan: its reference is its SuttaCentral segment, or the sutta's id. `False`:
#: as before.
SIX_REFERENCES = True
SIX = ('Be', 'Ce', 'Ee', 'Ke', 'Ms', 'Se')
_TABLE_KEY = {'Ee': 'pts', 'Se': 'se', 'Ke': 'ke', 'Ce': 'bjt', 'Ms': 'sc'}
_ROMAN = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7}


def table_reference(u: dict, e: str) -> str:
    """Where unit `u` starts in edition `e`, as the note writes that edition's page (`1.136`, a
    SuttaCentral id for Mᵉ); `absent` when the table says the edition lacks it; '' unknown."""
    key = _TABLE_KEY[e]
    if f'{key}:ausente' in (u.get('flags') or []):
        return 'absent'
    x = u.get(key) or {}
    if e == 'Ms':
        return x.get('id') or ''
    if e == 'Ce':
        return bjt_page(f"{x.get('file')}:{x.get('page')}") if x.get('file') and x.get('page') else ''
    ref = x.get('ref') or ''
    if e == 'Ke':
        m = re.search(r'\(Kh\)\s*(\d+)\s+(\d+)', ref)
        return f'{int(m.group(1))}.{int(m.group(2))}' if m else ''
    m = re.search(r'\b([ivxIVX]+)\s+(\d+)', ref)
    if m and m.group(1).lower() in _ROMAN:
        return f'{_ROMAN[m.group(1).lower()]}.{int(m.group(2))}'
    m = re.search(r'\b(\d+)\b', ref) if e == 'Ee' else None
    return f'0.{int(m.group(1))}' if m else ''


def own_references(note: dict, pags: dict, nikaya: str) -> dict:
    """The page each edition has at this note itself (`SIX_REFERENCES`: «page»)."""
    out = {}
    for e, mark_ in (('Be', 'V'), ('Ee', 'P'), ('Se', 'T')):
        if e == 'Ee' and nikaya in EE_FROM_COLLATION:
            continue
        v = _vp(pags.get(mark_) or '')
        if v:
            out[e] = v
    pages = {}
    for s, x in (note.get('apartan') or {}).items():
        d = (x or {}).get('direccion') or {}
        if d.get('start') and not _of_the_vri(s):
            pages[s] = d['start'][0]
    for key in ('paginas_concuerda', 'paginas'):
        pages.update({s: v for s, v in (note.get(key) or {}).items() if v and not _of_the_vri(s)})
    if pages:
        fake = {'testigos': {s: {'lectura': '-'} for s in pages}, 'paginas': pages, 'citas': {}}
        got = dict(_ATTRIBUTE.findall(referencia(fake, pags, False, nikaya)))
        for e in ('Ce', 'Ke', 'Ms', 'Ee'):
            if got.get(e) and e not in out:
                out[e] = got[e]
    return out


def six_references(u: dict, ap: dict, notes: list, mapa: dict, flow: list, nikaya: str) -> dict:
    """`{note key: ({edition: page}, {edition: where from})}` of a unit's notes
    (`SIX_REFERENCES`)."""
    import bisect
    collated_here = {sigla(s).split('-')[0] for s in ap['acta'].get('cotejados') or []}
    own = []
    for note in notes:
        k = mapa.get(note['posicion'] - 1)
        if k is not None:
            own.append((note['posicion'], note['_k'], own_references(note, flow[k][3], nikaya)))
    by_ed = {}
    for pos, _, refs in own:
        for e, v in refs.items():
            by_ed.setdefault(e, []).append((pos, v))
    for e in by_ed:
        by_ed[e].sort(key=lambda x: x[0])
    table = {e: table_reference(u, e) for e in SIX if e != 'Be'}
    out = {}
    for pos, key, refs in own:
        vals, src = dict(refs), {}
        for e in SIX:
            if e in vals:
                continue
            got = None
            if e in collated_here and e in by_ed:
                xs = by_ed[e]
                i = bisect.bisect_left([x[0] for x in xs], pos)
                cand = [xs[j] for j in (i - 1, i) if 0 <= j < len(xs)]
                if cand:
                    got = min(cand, key=lambda x: abs(x[0] - pos))[1]
            if got:
                vals[e], src[e] = got, 'nearest'
            elif table.get(e) and table[e] != 'absent':
                vals[e], src[e] = table[e], 'unit'
            else:
                vals[e], src[e] = 'absent', 'absent'
        out[key] = (vals, src)
    return out


def with_six(refs: str, nota: dict, nikaya: str) -> str:
    """`referencia`'s attributes with the editions it did not write (`SIX_REFERENCES`)."""
    six = nota.get('_seis')
    if not SIX_REFERENCES or not six:
        return refs
    vals, src = six
    have = set(_ATTRIBUTE_NAME.findall(refs))
    added = {e: vals[e] for e in SIX if e not in have and vals.get(e)}
    if not added:
        return refs
    out = refs + ''.join(f' {e}={quoteattr(v)}' for e, v in added.items())
    facs = facsimile_attribute(nikaya, added.get('Ee', '') if added.get('Ee') != 'absent' else '',
                               added.get('Ce', '') if added.get('Ce') != 'absent' else '')
    out += ''.join(f' {k}={quoteattr(v)}' for k, v in facs.items() if f' {k}="' not in refs)
    return out + ' ref-from="' + ' '.join(f'{e}:{src.get(e, "page")}' for e in added) + '"'


def sc_by_paragraph(u: dict) -> str:
    """Supply a missing SuttaCentral id from the UNIQUE other row with the
    same VRI paragraph and an id, or ''.

    Keep three numbering schemes distinct (Jorge, 2026-10-15: "VRI and
    SuttaCentral numbering differ… do not confuse or mix notations"):
    project `unit` follows the Thai index; VRI cites file and PARAGRAPH
    (`Be`), not sutta number; SuttaCentral uses `sc`. SN 35's project
    "SN 35.35" is Upassaṭṭhasutta, VRI "10. Upassaṭṭhasuttaṃ" at paragraph
    52, SuttaCentral sn35.52. Its row lacks `sc`, while "SN 35.52" has it
    with the same paragraph (incorrectly joined to another Thai-index sutta,
    hence quarantined). This id identifies the collated text, so supply it;
    if multiple rows qualify, supply none."""
    cst = u.get('cst') or {}
    if not cst.get('paragraph'):
        return ''
    ids = {(x.get('sc') or {}).get('id') for x in co._units()
           if x['id'] != u['id'] and (x.get('cst') or {}).get('file') == cst.get('file')
           and (x.get('cst') or {}).get('paragraph') == cst['paragraph']} - {None, ''}
    return ids.pop() if len(ids) == 1 else ''


def unit_note(u: dict, state: str, entries: int = 0) -> str:
    attribute = {'unit': u['id']}
    cst = u.get('cst') or {}
    if cst:
        attribute['Be'] = f"{cst.get('file')}:{cst.get('paragraph')}"
        for ed, name in (('myanmar', 'M'), ('vri', 'V'), ('pts', 'P'), ('thai', 'T')):
            p = (cst.get('pages') or {}).get(ed)
            if p:
                attribute[f'Be-page-{name}'] = f"{p['volume']}.{p['page']}"
    se, pts, bjt = u.get('se') or {}, u.get('pts') or {}, u.get('bjt') or {}
    if se:
        attribute['Se'] = f"{se.get('file')}:{se.get('lines')}" + (
            f" {se['ref']}" if se.get('ref') else '')
    if pts.get('ref'):
        attribute['Ee'] = pts['ref']
    ke = u.get('ke') or {}
    if co.KE_WITNESS and ke.get('lines'):
        # the Cambodian locus as the Thai one: file:lines and the citation
        attribute['Ke'] = f"{ke.get('file')}:{ke.get('lines')}" + (
            f" {ke['ref']}" if ke.get('ref') else '')
    if bjt:
        attribute['Ce'] = f"{bjt.get('file')}:{bjt.get('page')}"
    if attribute.get('Ee') or attribute.get('Ce'):
        book = u['book'] if u.get('book') in ('Nidd I', 'Nidd II') else u['id'].split()[0]
        attribute.update(facsimile_attribute(book, attribute.get('Ee', ''), attribute.get('Ce', '')))
    if (u.get('sc') or {}).get('id'):
        attribute['sc'] = u['sc']['id']
    elif sc_by_paragraph(u):
        attribute['sc'] = sc_by_paragraph(u)
    text = (f'{u["id"]}: {entries} entries' if state == 'collated'
             else f'{u["id"]}: not collated ({state})')
    return (f'<note type="collation-unit" status={quoteattr(state)}'
            + ''.join(f' {k}={quoteattr(str(v))}' for k, v in attribute.items())
            + f'>{escape(text)}</note>')


# ─────────────────────────────────────────────── which copy each siglum comes from
#: **Each siglum names its copy** (Jorge, 2026-11-14: «declara en el XML de qué
#: copia sale cada sigla»). In textual criticism an apparatus states what each
#: witness was collated from; here every witness is a digital copy of a printed
#: edition (a *descriptus* of it), so the note says which copy, at which version,
#: and which of this project's correction layers were read with it.
SOURCES = True
#: book of the unit → the volumes of `gretil.FILES` its PTS text comes from
_PTS_VOLUMES = {'DN': 'DN', 'MN': 'MN', 'SN': 'SN', 'AN': 'AN', 'Snp': 'Sn', 'Thag': 'Th & Th',
                'Thig': 'Th & Th', 'Dhp': 'Dhp', 'Khp': 'Khp', 'Ud': 'Ud', 'Iti': 'It', 'Vv': 'Vv',
                'Pv': 'Pv', 'Ja': 'Ja', 'Nidd I': 'Nidd I', 'Nidd II': 'Nidd II', 'Ps': 'Patis',
                'Tha-ap': 'Ap', 'Thī-ap': 'Ap', 'Bv': 'Bv', 'Cp': 'Cp', 'Mil': 'Mil', 'Vin': 'Vin',
                'Dhs': 'Dhs', 'Vibh': 'Vibh', 'Dhātuk': 'Dhātuk', 'Pp': 'Pp', 'Kv': 'Kv',
                'Yam': 'Yam', 'Paṭṭh': ('Dukap', 'Tikap')}


def _first_line(path: str) -> str:
    try:
        with open(path, encoding='utf-8') as fh:
            return fh.readline().strip()
    except OSError:
        return ''


@functools.lru_cache(maxsize=1)
def _versions() -> dict:
    """Version of each copy, read from where the project records it."""
    import subprocess
    out = {}
    try:
        out['vri'] = subprocess.run(['git', '-C', os.path.join(workspace_root(), 'fuentes', 'vri'), 'rev-parse', 'HEAD'],
                                    capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        out['vri'] = _first_line(os.path.join(workspace_root(), 'data', 'support', 'vri-commit.txt'))
    out['bjt'] = _first_line(project_path('bjt-roman', 'ORIGEN.txt'))
    try:
        with open(project_path('ms-pli', 'LEEME.md'), encoding='utf-8') as fh:
            m = re.search(r'commit `([0-9a-f]{40})`', fh.read())
        out['ms'] = m.group(1) if m else ''
    except OSError:
        out['ms'] = ''
    return out


def _rel(path: str) -> str:
    return os.path.relpath(path, workspace_root())


def _book(u: dict) -> str:
    return u['book'] if u.get('book') in ('Nidd I', 'Nidd II') else u['id'].split()[0]


def sources_note(file: str, units: list, with_ms: bool = False) -> str:
    """`<note type="collation-sources">`: the copy each siglum of this file was
    collated from.  Only the witnesses some unit of the file has."""
    from foureditions.sources import bjt as _bjt, gretil as _gretil, se as _se, transcriptions as _tr
    v = _versions()
    books = list(dict.fromkeys(_book(u) for u in units))
    attribute = {'Be': ('VRI (Chaṭṭha Saṅgāyana), github.com/VipassanaTech/tipitaka-xml, '
                        f'romn/{os.path.basename(_source(file))}'
                        + (f', commit {v["vri"]}' if v['vri'] else ''))}
    se_files = sorted({(u.get('se') or {}).get('file') for u in units} - {None, ''})
    if se_files:
        attribute['Se'] = ('Syāmaraṭṭha (Thai Royal edition), digital text of '
                           'github.com/jorgecaa/tipitaka.rte, Canonical/ (BUDSIR extraction '
                           'with that repository\'s correction pipeline), copy versioned in '
                           'this project (' + _rel(project_path('Canonical')) + '): '
                           + ', '.join(se_files)
                           + (f"; read with this project's corrections against the scans ({_rel(_se.CORRECTIONS)})"
                              if any(int(f.split('-')[0]) in _se.corrections() for f in se_files) else ''))
    pts_files, transcribed = [], []
    for b in books:
        want = _PTS_VOLUMES.get(b)
        if b in _tr.WITH_DRAFT or b in getattr(_gretil, 'TRANSCRIBED', ()):
            transcribed.append(b)
            continue
        if not want:
            continue
        want = want if isinstance(want, tuple) else (want,)
        for vol, path in _gretil.FILES.items():
            if any(vol == w or vol.startswith(w + ' ') for w in want):
                pts_files += [os.path.basename(x) + '.htm' for x in path.split('+')]
    if pts_files or transcribed:
        parts = []
        if pts_files:
            parts.append('PTS printed edition, text of GRETIL (© Pali Text Society and '
                         'Dhammakaya Foundation, 2015; digital input by the Dhammakaya '
                         'Foundation, 1989-1996; CC BY-SA 4.0): '
                         + ', '.join(dict.fromkeys(pts_files))
                         + '; read with this project\'s corrections against the scans ('
                         + ', '.join(_rel(x) for x in (_gretil.CORRECTIONS, _gretil.CHARACTER_LAYER))
                         + ')')
        for b in transcribed:
            parts.append(f'PTS printed edition of {b}, transcription of the scan made in this '
                         f'project (editorial/pts/transcripciones/); pages not yet reviewed '
                         f'by hand also enter')
        attribute['Ee'] = '; '.join(parts)
    ce_files = sorted({(u.get('bjt') or {}).get('file') for u in units} - {None, ''})
    if ce_files:
        layers = [_rel(x) for x in (
            _bjt.LAYER, _bjt.DHP_LAYER, _bjt.DN_LAYER, _bjt.MN_LAYER, _bjt.SENT_LAYER,
            _bjt.MN_ALONE_LAYER, _bjt.AN_ALONE_LAYER, _bjt.KN_ALONE_LAYER, _bjt.SN_ALONE_LAYER,
            _bjt.KN2_ALONE_LAYER, _bjt.VIN_ALONE_LAYER, _bjt.ABH_ALONE_LAYER)]
        attribute['Ce'] = ('Buddha Jayanti Tripiṭaka (BJT), text of '
                           + (v['bjt'] or 'github.com/pathnirvana/tipitaka.lk, public/static/text')
                           + '; romanised with pali-converter 1.2.0; read with this project\'s '
                           'corrections against the scans (' + ', '.join(layers)
                           + '): ' + ', '.join(ce_files))
    ke_files = sorted({(u.get('ke') or {}).get('file') for u in units} - {None, ''})
    if co.KE_WITNESS and ke_files:
        attribute['Ke'] = ('Cambodian edition (Kambūja), digital text extracted without OCR '
                           'from the born-digital PDFs of the edition by the project «Edición '
                           'de Camboya (Pali-Camboyano)» (canon manifest 1.5), exported to '
                           'text and versioned in this project ('
                           + _rel(project_path('khmer', 'Canonical')) + '): '
                           + ', '.join(ke_files))
    if with_ms:
        attribute['Ms'] = ('Mahāsaṅgīti, SuttaCentral bilara-data, root/pli/ms (CC0)'
                           + (f', commit {v["ms"]}' if v['ms'] else '')
                           + '; written Mᵉ in the visible text')
    return ('<note type="collation-sources"'
            + ''.join(f' {k}={quoteattr(str(x))}' for k, x in attribute.items())
            + '>sources of the sigla</note>')


# ─────────────────────────────────────────────── placement verification
def verifica(text: str) -> tuple:
    """Read composed XML and check that each entry note immediately follows
    its lemma's final word (both in collation form), or, for `inserts …pe…`,
    the word preceding the witness's mark. This detects what exact original
    recovery cannot: well-formed notes attached to wrong words. Return
    (checked, [failures])."""
    import html
    failures, total, ultima, en_nota, ours, before, n = [], 0, None, 0, False, None, None
    # Read tag-split words jointly (`<hi>visattika</hi>nti`, Niddesas), like
    # `place` (`_joined`): `cola` is the preceding fragment. When collation
    # splits them (`<hi>iccā</hi>ti` = `iccā ti`, s0516m), the lemma ends at
    # the final fragment alone, also valid (`sola`, `antes_sola`).
    tail, alone, before_alone = '', None, None
    for m in _LABEL.finditer(text):
        s = m.group(0)
        if s.startswith('<'):
            if s.startswith('<note'):
                tail = ''
                if not s.endswith('/>'):
                    en_nota += 1
                if s.startswith('<note type="collation" '):
                    ours, before, before_alone = True, ultima, alone
                    n = _NUMBER_OF.search(s).group(1)
            elif s.startswith('</note'):
                en_nota -= 1
                if en_nota == 0:
                    ours = False
            elif ours and s.startswith('<app '):
                lemma = elementary.unescape(
                    _LEMMA_OF.search(s).group(1))
                total += 1
                if co.canonical_sandhi(lemma.split()[-1]) not in (co.canonical_sandhi(before or ''),
                                                                co.canonical_sandhi(before_alone or '')):
                    failures.append((n, lemma, before))
            continue
        if en_nota:
            continue
        for w in _RAW_WORD.finditer(s):
            cruda = (tail + w.group(0)) if w.start() == 0 else w.group(0)
            cs = co._for_collation(pn.normalize(cruda, 'vri')).split()
            if cs:
                ultima = cs[-1]
                ss = co._for_collation(pn.normalize(w.group(0), 'vri')).split()
                alone = ss[-1] if ss else ultima
        tail = (cruda if s and not s[-1].isspace() else '')
    return total, failures


# ─────────────────────────────────────────────── one file
def units_of(file: str) -> list:
    """A VRI file's units, **in VRI order**, without duplicates.

    Thī table order follows Thai numbering rather than paragraphs (12.1
    jumps to 12.2, skipping 13.1); unsorted spans consume another unit's
    text. Exclude six duplicates here, whose canonical rows already supply
    the text; retain them in the table.
    """
    out, vistas = [], set()
    for u in co._units():
        if (u.get('cst') or {}).get('file') != file or u.get('book') not in NIKAYAS:
            continue
        if any(str(f).startswith('duplicada:') for f in (u.get('flags') or [])):
            continue
        c = u.get('cst') or {}
        key = (c.get('file'), c.get('paragraph'))
        if u.get('book') in PARAGRAPH_BY_VAGGA:
            key += (co._hint(c),)
        if key in vistas:
            continue
        vistas.add(key)
        out.append(u)

    def n(x):
        p = (x.get('cst') or {}).get('paragraph') or '0'
        try:
            return int(str(p).split('-')[0].split('.')[0])
        except ValueError:
            return 0

    if out and out[0].get('book') in PARAGRAPH_BY_VAGGA:
        out.sort(key=_position_in_file)
    else:
        out.sort(key=n)
    # a unit of the file before that ends in this one (Paṭṭh IV.1) opens it
    beyond = own_path.continues_in(file)
    return [{**u, 'cst': {'file': file, 'paragraph': '0'}} for u in co._units() if u['id'] in beyond] + out \
        if beyond else out


#: **Books restarting paragraph numbering per vagga** (2026-10-26): Thera-apadāna
#: repeats each number in every vagga; identify rows by paragraph **and Burmese
#: page** (`collate._hint`, like `vri.paragraph`). Order by file position,
#: not number. Previously, 347 of 563 rows were incorrectly treated as duplicates
#: and lost.
PARAGRAPH_BY_VAGGA = ('Tha-ap', 'Thī-ap', 'Nidd II', 'Cp', 'Ja', 'Bv', 'Ps', 'Mil', 'Vin',
                     'Dhs', 'Vibh', 'Dhātuk', 'Kv', 'Yam', 'Paṭṭh')   # Cūḷaniddesa repeats 161 numbers;
#: Cariyāpiṭaka repeats 122 of 356 (2026-10-29); Jātaka restarts per nipāta (`s0513m:1` is Ja 1 and Ja 151);
#: Buddhavaṃsa per chapter (all 29 rows use `s0511m:1`); Paṭisambhidāmagga per vagga (plus mātikā);
#: Milindapañha per vagga (2026-10-30);
#: Vinaya (2026-11-01) passage `0` (opening formula "ime kho panāyasmanto…") occurs once
#: per section within a file; Abhidhamma (2026-11-01) has `vri.PART_BY_TITLE` passage `0`,
#: with Paṭṭhāna numbering restarting per paccaya


def _position_in_file(u: dict) -> int:
    c = u.get('cst') or {}
    return _position_of(c.get('file'), c.get('paragraph'), co._hint(c))


@functools.lru_cache(maxsize=None)
def _position_of(file: str, paragraph, page) -> int:
    from foureditions.sources import vri as vri
    p = vri.paragraph(file, paragraph, page=page, rango=True)
    if p is None:
        return 10 ** 9
    for k, q in enumerate(vri.paragraphs(file)):
        if q is p:
            return k
    return 10 ** 9


def _start_of(flow: list, ki: int, raw: str) -> int:
    """Raw XML start of collation word `ki`: start of its raw word, or end
    of the preceding word if both share a raw word (hyphenated compound),
    skipping nonletters (quotes, hyphens)."""
    start = flow[ki][1]
    if ki > 0 and flow[ki - 1][1] == start:
        start = flow[ki - 1][2]
    while start < flow[ki][2] and not raw[start].isalnum():
        start += 1
    return start


def _balanced(chunk: str) -> bool:
    """Does this fragment balance its tags without closing any external tag?"""
    deep = 0
    for e in re.findall(r'<[^>]+>', chunk):
        if e.endswith('/>') or e.startswith(('<?', '<!')):
            continue
        deep += -1 if e.startswith('</') else 1
        if deep < 0:
            return False
    return deep == 0


def _lemmas_that_fit(lemmas: list, raw: str) -> list:
    if XML_IN_C and _xml_fast is not None and type(raw) is str:
        return _xml_fast.lemmas_that_fit(lemmas if type(lemmas) is list else list(lemmas), raw)
    return _lemmas_that_fit_py(lemmas, raw)


def _lemmas_that_fit_py(lemmas: list, raw: str) -> list:
    """Lemmas wrappable without breaking XML: each fragment balances tags
    and is disjoint from or nested with every previously accepted lemma."""
    out = []
    for x in lemmas:
        a, b = x['ini'], x['fin']
        if a is None or a >= b or not _balanced(raw[a:b]):
            continue
        if all(b <= m['ini'] or a >= m['fin'] or (a <= m['ini'] and m['fin'] <= b)
               or (m['ini'] <= a and b <= m['fin']) for m in out):
            out.append(x)
    return out


def _source(file: str) -> str:
    """VRI file: `<file>.mul.xml`, except Peṭakopadesa and Milindapañha,
    named `.nrf.xml` by VRI. Published files always use `<file>.mul.xml`
    with identical content (Jorge, 2026-10-30)."""
    for ext in ('.mul.xml', '.nrf.xml'):
        path = os.path.join(SOURCE, file + ext)
        if os.path.exists(path):
            return path
    return os.path.join(SOURCE, file + '.mul.xml')


def make_file(file: str, only: tuple = None, facts: dict = None) -> dict:
    source = _source(file)
    with open(source, encoding='utf-16', newline='') as fh:
        raw = fh.read()
    flow = walk(raw, file=file)
    nikaya = facsimile.file_nikaya(file)
    U = co._units()
    if '<seg' in raw:
        raise RuntimeError(f'{file}: la VRI trae <seg>; quitar los nuestros ya no '
                           'devolvería el original')
    seen_spelling = set()            # (witness, change type) already recorded in this book
    insertions, lemmas, report = [], [], {'archivo': file, 'cotejadas': 0, 'cuarentena': 0,
                                        'sin_situar': [], 'entradas': 0}
    desde = 0
    quarantined, collated_spans = [], []    # `OVERLAPPED_QUARANTINE_HEADER`

    def _rows_of(note: dict, k: int) -> list:
        """The rows of `REVISION-MANUAL.tsv` for what was set aside in `note` (placed at flow
        word `k`): the claims were made against the collation's lemma, before `TRIM_LEMMA`
        narrowed it to what stays."""
        lema_c = note.get('_lema_cotejo', note['lema'])
        pos_c = note.get('_posicion_cotejo', note['posicion'])
        pages_k = flow[k][3]
        return [{'unidad': u['id'], 'archivo': file, 'nota': '',
                 'pagina_vri': _vp(pages_k.get('V')),
                 'antes': ' '.join(base[max(0, pos_c - len(lema_c.split()) - 4):
                                        pos_c - len(lema_c.split())]),
                 'lema': lema_c,
                 'clase': (note.get('clases') or {}).get(x['testigo'], ''), **x}
                for x in (ap.get('revision') or {}).get('apartadas', {}).get(note['_k'], ())]

    for u in units_of(file):
        if only and u['id'] not in only:
            continue
        quarantine = co.in_quarantine(u)
        ap = None
        if not quarantine:
            ap = facts.get(u['id']) if facts is not None else aparato(u['id'])
        state = 'quarantine' if quarantine else ('error' if ap is None else 'collated')
        if state != 'collated':
            i = co.locate(U, u['id'])
            base = _fact('base', (u['id'],), lambda _: co._for_collation(co.texts(U, i).get('vri') or '')).split()
        else:
            ap, elsewhere = own_path.part_of(ap, u['id'], file)
            base = ap['acta']['lema_base']
        mapa = place(flow, base, desde, raw)
        if mapa is None:
            mapa = place(flow, base, 0, raw)
        if mapa is None or 0 not in mapa:
            report['sin_situar'].append(u['id'])
            continue
        start = mapa[0]
        desde = start + 1
        # the first word's FINAL fragment: `place` maps word 0 to its first one (the unit
        # starts there), but a note follows the whole word (`<hi>Hetupaccayo</hi>ti`,
        # Paṭṭh I.2, 2026-12-11: a note on it fell before `ti` and failed `verifica`)
        end0 = start
        while raw and end0 + 1 < len(flow) and flow[end0 + 1][1] != flow[end0][1] \
                and _LABELS_ONLY.fullmatch(raw[flow[end0][2]:flow[end0 + 1][1]] or ''):
            end0 += 1
        if state != 'collated':
            if quarantine and not OVERLAPPED_QUARANTINE_HEADER:
                quarantined.append((len(insertions), flow[start][1], u['id']))
            insertions.append((flow[start][1], unit_note(u, state)))
            report['cuarentena' if quarantine else 'error'] = \
                report.get('cuarentena' if quarantine else 'error', 0) + 1
            continue
        collated_spans.append((flow[start][1], flow[max(mapa.values())][2]))
        notes = sorted(ap['acta']['notas'], key=_note_order)
        six = six_references(u, ap, notes, mapa, flow, nikaya) if SIX_REFERENCES else {}
        if six:
            notes = [{**x, '_seis': six[x['_k']]} if x['_k'] in six else x for x in notes]
        inside = {}         # (position, lemma) of outer note → inner notes
        cabecera = len(insertions)
        insertions.append(None)
        placed = elsewhere               # a unit of two files numbers its notes on
        for note in notes:
            k = mapa.get(note['posicion'] - 1)
            if note['posicion'] == 1:
                k = end0
            if k is None:
                report['notas sin palabra en el XML'] = \
                    report.get('notas sin palabra en el XML', 0) + 1
                continue
            pe, rest = ap['entradas'].get(note['_k'], (None, None))
            # include excluded spelling if first of its type in the book
            enters_g = []
            for sg, (s_, tp) in ((ap.get('grafia') or {}).get(note['_k']) or {}).items():
                # initially include ALL, solely to let verification establish
                # which are demonstrated; from the second round (`VERDAD`),
                # include the first of each type among claims not excluded as unproved.
                # Otherwise the chain advanced one per type per round and five rounds
                # were insufficient (2026-10-16: 78 unproved).
                if not VERDAD or (sg, tp) not in seen_spelling:
                    seen_spelling.add((sg, tp))
                    enters_g.append(s_)
            if enters_g:
                alt = (ap.get('con_grafia') or {}).get(note['_k']) or {}
                new = alt.get(enters_g[0]) if len(enters_g) == 1 else alt.get('*')
                if new is not None:
                    rest = new
                    # witness returns to the note with its reading (for page resolution)
                    note = {**note, 'testigos': {**note['testigos'], **{
                        s_: (note.get('grafia_testigos') or {})[s_] for s_ in enters_g
                        if s_ in (note.get('grafia_testigos') or {})}}}
                    report['grafía|entra: la primera de su tipo en el libro'] = \
                        report.get('grafía|entra: la primera de su tipo en el libro', 0) + len(enters_g)
                    for x in (ap.get('revision') or {}).get('apartadas', {}).get(note['_k'], ()):
                        if any(sigla(s_) == x['testigo'] for s_ in enters_g):
                            x['estado'] = 'se queda'
                            x['motivo'] = ('grafía: la primera de su tipo en el libro '
                                           '(como Jackson)')
            # Lemma falls in a VRI heading or colophon, not body text.
            # Include only heading-against-heading claims, marked accordingly.
            parte_de_que = ''
            only_unreliable = False
            de_cierre = APART_TITLES and closing_ordinal(raw, flow[k][2],
                                                           note['lema'])
            if APART_TITLES and (de_cierre or _in_title(raw, flow[k][2])):
                before = sum(1 for s, t in note['testigos'].items()
                            if not _of_the_vri(s))
                tit = (ap.get('como_titulo') or {}).get(note['_k'])
                # A lemma STARTING in body text and ending in a heading (`pakkamiṃ
                # makkhaligosālavādo`) is not heading against heading: its reading
                # resembles body text, not the heading (24 claims in 17 notes,
                # 2026-10-28). Exclude as heading against body text (Jorge: "set aside"),
                # including VRI apparatus reports.
                ki_ = mapa.get(note['posicion'] - len(note['lema'].split()))
                if tit and not de_cierre and ki_ is not None and \
                        not _in_title(raw, flow[ki_][2]):
                    tit = None
                    report['títulos|lema que empieza en el cuerpo y acaba en un título'] = \
                        report.get('títulos|lema que empieza en el cuerpo y acaba en un título', 0) + 1
                if TITLES_AS_READINGS:
                    # a reading on a title is a reading like any other (2026-12-11): the note
                    # keeps every witness as composed, and says where it falls (`part`)
                    tit, parte_de_que = None, PART_TITLE
                    capa = ((ap.get('titulo_capa') or {}).get(note['_k']) or {}).get(
                        'colophon' if de_cierre else vri_kind(raw, flow[k][2]))
                    if TITLES_BY_LAYOUT and capa is not None:
                        texto_, quedan_, fuera_ = capa
                        if fuera_:
                            note = {**note, 'testigos': {s_: t_ for s_, t_ in note['testigos'].items()
                                                         if s_ in quedan_ or _of_the_vri(s_)},
                                    'apartan': {**(note.get('apartan') or {}),
                                                **{s_: {'que': note['testigos'][s_], 'por': why}
                                                   for s_, why in fuera_.items()
                                                   if s_ in note['testigos']}}}
                            for why in fuera_.values():
                                key_ = f'títulos|apartada: {why.rsplit(": ", 1)[-1]}'
                                report.setdefault('titulos', {})[key_] = \
                                    report.setdefault('titulos', {}).get(key_, 0) + 1
                            pe, rest = (None, texto_)
                else:
                    pe, rest = None, (tit[0] if tit else None)
                if tit:
                    kept = {s: note['testigos'][s] for s in tit[1] if s in note['testigos']}
                    # what the other witnesses had there is kept with the reason it is not
                    # annotated, for the note to tell it (`unknown`, PLAN-ediciones-sin-decir.md)
                    note = {**note, 'testigos': kept, 'apartan': {
                        **(note.get('apartan') or {}),
                        **{s: {'que': note['testigos'][s], 'por': TITULO}
                           for s in note['testigos'] if s not in kept}}}
                    parte_de_que = PART_TITLE
                remaining = len(note['testigos']) if tit else 0
                if de_cierre:
                    report.setdefault('titulos', {})[
                        'títulos|de ellas, sobre el ordinal que cierra el sutta'] = \
                        report.setdefault('titulos', {}).get(
                            'títulos|de ellas, sobre el ordinal que cierra el sutta',
                            0) + before
                for key_, n_ in (('títulos|afirmaciones sobre un título', before),
                                   ('títulos|entran, título contra título', remaining),
                                   ('títulos|fuera (omisión de un título, o '
                                    'título contra cuerpo)', before - remaining)):
                    report.setdefault('titulos', {})[key_] = \
                        report.setdefault('titulos', {}).get(key_, 0) + n_
                if rest is None and ALL_READINGS and set_aside_editions(note):
                    rest, only_unreliable = '', True
                    report['notas sobre un título, solo con lecturas no fiables'] = \
                        report.get('notas sobre un título, solo con lecturas no fiables', 0) + 1
                if rest is None:
                    report['notas sobre un título que no entran'] = \
                        report.get('notas sobre un título que no entran', 0) + 1
                    # what other rules had already set aside in this note keeps its row in
                    # `REVISION-MANUAL.tsv` (Jorge, 2026-11-27: «añádelas»; before, the note
                    # was left before its rows were written: ~15,000 claims with no row)
                    report.setdefault('apartadas', []).extend(_rows_of(note, k))
                    continue
            need = ((ap.get('titulo_capa') or {}).get(note['_k']) or {}).get('heading') \
                if HEADINGS_NOT_VARIANTS and not enters_g else None
            if need:
                n_ = len(note['lema'].split())
                at_ = [mapa.get(x) for x in range(note['posicion'] - n_, note['posicion'])]
                heads_ = [x is not None and _in_title(raw, flow[x][2]) for x in at_]
                if at_ and at_[-1] is not None and closing_ordinal(raw, flow[at_[-1]][2], note['lema'].split()[-1]):
                    heads_[-1] = True
                gone_ = [s_ for s_ in heading_claims(need[0], heads_) if s_ in note['testigos']]
                if gone_:
                    stay_ = tuple(s_ for s_ in _claimed(need[1]) if s_ in note['testigos'] and s_ not in gone_)
                    if stay_ in need[1]:
                        rest = need[1][stay_]
                        note = {**note,
                                'testigos': {s_: t_ for s_, t_ in note['testigos'].items() if s_ not in gone_},
                                'apartan': {**(note.get('apartan') or {}),
                                            **{s_: {'que': note['testigos'][s_], 'por': f'{TITULO}: {HEADING_ONLY}'}
                                               for s_ in gone_}}}
                        parte_de_que = parte_de_que or (PART_TITLE if all(heads_) else '')
                        report.setdefault('titulos', {})[f'títulos|apartada: {HEADING_ONLY}'] = \
                            report.setdefault('titulos', {}).get(f'títulos|apartada: {HEADING_ONLY}', 0) + len(gone_)
                    else:
                        report['títulos|sin texto compuesto para lo que queda'] = \
                            report.get('títulos|sin texto compuesto para lo que queda', 0) + 1
            # reviewer contradictions for this note, including original locations
            class_rows = _rows_of(note, k)
            report.setdefault('apartadas', []).extend(class_rows)
            if pe is None and rest is None and ALL_READINGS and set_aside_editions(note):
                rest, only_unreliable = '', True
                report['notas solo con lecturas no fiables'] = \
                    report.get('notas solo con lecturas no fiables', 0) + 1
            if pe is None and rest is None:
                # either duplicated VRI note or entirely excluded by the reviewer
                reason = 'apartadas enteras por el revisor' \
                    if note.get('apartados') and not any(
                        _of_the_vri(s) for s in note['testigos']) \
                    else 'solo repetían la nota de la VRI'
                report[reason] = report.get(reason, 0) + 1
                continue
            if pe is not None:
                # after the word preceding the lemma; no placement is possible if the
                # lemma starts the unit or that word is absent from XML
                before = note['posicion'] - len(note['lema'].split()) - 1
                ka = mapa.get(before) if before >= 0 else None
                if ka is None:
                    report['inserts …pe… sin palabra delante'] = \
                        report.get('inserts …pe… sin palabra delante', 0) + 1
                else:
                    placed += 1
                    for x in class_rows:
                        if x['estado'] == 'se queda' and x['pe']:
                            x['nota'] = placed
                    c, _, end, pags = flow[ka]
                    insertions.append((end, entry_note(placed, note, plain(pe),
                                                       pags, mark=True, tras=c,
                                                       nikaya=nikaya)))
                    report.setdefault('revisor', {})[f"{u['id']}|{placed}"] = {
                        'k': note['_k'], 'pe': True, **wide_lemma(note),
                        'lecturas': readings_of(note),
                        'concuerda': concord_refs(note, pags, nikaya),
                        'callan': dict(note.get('callan') or {}),
                        'callan_texto': dict(note.get('callan_texto') or {}),
                        'pasaje_remitido': list(note.get('pasaje_remitido') or ()),
                        'apartan': {sigla(s): x for s, x in (note.get('apartan') or {}).items()},
                        'desplegados': {sigla(s): x for s, x in (note.get('desplegados') or {}).items()},
                        'puntajes': {sigla(s): q for s, q in (note.get('puntajes') or {}).items()},
                        # the editions the unit collates: of each, `unknown` says what became
                        # of it at the note (`apparatus/unknown.py`)
                        'cotejados': list(ap['acta'].get('cotejados') or []),
                        'revisor': note.get('revisor') or {}}
            if rest is not None and note.get('dentro_de') and not parte_de_que \
                    and not only_unreliable:
                # belongs within the following outer note (ending later or at the same
                # word): retain until that note is reached
                excluded_ = note['dentro_de']
                ki = mapa.get(note['posicion'] - len(note['lema'].split()))
                inside.setdefault((excluded_['posicion'], excluded_['lema']), []).append({
                    'nota': note, 'texto': plain(rest), 'mias': class_rows, 'k': k,
                    'ini': _start_of(flow, ki, raw) if ki is not None and ki <= k else None,
                    'fin': flow[k][2]})
                continue
            if rest is not None:
                placed += 1
                for x in class_rows:
                    if x['estado'] == 'se queda' and not x['pe']:
                        x['nota'] = placed
                c, _, end, pags = flow[k]
                ki = mapa.get(note['posicion'] - len(note['lema'].split()))
                unchosen = [] if only_unreliable else \
                    inside.pop((note['posicion'], note['lema']), [])
                for s_ in unchosen:
                    for x in s_['mias']:
                        if x['estado'] == 'se queda' and not x['pe']:
                            x['nota'] = placed
                insertions.append((end, None))
                lemmas.append({'i': len(insertions) - 1, 'n': placed,
                              'ini': _start_of(flow, ki, raw) if ki is not None and ki <= k else None,
                              'fin': end, 'dentro': unchosen, 'uid': u['id'],
                              'nota': (placed, note, plain(rest), pags, parte_de_que)})
                report.setdefault('revisor', {})[f"{u['id']}|{placed}"] = {
                    'k': note['_k'], 'pe': False, **wide_lemma(note), **stood_by_the_text(note),
                    'lecturas': readings_of(note),
                    'concuerda': concord_refs(note, pags, nikaya),
                    'callan': dict(note.get('callan') or {}),
                    'callan_texto': dict(note.get('callan_texto') or {}),
                    'pasaje_remitido': list(note.get('pasaje_remitido') or ()),
                    'apartan': {sigla(s): x for s, x in (note.get('apartan') or {}).items()},
                    # each witness's reliability score (`puntaje`): the verification lets a reading
                    # with a literal address and this score at the threshold in without its routes
                    # (`verify.DETERMINISTIC`)
                    'desplegados': {sigla(s): x for s, x in (note.get('desplegados') or {}).items()},
                    'puntajes': {sigla(s): q for s, q in (note.get('puntajes') or {}).items()},
                    'cotejados': list(ap['acta'].get('cotejados') or []),
                    'revisor': note.get('revisor') or {}}
        # inner notes whose outer note was excluded (filter or heading):
        # stand alone like any note, with their number afterward
        for unchosen in inside.values():
            for s_ in unchosen:
                placed += 1
                for x in s_['mias']:
                    if x['estado'] == 'se queda' and not x['pe']:
                        x['nota'] = placed
                c, _, end, pags = flow[s_['k']]
                insertions.append((end, None))
                lemmas.append({'i': len(insertions) - 1, 'n': placed, 'ini': s_['ini'],
                              'fin': end, 'dentro': [], 'uid': u['id'],
                              'nota': (placed, s_['nota'], s_['texto'], pags, '')})
                report['notas de dentro que van solas (la de fuera no entró)'] = \
                    report.get('notas de dentro que van solas (la de fuera no entró)', 0) + 1
                report.setdefault('revisor', {})[f"{u['id']}|{placed}"] = {
                    'k': s_['nota']['_k'], 'pe': False, **wide_lemma(s_['nota']), **stood_by_the_text(s_['nota']),
                    'lecturas': readings_of(s_['nota']),
                    'concuerda': concord_refs(s_['nota'], pags, nikaya),
                    'callan': dict(s_['nota'].get('callan') or {}),
                    'callan_texto': dict(s_['nota'].get('callan_texto') or {}),
                    'pasaje_remitido': list(s_['nota'].get('pasaje_remitido') or ()),
                    'apartan': {sigla(s): x for s, x in (s_['nota'].get('apartan') or {}).items()},
                    'desplegados': {sigla(s): x for s, x in (s_['nota'].get('desplegados') or {}).items()},
                    'puntajes': {sigla(s): q for s, q in (s_['nota'].get('puntajes') or {}).items()},
                    'cotejados': list(ap['acta'].get('cotejados') or []),
                    'revisor': s_['nota'].get('revisor') or {}}
        placed -= elsewhere
        insertions[cabecera] = (flow[start][1], unit_note(u, 'collated', placed))
        for k_, n_ in ((ap.get('revision') or {}).get('cuentas') or {}).items():
            report.setdefault('revision', {})[k_] = \
                report.setdefault('revision', {}).get(k_, 0) + n_
        report['cotejadas'] += 1
        report['entradas'] += placed
    # a quarantined unit whose text starts inside a collated one's: no unit note
    for i_, site, uid in quarantined:
        if any(a <= site <= b for a, b in collated_spans):
            insertions[i_] = (site, '')
            report.setdefault('cuarentena sin nota de unidad: su texto es de una cotejada',
                              []).append(uid)
    # marked lemmas, determining which notes must print the lemma
    marcados = _lemmas_that_fit(lemmas, raw) if MARKED_LEMMA else []
    sub_marcados = []
    marked = {m['i'] for m in marcados}
    for x in lemmas:
        con = x['i'] not in marked
        n_, note_, text_, pages_, part_ = x['nota']
        # inner notes: only if their fragment fits inside the outer marked lemma;
        # otherwise unmarked words would be unidentifiable, so exclude and count.
        # `wit` identifies the subsegment's witnesses, permitting each `°…°`
        # clause to be matched with its words.
        juntas = []
        for s_ in x.get('dentro') or ():
            a, b = s_['ini'], s_['fin']
            if not con and a is not None and x['ini'] <= a < b <= x['fin'] \
                    and _balanced(raw[a:b]):
                wit = sorted({sigla(s).split('-')[0] for s in s_['nota']['testigos']})
                for s in wit:
                    report.setdefault('revisor', {})[
                        f"{x['uid']}|{n_}|°{len(juntas)}|{s}"] = {
                        'k': s_['nota']['_k'], 'pe': False, **stood_by_the_text(s_['nota']),
                        'revisor': s_['nota'].get('revisor') or {}}
                sub_marcados.append({'ini': a, 'fin': b, 'n': n_, 'wit': ' '.join(wit)})
                juntas.append(s_)
            else:
                report['notas de dentro sin sitio marcado (no entran)'] = \
                    report.get('notas de dentro sin sitio marcado (no entran)', 0) + 1
        report['notas de dentro, en la nota de fuera'] = \
            report.get('notas de dentro, en la nota de fuera', 0) + len(juntas)
        insertions[x['i']] = (x['fin'], entry_note(n_, note_, text_, pages_, parte=part_,
                                                   con_lema=con, inside=juntas,
                                                   nikaya=nikaya))
    report['lemas marcados'] = len(marcados)
    report['lemas sin marcar (no caben)'] = len(lemmas) - len(marcados)
    # same position: lemma closings first (inner first), then notes in
    # generation order, then lemma openings (outer first)
    puestos = [(position, 1, 0, i, xml) for i, (position, xml) in enumerate(insertions)]
    if SOURCES and insertions:
        first = min(position for position, xml in insertions if xml)
        with_ms = any(xml and (' Ms="' in xml or 'Mᵉ' in xml) for _, xml in insertions)
        puestos.append((first, 1, 0, -1, sources_note(file, list(units_of(file)), with_ms)))
    for m in marcados:
        puestos.append((m['fin'], 0, -m['ini'], 0, '</seg>'))
        puestos.append((m['ini'], 2, -m['fin'], 0, f'<seg type="collation" n="{m["n"]}">'))
    for m in sub_marcados:
        puestos.append((m['fin'], 0, -m['ini'], 0, '</seg>'))
        puestos.append((m['ini'], 2, -m['fin'], 0,
                        f'<seg type="collation-sub" n="{m["n"]}" wit="{m["wit"]}">'))
    chunks, last = [], 0
    for position, _, _, _, xml in sorted(puestos, key=lambda x: x[:4]):
        chunks += [raw[last:position], xml]
        last = position
    output = ''.join(chunks) + raw[last:]
    # guarantee: additions removed recover the original, and XML is well formed
    clean = _OURS.sub('', output)
    if clean != raw:
        raise RuntimeError(f'{file}: quitando lo añadido no sale el original')
    ElementTree.fromstring(output.replace('<?xml version="1.0" encoding="UTF-16"?>', ''))
    checked, failures = verifica(output)
    report['notas comprobadas en su sitio'] = checked
    if failures or checked != report['entradas']:
        raise RuntimeError(f'{file}: {len(failures)} notas no caen tras la última '
                           f'palabra de su lema ({checked} comprobadas de '
                           f'{report["entradas"]}): {failures[:5]}')
    # **Write minimal entries** (Jorge, 2026-10-10: "a minimalist entry,
    # only philologically useful"): lemma if needed, sigla and reading.
    # The <app> block —whole lemma, position, pages, every witness reading—
    # serves only placement checks above and is removed here;
    # obtain it through `tex.py <unit>` (the record) when needed.
    if not COMPLETE:
        output = _APP.sub('', output)
        if _OURS.sub('', output) != raw:
            raise RuntimeError(f'{file}: quitando lo añadido no sale el original')
        ElementTree.fromstring(
            output.replace('<?xml version="1.0" encoding="UTF-16"?>', ''))
    os.makedirs(TARGET, exist_ok=True)
    with open(os.path.join(TARGET, file + '.mul.xml'), 'w', encoding='utf-16',
              newline='') as fh:
        fh.write(output)
    return report


def nikaya_files() -> list:
    return sorted(n[:-len('.mul.xml')] for n in os.listdir(SOURCE)
                  if n.startswith(PREFIXES) and n.endswith(('.mul.xml', '.nrf.xml')))


#: **What a unit gave in one filter round is kept for the next** (2026-11-23, Jorge: «haz lo de las
#: vueltas»). `aparato` of a unit depends, between the rounds of one `--todos`, only on what changes
#: there for that unit: its claims set aside as undemonstrated (`_undemonstrated`), its reviewer rows
#: (`_saved_verdicts`, rewritten after each round) and the blacklist. With the three the same, the
#: unit gives the same, and the quality control, the reviewer matching and the heat checks (165 s of
#: round 2, 110 s of round 3 on 2026-11-23) need not run again. Kept in a folder of THIS execution
#: (`ROUNDS_FOLDER`, created by `main` and removed at its end): code changed between two executions
#: can never meet an old result.
ROUNDS_FOLDER = 'COLACIONADA_VUELTAS'


def _after_collation_files() -> tuple:
    """The files `aparato` reads after the collation, which the review pages may edit while a
    regeneration runs (PLAN-cache-por-unidad.md, phase 0)."""
    from foureditions.sources import ce_errors, ee_errors, se_errors
    return (BLACKLIST, DISCARD_PAIRS, ATTESTATION_JSON, RELIABILITY, ce_errors.PATH, ee_errors.PATH,
            se_errors.PATH, project_path('data', 'derived', 'dop-errores.json'), CONFIRMED_BY_PAGE,
            ONE_BY_ONE)


@functools.lru_cache(maxsize=None)
def _after_collation_sha() -> str:
    h = hashlib.sha256()
    for path in _after_collation_files():
        try:
            with open(path, 'rb') as fh:
                h.update(hashlib.sha256(fh.read()).digest())
        except OSError:
            h.update(b'-')
    return h.hexdigest()


_FACTS = None


class _Facts:
    """What the witnesses' pages say at the places a unit or a file asks about: is it a title, is
    there a mark inside, how is it printed. The pages do not change between two rounds, and to
    answer again each round read them again. Kept in the rounds folder, a file per unit or file."""

    def __init__(self, name: str):
        folder = os.environ.get(ROUNDS_FOLDER)
        self.path = os.path.join(folder, re.sub(r'\W', '_', name) + '.sitios') \
            if folder and os.path.isdir(folder) else None
        self.known, self.new = {}, False

    def __enter__(self):
        global _FACTS
        if self.path is not None:
            try:
                with open(self.path, 'rb') as fh:
                    self.known = pickle.load(fh)
            except (OSError, EOFError, ValueError, pickle.UnpicklingError):
                pass
            _FACTS = self
        return self

    def __exit__(self, *failure):
        global _FACTS
        _FACTS = None
        if self.new and failure[0] is None:
            with open(self.path + f'.{os.getpid()}', 'wb') as fh:
                pickle.dump(self.known, fh, protocol=pickle.HIGHEST_PROTOCOL)
            os.replace(self.path + f'.{os.getpid()}', self.path)


def _fact(kind: str, args: tuple, read):
    """`read(*args)`, or what it gave in this execution (`_Facts`)."""
    if _FACTS is None:
        return read(*args)
    key = (kind, *args)
    if key not in _FACTS.known:
        _FACTS.known[key] = read(*args)
        _FACTS.new = True
    return _FACTS.known[key]


def _hash_of(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _weighed_of_round(uid: str) -> tuple:
    """`(_weighed(uid), the keys it holds for)`: the claims of a unit are reviewed and scored once
    per execution. What they depend on that may change between two rounds are the unit's saved
    verdicts, that the first pass writes anew: the weighing also holds for the verdicts it leaves
    written, when reading them gives the same (`again`)."""
    folder = os.environ.get(ROUNDS_FOLDER)
    if not folder or not os.path.isdir(folder):
        return _weighed(uid, REVIEW), ()
    path = os.path.join(folder, re.sub(r'\W', '_', uid) + '.pesado')
    key = _hash_of(uid, REVIEW, _saved_verdicts().get(uid), _after_collation_sha())
    try:
        with open(path, 'rb') as fh:
            keys = pickle.load(fh)
            if key in keys:
                return pickle.load(fh), keys
    except (OSError, EOFError, ValueError, pickle.UnpicklingError):
        pass
    state = _weighed(uid, REVIEW)
    keys = (key,)
    if state['again']:
        keys += (_hash_of(uid, REVIEW, {'filas': state['rows'], 'fuentes': state['sources']},
                          _after_collation_sha()),)
    # pickled BEFORE returning it: `_composed` changes what it receives
    with open(path + f'.{os.getpid()}', 'wb') as fh:
        pickle.dump(keys, fh, protocol=pickle.HIGHEST_PROTOCOL)
        pickle.dump(state, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(path + f'.{os.getpid()}', path)
    return state, keys


def _canonical(x):
    """`x` as plain JSON data in a fixed order: sets sorted, the collation's `str` subclasses as
    `str` (their word origins come from the sheets, hashed apart)."""
    if isinstance(x, dict):
        return [[_canonical(k), _canonical(v)] for k, v in sorted(x.items(), key=lambda kv: repr(kv[0]))]
    if isinstance(x, (set, frozenset)):
        return sorted((_canonical(v) for v in x), key=repr)
    if isinstance(x, (list, tuple)):
        return [_canonical(v) for v in x]
    if isinstance(x, str):
        return str(x)
    if x is None or isinstance(x, (bool, int, float)):
        return x
    return repr(x)


def unit_key(uid: str) -> str:
    """**What the collation of `uid` receives**, as one hash (PLAN-cache-por-unidad.md, phase 1):
    the texts `collate.texts` delivers for each edition, its report and its sheets, the unit's row
    and the VRI passages its span covers (`tex` composes from their raw blocks). The editions'
    readers and correction layers act only through these: a change to them that does not change
    what a unit receives does not change its key. What enters the collation without passing
    through here (the search index, sandhi, the DPD, the aligner's code) belongs to the global key."""
    U = co._units()
    i = co.locate(U, uid)
    if i is None:
        raise KeyError(uid)
    report, sheets = {}, {}
    txt = co.texts(U, i, report, sheets=sheets)
    span = [(getattr(p, 'blocks', None), getattr(p, 'pages', None)) for p in (co._vri_span(U, i) or [])]
    data = [uid, _canonical(U[i]), _canonical(txt), _canonical(report), _canonical(sheets),
            _canonical(span)]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


def _apparatus_of_round(uid: str) -> dict:
    """`aparato(uid)`, or what it gave in an earlier round of this execution with the same inputs:
    its weighed claims (`_weighed_of_round`) and what is set aside as undemonstrated."""
    folder = os.environ.get(ROUNDS_FOLDER)
    if not folder or not os.path.isdir(folder):
        return aparato(uid)
    path = os.path.join(folder, re.sub(r'\W', '_', uid) + '.pkl')
    out = _undemonstrated().get(uid)
    key = _hash_of(_hash_of(uid, REVIEW, _saved_verdicts().get(uid), _after_collation_sha()), out)
    try:
        with open(path, 'rb') as fh:
            if key in pickle.load(fh):
                return pickle.load(fh)
    except (OSError, EOFError, ValueError, pickle.UnpicklingError):
        pass
    state, keys = _weighed_of_round(uid)
    with _Facts(uid):
        ap = _composed(uid, REVIEW, state)
    # pickled BEFORE returning it: `make_file` changes what it receives (`estado`)
    with open(path + f'.{os.getpid()}', 'wb') as fh:
        pickle.dump(tuple(_hash_of(k, out) for k in keys), fh, protocol=pickle.HIGHEST_PROTOCOL)
        pickle.dump(ap, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(path + f'.{os.getpid()}', path)
    return ap


def _safe_apparatus(uid: str):
    try:
        return uid, _apparatus_of_round(uid), None
    except Exception as e:                    # report rather than suppress
        return uid, None, f'{type(e).__name__}: {e}'


def _file(args):
    name, facts = args
    try:
        with _Facts(name):
            return make_file(name, None, facts)
    except Exception as e:
        return {'archivo': name, 'error': f'{type(e).__name__}: {e}'}


def _longest_first(ids: list, tam: dict | None = None) -> list:
    """Longest VRI units first (2026-11-01): canonical ordering left the
    longest Vinaya unit (VIII.56, ~40,000 words) last, collating alone while
    other cores idled. Size is the VRI span (`collate._vri_span`); ordering
    does not change output. `tam`: the sizes, if already measured (`_unit_sizes`)."""
    tam = _unit_sizes(ids) if tam is None else tam
    return sorted(ids, key=lambda uid: -tam[uid])


def _unit_sizes(ids: list) -> dict:
    """`{unit: words}` of the VRI span; 0 when it cannot be measured."""
    from foureditions.alignment import collate as co
    # sizes measured in an earlier round of this execution are not measured again (13 s a round)
    folder = os.environ.get(ROUNDS_FOLDER)
    stored = os.path.join(folder, 'tamanos.json') if folder and os.path.isdir(folder) else None
    tam = _read_json(stored) if stored else {}
    missing = [uid for uid in ids if uid not in tam]
    if missing:
        table = co._units()
        position = {u['id']: i for i, u in enumerate(table)}
        for uid in missing:
            try:
                tam[uid] = sum(len(x.text.split()) for x in co._vri_span(table, position[uid]))
            except Exception:                 # unknown size: schedule last, collate normally
                tam[uid] = 0
        if stored:
            with open(stored + '.tmp', 'w', encoding='utf-8') as fh:
                json.dump(tam, fh, ensure_ascii=False)
            os.replace(stored + '.tmp', stored)
    return tam


#: Remaining time of a round, for the progress message only. Units go longest first, so time
#: is shared out by words, not by units; every unit also costs about `ETA_UNIT_WORDS` words
#: more (fitted on the first round of the run of 2026-12-04). Below `ETA_FROM` of the work
#: nothing is said: the estimate would be wild.
ETA_UNIT_WORDS = 150
ETA_FROM = 0.05


def _remaining_seconds(elapsed: float, done: int, total: int):
    """Seconds left when `done` of `total` words (with their allowance) are collated; `None`
    while too little is done to tell."""
    if total <= 0 or done < ETA_FROM * total:
        return None
    return elapsed / done * (total - done)


#: **Memory limit of a collation worker, in MB** (Jorge, 2026-11-24: «la regeneración debe
#: tener un mecanismo que libere la ram de contenido que ya no va a usar»). A worker whose
#: resident memory passes it after a task leaves and a fresh one takes its place. Measured
#: 2026-11-24: a worker keeps the whole corpus of every edition it read and the high-water
#: mark of its largest unit (Yam II.3 +160 MB, not given back; `malloc_trim` recovers at most
#: 77 MB), 544 → 1,433 MB over 300 random units, still growing ~0.64 MB a unit; a fresh
#: worker costs ~15 s (GRETIL for the PTS lexicon). `0` never retires one.
WORKER_RSS_LIMIT_MB = int(os.environ.get('COLACIONADA_RSS_MAX_MB') or 1800)


def _rss_mb() -> int:
    """Resident memory of this process, in MB (`/proc/self/status`; 0 if unreadable)."""
    try:
        with open('/proc/self/status') as fh:
            for line in fh:
                if line.startswith('VmRSS:'):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 0


def _worker_loop(conn, limit: int) -> None:
    """A collation worker: runs one task at a time as `run_all` sends it, answers through the
    same pipe, and leaves after a task when its memory passes `limit` (`WORKER_RSS_LIMIT_MB`)."""
    while True:
        task = conn.recv()
        if task is None:
            return
        kind, arg = task
        out = _safe_apparatus(arg) if kind == 'unidad' else _file(arg)
        del task, arg
        rss = _rss_mb()
        retire = bool(limit) and rss > limit
        conn.send((kind, out, rss if retire else None))
        del out
        if retire:
            return


def run_all(names: list) -> list:
    """Collate all units in parallel and **assemble each file as soon as its units are
    collated**, releasing their results (2026-11-24). Before, the main process held every
    unit's result (1.65 GB for the 6,245 units, measured) until the whole corpus was collated,
    and copied them once more to send them to assembly. File-based distribution left the
    largest file (611 units) determining total runtime, so units are still distributed one by
    one, longest first; an assembly job goes ahead of the units waiting.

    Workers are this module's own (`_worker_loop`), one pipe each: one that passes
    `WORKER_RSS_LIMIT_MB` is replaced (the executor of `concurrent.futures` cannot retire a
    worker by memory, and `max_tasks_per_child=50` made each new worker reread all GRETIL
    for the PTS lexicon, ~15 s, about 125 times per round, 2026-11-01). A worker that dies
    in the middle of a task stops the run, as the executor's `BrokenProcessPool` did: nothing
    is published with a unit missing. What the run returns and writes does not depend on
    which worker finishes first: reports in the order of `names`, errors and verdicts in the
    order units were sent, as with `p.map`."""
    import multiprocessing
    from multiprocessing.connection import wait
    t0 = time.time()
    loaded = ram.load_editions()
    print('ediciones en memoria: ' + ' · '.join(f'{e} {size / 1e6:.0f} MB' for e, (_, size, _) in loaded.items())
          + f' · {time.time() - t0:.0f} s', file=sys.stderr, flush=True)
    files_of = collections.defaultdict(list)       # unit → files that carry it
    for f in names:
        for u in units_of(f):
            if not co.in_quarantine(u) and f not in files_of[u['id']]:
                files_of[u['id']].append(f)
    sizes = _unit_sizes(list(files_of))
    ids = _longest_first(list(files_of), sizes)
    work = sum(sizes[uid] + ETA_UNIT_WORDS for uid in ids)
    print(f'unidades ordenadas por tamaño · {time.time() - t0:.0f} s',
          file=sys.stderr, flush=True)
    _progress(f'{len(ids)} unidades de {len(names)} archivos; cotejando…')
    pending_in = {n: sum(1 for u in units_of(n) if u['id'] in files_of) for n in names}
    facts, errors, new_rows = {}, {}, {}
    file_jobs = collections.deque(n for n in names if not pending_in[n])
    units = collections.deque(ids)
    dispatched, reports_of = set(), {}
    ctx = multiprocessing.get_context()     # the one `ProcessPoolExecutor` used
    n_workers = workers_of_the_run()
    workers, idle = {}, []      # connection → process; connections waiting for work
    task_of = {}                # connection → the task it is running
    k = retired = done = 0
    started = time.time()

    def start():
        here, there = ctx.Pipe()
        p = ctx.Process(target=_worker_loop, args=(there, WORKER_RSS_LIMIT_MB), daemon=True)
        p.start()
        there.close()
        workers[here] = p
        return here

    def feed(conn):
        if file_jobs:
            n = file_jobs.popleft()
            job = (n, {u['id']: facts[u['id']] for u in units_of(n) if u['id'] in facts})
            conn.send(('archivo', job))
            task_of[conn] = ('archivo', n)
            dispatched.add(n)
            # **released here**: once every file carrying a unit is on its way, nothing
            # else reads that unit's result
            for uid in job[1]:
                if all(f in dispatched for f in files_of[uid]):
                    del facts[uid]
            del job
        elif units:
            uid = units.popleft()
            conn.send(('unidad', uid))
            task_of[conn] = ('unidad', uid)
        else:
            idle.append(conn)

    for _ in range(n_workers):
        feed(start())
    try:
        last = time.time()
        while task_of:
            sentinels = {p.sentinel: c for c, p in workers.items()}
            for ready in wait(list(task_of) + list(sentinels)):
                conn = sentinels.get(ready, ready)
                if conn not in task_of:
                    continue
                task = task_of.pop(conn)
                try:
                    kind, out, rss = conn.recv()
                except (EOFError, OSError):
                    raise RuntimeError(f'un proceso de cotejo murió ({workers[conn].exitcode}) '
                                       f'durante {task}: no se publica nada') from None
                if kind == 'unidad':
                    uid, ap, err = out
                    k += 1
                    done += sizes[uid] + ETA_UNIT_WORDS
                    if ap:
                        facts[uid] = ap
                        if (ap.get('revision') or {}).get('filas') is not None:
                            new_rows[uid] = {'filas': ap['revision']['filas'],
                                             'fuentes': ap['revision'].get('fuentes')}
                    else:
                        errors[uid] = err
                    if err:
                        _progress(f'error en {uid}: {err}')
                        if os.environ.get('COLACIONADA_PARAR_EN_ERROR') == '1':
                            # one unit that fails aborts the publication anyway: stop now, not
                            # an hour later (2026-12-12, Paṭṭh I.3); `finally` closes the workers
                            raise RuntimeError(f'error en {uid}: {err} (COLACIONADA_PARAR_EN_ERROR)')
                    for f in files_of[uid]:
                        pending_in[f] -= 1
                        if not pending_in[f]:
                            file_jobs.append(f)
                    if PROGRESS and (k % 20 == 0 or time.time() - last >= 10):
                        left = _remaining_seconds(time.time() - started, done, work)
                        _progress(f'{k}/{len(ids)} unidades · {uid} · {time.time() - t0:.0f} s'
                                  + ('' if left is None else
                                     f' · faltan ~{left / 60:.1f} min en esta vuelta'))
                        last = time.time()
                    if k % 200 == 0:
                        print(f'{k}/{len(ids)} unidades · {time.time() - t0:.0f} s',
                              file=sys.stderr, flush=True)
                else:
                    reports_of[task[1]] = out
                del out
                if rss is not None:            # it left: a fresh worker takes its place
                    workers.pop(conn).join()
                    retired += 1
                    print(f'proceso de cotejo relevado ({rss} MB > {WORKER_RSS_LIMIT_MB} MB)',
                          file=sys.stderr, flush=True)
                    conn = start() if (file_jobs or units) else None
                if conn is not None:
                    feed(conn)
                while idle and file_jobs:       # an assembly job for a waiting worker
                    feed(idle.pop())
    finally:
        for conn, p in list(workers.items()):
            if p.is_alive():
                try:
                    conn.send(None)
                except OSError:
                    pass
            p.join(timeout=5)
            if p.is_alive():
                p.kill()
                p.join()
    # **list, in the order of `names`**: `_main` traverses `informes` repeatedly
    # (manual report, `notas-del-xml`, filter); a generator was exhausted on
    # the second traversal, yielding zero counts in `REVISION.md` and no notes
    # for the unproved-claim filter (2026-10-21).
    reports = [reports_of[n] for n in names]
    _progress(f'cotejo y montaje terminados: {k} unidades, {len(errors)} errores, '
              f'{retired} procesos relevados · {time.time() - t0:.0f} s')
    for uid in ids:
        if uid in errors:
            reports.append({'unidad': uid, 'error': errors[uid]})
    # current pass's verdicts for the next pass
    # (fully reviewed units only; retain prior values for others)
    _write_verdicts(_saved_verdicts(), new_rows, ids)
    print(f'total {time.time() - t0:.0f} s', file=sys.stderr)
    return reports


_NIKAYA = {'s01': 'Dīgha', 's02': 'Majjhima', 's03': 'Saṃyutta', 's04': 'Aṅguttara',
           's05': 'Sutta Nipāta', 's0501': 'Khuddakapāṭha', 's0502': 'Dhammapada', 's0503': 'Udāna', 's0504': 'Itivuttaka', 's0506': 'Vimānavatthu', 's0507': 'Petavatthu', 's0508': 'Theragāthā', 's0512': 'Cariyāpiṭaka', 's0513': 'Jātaka', 's0514': 'Jātaka',
           's0509': 'Therīgāthā', 's0510': 'Apadāna', 's0511': 'Buddhavaṃsa',
           's0515': 'Mahāniddesa', 's0516': 'Cūḷaniddesa', 's0517': 'Paṭisambhidāmagga', 's0519': 'Nettippakaraṇa', 's0520': 'Peṭakopadesa', 's0518': 'Milindapañha', 'vin': 'Vinaya',
           'abh01': 'Dhammasaṅgaṇī', 'abh02': 'Vibhaṅga', 'abh03': 'Abhidhamma'}
_LONG_EDITION = {'Be': 'VRI', 'Ce': 'cingalesa (BJT)', 'Ee': 'PTS',
                  'Se': 'tailandesa'}
_SHORTENED_SECOND = {'el testigo trae la lectura': 'el testigo lo trae',
                  'el testigo trae lo de la base': 'el testigo trae lo de la VRI',
                  'empate caliente': 'trae las dos cosas',
                  'ni una ni otra': 'no se puede mostrar',
                  'el testigo la salta': 'el testigo la salta',
                  'el testigo la trae': 'el testigo sí la trae','apoyada': 'el testigo lo trae', 'contradicha': 'el testigo '
                  'trae lo de la VRI', 'ambas': 'trae las dos cosas',
                  'indeterminada': 'no se encuentra',
                  'sin contexto': 'sin contexto (borde de la unidad)'}
_SECOND = {
    'el testigo trae la lectura': 'calor: el testigo trae lo que la nota dice',
    'el testigo trae lo de la base': 'calor: el testigo trae lo que lee la VRI',
    'empate caliente': 'calor: el testigo trae las dos cosas (la fórmula se '
                       'repite cerca)',
    'apoyada': 'el testigo trae literalmente lo que la nota dice',
    'contradicha': 'el testigo trae literalmente lo que lee la VRI',
    'ambas': 'el testigo trae las dos cosas (la fórmula se repite)',
    'indeterminada': 'no se encuentra ni una ni otra con ese contexto',
    'el testigo la salta': 'calor: el testigo salta esas palabras',
    'el testigo la trae': 'calor: el testigo SÍ trae esas palabras (pegadas '
                          'a otra, con apóstrofo o en otra forma)',
    'ni una ni otra': 'calor: no se puede mostrar ni que las salte ni que las '
                      'traiga',
    'sin contexto': 'el lema toca el borde de la unidad: no hay vecinas',
    '': 'no aplica: lo declara el aparato de la edición'}


def _mil(n: int) -> str:
    return f'{n:,}'.replace(',', '.')


#: the kind of a claim that an edition's own apparatus declares (`_kind`), left out of `REVISION-base.md`
_VERDICTS = ('confirmada', 'desmentida', 'no concluyente')
#: counters `aparato` and `make_file` keep beside the verdicts (`manual_report`)
_RECOVERED = RECOVER.split('|', 2)[2]
_STAY_SAME = 'se queda: las otras tres la traen igual'
_TRIM = 'lema recortado a lo que piden los testigos que quedan'
_FIRST_SPELLING = 'grafía|entra: la primera de su tipo en el libro'
_VL_KIND = 'declarada por un aparato (v.l.)'
_VL_LIMIT = (' Lo que declara un aparato no se fabrica: su puntaje es el de la\n'
             'palabra que lleva la llamada de la nota al pie, medido como una lectura.')
_BASE_ONLY_NOTE = (
    '\nEs `REVISION.md` sin las subvariantes: lo que el aparato de cada edición declara de\n'
    'testigos que no se cotejan (`ᵛ·ˡ·`, el aparato de la VRI incluido) no se cuenta. Queda solo\n'
    'lo que sale de cotejar los textos, que es lo que va al XML. La tabla de las reglas del XML\n'
    'no se lleva por clase de afirmación: si las subvariantes estuvieran encendidas, las incluiría.\n')


def manual_report(reports: list, target: str = None) -> dict:
    """Write material left by the reviewer for manual inspection, beside XML:

    - `REVISION-MANUAL.tsv`, one row per contradicted clause: both claims
      excluded from XML and those retained through witness text support;
    - `REVISION.md`, counts of confirmed, contradicted and inconclusive
      claims, by nikāya and claim class."""
    import csv
    target = target or TARGET
    rows = [x for inf in reports for x in inf.get('apartadas', ())]
    with open(os.path.join(target, 'REVISION-MANUAL.tsv'), 'w', newline='',
              encoding='utf-8') as fh:
        w = csv.writer(fh, delimiter='\t')
        w.writerow(['Unidad', 'Archivo', 'Página de la VRI', 'Edición',
                    'Clase de afirmación', 'Qué dice la nota',
                    'Palabras de la VRI justo antes', 'Lema (palabras de la VRI)',
                    'Qué se hizo', 'Nº de nota en el XML (si se quedó)',
                    'Puntaje de fiabilidad', 'Forma de la entrada',
                    'Comprobación literal', 'Por qué'])
        for x in rows:
            ed = x['testigo'].split('-')[0]
            w.writerow([x['unidad'], x['archivo'], x['pagina_vri'],
                        _LONG_EDITION.get(ed, ed)
                        + (', lo que declara su aparato' if '-vl' in x['testigo'] else ''),
                        x['clase'], x['dice'], x['antes'], x['lema'],
                        'apartada del XML' if x['estado'] == 'apartada'
                        else 'se queda en el XML', x['nota'],
                        '' if x.get('puntaje') is None else f"{x['puntaje']:.2f}",
                        x.get('forma', ''),
                        _SECOND.get(x['segunda'], x['segunda']), x['motivo']])
    def compose(base_only: bool):
        """The text of the report; with `base_only`, without what an edition's apparatus
        declares (claims of kind `_VL_KIND`, witnesses `*-vl`)."""
        por_nik, por_clase, sin_revisar, quality, other, rules = {}, {}, {}, {}, {}, {}
        sin_demostrar = {}
        rows_ = [x for x in rows if not (base_only and '-vl' in x['testigo'])]
        for inf in reports:
            nik = _NIKAYA.get((inf.get('archivo') or '')[:5]) or _NIKAYA.get((inf.get('archivo') or '')[:3])
            for k, n in (inf.get('revision') or {}).items():
                if k.startswith('calidad|'):
                    _, kind, state = k.split('|')
                    if base_only and kind == _VL_KIND:
                        continue
                    quality.setdefault(kind, {}).setdefault(state, 0)
                    quality[kind][state] += n
                    continue
                if k.startswith('verdad|'):
                    if base_only and k.split('|')[1] == _VL_KIND:
                        continue
                    sin_demostrar[k.split('|')[1]] = \
                        sin_demostrar.get(k.split('|')[1], 0) + n
                    continue
                if '|' not in k:
                    other[k] = other.get(k, 0) + n
                    continue
                kind, verdict = k.rsplit('|', 1)
                if base_only and kind == _VL_KIND:
                    continue
                if kind == 'sin revisar':
                    sin_revisar[verdict] = sin_revisar.get(verdict, 0) + n
                    continue
                if verdict not in _VERDICTS:
                    # what an XML rule did (`grafía (vya/bya)|afirmaciones apartadas`): not a
                    # verdict of the reviewer, and before 2026-11-27 it was added to the
                    # denominator of the verdict tables (Vinaya 66.7 % confirmed for 80.6 %)
                    rules.setdefault(kind, {}).setdefault(verdict, 0)
                    rules[kind][verdict] += n
                    continue
                for d, c in ((por_nik, nik), (por_clase, kind)):
                    d.setdefault(c, {}).setdefault(verdict, 0)
                    d[c][verdict] += n

        def table(d, title):
            out = [f'| {title} | Afirmaciones | Confirmadas | Desmentidas | No concluyentes '
                   '| Desmentidas, de las que pudo juzgar |', '|---|---|---|---|---|---|']
            total = {}
            for c, v in sorted(d.items(), key=lambda z: -sum(z[1].values())):
                for k, n in v.items():
                    total[k] = total.get(k, 0) + n
            for c, v in list(sorted(d.items(), key=lambda z: -sum(z[1].values()))) \
                    + [('**Total**', total)]:
                n = sum(v.values()) or 1
                si, no, nc = (v.get(k, 0) for k in ('confirmada', 'desmentida',
                                                    'no concluyente'))
                out.append(f'| {c} | {_mil(sum(v.values()))} | {100 * si / n:.1f} % '
                           f'| {100 * no / n:.1f} % | {100 * nc / n:.1f} % '
                           f'| {100 * no / ((si + no) or 1):.1f} % |')
            return out, total

        t1, total = table(por_nik, 'Nikāya')
        t2, _ = table(por_clase, 'Clase de afirmación')
        excluded = sum(1 for x in rows_ if x['estado'] == 'apartada')
        count = {}
        for x in rows_:
            k = (x['clase'], x['estado'])
            count[k] = count.get(k, 0) + 1
        table_q = _reliability_table()
        t3 = ['| Clase de afirmación | Afirmaciones | Pasan el puntaje | Quedan fuera '
              '| Cómo se decide |', '|---|---|---|---|---|']
        total_e = total_f = 0
        for c, v in sorted(quality.items(), key=lambda z: -sum(z[1].values())):
            # `_RECOVERED` is counted again inside `entra` (`aparato`): not added here
            e, f = v.get('entra', 0), v.get('fuera', 0)
            total_e, total_f = total_e + e, total_f + f
            t3.append(f"| {c} | {_mil(e + f)} | {_mil(e)} ({100 * e / ((e + f) or 1):.1f} %) "
                      f"| {_mil(f)} | "
                      + (f'puntaje ≥ {THRESHOLD}, de la palabra que lleva la llamada '
                         'de la nota al pie; y que el revisor halle la lectura en su aparato'
                         if c == _VL_KIND else f'puntaje ≥ {THRESHOLD}'
                         + (f' (o comprobada en el testigo: {_mil(v[_RECOVERED])} bajo el umbral)'
                            if v.get(_RECOVERED) else '')) + ' |')
        t3.append(f"| **Total** | {_mil(total_e + total_f)} | {_mil(total_e)} "
                  f"({100 * total_e / ((total_e + total_f) or 1):.1f} %) | {_mil(total_f)} | |")
        # headings: material outside VRI body text
        t6, tit = [], {}
        for inf in reports:
            for k_, n_ in (inf.get('titulos') or {}).items():
                tit[k_] = tit.get(k_, 0) + n_
        if tit:
            t6 = ['## Los títulos y colofones de la VRI', '',
                  'Una nota cuyo lema cae en un título, un subtítulo o un colofón de la',
                  'VRI no habla del texto. Que «los demás omiten» un subtítulo que solo',
                  'tiene la VRI no se anota —es un añadido de su editor—; un título',
                  'emparejado con una palabra del cuerpo, tampoco. Entra lo que es un',
                  'título contra otro título (`vatthasuttaṃ` → `vatthūpamasuttaṃ`), y la',
                  'nota lo dice con el atributo `part="heading"`.', '',
                  '| | Afirmaciones |', '|---|---|']
            for k_ in sorted(tit):
                t6.append(f"| {k_.split('|')[1]} | {_mil(tit[k_])} |")
            t6.append('')
        # verification: unproved claims among those passing the score threshold
        t5 = []
        if sin_demostrar:
            t5 = ['## La concordancia: lo que entra lo aceptan dos rutas o tres', '',
                  'Además del puntaje, una afirmación solo entra si `verifica.py` la',
                  'reconstruye por dos de sus tres rutas (concordancia doble) o por las',
                  'tres (concordancia triple): va a la página que la nota cita y comprueba,',
                  'letra por letra, que el testigo trae ahí lo que la nota dice; y si el',
                  'revisor la miró, que la confirme. **Las rutas comparten fuentes de',
                  'error** (la misma página, el mismo texto normalizado): que concuerden no',
                  'es una verdad demostrada. Lo que no llega a concordancia doble no se',
                  'borra: queda en `REVISION-MANUAL.tsv` con su motivo, y no es «falso».',
                  'Contra verdad fabricada, de lo que pasa es fiel el 99,6 %, pero se',
                  'quedan fuera cerca de una de cada cinco afirmaciones que son fieles',
                  '(`medir_verifica.py`). La concordancia de cada afirmación está en',
                  '`CONCORDANCIA.tsv`.', '',
                  '| Clase de afirmación | Pasaban el puntaje | Sin concordancia doble, apartadas | Pasan la concordancia |',
                  '|---|---|---|---|']
            te = tf = 0
            for c, v in sorted(quality.items(), key=lambda z: -sum(z[1].values())):
                e, f = v.get('entra', 0), sin_demostrar.get(c, 0)
                te, tf = te + e, tf + f
                t5.append(f'| {c} | {_mil(e)} | {_mil(f)} | {_mil(e - f)} '
                          f'({100 * (e - f) / (e or 1):.1f} %) |')
            t5 += [f'| **Total** | {_mil(te)} | {_mil(tf)} | {_mil(te - tf)} '
                   f'({100 * (te - tf) / (te or 1):.1f} %) |', '']
        t4 = ['| Combinación de señales | Fabricadas | Válidas | Puntaje | |',
              '|---|---|---|---|---|']
        for k, (n_, si) in sorted(table_q['celdas'].items(), key=lambda z: -z[1][0]):
            cl, fo, li = k.split('|')
            if cl in table_q['clases'] and n_ >= 15:
                q = puntaje(cl, fo, li, table_q)
                t4.append(f"| {cl} · {fo} · {_SHORTENED_SECOND.get(li, li)} | {_mil(n_)} "
                          f"| {100 * si / n_:.1f} % | {q:.2f} | "
                          f"{'entra' if q >= THRESHOLD else 'fuera'} |")
        # claims in the XML, from what each note says (the same count as `CONCORDANCIA.tsv`)
        in_xml = sum(1 for inf in reports for v in (inf.get('revisor') or {}).values()
                     for s in (v.get('lecturas') or {}) if not (base_only and '-vl' in s))
        t7 = ['## Las reglas del XML', '',
              'Después del puntaje y de la concordancia, las reglas del XML apartan lo que no es',
              'una lectura (una abreviación del testigo, una grafía, una unión o división…). No',
              'son veredictos del revisor y no entran en las tablas de arriba.', '',
              '| Regla | Afirmaciones apartadas | Se quedan: las otras tres la traen igual |',
              '|---|---|---|']
        out_rules = 0
        for c, v in sorted(rules.items(), key=lambda z: -sum(z[1].values())):
            a_ = v.get('afirmaciones apartadas', 0) + v.get('omisiones apartadas', 0)
            if not a_ and not v.get(_STAY_SAME):
                continue
            out_rules += a_
            t7.append(f'| {c} | {_mil(a_)} | {_mil(v.get(_STAY_SAME, 0))} |')
        t7.append(f'| **Total** | {_mil(out_rules)} | |')
        trim = rules.get(_TRIM) or {}
        if trim:
            t7 += ['', f"El lema se recortó a lo que piden los testigos que quedan en "
                   f"{_mil(trim.get('notas', 0))} notas ({_mil(trim.get('palabras', 0))} palabras)."]
        first_g = sum(inf.get(_FIRST_SPELLING, 0) for inf in reports)
        out_titles = sum(v for inf in reports for k, v in (inf.get('titulos') or {}).items()
                         if k.startswith('títulos|fuera'))
        out_q = sum(v.get('fuera', 0) for v in quality.values())
        out_v = sum(sin_demostrar.values())
        scored = total_e + total_f
        expected = scored - out_q - out_v - out_rules - out_titles + first_g
        t8 = ['## De lo puntuado a lo que está en el XML', '',
              '| | Afirmaciones |', '|---|---|',
              f'| puntuadas | {_mil(scored)} |',
              f'| − bajo el umbral | {_mil(out_q)} |',
              f'| − sin concordancia doble | {_mil(out_v)} |',
              f'| − apartadas por una regla del XML | {_mil(out_rules)} |',
              f'| − sobre un título que no entra | {_mil(out_titles)} |',
              f'| + grafía: la primera de su tipo en el libro | {_mil(first_g)} |',
              f'| = esperadas | {_mil(expected)} |',
              f'| **en el XML** | **{_mil(in_xml)}** |',
              f'| diferencia sin separar | {_mil(expected - in_xml)} |', '',
              'La diferencia no se ha separado. Las etapas que quitan notas sin contar sus',
              'afirmaciones son las notas sin palabra en el XML, los `inserts …pe…` sin palabra',
              'delante y las unidades que no se pudieron situar.']
        notes = sum(inf.get('entradas', 0) for inf in reports)
        sin = ''.join(f'\n**Notas sin revisar en esta pasada — {k}: {_mil(n)}.** '
                      'Están en el XML tal cual.\n' for k, n in sin_revisar.items())
        enteras = sum(inf.get('apartadas enteras por el revisor', 0) for inf in reports)
        text = f"""# La revisión de los XML colacionados{': solo el texto cotejado' if base_only else ''}

Generado por `colacionada.py --todos`. No se edita a mano: se regenera.
{_BASE_ONLY_NOTE if base_only else ''}
Cada nota del aparato afirma una cosa por testigo («la PTS lee *am-*», «la
tailandesa omite esto»). El revisor independiente (`revision.py`) va al texto de
esa edición, busca el sitio por su cuenta y dice si la afirmación se sostiene.

## Qué encontró

{chr(10).join(t1)}

{chr(10).join(t2)}

- **Confirmada**: encontró el sitio y el testigo dice lo que la nota afirma.
- **Desmentida**: encontró un sitio y el testigo dice otra cosa.
- **No concluyente**: no pudo situar el pasaje con seguridad. No es ni acierto ni error.
- Las tablas cuentan solo esos tres veredictos, sobre lo que el revisor miró: afirmaciones
  antes de los filtros, también las que después no entran al XML.
- El porcentaje de desmentidas es un **techo** del error: incluye las veces
  que el revisor se va a otro sitio.

## El control de calidad: un puntaje y un umbral

Cada afirmación recibe un **puntaje de fiabilidad** y solo entra al XML si llega
a **{THRESHOLD}**. El puntaje es la proporción de entradas filológicamente válidas
entre las fabricadas con las mismas señales, medida contra verdad conocida
(`medir_fiabilidad.py`, {_mil(table_q['afirmaciones'])} afirmaciones fabricadas
en los cuatro nikāyas; congelada en `fiabilidad.json`). Válida quiere decir:
dice lo que el testigo tiene, es una variante de lectura y no una convención,
el lema es exactamente lo que varía, y el silencio está bien nombrado.

Las señales son tres, y ninguna es el revisor (medido, no separa): la **clase**
de afirmación, la **forma** de la entrada —la relación entre el lema y la
lectura— y una **comprobación contra el texto del testigo**. Para una lectura,
si el testigo trae, seguido, lo que la nota afirma con las palabras de la VRI
que lo rodean. Para una **omisión**, el **calor**: base y testigo se reducen a
letras, sin espacios ni signos, y se mide por búsqueda difusa qué encaja mejor
en ese tramo del testigo, que salte esas palabras o que las traiga —pegadas a
otra, con apóstrofo, en otra forma—. Solo entra la omisión que el testigo
demuestra saltar (calor ≥ {HEAT}).

{chr(10).join(t3)}

Cada nota del XML lleva su puntaje en el atributo `q` (el menor de los de sus
afirmaciones).

{chr(10).join(t4)}

Una combinación que no se fabricó nunca vale la media ({table_q['media']:.3f}),
que queda bajo el umbral: lo que no se ha medido no entra por defecto.

{chr(10).join(t5)}
{chr(10).join(t7)}

{chr(10).join(t6)}
{chr(10).join(t8)}

{_mil(excluded)} afirmaciones apartadas tienen su fila en `REVISION-MANUAL.tsv`;
{_mil(enteras)} notas desaparecieron enteras por quedarse sin nada que decir. El XML
lleva {_mil(notes)} notas y {_mil(in_xml)} afirmaciones.

**Lo que este control no alcanza.** El puntaje de `inserts …pe…` está inflado: el
revisor no ve marcas en un testigo fabricado, y en el corpus desmiente una de
cada cinco.{_VL_LIMIT if not base_only else ''} Y no
hay señal que detecte la nota puesta en otra repetición de la fórmula.

## Para revisar a mano

`REVISION-MANUAL.tsv` (ábrelo como hoja de cálculo) tiene una fila por
afirmación que quedó fuera, y por cada una que entró aunque el revisor la
desmiente: la unidad, la página de la VRI, las palabras que la preceden, lo que
decía la nota, su puntaje, la forma de la entrada, la comprobación literal y el
motivo. Nada se corrige y nada se borra: lo que queda fuera está ahí, salvo las
afirmaciones que van fuera por caer en un título, que solo se cuentan arriba.
{sin}"""
        return text, excluded, total

    text, excluded, total = compose(False)
    with open(os.path.join(target, 'REVISION.md'), 'w', encoding='utf-8') as fh:
        fh.write(text)
    # Jorge, 2026-11-27: the same report without the sub-variants of the collated editions,
    # only the collated text, which is what goes out to the XML
    with open(os.path.join(target, 'REVISION-base.md'), 'w', encoding='utf-8') as fh:
        fh.write(compose(True)[0])
    return {'filas': len(rows), 'apartadas': excluded, 'veredictos': total}


# ───────────────────────────────────────────── has anything changed since last time?
FINGERPRINT = output_path('tipitaka-collated', 'HUELLA.json')
#: root-directory material NOT contributing to XML: tests, measurements, tools
_OUTSIDE_FINGERPRINT = ('test_', 'measure_', 'division_census', 'review_', 'visor', 'ocr_pts',
                        'scan.py', 'test_suite', 'build_bjt', 'build_cython', 'build_foureditions',
                        'build_json', 'conftest', 'bjt_link', 'ground_truth', 'arnes', 'gaia',
                        'locate_with_ai', 'revision_ia', 'calibration',
                        'judge_pts', 'pali_verdict')
# Basename prefixes. Fixed with the English module names (2026-11-12): the set of
# excluded files is the same as with the Spanish names (checked file by file);
# the four `build_*` scripts are named one by one because `build_` would also
# match the `build_*_errors`/`build_*_layer` CLI modules, which were inside.
# `review_`: all review pages (Jorge, 2026-10-22: "exclude them"). No pipeline module
# imports them, even transitively (checked for `colacionada`, `tex`, `collate`,
# `verifica`); decisions read from them enter through their data files.
# `revision_ia` (AI reading review) is outside the pipeline: the note/page
# reading required by `verifica.py` moved to `notas_xml` on 2026-10-15,
# now fingerprinted (fixes there formerly failed to trigger regeneration)


def _fingerprint_of(routes: list, content: bool = True) -> str:
    """File summary: names and contents, or sizes and dates for very large
    files."""
    import hashlib
    h = hashlib.sha1()
    for r in sorted(routes):
        h.update(logical_name(r).encode())
        try:
            # Scientific identities use content, including large inputs. Size and
            # timestamps cannot distinguish a replaced database of equal size.
            with open(r, 'rb') as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b''):
                    h.update(chunk)
        except OSError:
            h.update(b'?')
    return h.hexdigest()


def entries_fingerprint(argv: list) -> dict:
    """XML dependencies by component (Jorge, 2026-10-15: "is regeneration
    worthwhile when sources are unchanged?"): composition code, four
    editions, GRETIL corrections, tables, index, DPD and requested options.
    If unchanged since the last complete generation, output would be
    identical and is not regenerated.

    **Covers known dependencies, not unanticipated ones**: report changed
    components separately and provide `--forzar`. Fingerprint all code
    except tests and tools (`_OUTSIDE_FINGERPRINT`): excess coverage merely
    causes occasional unnecessary regeneration."""
    import glob
    separator = os.path.dirname(ROOT)
    def aqui(*patterns):
        return [r for p in patterns for r in glob.glob(project_path(p), recursive=True)]
    code = [r for r in code_files('*.py', '*.pyx', '*.so')
              if not os.path.basename(r).startswith(_OUTSIDE_FINGERPRINT) and not _is_shim(r)]
    # DPD by file size and date: reading its version would require opening the database
    # here, permitted only through its encapsulating module, which also names the file
    # (empty `/dev/shm/dpd.db` is not the database: 2026-11-01)
    from foureditions.apparatus import compounds
    dpd = _fingerprint_of([compounds.dpd_path()], False)
    return {
        'código del proyecto': _fingerprint_of(code),
        'CollateX propio (vendor)': _fingerprint_of(dependency_files('collatex')),
        'abugida': _fingerprint_of(dependency_files('abugida')),
        'sandhisplitter': _fingerprint_of(dependency_files('sandhi_engine')),
        'DPD': dpd,
        # stretches where the per-witness correspondences (A) abstain: they change the collation
        'excepciones de A (editorial/cotejo)': _fingerprint_of([project_path('editorial', 'cotejo', 'excepciones-a.json')]),
        # the works collated on their own path (`own_path`): their windows, and what a note is worth
        'camino propio: ventanas, tramos y fiabilidad': _fingerprint_of([
            os.path.join(workspace_root(), 'data', 'units', 'patthana-ventanas.json'),
            os.path.join(workspace_root(), 'data', 'units', 'ee-aparte.json'),
            project_path('editorial', 'cotejo', 'fiabilidad-camino-propio.json')]),
        # the extended peyyālas of Cᵉ, that the collation takes as what a mark leaves out
        'peyyāla extendidos de Cᵉ': _fingerprint_of([project_path('data', 'support', 'ce-peyyala.json')]),
        # where each unit begins and ends in Cᵉ
        'ventanas de Cᵉ': _fingerprint_of([os.path.join(workspace_root(), 'data', 'units', 'ce-ventanas.json')]),
        'tramos alargados de Kᵉ y Sᵉ': _fingerprint_of([project_path('editorial', 'cotejo', 'tramos-bordes.json')]),
        'VRI (vri-xml)': _fingerprint_of(aqui('vri-xml/*.xml')),
        'tailandesa (Canonical)': _fingerprint_of(aqui('Canonical/*')),
        'tailandesa, correcciones': _fingerprint_of(aqui('editorial/se/correcciones.json')),
        'camboyana (khmer/Canonical)': _fingerprint_of(aqui('khmer/Canonical/*.txt')),
        'camboyana, índice, rótulos y páginas': _fingerprint_of(aqui(
            'khmer/ke-loci.tsv', 'khmer/ke-headers.json', 'khmer/ke-page-basis.json')),
        'BJT (bjt-roman)': _fingerprint_of(aqui('bjt-roman/**/*.json')),
        'BJT, capa de correcciones': _fingerprint_of(aqui('revision-bjt/capa.json')),
        'BJT, capa del Dhammapada': _fingerprint_of(aqui('revision-bjt/dhp-capa.json')),
        'BJT, capa del Dīgha (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/dn-capa.json')),
        'BJT, capa del Majjhima (lista de Jorge)': _fingerprint_of(aqui('revision-bjt/mn-capa.json')),
        'BJT, capa de SN/DN/AN ya enviadas': _fingerprint_of(aqui('revision-bjt/enviadas-capa.json')),
        'BJT, capa del Majjhima (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/mn-ce-sola-capa.json')),
        'BJT, capa del Aṅguttara (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/an-ce-sola-capa.json')),
        'BJT, capa del Khuddaka (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/kn-ce-sola-capa.json')),
        'BJT, capa del Saṃyutta (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/sn-ce-sola-capa.json')),
        'BJT, capa de Bv, Cp, Ja, Ps, Nett, Peṭ (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/kn2-ce-sola-capa.json')),
        'BJT, capa del Vinaya (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/vin-ce-sola-capa.json')),
        'BJT, capa del Abhidhamma (revisa_ce_sola)': _fingerprint_of(aqui('revision-bjt/abh-ce-sola-capa.json')),
        'Mahāsaṅgīti (ms-pli)': _fingerprint_of(aqui('ms-pli/**/*.json'), False),
        'PTS (GRETIL)': _fingerprint_of(aqui('gretil/**/*ou.htm')),
        'correcciones de GRETIL y páginas leídas': _fingerprint_of(aqui('revision-pts/correcciones-gretil.json', 'ocr-pts/**/*.json')),
        'PTS transcrito y revisado (Nett)': _fingerprint_of(aqui('revision-pts/transcripciones/*.json')),
        'caracteres de GRETIL': _fingerprint_of(aqui('revision-pts/capa-caracteres.json')),
        'exclusiones editoriales': _fingerprint_of(aqui('blacklist.txt')),
        'pares del descarte por forma': _fingerprint_of(aqui('revision-pts/descarte-pares.json')),
        'atestiguación de las variantes': _fingerprint_of(aqui('revision-pts/atestiguacion.json')),
        'decisiones de abreviaciones': _fingerprint_of(aqui('revision-abreviaciones/decisiones.json')),
        'truncamientos de la PTS decididos': _fingerprint_of(aqui('revision-truncamientos/fuente.json')),
        'marcas de página corregidas': _fingerprint_of(aqui('revision-marcas/marcas-vri.json')),
        'tablas': _fingerprint_of(aqui('foureditions.json', 'bjt-tree.json', 'ce-apparatus-sigla.json',
                                  'fiabilidad.json', 'idf-pali.json', 'tipitaka-collated/plantilla.xml')),
        'índice de búsqueda': _fingerprint_of(aqui('indice-fts.json')) + _fingerprint_of(aqui('peyyala-fts.sqlite'), False),
        'opciones': ' '.join(sorted(a for a in argv if a.startswith('--') and a not in ('--force', '--seal', '--progress', '--no-cache'))),
    }


#: first line of the compatibility shims left at the old module paths (phase 5 of
#: the English translation, 2026-11-12): six constant lines that only re-export
#: the moved module; they carry no code of their own and stay out of the fingerprint.
_SHIM_HEADER = '"""Compatibility import; this module is now '


def _is_shim(path: str) -> bool:
    if not path.endswith('.py'):
        return False
    with open(path, encoding='utf-8') as f:
        return f.readline().startswith(_SHIM_HEADER)


#: code acting AFTER collation (XML rules, verification, reviewer): excluded from
#: the collation fingerprint, allowing cache reuse after rule changes
_AFTER_COLLATION = ('collated', 'verify', 'xml_notes', 'revision', 'relocate_',
                    'review_se', 'measure_', 'idf', 'locate_with_ai', 'references.py', 'correct_marks',
                    'unknown')      # the `unknown` attribute: read from the XML, after the collation


#: readers whose effect on a unit's collation is in what `unit_key` hashes (PLAN-cache-por-unidad.md,
#: phase 2): measured on 30 units, none of their functions is called by the collation outside
#: `collate.texts`
_READERS_BY_UNIT = ('se.py', 'bjt.py', 'gretil.py', 'pts.py', 'pts_clean.py', 'ms.py', 'ke.py',
                    'transcriptions.py', 'pts_strip.py', 'pts_corruption.py', 'pts_xml.py')
_EDITION_DATA_BY_UNIT = (
    'tailandesa (Canonical)', 'tailandesa, correcciones', 'camboyana (khmer/Canonical)', 'camboyana, índice, rótulos y páginas',
    'BJT (bjt-roman)', 'Mahāsaṅgīti (ms-pli)', 'PTS (GRETIL)',
    'correcciones de GRETIL y páginas leídas', 'PTS transcrito y revisado (Nett)', 'caracteres de GRETIL')


def by_unit_inputs(argv: list, entries: dict = None) -> str:
    """**Everything `unit_key` sees that the global key does not**, read cheaply: the editions'
    data and layers (the parts of `entries_fingerprint` taken out of the global key), the readers'
    code, `pts_clean.key` of every PTS volume (GRETIL, its corrections, character layer,
    reviewed sheets, transcriptions) and the BJT corrections as `bjt._layer` applies them
    (filtered by the scans this machine has). Equal to the one stored with the actas: they are all
    valid without computing any key."""
    from foureditions.sources import bjt, pts_clean
    h = entries if entries is not None else entries_fingerprint(argv)
    parts = {k: v for k, v in h.items() if k in _EDITION_DATA_BY_UNIT or k.startswith('BJT, capa')}
    code = [r for r in code_files('*.py') if os.path.basename(os.path.dirname(r)) == 'sources'
            and os.path.basename(r) in _READERS_BY_UNIT]
    parts['lectores'] = _fingerprint_of(code)
    parts['pts limpia'] = {v: pts_clean.key(v) for v in pts_clean.volumes()}
    parts['capas BJT aplicadas'] = hashlib.sha256(
        repr(sorted(bjt._layer().items())).encode()).hexdigest()
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _sandhi_engine() -> list:
    """The compiled sandhi engine (`dependency_files('sandhi_engine')` covers its package and models)."""
    import importlib.util
    try:
        spec = importlib.util.find_spec('sandhi_engine.sandhi_c')
    except (ImportError, ValueError):
        spec = None
    return [spec.origin] if spec and spec.origin else []


def _gretil_transcribed_repr() -> str:
    from foureditions.sources import gretil
    return repr(gretil.TRANSCRIBED)


def collation_fingerprint(argv: list) -> str:
    """Fingerprint all inputs to a unit's collation (`aparato` through the
    record, cached in `.cache-cotejo/`): collation/composition code, editions,
    unit table, index, DPD and composition switches used by `colacionada`.
    Exclude subsequent XML rules, verification and reviewer."""
    import glob
    import hashlib
    h = entries_fingerprint(argv)
    code = [r for r in code_files('*.py', '*.pyx', '*.so')
              if not os.path.basename(r).startswith(_OUTSIDE_FINGERPRINT + _AFTER_COLLATION)
              and not _is_shim(r)]
    parts = {k: v for k, v in h.items() if k not in (
        'código del proyecto', 'pares del descarte por forma', 'atestiguación de las variantes',
        'tablas', 'opciones', 'marcas de página corregidas')}
    if PER_UNIT:
        # the editions' readers and data act only through what `unit_key` hashes (phase 0 of
        # PLAN-cache-por-unidad.md); the VRI stays: its passages leave `texts` as objects
        code = [r for r in code if not (os.path.basename(os.path.dirname(r)) == 'sources'
                                        and os.path.basename(r) in _READERS_BY_UNIT)]
        parts = {k: v for k, v in parts.items() if k not in _EDITION_DATA_BY_UNIT
                 and not k.startswith('BJT, capa')}
        parts['motor de sandhi'] = _fingerprint_of(_sandhi_engine())
        parts['por unidad'] = repr((sorted(_READERS_BY_UNIT), _gretil_transcribed_repr()))
    parts['código del cotejo'] = _fingerprint_of(code)
    parts['tablas del cotejo'] = _fingerprint_of([project_path(x) for x in (
        'foureditions.json', 'bjt-tree.json', 'ce-apparatus-sigla.json')]
        + [project_path('data', 'support', 'ce-peyyala.json'),
           os.path.join(workspace_root(), 'data', 'units', 'ce-ventanas.json'),
           project_path('editorial', 'cotejo', 'tramos-bordes.json')])
    parts['interruptores'] = repr((NEST, HARMONIZE, THROUGHOUT, DOUBLE_VYA_SPELLING, CROSS_BLOCK, VRI_VL, SUBVARIANTS,
                                    os.environ.get('FOUREDITIONS_MS', '1'),
                                    os.environ.get('FOUREDITIONS_KE', '1'), own_path.ON,
                                    # the collation windows of PLAN-ediciones-sin-decir.md
                                    # (on by default since 2026-11-25, Jorge's order)
                                    os.environ.get('FOUREDITIONS_MS_SPAN', '1'),
                                    os.environ.get('FOUREDITIONS_KE_SPAN', '1'),
                                    os.environ.get('FOUREDITIONS_CE_WINDOWS', '1'),
                                    sorted(a for a in argv if a.startswith('--with-'))))
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]


def _what_changed(now: dict, before: dict) -> list:
    return [k for k in now if now[k] != before.get(k)] + [k for k in before if k not in now]


def main(argv: list) -> int:
    """Wrap `_main` to supply the unproved-claim filter's collation directory
    only when multiple rounds are needed, removing it on completion."""
    global PROGRESS
    if '--progress' in argv:
        PROGRESS = True
    complete = '--all' in argv and '--apply-truth' not in argv
    if complete and '--seal' in argv:
        # Record the CURRENT fingerprint as the latest generation WITHOUT regenerating:
        # the caller asserts that intervening changes do not affect XML (comments,
        # fingerprinting itself). Record date and changes in the file. An incorrect
        # assertion silently makes XML diverge from current code;
        # `--force` permits recovery.
        import datetime
        now = entries_fingerprint(argv)
        anterior = {}
        try:
            with open(FINGERPRINT, encoding='utf-8') as fh:
                anterior = json.load(fh).get('partes', {})
        except (OSError, ValueError):
            pass
        change = _what_changed(now, anterior)
        with open(FINGERPRINT, 'w', encoding='utf-8') as fh:
            json.dump({'hecho': datetime.datetime.now().isoformat(timespec='seconds'),
                       'sellada_sin_regenerar': {'cambiaba': change},
                       'partes': now}, fh, ensure_ascii=False, indent=1)
            fh.write('\n')
        print('Fingerprint sealed without regenerating. Changes marked as non-XML-affecting: '
              + (', '.join(change) or 'none'), file=sys.stderr)
        return 0
    fingerprint = None
    if complete:
        fingerprint = entries_fingerprint(argv)
        anterior = None
        try:
            with open(FINGERPRINT, encoding='utf-8') as fh:
                anterior = json.load(fh)['partes']
        except (OSError, ValueError, KeyError):
            pass
        if anterior is not None and '--force' not in argv and not _what_changed(fingerprint, anterior):
            print('Nothing changed since the last complete build (code, editions, '
                  'corrections, tables, index, DPD and options): XML would be identical. '
                  'Use --force to regenerate anyway.', file=sys.stderr)
            return 0
        if anterior is not None and '--force' not in argv:
            print('Changed: ' + ', '.join(_what_changed(fingerprint, anterior)), file=sys.stderr, flush=True)
    if '--all' in argv or any(not a.startswith('-') for a in argv):
        from foureditions.cli import build_cython
        build_cython.require_compiled()         # no regeneration in pure Python (2026-12-13)
    if '--no-cache' in argv:
        os.environ['COLACIONADA_SIN_CACHE'] = '1'
    propia = None
    by_unit_pending, trusted_here = None, False
    if ('--all' in argv and '--no-review' not in argv and '--no-filter' not in argv
            and '--apply-truth' not in argv and 'COLACIONADA_CACHE' not in os.environ
            and os.environ.get('COLACIONADA_SIN_CACHE') != '1'):
        # **Cache collation ACROSS executions** (Jorge, 2026-10-16: "at least 25 minutes
        # per change is inefficient"), in one directory per collation fingerprint
        # (`collation_fingerprint`). Reuse unchanged inputs; changed inputs select
        # a different directory and trigger collation. Retain only the current
        # fingerprint's directory.
        key = collation_fingerprint(argv)
        root_c = project_path('.cache-cotejo')
        os.makedirs(root_c, exist_ok=True)
        if 'FOUREDITIONS_SALIDAS' in os.environ:
            # separate generation: retain old records for review of published XML;
            # remove them on publication (`regenerate_separately`)
            with open(os.path.join(os.environ['FOUREDITIONS_SALIDAS'], 'cotejo-vigente'), 'w') as fh:
                fh.write(key)
            # write current records alongside other generation output —in RAM if
            # `REGENERATION` is there—, starting from existing disk records with this
            # fingerprint; `regenerate_separately` flushes them on completion, successful or not
            folder = os.path.join(os.environ['FOUREDITIONS_SALIDAS'], 'cache-cotejo', key)
            if not os.path.isdir(folder):
                if os.path.isdir(os.path.join(root_c, key)):
                    shutil.copytree(os.path.join(root_c, key), folder)
                else:
                    os.makedirs(folder)
        else:
            for old in os.listdir(root_c):
                if old != key and os.path.isdir(os.path.join(root_c, old)):
                    shutil.rmtree(os.path.join(root_c, old), ignore_errors=True)
            folder = os.path.join(root_c, key)
            os.makedirs(folder, exist_ok=True)
        os.environ['COLACIONADA_CACHE'] = folder
        if PER_UNIT:
            mark = os.path.join(folder, BY_UNIT_MARK)
            now = by_unit_inputs(argv, fingerprint)
            try:
                with open(mark, encoding='utf-8') as fh:
                    before = fh.read().strip()
            except OSError:
                before = None
            if before == now:
                os.environ[TRUSTED_KEYS] = '1'
                trusted_here = True
            else:
                # removed BEFORE collating: a run that fails halfway leaves no mark vouching for
                # actas made from other inputs
                if before is not None:
                    os.remove(mark)
                by_unit_pending = (mark, now)
            print(f'entradas por unidad: {"las mismas, no se calculan claves" if before == now else "cambiaron, se comprueba la clave de cada unidad"}',
                  file=sys.stderr, flush=True)
        print(f'cotejo guardado: {key} ({sum(n.endswith(".pkl") for n in os.listdir(folder))} '
              f'unidades ya cotejadas, en {folder})', file=sys.stderr, flush=True)
    rounds = None
    if ('--all' in argv and '--no-review' not in argv and '--no-filter' not in argv
            and '--apply-truth' not in argv and ROUNDS_FOLDER not in os.environ
            and os.environ.get('COLACIONADA_SIN_CACHE') != '1'):
        # one folder per execution, beside its other output (in RAM when that is): the filter
        # rounds, run as subprocesses, inherit it (`_apparatus_of_round`)
        rounds = tempfile.mkdtemp(prefix='rounds-', dir=os.environ.get('FOUREDITIONS_SALIDAS'))
        os.environ[ROUNDS_FOLDER] = rounds
    try:
        r = _main(argv)
        if r == 0 and by_unit_pending:
            mark, now = by_unit_pending
            with open(mark + f'.{os.getpid()}', 'w', encoding='utf-8') as fh:
                fh.write(now + '\n')
            os.replace(mark + f'.{os.getpid()}', mark)
        if complete and r == 0 and fingerprint is not None:
            # fingerprint from BEFORE generation: intervening changes ensure a mismatch
            # and regeneration on the next invocation
            import datetime
            with open(FINGERPRINT, 'w', encoding='utf-8') as fh:
                json.dump({'hecho': datetime.datetime.now().isoformat(timespec='seconds'),
                           'partes': fingerprint}, fh, ensure_ascii=False, indent=1)
                fh.write('\n')
        return r
    finally:
        if rounds:
            os.environ.pop(ROUNDS_FOLDER, None)
            shutil.rmtree(rounds, ignore_errors=True)
        if propia:
            os.environ.pop('COLACIONADA_CACHE', None)
            shutil.rmtree(propia, ignore_errors=True)
        elif '--all' in argv and '--apply-truth' not in argv:
            os.environ.pop('COLACIONADA_CACHE', None)
        if trusted_here:
            os.environ.pop(TRUSTED_KEYS, None)


def _main(argv: list) -> int:
    only = None
    if '--unit' in argv:
        k = argv.index('--unit')
        only = (argv[k + 1],)
        argv = argv[:k] + argv[k + 2:]
    names = nikaya_files() if '--all' in argv else \
        [a for a in argv if not a.startswith('-')]
    partial = None
    if '--files' in argv:        # filter round rebuilding only these files
        k = argv.index('--files')
        partial = set(argv[k + 1].split(','))
        argv = argv[:k] + argv[k + 2:]
        names = [n for n in names if n in partial]
    if '--apply-truth' in argv:   # second pass, launched by `--all`
        os.environ['COLACIONADA_VERDAD'] = '1'
        global VERDAD
        VERDAD = True
        _undemonstrated.cache_clear()
        argv = [a for a in argv if a != '--apply-truth']
    if '--with-subvariants' in argv:    # set before distribution: inherited by workers
        os.environ['COLACIONADA_SUBVARIANTES'] = '1'
        globals()['SUBVARIANTS'] = True
    if '--no-review' in argv:     # set before distribution: inherited by workers
        os.environ['COLACIONADA_REVISA'] = '0'
        globals()['REVIEW'] = False
    if '--review-all' in argv:    # ignore cached verdicts: ninety minutes
        os.environ['COLACIONADA_VEREDICTOS'] = '0'
    if '--skip-review' in argv:      # units left unreviewed by this pass
        k = argv.index('--skip-review')
        os.environ['COLACIONADA_NO_REVISAR'] = argv[k + 1]
        argv = argv[:k] + argv[k + 2:]
        names = [a for a in names if a != os.environ['COLACIONADA_NO_REVISAR']]
    if not names:
        print(__doc__.strip())
        return 2
    if len(names) > 1 or partial is not None:
        reports = run_all(names) if names else []
    else:
        reports = [make_file(names[0], only)]
    if '--all' in argv:
        reports = _join_reports(reports, partial)
        broken = [inf for inf in reports if 'archivo' in inf and inf.get('error')]
        if broken:
            print(f'{len(broken)} file(s) could not be assembled: aborting publication',
                  file=sys.stderr, flush=True)
            for inf in broken:
                print(f"  {inf['archivo']}: {inf['error']}", file=sys.stderr, flush=True)
            return 3
    if '--all' in argv and REVIEW:
        print(json.dumps({'revisión': manual_report(reports)}, ensure_ascii=False))
    if '--all' in argv and REVIEW:
        os.makedirs(os.path.dirname(XML_NOTES), exist_ok=True)
        with open(XML_NOTES, 'w', encoding='utf-8') as fh:
            json.dump({k: v for inf in reports
                       for k, v in (inf.get('revisor') or {}).items()},
                      fh, ensure_ascii=False)
    if '--all' in argv and REVIEW and not VERDAD and '--no-filter' not in argv:
        import subprocess
        from foureditions.verification import verify as verifica
        archivo_de = collections.defaultdict(set)
        for n in names:
            for u in units_of(n):
                archivo_de[u['id']].add(n)
        for vuelta in range(ROUNDS):
            _progress(f'round {vuelta + 1}: checking undemonstrated claims…')
            before = _read_json(NOT_DEMONSTRATED) if vuelta else {}
            n = verifica.write_not_demonstrated(accumulate=vuelta > 0)
            print(f'round {vuelta + 1}: {n} undemonstrated claims',
                  file=sys.stderr, flush=True)
            if not n:
                break
            extra = ['--files', ','.join(names)] if partial is not None else []
            if vuelta and ONLY_TOUCHED:
                after = _read_json(NOT_DEMONSTRATED)
                tocados = sorted({f for u, d in after.items() if set(d) - set(before.get(u, {}))
                                  for f in archivo_de.get(u, ())})
                print(f'  rebuilding {len(tocados)} file(s): {", ".join(tocados)}',
                      file=sys.stderr, flush=True)
                if not tocados:
                    # nothing to rebuild: `--files ''` would name no file and return 2,
                    # skipping the final marking (2026-12-07)
                    print(f'after {vuelta + 1} rounds undemonstrated claims remain: XML carries '
                          'them without double or triple agreement', file=sys.stderr, flush=True)
                    break
                extra = ['--files', ','.join(tocados)]
            r = subprocess.run([sys.executable, '-m', "foureditions.apparatus.collated",
                                *[a for a in argv if a != '--no-mark'],
                                '--apply-truth', '--no-mark', *extra]).returncode
            if r:
                return r
        else:
            print(f'after {ROUNDS} rounds undemonstrated claims remain: XML carries '
                  'them without double or triple agreement', file=sys.stderr, flush=True)
        if '--no-mark' not in argv:
            _progress('marking CONCORDANCIA.tsv and `agree3`/`agree2`…')
            verifica.main([])
            _mark_concord()
            _mark_frequency()
            _mark_unknown()
        return 0
    for inf in reports:
        print(json.dumps({k: v for k, v in inf.items()
                          if k not in ('apartadas', 'revisor', 'titulos')},
                         ensure_ascii=False))
    if '--all' in argv and '--no-mark' not in argv:
        from foureditions.verification import verify as verifica
        _progress('marking CONCORDANCIA.tsv and `agree3`/`agree2`…')
        verifica.main([])
        _mark_concord()
        _mark_frequency()
        _mark_unknown()
    return 0


def _mark_concord() -> None:
    """`concord` on every note: the witnesses that read the lemma as the base there,
    verified by two of three routes (`verification/concord.py`, phase 3 of
    PLAN-concordancia-con-la-base.md). Post-processing: it changes no claim, no filter and
    no other attribute."""
    from foureditions.verification import concord
    _progress('marcando `concord`…')
    _progress(f'concord: {json.dumps(concord.run(), ensure_ascii=False)}')


def _mark_unknown() -> None:
    """`unknown` on every note: of each edition the unit collates of which the note says
    nothing, why (`apparatus/unknown.py`, phase 4 of PLAN-ediciones-sin-decir.md).
    Post-processing: it changes no claim, no filter and no other attribute. It says how
    many editions are left of which nothing is known: after a regeneration, none."""
    from foureditions.apparatus import unknown
    _progress('marcando `unknown`…')
    _progress(f'unknown: {json.dumps(unknown.run(), ensure_ascii=False)}')


def _mark_frequency() -> None:
    """`freq` on every reading, from the frequency tables (`apparatus/frequency.py`, a
    post-processing step, 2026-11-24). Without the tables it says so and skips."""
    from foureditions.apparatus import frequency
    if not frequency.have_tables():
        _progress(f'sin tablas de frecuencia en {frequency.FOLDER}: `freq` no se marca '
                  '(bash tools/frecuencias.sh)')
        return
    _progress('marcando `freq`…')
    _progress(f'freq: {frequency.mark(TARGET)}')
    _mark_dop()


def _mark_dop() -> None:
    """The Dictionary of Pāli's wrong readings as `note=""` and `<note type="collation-dop">`
    (`apparatus/dop_marks.py`, post-processing, 2026-11-24)."""
    from foureditions.apparatus import dop_marks
    _progress('marcando las lecturas erróneas del DoP…')
    _progress(f'DoP: {dop_marks.mark(TARGET)}')


#: `False` regenerates the entire corpus every filter round, as before 2026-10-31
ONLY_TOUCHED = os.environ.get('COLACIONADA_VUELTA_ENTERA') != '1'


def _read_json(path: str) -> dict:
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _join_reports(reports: list, parcial) -> list:
    """Full-corpus reports in file order: current generation plus previous
    cached reports for files omitted by partial generation (`--archivos`).
    Cache the result for the next round."""
    import pickle
    if parcial is not None:
        try:
            with open(REPORTS_BY_FILE, 'rb') as fh:
                previos = pickle.load(fh)
        except FileNotFoundError:
            previos = []
        nuevos = {inf['archivo']: inf for inf in reports if 'archivo' in inf}
        sueltos = [inf for inf in reports if 'archivo' not in inf]
        # regenerated files' unit errors are the current ones
        redone = {u['id'] for a in parcial for u in units_of(a)}
        sueltos += [inf for inf in previos if 'archivo' not in inf
                    and inf.get('unidad') not in redone]
        reports = [nuevos.pop(inf['archivo'], inf) for inf in previos if 'archivo' in inf]
        reports += list(nuevos.values()) + sueltos
    os.makedirs(os.path.dirname(REPORTS_BY_FILE), exist_ok=True)
    with open(REPORTS_BY_FILE + '.tmp', 'wb') as fh:
        pickle.dump(reports, fh)
    os.replace(REPORTS_BY_FILE + '.tmp', REPORTS_BY_FILE)
    return reports


def _in_ram(minimum: int = 3 << 30) -> str:
    """**Regeneration runs in RAM until publication** (Jorge, 2026-11-01:
    "the entire process must run in RAM until writing"). `/dev/shm` is tmpfs:
    XML copies, filter rounds, reports and collation records are written
    there; final publication goes to disk, along with the collation cache,
    also flushed on failure to preserve completed work. Without tmpfs or
    `minimo` free bytes, use disk."""
    shm = '/dev/shm'
    try:
        libre = os.statvfs(shm)
        if libre.f_bavail * libre.f_frsize >= minimum:
            return os.path.join(shm, f'foureditions-regeneracion-{os.getuid()}')
    except OSError:
        pass
    return project_path('.regeneracion')


REGENERATION = _in_ram()




def _dump_cache(clave: str) -> int:
    """Copy RAM collation records to disk (`.cache-cotejo/<key>/`)."""
    en_ram = os.path.join(REGENERATION, 'cache-cotejo', clave)
    if not os.path.isdir(en_ram):
        return 0
    en_disco = project_path('.cache-cotejo', clave)
    os.makedirs(en_disco, exist_ok=True)
    n = 0
    # the mark of the by-unit inputs: copied if the run left it, removed on disk if not (the
    # actas copied below may come from other inputs)
    if os.path.exists(os.path.join(en_ram, BY_UNIT_MARK)):
        _publish_copy(os.path.join(en_ram, BY_UNIT_MARK), os.path.join(en_disco, BY_UNIT_MARK))
    elif os.path.exists(os.path.join(en_disco, BY_UNIT_MARK)):
        os.remove(os.path.join(en_disco, BY_UNIT_MARK))
    for name in os.listdir(en_ram):
        origin, target = os.path.join(en_ram, name), os.path.join(en_disco, name)
        if name.endswith(('.pkl', '.pkl.clave')) and not (
                os.path.exists(target) and os.path.getsize(target) == os.path.getsize(origin)
                and os.path.getmtime(target) >= os.path.getmtime(origin)):
            _publish_copy(origin, target)
            n += 1
    return n


#: `informes/` material produced by regeneration and consumed by review
_PUBLISHED_REPORTS = ('notas-del-xml.json', 'no-demostradas.json', 'veredictos-por-unidad.json')


def regenerate_separately(argv: list) -> int:
    """**Regeneration leaves published output untouched until completion**
    (Jorge, 2026-10-27: "review depends directly on current JSON and other
    content; regeneration can proceed while work continues with existing data").

    Copy `tipitaka-collated/` and regenerated `informes/` content to
    `REGENERATION` (in RAM, `/dev/shm`, if space permits: `_in_ram`). Run
    `main` in another process writing there (`FOUREDITIONS_SALIDAS`); on
    success only, publish changed files with `os.replace` and remove old
    collation records. Review pages meanwhile read XML, reports and records
    from the last completed generation. On failure, publish nothing and
    retain work under `.regeneracion/` for inspection."""
    global PROGRESS
    if '--progress' in argv:
        PROGRESS = True
    import filecmp
    import subprocess
    from foureditions.apparatus import compounds
    # Without DPD, compound elision silently falls back to letter-based elision, invisible
    # to fingerprinting if the file is unchanged: this happened on 2026-10-31 at 22:31. Refuse.
    if not compounds.LEXICON.known('cittassa'):
        print('No se puede leer el DPD (compuestos.LEXICO): no se regenera.', file=sys.stderr)
        return 1
    # The GRETIL layer is read by every collation: a corrupt entry would reach the whole XML.
    from foureditions.review import layer_health
    try:
        layer_health.require()
    except layer_health.LayerUnhealthy as error:
        print(f'{error}\nNo se regenera: la capa de GRETIL no está sana '
              '(python -m foureditions.review.layer_health).', file=sys.stderr)
        return 1
    mark = os.path.join(REGENERATION, 'EN-CURSO')
    if os.path.exists(mark):
        try:
            with open(mark) as fh:
                os.kill(int(fh.read().split()[0]), 0)
            print(f'Ya hay una regeneración en curso ({mark}).', file=sys.stderr)
            return 1
        except (OSError, ValueError, IndexError):
            pass                    # stale marker from a generation no longer running
    _progress(f'preparando {REGENERATION}…')
    shutil.rmtree(REGENERATION, ignore_errors=True)
    published = project_path('tipitaka-collated')
    shutil.copytree(published, os.path.join(REGENERATION, 'tipitaka-collated'))
    os.makedirs(os.path.join(REGENERATION, 'informes'))
    for n in _PUBLISHED_REPORTS:
        if os.path.exists(project_path('informes', n)):
            shutil.copy2(project_path('informes', n), os.path.join(REGENERATION, 'informes', n))
    with open(mark, 'w') as fh:
        fh.write(f'{os.getpid()}\n')
    _progress(f'regeneración en curso (PID {os.getpid()}); el cotejo escribe en {REGENERATION}')
    r = subprocess.run([sys.executable, '-m', "foureditions.apparatus.collated", *argv],
                       env=dict(os.environ, FOUREDITIONS_SALIDAS=REGENERATION)).returncode
    os.remove(mark)
    vigente = os.path.join(REGENERATION, 'cotejo-vigente')
    key = None
    if os.path.exists(vigente):
        with open(vigente) as fh:
            key = fh.read().strip()
        # flush completed collation to disk even on failure, for reuse next time
        n = _dump_cache(key)
        if n:
            print(f'{n} actas del cotejo escritas en .cache-cotejo/{key}', file=sys.stderr)
    if r:
        _progress(f'la regeneración falló ({r}); no se publica nada')
        print(f'La regeneración terminó con error ({r}): no se publica nada; lo hecho '
              f'queda en {REGENERATION}.', file=sys.stderr)
        return r
    _progress('regeneración terminada; publicando…')
    changed = []
    pairs = [(os.path.join(REGENERATION, 'tipitaka-collated', n), os.path.join(published, n))
             for n in sorted(os.listdir(os.path.join(REGENERATION, 'tipitaka-collated')))]
    pairs += [(os.path.join(REGENERATION, 'informes', n), project_path('informes', n))
              for n in _PUBLISHED_REPORTS]
    _progress(f'publicando {len(pairs)} archivos…')
    for new, old in pairs:
        if not os.path.isfile(new):
            continue
        if os.path.exists(old) and filecmp.cmp(new, old, shallow=False):
            continue
        os.makedirs(os.path.dirname(old), exist_ok=True)
        _publish(new, old)
        changed.append(os.path.relpath(old, ROOT))
    if key:
        root_c = project_path('.cache-cotejo')
        for old in os.listdir(root_c):
            if old != key and os.path.isdir(os.path.join(root_c, old)):
                shutil.rmtree(os.path.join(root_c, old), ignore_errors=True)
    shutil.rmtree(REGENERATION, ignore_errors=True)
    print(f'Publicado: {len(changed)} archivos cambiados'
          + (': ' + ', '.join(changed) if len(changed) <= 12 else ''), file=sys.stderr)
    return 0


def _run_as_main():
    _argv = sys.argv[1:]
    keep_to_cores()
    if ('FOUREDITIONS_SALIDAS' in os.environ or 'COLACIONADA_DESTINO' in os.environ
            or '--apply-truth' in _argv or not [a for a in _argv if a != '--force']):
        sys.exit(main(_argv))
    sys.exit(regenerate_separately(_argv))


if __name__ == '__main__':
    _run_as_main()
