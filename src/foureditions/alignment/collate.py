#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""collate — print a unit in the principal edition with its variant apparatus.

PILOT. VRI is the base; the other three editions are witnesses. CollateX
performs collation. Output is a classical critical apparatus: base text,
followed by differing readings with their sigla.

    python3 collate.py "MN 116"
    python3 collate.py "MN 116" --json

Sigla follow customary Pāli scholarship:

    Be  VRI / Chaṭṭha Saṅgāyana (Burmese)      ← base
    Se  Syāmaraṭṭha (Thai)
    Ee  Pali Text Society (European)
    Ce  Buddha Jayanti (Sinhala)

Two qualifications determine the output:

1. **Read VRI from this unit's paragraph to the next unit's paragraph.**
   The table's `cst_ref` identifies only the first, formerly yielding one
   third of MN 116. Use the whole span to make collation comparable.

2. **PTS and BJT citations identify pages**, which also contain other
   units' text. Record claims only where the BASE has a reading; discard
   surrounding excess rather than report an enormous addition.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
from foureditions.config import unit_table

# **This module can run compiled by Cython** (`PLAN-cython-colacion.md`, phase 6; see
# `accelerators/pure.py`): imported, it gives way to its compiled copy when that copy is sealed
# to this very source. The rest of this file then runs in the discarded `.py`, and the sandhi
# engine's model is taken from the compiled module instead of being loaded twice.
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.collate')

import cython                     # its records are C types when compiled (`cython.cclass`)
from .anchors import _increasing, anchors, _ngram_anchors, _walk, align
import collections
import bisect
import dataclasses
import difflib
import functools
import json
import os
import re
import sys
from dataclasses import dataclass
from typing import Optional

# Prefer OUR CollateX copy to the installed one (Jorge, 2026-08-13). Versioned
# under `vendor/collatex`; `vendor/LEEME.md` records its origin and changes.
# Patching `site-packages` would be overwritten by the next `pip install`,
# absent from diffs, and change alignment for unrelated software on this
# machine. Here, history records the change, confined to this project.

from foureditions.sources import bjt as _bjt
from foureditions.alignment import colony
from foureditions.alignment import cython_aligner
from foureditions.alignment import pali_norm as pn
from foureditions.alignment import sequences
from foureditions.alignment import elementary
from foureditions.apparatus import sigla as siglas
from foureditions.sources import pts as _pts

try:                                    # phonological metric for Pāli
    from abugida import distance as _distance, edit_tag as _label
except ImportError:                     # without it, collation works without this reading analysis
    _distance = _label = None

#: **The bundled sandhi splitter, always** (2026-12-03): `sandhi_engine`, inside this
#: repository. A copy installed elsewhere is never used, and a missing one is an error:
#: without it SN I has 4,346 variants instead of 4,332.
SANDHI_IN_C = True
if _COMPILED_MODULE is not None:        # the compiled module already loaded the engine
    _sandhi_c = _COMPILED_MODULE._sandhi_c
else:
    import sandhi_engine as _sandhi_engine
    _sandhi_c = _sandhi_engine.load()
_sandhi = _motor_sandhi = _sandhi_c.rank

#: **One C engine per thread** (2026-11-25). A `sandhi_c.Sandhi` remembers the
#: thread that created it and raises `SandhiError` when called from another; the
#: call below swallowed it and the junction stayed undone. It happened in pool
#: workers that `multiprocessing.Pool(maxtasksperchild=…)` replaces from its
#: handler thread: the child inherits the engine but runs in that thread's ident
#: (bench: MN 70 34 junctions instead of 44, Vin I.33 8 instead of 11, Nidd I 5
#: 9 instead of 13; 150 errors in one Vin I.33 run). `clon()` gives each thread
#: its own workspace over the shared model.
_SANDHI_OF_THREAD = {}


def _sandhi_rank(word: str, k: int):
    if _sandhi_c is None or not SANDHI_IN_C:
        return _motor_sandhi(word, k=k)       # the Python engine: no thread check
    import threading
    tid = threading.get_ident()
    engine = _SANDHI_OF_THREAD.get(tid)
    if engine is None:
        try:
            _sandhi_c.rank('kho', k=1)          # the creating thread uses it as is
            engine = _sandhi_c
        except Exception:
            engine = _sandhi_c.clon()
        _SANDHI_OF_THREAD[tid] = engine
    return engine.rank(word, k=k)

SANDHI_CANDIDATES = 8                   # number of its readings examined

# Derived from `siglas.EDITIONS`: this map and those in `gaia` and `tex`
# formerly duplicated the same information.
SIGLUM = siglas.INTERNAL
BASE = 'vri'

# Four editions. Remove the chosen base from witnesses: if Cᵉ is the base,
# Bᵉ becomes a witness. Treat all alike. No exceptions are needed now that each
# span ends at the NEXT unit's reference. Previously Eᵉ and Cᵉ used a fixed
# two-page window, truncated within units and converting subsequent text
# to "omission" —Cᵉ reached 95 % silence—, requiring suppression.
# Correct windows yield comparable omission proportions across all three
# (Sᵉ 54 %, Eᵉ 59 %, Cᵉ 52 %), making the exception redundant.
WITNESSES = ('vri', 'se', 'ke', 'pts', 'bjt', 'ms')
#: **SuttaCentral Mahāsaṅgīti, fifth witness** (Jorge, 2026-10-15), siglum `Ms`.
#: Obtain text from `ms.py` through the unit's SuttaCentral id link
#: (`ms.link`); cite segments (`mn1:3.2`), not pages.
#: **Enabled by default since phase 6** (2026-10-15), with note verification
#: (`verifica.py`) and exclusion/attestation rules implemented.
#: `FOUREDITIONS_MS=0` disables it, restoring four-edition output.
MS_WITNESS = os.environ.get('FOUREDITIONS_MS', '1') != '0'
#: **Cambodian edition, witness Kᵉ** (2026-11-20, `docs/planes/PLAN-khmer-fase3.md`),
#: collated together with Cᵉ/Eᵉ/Sᵉ (Jorge, DECIDE 3). `FOUREDITIONS_KE=0`
#: leaves it out, to measure what it changes in the other witnesses' notes.
KE_WITNESS = os.environ.get('FOUREDITIONS_KE', '1') != '0'
TABLE = project_path('foureditions.json')


@cython.cclass
@dataclass(frozen=True)
class Variant:
    """A variant location: the base reading and the other witnesses' readings."""
    position: int                       # base word number
    base: str
    readings: dict                      # siglum → reading (empty = silence)
    lectura: dict = None                # siglum → (distance, phonological label)
    abbreviate: tuple = ()                # sigla abbreviating rather than omitting here
    always: tuple = ()                 # sigla reading identically at ALL
                                        # occurrences of the lemma within this unit
    #: Occurrences of THIS span in the unit, for `always` sigla: the scope
    #: declared by the note's count —`(24×)`—. Count the base lemma's literal
    #: form, which readers can independently count. Store here rather than
    #: infer during printing: the collapse decision and count
    #: constitute one datum.
    reach: tuple = ()
    #: Index assigned when pruning retains the entry, returned by composition
    #: in the record (`source`): identity enabling ACCOUNTABILITY —each retained
    #: entry must appear on the page or be counted by a named mechanism—.
    #: Assigned in `tex.poda`, where the list becomes fixed, and survives
    #: subsequent `replace` calls.
    indice: int = None
    #: Entry merged from SEVERAL consecutive columns expressing the same claim
    #: by `tex._una_por_racha`, which has access to the blocks.
    #: `tex._mark` composes it differently: call at the first word, where the
    #: gap begins, underline across the span. Leave omissions already occupying
    #: ONE column unchanged: their lemma governs, and full underlining
    #: covered half a line (measured: 23, 72, 125 words in DN 32).
    run: bool = False
    #: Source locus for each `v.l.` clause (key → locus: `s0201m:19`,
    #: `9:178`, `mn-1:18`). **Lets the reviewer consult sources without the
    #: aligner**: the citation supplies coordinates in the reporting apparatus.
    #: Without it, the reviewer would need to relocate the note, precisely
    #: what it cannot do —it does not share collation coordinates—. Empty for
    #: collation variants, whose source is collation itself.
    citations: dict = None
    #: Sigla writing the FULL passage abbreviated by the base's mark on this
    #: word (N16, `in full`; phase 4 of PLAN-collate-norma.md). Store reading
    #: as `Y passage` for the record and reviewer; `tex` prints
    #: only `in full`, following the model.
    complete: tuple = ()
    #: Those of `complete` that write out only PART of the passage: a mark of their own stands
    #: inside it or at its end (`WRITTEN_IN_PART`; docs/PLAN-peyyalas-ce.md, 2b). The note says
    #: `in full in part`, and the XML `full="partial"`.
    partial: tuple = ()
    #: siglum → how much a witness of `complete` writes there (docs/PLAN-peyyalas-ce.md, 3a):
    #: `{'words': 677, 'from': 'dn-1:266', 'to': 'dn-1:284', 'marks': 4}`. `words` counts the
    #: passage without the marked word; `from` and `to` are the sheets of its first and last word,
    #: as `address` names them, left out when the word has no known origin; `marks`, its own
    #: abbreviation marks, only of those in `partial`.
    extent: dict = None
    #: siglum → the passage it writes out where the marked word itself is another reading
    #: (`HEAD_WORD_APART`): `{'reading': 'paṭilīyati paṭikuṭati…', 'partial': False, 'extent': {…},
    #: 'address': {…}}`. Its `readings` then hold that word alone, a reading like any other, and it
    #: is not in `complete`.
    unfolded: dict = None
    #: Sigla whose OWN abbreviation mark immediately precedes this lemma:
    #: the witness prints the preceding word, marks abbreviation, then falls
    #: silent. Print `inserts …pe…` only here (see `witness_marks`).
    mark: tuple = ()
    #: siglum → THIS witness's page containing the entry, in its citation format
    #: (`mn-1:136`, `MN I 56`). Only page-based witnesses (Eᵉ, Cᵉ), and only
    #: when the word can be traced to its page (`witness_pages`).
    page: dict = None
    #: siglum → word address of the reading in THIS witness (phase B of
    #: PLAN-direccion-por-palabra.md): `{'start': (ref, ordinal), 'end':
    #: (ref, ordinal), 'check': 'literal' | 'division' | 'transformed'}`.
    #: `ref` is the sheet citation (`mn-1:136`, `MN I 56`, `9:178`, `mn1:3.2`)
    #: and `ordinal` the 1-based word number in that sheet's text as
    #: `texts` delivers it (`page_words`). Only readings, never silences.
    #: Readings without provenance are counted in the report, not here.
    address: dict = None
    #: Sigla that read the lemma AS THE BASE here, by Jorge's list of what is
    #: identical (`same_reading`; PLAN-concordancia-con-la-base.md): collated,
    #: with text on every word of the lemma, and not among `readings`. A
    #: witness neither here nor in `readings` is unknown, not concordant.
    concord: tuple = ()
    #: siglum → page of each `concord` witness at the lemma's last word, in its
    #: citation format (as `page`): where the verification looks for it
    #: (phase 3 of PLAN-concordancia-con-la-base.md). Never compared.
    concord_page: dict = None
    #: siglum → what the collation knows of a collated witness on the lemma's words when it is
    #: in neither `readings` nor `concord` (PLAN-ediciones-sin-decir.md, phase 1: the note is
    #: to say of every edition what is known of it). `'om.'` and `'abbr.'`: silent on every
    #: word, an omission or an abbreviation; `'fuera'`: the text read of it for the unit does
    #: not reach the lemma; `'otro'`: text of its own that was not made a reading (a difference
    #: undone before composing — sandhi, division, spelling—, a misaligned one), or silent on
    #: some words and not on others; `'igual'`: a reading that is the base by Jorge's list
    #: (`same_reading`: notation). `None`: nothing of the kind to say.
    quiet: dict = None
    #: Sigla silent here because their edition sends the reader elsewhere for the passage
    #: with an explicit reference (PTS «repeat from Vol. I p. 163 … to p. 167»;
    #: `_referred_spans`). The XML says `Ee:abbreviated-passage` (Jorge, 2026-12-06).
    referred: tuple = ()
    #: siglum → the witness's own text on the lemma where `quiet` says `'otro'` (text of its own
    #: not made a reading), when the rows that carry it cover exactly the lemma's words
    #: (Jorge, 2026-12-08: «tenemos que mostrar lecturas cuando sea posible»): the note may say
    #: of it «spelling or word division only» with the text (`apparatus/unknown.py`).
    other: dict = None
    #: siglum → `(first, last)`: how many words at each end of its reading are the base's, put there
    #: to reach the lemma of a note joined with others' (`_join_apart`), where the per-word map does
    #: not say that the witness has them; and where the reading is nothing else, a third item, the
    #: silence it was (`'om.'`, `'abbr.'`). The reading is compared and scored whole; the XML writes
    #: it without them (`unknown.printed_of`).
    filled: dict = None
    #: siglum → how many routes reach the claim at its place, in the works that are not collated by this
    #: engine (`own_path`); None where the general verification decides.
    proof: dict = None

    @property
    def distance(self):
        """Shortest phonological distance between the base and any reading.

        Provided by `abugida` on a calibrated scale: 0 is alternate spelling
        of the same word, 0.333 vowel lengthening, 0.470 an algebraic change
        (aspiration, voicing, degemination); above 1 indicates another
        reading rather than transmission. None if measurement is unavailable.
        """
        ds = [d for d, _ in (self.lectura or {}).values() if d is not None]
        return min(ds) if ds else None

    def silent(self, siglum: str) -> str:
        """How to describe a witness's absence of text here.

        `om.` asserts omission; a witness abbreviating an earlier formula
        does not omit it, but avoids repeating it. Distinguish these cases
        through the abbreviation mark present before its removal.
        """
        return 'abbr.' if siglum in self.abbreviate else 'om.'

    def __str__(self) -> str:
        parts = ' | '.join(f'{v or self.silent(s)} {s}'
                            for s, v in self.readings.items())
        return f'{self.base or "om."} ] {parts}'


# ---------------------------------------------------------------- texts
#: Project table, read ONCE. Previously its 5.7 MB of JSON was requested on
#: every call: the suite requests it nine times and every consumer —`gaia`,
#: `expansion`, `verdad`, `colmena`, `testimonio`— reread it. Only
#: `build_json.py` writes `foureditions.json`, without using this function,
#: so the cache cannot become stale.
#:
#: **Read-only: consumers must not modify it**. Return the same object to avoid
#: copying 5.7 MB per call; external mutation would affect every consumer.
_TABLE = None


def _units():
    """The table's 6,995 units, already read (cached; do not mutate)."""
    global _TABLE
    if _TABLE is None:
        # shared with the other reader of the table (`config.unit_table`, 2026-11-24)
        from foureditions.config import unit_table
        _TABLE = unit_table.load(TABLE)
    return _TABLE


#: **Cᵉ's titles and colophons reach the collation, marked** (docs/PLAN-titulos.md, phase 2a;
#: 2026-12-12). The BJT page's `text` leaves out its `heading` and `centered` entries, so a VRI
#: title had nothing of the Cᵉ to stand against and took whatever followed (MN 13 n 145: «Cᵉ
#: evaṃ me sutaṃ…» on «cūḷadukkhakkhandhasuttaṃ»). Each sheet is now its entries in order, each
#: normalised and cleaned on its own (`layout_kinds.bjt_sheet`, the same body words), and each
#: word knows what it is (`layout_kinds.kinds`). `False`: the body only, as before.
CE_TITLES_IN = True


def layout_base(units: list, i: int) -> list:
    """Layout of the BASE edition's span, whichever edition it is.

    Return [(type, text)] with compositor-supported types: 'bodytext' prose,
    'gatha1'…'gathalast' verse, 'subhead' heading. Editions encode them
    differently —VRI XML `rend`, BJT entry `type`—; convert them here to
    one representation.
    """
    if BASE == 'vri':
        return layout_vri(units, i)
    if BASE == 'bjt':
        return _layout_bjt(units, i)
    return [('bodytext', texts(units, i).get(BASE, ''))]


_BJT_KIND = {'paragraph': 'bodytext', 'unindented': 'bodytext',
              'gatha': 'gatha1', 'heading': 'subhead', 'centered': 'subhead'}


def _layout_bjt(units: list, i: int) -> list:
    """BJT span from its page to the next unit's page."""
    u = units[i]
    b = u.get('bjt', {})
    end = _until_the_next(units, i, _bjt_page)
    if not b.get('file') or b.get('page') is None or end is None:
        return []
    out = []
    for f, n in _bjt_window(units, i, (b['file'], b['page']), end, MAXIMUM_PAGES):
        p = _bjt.page(f, n)         # BJT page numbers advance by two: the odd ones lack
        if not p:
            continue
        for e in p.entries:
            t = _bjt.clean(e.text)
            if t:
                out.append((_BJT_KIND.get(e.type, 'bodytext'), t))
    return out


def _hint(c: dict) -> Optional[str]:
    """Printed Burmese page disambiguating a repeated paranum."""
    pg = (c.get('pages') or {}).get('myanmar')
    return f"{pg['volume']}.{pg['page']:04d}" if pg else None


UNITS_IT_LOOKS_AT = 50      # rows examined when seeking the span end


_PASSAGES = {}


def _passages(name: str) -> tuple:
    """`(a VRI file's passages, {id of a passage: its place})`, made once while the file stays read: a unit asks
    for some 28 spans, its own and those around it. Not to be changed by who asks."""
    from foureditions.sources import vri as _vri
    first = next(iter(_vri.paragraphs(name)), None)
    got = _PASSAGES.get(name)
    if got is None or not got[0] or got[0][0] is not first:      # not read yet, or read anew
        passages = list(_vri.paragraphs(name))
        if len(_PASSAGES) >= 4:
            _PASSAGES.clear()
        got = _PASSAGES[name] = passages, {id(p): k for k, p in enumerate(passages)}
    return got


def _vri_span(units: list, i: int) -> list:
    """VRI passages forming unit `i`, from its passage to the next unit's.

    The table stores only each unit's START; infer its end from the next
    unit's start. Two measured pitfalls complicate this:

    1. **The next paranum may not occur verbatim in XML.** Ranges ('43-51')
       and subdivisions ('73.3') belong to foureditions, not VRI. Comparing
       raw numbers never stopped the span, consuming the entire file:
       SN 35.33 yielded 62,610 words. Resolve the next unit through
       `vri.paragraph`, like this unit, with its necessary Jātaka/Apadāna
       page hint, correctly falling back to the base passage. Affected
       98 units.

    2. **The next paranum may occur EARLIER.** Table and XML orders may
       differ, or two units may share a passage. This also never stopped:
       SN 45.108 yielded 62,159 words. Compare file POSITIONS rather than
       nonunique numbers; keep searching rows for a genuinely later
       position. Affected 125 units.

    If no subsequent row resolves, this is the file's last unit and extends
    to its end, legitimately for DN 23 or DN 34. If some resolve but none
    follows, the span **cannot be bounded**: return empty rather than the
    entire file. Like `vri.paragraph` on ambiguous numbers, prefer no data
    to invented data.
    """
    from foureditions.sources import vri as _vri
    c = units[i].get('cst', {})
    if not c.get('file') or not c.get('paragraph'):
        return []
    try:
        _vri.file(c['file'])
    except _vri.VRIError:
        return []
    inicio = _vri.paragraph(c['file'], c['paragraph'], page=_hint(c), rango=True)
    if inicio is None:
        return []

    passages, where = _passages(c['file'])
    desde = where.get(id(inicio))
    if desde is None:
        return []

    hasta, some_resolved, siguiente = None, False, None
    for v in units[i + 1:i + 1 + UNITS_IT_LOOKS_AT]:
        d = v.get('cst', {})
        if d.get('file') != c['file'] or not d.get('paragraph'):
            continue
        # **Duplicate rows do not bound spans** (2026-10-31): they repeat units elsewhere
        # (`duplicada:<canonical>`) and inherit those paragraphs. SN 45.105–108 and 111–114
        # are Ogha suttas (paragraphs 171–180): SN 45.104 and 45.110 read through them,
        # ~60 unrelated suttas, with inseparable notes among those of SN 45.139–160
        if any(f.startswith('duplicada:') for f in v.get('flags', ())):
            continue
        p = _vri.paragraph(d['file'], d['paragraph'], page=_hint(d), rango=True)
        if p is None:
            continue
        some_resolved = True
        k = where.get(id(p))
        if hasta is None and k is not None and k > desde:
            hasta, siguiente = k, v
        elif hasta is None:
            continue
        # **A range row does not hide the next unit's title** (2026-12-22): «AN 3.96-98» stands
        # before AN 3.97 on the same paragraph with a title the VRI does not print («Ājānīya
        # 1-2»), so AN 3.96 kept «5. Paṭhamaājānīyasuttaṃ» at its end and its last note fell
        # inside AN 3.97. The row whose title the VRI prints there is the next unit. Also
        # AN 3.143.
        elif k != hasta:
            break
        if any(_title_in(x, v.get('title')) is not None for x in passages[hasta - 1:hasta + 1]):
            siguiente = v
            break

    from foureditions.alignment import own_path
    beyond = own_path.second_file(units[i]['id'])
    if beyond:                           # Paṭṭh IV.1: to the end of this file, and into the next
        return passages[desde:] + list(_vri.paragraphs(beyond[0]))[:beyond[1] + 1]
    if hasta is not None:
        return _before_paragraphless(units, i, _by_title(units[i], siguiente, passages,
                                                                     desde, hasta))
    if not some_resolved:
        return _before_paragraphless(units, i, _by_title(units[i], None, passages,
                                                                     desde, len(passages)))
    return []                           # next unit exists but is not later: cannot bound


#: **A row without a paragraph must not enter the preceding unit** (Jorge, 2026-10-26:
#: "leave it; the code should exclude it from collation"). Vv 33 (Guttilavimāna) lacks
#: a table VRI paragraph, so Vv 32 extended to Vv 34, including its ~300 paragraphs.
#: Leave the table unchanged: end the span at the VRI subheading matching the next
#: row's title ("5. Guttilavimānaṃ", paragraph 326). Without that heading,
#: retain the previous span.
BEFORE_PARAGRAPHLESS = ('Vv',)


def _before_paragraphless(units: list, i: int, tr: list) -> list:
    u = units[i]
    if u.get('book') not in BEFORE_PARAGRAPHLESS or i + 1 >= len(units) or not tr:
        return tr
    v = units[i + 1]
    d = v.get('cst') or {}
    if v.get('book') != u.get('book') or d.get('paragraph') or d.get('file') != u['cst'].get('file'):
        return tr
    for k, p in enumerate(tr):
        j = _title_in(p, v.get('title'))
        if j is not None and (k or j):
            return tr[:k] + ([_cut(p, hasta=j)] if j else [])
    return tr


#: **Bound Sutta Nipāta by headings rather than paragraphs** (Jorge,
#: 2026-10-16). VRI numbers only verses; unnumbered text —a sutta's colophon,
#: the next title and opening prose— belongs to the preceding final verse:
#: paragraph 75 contains Khaggavisāṇa's final verse,
#: "Khaggavisāṇasuttaṃ tatiyaṃ niṭṭhitaṃ", "4. Kasibhāradvājasuttaṃ" and 1.4's
#: "Evaṃ me sutaṃ…". Across 73 units, the title lies in the preceding paragraph
#: in 50, within its own paragraph after the previous sutta in 18, and is not
#: a subheading in 5 (vagga openings). Start at the title's `subhead` block;
#: end the preceding unit immediately before it.
#: **Likewise Cariyāpiṭaka** (2026-10-29): each cariya title ("2. Saṅkhacariyā") belongs
#: to the preceding final verse after its colophon. Across 35 units, each bounded span
#: starts at its title (the three vagga openings at their first verse) and ends at its
#: colophon, or Cp 10/20 at pāramī closing verses; Cp 35 at the book's close.
#: **Likewise Jātaka** (2026-10-29): titles ("51.Mahāsīlavajātakaṃ") occur in the preceding
#: final verse's paragraph after its colophon; each nipāta's first jātaka lacks a title
#: and starts at its first verse.
CUT_BY_TITLE = ('Dhp', 'Snp', 'Thag', 'Thig', 'Cp', 'Ja', 'Vin')
#: **Every book is bounded by its titles** (docs/PLAN-titulos.md, phase 2b; 2026-12-12). In
#: 5,050 units the VRI prints the title before the unit's paragraph number, so the window cut by
#: paragraph left it at the end of the previous unit, where no witness has it (MN 13 n 145:
#: «cūḷadukkhakkhandhasuttaṃ» against «Kᵉ niṭṭhitaṃ», «Cᵉ Eᵉ evaṃ me sutaṃ…»). The rule of
#: `CUT_BY_TITLE` now holds for all books, and a title is found in any of the VRI's title blocks
#: (`TITLE_KINDS`), not only `subhead`. `False`: only the books of `CUT_BY_TITLE`, as before.
CUT_BY_TITLE_ALL = True
TITLE_KINDS = ('subhead', 'chapter', 'title')
#: the title taken from the preceding paragraph carries the pages of the unit's own paragraph,
#: not those where that paragraph began: the start of the span keeps the page mark it had
#: before 2b, which the PTS start rules read (AN 3.112: the title in §111 carried P 262, and
#: the PTS window moved from 263 to 262; 2026-12-12). Not in the books of `CUT_BY_TITLE`, which
#: were cut so before and keep the pages they had (Vin VII.52: the PTS window moved otherwise)
TITLE_PIECE_PAGES = True


def _title_plain(s: str) -> str:
    import unicodedata
    s = re.sub(r'^\s*[\d\-–.() ]+', '', s or '')
    s = unicodedata.normalize('NFD', s.lower()).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', s)


def _title_in(pair, title: str):
    """Index of the `subhead` block in `par` matching `titulo`, or None."""
    t = _title_plain(title)
    for j, (k, b) in enumerate(zip(pair.kinds or (), pair.blocks or ())):
        if (k in TITLE_KINDS if CUT_BY_TITLE_ALL else k == 'subhead') and t \
                and _title_plain(b) == t:
            return j
    return None


def _cut(pair, desde: int = 0, hasta: int = None):
    """Passage retaining only blocks `desde:hasta`, with note positions
    recounted from the first remaining block."""
    bl = pair.blocks[desde:hasta]
    kn = (pair.kinds or ())[desde:hasta]
    before = len(' '.join(pair.blocks[:desde]).split())
    length = len(' '.join(bl).split())
    notes = [(n, w - before) for n, w in zip(pair.notes, pair.note_words or ())
             if before <= w < before + length + (1 if hasta is None else 0)]
    return dataclasses.replace(pair, crudo='\n'.join(bl), blocks=tuple(bl), kinds=tuple(kn),
                               notes=tuple(n for n, _ in notes),
                               note_words=tuple(w for _, w in notes))


def _by_title(u: dict, siguiente, passages: list, desde: int, hasta: int) -> list:
    """`pasajes[desde:hasta]`, bounded by this unit's title and the next
    title in books covered by `CUT_BY_TITLE`."""
    tr = list(passages[desde:hasta])
    if (u.get('book') not in CUT_BY_TITLE and not CUT_BY_TITLE_ALL) or not tr:
        return tr
    title = u.get('title')
    # start: in its paragraph after other text, or in the preceding paragraph
    j = _title_in(tr[0], title)
    if j:
        tr[0] = _cut(tr[0], desde=j)
    elif j is None and desde > 0:
        j = _title_in(passages[desde - 1], title)
        if j is not None:
            piece = _cut(passages[desde - 1], desde=j)
            if TITLE_PIECE_PAGES and CUT_BY_TITLE_ALL and u.get('book') not in CUT_BY_TITLE:
                piece = dataclasses.replace(piece, pages=tr[0].pages)
            tr.insert(0, piece)
    # end: next title, in the last passage or the following one
    if siguiente is not None:
        ts = siguiente.get('title')
        j = _title_in(tr[-1], ts)
        if j is not None:
            if j == 0:
                tr.pop()
            else:
                tr[-1] = _cut(tr[-1], hasta=j)
        elif hasta < len(passages):
            j = _title_in(passages[hasta], ts)
            if j:
                tr.append(_cut(passages[hasta], hasta=j))
    return tr


def complete_vri_text(units: list, i: int) -> Optional[str]:
    """Text of unit `i`'s VRI span. None if it could not be bounded."""
    span = _vri_span(units, i)
    return '\n'.join(p.text for p in span) or None


def layout_vri(units: list, i: int) -> list:
    """Base span using VRI layout: [(rend, text)].

    `rend` is the XML's own type —'bodytext' prose, 'gatha1'…'gathalast'
    stanza lines, 'subhead' heading—, the edition's proposed layout.
    Respecting it distinguishes an edition from a word dump.
    """
    out = []
    for p in _vri_span(units, i):
        out.extend(p.layout)
    return out


def base_paragraphs(units: list, i: int) -> list:
    """PASSAGE NUMBER for each span block, in the same order.

    VRI numbers passages at their start —`<p rend="bodytext" n="1"><hi
    rend="paranum">1</hi>`—, its self-citation reference (`s0201m:178`). Return
    one entry per block, aligned with `layout_base` and `base_directions`.

    **Numbers label PASSAGES, not `<p>` elements**. Two consequences measured
    in `VRI.md`: subsequent unnumbered `<p>` elements share the passage
    number —MN 116 passage 133 has seven blocks—; in verse, the numbered
    `<p>` is **empty**, with text in following `<p rend="gatha…">` elements,
    so transfer the number from its empty block to the first nonempty one.

    Numbers alone are NOT addresses in some books —Jātaka and Apadāna
    restart numbering per section, `VRI.md` §6—, but are within a file,
    and a catalog unit belongs to one file.
    """
    out = []
    if BASE != 'vri':
        return [None for _block in (layout_base(units, i) or [])]
    for p in _vri_span(units, i):
        for _rend, _text in p.layout:
            out.append(p.number)
    return out


def base_blocks(units: list, i: int) -> list:
    """Span blocks with ALL information declared by the edition.

    Return `[(rend, text, address, passage number)]`; address is base page
    and line —`base_directions`—, number the block's passage
    —`base_paragraphs`—. Supply them together because the compositor needs
    them together; separate extraction required three traversals and
    reliance on their agreement.
    """
    out = []
    for (rend, text, direction), paragraph in zip(base_directions(units, i),
                                                 base_paragraphs(units, i)):
        out.append((rend, text, direction, paragraph))
    return out


def base_directions(units: list, i: int) -> list:
    """ADDRESS for each span block: base page and line.

    Return `[(rend, text, 'page,line')]`, one entry per `layout_base` block
    in the same order, giving each apparatus entry the edition's address.

    **Coordinates belong to the BASE, not this composition**, the function's
    purpose (Jorge, 2026-10-04: "the numbering does not follow philological
    standards"). Apparatus addresses use edition page and line —`M I 92,15`
    identifies PTS, not the reprint's sheet—; reledmac's generated number
    belongs to THIS composition. On MN 2, the PDF has four pages versus
    eight base pages; that number identifies nothing outside this document.

    PAGE is the edition's declared printed page (`p.pages['V']`,
    'volume.page' with four page digits); LINE **is the paragraph number
    within that page**, not a physical line: VRI XML has no line breaks,
    only numbered `<p>` paragraphs. Physical lines are absent from the data.
    Explicitly distinguish these: labeling a paragraph a "line" would
    misrepresent the data.
    """
    if BASE != 'vri':
        # Other bases do not declare pages in this form; invent no coordinate:
        # return an empty address, declared by the compositor.
        return [(rend, text, None) for rend, text in layout_base(units, i)]
    out, page, words, vista, abre = [], None, 0, None, 0
    for p in _vri_span(units, i):
        pag = (p.pages or {}).get('V')
        for rend, text in p.layout:
            if pag and pag != vista:
                # On page opening, record its START in collation words.
                vista, page, abre = pag, pag, words
            elif page is None:
                page = pag
            # Store the offset on EVERY page block, not only the first: composition
            # subtracts it from lemma position for a continuous line number;
            # zero offsets on later blocks reversed the subtraction
            # —`1.0010,58` for a lemma opening the page—.
            out.append((rend, text, f'{page}:{abre}' if page else None))
            # Counts MUST use COLLATION words: `tex` counts variant positions on
            # `_for_collation(pn.normalize(...))`, and subtracts this offset from
            # that same count. TEXT words would put the two values in different
            # alphabets —the project's first trap—,
            # shifting the reported line.
            words += len(_for_collation(pn.normalize(text, BASE,
                                                       fold_case=False)).split())
    return out


# Printed-page capacity measured on 300–400 pages per edition: median
# 190 PTS words, 154 BJT words. Deliberately use the LOWER DECILE, not
# the median: a short window turns unreached text into "omission", the
# defect this repairs; an oversized window only adds excess text,
# already handled by collation, which records claims
# only where the BASE reads.
WORDS_PER_PAGE = {'pts': 133, 'bjt': 101}
STEP = {'pts': 1, 'bjt': 2}         # BJT numbers leaves: 196, 198, 200…
MARGIN = 2                          # padding pages on either side
MAXIMUM_PAGES = 12                # default cap if base length is unknown


def limit(edicion: str, words: int) -> int:
    """Maximum page-number advance for a witness window.

    Derived from base-unit length, not a round number: DN 22's 3,773 base
    words cannot fit twelve PTS pages. The old fixed cap reached only one
    third of the unit, reporting the remainder as witness omission.
    Measured DN 22 overlap: line-cited Sᵉ 0.88, page-cited Eᵉ only 0.33.
    """
    if not words:
        return MAXIMUM_PAGES
    sheets = -(-words // WORDS_PER_PAGE[edicion])
    return (sheets + MARGIN) * STEP[edicion]


#: The PTS window passes over rows in quarantine (`_until_the_next`)
PTS_WINDOW_SKIPS_QUARANTINE = True
#: **The BJT window passes over them too** (2026-12-09, Jorge: «Sí, pero que no lo dañe»).
#: «AN 3.37-38», «AN 8.21-22», «AN 10.115-116» begin on the BJT page of AN 3.37, 8.21,
#: 10.115 and cut their Cᵉ span to that one page (0.26-0.45 shared, 99 notes
#: Ce:unavailable). Measured in memory over the whole table: 115 spans change, none
#: falls below `WITNESS_THRESHOLD`, none ends with fewer Cᵉ words than the base; 3 enter.
#: AN 3.37 no longer counts among the three: its row points to p. 260 since 2026-12-09
#: (`bjt:corregida`), and it passes as printed with that one page (0.445); the second page
#: takes it to 0.873.
BJT_WINDOW_SKIPS_QUARANTINE = True
#: **The Cᵉ window crosses into the following files of its book** (2026-12-09). A unit can
#: run past the end of the file its page is in: Vin VIII.56 opens at `vp-pv-2:264` and ends
#: in `vp-pv-14`; Paṭṭh IV.1 goes through `ap-pat-2`, `ap-pat-2-47` and `ap-pat-2-83`. The
#: window read its own file only —10,707 Cᵉ words of a unit of 39,691; 4,824 of 34,470— and
#: the gate set Cᵉ aside there (0.212 and 0.284). Measured over the 191 rows out of quarantine
#: whose window reaches the end of their file (`research/precision/measure_bjt_window.py`,
#: 2026-12-09, 746 s): 142 read other pages, none falls under `WITNESS_THRESHOLD`, none
#: ends with fewer Cᵉ words, and none loses Cᵉ at the gate. Cᵉ enters in Vin VIII.56
#: (0.212 → 0.884) and Paṭṭh IV.1 (0.284 → 0.721), and claims differently in 51 units
#: (readings 13,710 → 22,302; abbreviations 1,015 → 3,139). Its larger text moves the
#: alignment of the other editions in 14 units: 419 sites are said in another note and 49
#: stop being said (`bjt_window_silent.tsv`; 27 of them are said again within 40 words, the
#: rest are Mᵉ compound abbreviations at a heading, sandhi spellings and three omissions).
BJT_WINDOW_CROSSES_FILES = True


def _vri_start(u: dict):
    """Where a unit begins in the VRI: (file, paragraph), or None."""
    c = u.get('cst') or {}
    return (c.get('file'), str(c.get('paragraph'))) if c.get('file') else None



#: **Released from quarantine** (Jorge, 2026-12-08: «sácalas de la cuarentena, ya están ok»).
#: Units the table puts in quarantine (`flags`) that are collated and published all the same,
#: read case by case: SN 34.35-40 and SN 24.39 (quarantined for their Thai span, `ke:ausente`).
QUARANTINE_RELEASED = frozenset({'SN 34.35-40', 'SN 24.39'})


def in_quarantine(u: dict) -> bool:
    """The unit is left out of the collation: in quarantine and not released."""
    return 'quarantine' in (u.get('flags') or ()) and u.get('id') not in QUARANTINE_RELEASED


def released(u: dict) -> bool:
    """The row was in quarantine and is collated, by the layer of `quarantine_release`."""
    return unit_table.RELEASED_FLAG in (u.get('flags') or ())


def passed_over(v: dict, u: dict) -> bool:
    """Where the row `v` begins is not where `u`, before it, ends: `v` is in quarantine, or was, and `u` was not. The pages
    of a released row are less sure (2026-12-29): bounded by AN 4.18, AN 4.17 lost its last lines, and by SN 54.16, SN
    54.15 got six false omissions of Eᵉ. Two released rows do bound each other: AN 10.19 took the text of AN 10.20."""
    return in_quarantine(v) or released(v) and not released(u)


def _until_the_next(units: list, i: int, pagina,
                        limit_: int = MAXIMUM_PAGES, same_start_bounds: bool = True,
                        skip_quarantine: bool = False) -> Optional[int]:
    """End of unit `i`, inferred from the next unit's START.

    The table stores only starts, sufficient since one unit ends where the
    next begins. `page(u)` returns this edition's (book, page), or None
    if the unit lacks it.

    Include the next unit's starting page, usually also containing this
    unit's end. Prevent SHORTFALL rather than excess: premature truncation
    turns all subsequent text into "omission".

    If the next unit does NOT bound the span —different volume, backward
    page, or absent—, extend to `tope_`. Previously only two pages were
    read, truncating 46 PTS and 272 BJT volume-final units: DN 23 has
    6,610 base words but Eᵉ supplied 190, Cᵉ 124. Excess is harmless:
    nonexistent pages are skipped, extra text handled by collation.
    Shortfall invents omissions.

    `same_start_bounds=False` (the PTS window) also passes over rows in quarantine (2026-12-07):
    they are not collated, and they duplicate a VRI unit under the PTS's numbering with their
    own citation. «AN 3.37-38» (A i 142,14) cut AN 3.37's window to p. 142: 169 Eᵉ words for
    287 of the base, the rest Ee:unavailable; likewise AN 10.115, 8.21, 5.205 (86 notes).

    `same_start_bounds=False` (the PTS window): a following row that begins at the same VRI
    paragraph and has no PTS citation of its own does not bound the unit (2026-12-07). «AN 2.1-10» begins where AN 2.1 does and
    has no PTS citation; since its page is taken from the VRI mark (`PTS_SNAN_UNCITED_BY_VRI`)
    it is AN 2.1's own page, and it cut AN 2.1's window to that page: 102 Eᵉ words for 313
    of the base, 0.205 shared, Eᵉ out. Rows with a PTS citation of their own bound as before.
    """
    aqui = pagina(units[i])
    start = None if same_start_bounds else _vri_start(units[i])
    if aqui is None:
        return None
    book, desde = aqui
    for v in units[i + 1:]:
        if (skip_quarantine or (not same_start_bounds and PTS_WINDOW_SKIPS_QUARANTINE)) \
                and passed_over(v, units[i]):
            continue                    # not collated: a duplicate under the PTS's numbering
        if start is not None and _vri_start(v) == start and not (v.get('pts') or {}).get('ref'):
            continue                    # begins where this unit does, paged by the VRI mark only
        there = pagina(v)
        if there is None:
            continue
        book2, hasta = there
        if book2 != book:
            break                       # volume change: does not bound the span
        if hasta >= desde:
            return min(hasta, desde + limit_)
        break                           # next unit goes backwards: does not bound the span
    return desde + limit_


def _bjt_next_row(units: list, i: int):
    """The first later row with a BJT page, over the rows in quarantine as the window
    passes over them: the row `_until_the_next` stops at for `_bjt_page`. None if none."""
    for v in units[i + 1:]:
        if BJT_WINDOW_SKIPS_QUARANTINE and passed_over(v, units[i]):
            continue
        if _bjt_page(v) is not None:
            return v
    return None


#: **The Cᵉ window goes on to the unit's closing** (docs/PLAN-peyyalas-ce.md, S1; 2026-12-23).
#: The cap on the pages (`limit`) is counted from the words of the base, and where the base
#: abbreviates and Cᵉ writes out it falls short: DN 11, 1,714 words in the VRI, was read to
#: p. 522 of a text that closes on p. 538, and DN 12 to p. 578 of one that closes on p. 592. Where
#: the cap comes before the next unit's page (or the end of the file, if the next unit is not in
#: it), the last `CLOSING_WORDS` words of the base are looked for in the pages left out: the
#: window goes on to the page that brings `CLOSING_GAIN` or more of their three-word sequences,
#: none of them read before. Measured over the whole table: 48 units with the cap first; five gain
#: from 0.40 up (DN 11, DN 12, AN 4.100, AN 5.10, AN 10.197) and the other 43, 0.14 at most —the
#: next page can be far, SN 35.86: 132 → 176—, and keep their window.
#: `False`: the cap cuts always, as before.
BJT_WINDOW_REACHES_CLOSING = True
CLOSING_WORDS = 40
CLOSING_GAIN = 1 / 3
#: **Notice of the cap** (S2): report key → last page read, the page that bounds the unit and
#: the page of the closing, if it was found.
BJT_CAP_NOTICE = 'ventana de Cᵉ cortada por el tope'


def _closing_sequences(text: str, edicion: str, last: int = 0) -> set:
    """Three-word sequences of a text —of its `last` words, if given— in the comparison
    spelling, without the marks of abbreviation."""
    ws = [canonical_sandhi(w) for w in _for_collation(pn.normalize(text, edicion)).split()
          if '…' not in w]
    ws = ws[-last:] if last else ws
    return {tuple(ws[k:k + 3]) for k in range(len(ws) - 2)}


def _closing_page(file: str, start: int, end: int, bound: int, base: str) -> Optional[int]:
    """The page after `end`, up to `bound`, that brings the closing of `base`; None if none."""
    closing = _closing_sequences(base, 'vri', CLOSING_WORDS)
    if not closing:
        return None

    def of(n: int) -> set:
        # `crudo`, not `text`: `text` declares the page's corrections, and this one may not be read
        p = _bjt.page(file, n)
        return _closing_sequences(_bjt.clean(p.crudo), 'bjt') & closing if p else set()
    left = closing.difference(*(of(n) for n in range(start, end + 1)))
    if len(left) < CLOSING_GAIN * len(closing):
        return None                     # what is not read is too little to go on for
    best, page = max(((len(of(n) & left), n) for n in range(end + 1, bound + 1)), default=(0, 0))
    return page if best >= CLOSING_GAIN * len(closing) else None


#: **The windows of Cᵉ, worked out beforehand** (2026-12-25, Jorge: «lograr la alineación completa y
#: precisa entre las ventanas de Ce y Be… Puedes usar o crear datos preprocesados»;
#: docs/PLAN-ventanas-ce.md). `data/units/ce-ventanas.json` (`ce_windows`) says, for each unit, the first
#: and the last word of Cᵉ, from the two editions aligned word by word over the whole book. Where a
#: unit has its row, its sheets are read and its window is cut there, and neither the page of the
#: table, nor the anchors, nor the titles are asked. A row whose words have moved is not used: the
#: unit keeps the rule below, and it is counted (`ce_windows.STALE`). The addresses count the words
#: of the sheet with its titles, so it needs `CE_TITLES_IN`. `FOUREDITIONS_CE_WINDOWS=0`: as before.
CE_WINDOWS = os.environ.get('FOUREDITIONS_CE_WINDOWS', '1') != '0'


def _ce_windows():
    """The module of the prepared windows, or None if they are not used."""
    if not (CE_WINDOWS and CE_TITLES_IN):
        return None
    from foureditions.alignment import ce_windows
    return ce_windows


def _bjt_end(units: list, i: int, words: int, report: Optional[dict] = None) -> Optional[int]:
    """Last page number of unit `i`'s BJT window in its own file: the next unit's page or the
    cap, whichever comes first, and past the cap to the unit's closing
    (`BJT_WINDOW_REACHES_CLOSING`). The collation and `testimony` read the same window."""
    prepared = _ce_windows()
    if prepared and (sheets := prepared.sheets(units[i].get('id'))):
        return sheets[-1][1]            # `_bjt_window` gives those same sheets
    end = _until_the_next(units, i, _bjt_page, limit('bjt', words),
                          skip_quarantine=BJT_WINDOW_SKIPS_QUARANTINE)
    if end is None:
        return None
    file, start = _bjt_page(units[i])
    row = _bjt_next_row(units, i)
    there = _bjt_page(row) if row else None
    bound = there[1] if there and there[0] == file and there[1] >= start \
        else _bjt.book(file).last_page
    if end >= bound:
        return end
    found = _closing_page(file, start, end, bound, complete_vri_text(units, i) or '') \
        if BJT_WINDOW_REACHES_CLOSING else None
    if report is not None:
        report[BJT_CAP_NOTICE] = {'tope': f'{file}:{end}', 'límite de la unidad': f'{file}:{bound}',
                                  'cierre': f'{file}:{found}' if found else 'no encontrado'}
    return found or end


def _bjt_window(units: list, i: int, pb: tuple, end_b: int, tope: int) -> list:
    """`[(file, page)]` of a unit's BJT window, in reading order.

    From the unit's page to `end_b`, in its own file, as always. A unit may run past the
    end of that file —Vin VIII.56 opens at `vp-pv-2:264` and ends in `vp-pv-14`; Paṭṭh
    IV.1 goes through three files—: the window then follows on through the book's next
    files (`bjt.following`), every page under its own file, up to the `tope` page numbers
    counted in pages. The next unit's file is read up to its page, as its own file would
    be; a next unit in another book bounds nothing, and the last unit of a book reads on
    to the budget (`BJT_WINDOW_CROSSES_FILES`). Only asked when the window reaches the
    end of its file and the next unit is not in it.

    With `CE_WINDOWS`, the sheets of the unit's prepared window, and nothing else is asked.
    """
    prepared = _ce_windows()
    if prepared and (sheets := prepared.sheets(units[i].get('id'))):
        return sheets
    step0 = _bjt.step(pb[0])
    out = [(pb[0], n) for n in range(pb[1], end_b + 1)]
    aqui = _bjt_page(sig) if (sig := _bjt_next_row(units, i)) else None
    if not BJT_WINDOW_CROSSES_FILES or end_b < _bjt.book(pb[0]).last_page \
            or (aqui and aqui[0] == pb[0] and aqui[1] >= pb[1]):
        return out
    budget = tope // STEP['bjt']
    leidas = -(-(min(end_b, _bjt.book(pb[0]).last_page) - pb[1] + 1) // step0)
    for f in _bjt.following(pb[0]):
        b = _bjt.book(f)
        last = min(b.last_page, aqui[1]) if aqui and aqui[0] == f else b.last_page
        for n in range(b.first_page, last + 1, _bjt.step(f)):   # its pages, not every number
            out.append((f, n))
            leidas += 1
        if aqui and aqui[0] == f:
            break                       # the next unit opens in this file: no further
        if leidas >= budget:
            break
    return out


#: Correct the PTS starting page using VRI marks (`texts`)
VRI_PTS_PAGE = True
#: **PTS starting page, per unit** (2026-12-07, Jorge: «si»). Units whose table citation
#: names the wrong page and whose VRI mark cannot correct it, read case by case.
#: AN 2.231-246 (Rāgapeyyāla) cites A I 101, which opens the Tikanipāta; the text is on
#: A I 100 («3. Rāgassa bhikkhave abhiññāya…»), as the VRI mark says (1.100). Its VRI
#: span cannot be bounded (the next rows follow SuttaCentral's numbering), so
#: `VRI_PTS_PAGE` never reads that mark. Eᵉ was left out: 1 note Ee:unavailable.
PTS_START_EXCEPTIONS = {'AN 2.231-246': 100}
#: **Books whose VRI P marks refer to an edition other than GRETIL's** (2026-10-29):
#: Cariyāpiṭaka (pp. 73–102 versus 1–37), Buddhavaṃsa (pp. 1–68, Morris, versus 1–102,
#: Jayawickrama). These marks do not locate the window start; Cp never triggered the
#: adjustment (its mark is later), Bv did (Bv 3, 4…).
PTS_OTHER_PAGINATION = ('Cp', 'Bv')
#: **Likewise Dhp, Vv, Pv and Khp** (2026-12-22, docs/PLAN-localizacion.md, phase 1). `_pts_page`
#: already reads their page from GRETIL's own labels because the VRI marks another edition
#: (matches measured there: 2/60, 27/84, 12/50), but `texts` still moved the start 2–20 pages back
#: by those marks: Dhp 129-145 opened 18 pages early, on a page with 1 % of its opening, the
#: table's page holding all of it. `False`: only `PTS_OTHER_PAGINATION`, as before.
PTS_START_FOREIGN_OUT = False
PTS_FOREIGN_MARKS = ('Dhp', 'Vv', 'Pv', 'Khp')
#: **The mark of the unit's own paragraph** (2026-12-22). The span opens with the title, cut from
#: the end of the paragraph BEFORE, and in the books of `CUT_BY_TITLE` that piece keeps the page
#: where that paragraph began: the start moved back to it (62 units of the Vinaya, 2–20 pages;
#: Vin IV.17 kept 1,692 Eᵉ words for 952 of the base). The piece keeps its pages, which are also
#: the base's addresses (`base_directions`); only the PTS start reads the unit's own paragraph.
#: `False`: the mark of the span's first piece, as before.
PTS_START_OWN_MARK = False
#: **A move of 2–20 pages needs evidence** (2026-12-22), as one page and more than 20 already do:
#: where the table's page and the next hold more of the unit's opening than the VRI's and the next
#: by `PTS_OPENING_MARGIN`, the table's stays (SN 47.1). Two pages read together: an opening at a
#: page's foot runs into the next, and the sutta after may repeat it whole (AN 3.88: 0.49 and 0.66
#: on its own pages 232 and 233, 0.93 on the next sutta's). Compared, not asked for a minimum, which
#: SN 45.84 would not reach on its own page. Without a clear difference it moves as
#: before —missing text would turn into omissions— and the report says so. `False`: always moves.
PTS_START_EVIDENCE = False
#: the three, for `research/precision/measure_pts_start.py`
PTS_START_SWITCHES = ('PTS_START_FOREIGN_OUT', 'PTS_START_OWN_MARK', 'PTS_START_EVIDENCE')


#: **Sutta Nipāta uses the VRI mark** (Jorge, 2026-10-16). The table cites PTS
#: Sn by sutta number (`Sn 1.1`), not page, previously yielding an empty window.
#: Use the PTS page marked in the unit's first VRI paragraph (`cst.pages.pts`).
#: Across 55 catalog units, the sutta starts on that page in 42, the next in 11,
#: across both in 2, never the preceding page. Thus the window through the next
#: unit always contains it;
#: collation trims excess.
PTS_SN_BY_VRI = True
_SN_PTS = 26                # Sutta Nipāta book in `pts`
#: Likewise Thag/Thig, cited by verse (`Th 1`, `Thī 31`):
#: `pts` book 29 is "Th & Th" (Thag pp. 1–115, Thig pp. 123–174).
PTS_TH_BY_VRI = True
_TH_PTS = 29
#: Likewise Udāna (2026-10-26), cited by sutta (`Ud 1.1`). VRI P marks DO refer to
#: GRETIL's edition (Steinthal 1885): across 80 suttas, 74 start on the marked page,
#: 6 one page later; the mark is never after the start.
PTS_UD_BY_VRI = True
_UD_PTS = 24
#: Likewise Itivuttaka (2026-10-26), cited as `It 5`; VRI P marks refer to GRETIL's
#: edition (Windisch 1889). Across 112 suttas, starts occur on the marked page
#: in 106 and one page later in 6, never before the marked page.
PTS_IT_BY_VRI = True
_IT_PTS = 25
#: Likewise Thī-apadāna (2026-10-26), `Thī-ap 2`: VRI P marks refer to GRETIL's edition
#: (Lilley, book 40, complete Apadāna). Across 40 units, 34 start on the marked page,
#: 6 one page later, never earlier.
PTS_THIAP_BY_VRI = True
_AP_PTS = 40
#: Likewise Paṭisambhidāmagga (2026-10-29), `Ps 1.1`: two `pts` volumes (Patis I and II);
#: VRI P marks refer to GRETIL's Taylor edition. Across 30 kathā, the first GRETIL label
#: (`Paṭis_I,II…`) occurs one page after VRI's mark in 29 (title on the preceding page);
#: Indriyakathā is the exception: VRI marks volume I's final page (196),
#: whereas GRETIL opens volume II (p. 1).
PTS_PS_BY_VRI = True
PS_OTHER_VOLUME = {'Ps 1.4': ('Patis II', 1)}
#: Likewise Milindapañha (2026-10-30), page-cited (`Mil 25`), with VRI P marks using
#: GRETIL's Trenckner pagination. Across 248 sections (`capa_mil.py`), the table page
#: is one page after the section start in 61 (opening at the preceding page's foot);
#: the row paragraph's VRI mark identifies the starting page in 222, one earlier
#: in 26, never later. Start windows at VRI's marked page.
PTS_MIL_BY_VRI = True
#: Likewise Vinaya (2026-11-01): VRI P marks use GRETIL's Oldenberg pagination, including
#: volume (`3.0001` = Vin III 1). Across 811 rows with passages, section openings
#: (first twelve words, searched across pages −1…+2) occur on the marked page
#: in 641 (alone or, through repeated formulas, also elsewhere), only later in 86,
#: only earlier in 4 (losing the opening), nowhere in 80. Table pages are one after
#: the mark in 500 of 567. Start at VRI's mark, also providing PTS text for the
#: 244 rows lacking table citations.
PTS_VIN_BY_VRI = True
_VIN_ROMAN_NUMERAL = {'1': 'Vin I', '2': 'Vin II', '3': 'Vin III', '4': 'Vin IV', '5': 'Vin V'}
#: Likewise Abhidhamma (2026-11-01). Dhammasaṅgaṇī, Vibhaṅga, Dhātukathā, Puggalapaññatti
#: and Kathāvatthu VRI P marks use GRETIL PTS pagination, with volume `0` (file identifies
#: the book). Across 206 passage-bearing rows, section openings (first twelve words on
#: pages −1…+2) occur on the marked page in 128, later in 65, nowhere on those four
#: pages in 13, never only earlier; table pages lag the mark by 1–4 pages in
#: 195 of 196 (12 in one case). Start windows at the mark.
#: Yamaka has no P marks: start one page before the table citation
#: (ten section-bearing rows: openings on preceding page in 6, cited page in 1,
#: nowhere in −3…+3 in 4, whose opening lists differ in PTS). Paṭṭhāna has
#: neither marks nor table citations: no PTS witness.
PTS_ABH_BY_VRI = True
#: Saṃyutta and Aṅguttara rows WITHOUT a table citation (2026-12-06): 218 rows, 41 of them
#: outside quarantine. Without `pts_ref` they had no PTS witness. VRI P marks carry the
#: volume (`3.0179` = S III 179). In the 41, the row paragraph's mark and the table's
#: `page_pts` give the same page in all 41; across 3,096 SN/AN rows WITH a citation, the
#: citation equals the mark in 2,438 and is one page later in 427. Start at the mark, as in
#: the Vinaya; rows with a citation are unchanged.
PTS_SNAN_UNCITED_BY_VRI = True
#: **Paṭṭhāna by the Thai's PTS marks** (2026-12-06). VRI carries no P marks and the table no
#: citations, but the Thai prints the PTS page inside its text: `(pts. pat (tkp), N)` in its
#: volume 1 (Tikapaṭṭhāna, 155 marks, pp. 2–332) and `(pts. pat (dkp), N)` in volume 3
#: (Dukapaṭṭhāna, 262 marks, pp. 2–351). Measured: the eight Thai words after a mark are
#: (≥ 75 %) among the first 80 of the marked PTS page in 192 of 262 marks (Dukap) and 68 of
#: 155 (Tikap); the low ones seen are PTS abbreviation (`na h na u`) and word division, not a
#: misplaced mark. The unit starts on the last mark before its first Thai line (page 1 if
#: none). Thai volumes 2, 4, 5 and 6 have no marks: PTS did not print them.
PTS_PATTH_BY_SE = True
_PATTH_SE = {'40-Patthana-1.txt': 'tkp', '42-Patthana-3.txt': 'dkp'}
#: The PTS Tikapaṭṭhāna is three volumes paged continuously (1921: 1–7; 1922: 69–229;
#: 1923: 317–344 in the database). The pages between are Buddhaghosa's commentary, which the
#: database does not carry, and p. 316 is not printed: `editorial/pts/tikap-paginas-sin-texto.csv`
#: (148 pages, from each volume's contents and the scans' OCR). A window crosses volumes.
_TIKAP_BOOKS = (51, 52, 53)
_DUKAP_BOOK = 50
_TIKAP_NOT_TEXT = project_path('editorial', 'pts', 'tikap-paginas-sin-texto.csv')
_SNAN_SIGLUM = {'SN': 'S', 'AN': 'A'}
ABHIDHAMMA =('Dhs', 'Vibh', 'Dhātuk', 'Kv', 'Yam', 'Paṭṭh')
#: Books whose PTS never enters the collation (Jorge, 2026-11-16: «el Yamaka PTS»
#: is banned for its excess of abbreviations): no PTS witness, the other editions
#: are collated as always.
PTS_BANNED = ('Yam',)
#: **Eᵉ is out of scope in ALL the Yamaka, ALL the Paṭṭhāna and ALL the Cūḷaniddesa** (Jorge,
#: 2026-11-16, 2026-12-07 and 2026-12-22): `texts` gives no PTS text there, and no measurement
#: of Eᵉ counts them. Read `docs/rules.md`, «Where Eᵉ is out of scope», before changing
#: anything that touches Eᵉ.
EE_OUT_OF_SCOPE = PTS_BANNED + ('Paṭṭh', 'Nidd II')


def ee_out_of_scope(unit: str) -> bool:
    """Does the unit (`Paṭṭh I.3`) belong to a work where Eᵉ is out of scope? The only
    definition: `ee_validators.out_of_scope` asks here too. It holds for this engine; `own_path` says which
    of these units have Eᵉ collated by another way."""
    return any(unit == b or unit.startswith(b + ' ') for b in EE_OUT_OF_SCOPE)
_ABH_BOOK_PTS = {'abh01m': 'Dhs', 'abh02m': 'Vibh', 'abh03m1': 'Dhātuk', 'abh03m2': 'Pp',
                  'abh03m3': 'Kv'}


@functools.lru_cache(maxsize=1)
def _tikap_not_text() -> frozenset:
    """Tikapaṭṭhāna pages that carry no canonical text (commentary, unprinted)."""
    import csv
    try:
        with open(_TIKAP_NOT_TEXT, encoding='utf-8') as fh:
            return frozenset(int(r['pagina_pts']) for r in csv.DictReader(fh)
                             if r.get('contenido') in ('comentario', 'no impresa'))
    except FileNotFoundError:
        return frozenset()


def _tikap_page(n: int):
    """Page `n` of the continuously paged Tikapaṭṭhāna, from whichever volume holds it."""
    for no in _TIKAP_BOOKS:
        p = _pts.page(no, n)
        if p:
            return p
    return None


_PATTH_MARK = re.compile(r'\(pts\. pat \((tkp|dkp)\), (\d+)\)')


def _patth_page(u):
    """(book, page) of a Paṭṭhāna unit from the Thai's PTS marks; book is the first volume
    of its work (Tikapaṭṭhāna 51, Dukapaṭṭhāna 50)."""
    from foureditions.sources import se as _se
    s = u.get('se') or {}
    work = _PATTH_SE.get(s.get('file'))
    first = (s.get('lines') or '').partition('-')[0]
    if not work or not first.isdigit():
        return None
    page = 1
    for line in _se._raw(s['file'])[:int(first) - 1]:
        for m in _PATTH_MARK.finditer(line):
            if m.group(1) == work:
                page = int(m.group(2))
    return (_TIKAP_BOOKS[0] if work == 'tkp' else _DUKAP_BOOK, page)


def _pts_page(u):
    r = u.get('pts', {}).get('ref')
    if u.get('book') == 'Paṭṭh':
        return _patth_page(u) if PTS_PATTH_BY_SE else None
    if u.get('book') == 'Vin' and PTS_VIN_BY_VRI and (u.get('cst') or {}).get('paragraph'):
        from foureditions.sources import vri as _vri
        pair = _vri.paragraph(u['cst']['file'], u['cst']['paragraph'], page=_hint(u['cst']))
        v, _, n = ((pair.pages or {}).get('P') or '').partition('.') if pair else ('', '', '')
        if v in _VIN_ROMAN_NUMERAL and n.isdigit() and _pts.book(_VIN_ROMAN_NUMERAL[v]):
            return (_pts.book(_VIN_ROMAN_NUMERAL[v]).book_no, int(n))
        return None
    if u.get('book') in ABHIDHAMMA:
        f = (u.get('cst') or {}).get('file')
        if not PTS_ABH_BY_VRI or not (u.get('cst') or {}).get('paragraph'):
            return None
        if f in _ABH_BOOK_PTS:
            from foureditions.sources import vri as _vri
            pair = _vri.paragraph(f, u['cst']['paragraph'], page=_hint(u['cst']))
            v, _, n = ((pair.pages or {}).get('P') or '').partition('.') if pair else ('', '', '')
            return (_pts.book(_ABH_BOOK_PTS[f]).book_no, int(n)) if n.isdigit() else None
        if u['book'] in PTS_BANNED:
            return None
        if u['book'] == 'Yam' and r:
            x = _pts.parse_ref(r.split(' – ')[0])
            return (x.book_no, max(1, x.page_no - 1)) if x.resolvable else None
        return None
    if not r and u.get('book') in _SNAN_SIGLUM and PTS_SNAN_UNCITED_BY_VRI \
            and (u.get('cst') or {}).get('paragraph'):
        from foureditions.sources import vri as _vri
        pair = _vri.paragraph(u['cst']['file'], u['cst']['paragraph'], page=_hint(u['cst']))
        v, _, n = ((pair.pages or {}).get('P') or '').partition('.') if pair else ('', '', '')
        roman = {'1': 'I', '2': 'II', '3': 'III', '4': 'IV', '5': 'V'}.get(v.lstrip('0'))
        x = _pts.parse_ref(f'{_SNAN_SIGLUM[u["book"]]} {roman} {int(n)}') \
            if roman and n.isdigit() else None
        return (x.book_no, x.page_no) if x and x.resolvable else None
    if not r:
        return None
    if u.get('book') in ('Nidd I', 'Nidd II'):
        # **Niddesas by number** (2026-10-26). Table `Nidd I 2` identifies a unit,
        # misread by `parse_ref` as page 2: resolve first. Mahāniddesa uses each
        # niddesa's first-verse GRETIL page (`gretil.niddesa_pages`; VRI P marks
        # are one page earlier in three inspected cases). PTS Cūḷaniddesa prints
        # only root verses and VRI has no page marks: use Jorge's layer
        # (`revision-cnd/paginas-pts.json`, each page located in VRI).
        m = re.match(r'Nidd I+ (\d+)$', u.get('id', ''))
        if not m:
            return None
        if u['book'] == 'Nidd I':
            from foureditions.sources import gretil as _gretil
            p = _gretil.niddesa_pages('Nidd I').get(int(m.group(1)))
        else:
            p = _cnd_page(u)
        return (_pts.book(u['book']).book_no, p) if p else None
    x = _pts.parse_ref(r.split(' – ')[0])
    if x.resolvable and u.get('book') == 'Mil' and PTS_MIL_BY_VRI \
            and (u.get('cst') or {}).get('paragraph'):
        from foureditions.sources import vri as _vri
        pair = _vri.paragraph(u['cst']['file'], u['cst']['paragraph'], page=_hint(u['cst']))
        m = ((pair.pages or {}).get('P') or '') if pair else ''
        if '.' in m:
            return (x.book_no, int(m.split('.')[1]))
    if x.resolvable:
        return (x.book_no, x.page_no)
    if x.kind == 'unit' and u.get('book') == 'Dhp':
        # **Dhammapada by verse number** (Jorge, 2026-10-23). Table citations use verses
        # (`Dhp 1-20`); VRI P marks do NOT refer to this text (1914 edition; 2/60 match).
        # Obtain the page from GRETIL `// Dhp_N //` marks (`gretil.verse_pages`),
        # at the vagga's first verse.
        from foureditions.sources import gretil as _gretil
        m = re.match(r'Dhp (\d+)-', u.get('id', ''))
        p = _gretil.verse_pages('Dhp').get(m.group(1)) if m else None
        return (_pts.book('Dhp').book_no, p) if p else None
    if x.kind == 'unit' and u.get('book') == 'Khp':
        # **Khuddakapāṭha by chapter** (2026-10-24): table `Khp 5`; VRI P marks use another
        # text (Khp 8, VRI p. 6, starts on GRETIL p. 7). Obtain the page from
        # GRETIL chapter Roman numerals (`gretil.chapter_pages`).
        from foureditions.sources import gretil as _gretil
        m = re.match(r'Khp (\d+)$', u.get('id', ''))
        p = _gretil.chapter_pages('Khp').get(int(m.group(1))) if m else None
        return (_pts.book('Khp').book_no, p) if p else None
    if x.kind == 'unit' and u.get('book') in ('Vv', 'Pv'):
        # **Vimānavatthu by number** (2026-10-26): table `Vv 5`; VRI P marks use another
        # edition (Jayawickrama 1977; 27/84 match). Use the first verse's
        # GRETIL page (`gretil.vimana_pages`).
        from foureditions.sources import gretil as _gretil
        # Likewise Petavatthu (2026-10-26): its GRETIL labels verses `Vv_I,1[=1].1`;
        # VRI P marks use another edition (12/50 match; 31 mark one page earlier).
        book = u['book']
        m = re.match(book + r' (\d+)$', u.get('id', ''))
        p = _gretil.vimana_pages(book).get(int(m.group(1))) if m else None
        return (_pts.book(book).book_no, p) if p else None
    if x.kind == 'unit' and u.get('book') == 'Cp':
        # **Cariyāpiṭaka by vagga and cariya** (2026-10-29): table `Cp 1.1`; VRI P marks
        # use other pagination (pp. 73–102 versus GRETIL 1–37). Use the first verse's
        # GRETIL page (`gretil.cariya_pages`).
        from foureditions.sources import gretil as _gretil
        m = re.match(r'Cp (\d+)\.(\d+)$', r.split(' – ')[0])
        p = _gretil.cariya_pages('Cp').get((int(m.group(1)), int(m.group(2)))) if m else None
        return (_pts.book('Cp').book_no, p) if p else None
    if x.kind == 'unit' and u.get('book') == 'Bv':
        # **Buddhavaṃsa by chapter** (2026-10-29): table `Bv 3`; VRI P marks use other
        # pagination (pp. 1–68 versus GRETIL 1–102). Use the first verse's
        # GRETIL page (`gretil.buddhavamsa_pages`).
        from foureditions.sources import gretil as _gretil
        m = re.match(r'Bv (\d+)$', r.split(' – ')[0])
        p = _gretil.buddhavamsa_pages().get(int(m.group(1))) if m else None
        return (_pts.book('Bv').book_no, p) if p else None
    if x.kind == 'unit' and u.get('book') == 'Ps':
        if not PTS_PS_BY_VRI:
            return None
        if u.get('id') in PS_OTHER_VOLUME:
            book, p = PS_OTHER_VOLUME[u['id']]
            return (_pts.book(book).book_no, p)
        t = ((u.get('cst') or {}).get('pages') or {}).get('pts') or {}
        if t.get('volume') not in (1, 2) or not t.get('page'):
            return None
        return (_pts.book('Patis I' if t['volume'] == 1 else 'Patis II').book_no, int(t['page']))
    if x.kind == 'unit' and u.get('book') in ('Snp', 'Thag', 'Thig', 'Ud', 'Iti', 'Thī-ap'):
        book = {'Snp': _SN_PTS, 'Ud': _UD_PTS, 'Iti': _IT_PTS, 'Thī-ap': _AP_PTS}.get(u.get('book'), _TH_PTS)
        if not {'Snp': PTS_SN_BY_VRI, 'Ud': PTS_UD_BY_VRI, 'Iti': PTS_IT_BY_VRI,
          'Thī-ap': PTS_THIAP_BY_VRI}.get(u.get('book'), PTS_TH_BY_VRI):
            return None
        p = (((u.get('cst') or {}).get('pages') or {}).get('pts') or {}).get('page')
        if not p and (u.get('cst') or {}).get('paragraph'):
            # absent from table (Snp 1.1, six Thī duplicates, Thig 1.1):
            # read the paragraph itself for its VRI P page mark
            from foureditions.sources import vri as _vri
            pair = _vri.paragraph(u['cst']['file'], u['cst']['paragraph'])
            m = ((pair.pages or {}).get('P') or '') if pair else ''
            p = int(m.split('.')[1]) if '.' in m else None
        return (book, int(p)) if p else None
    return None



_CND = project_path('revision-cnd', 'paginas-pts.json')


@functools.lru_cache(maxsize=1)
def _cnd_flow() -> tuple:
    """PTS Cūḷaniddesa pages located in VRI by Jorge: ordered `[(index, page)]`,
    indexed in `colacionada.walk` words (without mark corrections, as
    originally located), plus each word's ending position in raw XML."""
    from foureditions.apparatus import collated as _cl
    from foureditions.sources import vri as _vri
    if not os.path.exists(_CND):
        return (), (), ''
    d = json.load(open(_CND, encoding='utf-8'))['decisiones']
    marks = tuple(sorted((v['indice'], int(p)) for p, v in d.items() if v.get('estado') == 'marcada'))
    raw = _vri.crudo('s0516m')
    return marks, tuple(x[1] for x in _cl.walk(raw, corrige=False)), raw


def _cnd_index(c: dict) -> Optional[int]:
    """Cūḷaniddesa paragraph start in `colacionada.walk` words (numbers
    repeat: search after its Burmese page)."""
    import bisect
    _, sites, raw = _cnd_flow()
    pm = ((c.get('pages') or {}).get('myanmar') or {}).get('page')
    if not raw or not c.get('paragraph') or not pm:
        return None
    pb = raw.find('<pb ed="M" n="0.%04d"' % int(pm))
    m = re.compile(r'<p [^>]*n="%s"' % re.escape(c['paragraph'])).search(raw, pb) if pb >= 0 else None
    return bisect.bisect_left(sites, m.start()) if m else None


def _cnd_page(u) -> Optional[int]:
    """First PTS page Jorge located **within** the row's VRI span, from its
    paragraph to the next row's. PTS Cūḷaniddesa prints root verses:
    Pārāyana together at the start (pp. 1–56, before any niddesa),
    Khaggavisāṇa within its niddesa (pp. 57–72). Thus among unquarantined
    rows only Khaggavisāṇa (Nidd II 23) has a window; Pārāyana niddesas
    lack one because PTS does not print them, so collate without PTS."""
    marks, sites, _ = _cnd_flow()
    i = _cnd_index(u.get('cst') or {})
    if i is None or not marks:
        return None
    end = min((k for k in _cnd_starts() if k > i), default=len(sites))
    inside = [p for k, p in marks if i <= k < end]
    return inside[0] if inside else None


@functools.lru_cache(maxsize=1)
def _cnd_starts() -> tuple:
    """Starting location of each Cūḷaniddesa table row (duplicates share locations)."""
    rows = [u for u in json.load(open(TABLE, encoding='utf-8')) if u.get('book') == 'Nidd II']
    return tuple(sorted({k for k in (_cnd_index(u.get('cst') or {}) for u in rows) if k is not None}))


#: **One-page differences require evidence** (Jorge, 2026-10-16). When the table
#: PTS page follows the VRI mark by one page, start at VRI's page only if the
#: unit opening occurs there and NOT on the table page (`_start_only_in`).
#: Across the four nikāyas, among 454 such units, 292 open on the table page,
#: 31 only on the preceding page (median 56 PTS words previously lost),
#: 62 on both (repeated formulas), 68 on neither;
#: leave those 130 unchanged.
PTS_ONE_PAGE = True


def _plain(t: str) -> list:
    """Words of `t` in `_start_only_in` comparison form: ready for
    collation, lowercased and without diacritics (PTS writes `pañcimani`)."""
    import unicodedata
    return [''.join(c for c in unicodedata.normalize('NFD', w)
                    if not unicodedata.combining(c))
            for w in _for_collation(t).lower().split()]


def _start_only_in(vri_span, libro, before: int, table: int) -> bool:
    """Do unit words 2–6 (word 1 may be a title) occur on PTS page `before`
    but not `tabla`? Ignore diacritics and spaces."""
    B = _plain(' '.join(x.text for x in vri_span))[:12]
    if len(B) < 6:
        return False
    key = ''.join(B[1:6])
    try:
        en_antes = key in ''.join(_plain(_pts.text(libro, before, before)))
        en_tabla = key in ''.join(_plain(_pts.text(libro, table, table)))
    except Exception:
        return False
    return en_antes and not en_tabla


#: **The unit's opening, measured on the page** (2026-12-07). Share of the letter 6-grams of
#: the unit's first 40 words found on a PTS page. Measured over the four nikāyas: of 244 units
#: whose opening is not on the table page, 85 were not reached by the corrections above:
#: SN 35.74–127 lag 20–25 pages (beyond the 20-page bound), AN 3.112 and the like lag one page
#: but the next sutta repeats words 2–6 (`_start_only_in` refuses). AN 3.112: page 263 holds
#: 100 % of its opening, the table page 264 holds 28 %.
PTS_OPENING_WORDS = 40
#: Minimum share of the opening on the VRI page for the start to move there
PTS_OPENING_SHARE = 0.6
#: For a one-page difference, the VRI page must also beat the table page by this much
PTS_OPENING_MARGIN = 0.2


def _letters(t: str) -> str:
    return re.sub(r'[^a-z]', '', ''.join(_plain(t)))


def _opening_share(vri_span, libro, page: int, last: int = None) -> float:
    """Share (0–1) of the unit opening's letter 6-grams that occur on PTS page `page`, or on
    the pages `page` to `last` read together."""
    words = _plain(' '.join(x.text for x in vri_span))[:PTS_OPENING_WORDS]
    if len(words) < 12:
        return 0.0
    s = re.sub(r'[^a-z]', '', ''.join(words))
    grams = {s[k:k + 6] for k in range(len(s) - 5)}
    try:
        on = _letters(_pts.text(libro, page, last or page))
    except Exception:
        return 0.0
    return sum(g in on for g in grams) / len(grams) if grams and on else 0.0


def _p_mark(pair) -> Optional[int]:
    """The PTS page the VRI marks for a passage, or None."""
    try:
        return int((pair.pages or {})['P'].split('.')[1])
    except (KeyError, ValueError, IndexError):
        return None


def _own_mark(u: dict) -> Optional[int]:
    """The PTS page the VRI marks for the unit's own paragraph, not for the title taken from the
    paragraph before (`_by_title`), or None."""
    from foureditions.sources import vri as _vri
    c = u.get('cst') or {}
    pair = _vri.paragraph(c['file'], c['paragraph'], page=_hint(c), rango=True)
    return _p_mark(pair) if pair else None


def _dhp_end(units: list, i: int) -> int:
    """The page of the PTS where a vagga of the Dhammapada ends, at least: the one before the next begins, or, in the
    last, that of its last verse. Its pages have few verses over a long apparatus, and the measure of words by page
    (`limit`) left out verses 413-423, the last of 334-359 and half of 255 (2026-12-26)."""
    from foureditions.sources import gretil as _gretil
    following = _pts_page(units[i + 1]) if i + 1 < len(units) and units[i + 1].get('book') == 'Dhp' else None
    if following:
        return following[1] - 1
    last = re.search(r'-(\d+)$', units[i].get('id', ''))
    return _gretil.verse_pages('Dhp').get(last.group(1), 0) if last else 0


def _pts_start(u: dict, vri_span: list, pg: Optional[tuple], report: dict) -> tuple:
    """`((book, page), shifted)`: where the unit's PTS window starts, from the table's page `pg`
    and the VRI's mark; `shifted`, the pages moved when more than 20 (see `texts`)."""
    # **Correct the PTS starting page through VRI** (Jorge, 2026-10-16).
    # VRI marks PTS page locations (`<pb ed="P">`); at a sutta opening,
    # the mark is direct evidence. In 38 units, table pages lag by two or more
    # (AN 3.58–65, SN 45.49–83, SN 35.71 by 17), omitting sutta openings.
    # If VRI's page is 2–20 pages earlier, start there.
    # **Leave one-page differences unchanged** (405 units): ambiguous
    # because the mark identifies the paragraph start. Adjusting introduced
    # preceding-sutta endings (MN 116 counted two MN 115 abbreviation marks).
    # Collation trims excess. Beyond 20 pages, do not adjust: it may identify
    # the preceding volume's last page
    # (MN 77: VRI retains M I 524 while the sutta opens at M II 1).
    # **Unless the page shows the opening** (2026-12-07): beyond 20 pages, move when the
    # VRI page (or the next) holds ≥ PTS_OPENING_SHARE of the opening (SN 35.74–127 lag
    # 20–25 pages); one page, also when the VRI page holds it and the table page clearly
    # less (AN 3.112: 1.00 vs 0.28), since repeated formulas defeat `_start_only_in`.
    shifted = 0
    if not (VRI_PTS_PAGE and pg and vri_span) or u.get('book') in PTS_OTHER_PAGINATION \
            or (PTS_START_FOREIGN_OUT and u.get('book') in PTS_FOREIGN_MARKS):
        return pg, shifted
    vp = _p_mark(vri_span[0])
    # a window set by hand stays as it was read: the gate judges the whole pages before the cut,
    # and Vin VII.52's own page (II 231) is nearly all uddāna, so the PTS would leave the unit
    if PTS_START_OWN_MARK and vp and (u.get('id'), 'pts') not in WINDOW_EXCEPTIONS:
        own = _own_mark(u)
        # the title may stand at the foot of the page before the paragraph's: where the mark is
        # on that very page and the paragraph's agrees with the table, it is asked below, as
        # every one-page difference
        if own and (own != pg[1] or own - vp > 1):
            vp = own
    if vp and 2 <= pg[1] - vp <= 20:
        if PTS_START_EVIDENCE:
            there = _opening_share(vri_span, pg[0], vp, vp + 1)
            here = _opening_share(vri_span, pg[0], pg[1], pg[1] + 1)
            if here - there >= PTS_OPENING_MARGIN:
                report['pts: página de la tabla mantenida por el texto'] = pg[1] - vp
                return pg, shifted
            if there - here < PTS_OPENING_MARGIN:
                report['pts: página de inicio tomada de la VRI sin prueba en el texto'] = pg[1] - vp
        report['pts: página de inicio tomada de la VRI'] = pg[1] - vp
        pg = (pg[0], vp)
    elif vp and pg[1] - vp > 20 and max(_opening_share(vri_span, pg[0], vp),
                                        _opening_share(vri_span, pg[0], vp + 1)) \
            >= PTS_OPENING_SHARE:
        report['pts: página de inicio tomada de la VRI (más de 20)'] = pg[1] - vp
        shifted = pg[1] - vp
        pg = (pg[0], vp)
    elif vp and pg[1] - vp == 1 and PTS_ONE_PAGE:
        if _start_only_in(vri_span, pg[0], vp, pg[1]):
            report['pts: página de inicio tomada de la VRI'] = 1
            pg = (pg[0], vp)
        else:
            antes = _opening_share(vri_span, pg[0], vp)
            if antes >= PTS_OPENING_SHARE and \
                    antes - _opening_share(vri_span, pg[0], pg[1]) >= PTS_OPENING_MARGIN:
                report['pts: página de inicio tomada de la VRI (por el texto)'] = 1
                pg = (pg[0], vp)
    return pg, shifted


def _bjt_page(u):
    b = u.get('bjt', {})
    if not b.get('file') or b.get('page') is None:
        return None
    return (b['file'], b['page'])



def _gretil_transcribed() -> tuple:
    from foureditions.sources import gretil as _g
    return _g.TRANSCRIBED


def ms_pieces(units: list, i: int, vri_raw: str, report: dict) -> list:
    """`[(segment key, text)]` of the Mahāsaṅgīti that unit `i` is collated with: by the book
    mapping (`MS_BOOKS`), by its Sᵉ pages (`MS_BY_PAGES`), or by the row's id and the ids
    `ms.span` reads after it. `None`: the unit has none of these (its document's own Ms, if
    any, is kept); `[]`: the book mapping gives it no Ms."""
    u = units[i]
    if MS_BOOKS:
        # the Ms words the whole-book alignment pairs with the unit's VRI words
        # (`ms_books`, docs/PLAN-ms-mapeo-1a1.md), instead of the row's id and its windows
        from foureditions.sources import ms_books as _mb
        booked = _mb.unit_pieces(units, i)
        if booked is not None:
            report['unidad del Mahāsaṅgīti leída por el mapeo del libro'] = 1
            return booked
    from foureditions.sources import ms as _ms
    ids, _ = _ms.link(u, units)
    if ids and MS_SPAN and u.get('id') not in MS_NO_SPAN:
        # read to where the unit ends, not to the end of the row's id (`ms.span`). The
        # unit is measured by its base words, which is what the Mahāsaṅgīti is read
        # against: `medida` takes the Thai's lines when they are longer, and they often
        # cover more than the unit (804 units more seemed short by it: 914 for 110)
        # `get`: a unit without text in the VRI (SN 12.83, in quarantine) has none, and
        # the assembling of its file reads this unit's texts all the same
        siguen = [x for x in _ms.span(u, units, i, len(vri_raw.split()))[0]
                  if x not in ids]
        if siguen:
            report['ids del Mahāsaṅgīti leídos tras el enlazado'] = len(siguen)
        ids = ids + siguen
    # the units named in `MS_BY_PAGES` are read by their Sᵉ pages (`ms.by_pages`), not
    # by the row's id: where the Mahāsaṅgīti divides otherwise, the id brings another stretch
    paged = (_ms.by_pages(u, units, i, vri_raw)[0]
             if MS_PAGES and u.get('id') in MS_BY_PAGES else [])
    if paged:
        report['unidad del Mahāsaṅgīti leída por las páginas de Sᵉ'] = 1
        return paged
    if ids:
        # by segment, attaching each word's source segment (Ms citation,
        # analogous to PTS/BJT pages)
        segs = [(k, x) for i_ in ids for k, x in _ms.segments(i_, con_rotulos=True)]
        if segs:
            return segs
    return None


#: **Cᵉ abbreviates with words in brackets** (docs/PLAN-peyyalas-ce.md, 1c; Jorge, 2026-12-23):
#: SN 22.81 «…samanupassati. (yathā rūpakkhandhe vitthāro evaṃ upari cattāro khandhā
#: vitthāretabbā.)». The words were collated as a reading. They are a mark now, **only where the
#: VRI has no declaration of its own at that place**: DN 4, VRI «yathā … anucchedesu tathā
#: vitthāretabbaṃ», Cᵉ «yathā sāmaññaphale evaṃ vitthāretabbaṃ», is a difference of words and stays.
#: Not in the Paṭṭhāna (in Paṭṭh V.1 the VRI declares at 280 of Cᵉ's 301) nor for «saṅkhitta».
#: `False`: the words are collated, as before.
BJT_DECLARATIONS = True
DECLARATIONS_NOT_IN = 'Paṭṭh'
_DECLARATION = re.compile(r'\([^()]{0,200}?(?:vitthār|gaṇetabb)[^()]{0,200}?\)', re.I)
#: What the VRI declares with, in brackets or not: «iminā peyyālena dasa dasa suttantā kātabbā»
#: (SN 29), «catuvīsati suttāni pūretabbāni» (SN 24.45), «vitthārena kātabbaṃ» (Peṭ 17.8).
_DECLARES = re.compile(r'vitthār|gaṇetabb|gaṇitabb|peyyāl|pūretabb')
_OWN_DECLARATION = re.compile(r'\([^()]{0,200}?(?:' + _DECLARES.pattern + r')[^()]{0,200}?\)', re.I)
DECLARED_BACK = 14        # words of a declaration of the VRI before the one that tells it (Vin VI.84: 13)
DECLARED_SIDE = 8         # words beside a declaration by which its place is known:
DECLARED_RUN = 3          # …this many in a row, the same in the two editions
DECLARED_GAP = 2          # and as far from the two declarations, this many words more or less
_BESIDE_MARK = re.compile(r'[\s.,;:\-–]*…\s*pe\s*…')
_MARK_BESIDE = re.compile(r'…\s*pe\s*…[\s.,;:\-–]*$')


def _declarations_of(text: str, rx) -> tuple:
    """(the words of a text, `[(start, end)]` of its declarations in brackets, in words)."""
    words, at, last = [], [], 0
    for m in rx.finditer(text):
        words += _for_collation(text[last:m.start()]).split()
        start = len(words)
        words += _for_collation(m.group(0)).split()
        at.append((start, len(words)))
        last = m.end()
    words += _for_collation(text[last:]).split()
    return [canonical_sandhi(w) for w in words], at


def _declared_too(a: list, start: int, end: int, b: list, own: list) -> bool:
    """Does the VRI (`b`) declare where Cᵉ (`a`) does, at `start:end`? `DECLARED_RUN` words in a
    row are the same in the two, before or in the declaration, or after it, and stand as far from
    it in both, `DECLARED_GAP` words more or less; or it is the same declaration after the same
    word (SN 49.45-54, «bhāvetabbāti (vitthāretabbā)»). In Vin VI.83 the VRI declares four words
    further on, after another case of the list: another place. `own`: `[(start, end)]` of the
    VRI's; without brackets the start is not known (`None`), and any distance is good before it."""
    def runs(x, i, j):
        return [(n, tuple(x[n:n + DECLARED_RUN])) for n in range(max(0, i), min(j, len(x)) - DECLARED_RUN + 1)]
    before, after = runs(a, start - DECLARED_SIDE, end), runs(a, end, end + DECLARED_SIDE)
    alike = a[max(0, start - 1):end]
    for x, y in own:
        if b[max(0, y - len(alike)):y] == alike:
            return True
        back = DECLARED_SIDE + (DECLARED_BACK if x is None else y - x)
        # inside the two declarations, also as far from their ends: AN 9.74, the VRI «yathā …
        # tathā … vitthāretabbā», Cᵉ «dutiyasuttato paṭṭhāya yāva navamā yathā … tathā …»
        if any(r == q and (x is None or abs((n - start) - (m - x)) <= DECLARED_GAP
                           or n >= start and m >= x and abs((n - end) - (m - y)) <= DECLARED_GAP)
               for n, r in before for m, q in runs(b, y - back, y)) \
                or any(r == q and abs((n - end) - (m - y)) <= DECLARED_GAP
                       for n, r in after for m, q in runs(b, y, y + DECLARED_SIDE)):
            return True
    return False


def _declared(base_txt: str, text: str, report: dict) -> str:
    """Cᵉ's text with its declarations in brackets turned into marks where the VRI has none of its
    own (`BJT_DECLARATIONS`, `_declared_too`)."""
    found = list(_DECLARATION.finditer(text))
    if not found:
        return text
    a, at = _declarations_of(text, _DECLARATION)
    b, closed = _declarations_of(base_txt, _OWN_DECLARATION)
    own = closed + [(None, n + 1) for n, w in enumerate(b) if _DECLARES.search(w)
                    and not any(x <= n < y for x, y in closed)]
    alone = {k for k, (start, end) in enumerate(at) if not _declared_too(a, start, end, b, own)}
    out, last = [], 0
    for k, m in enumerate(found):
        if k in alone:
            out.append(text[last:m.start()])
            beside = _BESIDE_MARK.match(text, m.end()) or _MARK_BESIDE.search(text[last:m.start()])
            out.append(' ' if beside else ' …pe… ')
            last = m.end()
    if alone:
        report['declaración de Cᵉ tomada por marca'] = len(alone)
    if len(alone) < len(found):
        report['declaración de Cᵉ donde la base también declara'] = len(found) - len(alone)
    return ''.join(out) + text[last:]


def texts(units: list, i: int, report: dict = None,
           sheets: dict = None) -> dict:
    """A unit's four texts, normalized to base notation.

    For page-cited Eᵉ and Cᵉ, spans extend through the next unit's page,
    not a fixed window, bounding all three witnesses alike. If the next
    unit cannot bound it, derive window extension from base length rather
    than a round number (see `limit`).
    """
    if report is None:
        report = {}
    u = units[i]
    from foureditions.alignment import own_path
    if BASE == 'vri' and own_path.whole(u['id']):
        base = pn.normalize('\n'.join(x.text for x in _vri_span(units, i)), 'vri')
        if not base:                     # a row without text of the VRI, in quarantine
            return {}
        got, own = own_path.texts(u['id'], base)
        if sheets is not None:
            sheets.update(own)
            sheets[UNIT_ID] = u['id']
        return got
    d = pn.document(u)
    raw = dict(d.raw or {})
    if not KE_WITNESS:
        raw.pop('ke', None)
    # Pieces divide each edition's text by its citation unit —VRI PASSAGE,
    # others page— and attach the citation. This lets an ant report
    # abbreviation locations,
    # not merely counts.
    pieces = {}
    vri_span = _vri_span(units, i)
    completo = '\n'.join(x.text for x in vri_span) or None
    if completo:
        raw['vri'] = completo
        # VRI cites passages, not pages: `s0201m:178`. Its four embedded paginations
        # (M Burmese, V own, P PTS, T Thai) describe another edition's pages,
        # not its own self-citation scheme.
        pieces['vri'] = [(f'{x.file}:{x.number}', x.text) for x in vri_span]
    elif BASE == 'vri':
        # Unbounded span: retain the table's single passage, a unit fragment.
        # Report rather than conceal this.
        report['tramo base sin acotar'] = 1
    if BASE == 'bjt':                     # read the entire base, not a window
        # BJT only: the sole alternative to VRI with its own base reader.
        # Requesting `layout_base` for Thai or PTS bases caused mutual recursion:
        # `texts` called `layout_base`, which called `texts` again,
        # making `--edition se` and `--edition ee` raise RecursionError.
        # For those editions, `document` already supplies the entire unit,
        # with no layout to compose.
        bl = layout_base(units, i)
        if bl:
            raw[BASE] = '\n'.join(t for _, t in bl)

    # Unit length for sizing page windows. Use an edition NOT cited by page
    # —VRI, read paragraph to paragraph, or Thai, read by lines—, since the
    # unit is the same across editions and one edition estimates another's
    # size adequately. Measuring the base itself would be circular for Eᵉ
    # or Cᵉ: its text is already a window,
    # so the window would size itself.
    medida = max(len(raw.get(e, '').split()) for e in ('vri', 'se')) \
        or len(raw.get(BASE, '').split())

    pg = _pts_page(u)
    pg, shifted = _pts_start(u, vri_span, pg, report)
    if pg and u.get('id') in PTS_START_EXCEPTIONS:
        report['pts: página de inicio por excepción'] = [pg[1], PTS_START_EXCEPTIONS[u['id']]]
        pg = (pg[0], PTS_START_EXCEPTIONS[u['id']])
    ja_pts = None
    pts_window = None
    if u.get('book') == 'Ja':
        # **PTS Jātaka: verses only** (Jorge, 2026-10-29: "Fausbøll added commentary,
        # but commentary is outside Tipiṭaka"). GRETIL embeds verses in commentary prose;
        # verse labels separate them (`emparejar_ja.pts_pieces`, already normalized).
        # Without verses —unrepeated jātakas, Ja 5 embedded in prose— there is no PTS
        # witness ("if an edition lacks them, simply do not collate it").
        # No page window.
        raw.pop('pts', None)
        ja_pts = _pts_ja(u, report)
        pg = None
    if pg is None and u.get('book') in ('Nidd I', 'Nidd II'):
        # `document` read the table's unit citation (`Nidd II 5`) as a page through
        # `parse_ref`: without its own page, PTS has no span here.
        raw.pop('pts', None)
    if ee_out_of_scope(u.get('id') or ''):
        raw.pop('pts', None)
        pg = None
        report['pts: obra fuera del alcance'] = u['id']
    end = None if pg is None else _until_the_next(units, i, _pts_page, limit('pts', medida),
                                                  same_start_bounds=False)
    if shifted and end is not None:
        # the end comes from the next row's citation, which lags as this one did (SN 35:
        # 20–25 pages): keep the table's window length, one page more, from the new start.
        # Without it SN 35.79 read 30 pages for a sutta of one (2026-12-07)
        end = max(pg[1], end - shifted + 1)
    if pg and end is not None and u.get('book') == 'Dhp':
        end = max(end, _dhp_end(units, i))
    feer_printed = None
    nidana_info = None
    if pg and end is not None:
        # The window cap may exceed the book's end: nonexistent pages are not gaps
        # (Peṭakopadesa's last unit reached p. 264 in a 260-page book).
        if pg[0] == _TIKAP_BOOKS[0]:
            # the Tikapaṭṭhāna window crosses its volumes; commentary pages are not gaps
            end = min(end, _pts.book(_TIKAP_BOOKS[-1]).last_page)
            ps = [(n, _tikap_page(n)) for n in range(pg[1], end + 1)
                  if n not in _tikap_not_text()]
        else:
            end = min(end, _pts.book(pg[0]).last_page)
            ps = [(n, _pts.page(pg[0], n)) for n in range(pg[1], end + 1)]
        if _pts.book(pg[0]).abbr in _gretil_transcribed() and any(not p for _, p in ps):
            # **Reviewed transcriptions require a complete window**: an unreviewed page
            # is a gap that would read as "Eᵉ omits". Without every page, exclude PTS
            # from this unit and report the count.
            report['pts: ventana con páginas sin revisar, sin testigo'] = sum(1 for _, p in ps if not p)
            raw.pop('pts', None)
            ps = []
        pieces['pts'] = [(f'{p.abbr} {n}', p.text)
                         for n, p in ps if p and p.text]
        # same pages without database-braced material: their difference
        # identifies words absent from the printed book
        pieces[WITHOUT_BRACES] = [(f'{p.abbr} {n}', p.without_braces)
                              for n, p in ps if p and p.text]
        # what the page's XML marks as `<corruption>`: it is reported, and its words are collated all the same
        damaged = [[f'{p.abbr} {n}', line, kind, what] for n, p in ps if p for kind, what, line in p.corruption]
        if damaged:
            report['pts: segmentos corruptos'] = damaged
        t = ' '.join(p.text for _, p in ps if p)
        if FEER_EXPANSION and _pts.book(pg[0]).abbr.startswith('SN '):
            feer_printed = t
            t = ' '.join(_feer_expanded(f'{p.abbr} {n}', p.text, report) for n, p in ps if p)
        if NIDANA_OPENING and _pts.book(pg[0]).abbr.startswith('SN ') and raw.get(BASE) \
                and _nidana_words(raw[BASE])[:1] \
                and _nidana_words(raw[BASE])[0].startswith('sāvatthinidān'):
            exc = NIDANA_EXCEPTIONS.get(u.get('id'))
            printed_pages = [(f'{p.abbr} {n}', p.text) for n, p in ps if p]
            if exc == NIDANA_OMITS:
                nidana_info = (NIDANA_OMITS,)
                report['pts: introducción «Sāvatthi» por excepción'] = NIDANA_OMITS
            elif exc and exc[0] == NIDANA_IN_FULL:
                full = _nidana_in_full(dict(printed_pages).get(exc[1], ''), exc[2])
                if full:
                    nidana_info = (NIDANA_IN_FULL, full)
                    report['pts: introducción «Sāvatthi» por excepción'] = [NIDANA_IN_FULL, full]
            else:
                got = _nidana_rewrite(
                    [(f'{p.abbr} {n}', _feer_expanded(f'{p.abbr} {n}', p.text)
                      if FEER_EXPANSION else p.text) for n, p in ps if p], raw[BASE],
                    f'{_pts.book(pg[0]).abbr} {pg[1]}', report, forced=exc,
                    printed_pages=printed_pages)
                if got:
                    t = ' '.join(x for _, x in got[0])
                    nidana_info = got[1]
                    if exc:
                        report['pts: introducción «Sāvatthi» por excepción'] = list(exc)
        if t:
            raw['pts'] = t
            pts_window = (pg[0], [n for n, p in ps if p])

    pb = _bjt_page(u)
    end_b = _bjt_end(units, i, medida, report)
    if pb and end_b is not None:
        tope = limit('bjt', medida)
        ps = [(f, n, p) for f, n in _bjt_window(units, i, pb, end_b, tope)
              if (p := _bjt.page(f, n))]
        if CE_TITLES_IN:
            from foureditions.sources import layout_kinds as _lk
            for _, _, p in ps:
                p.text                      # declares its corrections, as before
            pieces['bjt'] = [(f'{f}:{n}', _lk.bjt_text(f, n, True)) for f, n, p in ps]
        else:
            pieces['bjt'] = [(f'{f}:{n}', _bjt.clean(p.text)) for f, n, p in ps]
        t = ' '.join(x for _, x in pieces['bjt'])
        if t:
            raw['bjt'] = t

    if 'se' in raw:
        # by page (phase B of PLAN-direccion-por-palabra.md), so that Sᵉ words
        # get a sheet address like the others; `Se=` still comes from the
        # VRI's T marks. Falls back to one piece if the span cannot be read.
        pieces['se'] = _se_pages(u) or [((u.get('se') or {}).get('ref', 'Se'), raw['se'])]

    if 'ke' in raw:
        # by page (phase 3 of PLAN-khmer-fase3.md): `Ke=` and the word
        # addresses name the page each Cambodian word was read from; only
        # the locator's lines, so the pieces joined are the body collated
        k = u.get('ke') or {}
        from foureditions.sources import ke as _ke
        ubicacion = f"{k['file']}:{k['lines']}"
        hojas_ke = _ke.sheets_of(ubicacion)
        if KE_SPAN and (KE_AFTER.get(u.get('id')) or ()):
            # the unit's text goes on in files its locator does not name (`KE_AFTER`)
            for nombre in KE_AFTER[u['id']]:
                try:
                    n = len(_ke._raw(nombre))
                    mas = _ke.sheets_of(f'{nombre}:1-{n}')
                except _ke.KEError:
                    report.setdefault('texto camboyano tras el localizador que no está en la copia',
                                      []).append(nombre)
                    continue
                if mas:
                    hojas_ke = hojas_ke + mas
                    raw['ke'] = raw['ke'] + ' ' + _ke._body_of(f'{nombre}:1-{n}')
        pieces['ke'] = _ke_pieces(hojas_ke) or [(k.get('ref', 'Ke'), raw['ke'])]

    if MS_WITNESS:
        got = ms_pieces(units, i, raw.get('vri', ''), report)
        if got is not None:
            if got:
                pieces['ms'] = got
                raw['ms'] = ' '.join(x for _, x in got)
            else:
                raw.pop('ms', None)

    # Pass PTS volume to normalization: notation is PER VOLUME, not edition.
    # `pa` marks abbreviation in Feer's Saṃyutta but is absent from the other
    # eleven books. Without that information, marks are missed and their
    # tokens reach this function as apparent words.
    pts_book = pg[0] if pg else None
    if sheets is not None:
        sheets.update({e: [(r, pn.normalize(x, 'pts' if e == WITHOUT_BRACES else e,
                                           libro=pts_book
                                           if e in ('pts', WITHOUT_BRACES) else None))
                          for r, x in v]
                      for e, v in pieces.items() if v})
    out = {e: pn.normalize(t, e, libro=pts_book if e == 'pts' else None)
           for e, t in raw.items() if t}
    _forget_texts(out)
    _line_referral(units, u, raw, out, report)
    if sheets is not None and pieces.get('ke'):
        # word addresses count the words of the whole Cambodian page, as
        # for the Thai (the pieces above are the unit's lines only)
        from foureditions.sources import ke as _ke
        whole = [(r, _ke.page_text(r)) for r in dict.fromkeys(r for r, _ in pieces['ke'])]
        if all(x for _, x in whole):
            sheets[ADDRESS_SHEETS + 'ke'] = [(r, pn.normalize(x, 'ke')) for r, x in whole]
    if sheets is not None:
        sheets[UNIT_ID] = u.get('id')
    if sheets is not None and out.get('se'):
        # the unit's own Thai span as one piece, for the colony and the
        # expansion (see `SE_SPAN`); the per-page sheets above are for addresses
        sheets[SE_SPAN] = [((u.get('se') or {}).get('ref', 'Se'), out['se'])]
    if TRUNCATED_OUT and out.get('pts'):
        out['pts'] = _without_truncated(out['pts'])
        _forget_texts({'pts': out['pts']})
    if FEER_EXPANSION and out.get('pts') and feer_printed is not None and raw.get('pts') != feer_printed:
        if len(_FEER_DEVELOPED) > 256:
            _FEER_DEVELOPED.clear()
        # a word printed whole beside its sign (`°majjhantikaṃ`, `bhikkhū°`) is printed:
        # compared without the sign, it matches; a cut one (`viveka°`) does not
        dev = _feer_developed(
            out['pts'], pn.normalize(feer_printed.replace('°', ' '), 'pts', libro=pts_book))
        if nidana_info:
            # the opening written «Sāvatthinidānaṃ» is Feer's printed introduction, not a
            # developed `°` (`NIDANA_OPENING`)
            ws = out['pts'].split()
            dev = frozenset(k for k in dev if not ws[k].lower().startswith('sāvatthinidān'))
        _FEER_DEVELOPED[out['pts']] = dev
    if NIDANA_OPENING and nidana_info and out.get('pts'):
        if len(_NIDANA_OPENING) > 256:
            _NIDANA_OPENING.clear()
        _NIDANA_OPENING[out['pts']] = nidana_info
    if PRINTED_ELISION and pn.SIGNS and out.get('pts') and raw.get('pts'):
        _record_elisions(out['pts'], _printed_elisions(raw['pts'], pts_book))
    if PRINTED_TRUNCATION and out.get('pts') and raw.get('pts'):
        _record_truncations(out['pts'], _printed_truncations(raw['pts'], pts_book),
                            _printed_nasal_cuts(raw['pts'], pts_book))
    if PTS_EXPLICIT_REPEAT and pts_window and out.get('pts') and not ja_pts:
        borrowed = [pn.normalize(b, 'pts', libro=pts_book)
                    for b in _explicit_repeats(*pts_window, base=out.get(BASE))]
        if PTS_VIN_REFERRAL and u.get('book') == 'Vin' \
                and u.get('id') not in VIN_REFERRAL_EXCEPTIONS:
            vin = _vin_referrals(*pts_window, base=out.get(BASE))
            if vin:
                borrowed += [pn.normalize(b, 'pts', libro=pts_book) for b in vin]
                report['pts: pasajes del Vinaya remitidos por capítulo'] = len(vin)
        if u.get('id') in EE_ABBREVIATES_REST and out.get(BASE):
            _EE_ABBREVIATED_REST.add(out[BASE])
        if u.get('id') in EE_ABBREVIATES_WHOLE and out.get(BASE):
            _EE_ABBREVIATED_WHOLE.add(out[BASE])
        if u.get('id') in PTS_GATE_EXCEPTIONS and out.get(BASE):
            _GATE_ADMITTED.add(out[BASE])
        vv, vv_book = _vv_expansion(u.get('id'))
        if vv:
            borrowed.append(pn.normalize(vv, 'pts', libro=vv_book))
            report['pts: vimāna desarrollado según la instrucción de la PTS'] = u['id']
        sn, sn_book = _referral(units, u.get('id'), *pts_window, medida)
        if sn:
            borrowed.append(pn.normalize(sn, 'pts', libro=sn_book))
            if u['id'] in PTS_SN_REFERRAL:
                report['pts: sutta remitido al Sutta Nipāta'] = PTS_SN_REFERRAL[u['id']]
            elif u['id'] in PTS_VV_REFERRAL:
                report['pts: peta remitido al Vimānavatthu'] = PTS_VV_REFERRAL[u['id']]
            else:
                report['pts: sutta impreso solo por título o número'] = u['id']
        if borrowed:
            _record_borrowed(out['pts'], borrowed)
            report['pts: pasajes remitidos por la PTS'] = len(borrowed)
        if sn:
            _WHOLE_REFERRAL.add(out['pts'])
    if PTS_JA_REFERRAL and u.get('book') == 'Ja' and not ja_pts and out.get(BASE):
        from foureditions.alignment import pair_ja as _pj
        n_ja = re.match(r'Ja (\d+)$', u.get('id', ''))
        target = _pj.REFERS.get(int(n_ja.group(1))) if n_ja else None
        if target:
            if len(_JA_REFERRED) > 256:
                _JA_REFERRED.clear()
            _JA_REFERRED[out[BASE]] = target
            report['pts: jātaka que la PTS no repite (remite)'] = target
    if u.get('id') in PTS_AP_NOT_REPEATED and 'pts' not in out and out.get(BASE):
        target = PTS_AP_NOT_REPEATED[u['id']]
        ev_book, ev_page, ev = _AP_NOT_REPEATED_EVIDENCE
        ev_raw = _pts.page(_pts.book(ev_book).book_no, ev_page)
        k_t = locate(units, target)
        if ev_raw and re.search(ev, re.sub(r'-\s+', '-', ev_raw.text or '')) \
                and k_t is not None and _pts_page(units[k_t]):
            if len(_JA_REFERRED) > 256:
                _JA_REFERRED.clear()
            _JA_REFERRED[out[BASE]] = target
            report['pts: apadāna que la PTS no repite (remite)'] = target
    if PTS_SHORT_GRAMS and pts_window and out.get('pts') and not ja_pts and out.get(BASE) \
            and len(out[BASE].split()) < PTS_SHORT_WORDS \
            and pn.vocabulary_overlap(out[BASE], out['pts']) < WITNESS_THRESHOLD:
        x = _short_admission(out[BASE], out['pts'], *pts_window)
        if x and x[0] >= PTS_SHORT_SHARE and x[0] >= PTS_SHORT_RATIO * x[1]:
            if len(_SHORT_ADMITTED) > 256:
                _SHORT_ADMITTED.clear()
            _SHORT_ADMITTED.add(out['pts'])
            report['pts: unidad corta, fragmentos en la ventana y en el control'] = [round(x[0], 3), round(x[1], 3)]
    if ja_pts:
        t, con, sin = ja_pts
        out['pts'] = t
        if PRINTED_ELISION and pn.SIGNS:
            # verses arrive normalized: read elision from each printed verse
            from foureditions.alignment import pair_ja
            _record_elisions(t, frozenset().union(*(
                _printed_elisions(x, lb)
                for lb, x in pair_ja.printed_pts_verses(int(u['id'].split()[1])))))
        if sheets is not None:           # already normalized: do not call `normalize` again
            sheets['pts'], sheets[WITHOUT_BRACES] = con, sin
            # the word address names the verse, not only its page (see `ADDRESS_SHEETS`)
            from foureditions.alignment import pair_ja
            labels = pair_ja.pts_piece_labels(int(u['id'].split()[1]))
            if len(labels) == len(con):
                sheets[ADDRESS_SHEETS + 'pts'] = [(f'{r}/{lb}', x)
                                                  for (r, x), lb in zip(con, labels)]
    if BJT_DECLARATIONS and out.get(BASE) and out.get('bjt') and BASE != 'bjt' \
            and u.get('book') != DECLARATIONS_NOT_IN:
        out['bjt'] = _declared(out[BASE], out['bjt'], report)
    return out


#: Prefix of the `sheets` key whose pieces number the word addresses when they
#: differ from the witness's sheets (2026-11-13, option (c) of Jorge). The PTS
#: Jātaka is read as its verses (`pair_ja.pts_pieces`), each cited by its page
#: (`Ja VI 164`), which several verses share; each piece is numbered from 1, so
#: `Ja VI 164#12` did not say which verse. For the address the reference carries
#: GRETIL's verse label: `Ja VI 164/Ja_XXII.10(=547).785#12`. The page
#: citation (`Ee=`), the colony and the braces keep the page.
ADDRESS_SHEETS = 'dirección·'


def _address_sheets(sheets, e: str):
    """The pieces whose words the addresses of witness `e` count."""
    sheets = sheets or {}
    return sheets.get(ADDRESS_SHEETS + e) or sheets.get(e)


#: Key in `sheets` for the Thai span of the unit as one piece (2026-11-13).
#: Phase B made the Thai sheets whole pages (`_se_pages`) so its words get an
#: address; the colony walks the sheets it is given, and a whole page carries
#: the neighbouring units' text and their `.pe.` marks, which moved Sᵉ
#: abbreviation spans (SN 35.115: 33 → 72) and 23 Sᵉ omissions in the
#: published XML. The colony and the expansion walk this span, as before.
SE_SPAN = 'se·tramo'


#: **Window exceptions** (2026-11-24, Jorge: «tratalas como excepción en el
#: cotejo… donde sea más barato y eficaz»). Units whose witness window carries a
#: neighbouring unit's text that the anchor trim leaves in, so notes land on
#: another sutta's repetition of the formula (PLAN-concordancia-con-la-base.md).
#: Each entry gives where the unit's own text starts and ends in that witness,
#: as word addresses of its sheets (ref, ordinal), read case by case; there the
#: window is cut to those words and the anchor trim is not run. Every other
#: unit collates as before. Add an entry for a new case; no rule is involved.
UNIT_ID = 'unidad·id'
NOT_COLLATED = 'no se coteja'    # the witness is left out of that unit
WINDOW_EXCEPTIONS = {
    # the window began inside Ud 3.8, whose monks speak in the same words
    ('Ud 3.9', 'pts'): (('Ud 31', 131), ('Ud 32', 102)),
    # the Rāgapeyyāla on A I 100, from «Rāgassa» to the «ti» before «Vaggo sattarasamo»
    # (start page: `PTS_START_EXCEPTIONS`)
    ('AN 2.231-246', 'pts'): (('AN I 100', 37), ('AN I 100', 118)),
    ('SN 19.3', 'pts'): (('SN II 256', 47), ('SN II 256', 67)),
    ('SN 38.2', 'bjt'): (('sn-4-2:474', 118), ('sn-4-2:474', 194)),
    ('SN 38.2', 'pts'): (('SN IV 252', 53), ('SN IV 252', 134)),
    # the PTS prints this sutta as a skeleton with «°» (`catuhi° °sambodhiparāyano`),
    # which the collation does not read as abbreviation: not collated here
    ('SN 55.48', 'pts'): NOT_COLLATED,
    # the PTS prints the nine suttas as a list («Aniccam Sabbam bhikkhave aniccam Dukkham …»,
    # S IV 28), and what was collated with the VRI's text was the tenth, «upassaṭṭhaṃ»
    ('SN 35.34', 'pts'): NOT_COLLATED,
    # the PTS prints of the twelve only «tīhi bhikkhave aṅgehi …pe…» (Vin II 27), and the
    # sections on either side were collated in their place
    ('Vin VI.45', 'pts'): NOT_COLLATED,
    # the PTS prints of the twelve only «tīhi bhikkhave aṅgehi . . . (= ch. 2-4. 1)» (Vin II 13):
    # the end of ch. 13 and the lists of ch. 14 were collated in their place
    ('Vin VI.16', 'pts'): NOT_COLLATED,
    # ch. 29, from «pañcahi bhikkhave aṅgehi»: ch. 28, the same list denied, was collated in its place
    ('Vin VI.35', 'pts'): (('Vin II 24', 133), ('Vin II 24', 183)),
    ('Vin V.118', 'bjt'): (('vp-mv-9:832', 2), ('vp-mv-9:832', 120)),
    ('Vin V.119', 'bjt'): (('vp-mv-9:832', 122), ('vp-mv-9:832', 240)),
    ('Vin IV.35', 'pts'): (('Vin I 76', 124), ('Vin I 76', 183)),
    ('Vin IV.52', 'pts'): (('Vin I 88', 133), ('Vin I 88', 159)),
    ('Vin VIII.17', 'bjt'): (('vp-pv:102', 108), ('vp-pv:104', 60)),
    ('Kv I.90', 'bjt'): (('ap-kvu-11:84', 2), ('ap-kvu-11:88', 3)),
    ('SN 34.9', 'pts'): (('SN III 268', 49), ('SN III 268', 139)),
    ('SN 48.47', 'bjt'): (('sn-5-4:394', 2), ('sn-5-4:394', 71)),
    ('AN 5.10', 'pts'): (('AN III 8', 77), ('AN III 9', 53)),
    ('AN 1.150-169', 'pts'): (('AN I 20', 76), ('AN I 21', 193)),
    ('Vin I.18', 'pts'): (('Vin III 116', 95), ('Vin III 119', 66)),
    ('SN 31.3', 'bjt'): (('sn-3-7:506', 2), ('sn-3-7:506', 90)),
    ('SN 45.122-126', 'bjt'): (('sn-5:90', 2), ('sn-5:90', 100)),
    ('AN 1.98-139', 'pts'): (('AN I 16', 93), ('AN I 19', 84)),
    ('Vin VIII.32', 'bjt'): (('vp-pv:140', 99), ('vp-pv:142', 48)),
    # 2026-12-07: the page window opens on the previous unit's ending, which repeats the
    # formula the unit ends in; the anchor trim kept that ending and dropped the unit's own
    # text (III.12: 61 of 66 notes with Eᵉ silent; VII.21: 23 Eᵉ readings, all from the
    # «avissajjiya» passage; VI.69 and IV.97: 2 and 4 anchors, all in the neighbour)
    ('Vin III.12', 'pts'): (('Vin IV 237', 142), ('Vin IV 239', 19)),
    ('Vin VII.21', 'pts'): (('Vin II 170', 235), ('Vin II 171', 238)),
    ('Vin VI.69', 'pts'): (('Vin II 48', 109), ('Vin II 49', 38)),
    ('Vin IV.97', 'pts'): (('Vin I 131', 26), ('Vin I 131', 92)),
    ('SN 38.3', 'pts'): (('SN IV 252', 135), ('SN IV 253', 128)),
    ('SN 24.10', 'pts'): (('SN III 214', 48), ('SN III 214', 142)),
    # 2026-12-07, same pattern, read case by case: the trim kept the previous unit's text
    # (SN 25.2: «cakkhu … kāyo anicco»; AN 4.165: AN 4.164's «vyantikaroti»; Vin IV.20: the
    # ācariyavatta) or the next one's (Vv 59: the nāgavimāna; Thag 1.100: the preceding
    # theras' verses)
    ('SN 25.2', 'pts'): (('SN III 225', 133), ('SN III 226', 67)),
    ('AN 4.165', 'pts'): (('AN II 153', 59), ('AN II 153', 173)),
    ('Vv 59', 'pts'): (('Vv 87', 31), ('Vv 87', 55)),
    ('Thag 1.100', 'pts'): (('Th & Th 14', 137), ('Th & Th 14', 144)),
    ('Vin IV.20', 'pts'): (('Vin I 61', 97), ('Vin I 61', 152)),
    # 2026-12-07: Vinaya candidates reviewed one by one; the trimmed Eᵉ window
    # held the neighbouring rule (same formula), so its words came out as readings.
    # Bounds = the unit's own rule in the PTS page, closing mark included.
    ('Vin II.9', 'pts'): (('Vin III 217', 143), ('Vin III 219', 129)),
    ('Vin II.85', 'pts'): (('Vin IV 114', 32), ('Vin IV 115', 37)),
    ('Vin II.105', 'pts'): (('Vin IV 146', 177), ('Vin IV 147', 139)),
    ('Vin II.120', 'pts'): (('Vin IV 171', 176), ('Vin IV 172', 122)),
    ('Vin III.19', 'pts'): (('Vin IV 249', 131), ('Vin IV 250', 139)),
    ('Vin III.21', 'pts'): (('Vin IV 251', 161), ('Vin IV 252', 109)),
    ('Vin III.28', 'pts'): (('Vin IV 259', 159), ('Vin IV 260', 110)),
    ('Vin III.39', 'pts'): (('Vin IV 270', 3), ('Vin IV 270', 100)),
    ('Vin IV.98', 'pts'): (('Vin I 131', 94), ('Vin I 131', 159)),
    ('Vin IV.128', 'pts'): (('Vin I 166', 70), ('Vin I 166', 133)),
    ('Vin IV.129', 'pts'): (('Vin I 166', 135), ('Vin I 166', 197)),
    ('Vin V.96', 'pts'): (('Vin I 330', 138), ('Vin I 330', 173)),
    ('Vin V.99', 'pts'): (('Vin I 331', 16), ('Vin I 331', 61)),
    ('Vin V.111', 'pts'): (('Vin I 333', 9), ('Vin I 333', 31)),
    ('Vin V.112', 'pts'): (('Vin I 333', 32), ('Vin I 333', 54)),
    ('Vin III.42', 'pts'): (('Vin IV 273', 3), ('Vin IV 274', 16)),
    ('Vin III.104', 'pts'): (('Vin IV 333', 3), ('Vin IV 333', 105)),
    ('Vin IV.88', 'pts'): (('Vin I 121', 143), ('Vin I 122', 108)),
    ('Vin IV.110', 'pts'): (('Vin I 147', 121), ('Vin I 148', 25)),
    ('Vin VII.46', 'pts'): (('Vin II 216', 205), ('Vin II 217', 237)),
    ('Vin VIII.21', 'pts'): (('Vin V 35', 160), ('Vin V 36', 81)),
    # Cv VIII.13-14: the PTS prints only the opening sentence and «. . .»;
    # the rest of the unit is the edition's abbreviation, not chs. 11-12.
    ('Vin VII.52', 'pts'): (('Vin II 231', 13), ('Vin II 231', 20)),
    ('Vin VII.53', 'pts'): (('Vin II 231', 23), ('Vin II 231', 30)),
    # 2026-12-23: the Vinaya read unit by unit. The PTS prints of these only a reference to
    # another chapter («= ch. 2-4», «see ch. 12. Instead of … read …») or one sentence for
    # several units: a neighbouring list was collated in their place
    ('Vin IV.133', 'pts'): NOT_COLLATED,
    ('Vin IV.134', 'pts'): NOT_COLLATED,
    ('Vin IV.135', 'pts'): NOT_COLLATED,
    ('Vin IV.136', 'pts'): NOT_COLLATED,
    ('Vin V.102', 'pts'): NOT_COLLATED,
    ('Vin V.103', 'pts'): NOT_COLLATED,
    ('Vin V.104', 'pts'): NOT_COLLATED,
    ('Vin V.105', 'pts'): NOT_COLLATED,
    ('Vin V.106', 'pts'): NOT_COLLATED,
    ('Vin V.115', 'pts'): NOT_COLLATED,
    ('Vin V.116', 'pts'): NOT_COLLATED,
    ('Vin V.117', 'pts'): NOT_COLLATED,
    ('Vin V.118', 'pts'): NOT_COLLATED,
    ('Vin V.119', 'pts'): NOT_COLLATED,
    ('Vin VI.9', 'pts'): NOT_COLLATED,
    ('Vin VI.10', 'pts'): NOT_COLLATED,
    ('Vin VI.11', 'pts'): NOT_COLLATED,
    ('Vin VI.17', 'pts'): NOT_COLLATED,
    ('Vin VI.24', 'pts'): NOT_COLLATED,
    ('Vin VI.27', 'pts'): NOT_COLLATED,
    ('Vin VI.30', 'pts'): NOT_COLLATED,
    ('Vin VI.31', 'pts'): NOT_COLLATED,
    ('Vin VI.32', 'pts'): NOT_COLLATED,
    ('Vin VI.37', 'pts'): NOT_COLLATED,
    ('Vin VI.38', 'pts'): NOT_COLLATED,
    ('Vin VI.39', 'pts'): NOT_COLLATED,
    ('Vin VI.40', 'pts'): NOT_COLLATED,
    ('Vin VI.41', 'pts'): NOT_COLLATED,
    ('Vin VI.44', 'pts'): NOT_COLLATED,
    ('Vin VI.46', 'pts'): NOT_COLLATED,
    ('Vin VI.48', 'pts'): NOT_COLLATED,
    # the window began or ended inside a neighbouring unit that says nearly the same: bounds of
    # the unit's own text in the PTS
    ('Vin II.121', 'pts'): (('Vin IV 172', 123), ('Vin IV 173', 15)),
    ('Vin II.128', 'pts'): (('Vin IV 187', 56), ('Vin IV 188', 132)),
    ('Vin II.129', 'pts'): (('Vin IV 188', 133), ('Vin IV 191', 22)),
    ('Vin II.133', 'pts'): (('Vin IV 201', 49), ('Vin IV 206', 229)),
    ('Vin III.22', 'pts'): (('Vin IV 252', 111), ('Vin IV 253', 56)),
    ('Vin III.23', 'pts'): (('Vin IV 253', 60), ('Vin IV 253', 134)),
    ('Vin III.64', 'pts'): (('Vin IV 296', 3), ('Vin IV 296', 57)),
    ('Vin III.76', 'pts'): (('Vin IV 305', 143), ('Vin IV 306', 36)),
    ('Vin III.93', 'pts'): (('Vin IV 323', 91), ('Vin IV 324', 102)),
    ('Vin III.98', 'pts'): (('Vin IV 327', 99), ('Vin IV 328', 69)),
    ('Vin III.101', 'pts'): (('Vin IV 330', 3), ('Vin IV 331', 11)),
    ('Vin III.109', 'pts'): (('Vin IV 336', 134), ('Vin IV 337', 73)),
    ('Vin III.114', 'pts'): (('Vin IV 341', 3), ('Vin IV 341', 60)),
    ('Vin III.115', 'pts'): (('Vin IV 341', 65), ('Vin IV 341', 125)),
    ('Vin III.117', 'pts'): (('Vin IV 342', 134), ('Vin IV 343', 67)),
    ('Vin IV.25', 'pts'): (('Vin I 65', 215), ('Vin I 68', 220)),
    ('Vin IV.96', 'pts'): (('Vin I 130', 112), ('Vin I 131', 24)),
    ('Vin IV.99', 'pts'): (('Vin I 131', 160), ('Vin I 132', 13)),
    ('Vin IV.101', 'pts'): (('Vin I 133', 41), ('Vin I 134', 2)),
    ('Vin IV.102', 'pts'): (('Vin I 134', 3), ('Vin I 134', 115)),
    ('Vin IV.103', 'pts'): (('Vin I 134', 116), ('Vin I 135', 105)),
    ('Vin IV.104', 'pts'): (('Vin I 135', 106), ('Vin I 135', 170)),
    ('Vin IV.112', 'pts'): (('Vin I 148', 196), ('Vin I 150', 175)),
    ('Vin IV.113', 'pts'): (('Vin I 150', 176), ('Vin I 151', 267)),
    ('Vin IV.119', 'pts'): (('Vin I 160', 143), ('Vin I 160', 194)),
    ('Vin IV.123', 'pts'): (('Vin I 164', 31), ('Vin I 164', 83)),
    ('Vin IV.124', 'pts'): (('Vin I 164', 84), ('Vin I 164', 166)),
    ('Vin IV.125', 'pts'): (('Vin I 164', 167), ('Vin I 164', 181)),
    ('Vin IV.126', 'pts'): (('Vin I 164', 182), ('Vin I 165', 177)),
    ('Vin IV.127', 'pts'): (('Vin I 165', 178), ('Vin I 166', 69)),
    ('Vin IV.130', 'pts'): (('Vin I 166', 199), ('Vin I 167', 60)),
    ('Vin IV.132', 'pts'): (('Vin I 167', 136), ('Vin I 167', 145)),
    ('Vin IV.140', 'pts'): (('Vin I 173', 170), ('Vin I 174', 122)),
    ('Vin V.4', 'pts'): (('Vin I 185', 186), ('Vin I 186', 169)),
    ('Vin V.43', 'pts'): (('Vin I 257', 1), ('Vin I 257', 32)),
    ('Vin V.44', 'pts'): (('Vin I 257', 33), ('Vin I 257', 63)),
    ('Vin V.46', 'pts'): (('Vin I 259', 10), ('Vin I 259', 28)),
    ('Vin V.47', 'pts'): (('Vin I 259', 29), ('Vin I 259', 42)),
    ('Vin V.48', 'pts'): (('Vin I 259', 43), ('Vin I 260', 156)),
    ('Vin V.50', 'pts'): (('Vin I 262', 1), ('Vin I 263', 78)),
    ('Vin V.51', 'pts'): (('Vin I 263', 79), ('Vin I 264', 123)),
    ('Vin V.93', 'pts'): (('Vin I 328', 140), ('Vin I 330', 18)),
    ('Vin V.95', 'pts'): (('Vin I 330', 101), ('Vin I 330', 137)),
    ('Vin V.97', 'pts'): (('Vin I 330', 174), ('Vin I 330', 221)),
    ('Vin V.98', 'pts'): (('Vin I 330', 222), ('Vin I 331', 15)),
    ('Vin V.100', 'pts'): (('Vin I 331', 62), ('Vin I 331', 190)),
    ('Vin V.101', 'pts'): (('Vin I 331', 191), ('Vin I 331', 206)),
    ('Vin V.107', 'pts'): (('Vin I 332', 7), ('Vin I 332', 154)),
    ('Vin V.108', 'pts'): (('Vin I 332', 155), ('Vin I 332', 215)),
    ('Vin V.109', 'pts'): (('Vin I 332', 216), ('Vin I 332', 233)),
    ('Vin V.110', 'pts'): (('Vin I 332', 234), ('Vin I 333', 8)),
    ('Vin V.113', 'pts'): (('Vin I 333', 55), ('Vin I 333', 77)),
    ('Vin V.114', 'pts'): (('Vin I 333', 78), ('Vin I 333', 159)),
    ('Vin V.120', 'pts'): (('Vin I 333', 185), ('Vin I 336', 58)),
    ('Vin VI.2', 'pts'): (('Vin II 3', 1), ('Vin II 3', 235)),
    ('Vin VI.3', 'pts'): (('Vin II 3', 236), ('Vin II 4', 138)),
    ('Vin VI.4', 'pts'): (('Vin II 4', 139), ('Vin II 5', 21)),
    ('Vin VI.14', 'pts'): (('Vin II 8', 215), ('Vin II 9', 156)),
    ('Vin VI.18', 'pts'): (('Vin II 13', 137), ('Vin II 14', 38)),
    ('Vin VI.20', 'pts'): (('Vin II 14', 200), ('Vin II 15', 5)),
    ('Vin VI.21', 'pts'): (('Vin II 15', 6), ('Vin II 15', 151)),
    ('Vin VI.28', 'pts'): (('Vin II 20', 205), ('Vin II 21', 20)),
    ('Vin VI.34', 'pts'): (('Vin II 23', 141), ('Vin II 24', 132)),
    ('Vin VI.36', 'pts'): (('Vin II 25', 1), ('Vin II 25', 20)),
    ('Vin VI.42', 'pts'): (('Vin II 25', 21), ('Vin II 25', 29)),
    ('Vin VI.43', 'pts'): (('Vin II 25', 30), ('Vin II 27', 104)),
    ('Vin VI.47', 'pts'): (('Vin II 27', 121), ('Vin II 28', 39)),
    ('Vin VI.49', 'pts'): (('Vin II 28', 40), ('Vin II 30', 72)),
    ('Vin VI.51', 'pts'): (('Vin II 34', 128), ('Vin II 35', 123)),
    ('Vin VI.53', 'pts'): (('Vin II 35', 124), ('Vin II 36', 168)),
    ('Vin VI.54', 'pts'): (('Vin II 36', 169), ('Vin II 37', 194)),
    ('Vin VI.61', 'pts'): (('Vin II 43', 73), ('Vin II 43', 102)),
    ('Vin VI.63', 'pts'): (('Vin II 44', 136), ('Vin II 45', 119)),
    ('Vin VI.67', 'pts'): (('Vin II 46', 222), ('Vin II 48', 80)),
    ('Vin VI.68', 'pts'): (('Vin II 48', 81), ('Vin II 48', 107)),
    ('Vin VI.70', 'pts'): (('Vin II 49', 40), ('Vin II 49', 119)),
    ('Vin VI.72', 'pts'): (('Vin II 49', 203), ('Vin II 50', 40)),
    ('Vin VI.78', 'pts'): (('Vin II 53', 1), ('Vin II 54', 81)),
    ('Vin VI.87', 'pts'): (('Vin II 68', 166), ('Vin II 70', 78)),
    ('Vin VI.88', 'pts'): (('Vin II 70', 79), ('Vin II 70', 194)),
    ('Vin VI.89', 'pts'): (('Vin II 70', 195), ('Vin II 72', 138)),
    ('Vin VI.91', 'pts'): (('Vin II 73', 140), ('Vin II 74', 83)),
    ('Vin VI.92', 'pts'): (('Vin II 74', 84), ('Vin II 74', 112)),
    ('Vin VI.100', 'pts'): (('Vin II 86', 112), ('Vin II 86', 133)),
    ('Vin VI.105', 'pts'): (('Vin II 95', 144), ('Vin II 97', 95)),
    ('Vin VII.7', 'pts'): (('Vin II 153', 34), ('Vin II 153', 150)),
    ('Vin VII.8', 'pts'): (('Vin II 153', 151), ('Vin II 154', 57)),
    ('Vin VII.26', 'pts'): (('Vin II 176', 196), ('Vin II 176', 221)),
    ('Vin VII.27', 'pts'): (('Vin II 176', 222), ('Vin II 177', 77)),
    ('Vin VII.38', 'pts'): (('Vin II 199', 1), ('Vin II 203', 118)),
    ('Vin VII.41', 'pts'): (('Vin II 210', 62), ('Vin II 211', 55)),
    ('Vin VIII.5', 'pts'): (('Vin V 15', 1), ('Vin V 16', 128)),
    ('Vin VIII.14', 'pts'): (('Vin V 29', 62), ('Vin V 29', 164)),
    ('Vin VIII.15', 'pts'): (('Vin V 29', 165), ('Vin V 30', 37)),
    ('Vin VIII.26', 'pts'): (('Vin V 39', 82), ('Vin V 39', 206)),
    ('Vin VIII.33', 'pts'): (('Vin V 44', 107), ('Vin V 44', 165)),
    ('Vin VIII.40', 'pts'): (('Vin V 60', 139), ('Vin V 61', 184)),
    ('Vin VIII.41', 'pts'): (('Vin V 61', 185), ('Vin V 63', 17)),
    ('Vin VIII.45', 'pts'): (('Vin V 66', 248), ('Vin V 67', 178)),
    ('Vin VIII.46', 'pts'): (('Vin V 67', 179), ('Vin V 69', 97)),
    ('Vin VIII.47', 'pts'): (('Vin V 69', 98), ('Vin V 74', 29)),
    ('Vin VIII.50', 'pts'): (('Vin V 75', 135), ('Vin V 76', 21)),
    ('Vin VIII.55', 'pts'): (('Vin V 78', 107), ('Vin V 79', 46)),
    ('Vin VIII.56', 'pts'): (('Vin V 79', 47), ('Vin V 226', 17)),
    # the same in Cᵉ
    ('Vin III.48', 'bjt'): (('vp-pct-2-4:184', 155), ('vp-pct-2-4:186', 170)),
    ('Vin V.4', 'bjt'): (('vp-mv-4:486', 184), ('vp-mv-4:490', 81)),
    ('Vin V.51', 'bjt'): (('vp-mv-7:660', 2), ('vp-mv-7:662', 261)),
    ('Vin VI.9', 'bjt'): (('vp-cv:28', 1), ('vp-cv:28', 192)),
    ('Vin VI.10', 'bjt'): (('vp-cv:30', 1), ('vp-cv:30', 200)),
    ('Vin VI.87', 'bjt'): (('vp-cv-3:316', 126), ('vp-cv-3:320', 111)),
    ('Vin VI.88', 'bjt'): (('vp-cv-3:320', 116), ('vp-cv-3:322', 76)),
    ('Vin VII.26', 'bjt'): (('vp-cv-5:230', 1), ('vp-cv-5:230', 87)),
    ('Vin VIII.14', 'bjt'): (('vp-pv:96', 4), ('vp-pv:98', 62)),
    ('Vin VIII.15', 'bjt'): (('vp-pv:98', 66), ('vp-pv:100', 66)),
    ('Vin VIII.19', 'bjt'): (('vp-pv:106', 98), ('vp-pv:116', 103)),
    # the same in Sᵉ (its lines are in `data/units/tipitaka.json`)
    ('Vin V.51', 'se'): (('5:158', 3), ('5:161', 122)),
    ('Vin VI.16', 'se'): (('6:44', 43), ('6:45', 130)),
    ('Vin VI.38', 'se'): (('6:95', 61), ('6:97', 74)),
    ('Vin VI.82', 'se'): (('6:254', 86), ('6:258', 42)),
    ('Vin VI.87', 'se'): (('6:282', 1), ('6:286', 999)),
    # the same in Kᵉ (its lines are in `data/units/tipitaka.json`)
    ('Vin IV.103', 'ke'): (('Kh 6:435', 55), ('Kh 6:437', 71)),
    ('Vin IV.135', 'ke'): (('Kh 7:115', 71), ('Kh 7:118', 31)),
    ('Vin VI.38', 'ke'): (('Kh 9:147', 1), ('Kh 9:150', 46)),
    ('Vin VI.87', 'ke'): (('Kh 9:432', 69), ('Kh 9:440', 34)),
    # the cut kept the neighbour's text and lost the unit's own, which the window holds (2026-12-27;
    # every cut of the corpus that pairs far fewer words than its window was read)
    ('SN 45.70', 'pts'): (('SN V 34', 35), ('SN V 34', 84)),
    ('SN 45.62', 'pts'): (('SN V 32', 25), ('SN V 32', 82)),
    ('SN 45.121', 'pts'): (('SN V 41', 2), ('SN V 41', 17)),
    ('SN 35.206', 'pts'): (('SN IV 153', 140), ('SN IV 153', 209)),
    ('SN 24.36', 'pts'): (('SN III 218', 54), ('SN III 218', 133)),
    ('SN 24.36', 'bjt'): (('sn-3-2:424', 104), ('sn-3-2:426', 55)),
    ('SN 35.54', 'bjt'): (('sn-4:70', 4), ('sn-4:70', 81)),
    ('SN 35.55', 'bjt'): (('sn-4:70', 85), ('sn-4:70', 169)),
    ('SN 35.169', 'bjt'): (('sn-4-1-12:296', 54), ('sn-4-1-12:296', 97)),
    ('SN 12.53', 'pts'): (('SN II 86', 1), ('SN II 86', 146)),
    ('SN 22.39', 'pts'): (('SN III 40', 124), ('SN III 41', 19)),
    ('SN 22.118', 'pts'): (('SN III 165', 134), ('SN III 166', 38)),
    ('SN 32.13-52', 'pts'): (('SN III 255', 87), ('SN III 255', 182)),
    ('SN 35.75', 'pts'): (('SN IV 47', 175), ('SN IV 48', 68)),
    ('AN 3.55', 'pts'): (('AN I 158', 1), ('AN I 158', 191)),
    ('AN 3.76', 'pts'): (('AN I 223', 2), ('AN I 223', 70)),
    ('AN 4.79', 'pts'): (('AN II 81', 127), ('AN II 82', 173)),
    ('AN 10.171', 'bjt'): (('an-10-4:464', 57), ('an-10-4:464', 171)),
    ('AN 10.173', 'bjt'): (('an-10-4:476', 36), ('an-10-4:476', 218)),
    ('Thag 1.8', 'pts'): (('Th & Th 2', 107), ('Th & Th 2', 122)),
    ('Kv I.9', 'pts'): (('Kv 159', 23), ('Kv 163', 182)),
    ('SN 48.71-82', 'bjt'): (('sn-5-4:418', 6), ('sn-5-4:420', 39)),
    # the PTS prints of this sutta only «na tumhākaṃ …pe…»; what was collated was the end of 35.101
    ('SN 35.102', 'pts'): NOT_COLLATED,
}

#: **Note exceptions** (2026-11-24): runs of notes the aligner misplaces INSIDE
#: the unit, where no window cut can help, read case by case. Per (unit, siglum):
#: (first, last base position as `Variant.position`, base word at each, reason).
#: The siglum's readings in that span are not printed; if the base words no
#: longer stand there (the VRI changed) nothing is removed and the report says so.
#: A sixth element, when given, is the reading put there instead of removing it
#: ('' = the witness is silent, as where it abbreviates).
NOTE_EXCEPTIONS = {
    # Both editions abridge the rounds of robe, alms, lodging, village… one by one with «…pe…»,
    # where the VRI joins them: the next round shares more words with the VRI's than its own does,
    # so no weighing of words puts them right (2026-12-27).
    ('MN 114', 'Ee'): [(a, b, wa, wb, 'la edición abrevia cada serie por su lado', '')
                       for a, b, wa, wb in ((2295, 2295, 'gāmaṃpāhaṃ', 'gāmaṃpāhaṃ'),
                                            (2326, 2366, 'sāriputta', 'sevitabbo'),
                                            (2441, 2465, 'yathārūpañca', 'mayā'),
                                            (2480, 2480, 'nigamo', 'nigamo'))],
    ('MN 114', 'Ce'): [(a, b, wa, wb, 'la edición abrevia cada serie por su lado', '')
                       for a, b, wa, wb in ((1683, 1751, 'attabhāvapaṭilābhanti', 'abhivaḍḍhanti'),
                                            (2326, 2366, 'sāriputta', 'sevitabbo'),
                                            (2441, 2468, 'yathārūpañca', 'vuttaṃ'))]
                      + [(1658, 1658, 'vadāmi', 'vadāmi', 'la edición abrevia'),
                         (1752, 1752, 'attabhāvapaṭilābhaṃpāhaṃ', 'attabhāvapaṭilābhaṃpāhaṃ',
                          'palabras de las series que solo la edición repite')],
    # The PTS abbreviates the rest of the rule with «(see VII.2.1-3. Instead of māyye kupitā
    # etc. read …)» (Vin IV 238); the instruction's words were taken as Eᵉ's reading of
    # «sace paṭinissajjati … sā bhikkhunī» («see instead of»). Eᵉ is silent there.
    ('Vin III.12', 'Ee'): [(292, 292, 'bhikkhunī', 'bhikkhunī', 'instrucción de remisión de la PTS', '')],
    ('Vv 58', 'Ee'): [(1, 6, 'uccamidaṃ', 'yojanāni',
                        'la PTS abrevia la estrofa común con «…pe…» (Vv 87); la lectura era el '
                        'colofón de Vv 57 y el título de Vv 58', '')],
    ('AN 2.65-77', 'Ee'): [(7, 7, 'pabbajitasukhañca', 'pabbajitasukhañca',
                             'la PTS imprime «gihīsukhañ ca pabbajjāsukhañ ca» (A I 82); el cotejo puso '
                             'las dos palabras en la celda anterior', 'pabbajjāsukhañ ca')],
    # The VRI writes the cakkhu–sota, –ghāna, –itthi blocks in full and abridges
    # cakkhu–purisa as «sadisaṃ»; the Thai writes all four. The aligner shifts
    # the series one block (sota→ghāna, ghāna→itthi, itthi→purisa), ~20 notes.
    ('Yam II.5', 'Se'): [(34077, 34257, 'sotindriyaṃ', 'itthindriyañca',
                          'serie desplazada un bloque')],
    # Third block (pacchimikāya): the VRI writes each «dvīhatīhaṃ vasitvā» item as
    # a full paragraph; Sᵉ and Kᵉ list them after the two «tadaheva» paragraphs,
    # and the aligner pairs the VRI's paragraphs with those («tadaheva»).
    ('Vin IV.117', 'Se'): [(669, 669, 'pacchimikāya', 'pacchimikāya', 'palabras de otra frase de la unidad'),
                           (674, 674, 'bahiddhā', 'bahiddhā', 'palabras de otra frase de la unidad'),
                           (703, 703, 'pana', 'pana', 'palabras de otra frase de la unidad'),
                           (710, 710, 'so', 'so', 'palabras de otra frase de la unidad'),
                           (720, 720, 'senāsanaṃ', 'senāsanaṃ', 'palabras de otra frase de la unidad'),
                           (734, 734, 'pacchimikā', 'pacchimikā', 'palabras de otra frase de la unidad'),
                           (741, 741, 'dukkaṭassa', 'dukkaṭassa', 'palabras de otra frase de la unidad'),
                           (769, 769, 'vasitvā', 'vasitvā', 'testigo abrevia la serie'),
                           (810, 810, 'vasitvā', 'vasitvā', 'testigo abrevia la serie')],
    # «ahiriko … pe … anottāpī»: the reading lands on the refrain the PTS
    # abridges, and the next word is said to be omitted
    ('AN 5.10', 'Ee'): [(40, 41, 'āpajjituṃ', 'anottappī', 'nota junto a la marca …pe…')],
    # The VRI writes suttas 1 and 2 whole (each with its negative closing) and
    # lists 3–10 under a third closing; the BJT lists all ten under one closing
    # and then the positive series. The VRI's third closing is paired with the
    # BJT's positive one («bahujanahitāya … puññaṃ … ṭhapentīti»).
    ('AN 1.150-169', 'Ce'): [(108, 121, 'bahujanaahitāya', 'apuññaṃ',
                              'cierre emparejado con el positivo')],
    ('Vin IV.117', 'Ke'): [(669, 669, 'pacchimikāya', 'pacchimikāya', 'palabras de otra frase de la unidad'),
                           (674, 674, 'bahiddhā', 'bahiddhā', 'palabras de otra frase de la unidad'),
                           (703, 703, 'pana', 'pana', 'palabras de otra frase de la unidad'),
                           (710, 710, 'so', 'so', 'palabras de otra frase de la unidad'),
                           (720, 720, 'senāsanaṃ', 'senāsanaṃ', 'palabras de otra frase de la unidad'),
                           (734, 734, 'pacchimikā', 'pacchimikā', 'palabras de otra frase de la unidad'),
                           (741, 741, 'dukkaṭassa', 'dukkaṭassa', 'palabras de otra frase de la unidad'),
                           (769, 769, 'vasitvā', 'vasitvā', 'testigo abrevia la serie'),
                           (810, 810, 'vasitvā', 'vasitvā', 'testigo abrevia la serie')],
    # Runs the per-edition pass pairs one round or one block off (2026-12-22), read against
    # the pages. The edition abridges («…pe…», or «to be expanded») and prints one round where
    # the VRI prints two or three; what it prints was paired with the wrong one.
    ('AN 9.26', 'Ce'): [
        (20, 20, 'devadatto', 'devadatto', 'ronda desplazada',
         'āvuso bhikkhavoti āvusoti kho te bhikkhu āyasmato candikāputtassa paccassosuṃ '
         'āyasmā candikāputto etadavoca devadatto'),
        (26, 26, 'yato', 'yato', 'ronda desplazada', 'bhikkhūnaṃ evaṃ dhammaṃ deseti yato ca'),
        (30, 30, 'cetasā', 'cetasā', 'ronda desplazada'),
        (31, 31, 'citaṃ', 'citaṃ', 'ronda desplazada', 'cittaṃ paricitaṃ'),
        (44, 45, 'itthattāyāti', 'pajānāmīti', 'ronda desplazada'),
        (47, 47, 'vutte', 'vutte', 'ronda desplazada', 'atha kho'),
        (51, 66, 'candikāputtaṃ', 'cetasā', 'ronda desplazada'),
        (67, 67, 'citaṃ', 'citaṃ', 'ronda desplazada', 'cittaṃ paricitaṃ'),
        (80, 112, 'itthattāyāti', 'kho', 'ronda desplazada'),
        (143, 207, 'dutiyampi', 'pajānāmīti', 'la BJT abrevia la segunda ronda')],
    ('SN 34.15', 'Ee'): [(46, 46, 'jhāyī', 'jhāyī', 'instrucción «catukoṭikaṃ vitthāretabbaṃ»', '')],
    ('SN 35.24', 'Ee'): [(34, 34, 'pahātabbaṃ', 'pahātabbaṃ', 'bloque desplazado'),
                         (45, 55, 'tampi', 'adukkhamasukhaṃ', 'la PTS abrevia sota y ghāna', '')],
    ('SN 36.27', 'Ee'): [(26, 26, 'atthaṅgamañca', 'atthaṅgamañca', 'bloque desplazado', 'atthagamaṃ ca'),
                         (31, 31, 'nappajānanti', 'nappajānanti', 'bloque desplazado'),
                         (64, 80, 'kho', 'yathābhūtaṃ', 'la PTS abrevia el segundo bloque', '')],
    ('SN 51.5', 'Ee'): [(75, 75, 'iddhipadesaṃ', 'iddhipadesaṃ', 'bloque desplazado'),
                        (76, 76, 'abhinipphādesuṃ', 'abhinipphādesuṃ', 'bloque desplazado', 'abhipphādesuṃ'),
                        (93, 93, 'iddhipadesaṃ', 'iddhipadesaṃ', 'la PTS abrevia el segundo bloque', '')],
    ('SN 55.19', 'Ee'): [(4, 4, 'kho', 'kho', 'encabezamiento repartido',
                          'devacārika ekam samayaṃ āyasmā mahāmoggalāno sāvatthiyaṃ viharati '
                          'jetavane anāthapiṇḍikassa ārame atha kho'),
                         (10, 10, 'puriso', 'puriso', 'encabezamiento repartido'),
                         (24, 24, 'pāturahosi', 'pāturahosi', 'encabezamiento repartido', ''),
                         (45, 45, 'mahāmoggallāno', 'mahāmoggallāno', 'la PTS abrevia', ''),
                         (84, 84, 'hoti', 'hoti', 'encabezamiento repartido', '')],
    # Read against the pages (2026-12-23). Vibh 345-346 print the lists in two columns, and the
    # digital text mixes them line by line: words the page has were told absent or inserted.
    ('Vibh I.17', 'Ee'): [
        (16, 16, 'paṭibhānamado', 'paṭibhānamado', 'lista en dos columnas', 'paṭibhāṇamado'),
        (18, 18, 'piṇḍapātikamado', 'piṇḍapātikamado', 'lista en dos columnas'),
        (19, 19, 'anavaññātamado', 'anavaññātamado', 'lista en dos columnas', 'anavaññattimado'),
        (20, 32, 'iriyāpathamado', 'thambho', 'lista en dos columnas'),
        (37, 42, 'siṅgaṃ', 'tandī', 'lista en dos columnas'),
        (43, 43, 'vijambhitā', 'vijambhitā', 'lista en dos columnas', 'vijambhikā'),
        (44, 44, 'bhattasammado', 'bhattasammado', 'lista en dos columnas'),
        (48, 50, 'kuhanā', 'nemittikatā', 'lista en dos columnas'),
        (91, 92, 'mānātimāno', 'omāno', 'lista en dos columnas')],
    # SN I 64 lacks «āraddhaviriyo Ānanda Sāriputto»; the omission was put one praise before.
    ('SN 2.29', 'Ee'): [(159, 159, 'sāriputto', 'sāriputto', 'omisión desplazada'),
                        (160, 160, 'asaṃsaṭṭho', 'asaṃsaṭṭho', 'omisión desplazada', 'asaṃsattho'),
                        (163, 163, 'āraddhavīriyo', 'āraddhavīriyo', 'omisión desplazada', '')],
    # 2026-12-23, Vinaya: the window is right, but the note took the words of another sentence of
    # the unit. Where the edition abridges the passage it is silent; where it prints the base's own
    # words, the reading goes.
    ('Vin I.13', 'Ee'): [
        (4125, 4125, 'ca', 'ca', 'la edición abrevia'),
        (2001, 2001, 'paṭhamaṃ', 'paṭhamaṃ', 'la edición abrevia', ''),
        (2027, 2027, 'paṭhamaṃ', 'paṭhamaṃ', 'la edición abrevia', ''),
        (2793, 2793, 'rāgo', 'rāgo', 'palabras de otra frase de la unidad'),
        # not at 2841, 2847, 2876 and 2902: the PTS prints «mohā ca me cittaṃ vinīvaraṇan ti
        # sampajānamusā bhaṇantassa», «tatiyañ ca jhānaṃ» and «catutthañ ca jhānaṃ» (2026-12-27)
        (2884, 2884, 'tatiyassa', 'tatiyassa', 'la edición abrevia', ''),
        (2886, 2886, 'jhānassa', 'jhānassa', 'la edición abrevia', ''),
        (2907, 2907, 'dutiyassa', 'dutiyassa', 'la edición abrevia', ''),
        (2910, 2910, 'catutthassa', 'catutthassa', 'la edición abrevia', ''),
        (2920, 2920, 'mayāti', 'mayāti', 'la edición abrevia', ''),
        (2928, 2928, 'suññatañca', 'suññatañca', 'la edición abrevia', ''),
        (2994, 2994, 'dutiyañca', 'dutiyañca', 'la edición abrevia', '')],
    ('Vin I.13', 'Se'): [
        (4125, 4125, 'ca', 'ca', 'palabras de otra frase de la unidad'),
        (3098, 3098, 'arahattassa', 'arahattassa', 'la edición abrevia', ''),
        (3112, 3112, 'tatiyañca', 'tatiyañca', 'la edición abrevia', ''),
        (3144, 3144, 'rāgā', 'rāgā', 'la edición abrevia', ''),
        (3149, 3149, 'dosā', 'dosā', 'la edición abrevia', ''),
        (3153, 3153, 'vinīvaraṇaṃ', 'vinīvaraṇaṃ', 'la edición abrevia', ''),
        (3165, 3165, 'jhānaṃ', 'jhānaṃ', 'la edición abrevia', '')],
    ('Vin I.13', 'Ke'): [
        (4125, 4125, 'ca', 'ca', 'palabras de otra frase de la unidad'),
        (3098, 3098, 'arahattassa', 'arahattassa', 'la edición abrevia', ''),
        (3112, 3112, 'tatiyañca', 'tatiyañca', 'la edición abrevia', ''),
        (3144, 3144, 'rāgā', 'rāgā', 'la edición abrevia', ''),
        (3149, 3149, 'dosā', 'dosā', 'la edición abrevia', ''),
        (3153, 3153, 'vinīvaraṇaṃ', 'vinīvaraṇaṃ', 'la edición abrevia', ''),
        (3165, 3165, 'jhānaṃ', 'jhānaṃ', 'la edición abrevia', '')],
    ('Vin I.16', 'Ee'): [
        (1686, 1686, 'dadhivaṇṇaṃ', 'dadhivaṇṇaṃ', 'la edición abrevia'),
        (741, 741, 'ārogyatthāya', 'ārogyatthāya', 'la edición abrevia', ''),
        (1703, 1703, 'pītakaṃ', 'pītakaṃ', 'palabras de otra frase de la unidad'),
        (1718, 1718, 'pītakaṃ', 'pītakaṃ', 'palabras de otra frase de la unidad'),
        (1745, 1745, 'lohitakaṃ', 'lohitakaṃ', 'palabras de otra frase de la unidad')],
    ('Vin II.127', 'Ee'): [
        (336, 336, 'asañcicca', 'asañcicca', '«nis», abreviatura de la PTS'),
        (434, 434, 'asañcicca', 'asañcicca', '«nis», abreviatura de la PTS'),
        (534, 534, 'asañcicca', 'asañcicca', '«nis», abreviatura de la PTS')],
    ('Vin III.11', 'Ee'): [
        (361, 361, 'sikkhaṃ', 'sikkhaṃ', 'palabras de otra frase de la unidad')],
    ('Vin IV.86', 'Se'): [
        (9, 9, 'abyattā', 'abyattā', 'la página trae la frase (vol. 4, p. 232); el texto digital la omite')],
    ('Vin IV.95', 'Ee'): [
        (702, 702, 'ārocetabbā', 'ārocetabbā', 'palabras de otra frase de la unidad'),
        (704, 704, 'anāpatti', 'anāpatti', 'palabras de otra frase de la unidad'),
        (739, 739, 'vuṭṭhitāya', 'vuṭṭhitāya', 'palabras de otra frase de la unidad')],
    ('Vin V.54', 'Ee'): [
        (133, 133, 'satta', 'satta', 'la edición abrevia', ''),
        (138, 138, 'pokkharaṇīsahassāni', 'pokkharaṇīsahassāni', 'la edición abrevia', '')],
    ('Vin V.54', 'Se'): [
        (206, 206, 'subhikkhā', 'subhikkhā', 'palabras de otra frase de la unidad')],
    ('Vin V.54', 'Ke'): [
        (206, 206, 'subhikkhā', 'subhikkhā', 'palabras de otra frase de la unidad')],
    ('Vin V.54', 'Ce'): [
        (206, 206, 'subhikkhā', 'subhikkhā', 'palabras de otra frase de la unidad')],
    ('Vin VI.34', 'Ee'): [
        (126, 126, 'nappaṭippassambhetabbaṃ', 'nappaṭippassambhetabbaṃ', 'la edición abrevia', '')],
    ('Vin VII.28', 'Ee'): [
        (19, 19, 'sāmaṇerā', 'sāmaṇerā', 'palabras de otra frase de la unidad'),
        (56, 56, 'yācitvā', 'yācitvā', 'la edición abrevia', ''),
        (81, 81, 'itthannāmaṃ', 'itthannāmaṃ', 'la edición abrevia', ''),
        (89, 89, 'sāmaṇerapesakassa', 'sāmaṇerapesakassa', 'la edición abrevia', '')],
    ('Vin VII.34', 'Ee'): [
        (450, 450, 'atha', 'atha', 'palabras de otra frase de la unidad'),
        (453, 453, 'aṭṭha', 'aṭṭha', 'palabras de otra frase de la unidad'),
        (458, 458, 'soḷasa', 'soḷasa', 'palabras de otra frase de la unidad'),
        (464, 464, 'aṭṭha', 'aṭṭha', 'palabras de otra frase de la unidad'),
        (511, 511, 'mā', 'mā', 'la edición abrevia', ''),
        (523, 523, 'uyyojesi', 'uyyojesi', 'la edición abrevia', '')],
    ('Vin VII.35', 'Ce'): [
        (317, 317, 'aparisuddhañāṇadassano', 'aparisuddhañāṇadassano', 'palabras de otra frase de la unidad'),
        (319, 319, 'parisuddhañāṇadassanomhīti', 'parisuddhañāṇadassanomhīti',
         'palabras de otra frase de la unidad')],
    ('Vin VII.46', 'Ce'): [
        (187, 187, 'khambhakatena', 'khambhakatena', 'palabras de otra frase de la unidad')],
    ('Vin VIII.16', 'Ce'): [
        (24, 24, 'olokentena', 'olokentena', 'palabras de otra frase de la unidad'),
        (27, 27, 'dukkaṭaṃ', 'dukkaṭaṃ', 'palabras de otra frase de la unidad'),
        (44, 44, 'omasitvā', 'omasitvā', 'palabras de otra frase de la unidad'),
        (218, 218, 'dukkaṭaṃ', 'dukkaṭaṃ', 'palabras de otra frase de la unidad')],
    ('Vin VIII.17', 'Ce'): [
        (28, 28, 'dukkaṭaṃ', 'dukkaṭaṃ', 'palabras de otra frase de la unidad')],
    ('Vin VIII.14', 'Ee'): [
        (258, 258, 'nisīdantassa', 'nisīdantassa', 'la edición abrevia', '')],
    ('Vin VIII.15', 'Ce'): [
        (58, 58, 'pārupitvā', 'pārupitvā', 'la edición abrevia', ''),
        (79, 79, 'oguṇṭhitena', 'oguṇṭhitena', 'palabras de otra frase de la unidad'),
        (97, 97, 'pārupitvā', 'pārupitvā', 'la edición abrevia', ''),
        (113, 113, 'samuṭṭhāti', 'samuṭṭhāti', 'la edición abrevia', ''),
        (187, 187, 'samuṭṭhāti', 'samuṭṭhāti', 'la edición abrevia', ''),
        (193, 193, 'bahuṃ', 'bahuṃ', 'palabras de otra frase de la unidad'),
        (205, 205, 'samuṭṭhāti', 'samuṭṭhāti', 'la edición abrevia', ''),
        (213, 213, 'dukkaṭaṃ', 'dukkaṭaṃ', 'palabras de otra frase de la unidad')],
    # 2026-12-28: read in the editions' texts, and false; no rule tells them from the true ones
    ('Vin I.13', 'Ce'): [
        (3594, 3594, 'samukkheṭitoti', 'samukkheṭitoti', 'palabras de otra frase de la unidad')],
    ('Vin IV.21', 'Ee'): [
        (85, 85, 'paṇāmitā', 'paṇāmitā', 'palabras de otra frase de la unidad'),
        (234, 234, 'paṇāmetabbo', 'paṇāmetabbo', 'palabras de otra frase de la unidad')],
    ('SN 33.6-10', 'Ce'): [
        (44, 44, 'adassanā', 'adassanā', 'título de la edición, no texto'),
        (46, 46, 'saññāya', 'saññāya', 'título de la edición, no texto')],
    ('SN 35.153', 'Ee'): [
        (234, 234, 'vā', 'vā', 'palabras de otra frase de la unidad')],
    ('SN 45.98-102', 'Ee'): [
        (34, 34, 'bhikkhu', 'bhikkhu', 'título de la edición, no texto'),
        (45, 45, 'bhikkhu', 'bhikkhu', 'título de la edición, no texto')],
    ('SN 46.55', 'Ce'): [
        (693, 693, 'yathābhūtaṃ', 'yathābhūtaṃ', 'palabras de otra frase de la unidad')],
    ('SN 51.32', 'Ee'): [
        (58, 58, 'vikkhitto', 'vikkhitto', 'palabras de otra frase de la unidad')],
    ('AN 3.61', 'Ee'): [
        (880, 880, 'pajahatha', 'pajahatha', 'la edición abrevia')],
    ('AN 11.6', 'Ee'): [
        (83, 87, 'nigaccheyya', 'bhikkhu', 'palabras de otra frase de la unidad')],
    ('Peṭ 17.8', 'Ce'): [
        (11659, 11659, 'adhippāyo', 'adhippāyo', 'palabras de otra frase de la unidad')],
    ('Yam I.3', 'Ee'): [
        (12299, 12299, 'yassa', 'yassa', 'la edición abrevia'),
        (12300, 12300, 'yattha', 'yattha', 'la edición abrevia'),
        (12302, 12302, 'āmantā', 'āmantā', 'la edición abrevia')],
}

#: **Read the Mahāsaṅgīti to where the unit ends** (phase 1 of
#: docs/planes/PLAN-ediciones-sin-decir.md): `ms.span` instead of `ms.link` in `texts`, the
#: rule the pages already follow (`_until_the_next`). Measured (`research/precision/
#: measure_window.py`: 110 units, 103,126 words of Mᵉ read before and 790,087 after; the gate
#: opens in 47 units; no entry of another edition moves, because Mᵉ is collated apart).
#: **On by default since 2026-11-25**, by Jorge's order («enciende»); nothing is published until
#: he orders the regeneration. `FOUREDITIONS_MS_SPAN=0` reads off.
MS_SPAN = os.environ.get('FOUREDITIONS_MS_SPAN', '1') != '0'

#: **Units where the Mahāsaṅgīti's window is not read** (2026-11-26), though `MS_SPAN` is on.
#: With the window the edition takes part in the joint collation of units it did not reach.
#: There its «escribe entero» entries take lemmas of ten and more words, and what Cᵉ and Sᵉ
#: read inside them is composed as `otro`, without a reading: their notes are lost. The first
#: measure of the window (2026-11-25) compared the entries as the collation gives them, and
#: saw none of it: 0 moved. Composed as the regeneration composes (`collated.aparato`;
#: `research/precision/measure_window.py`, `window_displaces.tsv`), 738 claims of the other
#: editions are lost in 53 of the 110 units the window reads, and the first regeneration with
#: it on took 470 published notes of Cᵉ and Sᵉ out of the XML, 433 of them in Paṭṭh VI. So, as
#: `KE_AFTER`, a table read unit by unit with what was measured of each: claims of the other
#: editions lost and gained with the window on, and claims of Mᵉ gained. In the other 57
#: units nothing is lost. To read the window in one of these: take it out and regenerate.
#: While the composition does not keep a reading inside the lemma of another's, the table
#: is what makes true that Mᵉ gains without moving what is others'.
MS_NO_SPAN = frozenset({
    'Dhs I.9',      # lose 3, gain 7; Mᵉ +147
    'Dhs I.11',     # lose 2, gain 4; Mᵉ +88
    'Kv I.27',      # lose 2
    'Kv I.31',      # lose 2
    'Kv I.35',      # lose 2
    'Kv I.37',      # lose 1
    'Kv I.48',      # lose 1
    'Kv I.51',      # lose 2
    'Kv I.53',      # lose 8; Mᵉ +6
    'Kv I.60',      # lose 1
    'Kv I.61',      # lose 1; Mᵉ +3
    'Kv I.67',      # lose 1; Mᵉ +2
    'Kv I.68',      # lose 2
    'Kv I.71',      # lose 4; Mᵉ +2
    'Kv I.75',      # lose 3; Mᵉ +2
    'Kv I.76',      # lose 20; Mᵉ +8
    'Kv I.77',      # lose 5; Mᵉ +2
    'Kv I.84',      # lose 2; Mᵉ +1
    'Kv I.85',      # lose 1; Mᵉ +1
    'Kv I.88',      # lose 2; Mᵉ +1
    'Kv I.94',      # lose 1; Mᵉ +1
    'Kv I.96',      # lose 1; Mᵉ +2
    'Kv I.97',      # lose 2; Mᵉ +2
    'Kv I.102',     # lose 1
    'Kv I.123',     # lose 7; Mᵉ +5
    'Kv I.124',     # lose 10; Mᵉ +6
    'Kv I.132',     # lose 1; Mᵉ +2
    'Kv I.141',     # lose 1
    'Kv I.144',     # lose 2
    'Kv I.147',     # lose 1; Mᵉ +1
    'Kv I.151',     # lose 2; Mᵉ +2
    'Paṭṭh I.3',    # lose 14, gain 2; Mᵉ +979
    'Paṭṭh III.1',  # lose 5; Mᵉ +483
    'Paṭṭh VI.4',   # lose 2, gain 1; Mᵉ +5
    'Paṭṭh VI.9',   # lose 1; Mᵉ +32
    'Paṭṭh VI.10',  # lose 4, gain 5; Mᵉ +119
    'Paṭṭh VI.11',  # lose 127; Mᵉ +187
    'Paṭṭh VI.12',  # lose 42; Mᵉ +82
    'Paṭṭh VI.13',  # lose 57; Mᵉ +131
    'Paṭṭh VI.15',  # lose 3, gain 21; Mᵉ +14
    'Paṭṭh VI.16',  # lose 13; Mᵉ +36
    'Paṭṭh VI.17',  # lose 66; Mᵉ +247
    'Paṭṭh VI.18',  # lose 132; Mᵉ +167
    'Paṭṭh VI.19',  # lose 107; Mᵉ +177
    'Paṭṭh VI.20',  # lose 45, gain 1; Mᵉ +162
    'Vin II.123',   # lose 1, gain 1; Mᵉ +1
    'Vin III.121',  # lose 6, gain 10; Mᵉ −6
    'Vin VIII.38',  # lose 3, gain 2; Mᵉ +7
    'Vin VIII.56',  # lose 3; Mᵉ +114
    'Yam I.2',      # lose 3; Mᵉ +124
    'Yam I.3',      # lose 3; Mᵉ +103
    'Yam I.5',      # lose 4, gain 1; Mᵉ +110
    'Yam I.6',      # lose 3; Mᵉ +98
})

#: **Units whose Mahāsaṅgīti is read by the Thai pages** (`ms.by_pages`, 2026-12-10). In
#: the 32 units the card said of Mᵉ «unavailable» in the Abhidhamma and the Vinaya, the row's
#: SuttaCentral id brings another stretch than the unit (the Mahāsaṅgīti divides those books
#: otherwise than the VRI) and the gate kept it out (0.05–0.29). SuttaCentral marks where each
#: page of the Thai edition of 1927 begins, which is our Sᵉ; the unit's Sᵉ pages give its
#: stretch, and the gate lets it in in all 32 (0.46–0.97). Measured as `MS_NO_SPAN` was
#: (composed as the regeneration composes, by the id and by the pages): at first Mᵉ gained
#: 3,028 claims and the other editions lost 680, as with the window: a note of Mᵉ alone won
#: the overlaps the composition cannot harmonise. With Mᵉ yielding there (`tex._harmonize`),
#: Mᵉ gains 2,642 and the others lose 23, in 7 units (Paṭṭh I.3, VI.4, VI.20, Dhs I.9, Yam I.5,
#: Vin III.125, Vin VIII.38), which stay out. Only the units where nothing of the others is
#: lost. `FOUREDITIONS_MS_PAGES=0` reads them by the id again.
MS_PAGES = os.environ.get('FOUREDITIONS_MS_PAGES', '1') != '0'

#: **Mᵉ by the book mapping** (docs/PLAN-ms-mapeo-1a1.md, phase 4, 2026-12-11): each unit reads
#: the Ms words the alignment of its whole VRI book pairs with its own VRI words
#: (`ms_books.unit_pieces`), in place of `ms.link`, `MS_SPAN`, `MS_NO_SPAN` and `MS_BY_PAGES`.
#: A unit the mapping does not place keeps the row's id. On by Jorge's decision, before phase
#: 4 ended (2026-12-11: «esto yo lo pondría de todas maneras junto a los 4, sin importar el
#: resultado. Lo vamos corrigiendo en el camino»); `FOUREDITIONS_MS_BOOKS=0` turns it off.
MS_BOOKS = os.environ.get('FOUREDITIONS_MS_BOOKS', '1') != '0'
MS_BY_PAGES = frozenset({
    'Kv I.123',    # Mᵉ +2
    'Kv I.124',    # Mᵉ +2
    'Kv I.53',     # Mᵉ +2
    'Kv I.61',     # Mᵉ +2
    'Kv I.67',     # Mᵉ +1
    'Kv I.76',     # Mᵉ +1
    'Kv I.77',     # Mᵉ +0
    'Kv I.88',     # Mᵉ +0
    'Paṭṭh VI.10', # Mᵉ +56
    'Paṭṭh VI.11', # Mᵉ +157
    'Paṭṭh VI.12', # Mᵉ +60
    'Paṭṭh VI.13', # Mᵉ +96
    'Paṭṭh VI.16', # Mᵉ +32
    'Paṭṭh VI.17', # Mᵉ +213
    'Paṭṭh VI.18', # Mᵉ +94
    'Paṭṭh VI.19', # Mᵉ +116
    'Paṭṭh VI.9',  # Mᵉ +31
    'Vin I.16',    # Mᵉ +2
    'Vin II.1',    # Mᵉ +0
    'Vin II.123',  # Mᵉ +1
    'Vin III.5',   # Mᵉ +2
    'Vin VIII.56', # Mᵉ +114
    'Yam I.2',     # Mᵉ +123
    'Yam I.3',     # Mᵉ +102
    'Yam I.6',     # Mᵉ +98
})

#: **Cambodian text after the locator** (the same phase). The Cambodian is cited by the
#: lines of its index (`ke-loci.tsv`), which name 93.0 % of the copy's lines. Three files are
#: named by no locator: each continues a unit whose locator stops at the previous volume
#: (`ke:multi-volumen`), and in those three units lie 3,816 of the 6,566 cells of Kᵉ without
#: a reading. Not a rule: of the six multi-volume units, in the other three the next volume
#: is another book (Kv I.77, Vin IV.105, Vin VIII.56), and in 121 more units the text no
#: locator names after the locator is read beyond the base already (phase 0a). So, as
#: `WINDOW_EXCEPTIONS`, a table read case by case: unit → the files read after its locator,
#: with what was measured of each. A file is read only if the copy has it: one that is
#: missing is reported and its entry does not apply.
KE_AFTER = {
    'Paṭṭh I.3': ('96-patthana3.txt',),      # 18,485 words: 37 % of the base read, 67 % with it
    'Yam I.7': ('90-yam4.txt',),             # 20,880 words: 60 % read, 107 % with it
    'Yam II.5': ('93-yam7.txt',),            # 25,437 words: 63 % read, 111 % with it
}
#: **On by default since 2026-11-25**, by Jorge's order («enciende Ke en la regeneración y que
#: quede encendido por defecto»), given what was measured (`research/precision/measure_window.py`):
#: in the three units Kᵉ goes from 665 readings to 2,854, and 249 entries of the other editions
#: move (`window_moves.tsv`), because the Cambodian now takes part in the joint collation.
#: `FOUREDITIONS_KE_SPAN=0` reads off.
KE_SPAN = os.environ.get('FOUREDITIONS_KE_SPAN', '1') != '0'


def _note_exceptions(out: list, base_words: list, unit, report: dict) -> list:
    """`out` without the readings `NOTE_EXCEPTIONS` names for this unit."""
    for (u, sig), spans in NOTE_EXCEPTIONS.items():
        if u != unit:
            continue
        for a, b, wa, wb, *rest in spans:
            if not (0 < a <= b <= len(base_words)
                    and base_words[a - 1] == wa and base_words[b - 1] == wb):
                report['excepción de nota sin su sitio'] = \
                    report.get('excepción de nota sin su sitio', 0) + 1
                continue
            for k, v in enumerate(out):
                if a <= v.position <= b and sig in v.readings:
                    l = dict(v.readings)
                    if len(rest) > 1:
                        l[sig] = rest[1]
                        key = 'lecturas sustituidas por excepción de nota'
                    else:
                        l.pop(sig)
                        key = 'lecturas quitadas por excepción de nota'
                    out[k] = dataclasses.replace(v, readings=l)
                    report[key] = report.get(key, 0) + 1
    return out


def _silences_by_hand(out: list, unit, quiet: dict) -> None:
    """In the per-word map, the silences `NOTE_EXCEPTIONS` puts in this unit: what was read on the
    page goes before what the alignment put there (`OMISSION_NEEDS_MAP`)."""
    for (u, sig), spans in NOTE_EXCEPTIONS.items():
        if u != unit:
            continue
        for a, b, _, _, *rest in spans:
            for v in out if rest[1:] == [''] else ():
                if a <= v.position <= b and v.readings.get(sig) == '':
                    for p in range(v.position - len(v.base.split()) + 1, v.position + 1):
                        quiet.setdefault(p, {})[sig] = 'om.'


def _window_exception(t, sheets, e: str, report: dict):
    """`t` cut to the words between the unit's borders, prepared (`CE_WINDOWS`) or read case by case
    (`WINDOW_EXCEPTIONS`), or None."""
    unit = (sheets or {}).get(UNIT_ID)
    prepared = _ce_windows() if e == 'bjt' and unit else None
    bounds = prepared.bounds(unit) if prepared else None
    cut = 'Ce: palabras fuera de la ventana preparada' if bounds else 'palabras cortadas por excepción de ventana'
    if prepared and prepared.stale(unit):
        report[prepared.STALE] = report.get(prepared.STALE, 0) + 1
    # before the exceptions: that of SN 38.2 counts the words of its sheet without the titles
    bounds = bounds or WINDOW_EXCEPTIONS.get((unit, e))
    if not bounds:
        return None
    if bounds == NOT_COLLATED:
        report['testigo fuera por excepción'] = \
            report.get('testigo fuera por excepción', 0) + 1
        return Text([])
    order = {r: i for i, (r, _) in enumerate(_address_sheets(sheets, e) or ())}
    lo, hi = ((order.get(r), o) for r, o in bounds)
    if lo[0] is None or hi[0] is None:
        report['excepción de ventana sin su hoja'] = \
            report.get('excepción de ventana sin su hoja', 0) + 1
        return None
    words = t.split()
    inside = [i for i, w in enumerate(words) if getattr(w, 'origin', None)
              and lo <= (order.get(w.origin[0][0], -1), w.origin[0][1])
              and (order.get(w.origin[-1][0], len(order)), w.origin[-1][1]) <= hi]
    # a word with no address on the sheets —a hyphen joined, an abbreviation developed— between two
    # of the window is of the window (2026-12-27: left out, 33 units told it omitted: Vin VI.18, Eᵉ)
    keep = words[inside[0]:inside[-1] + 1] if inside else []
    n = len(words) - len(keep)
    report[cut] = report.get(cut, 0) + n
    return Text(keep)


def _walk_sheets(sheets) -> dict:
    """`sheets` as the colony and the expansion walk them: Sᵉ as its span."""
    if not sheets or SE_SPAN not in sheets:
        return sheets or {}
    return {**sheets, 'se': sheets[SE_SPAN]}


def _se_pages(u: dict) -> list:
    """`(ref, raw page text)` of the Thai pages the unit's span touches,
    `ref` = `volume:page` (`9:178`), raw so that `texts` normalizes it like
    the other sheets."""
    from foureditions.sources import se as _se
    loc = u.get('se') or {}
    if not loc.get('file') or not loc.get('lines'):
        return []
    try:
        a, b = (int(x) for x in str(loc['lines']).split('-')[:2])
        vol = _se.volume(loc['file'])
    except (ValueError, KeyError):
        return []
    out = []
    for n, p in sorted(_se._pages(vol.filename).items()):
        if p.last_line < a or p.first_line > b:
            continue
        out.append((f'{vol.number}:{n}', p.crudo))
    return out


def _ke_pieces(pages: list) -> list:
    """The Cambodian pages, with what crosses a page break moved back to the
    page where it starts, so that normalizing page by page gives the words
    of normalizing the whole body. A `.pe.` mark or an editor's
    parenthesis can be cut by the page break (SN 54.3, SN 56.43, Yam II.5:
    6 of 5,997 units); the first tokens of the next page go back until the
    two pages normalize as their join does (at most 40 tokens, else the
    pages stay as they are)."""
    out = [list(x) for x in pages]
    for j in range(1, len(out)):
        prev, nxt = out[j - 1], out[j]
        toks = nxt[1].split()
        for n in range(0, min(40, len(toks)) + 1):
            a = prev[1] + (' ' + ' '.join(toks[:n]) if n else '')
            b = ' '.join(toks[n:])
            if (pn.normalize(a, 'ke') + ' ' + pn.normalize(b, 'ke')).split() == \
                    pn.normalize(a + ' ' + b, 'ke').split():
                prev[1], nxt[1] = a, b
                break
    return [(r, x) for r, x in out if x.strip()]


#: report recording PTS Jātaka witness-gate passage by `texts` (see `variantes`)
JA_GATE = 'pts: puerta con los versos de la VRI'


def _pts_ja(u, report: dict):
    """`(text, pieces, unbraced pieces)` for a Jātaka row's PTS verses, or None.

    **Apply the witness gate here against VRI verses**: base text also has
    titles, colophons and vagga indexes absent from PTS verses, excluding
    identical short jātakas (Ja 100 overlap 0.29 against the whole unit).
    Keep `WITNESS_THRESHOLD`; `variantes` does not reapply the PTS gate when
    the report includes `JA_GATE`."""
    from foureditions.alignment import pair_ja
    n = int(u['id'].split()[1])
    con, sin, _ = pair_ja.pts_pieces(n)
    if not con:
        report['pts: el jātaka no tiene versos en la PTS'] = 1
        return None
    t = ' '.join(x for _, x in con)
    s = pn.vocabulary_overlap(pn.normalize(pair_ja.vri_jataka_text(n), 'vri'), t)
    if s < WITNESS_THRESHOLD:
        report.setdefault('testigos descartados', {})[SIGLUM['pts']] = round(s, 3)
        return None
    report[JA_GATE] = round(s, 3)
    return t, con, sin


# ---------------------------------------------------------------- collation
# External sandhi is not a variant. `evaṃ cāhaṃ`, `evaṃcāhaṃ`, `evamcāhaṃ` and
# `evañcāhaṃ` represent the same sequence: word boundaries and nasal spelling
# before the next consonant differ through a language rule, not a distinct
# reading. Recording these in an apparatus misrepresents
# the editions' disagreement.
_CONSONANTS = 'kgcjṭḍtdpbmnñṅṇyrlḷvshṭṭ'
_NASALS = 'ṃṁmnñṅṇ'
_BEFORE_CONSONANT = re.compile(f'[{_NASALS}](?=[{_CONSONANTS}])')
#: WORD end, not string end: whole two-word lemmas previously normalized only
#: their final nasal, distinguishing PTS `dhātūnam evam` from VRI `dhātūnaṃ evaṃ`
#: (Jorge, 2026-10-31: "niggahīta was often written m… no difference here").
#: Before adjustment, 258 XML clauses asserted only this difference.
_FINAL = re.compile(f'[{_NASALS}](?=\\s|$)')
#: Niggahīta before a vowel becomes `m` after space removal (`evaṃ assa` = `evamassa`):
#: otherwise word-final normalization broke equivalence already achieved by joining (`evam assa`).
_BEFORE_VOWEL = re.compile('ṃ(?=[aāiīuūeo])')


#: Whitespace pattern, **compiled once**. A string argument made `re.sub` call
#: `re.compile` on every invocation, inside the aligner's inner loop:
#: profiling the two heaviest `test_collate` tests showed
#: **18.3 million compilations**, taking 9.5 s alone.
_SPACES = re.compile(r'\s+')

#: **The preparation of the collation in C** (`PLAN-cython-colacion.md`, phase 4):
#: `canonical_sandhi`, `_for_collation_of`, `abbreviate_after`, `_tokens` and `trim_window` (and,
#: in `anchors`, the anchors) go through `accelerators.prep_fast` when it is compiled, checked
#: against the Python (`*_py`) by input/output tests. `False`, or without the `.so`, the Python.
PREP_IN_C = True
#: **CollateX in C** (phase 5): `_collate` takes its alignment table from
#: `cython_aligner.table` (`collatex_fast.collate_table`), the same table as
#: `collate(col, output='json')`. `False`, or without the `.so`, CollateX itself.
ALIGN_IN_C = True
try:
    from foureditions.accelerators import prep_fast as _prep_fast
except ImportError:
    _prep_fast = None

#: **Roman numerals are removed only from the PTS, where its signals still stand**
#: (Jorge, 2026-11-23: «aplica la regla»). Removing every loose Roman-shaped word here,
#: in every edition, also removed Pāli: `ye nu ke ci kho` (Ud 6.2, PTS) reached the
#: collation as `ye nu ke kho`; `suddhi vi saṃvijjati` (Ja 524, BJT) as `suddhi
#: saṃvijjati`; the VRI's `kena | ci pariyāyena`. Measured over the five editions'
#: texts: the VRI and the BJT never number with Roman letters (3 and 97 loose
#: Roman-shaped words, all Pāli or pieces of it), the Thai and the Mahāsaṅgīti have
#: none, the Khmer 21 syllables of its OCR. So the rule moved to
#: `pali_norm._pts_numerals`, scoped to the PTS and read before case, apostrophes and
#: signs are gone. `False` restores the old removal here.
ROMAN_ONLY_PTS = True
if _prep_fast is not None and hasattr(_prep_fast, 'set_strip_roman'):
    _prep_fast.set_strip_roman(not ROMAN_ONLY_PTS)

#: Cached results. This **pure** function is called millions of times by the aligner
#: on a vocabulary of a few thousand forms; memoization replaces calculation with
#: lookup. Same profile: `canonical_sandhi` took 18.3 s exclusive, 79.8 s inclusive,
#: out of a 242 s test.
@functools.lru_cache(maxsize=100_000)
def canonical_sandhi(t: str) -> str:
    """Comparison form for readings differing only in sandhi.

    Remove spaces —junctions may be written joined or separately— and unify
    nasals before consonants or at word ends: the same niggahīta, whether
    assimilated to the following place of articulation or not.

    **`ṃy` and `ññ` are equivalent** (Jorge, 2026-10-16: "some editions read
    ṃy, others ññ, but there is no difference… notation and rules"):
    `sakaṃyeva`/`sakaññeva`, `saṃyojana`/`saññojana`. Apply AFTER nasal
    normalization, which already equates `ṃ ñ` with `ññ` (`sadisānaṃ ñeva` /
    `sadisānaññeva`); applying earlier broke it (2026-10-16, 69 reappearing
    notes). Before adjustment, 698 XML claims (493 notes) asserted only this.

    **Memoized**, for a measured reason: 18.3 million inner-loop calls in
    two tests on only a few thousand distinct forms. Bound cache memory
    because full reconstruction also compares millions of distinct phrases.
    Eviction leaves this pure function unchanged.
    """
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.canonical_sandhi(t)
    return _canonical_sandhi_py(t)


def _canonical_sandhi_py(t: str) -> str:
    ya = _BEFORE_VOWEL.sub('m', _BEFORE_CONSONANT.sub('ṃ', _SPACES.sub('', _FINAL.sub('ṃ', (t or '').lower()))))
    # `ññ` is already `ṃñ` here (existing nasal rule: `ṃ ñ` =
    # `ññ`); render as `ṃy`
    return ya.replace('ṃñ', 'ṃy')


def _without_point(t: str) -> str:
    """Word form ignoring place-of-articulation differences: `ṭ`→`t`, `ṇ`→`n`.

    Canon editions spell the same word with retroflex or dental letters
    —`paṭhavi` versus `pathavi`, `paṭipanno` versus `patipanno`—, an edition
    spelling rather than a junction or reading difference. Use **only**
    when checking word identity, never to decide whether two readings
    constitute the same sequence.
    """
    return (t or '').replace('ṭ', 't').replace('ḍ', 'd').replace('ṇ', 'n')


MINIMUM_TRANSPOSITION = 2        # one entry leaves no order to change


#: **Rows and variants in C** (`PLAN-cython-colacion.md`, phase 6): `transposed` and `_cell` go
#: through `accelerators.rows_fast` when it is compiled. `False`, or without the `.so`, the
#: Python (`*_py`).
ROWS_IN_C = True
try:
    from foureditions.accelerators import marked_fast as _marked_fast, rows_fast as _rows_fast
except ImportError:
    _marked_fast = _rows_fast = None


def transposed(vars_: list) -> dict:
    if not (ROWS_IN_C and _rows_fast is not None):
        return transposed_py(vars_)
    out = {}
    for s in {t for v in vars_ for t in v.readings}:
        runs, current = [], []
        for k, x in enumerate(vars_):
            if s not in x.readings:
                continue
            if x.readings[s]:
                current.append(k)
            else:
                if current:
                    runs.append(current)
                current = []
        if current:
            runs.append(current)
        spans, codes = [], {}

        def code(w):
            f = canonical_sandhi(w)
            c = codes.get(f)
            if c is None:
                c = codes[f] = len(codes)
            return c

        for run in runs:
            if len(run) < MINIMUM_TRANSPOSITION:
                continue
            lemmas = [tuple(code(w) for w in vars_[k].base.split()) for k in run]
            readings = [tuple(code(w) for w in vars_[k].readings[s].split()) for k in run]
            for a, b in _rows_fast.windows(lemmas, readings, MINIMUM_TRANSPOSITION, len(codes)):
                spans.append((run[a], run[b]))
        if spans:
            out[s] = spans
    return out


def transposed_py(vars_: list) -> dict:
    """Identify TRANSPOSITIONS rather than several substitutions.

    In DN 9, editions list cardinal directions differently; the apparatus
    printed `pacchimāya ] uttarāya`, `uttarāya ] dakkhiṇāya`,
    `dakkhiṇāya ] pacchimāya`: three nonexistent lexical disagreements.
    The actual difference is one of order. Claiming that an edition reads
    *uttarāya* where another has *pacchimāya* is false.

    **Read CollateX's own output, not a second aligner.** Consecutive entries
    constitute a transposition when witness readings contain THE SAME WORDS
    as lemmas in another order: multiset equality, arithmetic on entries,
    not a second opinion about alignment. This avoids choosing whichever
    aligner gives a convenient result, forbidden by project rules.

    Compare through `canonical_sandhi`, the module's standard, so junctions
    or assimilated nasals do not prevent recognition.

    CollateX's built-in transposition detection **is unusable**: it raises
    `AttributeError` because `additions` is never populated; populating it
    changes nothing. `TranspositionDetection.detect()` merely constructs
    two sets and calls `print()`. With that patch, DN 9 and Iti 1 tables
    remain identical. See `vendor/LEEME.md`.

    **Intervening OTHER-witness entries do not break runs** (Jorge,
    2026-08-14). Previously consecutive `vars_` indices defined runs, so
    unrelated variants between permuted items disabled the rule. Fabricated
    ground truth identified this as the cause of rare triggering: MN 1's
    three Sᵉ entries formed the exact cycle (`assutavā` → `akovido` →
    `sappurisadhammassa` → `assutavā`), interrupted by a Cᵉ respelling.
    With variant locations on 10 % of words, this is frequent, explaining
    "1 span in 8,526 locations" better than rare transposition.

    Skipping has a justification, not a tolerance: absent witness readings
    mean **agreement with the base**, so nothing between permuted items
    differs for that witness. No distance limit is needed; intervening
    text agrees. SILENCE (empty reading) does break runs, since the material
    is no longer the same set and cannot be permuted.

    Return {siglum: [(start, end), …]} indexed into `vars_`.
    """
    out = {}
    for s in {t for v in vars_ for t in v.readings}:
        # This witness's entries, skipping those not naming it —agreement with the
        # base— and breaking on SILENCE, when the material no longer forms
        # the same set.
        runs, current = [], []
        for k, x in enumerate(vars_):
            if s not in x.readings:
                continue
            if x.readings[s]:
                current.append(k)
            else:
                if current:
                    runs.append(current)
                current = []
        if current:
            runs.append(current)

        spans = []
        for run in runs:
            # **Test every window, not only run prefixes.** Formerly short runs made
            # this immaterial; now unrelated entries do not split runs, a run may
            # span half a unit with the permuted triple in its middle.
            # Prefix-only checks missed it, confirmed in MN 1,
            # where the three Sᵉ entries form the exact cycle
            # without triggering recognition.
            a = 0
            while a < len(run):
                for b in range(len(run), a + MINIMUM_TRANSPOSITION - 1, -1):
                    cuales = run[a:b]
                    lemmas = [canonical_sandhi(w) for k in cuales
                             for w in vars_[k].base.split()]
                    lect = [canonical_sandhi(w) for k in cuales
                            for w in vars_[k].readings[s].split()]
                    if len(lemmas) >= MINIMUM_TRANSPOSITION and lemmas != lect \
                            and sorted(lemmas) == sorted(lect):
                        spans.append((cuales[0], cuales[-1]))
                        a = b
                        break
                else:
                    a += 1
        if spans:
            out[s] = spans
    return out


def sandhi_only(base: str, reading: str) -> bool:
    """Are base and reading the same sequence with different external sandhi?"""
    return bool(base) and bool(reading) and \
        canonical_sandhi(base) == canonical_sandhi(reading)


#: Aspirates use two characters but are ONE Pāli letter: `bhattagge` starts
#: with `bh` (Jorge, 2026-10-15: `Eᵉ bh bh` for `bhattagge bhuttāvī` escaped
#: filtering in 17 MN I clauses because only single-character initials
#: were recognized). No Pāli word consists solely of an aspirate.
ASPIRATES = ('kh', 'gh', 'ch', 'jh', 'ṭh', 'ḍh', 'th', 'dh', 'ph', 'bh')


def a_letter(w: str) -> bool:
    """Is `w` a single Pāli letter: one character or an aspirate?"""
    return (len(w) == 1 and w.isalpha()) or w in ASPIRATES


def is_abbreviation(reading: str) -> bool:
    """Does the reading contain isolated letters indicating editorial abbreviation?

    Pāli has no single-letter words —even `ca`, `ti`, `pi` have two—,
    so an isolated letter must be an initial abbreviating an earlier
    formula. Across five suttas, 59 isolated letters occurred, **all**
    in PTS and none in the other three editions.

    `Eᵉ c u ti` conveys no collation difference: unwritten "cittassa
    upakkileso ti". One isolated letter suffices to exclude the entire
    reading, since abbreviation occurs in groups.
    """
    return any(a_letter(w) for w in (reading or '').split())


def only_abbreviation(base: str, reading: str) -> bool:
    """Is the reading an initial-letter abbreviation of the base?

    PTS avoids repeating earlier formulas by printing initials:
    `c u` for VRI `cittassa upakkileso`, `c p` for `cittaṃ pariyādāya`.
    A printing convention related to peyyāla, not a distinct reading;
    recording it filled the apparatus with meaningless "Eᵉ c u" entries.

    Require each reading word to equal either the corresponding base
    word's initial or the word itself: `c u` abbreviates `cittassa
    upakkileso`, but `ca` abbreviates nothing.
    """
    b, l = (base or '').split(), (reading or '').split()
    if not b or len(b) != len(l) or b == l:
        return False
    initials = 0
    for x, y in zip(b, l):
        if y == x:
            continue
        if a_letter(y) and x.startswith(y):
            initials += 1
            continue
        return False
    return initials > 0


def _measure(base: str, reading: str):
    """(distance, label) between readings, using abugida.

    Word by word only: the metric compares FORMS, not phrases. Collation
    cells may hold entire sequences —76 of 150 in AN 3.65—, producing
    meaningless distances around 60 or 90, subsequently published as
    distances by `--json`. For multiword cells, abstain, the only honest
    result available.
    """
    if _distance is None or not base or not reading:
        return (None, '')
    if len(base.split()) > 1 or len(reading.split()) > 1:
        return (None, '')               # a sequence, not one form
    # **This exception handles measured behavior, not speculation** (2026-10-07):
    # compiled `abugida` uses its C core, 24.8× faster with identical values,
    # but STRICTER: it rejects non-Pāli graphemes such as an attached `2`.
    # It is not an exact drop-in replacement; degrade to "not comparable"
    # rather than fail. Across eight units, the core rejected none of
    # the 1,308 individual forms
    # actually measured here.
    try:
        return (_distance(base, reading), _label(base, reading) or '')
    except Exception:
        return (None, '')          # outside the IAST alphabet: not comparable


def _undo_assimilation(words: list, forms: set, report: dict) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.undo_assimilation(sys.modules[__name__], list(words), forms, report)
    return _undo_assimilation_py(words, forms, report)


def _undo_assimilation_py(words: list, forms: set, report: dict) -> list:
    """Word-final `-mme` represents TWO elements: `-ṃ` and `me` (Jorge, 2026-10-01).

    Joining a niggahīta-final word to the next assimilates and doubles
    the nasal: `paṭhaviṃ` + `meti` becomes `paṭhavimmeti`, not
    `paṭhaviṃmeti`. Editions divide it differently:

        base (VRI)   pathaviṃ meti
        PTS          paṭhavimme ti
        Thai         paṭhavimmeti

    Neither witness form matched both base words, causing comparison of
    one word with three: `for maññi Eᵉ reads maññī paṭhavimme ti`.

    **One rule, guarded by base evidence** to prevent invention:

      1. `Xṃ` is a base word — restore its nasal;
      2. `me` is a base word — the particle exists;
      3. `me` + tail is a base word — reconstruct the base's junction.

    `sammāpaṭipanno` fails condition 3 (`panno` absent from base), so stays
    unsplit; `paṭhavimme ti` and `paṭhavimmeti` satisfy all three. Compare
    condition 1 **ignoring place of articulation** —`_without_point`— since
    editions use `ṭ` or `t` in the same word, not a junction difference.

    Witness word counts remain unchanged: split one word and join another.
    Only boundary placement changes, as alignment requires.
    """
    if not words:
        return words
    canonical = {canonical_sandhi(x) for x in forms}
    neutral = {_without_point(x) for x in forms}
    out, i, n = [], 0, 0
    while i < len(words):
        w = words[i]
        sig = words[i + 1] if i + 1 < len(words) else ''
        # Try both junction forms: particle in the next word (`paṭhavimme` + `ti`)
        # or attached at the end (`paṭhavimmeti`). The tail must be a base word;
        # try longest to shortest,
        # avoiding a split of `iti` into `ti`.
        attempts = []
        if sig:
            attempts.append((w, sig, 0))
        for tail in ('iti', 'ti'):
            if len(w) > len(tail) + 3 and w.endswith(tail):
                attempts.append((w[:-len(tail)], tail, len(tail)))
        for body_, tail, sobra in attempts:
            if not body_.endswith('mme') or body_ in forms:
                continue
            head = body_[:-3]
            # Two discriminating conditions; the first distinguishes a junction
            # from an accidental `-mme` ending: the PRECEDING portion must be a
            # base word, as must `me` + tail.
            # `paṭhavi` and `meti` exist → reconstruct `paṭhavimme ti`.
            # `sammāpaṭipan` does not → retain `sammāpaṭipanno`.
            #
            # **Do not require standalone `me`**, the incorrect first attempt:
            # the `pathaviṃ meti` base never writes isolated `me`, preventing
            # the rule from solving its intended case. Presence of the
            # particle is established by `me` + tail
            # forming a base word, the second condition.
            if _without_point(canonical_sandhi(head + 'ṃ')) in neutral \
                    and canonical_sandhi('me' + tail) in canonical:
                out.append(Word(head + 'ṃ', origin_of(w)))
                out.append(_wjoin((w,) if sobra else (w, sig), 'me' + tail))
                n += 1
                i += 2 if not sobra else 1
                break
        else:
            out.append(w)
            i += 1
    if n:
        report['asimilaciones deshechas'] = \
            report.get('asimilaciones deshechas', 0) + n
    return out


# Romanized Pāli vowels and three niggahīta spellings: the same alphabet
# measured by `censo_divisiones.py` (PLAN-divisiones.md), keeping joins
# here and census categories there comparable.
_JUNCTURE_VOWELS = 'aāiīuūeo'
_NIGGAHITA_JUNCTURE = 'ṃṁm'


def _juncture_results() -> dict:
    """`{(final vowel, initial vowel): vowels their junction may leave}`: either of the two
    (the other elided), either of them lengthened, and `a`/`ā` + `i`/`ī` → `e`, `a`/`ā` +
    `u`/`ū` → `o` (Geiger §§ 69–71)."""
    long = {'a': 'ā', 'i': 'ī', 'u': 'ū'}
    guna = {'i': 'e', 'ī': 'e', 'u': 'o', 'ū': 'o'}
    return {(x, y): frozenset(z for z in (x, y, long.get(x), long.get(y),
                                          guna.get(y) if x in 'aā' else None) if z)
            for x in _JUNCTURE_VOWELS for y in _JUNCTURE_VOWELS}


#: **A vowel junction joins only into a vowel it can leave** (2026-12-21). `_join_divisions`
#: took a sole base candidate without looking at its vowel: `bhagavā iti` became `bhagavati`,
#: `samaṇo iti` became `samaṇāti`, another word, and the variant vanished before the collation.
#: Read by `prep_fast` too. Over 354 units: of 298 such joins, only `samaṇo iti` falls.
JUNCTURE_RESULTS = _juncture_results()


_LOOSE = {'base': None, 'r': {}}   # see `_join_divisions`
#: Attach `Variant.concord` (PLAN-concordancia-con-la-base.md, phase 1).
CONCORD = True
ROW_TAP = None    # a list here receives (position, cells, witnesses with a mark after the row)


#: **Join PTS apostrophe-marked elision for collation** (Jorge, 2026-10-31,
#: option 2, `INFORME-apostrofo.md`). With `pali_norm.SIGNS`, PTS elisions arrive
#: divided (`tatr’ amhi`, `kimpan’ imass’ āyasmato`): apostrophes mark lost vowels,
#: and comparison form preserves printed words. If concatenated letters form a word
#: in the base **or another edition of the unit** (`tatramhi` in Cᵉ/Sᵉ, VRI `tatrāmhi`),
#: collate both pieces as one **with PTS letters**. Two printed pieces of evidence:
#: one edition's apostrophe, another's joined word. Without that joined word, do not join.
#: Witness text and word counts remain unchanged; pass junctions separately through
#: `_ELISIONS`, indexed by the normalized text containing them.
PRINTED_ELISION = True
_ELISIONS: dict = {}
_PRINTED_WORD = re.compile(r"’?[^\W\d_](?:[^\W\d_]|’|-(?=[^\W\d_]))*’?")


def _printed_elisions(raw: str, libro=None) -> frozenset:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.printed_elisions(sys.modules[__name__], raw, libro)
    return _printed_elisions_py(raw, libro)


def _printed_elisions_py(raw: str, libro=None) -> frozenset:
    """Pairs `(before, after)` of collation words separated by a printed PTS
    elision apostrophe: at the first word's end (`tatr’ amhi`) or second
    word's start (`kho ’haṃ`). Elision inside one printed word (`c’-eva`)
    already arrives joined and requires no treatment."""
    impreso = pn.normalize(raw, 'pts', libro=libro, signs=True)
    pals = _PRINTED_WORD.findall(impreso)
    pairs = set()
    for a, b in zip(pals, pals[1:]):
        if a.endswith('’') or b.startswith('’'):
            x = _for_collation(pn.for_comparison(a)).split()
            y = _for_collation(pn.for_comparison(b)).split()
            if x and y:
                pairs.add((x[-1], y[0]))
    return frozenset(pairs)


#: **A word PTS prints cut short, with its point, is an abbreviation, not a
#: reading** (2026-11-13, docs/planes/PLAN-defectos-fase4.md phase 1). PTS
#: abbreviates repeated words by truncation: `āp.` for `āpatti`, `dukkhas. ca`
#: for `dukkhasaccañca` (Yamaka, Parivāra). Normalization drops the point and
#: `āp` reached collation as a reading (4,833 published; `is_abbreviation`
#: only knows single letters). The evidence is printed: the word is followed
#: by a point and ends in a consonant no Pāli word ends in (neither a vowel
#: nor `ṃ`, nor the nasals PTS writes for the niggahīta), and in the window
#: the form stands with its point more often than without (the point is
#: dropped before a mark or a note call: `dukkhas…pe…`, `dukkhas,1`; 2 of 64
#: on Yam I 170–180). Carried apart, as the
#: printed elision, indexed by the normalized text. A truncation ending in a
#: vowel is not seen by this rule. Nothing is expanded: PTS does not print
#: the whole word. **The PTS's abbreviation sign `°` is the same evidence**
#: (Jorge, 2026-11-24: «resuelve el punto 3»; Feer's Saṃyutta, 998 words with
#: `°` after them): `apā° dug° vi°` is `apāyaṃ duggatiṃ vinipātaṃ` (SN 55.26,
#: published as «Eᵉ apā dug vi nirayam uppajjati» once `vi` stopped being
#: taken for a numeral). There the sign itself says the word is cut, so its
#: last letter is not asked; the count in the window still is, which keeps out
#: whole words the PTS prints with the sign (`samayena°`, `sambuddhassa°`).
PRINTED_TRUNCATION = True
_TRUNCATIONS: dict = {}
_NASAL_CUTS: dict = {}          # the words cut at an `m` or an `n`, by the same text (`_printed_nasal_cuts`)
#: **What PTS sends the reader to read elsewhere** (2026-12-06). PTS sometimes abbreviates
#: a passage with an instruction printed in its text, in parentheses: «(repeat from Vol. I
#: p. 163 l. 28 to p. 167 l. 35; for bhikkhave substitute rājakumāra)» (MN 85), «(repeat from
#: p. 85, l. 30 to p. 87, l. 26, with Mahānāma substituted for bhikkhave)» (MN I 92). 27
#: occurrences of «repeat» in the whole database (MN, Vin, AN, Vv, Dhs, Vibh, Yam). The clean
#: text drops them as editorial. The pages it names, with the vocative substituted, are
#: kept here by the normalized Eᵉ text, as `_TRUNCATIONS` is: **borrowed text, only for the
#: witness gate** (`PTS_GATE_EXPANDED`), never collated nor attributed to the page. Whole
#: pages are taken: the line numbers are badly transcribed («1.85», «p.2406»).
PTS_EXPLICIT_REPEAT = True
_BORROWED: dict = {}
#: **Short units: Eᵉ admitted by letter fragments** (2026-12-07). A unit under
#: `PTS_SHORT_WORDS` base words has few words to share, and the PTS abbreviates them:
#: S v 304 «Imesañ ca panāham āvuso catunnaṃ satiº bhāº bahu-|sabbatthagāminipaṭipadaṃ…»
#: for SN 52.17's «imesañca panāhaṃ, āvuso, catunnaṃ satipaṭṭhānānaṃ bhāvitattā bahulīkatattā
#: sabbatthagāminippaṭipadaṃ…»: 0.17 of its words, 0.41 of its 6-letter fragments. A fixed
#: fragment threshold is not enough: over 565 short units of the four nikāyas, the pages 8
#: further on (a wrong window) hold ≥ 0.35 of the fragments in 48 (formulaic suttas, SN 24).
#: So Eᵉ is admitted when its window holds ≥ PTS_SHORT_SHARE of the fragments AND
#: PTS_SHORT_RATIO times what those control pages hold. Of the 44 short units under the word
#: threshold, 23 are admitted: SN 55 12, SN 52 7 (0.36–0.49 against 0.06–0.08), AN 7 2, SN 47 1,
#: AN 9 1; formulaic series whose control also holds them stay out (SN 45.78-89, SN 46.59–74…).
PTS_SHORT_GRAMS = True
PTS_SHORT_WORDS = 40
PTS_SHORT_SHARE = 0.35
PTS_SHORT_RATIO = 3
PTS_SHORT_CONTROL = 8
_SHORT_ADMITTED: set = set()
#: **Jātakas the PTS does not repeat** (2026-12-07): Fausbøll writes «… āvibhavissati» and
#: refers to the jātaka telling it whole (`pair_ja.REFERS`: Mahāummagga, Kuṇāla, Vidhura,
#: Sudhābhojana). Eᵉ has no text in the unit, so it is not collated; every entry names it
#: `referred` (Ee:abbreviated-passage, as MN 92/98), not Ee:unavailable. Base text → the
#: jātaka referred to. Before: 13 units, 291 notes Ee:unavailable.
PTS_JA_REFERRAL = True
_JA_REFERRED: dict = {}
#: **Apadānas the VRI repeats and the PTS does not** (2026-12-07, as the Jātakas the PTS does
#: not repeat): Tha-ap 334-336 repeat Tha-ap 108, 161 and 424 (bases 94, 94, 88 % alike), which
#: the PTS prints at Ap i 142, i 180 and ii 379. At Ap i 267 it goes from «331. Gandhathūpiya»
#: to «332. Phussitakammiya» with no text, title or reference; the vagga's uddāna (Ap i 276)
#: names them: «Gandhodaka-Pūjanī ca Punnāga-Ekadussikā». Eᵉ is not collated; every note says
#: Ee:abbreviated-passage. Before: 3 units, 24 notes Ee:unavailable.
PTS_AP_NOT_REPEATED = {'Tha-ap 334': 'Tha-ap 108', 'Tha-ap 335': 'Tha-ap 161',
                       'Tha-ap 336': 'Tha-ap 424'}
_AP_NOT_REPEATED_EVIDENCE = ('Ap', 276, r'Pūjanī\s+ca\s+Punnāga-\s*Ekadussikā')
#: Units whose PTS prints only an opening sentence and «. . .», with no reference to where the
#: rest is (Cv VIII.13-14, Vin II 231): past the printed words Eᵉ abbreviates (`'abbr.'`),
#: rather than its text not reaching the lemma (`BEYOND`). Jorge, 2026-12-07: option 1, «1».
EE_ABBREVIATES_REST = frozenset({'Vin VII.52', 'Vin VII.53'})
_EE_ABBREVIATED_REST: set = set()
#: Units whose PTS compresses the whole peyyāla into lists, so no Eᵉ reading of the unit can be
#: aligned: every note says Eᵉ abbreviates (`'abbr.'`), and Eᵉ readings are withdrawn.
#: AN 2.231-246 (A I 100, Rāgapeyyāla): the PTS prints the first formula, then «pariññāya
#: . . . pe . . . parikkhayāya pahānāya … paṭinissaggāya» and «Dosassa mohassa … pamādassa» as
#: running lists; the VRI repeats the formula for each term. Admitted, the alignment gave about
#: eight false Eᵉ omissions and misplaced readings (`abhiññāya` against `parikkhayā`).
#: Jorge, 2026-12-07: option 2, «2».
EE_ABBREVIATES_WHOLE = frozenset({'AN 2.231-246'})
_EE_ABBREVIATED_WHOLE: set = set()
#: Units whose PTS text is the unit but fails the vocabulary gate for word division alone
#: (Jorge, 2026-12-07: edge cases as exceptions). AN 2.65-77 (A I 82, sukhavagga §1-13):
#: the VRI joins «gihisukhañca», «-sukhanti», «dvemāni», the PTS divides «gihīsukhañ ca»,
#: «-sukhan ti», «dve māni»; nearly every word of the unit carries them: 0.294 against 0.30;
#: with that division undone, 0.882.
PTS_GATE_EXCEPTIONS = frozenset({'AN 2.65-77'})
_GATE_ADMITTED: set = set()


def _abbreviated_rest(base_txt: str, quiet: dict, agree: dict) -> None:
    """For a unit in `EE_ABBREVIATES_REST`, mark Eᵉ as abbreviating on every base word after
    the last one its printed text covers."""
    ee = SIGLUM['pts']
    seen = [p for p in set(quiet) | set(agree)
            if (quiet.get(p) or {}).get(ee) not in (None, BEYOND) or ee in (agree.get(p) or {})]
    if not seen:
        return
    for p in range(max(seen) + 1, len(base_txt.split()) + 1):
        if ee not in (agree.get(p) or {}) and (quiet.get(p) or {}).get(ee) in (None, BEYOND):
            quiet.setdefault(p, {})[ee] = 'abbr.'
#: Eᵉ texts whose whole unit is referred elsewhere (`PTS_SN_REFERRAL`): the span is the whole base
_WHOLE_REFERRAL: set = set()
#: The end is a page («to p. 167 l. 35») or, within the same page, only a line
#: («p. 182 l. 19 to l. 33», MN II 226–227): then the passage is that one page.
_REPEAT = re.compile(
    r'repeat(?:ed)?\s+from\s+(?:vol\.?\s*([ivx]+)\s*,?\s*)?p\.?\s*(\d+)[^;)]*?\bto\s*'
    r'(?:(?:\S+\s+)?p\.?\s*(\d+)|[l1]\.\s*\d+)([^)]*)', re.I | re.S)
_SUBSTITUTE = (re.compile(r'for\s+(\w+)\s+substitute\s+(\w+)', re.I),
               re.compile(r'with\s+(\w+)\s+substituted\s+for\s+(\w+)', re.I),
               # «substituting Bhāradvāja for Aggi- vessana» (MN II 212): a word broken at a line end
               re.compile(r'substituting\s+(\w+)\s+for\s+(\w+(?:-\s+\w+)?)', re.I))
#: **The other form of the MN, «&c. as …»** (2026-12-07): the passage named by page, as
#: «repeat from» does. «(&c as 1. 343 line 2 down to 349 line 3)» (MN II 162, «1.» the
#: volume), «(&c. as p. 55)», «(&c. as from line 28 of Vol. I page 163 to page 167 line 8,
#: substituting Bhāradvāja for bhikkhave)» (MN II 212), «(&c. as above page 47, last line, to
#: page 53 line 15)» (MN III 55), «(&c. as Vol. II. p. 193, line 1 to line 23)» (MN III 259).
#: «&c. as above» with no page (13 in the MN) names no passage, and is left.
_ETC_AS = re.compile(r'&c[.,]?\s+as\s+([^)]*)\)', re.I | re.S)       # «&c, as» too (MN II 164)
_ETC_SPAN = re.compile(r'\bpp\.\s*\{?(\d+)\s*(?:-|–|--)+\s*(\d+)', re.I)   # «pp. 54 -- 5»: 54 to 55
_ETC_VOLUME = re.compile(r'\bvol\.?\s*([ivx]+)\b', re.I)
_ETC_PAGE = re.compile(r'(?:\bpages?\b|\bpp?\.)\s*\{?(\d+)', re.I)
_ETC_BARE = re.compile(r'^\s*(\d)\.\s+(\d+)\b.*?\bto\s+(\d+)\b', re.S)    # «1. 343 … down to 349»
_ROMAN = {'1': 'i', '2': 'ii', '3': 'iii', '4': 'iv', '5': 'v', '6': 'vi'}


def _instructions(raw: str):
    """(volume or None, first page, last page, rest of the instruction) of every passage the
    text sends the reader to by page: «repeat from …» and the MN's «&c. as …»."""
    for m in _REPEAT.finditer(raw):
        yield m.group(1), int(m.group(2)), int(m.group(3)) if m.group(3) else int(m.group(2)), \
            m.group(4), m.start()
    for m in _ETC_AS.finditer(raw):
        body = m.group(1)
        bare = _ETC_BARE.match(body)
        if bare:
            yield _ROMAN.get(bare.group(1)), int(bare.group(2)), int(bare.group(3)), body, m.start()
            continue
        span = _ETC_SPAN.search(body)
        if span:
            a, end = span.group(1), span.group(2)
            pages = [int(a), int(a[:len(a) - len(end)] + end)]
        else:
            pages = [int(x) for x in _ETC_PAGE.findall(body)]
        if not pages:
            continue                    # «&c. as above»: no passage named
        v = _ETC_VOLUME.search(body)
        yield (v.group(1) if v else None), pages[0], pages[1] if len(pages) > 1 else pages[0], body, \
            m.start()
#: Longest stretch taken (pages): a number still impossible after removing a glued footnote
#: call is not followed.
REPEAT_MAX_PAGES = 15


#: Several at once, paired in order: «for adhammacariyā-visamacariyā hoti, for
#: dhammacariyā-samacariyā hoti, and for Sāleyyakā substitute adhammacārī visamacārī hoti,
#: dhammacārī samacārī hoti, and Verañjakā, respectively» (MN I 291).
_SUBSTITUTE_MANY = re.compile(r'\b(for\s.+?)\s+substitute\s+(.+?)\s*,?\s*respectively', re.I | re.S)


def _substitutions(tail: str) -> list:
    """(word in the passage, word to put) pairs a repeat instruction asks for, in order."""
    m = _SUBSTITUTE_MANY.search(tail)
    if m:
        olds = [x.strip(' ,') for x in re.split(r'\bfor\s+', m.group(1)) if x.strip(' ,')]
        olds = [re.sub(r',?\s*\band$', '', x).strip(' ,') for x in olds]
        news = [x.strip() for x in re.split(r',\s*(?:and\s+)?|\s+and\s+', m.group(2)) if x.strip()]
        if len(olds) == len(news) > 1:
            return list(zip(olds, news))
        return []                       # unpaired: substitute nothing rather than guess
    for i, rx in enumerate(_SUBSTITUTE):
        x = rx.search(tail)
        if x:
            old, new = (x.group(1), x.group(2)) if i == 0 else (x.group(2), x.group(1))
            return [(re.sub(r'-\s+', '', old), new)]
    return []


def _loose(old: str) -> str:
    """Pattern for a word or phrase of the instruction as the page prints it: a letter may
    stand for a doubled one («for Aggivesana substitute», MN II 93; the text reads
    «Aggivessana»), a word may be broken at a line end with a hyphen («adhammacariyā-vi-
    samacariyā», MN I 286), and a space or hyphen between words may be either."""
    out = []
    for c in old:
        if c.isalpha():
            out.append(re.escape(c) + r'+(?:-\s+)?')
        elif c in ' -\n\t':
            out.append(r'[\s-]+')
        else:
            out.append(re.escape(c))
    return re.sub(r'(?:\[\\s-\]\+)+', r'[\\s-]+', ''.join(out))


#: **An instruction belongs to the unit whose text precedes it** (2026-12-07). The window ends
#: on the page where the next unit begins, and that page may carry the next unit's
#: instruction: MN 94's window reaches MN II 164, where MN 95 sends the reader to pp. 54–55
#: after «Opasādaṃ ajjhāvasati … Samaṇo khalu . . . bho Gotamo». The words before an
#: instruction (`CONTEXT_WORDS`) must be the unit's: at least `CONTEXT_SHARE` of their runs
#: of `CONTEXT_GRAM` letters, spaces left out, in the base. Letters and not words: PTS and VRI
#: divide words differently («daharo va samāno susu kāḷakeso», «daharova samāno
#: susukāḷakeso»). Measured on the 16 instructions of 8 MN units: the next unit's, 0.10;
#: the unit's own, 0.59 to 1.00.
CONTEXT_WORDS = 15
CONTEXT_GRAM = 6
CONTEXT_SHARE = 0.4
_NOT_PALI_LETTER = re.compile(r'[^a-zāīūṃṅñṭḍṇḷ]')


def _grams(text: str) -> set:
    x = _NOT_PALI_LETTER.sub('', pn.normalize(text, 'pts').lower())
    return {x[i:i + CONTEXT_GRAM] for i in range(len(x) - CONTEXT_GRAM + 1)}


def _ours(raw: str, start: int, base: str) -> bool:
    words = re.sub(r'-\s*\n\s*', '', raw[max(0, start - 600):start]).split()
    context = _grams(' '.join(words[-CONTEXT_WORDS:]))
    if not context:
        return True                     # nothing before it on the window's pages
    return len(context & _grams(base)) / len(context) >= CONTEXT_SHARE


#: **Suttas the PTS does not print, referring to the Sutta Nipāta** (2026-12-07). M ii 146:
#: «The text of this Sutta is not printed here, as it is identical with that of the same name
#: in the Sutta Nipāta…» (MN 92, Sela); M ii 196: «The text of this Sutta is identical with
#: that of Sutta No. 35 of the Sutta Nipāta» (MN 98, Vāseṭṭha). Like «repeat from», the
#: referred text enters the gate and marks the notes Eᵉ lacks (`Ee:abbreviated-passage`); it is
#: never collated as Eᵉ's. The note must be on the window's page: the table names the target.
#: Before: 173 notes Ee:unavailable (MN 92 89, MN 98 84).
PTS_SN_REFERRAL = {'MN 92': 'Snp 3.7', 'MN 98': 'Snp 3.9'}
_SN_REFERRAL = re.compile(r'text\s+of\s+this\s+Sutta\s+is\s+(?:not\s+printed\s+here,?\s+as\s+it\s+is\s+)?'
                          r'identical\s+with\s+that\s+of\b.{0,60}?\bSutta\s+Nip', re.I | re.S)

#: **Petavatthu stories the PTS refers to the Vimānavatthu** (2026-12-07, as `PTS_SN_REFERRAL`):
#: Pv 17 «Maṭṭakuṇḍalīpetavatthu see Vimānavatthu no…pe… 186-206», Pv 37 «Serissakapetavatthu
#: see Vimānavatthu no…pe… 603-656», Pv 39 «Revatīpetavatthu see Vimānavatthu no. 52. 712-736».
#: The source lost the number of the first two; the target is the vimāna of the same story
#: (bases 96-98 % alike). Vocabulary of the base in the target's PTS text: 0.75, 0.79, 0.79.
#: Before: 3 units, 106 notes Ee:unavailable.
PTS_VV_REFERRAL = {'Pv 17': 'Vv 83', 'Pv 37': 'Vv 84', 'Pv 39': 'Vv 52'}
_VV_REFERRAL = re.compile(r'\bsee\s+vim[aā]navatthu\s+no\b', re.I)

#: **The same three stories in Sᵉ and Kᵉ** (2026-12-09, as `PTS_JA_REFERRAL`; Jorge: «aborda
#: las primeras 2»). Both print the first verse, «.pe.», and the address: Pv 17
#: «(vimānavatthusmiṁ sattamassa sunikkhittavaggassa navamavatthusmiṁ daṭṭhabbaṁ)», the ninth
#: vatthu of the Sunikkhitta vagga, which is Vv 83; Pv 37 the tenth, Vv 84; Pv 39 the second
#: of the Mahāratha vagga, Vv 52. The address is printed where the PTS lost the number, and
#: the table locates each vimāna in both editions. As Eᵉ in these units reads nothing and is
#: in no concord, the edition is not collated here and every note names it `referred`. The
#: address, the vimāna's text and the gate's own measure are the evidence: vocabulary of the
#: base in Sᵉ as printed 0.015, 0.007, 0.019, with the vimāna's text 0.881, 0.823, 0.853; in
#: Kᵉ 0.015, 0.009, 0.019 and 0.881, 0.821, 0.848. Admitted into the alignment instead, as
#: Eᵉ is by its expanded text, the fragment read «pa» and the story's title as readings and
#: split a note of Pv 17 in two. Before: 106 notes Se:unavailable and 106 Ke:unavailable.
LINE_VV_REFERRAL = ('se', 'ke')
_VV_ADDRESS = re.compile(r'\(\s*vim[aā]navatthusmi[\u1e01\u1e41\u1e43m]\b.{0,120}?'
                         r'da[\u1e6c\u1e6d\u1e6f\u1e70][\u1e6c\u1e6d\u1e6f\u1e70]habba', re.S)


#: **Suttas the PTS prints only by title or number** (2026-12-07): the referral is not written,
#: the reader is meant to repeat the text printed before. Each entry: the PTS book and pages of
#: that text, what to substitute in it, and the evidence that must be on the window's page.
#: SN 22.123 (S iii 169): «(11) Sutavā / 1 Bārāṇasi-nidānaṃ», no more: SN 22.122 Sīlavanta
#: (S iii 167–169) with «sutavā» for «sīlavā». SN 45.122-126 and 45.128-132 (S v 41):
#: «--126. (7--12) Samudda1--6.», «--132. (1--6) Pācīna1--6.»: the rivers of the Gaṅgā
#: peyyāla printed at S v 38–40. Before: 31 notes Ee:unavailable (17, 7, 7).
PTS_IMPLICIT_REFERRAL = {
    'SN 22.123': ('SN III', 167, 169, (('sīlav', 'sutav'),), r'\(11\)\s*Sutav[āa]\s+1\s+Bārāṇasi'),
    'SN 45.122-126': ('SN V', 38, 40, (), r'--126\.\s*\(7--12\)\s*Samudda'),
    'SN 45.128-132': ('SN V', 38, 40, (), r'--132\.\s*\(1--6\)\s*Pācīna'),
    # Thag 3.15 Hārita (Th 32): «Yo pubbe karaṇīyāni . . . ║ -263 ║ Hārito thero»; the three
    # verses are printed in full as Paccaya's (Th 29). Before: 2 notes Ee:unavailable.
    'Thag 3.15': ('Th & Th', 29, 29, (), r'Yo\s+pubbe\s+karaṇīyāni\s*\.\s*\.\s*\.'),
}

#: **Vimānas the PTS expands by instruction** (2026-12-07, as the Vinaya referrals): Vv p. 86,
#: after Vv 54, «Anantaraṃ pañcavimānaṃ yathā Kakkaṭarasadāyakavimānaṃ tathā vitthāretabbaṃ»:
#: of Vv 55-59 it prints only their own verses, «…pe…» for the stock stanzas. Vv 56, 57, 59
#: pass the gate on their own verses; Vv 55 and 58 do not (0.193, 0.143). Vv 54's PTS text
#: enters the gate and marks the notes Eᵉ lacks inside it; what is printed is collated as
#: always. Each entry: PTS book, pages of the model, page and text of the instruction.
#: Before: 2 units, 7 notes Ee:unavailable.
_VV_54 = ('Vv', 84, 86, 86, r'Anantaraṃ\s+pañcavimānaṃ\s+yathā\s+Kakkaṭarasadāyakavimānaṃ'
                            r'\s+tathā\s+vitthāretabbaṃ')
PTS_VV_EXPANSION = {'Vv 55': _VV_54, 'Vv 58': _VV_54}


def _vv_expansion(uid: str) -> tuple:
    """(raw PTS text of the model vimāna, its book number) for a unit in `PTS_VV_EXPANSION`
    whose instruction is printed where the table says, or ('', None)."""
    if uid not in PTS_VV_EXPANSION:
        return '', None
    abbr, a, b, ev_page, ev = PTS_VV_EXPANSION[uid]
    bk = _pts.book(abbr)
    page = _pts.page(bk.book_no, ev_page)
    if not page or not re.search(ev, page.text or ''):
        return '', None
    return ' '.join(p.text for n in range(a, b + 1) if (p := _pts.page(bk.book_no, n)) and p.text), \
        bk.book_no


def _referral(units: list, uid: str, book_no: int, pages: list, medida: int) -> tuple:
    """(raw PTS text, its PTS book) of what this unit's whole text is referred to, or ('', None):
    the Sutta Nipāta sutta (`PTS_SN_REFERRAL`) or the text printed before (`PTS_IMPLICIT_REFERRAL`).
    The evidence must be on the window's pages."""
    if uid not in PTS_SN_REFERRAL and uid not in PTS_IMPLICIT_REFERRAL \
            and uid not in PTS_VV_REFERRAL:
        return '', None
    raw = re.sub(r'-\s+', '', ' '.join(p.text for p in (_pts.page(book_no, n, raw=True) for n in pages)
                                         if p and p.text))
    if uid in PTS_IMPLICIT_REFERRAL:
        abbr, a, b, subs, evidence = PTS_IMPLICIT_REFERRAL[uid]
        there = _pts.book(abbr)
        if not there or not re.search(evidence, raw):
            return '', None
        t = ' '.join(p.text for n in range(a, b + 1) if (p := _pts.page(there.book_no, n)) and p.text)
        for old, new in subs:
            t = re.sub(old, new, t, flags=re.I)
        return t, there.book_no
    table, evidence = (PTS_VV_REFERRAL, _VV_REFERRAL) if uid in PTS_VV_REFERRAL \
        else (PTS_SN_REFERRAL, _SN_REFERRAL)
    if not evidence.search(raw):
        return '', None
    k = locate(units, table[uid])
    pg = _pts_page(units[k]) if k is not None else None
    end = _until_the_next(units, k, _pts_page, limit('pts', medida)) if pg else None
    if not pg or end is None:
        return '', None
    return ' '.join(p.text for n in range(pg[1], end + 1) if (p := _pts.page(pg[0], n)) and p.text), pg[0]


#: **Vinaya referrals by chapter and section** (2026-12-07). Oldenberg's Mahāvagga and
#: Cullavagga (PTS Vin I–II) print «. . .» and an instruction instead of a passage told before:
#: Vin I 61 «(= I.25.8-24; instead of upajjhāyo … read ācariyo …)», Vin I 167 «(comp. IV.8.2,3.
#: Read āpatti thullaccayassa instead of āpatti dukkaṭassa …)», Vin II 8 «(=ch. 2-5. Instead of
#: tajjaniyakammaṃ …)», Vin II 9 «(=ch 6. 2-7 …)», Vin II 28 «(see ch. 12 …)». The address is
#: khandhaka.chapter.sections, or a chapter of the same khandhaka, or sections of the same
#: chapter; the printed text keeps the section and chapter ends («║2║9║»: section 2 and
#: chapter 9 end), so the passage is found there (`_vin_index`). Like «repeat», the passage
#: enters the gate and marks the notes Eᵉ lacks inside it (Ee:abbreviated-passage); what the
#: PTS does print is collated as always. Before: 24 units, 258 notes Ee:unavailable.
#: The Suttavibhaṅga and Parivāra (Vin III–V) refer to rules («Pāc. XXXII»): not read here.
PTS_VIN_REFERRAL = True
# Units where no instruction on the PTS pages is theirs, though one there
# passes the content rule: Cv VIII.13-14 (Vin II 231) print only the opening
# sentence and «. . .»; the instruction on those pages is ch. 11's own (the
# preceptor's duties), so borrowing it would collate the preceptor's text.
VIN_REFERRAL_EXCEPTIONS = frozenset({'Vin VII.52', 'Vin VII.53'})
_VIN_KHANDHAKA_BOOKS = ('Vin I', 'Vin II')
_VIN_MARK = re.compile(r'(?:║\s*\d+\s*)+║')
_VIN_ORDINAL = {'paṭhamaṃ': 1, 'dutiyaṃ': 2, 'tatiyaṃ': 3, 'catutthaṃ': 4, 'pañcamaṃ': 5,
                'chaṭṭhaṃ': 6, 'sattamaṃ': 7, 'aṭṭhamaṃ': 8, 'navamaṃ': 9, 'dasamaṃ': 10,
                'ekādasamaṃ': 11, 'dvādasamaṃ': 12}
_VIN_END = re.compile(r'khandh?ak(?:aṃ|o)\s+(?:niṭṭhit\S*\s+)?(\S+)')
_VIN_INSTRUCTION = re.compile(r'\(\s*(?:=|comp\.?|see)\s*([^)]{0,300})\)', re.I)
_ROMAN_VALUE = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8,
                'IX': 9, 'X': 10, 'XI': 11, 'XII': 12}
VIN_REFERRAL_MAX_WORDS = 8000
#: An instruction whose preceding words are another unit's (`_ours`) still counts for this one
#: when the passage it refers to holds this share of the base's vocabulary: «(=ch.x 25-30 …)»
#: stands at the start of Vin VI.36 and refers the whole series, VI.37–42 included.
VIN_REFERRAL_CONTENT = 0.6


@functools.lru_cache(maxsize=4)
def _vin_index(book_no: int) -> tuple:
    """(text, page starts, {(khandhaka, chapter): [(section, start, end)]}) of a PTS Khandhaka
    volume, from its printed section and chapter ends. A grouped mark ends sections and, last,
    its chapter («║2║9║»); a lone number is the next section, else the next chapter. Khandhakas
    are numbered by their printed endings («kammakkhandhakaṃ niṭṭhitaṃ paṭhamaṃ»,
    «mahākhandhako paṭhamo»); where one is not printed, a chapter 1 starts the next. Measured:
    Vin I 10 khandhakas (79, 36, 14, 18, 13, 40, 13, 32, 7, 6 chapters), Vin II 12 (35, 9, 36,
    14, 37, 21, 5, 14, 5, 27, 1, 2), every chapter number in sequence."""
    import bisect
    last = _pts.book(book_no).last_page
    parts, starts, pos = [], [], 0
    for k in range(1, last + 1):
        p = _pts.page(book_no, k)
        t = (p.text if p and p.text else '') + '\n'
        starts.append(pos)
        parts.append(t)
        pos += len(t)
    text = ''.join(parts)
    ends = []
    for m in _VIN_END.finditer(text):
        w = m.group(1).strip('.')
        o = _VIN_ORDINAL.get(w) or (_VIN_ORDINAL.get(w[:-1] + 'aṃ') if w.endswith('o') else None)
        if o:
            ends.append((m.end(), o))
    at = [x for x, _ in ends]
    nums = []
    for m in _VIN_MARK.finditer(text):
        ns = re.findall(r'\d+', m.group(0))
        for q, n in enumerate(ns):
            nums.append((int(n), m.end(), 'sec' if q < len(ns) - 1 else ('ch' if len(ns) > 1 else '?')))
    kh, ch, sec, pending, sec_start, chapters = 1, 0, 0, [], 0, {}
    for j, (n, e, kind) in enumerate(nums):
        gap = not ends
        if ends:
            k = bisect.bisect_left(at, e)
            floor = ends[k - 1][1] + 1 if k else 1
            if kh < floor:
                kh, ch, sec = floor, 0, 0
            gap = k < len(ends) and ends[k][1] > kh
        nxt = nums[j + 1][0] if j + 1 < len(nums) else None
        if kind == 'sec' or (kind == '?' and n == sec + 1 and (n != ch + 1 or nxt in (n + 1, ch + 1))):
            pending.append((n, sec_start, e))
            sec, sec_start = n, e
            continue
        if n == 1 and ch > 1 and gap:
            kh += 1
        chapters[(kh, n)] = pending or [(1, sec_start, e)]
        pending, ch, sec, sec_start = [], n, 0, e
    return text, tuple(starts), chapters


def _vin_where(chapters: dict, offset: int):
    """(khandhaka, chapter) whose sections contain `offset`."""
    for key, secs in chapters.items():
        if secs[0][1] <= offset < secs[-1][2]:
            return key
    return None


def _vin_address(addr: str, here) -> list:
    """[(khandhaka, chapter, first section or None, last section or None)] an instruction's
    address names; `here` is (khandhaka, chapter) where it stands."""
    a = re.sub(r'\s+', ' ', addr).strip()
    a = re.split(r';|\. (?=[A-Za-z])', a)[0].strip(' .')
    m = re.match(r'([IVX]+)\.\s*(\d+)(?:[.,]\s*(\d+(?:\s*[-,.]\s*\d+)*))?$', a)
    if m:
        kh, chap, rest = _ROMAN_VALUE.get(m.group(1)), int(m.group(2)), m.group(3)
        if not kh:
            return []
        if not rest:
            return [(kh, chap, None, None)]
        r = re.match(r'(\d+)\s*-\s*(\d+)\s*[,.]\s*(\d+)$', rest)
        if r:                           # II.34.1-35,5: chapter 34 from section 1 to 35, section 5
            return [(kh, chap, int(r.group(1)), None), (kh, int(r.group(2)), 1, int(r.group(3)))]
        ns = [int(x) for x in re.findall(r'\d+', rest)]
        return [(kh, chap, ns[0], ns[-1])]
    m = re.match(r'ch(?:ap)?\.?\s*x?\s*(\d[\d\s.,-]*)$', a)
    if m and here:
        kh = here[0]
        t = re.findall(r'\d+|[-,.]', m.group(1))
        n = [int(x) for x in t if x.isdigit()]
        seps = [x for x in t if not x.isdigit()]
        if len(n) == 1:                 # ch. 12
            return [(kh, n[0], None, None)]
        if len(n) == 2 and seps[0] == '-':          # ch. 2-5, ch.x 25-30
            return [(kh, c, None, None) for c in range(n[0], n[1] + 1)]
        if len(n) == 3 and seps[:2] == ['-', '.']:  # ch. 2-4.1: chapters 2–3, and 4 to section 1
            return [(kh, c, None, None) for c in range(n[0], n[1])] + [(kh, n[1], 1, n[2])]
        if len(n) == 2 and seps[0] == ',' and n[1] == n[0] + 1:     # ch. 2, 3: two chapters
            return [(kh, n[0], None, None), (kh, n[1], None, None)]
        if len(n) >= 2:                 # ch. 4. 11, ch. 5, 2, ch 6. 2-7, ch. 1. 1, 2
            return [(kh, n[0], n[1], n[-1])]
        return []
    m = re.match(r'(\d+)(?:\s*[-,]\s*(\d+))*$', a)
    if m and here:                      # = 2, comp. 2-5: sections of this chapter
        ns = [int(x) for x in re.findall(r'\d+', a)]
        return [(here[0], here[1], ns[0], ns[-1])]
    return []


def _vin_substitutions(tail: str) -> list:
    """(old, new) pairs of «instead of X read Y» and «read Y instead of X»."""
    out = []
    for clause in re.split(r';|\.\s', tail):
        m = re.search(r'instead of (.+?),?\s+read\s+(.+)', clause, re.I)
        olds, news = (m.group(1), m.group(2)) if m else (None, None)
        if not m:
            m = re.search(r'read (.+?) instead of (.+)', clause, re.I)
            if m:
                news, olds = m.group(1), m.group(2)
        if not olds:
            continue
        split = lambda t: [w.strip(' .') for w in re.split(r',|\band\b', t)
                           if w.strip(' .') and w.strip(' .') != 'etc']
        o, n = split(olds), split(news)
        if len(o) == len(n):
            out += list(zip(o, n))
        elif o and n:
            out.append((o[0], n[0]))
    return out


def _vin_instructions(book_no: int, pages, first: int = 0, last: int = None):
    """(instruction match, raw page text, where it stands) on `pages`, within the volume's
    text offsets first..last when given."""
    text, starts, chapters = _vin_index(book_no)
    for n in pages:
        p, d = _pts.page(book_no, n, raw=True), _pts.page(book_no, n)
        if not p or not p.text or not d:
            continue
        raw = re.sub(r'-\s*\n\s*', '', p.text)
        for m in _VIN_INSTRUCTION.finditer(raw):
            # where it stands, in the volume's text: its share of the raw page, on the page
            at = starts[n - 1] + int(len(d.text or '') * m.start() / max(1, len(raw)))
            if last is not None and not first <= at < last:
                continue
            yield m, raw, _vin_where(chapters, at)


def _vin_passage(book_no: int, m, here, depth: int = 1) -> str:
    """The text an instruction refers to, its substitutions applied; the instructions inside
    it are followed once more (`depth`): «(=ch.x 25-30 …)» refers to chapters that themselves
    say «tīhi bhikkhave aṅgehi . . . (=ch. 2-5 …)»."""
    import bisect
    text, starts, chapters = _vin_index(book_no)
    out = []
    for kh, c, s1, s2 in _vin_address(m.group(1), here):
        secs = chapters.get((kh, c)) or []
        pick = [x for x in secs if (s1 is None or x[0] >= s1) and (s2 is None or x[0] <= s2)]
        if not pick:
            continue
        a, b = pick[0][1], pick[-1][2]
        out.append(text[a:b])
        if depth:
            pages = range(bisect.bisect_right(starts, a), bisect.bisect_right(starts, b) + 1)
            for m2, _, here2 in _vin_instructions(book_no, pages, a, b):
                out.append(_vin_passage(book_no, m2, here2, depth - 1))
    t = _VIN_MARK.sub(' ', ' '.join(out))
    for old, new in _vin_substitutions(m.group(1)):
        t = re.sub(rf'\b{_loose(old)}\b', new, t, flags=re.I)
    return t


def _vin_referrals(book_no: int, pages: list, base: str = None) -> list:
    """Raw text of each passage a Vinaya window refers to by chapter and section."""
    book = _pts.book(book_no)
    if not book or book.abbr not in _VIN_KHANDHAKA_BOOKS:
        return []
    out, seen = [], set()
    for m, raw, here in _vin_instructions(book_no, pages):
        key = (re.sub(r'\s+', ' ', m.group(1)), here)
        if key in seen:
            continue
        seen.add(key)
        ours = base is None or _ours(raw, m.start(), base)
        t = _vin_passage(book_no, m, here)
        if not t.strip() or len(t.split()) > VIN_REFERRAL_MAX_WORDS:
            continue
        if not ours and pn.vocabulary_overlap(base, pn.normalize(t, 'pts', libro=book_no)) \
                < VIN_REFERRAL_CONTENT:
            continue
        out.append(t)
    return out


def _explicit_repeats(book_no: int, pages: list, base: str = None) -> list:
    """Raw text of each passage the window's pages tell the reader to repeat; with `base`,
    only the instructions whose preceding words are the unit's (`_ours`)."""
    raw = '\n'.join(p.text for p in (_pts.page(book_no, n, raw=True) for n in pages)
                     if p and p.text)
    here = _pts.book(book_no)
    series = here.abbr.split()[0]
    out, seen = [], set()
    for vol, a, b, tail, start in _instructions(raw):
        if base is not None and not _ours(raw, start, base):
            continue
        # A footnote call glued to a page number: «p.2406 1.30 to p.249» is p. 240 with
        # note 6 (MN II 93; MN I 240 l. 30 begins «Api-ssu maṃ Aggivessana tisso upamā»).
        # Drop the last digit only when the pair is impossible as printed and possible so.
        if not a <= b <= a + REPEAT_MAX_PAGES:
            a, b = next(((x, y) for x, y in ((a // 10, b), (a, b // 10), (a // 10, b // 10))
                         if 1 <= x <= y <= x + REPEAT_MAX_PAGES), (a, b))
        try:
            src = _pts.book(f'{series} {vol.upper()}') if vol else here
        except Exception:
            continue
        if not src or not 1 <= a <= b <= a + REPEAT_MAX_PAGES or (src.book_no, a, b) in seen:
            continue
        seen.add((src.book_no, a, b))
        text = ' '.join(p.text for p in (_pts.page(src.book_no, k) for k in range(a, b + 1))
                        if p and p.text)
        for old, new in _substitutions(tail):
            text = re.sub(rf'\b{_loose(old)}\b', new, text, flags=re.I)
        out.append(text)
    return out


def _fragments(t: str) -> set:
    """6-letter fragments of a normalized text (letters only, lowercased)."""
    s = re.sub(r'[^a-zāīūṃṅñṭḍṇḷ]', '', t.lower())
    return {s[k:k + 6] for k in range(len(s) - 5)}


def _short_admission(base: str, pts_text: str, book_no: int, pages: list):
    """(share in the window, share in the control pages) for a short unit, or None."""
    g = _fragments(base)
    if not g or not pages:
        return None
    c0 = pages[0] + PTS_SHORT_CONTROL
    ctl = ' '.join(pn.normalize(p.text, 'pts', libro=book_no)
                   for k in range(c0, c0 + len(pages)) if (p := _pts.page(book_no, k)) and p.text)
    if not ctl:
        return None
    return len(g & _fragments(pts_text)) / len(g), len(g & _fragments(ctl)) / len(g)


def _forget_texts(out: dict) -> None:
    """Drop what another unit recorded of these same texts, before the unit records its own.

    The tables below are kept by text, and a worker collates many units. Eᵉ prints SN 45.122-126,
    45.127 and 45.128-132 together (S v 41) and the three have one text; the first and the last are
    referred elsewhere (`PTS_IMPLICIT_REFERRAL`), SN 45.127 is not. After either of them it took
    their referral: 2 notes instead of 4, by the order of the units (2026-12-23)."""
    pts, base = out.get('pts'), out.get(BASE)
    for table in (_BORROWED, _FEER_DEVELOPED, _NIDANA_OPENING):
        table.pop(pts, None)
    for table in (_WHOLE_REFERRAL, _SHORT_ADMITTED):
        table.discard(pts)
    _JA_REFERRED.pop(base, None)
    for table in (_EE_ABBREVIATED_REST, _EE_ABBREVIATED_WHOLE, _GATE_ADMITTED):
        table.discard(base)
    for e in LINE_VV_REFERRAL:
        _LINE_WHOLE_REFERRAL.discard((e, out.get(e)))


def _record_borrowed(text: str, borrowed: list) -> None:
    """Keep the passages (normalized, one per instruction) under the Eᵉ text."""
    if len(_BORROWED) > 256:
        _BORROWED.clear()
        _WHOLE_REFERRAL.clear()
        _SHORT_ADMITTED.clear()
    _BORROWED[text] = list(borrowed)


#: Sᵉ and Kᵉ texts that send the whole unit to the Vimānavatthu: (edition, its text of the unit).
_LINE_WHOLE_REFERRAL: set = set()


def _line_referral(units: list, u: dict, raw: dict, out: dict, report: dict) -> None:
    """Say whether a Petavatthu story of `PTS_VV_REFERRAL` sends Sᵉ or Kᵉ to the Vimānavatthu
    (`LINE_VV_REFERRAL`). Three things must hold: the address is printed in the unit's lines,
    the table locates the vimāna in that edition, and the base's vocabulary in the edition's
    text with the vimāna's passes the gate's threshold."""
    if u.get('id') not in PTS_VV_REFERRAL or not out.get(BASE):
        return
    k = locate(units, PTS_VV_REFERRAL[u['id']])
    if k is None:
        return
    from foureditions.sources import ke as _ke, se as _se
    for e in LINE_VV_REFERRAL:
        loc = units[k].get(e) or {}
        if not out.get(e) or not loc.get('lines') or not _VV_ADDRESS.search(raw.get(e, '')):
            continue
        try:
            text = (_ke if e == 'ke' else _se)._body_of(f"{loc['file']}:{loc['lines']}")
        except (ValueError, OSError, _ke.KEError, _se.SEError):
            continue                # without the vimāna's text the edition stays out, as before
        if not text:
            continue
        s = pn.vocabulary_overlap(out[BASE], out[e])
        s2 = pn.vocabulary_overlap(out[BASE], out[e] + ' ' + pn.normalize(text, e))
        if s2 < WITNESS_THRESHOLD:
            continue
        if len(_LINE_WHOLE_REFERRAL) > 256:
            _LINE_WHOLE_REFERRAL.clear()
        _LINE_WHOLE_REFERRAL.add((e, out[e]))
        report[f'{e}: peta remitido al Vimānavatthu'] = PTS_VV_REFERRAL[u['id']]
        report[f'{e}: vocabulario con el texto al que remite'] = [round(s, 3), round(s2, 3)]


#: Shortest run of words shared with the base that counts as the borrowed passage being there,
#: and the widest gap (base words) between two runs of the same stretch.
REFERRED_MIN_RUN = 4
REFERRED_MAX_GAP = 40


def _referred_spans(base_words: list, passages: list) -> list:
    """Base word spans (first, last; 0-based) that each borrowed passage covers. The runs
    of `REFERRED_MIN_RUN` or more words it shares with the base, in order (`difflib`), are
    grouped while the gap between them is at most `REFERRED_MAX_GAP` words; the group with
    the most shared words is the span. Formulas the passage shares with the rest of the
    unit fall into small groups and are left out. A passage with no such run gives no span."""
    out = []
    for p in passages:
        runs = [b for b in sequences.blocks(base_words, p.split()) if b[2] >= REFERRED_MIN_RUN]
        groups = []
        for a, _, size in runs:
            if groups and a - groups[-1][-1][1] <= REFERRED_MAX_GAP:
                groups[-1].append((a, a + size, size))
            else:
                groups.append([(a, a + size, size)])
        if groups:
            g = max(groups, key=lambda g: sum(x[2] for x in g))
            out.append((g[0][0], g[-1][1] - 1))
    return out


def _mark_referred(out: list, base_words: list, pts_text: str, report: dict) -> list:
    """Name Eᵉ as `referred` on the entries inside a passage PTS sends elsewhere, where Eᵉ
    has no reading."""
    # a sutta the PTS does not print at all is referred whole: the Sutta Nipāta's text and the
    # VRI's differ in arrangement, and the densest run covered MN 92 94 of 115 notes, MN 98 75 of 198
    whole = pts_text in _WHOLE_REFERRAL and bool(base_words)
    spans = [(0, len(base_words) - 1)] if whole \
        else _referred_spans(base_words, _BORROWED.get(pts_text) or [])
    if not spans:
        return out
    ee, n, drop = SIGLUM['pts'], 0, set()
    for k, v in enumerate(out):
        if whole and v.readings.get(ee):
            # the window's printed text is the neighbouring suttas' (MN 91, MN 99): what it
            # aligned is not this unit's reading (MN 92 «brahmāyu brāhmaṇo» for «keṇiyo jaṭilo»);
            # an entry with no other witness differing was only that, and goes (MN 92 4, MN 98 5)
            v = dataclasses.replace(v, readings={s_: r for s_, r in v.readings.items() if s_ != ee})
            if not v.readings:
                drop.add(k)
                continue
        a = v.position - len((v.base or '').split())
        if v.readings.get(ee) or not any(x <= a and v.position - 1 <= y for x, y in spans):
            continue
        out[k] = dataclasses.replace(v, referred=tuple(v.referred or ()) + (ee,))
        n += 1
    report['pts: tramos remitidos (palabras de la base)'] = [list(x) for x in spans]
    report['pts: notas en pasajes remitidos'] = n
    if drop:
        report['pts: notas que solo eran el texto vecino (sutta remitido)'] = len(drop)
        out = [v for k, v in enumerate(out) if k not in drop]
    return out


def _mark_referred_line(out: list, edition: str, report: dict) -> list:
    """Name Sᵉ or Kᵉ as `referred` on every entry: its edition sends the whole unit to the
    Vimānavatthu (`LINE_VV_REFERRAL`) and is not collated in it."""
    siglum = SIGLUM[edition]
    out = [dataclasses.replace(v, referred=tuple(v.referred or ()) + (siglum,)) for v in out]
    report[f'{edition}: notas en pasajes remitidos'] = len(out)
    return out
_UNIT_CUT: frozenset = frozenset()     # the unit being collated (set by `variantes`)
_UNIT_NASAL_CUT: frozenset = frozenset()
_CUT_WORD = re.compile(r"(’?[^\W\d_](?:[^\W\d_]|’|-(?=[^\W\d_]))*’?)([.°]?)")
_WORD_FINAL = frozenset('aāiīuūeoṃmnñṅ')


#: **A PTS word with the sign `°` stays out of the collation** (Jorge, 2026-11-24: «° es un
#: signo ortográfico auxiliar»; «para el cotejo en sí, recomiendo quitar la palabra truncada
#: completa del cotejo»; «necesitamos sacar esas palabras del cotejo»; «para los espacios
#: vacíos restantes puedes reemplazarlo por algún tipo de null o empty para no afectar la
#: alineación»). Feer prints `apā° dug° vi°` for `apāyaṃ duggatiṃ vinipātaṃ`, and the sign also
#: stands before a word (`°anusayasamugghāṭanatthaṃ`). Without its sign the word cannot be told
#: from a corruption of the whole one (`vi`, `nandi`), so the whole printed word, sign included,
#: is replaced in the witness text the collation reads by an empty token, `TRUNCATED_TOKEN`,
#: which matches no word: it keeps the word's place in the alignment (removing the word let the
#: aligner join its gap to the next word: `apāyaṃ duggatiṃ vinipātaṃ nirayaṃ] Eᵉ nirayam`), and
#: any PTS reading that holds it is withdrawn at the end of `variantes` and counted
#: (`TRUNCATION_HOLE`). 1,314 words with the sign in the PTS text, Saṃyutta 1,273 and
#: Nettippakaraṇa 41. The page itself is not touched. `False` collates them as before.
TRUNCATED_OUT = True
TRUNCATED_TOKEN = 'qnullq'               # letters no Pāli word has; one per removed word
TRUNCATION_HOLE = 'lecturas de la PTS donde estaba una palabra con °, no afirmadas'
WITHDRAWN_TAP = None                     # diagnosis only: list to collect what is withdrawn


def _truncated_word(w: str) -> bool:
    return '°' in w


#: **The Saṃyutta's opening «Sāvatthi»** (Jorge, 2026-12-07: «Sāvatthī, Sāvatthi, Sāvatthiyaṃ,
#: Sāvatthinidānaṃ son variantes regionales para introducir un sutta»; «para que sea
#: introducción, la línea debe iniciar con Sāvatthi»; «(b), pero con hardening»). Where the VRI
#: opens a unit with «Sāvatthinidānaṃ», Feer prints his own form on a line of its own: «1.
#: Sāvatthi ║», «1-2 Sāvatthiyaṃ viharati ║», «1. Sāvatthi nidānaṃ ║», often after the sutta's
#: title and before «Tatra ║ voca ║». The aligner had no anchor there and glued title, form and
#: «tatra voca» into one reading, set aside: Eᵉ showed its form in 4 of 482 such units.
#: An introduction is a line that begins (after the paragraph number) with a form of Sāvatthi,
#: followed only by words of a closed list (`_NIDANA_EXTRA`) and closed by «║» or «.» on that
#: line. Of the introductions in the window, the unit's is the one whose following words best
#: match the base's (`NIDANA_MATCH` at least). There the PTS text reads «Sāvatthinidānaṃ», so
#: the unit anchors on it; «tatra voca» (Feer's abbreviation of what the nidāna also abridges)
#: is left out; and Eᵉ's reading on the lemma is the printed introduction, with its address.
NIDANA_OPENING = True
NIDANA_MATCH = 0.6
NIDANA_FOLLOW = 60
_NIDANA_FORM = r'S[āa]vatth(?:i|ī|iyaṃ|iyam|inidānaṃ|inidānam)'
_NIDANA_EXTRA = r'(?:-?n[iī]d[āa]na[ṃm]|ārāme|viharat[iī]|Jetavane|Anāthapiṇḍikassa)'
_NIDANA_LINE = re.compile(
    # one character a turn and no going back (`*+`): `(?:[\d.-]+ *)*` split a page's
    # 74-dash rule every possible way (SN III 196 hung)
    r'^(?P<num>[ \t]*+(?:[\d.\-–][ \t]*+)*+)'
    r'(?P<intro>' + _NIDANA_FORM + r'(?:[ \t]*(?:║[ \t]*)?' + _NIDANA_EXTRA + r')*)'
    r'(?P<end>[ \t]*(?:║|\.|(?=[ \t]*--[ \t]*[Tt]atra)))'
    r'(?P<voca>(?:[ \t]*║)*[ \t]*(?:--[ \t]*)?[Tt]atra(?:[ \t]*(?:║|--|-)[ \t]*)*[ \t]*(?:voca|kho)'
    r'(?:[ \t]*(?:║|--))*'
    r'(?:[ \t]*pe[ \t]*║(?:[ \t]*║)*)?)?', re.M)
#: normalized PTS text → (printed introduction, page ref, prefix of the page before it)
_NIDANA_OPENING: dict = {}


def _nidana_words(t: str) -> list:
    return [w.lower() for w in re.findall(r'[^\W\d_]+', t or '')]


def _nidana_rewrite(pages: list, base_raw: str, start_ref: str = None, report: dict = None,
                    forced: tuple = None, printed_pages: list = None):
    """`pages`: [(ref, text)] of the PTS window (Feer developed). If the base opens with
    «Sāvatthinidānaṃ» and the window has the unit's introduction (`NIDANA_OPENING`), the pages
    with it written «Sāvatthinidānaṃ», without the «tatra voca» after it, and (printed, ref,
    prefix of the page before it); else `None`. The unit's introduction is the one whose
    following `NIDANA_FOLLOW` words best match the base's (at least `NIDANA_MATCH`); among
    those within `NIDANA_TIE` of the best, the one on the unit's starting page `start_ref`."""
    bw = _nidana_words(base_raw)
    if not bw or not bw[0].startswith('sāvatthinidān'):
        return None
    f = min(NIDANA_FOLLOW, len(bw) - 1)
    follow = ' '.join(bw[1:1 + f])
    cands = []
    for k, (ref, text) in enumerate(pages):
        for m in _NIDANA_LINE.finditer(text):
            rest = text[m.end():] + ' ' + ' '.join(t for _, t in pages[k + 1:k + 3])
            after = ' '.join(_nidana_words(rest)[:f])
            cands.append((sequences.ratio(after, follow, autojunk=False),
                          k, m))
    if forced:
        # `NIDANA_EXCEPTIONS`: the introduction on that page and line of the printed page,
        # the same one (by its order on the page) in the developed text
        ref_f, line_f = forced
        raw = dict(printed_pages or pages).get(ref_f, '')
        order = [x.start() for x in _NIDANA_LINE.finditer(raw)]
        at = [j for j, x in enumerate(order) if raw.count('\n', 0, x) + 1 == line_f]
        k_f = next((k for k, (r_, _) in enumerate(pages) if r_ == ref_f), None)
        mine = [c for c in cands if c[1] == k_f]
        if not at or k_f is None or len(mine) != len(order):
            if report is not None:
                report['pts: introducción «Sāvatthi» por excepción no hallada'] = list(forced)
            return None
        cands = [mine[at[0]]]
    if not cands:
        if report is not None:
            report['pts: introducción «Sāvatthi» no hallada'] = 1
        return None
    top = max(c[0] for c in cands)
    if forced:
        close = cands
    elif top < NIDANA_MATCH:
        if report is not None:
            report['pts: introducción «Sāvatthi» sin parecido suficiente'] = round(top, 2)
        return None
    else:
        close = [c for c in cands if c[0] >= top - NIDANA_TIE]
    on_start = [c for c in close if pages[c[1]][0] == start_ref]
    r, k, m = (on_start or [max(close, key=lambda c: c[0])])[0] if len(close) > 1 \
        else close[0]
    ref, text = pages[k]
    printed = re.sub(r'[\s║]+', ' ', m.group('intro')).strip()
    if report is not None:
        report['pts: introducción «Sāvatthi» de la PTS'] = [ref, printed, round(r, 2)]
        if len(close) > 1:
            report['pts: introducción «Sāvatthi» entre candidatas parecidas'] = len(close)
    out = list(pages)
    out[k] = (ref, text[:m.start('intro')] + 'Sāvatthinidānaṃ' + m.group('end') + text[m.end():])
    return out, (printed, ref, text[:m.start('intro')])


NIDANA_TIE = 0.03
NIDANA_OMITS = 'om.'
NIDANA_IN_FULL = 'in full'
#: **Opening exceptions** (Jorge, 2026-12-07: «Lo no resuelto trátalo como excepción, como hemos
#: hecho anteriormente»). Units of the Saṃyutta whose PTS introduction the rule does not find or
#: does not take, read on the page case by case:
#: · `NIDANA_OMITS`: Feer prints no introduction (title, then «Ekam antaṃ ṭhitā…»): Eᵉ om.;
#: · (`NIDANA_IN_FULL`, page, line): Feer prints the nidāna in full on that line («1 Ekaṃ samayam
#:   Bhagavā Sāvatthiyaṃ viharati Jetavane…»): Eᵉ in full, to the first «║»;
#: · (page, line): the introduction on that line of the printed page (the 60 following words
#:   match too little, Feer abridging with «pe»).
NIDANA_EXCEPTIONS: dict = {
    # title, then «Ekam antaṃ ṭhitā/ṭhito/nisinno…», «Tena kho pana samayena…», «2. …»
    **{u: NIDANA_OMITS for u in (
        'SN 1.3', 'SN 1.4', 'SN 1.5', 'SN 1.6', 'SN 1.7', 'SN 1.8', 'SN 1.9', 'SN 1.10',
        'SN 1.12', 'SN 1.13', 'SN 1.71', 'SN 2.4', 'SN 2.6', 'SN 2.7', 'SN 2.8', 'SN 2.10',
        'SN 3.5', 'SN 3.7', 'SN 34.3', 'SN 35.43', 'SN 35.84', 'SN 35.94', 'SN 43.1',
        'SN 45.48', 'SN 45.49', 'SN 45.71-75', 'SN 46.5',
        # SN III 219: «Rūpī ca arūpī ca ║ 3 Rūpī ca arūpī ca attā hoti…», the peyyāla's
        # introduction is SN 24.38's («Arūpī attā ║ 1-3 Sāvatthi»)
        'SN 24.39')},
    # «1 Ekaṃ samayam Bhagavā Sāvatthiyaṃ viharati Jetavane Anāthapiṇḍikassa ārāme ║»
    'SN 35.104': (NIDANA_IN_FULL, 'SN IV 105', 13),
    'SN 42.1': (NIDANA_IN_FULL, 'SN IV 305', 5),
    'SN 55.19': (NIDANA_IN_FULL, 'SN V 367', 18),
    # the introduction after the sutta's title, on the table's starting line or just after
    'SN 3.3': ('SN I 71', 4), 'SN 4.16': ('SN I 112', 4),
    'SN 22.14': ('SN III 21', 29), 'SN 22.29': ('SN III 31', 13), 'SN 22.77': ('SN III 84', 7),
    'SN 22.111': ('SN III 161', 19), 'SN 22.119': ('SN III 166', 11),
    'SN 22.145': ('SN III 179', 12), 'SN 23.10': ('SN III 194', 6), 'SN 26.9': ('SN III 231', 6),
    'SN 28.9': ('SN III 238', 9), 'SN 34.16': ('SN III 271', 7),
    'SN 34.28-34': ('SN III 273', 29), 'SN 34.35-40': ('SN III 275', 3),
    'SN 34.41-45': ('SN III 275', 28), 'SN 35.34': ('SN IV 28', 21),
    'SN 45.41': ('SN V 27', 13), 'SN 47.16': ('SN V 166', 14), 'SN 54.13': ('SN V 328', 25),
    'SN 55.29': ('SN V 389', 12),
}


def _nidana_in_full(page_text: str, line: int) -> str:
    """The text of the printed page from `line` to its first «║», number and hyphens out."""
    t = '\n'.join(page_text.split('\n')[line - 1:])
    t = t.split('║', 1)[0]
    t = re.sub(r'-\s*\n\s*', '', t)
    return re.sub(r'^[\s\d.\-–]+', '', ' '.join(t.split()))


def _nidana_reading(out: list, base_txt: str, info: tuple, sheets_e, agree: dict,
                    quiet: dict, report: dict) -> list:
    """Eᵉ's reading on the opening «Sāvatthinidānaṃ»: the printed introduction
    (`NIDANA_OPENING`), addressed on its page."""
    ee = SIGLUM['pts']
    first = (base_txt.split() or [''])[0]
    if info[0] == NIDANA_OMITS:
        k = next((x for x, v in enumerate(out) if v.position == 1 and len(v.base.split()) == 1), None)
        if k is None:
            out.insert(0, Variant(1, first, {ee: ''}, {}))
        else:
            v = out[k]
            out[k] = dataclasses.replace(
                v, readings={**v.readings, ee: ''},
                lectura={a: b for a, b in (v.lectura or {}).items() if a != ee},
                abbreviate=tuple(a for a in (v.abbreviate or ()) if a != ee),
                address={a: b for a, b in (v.address or {}).items() if a != ee} or None,
                quiet={a: b for a, b in (v.quiet or {}).items() if a != ee} or None)
        (agree.get(1) or {}).pop(ee, None)
        (quiet.get(1) or {}).pop(ee, None)
        report['pts: lectura de la introducción «Sāvatthi»'] = NIDANA_OMITS
        return out
    if info[0] == NIDANA_IN_FULL:
        printed, ref, prefix = info[1], None, ''
    else:
        printed, ref, prefix = info
    reading = ' '.join(_for_collation(pn.normalize(printed, 'pts')).split())
    if not reading or ''.join(reading.split()).lower() == first.lower():
        return out
    address = None
    sheet = dict(sheets_e or ()).get(ref) if ref else None
    if sheet:
        ws = sheet.split()
        guess = len(pn.normalize(prefix, 'pts').split())
        head = reading.split()[:1]
        near = [j for j in range(max(0, guess - 6), min(len(ws), guess + 7))
                if _for_collation(ws[j]).split()[:1] == head]
        if near:
            j = min(near, key=lambda x: abs(x - guess))
            address = {ee: {'start': (ref, j + 1), 'end': (ref, j + len(reading.split())),
                            'check': 'literal'}}
    full = (ee,) if info[0] == NIDANA_IN_FULL else ()
    k = next((x for x, v in enumerate(out) if v.position == 1 and len(v.base.split()) == 1), None)
    if k is None:
        out.insert(0, Variant(1, first, {ee: reading}, {ee: _measure(first, reading)},
                              address=address, complete=full))
    else:
        v = out[k]
        q = {a: b for a, b in (v.quiet or {}).items() if a != ee} or None
        out[k] = dataclasses.replace(
            v, readings={**v.readings, ee: reading},
            lectura={**(v.lectura or {}), ee: _measure(first, reading)},
            abbreviate=tuple(a for a in (v.abbreviate or ()) if a != ee),
            address={**(v.address or {}), **(address or {})} or None, quiet=q,
            complete=tuple(v.complete or ()) + tuple(x for x in full if x not in (v.complete or ())))
    (agree.get(1) or {}).pop(ee, None)
    (quiet.get(1) or {}).pop(ee, None)
    report['pts: lectura de la introducción «Sāvatthi»'] = [ref, reading]
    return out


#: **Feer's `°` abbreviations, developed** (Jorge, 2026-12-07: «es necesario» resolver los °
#: de Feer; «sí, usa ese orden»: the formula Feer prints whole, then the VRI, then review).
#: `editorial/feer/abreviaturas.json` gives, for each group of contiguous `°` words of the
#: Saṃyutta (795 groups, 1,273 signs), the text to read in place of what is printed: from the
#: group's first printed word to its last, with what Feer leaves out in between (`a° a°` →
#: `ariyaṃ aṭṭhaṅgikaṃ`). It is put into the PTS window's text before normalization; the
#: sheets keep the printed page, so the developed words carry no page address. A `°` the
#: table does not cover still goes to `TRUNCATED_TOKEN`. `False` leaves the pages as printed.
FEER_EXPANSION = True
FEER_TABLE = project_path('editorial', 'feer', 'abreviaturas.json')
_FEER: dict = {}
#: The developed words carry the origin `(FEER_REF, k)` instead of a page address, and a
#: reading of Eᵉ made with them is given as `abbr.`: Feer prints nothing there (Jorge,
#: 2026-12-07: «1, pero en inglés»). Where they agree with the base, Eᵉ agrees.
FEER_REF = 'Feer°'
#: normalized PTS text → indexes of its words that are developed, not printed
_FEER_DEVELOPED: dict = {}


def _feer_developed(expanded: str, printed: str) -> frozenset:
    """Indexes of the words of `expanded` that `printed` (the page with the signs taken
    out) does not have in sequence."""
    ew, pw = expanded.split(), printed.split()
    kept = set()
    for a, b, n in sequences.blocks(pw, ew):
        kept.update(range(b, b + n))
    return frozenset(k for k in range(len(ew)) if k not in kept)


def _feer_silences(out: list, pts_text: str, developed: frozenset, report: dict) -> list:
    """An Eᵉ omission whose lemma lies whole inside a developed stretch is the aligner leaving
    developed words aside (SN 55.43 «puññassa pamāṇaṃ»): Feer abbreviates there, so `abbr.`."""
    ee = SIGLUM['pts']
    words, runs, cur = pts_text.split(), [], []
    for k, w in enumerate(words):
        if k in developed:
            cur.append(w)
        elif cur:
            runs.append(cur); cur = []
    if cur:
        runs.append(cur)
    canon = lambda t: ' '.join(canonical_sandhi(x) for x in _for_collation(t).split())
    stretches = [f' {canon(" ".join(r))} ' for r in runs]
    n = 0
    for k, v in enumerate(out):
        if v.readings.get(ee, None) != '' or ee in (v.abbreviate or ()):
            continue
        lemma = canon(v.base or '')
        if lemma and any(f' {lemma} ' in x for x in stretches):
            q = dict(v.quiet or {})
            if ee in q:
                q[ee] = 'abbr.'
            out[k] = dataclasses.replace(v, abbreviate=tuple(v.abbreviate or ()) + (ee,),
                                         quiet=q or v.quiet)
            n += 1
    if n:
        report['pts: omisiones dentro de palabras desarrolladas de Feer (abbr.)'] = n
    return out


def _feer_marked(t, developed: frozenset):
    """The witness `Text` with each developed word's origin set to `FEER_REF`."""
    return Text([Word(str(w), ((FEER_REF, k + 1),)) if k in developed else w
                 for k, w in enumerate(t.split())])


def _feer_groups() -> dict:
    """The table by page (`'SN V 27'`): [(line, column) of each sign, text]."""
    if not _FEER:
        for g in json.load(open(FEER_TABLE, encoding='utf-8'))['grupos']:
            occ = [o.rsplit(':', 2) for o in g['ocurrencias']]
            _FEER.setdefault(occ[0][0], []).append(
                ([(int(a), int(b)) for _, a, b in occ], g['texto']))
    return _FEER


def _feer_expanded(ref: str, text: str, report: dict = None) -> str:
    """The page `ref` with each tabled `°` group replaced by its text. A token split at a
    line end (`sammā-` / `sambuddhassa°`) is taken whole; a group whose signs are not where
    the table says is left as printed and counted."""
    groups = _feer_groups().get(ref)
    if not groups:
        return text
    lines = text.split('\n')
    starts = [0]
    for ln in lines:
        starts.append(starts[-1] + len(ln) + 1)
    spans = []
    for occ, new in groups:
        try:
            pos = [starts[a - 1] + b for a, b in occ]
        except IndexError:
            pos = None
        toks = [re.match(r'\S*', text[p:]).group(0) for p in pos] if pos else []
        if not toks or not all('°' in t for t in toks):
            if report is not None:
                report['pts: abreviaturas de Feer no halladas en la página'] = \
                    report.get('pts: abreviaturas de Feer no halladas en la página', 0) + 1
            continue
        a, z = pos[0], pos[-1] + len(toks[-1])
        # a word broken at the line end before the first sign, or after the last
        pre = re.search(r'(\S+)-\n[ \t]*$', text[:a])
        if pre:
            a = pre.start(1)
        if text[a:z].endswith('-'):
            nxt = re.match(r'\n[ \t]*\S+', text[z:])
            if nxt:
                z += nxt.end()
        spans.append((a, z, new))
    for a, z, new in sorted(spans, reverse=True):
        text = text[:a] + new + text[z:]
    if report is not None and spans:
        report['pts: abreviaturas de Feer desarrolladas'] = \
            report.get('pts: abreviaturas de Feer desarrolladas', 0) + len(spans)
    return text


def _without_truncated(t: str) -> str:
    """The normalized PTS text with each word carrying `°` replaced by `TRUNCATED_TOKEN`."""
    return ' '.join(TRUNCATED_TOKEN if _truncated_word(w) else w for w in t.split())


#: a kept edge word must resemble its base word this much (`rapidfuzz.fuzz.ratio` on the
#: canonical forms), or the stretch is not taken as the same words read otherwise
TRUNCATED_EDGE_LIKE = 60


def _trim_truncated(v) -> list:
    """What can be kept of a variant whose one reading holds `TRUNCATED_TOKEN`: the words
    before the first token, set against the lemma's first words, and the words after the
    last, set against its last words, each as a variant of its own when it differs
    (`bhedā paraṃ maraṇā apāyaṃ duggatiṃ vinipātaṃ nirayaṃ upapajjati] qnullq qnullq
    uppajjati` → `upapajjati] uppajjati`). Each edge word must resemble its base word
    (`TRUNCATED_EDGE_LIKE`); words between tokens are not kept. `None` if nothing can be
    kept so (other witnesses in the variant, an edge that does not fit); `[]` if the
    edges are the base's words. `position` is where the lemma ends."""
    if len(v.readings) != 1:
        return None
    (s, r), = v.readings.items()
    rw, bw = r.split(), v.base.split()
    tok = [k for k, w in enumerate(rw) if w == TRUNCATED_TOKEN]
    head, tail = rw[:tok[0]], rw[tok[-1] + 1:]
    if len(head) + len(tail) > len(bw) - 1:   # the tokens must stand for base words
        return None
    from rapidfuzz import fuzz
    def fits(a, b):
        return all(fuzz.ratio(canonical_sandhi(x), canonical_sandhi(y)) >= TRUNCATED_EDGE_LIKE
                   for x, y in zip(a, b))
    out = []
    for words, lemma, end in ((head, bw[:len(head)], v.position - (len(bw) - len(head))),
                              (tail, bw[len(bw) - len(tail):], v.position)):
        if not words:
            continue
        if not fits(words, lemma):
            return None
        if canonical_sandhi(' '.join(words)) == canonical_sandhi(' '.join(lemma)):
            continue
        out.append(dataclasses.replace(
            v, position=end, base=' '.join(lemma), readings={s: ' '.join(words)},
            lectura=None,
            address={k: x for k, x in (v.address or {}).items() if k != s} or None))
    return out


def _withdraw_truncated(variants: list, report: dict) -> list:
    """Drop each reading that holds `TRUNCATED_TOKEN` (and a variant left with none),
    except what `_trim_truncated` keeps of it."""
    out = []
    for v in variants:
        bad = [s for s, r in v.readings.items() if r and TRUNCATED_TOKEN in r.split()]
        if bad and (w := _trim_truncated(v)):
            report[TRUNCATION_HOLE + ', recortadas'] = \
                report.get(TRUNCATION_HOLE + ', recortadas', 0) + 1
            out.extend(w)
            continue
        if bad:
            if WITHDRAWN_TAP is not None:
                WITHDRAWN_TAP.append(v)
            report[TRUNCATION_HOLE] = report.get(TRUNCATION_HOLE, 0) + len(bad)
            v = dataclasses.replace(v, readings={s: r for s, r in v.readings.items()
                                                 if s not in bad})
            if not v.readings:
                continue
        out.append(v)
    return out


def _printed_truncations(raw: str, libro=None) -> frozenset:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.printed_truncations(sys.modules[__name__], raw, libro)
    return _printed_truncations_py(raw, libro)


def _printed_truncations_py(raw: str, libro=None) -> frozenset:
    """Collation words the PTS window prints cut short: followed by a point,
    ending in a letter that closes no Pāli word, two letters or more, and
    printed in the window with the point more often than without."""
    impreso = pn.normalize(raw, 'pts', libro=libro, signs=True)
    cut, whole = collections.Counter(), collections.Counter()
    for m in _CUT_WORD.finditer(impreso):
        ws = _for_collation(pn.for_comparison(m.group(1))).split()
        if not ws:
            continue
        whole.update(ws[:-1])
        w = ws[-1]
        if m.group(2) and not m.group(1).endswith('’') and len(w) > 1 \
                and not a_letter(w) and (m.group(2) == '°' or w[-1] not in _WORD_FINAL):
            cut[w] += 1
        else:
            whole[w] += 1
    # Jorge's decision on the scan, form by form, wins over the count
    # (`truncations_source`, 2026-11-14); undecided forms keep the rule.
    from foureditions.alignment import truncations_source as ts
    out = set()
    for w, n in cut.items():
        d = ts.decision(libro, w)
        if d == 'abreviatura' or (not d and n > whole[w]):
            out.add(w)
    return frozenset(out)


def _printed_nasal_cuts(raw: str, libro=None) -> frozenset:
    """As `_printed_truncations`, for the words cut short at an `m` or an `n`: `dvem.` for `dvemāsappaṭicchannānaṃ`
    (Vin VI.79). The PTS also writes the niggahīta so, and the point may end a sentence (`saraṇam.`): they cut
    nothing by themselves, and the base decides (`cut_at_a_nasal`). So too a form the pages also print elided:
    `aṭṭh. bhed.` (Vin VIII.56) is cut, `aṭṭh’ eva` and `bhed’ -ānuvattā` are not."""
    from foureditions.alignment import truncations_source as ts
    impreso = pn.normalize(raw, 'pts', libro=libro, signs=True)
    cut, whole, elided = collections.Counter(), collections.Counter(), collections.Counter()
    for m in _CUT_WORD.finditer(impreso):
        ws = _for_collation(pn.for_comparison(m.group(1))).split()
        if not ws or len(ws[-1]) < 2 or a_letter(ws[-1]):
            continue
        w = ws[-1]
        if w[-1] in 'mn':
            (cut if m.group(2) == '.' else whole)[w] += 1
        elif w[-1] not in _WORD_FINAL:
            (elided if m.group(1).endswith('’') else cut if m.group(2) == '.' else whole)[w] += 1
    return frozenset(w for w, n in cut.items() if n > whole[w] and (
        w[-1] in 'mn' or n <= whole[w] + elided[w] and ts.decision(libro, w) != 'palabra'))


def cut_at_a_nasal(base: str, reading: str, cut: frozenset) -> bool:
    """Whether the reading is the base's words, in their order, one at least cut short at a nasal with its point: it
    lacks three letters or more. The others are the base's, divided as they may be (`sam. vin. paṇḍito tv eva`)."""
    b, r = (base or '').split(), (reading or '').split()
    if not any(w in cut for w in r):
        return False
    i = short = 0
    for w in r:
        if i >= len(b):
            return False
        if b[i] != w and (w in cut or w in _UNIT_CUT) and b[i].startswith(w) and len(b[i]) - len(w) > 2:
            i, short = i + 1, short + 1
            continue
        whole = ''
        while i < len(b) and len(whole) < len(w):
            whole, i = whole + b[i], i + 1
        if whole != w:
            return False
    return i == len(b) and short > 0


def _record_truncations(text: str, words: frozenset, nasal: frozenset = frozenset()) -> None:
    if len(_TRUNCATIONS) > 256:
        _TRUNCATIONS.clear()
        _NASAL_CUTS.clear()
    _TRUNCATIONS[text] = words
    _NASAL_CUTS[text] = nasal


def truncated(base: str, reading: str, cut: frozenset):
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.truncated(base, reading, cut)
    return truncated_py(base, reading, cut)


def truncated_py(base: str, reading: str, cut: frozenset):
    """None if the reading has no word PTS prints cut short; otherwise whether
    every such word is the beginning of a word of the base lemma (or of the
    lemma written as one word): True abbreviates the base, False does not."""
    ws = [w for w in (reading or '').split() if w in cut]
    if not ws:
        return None
    b = (base or '').split()
    b.append(''.join(b))
    return all(any(x.startswith(w) and x != w for x in b) for w in ws)


class Word(str):
    """A witness word that knows where it comes from: `origin` is the tuple of
    sheet addresses `(ref, ordinal)` it was read from —one for a word of the
    module, several when the preparation joined words, empty when no sheet
    word could be assigned (counted, never guessed). Equal and hashed as its
    text, so every comparison of the collation is unchanged."""
    __slots__ = ('origin',)

    def __new__(cls, text, origin=()):
        self = str.__new__(cls, text)
        self.origin = tuple(origin)
        return self

    def __reduce__(self):
        return (Word, (str(self), self.origin))


def origin_of(w) -> tuple:
    return getattr(w, 'origin', ())


def _wjoin(group, text: str = None) -> Word:
    """One word made of several: the text (by default their concatenation)
    with the union of their origins, in order."""
    return Word(''.join(group) if text is None else text,
                tuple(o for w in group for o in origin_of(w)))


def _wsplit(text: str, source) -> list:
    """Pieces of `text` (space-separated), each carrying the whole origin of
    the word they were cut from."""
    o = origin_of(source)
    return [Word(x, o) for x in text.split()]


class Text(str):
    """A whitespace-joined text whose words keep their origins: `split()`
    without arguments returns the `Word` list it was built from. As a string
    it is exactly `' '.join(words)`, so nothing that reads it as text changes."""
    __slots__ = ('words',)

    def __new__(cls, words):
        words = [w if isinstance(w, Word) else Word(w) for w in words if w != '']
        self = str.__new__(cls, ' '.join(words))
        self.words = tuple(words)
        return self

    def split(self, sep=None, maxsplit=-1):
        if sep is None and maxsplit == -1:
            return list(self.words)
        return str.split(self, sep, maxsplit)

    def __reduce__(self):
        return (Text, (list(self.words),))


def _tjoin(cells) -> Text:
    """`' '.join(cells)` keeping the words' origins."""
    return Text([w for c in cells if c for w in c.split()])


try:                                    # the same words and texts, as C types
    from foureditions.accelerators import text_fast as _text_fast
    Word, Text = _text_fast.Word, _text_fast.Text
    origin_of, _wjoin, _wsplit, _tjoin = (_text_fast.origin_of, _text_fast.wjoin,
                                          _text_fast.wsplit, _text_fast.tjoin)
except ImportError:
    _text_fast = None


#: **Sheets and words with origin as arrays of codes** (`PLAN-cython-colacion.md`, phase 2):
#: `_with_origins` and `_sheet_span` go through `accelerators.words_fast` when it is compiled.
#: Same pairing (`sequences.blocks` over codes, equal exactly when forms are), same result;
#: `False`, or without the `.so`, the Python code below.
WORDS_IN_C = True
try:
    from foureditions.accelerators import vocab_fast as _vocab_fast, words_fast as _words_fast
except ImportError:
    _words_fast = None


def _with_origins(window: str, sheets_e: list) -> Text:
    """The witness window as `Word`s with their sheet address (DECIDE 0 of
    the plan, option (i)): the window's words are paired with the sheets'
    words —equal lists pair one to one; otherwise `sequences.blocks`, and
    an unpaired window word gets no origin."""
    if WORDS_IN_C and _words_fast is not None:
        return _words_fast.Words.with_origins(
            window, _words_fast.Sheets(sheets_e, _vocab_fast.Vocab())).to_text()
    return _with_origins_py(window, sheets_e)


def _with_origins_py(window: str, sheets_e: list) -> Text:
    words = window.split()
    if not sheets_e:
        return Text(words)
    pal, adr = [], []
    for ref, text in sheets_e:
        ws = text.split()
        pal.extend(ws)
        adr.extend((ref, k) for k in range(1, len(ws) + 1))
    if pal == words:
        return Text([Word(w, (a,)) for w, a in zip(words, adr)])
    out = [None] * len(words)
    for a, b, n in sequences.blocks(pal, words):
        for k in range(n):
            out[b + k] = Word(words[b + k], (adr[a + k],))
    return Text([x if x is not None else Word(w) for x, w in zip(out, words)])


def _for_collation_words(t: Text) -> Text:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.for_collation_words(sys.modules[__name__], t)
    return _for_collation_words_py(t)


def _for_collation_words_py(t: Text) -> Text:
    """`_for_collation`, word by word, keeping origins. The whole-text result
    is the reference: if the per-word pieces differ from it (never seen in
    the sample; a mark spanning two words would do it) the whole-text words
    are kept and paired with the pieces by `sequences.blocks`."""
    whole = _for_collation(str(t)).split()
    pieces = [Word(x, origin_of(w)) for w in t.split()
              for x in _for_collation_of(w).split()]
    if [str(x) for x in pieces] == whole:
        return Text(pieces)
    out = [Word(w) for w in whole]
    for a, b, n in sequences.blocks([str(x) for x in pieces], whole):
        for k in range(n):
            out[b + k] = Word(whole[b + k], pieces[a + k].origin)
    return Text(out)


def _join_elisions(words: list, elisions: frozenset, otras, report: dict) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.join_elisions(sys.modules[__name__], list(words), elisions, otras, report)
    return _join_elisions_py(words, elisions, otras, report)


def _join_elisions_py(words: list, elisions: frozenset, otras, report: dict) -> list:
    """Join witness words separated by a printed elision apostrophe **before
    all other joins**, when another edition writes the joined word (`otras`,
    including base; compared through `canonical_sandhi`). Other joining rules
    ignore apostrophes and previously consumed the piece: `kareyya n’ atthi`
    became `kareyyaṃ atthi` (`n` treated as `kareyya`'s final nasal; DN 2).

    **Always join a single-letter piece to its successor** (`p’ atthāya`,
    `p’ ahaṃ`, `v’ etaṃ`, `kh’ ajja`: aspirates count as one, as in
    `a_letter`). Pāli has no single-letter words, so the print establishes
    the join. Otherwise `is_abbreviation` treats it as an abbreviation initial,
    dropping the whole reading (MN 69 `yassa p’ atthāya`, DN 24 `p’ ahaṃ`:
    29 cases in 12 sampled units). The sole join not requiring another
    edition's joined form."""
    out, i = [], 0
    while i < len(words):
        for n in (3, 2):
            group = words[i:i + n]
            if len(group) == n and all((group[k], group[k + 1]) in elisions
                                       for k in range(n - 1)) \
                    and (canonical_sandhi(''.join(group)) in otras
                         or (n == 2 and a_letter(group[0]))):
                out.append(_wjoin(group))
                report['elisiones impresas juntadas'] = \
                    report.get('elisiones impresas juntadas', 0) + 1
                i += n
                break
        else:
            out.append(words[i])
            i += 1
    return out


def _record_elisions(text: str, pairs: frozenset) -> None:
    if len(_ELISIONS) > 256:
        _ELISIONS.clear()
    _ELISIONS[text] = pairs


#: **Retain divisions clarifying ambiguous vowel fusion** (Jorge, 2026-10-15):
#: witness `yāva āḷāhanā` explains VRI `yāvāḷāhanā`, whose long `ā` may represent `a` + `ā`.
#: Only short plus long forms of the SAME vowel, in either order
#: (`a`+`ā`, `ā`+`a`, `i`+`ī`, `ī`+`i`, `u`+`ū`, `ū`+`u`), when VRI has the fused long vowel.
#: Explicit exclusions: `a`+`a`, `i`+`i`, `ā`+`i`. Other divisions remain suppressed:
#: PTS conventionally splits (`etad avoca`, `pabbatan ti`), which would fill the apparatus.
#: **Disabled by default** (`COLACIONADA_CONSERVA_FUSION=1` enables measurement).
KEEP_FUSION = os.environ.get('COLACIONADA_CONSERVA_FUSION') == '1'
_CLEAR_FUSION = {('a', 'ā'): 'ā', ('ā', 'a'): 'ā', ('i', 'ī'): 'ī', ('ī', 'i'): 'ī',
                 ('u', 'ū'): 'ū', ('ū', 'u'): 'ū'}


#: If the base has a sequence both separate AND joined (`na hi`, `nahi`), leave separate
#: witness forms unjoined (2026-10-31; fabricated-truth measurement, `PLAN-kn-alineacion.md`, phase 8).
BOTH_DIVISIONS = True


#: **One base spelling for each canonical form, chosen without the hash seed** (2026-12-09).
#: `_join_divisions` replaces the witness's joined words by the base word of the same canonical
#: form (`forms_s`). Where the base prints two spellings of one form —DN 27: `tesaṃyeva` six
#: times, `tesaññeva` twice; 21 units: `tamhā` and `taṇhā`, two words—, the word a set iteration
#: met last won, and a set is walked in an order that changes with `PYTHONHASHSEED`: Eᵉ
#: `tesaṃ ñeva` came out as either, and DN 27 as 516 or 519 entries from one run of
#: `regenerate` to the next. The most frequent spelling in the base wins; between equals, the
#: first read. `prep_fast.BaseIndex` builds the same. Measured over the 6,255 units the
#: collation reads (`research/precision/measure_hash_seed.py`, 2026-12-09): 43 bases make the
#: index choose; under three seeds their claims differ in DN 27 only (519, 519, 516), and
#: with this on they differ in DN 27 only, which now reads 519 under every seed.
FORMS_S_MOST_FREQUENT = True


def _forms_by_canonical(base_p: list) -> dict:
    """`{canonical form: base word}` for `_join_divisions`: with `FORMS_S_MOST_FREQUENT`, the
    base's most frequent spelling of the form and, between equals, the first read; without it,
    the last a set iteration met."""
    if not FORMS_S_MOST_FREQUENT:
        return {canonical_sandhi(w): w for w in set(base_p)}
    cuenta = collections.Counter(base_p)
    out = {}
    for w in base_p:                     # reading order
        k = canonical_sandhi(w)
        if k not in out or cuenta[w] > cuenta[out[k]]:
            out[k] = w
    return out


def _join_divisions(base_txt: str, txt_witness: str, report: dict,
                    elisions: frozenset = frozenset(), otras: set = frozenset()) -> str:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.join_divisions(sys.modules[__name__], base_txt, txt_witness, report,
                                         elisions, otras)
    return _join_divisions_py(base_txt, txt_witness, report, elisions, otras)


def _join_divisions_py(base_txt: str, txt_witness: str, report: dict,
                       elisions: frozenset = frozenset(), otras: set = frozenset()) -> str:
    """Rejoin witness text where the base writes one word.

    PTS systematically divides forms joined elsewhere —`etad avoca`,
    `aññā va`, `pabbatan ti`—, a convention rather than a variant. Direct
    collation introduces two spurious columns per case and shifts alignment.
    Join before collation, where correction costs least.

    Work in both directions: PTS splits `etadavoca` into `etad avoca` and
    joins `manasi karotha` into `manasikarotha`. Match base division.

    Require the joined form to exist in the base: zero abugida distance,
    the same word with different boundaries.
    """
    forms = set(base_txt.split())
    base_p = base_txt.split()
    # base-separated forms, indexed by their concatenation
    separa, ngrams = {}, set()
    for n in (2, 3):
        for j in range(len(base_p) - n + 1):
            separa.setdefault(''.join(base_p[j:j + n]), ' '.join(base_p[j:j + n]))
            ngrams.add(' '.join(base_p[j:j + n]))

    # Same two indexes, with junction differences neutralized. Joining words
    # assimilates and doubles niggahīta: `āpaṃ` + `meti` becomes `āpammeti`,
    # not `āpaṃmeti`. Literal lookup misses the form, leaving the junction
    # unresolved, at the cost of TWO apparatus entries:
    # the entire joined sequence as a positive reading, its other half as
    # false omission (43 MN 1 cases, all with `meti`).
    #
    # Use the existing same-sequence/different-sandhi rule `canonical_sandhi`.
    # It introduces no new assumptions beyond accepted nasal and space
    # equivalence,
    # requiring no threshold calibration.
    forms_s = _forms_by_canonical(base_p)
    split_s = {canonical_sandhi(k): v for k, v in separa.items()}

    # **Three additional closed junction rules from PLAN-divisiones.md phase 2**,
    # measured in the catalog (`censo_divisiones.py`): witness division reverses
    # base vowel fusion (`anekapariyāyena āvuso` for `…yenāvuso`, MN 22 §234),
    # niggahīta before a vowel
    # (`evaṃ`+`assa`→`evamassa`, NOT equated by `canonical_sandhi`, which only
    # unifies pre-CONSONANT or word-final nasals), or a doubled consonant
    # (`na`+`paṭihaññati`→`nappaṭihaññati`). **Deliberately exclude the plan's
    # vowel-elision proposal**: phase 0 found zero actual cases in the
    # entire catalog, leaving no measured evidence
    # for implementation without inventing an unobserved phenomenon.
    #
    # Index all three from the BASE, like `split`/`separa_s`, avoiding scanning
    # for every witness pair. For each base word and each internal position
    # permitting the phenomenon, store the reconstructing (prefix, suffix)
    # pair. Lookup is exact, not heuristic:
    # test the same formula measured by `censo_divisiones._mechanism`,
    # letter by letter, never through orthographic neutralization:
    # `paṭhavi`/`pathavi` still do not match.
    vowel_fusion, nasal_vowel, geminate = {}, {}, {}
    for w in forms:
        for j in range(1, len(w) - 1):
            if w[j] in _JUNCTURE_VOWELS:
                vowel_fusion.setdefault((w[:j], w[j + 1:]), []).append(w)
            if w[j] in _NIGGAHITA_JUNCTURE and j + 1 < len(w) \
                    and w[j + 1] in _JUNCTURE_VOWELS:
                nasal_vowel.setdefault((w[:j], w[j + 1:]), []).append(w)
            if w[j] == w[j + 1] and w[j] not in _JUNCTURE_VOWELS \
                    and w[j - 1] in _JUNCTURE_VOWELS:
                geminate[(w[:j], w[j + 1:])] = w

    def _unique(candidatas: list, j: int, valid: tuple, results=None) -> Optional[str]:
        """The base word reconstructing the junction, or none.

        A `(prefix, suffix)` key removes position `j`'s letter, so base words
        differing only there (`bhagavati`/`bhagavāti`; `samaṃ`/`sāmaṃ`)
        share ONE key. Previously, the last word traversed in a string set
        won; order varies with `PYTHONHASHSEED`, making `bhagavā iti` yield
        `bhagavāti` or `bhagavati` —`bhagavā ti` is a quotation, `bhagavati`
        another word—; likewise `sa āmaṃ` (Jorge, 2026-10-15; `DN 16`, `DN 30`).
        With multiple candidates, accept only the one whose position has
        a witness letter (`validas`), reconstructing letter by letter.
        Without ONE unique candidate, do not join: retaining division is
        the worst outcome, independent of random seeds.

        A sole candidate must have at that position a vowel the junction can
        leave (`results`, `JUNCTURE_RESULTS`); a nasal junction gives none."""
        if len(candidatas) == 1:
            return candidatas[0] if results is None or candidatas[0][j] in results else None
        good = [w for w in candidatas if w[j] in valid]
        return good[0] if len(good) == 1 else None

    def _join_phonological(a: str, b: str) -> Optional[str]:
        """Do `a` + `b` form a base word through one of the three junctions?
        Test in catalog frequency ORDER, most to least frequent; first
        match wins. No actual case reconstructs DIFFERENT words through
        two junctions, so ordering adds no decision beyond the index.
        (Between junctions; within one, see `_unica`.)"""
        if not a or not b:
            return None
        if a[-1] in _JUNCTURE_VOWELS and b[0] in _JUNCTURE_VOWELS:
            eq = _unique(vowel_fusion.get((a[:-1], b[1:]), []), len(a) - 1, (a[-1], b[0]),
                         JUNCTURE_RESULTS[a[-1], b[0]])
            if eq:
                if KEEP_FUSION and _CLEAR_FUSION.get((a[-1], b[0])) == eq[len(a) - 1]:
                    return None             # division clarifies fusion: retain the witness form
                return eq
        if a[-1] in _NIGGAHITA_JUNCTURE and b[0] in _JUNCTURE_VOWELS:
            eq = _unique(nasal_vowel.get((a[:-1], b), []), len(a) - 1, (a[-1],))
            if eq:
                return eq
        if a[-1] in _JUNCTURE_VOWELS:
            eq = geminate.get((a, b))
            if eq:
                return eq
        return None

    # **Reverse nasal assimilation at junctions** (Jorge, 2026-10-01).
    # A separate step BEFORE the loop: not a per-pair
    # token decision: it changes the token list traversed by the loop.
    words = txt_witness.split()
    elididas = set()
    if elisions:
        words = _join_elisions_py(words, elisions, otras, report)
        elididas = set(words) - set(txt_witness.split())
    words = _undo_assimilation_py(words, forms, report)

    # **Each word is queried thirteen times** (DN 1: 22,708 `_by_sandhi` calls
    # for 1,738 distinct forms; `sandhisplitter` accounts for **52 % of collation**,
    # 18.5 s out of 35). Results depend only on the word and the two unit-specific
    # indexes, so this dictionary replaces thirteen calls without changing
    # results. Cache empty strings as negative results,
    # avoiding repeated rejected queries.
    #
    # **Valid across calls while the base is unchanged** (phase 4b,
    # PLAN-collate-norma.md): indexes depend only on `base_txt`, so results
    # agree for all three witnesses and marked text checking `in full`,
    # whose repeated traversal cost 6–8 % of `tex.py`
    # in DN 1 and DN 34.
    if _LOOSE['base'] != base_txt:
        _LOOSE['base'], _LOOSE['r'] = base_txt, {}
    loose: dict = _LOOSE['r']

    out, i = [], 0
    while i < len(words):
        unido = None
        for n in (3, 2):
            if i + n > len(words):
                continue
            joined = ''.join(words[i:i + n])
            if BOTH_DIVISIONS and ' '.join(words[i:i + n]) in ngrams:
                # the base also writes this sequence separately: without position, its
                # intended division is unknown; joining invented disagreement
                # (Mil 3.1.1: `na hi` versus `nahi`, both in base; 2026-10-31)
                break
            if joined in forms:
                unido = joined
                break
            eq = forms_s.get(canonical_sandhi(joined))   # same sequence, different junction
            if eq:
                unido = eq
                break
            if n == 2:
                # Phase 2's three junctions exclude vowel elision,
                # which lacks measured evidence; they are vowel fusion,
                # niggahīta before a vowel, and doubled consonants.
                # Only TWO words, never three: phase 0 found
                # no real three-word case.
                eq = _join_phonological(words[i], words[i + 1])
                if eq:
                    unido = eq
                    break
        if unido:                                   # witness split: join
            out.append(_wjoin(words[i:i + n], unido))
            report['divisiones unidas'] = report.get('divisiones unidas', 0) + 1
            i += n
        elif words[i] in separa and words[i] not in forms:
            out.extend(_wsplit(separa[words[i]], words[i]))   # witness joined: split
            report['divisiones unidas'] = report.get('divisiones unidas', 0) + 1
            i += 1
        elif words[i] not in forms and \
                split_s.get(canonical_sandhi(words[i])):
            out.extend(_wsplit(split_s[canonical_sandhi(words[i])], words[i]))
            report['junturas de sandhi'] = report.get('junturas de sandhi', 0) + 1
            i += 1
        else:
            # printed-elision joins preserve PTS letters: sandhi splitting would restore an
            # unprinted vowel (`kho ’haṃ` → `khohaṃ` → `kho ahaṃ`, DN 24)
            suelto = '' if words[i] in elididas else loose.get(words[i])
            if suelto is None:
                suelto = _by_sandhi(words[i], forms, ngrams) or ''
                loose[words[i]] = suelto
            if suelto:
                out.extend(_wsplit(suelto, words[i]))
                report['junturas de sandhi'] = report.get('junturas de sandhi', 0) + 1
            else:
                out.append(words[i])
            i += 1
    return Text(out)


_PROPOSALS: dict = {}


def _by_sandhi(word: str, forms: set, ngrams: set) -> Optional[str]:
    """Reverse a sandhi junction only when reconstructing base text.

    `sandhisplitter` proposes decompositions with probabilities. Inspect
    its best candidates rather than trusting the first; **accept only
    a sequence already written by the base**. This fallback cannot invent
    text; at worst it finds nothing. It recovers what literal joining
    misses: `evambhante` is not concatenated `evaṃbhante`, since the nasal
    assimilates at the junction.
    """
    if _sandhi is None or word in forms or len(word) < 6:
        return None
    if _motor_sandhi is None:
        return None
    # Engine proposals depend only on the word: query once per process
    # (2026-11-01; in DN 1, Dhs I.2 and Ja 547, one in four queries repeated a word).
    # Decisions about base n-grams remain unit-specific.
    word = str(word)            # the engine is external: plain text, never a `Word`
    candidates = _PROPOSALS.get(word)
    if candidates is None:
        try:
            proposals = _sandhi_rank(word, k=SANDHI_CANDIDATES)
        except Exception:
            return None
        # kept as what is used of them (2026-11-24): the proposals of two parts or more,
        # joined, in the engine's order, in one string separated by newlines — the probability
        # and the one-part proposals were never read. The full proposals took ~2.4 KB a word
        # (70 MB after 300 units, measured)
        candidates = '\n'.join(' '.join(parts) for parts, _ in proposals if len(parts) >= 2)
        # bounded like `_FOR_COLLATION` (2026-11-24): it grew with every unit a worker
        # collated (29,672 words after 300 units, measured); emptied, it only asks again
        if len(_PROPOSALS) > 50000:
            _PROPOSALS.clear()
        _PROPOSALS[word] = candidates
    if candidates:
        for candidate in candidates.split('\n'):
            if candidate in ngrams:
                return candidate
    return None


# ------------------------------------------------------ anchor-based trimming
ANCHOR_MARGIN = 20       # word margin on either side of the anchored span






#: **Trim by unique bigrams too, with a margin that shrinks near the edge**
#: (PLAN-concordancia-con-la-base.md, «la causa en el cotejo», 2026-11-24). Where the
#: witness page carries a neighbouring unit with nearly the same text (SN 38.1 / 38.2,
#: SN 55.47 / 55.48, Vin V.118 / V.119) single words are rarely unique in the window,
#: the few anchors cluster far from the unit's edges and the extrapolated edge plus a
#: fixed 20-word margin leaves the neighbour's text inside; where the witness abridges
#: its own unit, the aligner then reads the base against the neighbour (notes in the
#: wrong repetition). Unique bigrams (`_ngram_anchors`) anchor the edges themselves,
#: and the margin is no wider than half the stretch extrapolated, plus two words.
TRIM_BY_NGRAMS = False   # under measurement (2026-11-24); see PLAN-concordancia-con-la-base.md


#: **A neighbour's formula at the window's head** (2026-12-07). Vinaya units often end in the
#: formula the previous unit ended in («dhammakamme dhammakammasaññā … āpatti dukkaṭassa»);
#: the page window opens on that previous ending, the formula's words are unique in both
#: texts, and the anchor chain takes them: Vin III.12 kept Eᵉ words 0–139 (III.11's end)
#: and lost its own text, which starts near word 120 (61 of 66 notes with Eᵉ silent);
#: VII.21 and IV.97 the same. The unit's own text then forms a SECOND chain among the
#: unique pairs the first left out, starting earlier in the base and after the first's end in
#: the witness: when it is as long as half the first (at least `TRIM_CROSS_MIN`), it is the
#: unit's.
#: OFF (2026-12-07, Jorge: «esos casos bordes debes tratarlo como excepciones»): measured on
#: the corpus it changed 9 windows: right in Vin VII.21, III.12, SN 38.3, 24.10; mixed in
#: SN 25.2, AN 4.165, Vin IV.20; worse in Vv 59, Thag 1.100. The right ones are entries of
#: `WINDOW_EXCEPTIONS`.
TRIM_CROSSED_CHAIN = False
TRIM_CROSS_MIN = 5


def _own_chain(base: list, test: list, chain: list) -> list:
    """`chain`, or the crossing chain of the unit's own text (`TRIM_CROSSED_CHAIN`)."""
    if not TRIM_CROSSED_CHAIN or not chain:
        return chain
    taken = set(chain)
    rest = sorted(q for q in _unique_pairs(base, test, 1) if q not in taken)
    other = _increasing(rest)
    if len(other) >= max(TRIM_CROSS_MIN, len(chain) / 2) \
            and other[0][0] < chain[0][0] and other[0][1] > chain[-1][1]:
        return other
    return chain


#: **The unit's own edge is not cut** (2026-12-27). Sᵉ and Kᵉ come by their lines, already bounded.
#: Where the text opens (closes) with the base's first (last) words and the anchors cut it further
#: in, they had taken a neighbour's copy of the formula, or the unit's own second one: SN 46.77-88
#: lost its first sutta and told «bojjhaṅge bhāvento → bojjhaṅgā bhāvetabbā». The edge stays if
#: `OWN_EDGE_LEAST` of `OWN_EDGE_WORDS` words are there, up to `OWN_EDGE_SKIP` of either side (a
#: title) before them, what the cut left does not have them too, and the text pairs with the base
#: `OWN_EDGE_GAIN` words better. 8 units of 6,950 change. `False`: as before.
OWN_EDGE = True
OWN_EDGE_WORDS = 10
OWN_EDGE_LEAST = 9
OWN_EDGE_SKIP = 5
OWN_EDGE_GAIN = 5.0


def _has_edge(base: list, witness: list) -> bool:
    """Does the witness open with the base's first words? Both by `_spelling`."""
    n = OWN_EDGE_WORDS
    for s in range(min(OWN_EDGE_SKIP, len(base) - n + 1)):
        for q in range(min(OWN_EDGE_SKIP, len(witness) - n + 1)):
            if sum(x == y for x, y in zip(base[s:s + n], witness[q:q + n])) >= OWN_EDGE_LEAST:
                return True
    return False


def _own_edges(base_txt: str, whole: str, cut: str) -> str:
    """`cut`, a stretch of `whole`, with the edge of `whole` where that is the unit's (`OWN_EDGE`)."""
    words, kept = whole.split(), cut.split()
    over = len(words) - len(kept)
    if over <= 0 or not kept:
        return cut
    placed = [(str(w), origin_of(w)) for w in words]        # a formula has copies: its own place
    mine = [(str(w), origin_of(w)) for w in kept]
    start = next((k for k in range(over + 1) if placed[k:k + len(mine)] == mine), None)
    if start is None:
        return cut
    end = start + len(kept)
    base = [_spelling(str(w)) for w in base_txt.split()]
    form = [_spelling(str(w)) for w in words]
    lo, hi = start, end
    if start and _has_edge(base, form) and not _has_edge(base, form[start:end]):
        lo = 0
    if end < len(form) and _has_edge(base[::-1], form[::-1]) \
            and not _has_edge(base[::-1], form[start:end][::-1]):
        hi = len(form)
    if (lo, hi) == (start, end) or len(base) * (hi - lo) > PAIRED_CELLS:
        return cut

    def won(side):
        return _pairs_worth(_spelled_paired(base, side), base, side, (0, 0), (len(base), len(side)))
    return Text(words[lo:hi]) if won(form[lo:hi]) - won(form[start:end]) >= OWN_EDGE_GAIN else cut


def trim_window(base_txt: str, txt_witness: str) -> str:
    """`_trim_window`, without cutting the unit's own edges."""
    cut = _trim_window(base_txt, txt_witness)
    return _own_edges(base_txt, txt_witness, cut) if OWN_EDGE else cut


def _trim_window(base_txt: str, txt_witness: str) -> str:
    if TRIM_CROSSED_CHAIN and not TRIM_BY_NGRAMS:
        base, test = base_txt.split(), txt_witness.split()
        chain = anchors(base, test)
        own = _own_chain(base, test, chain)
        if own is not chain:
            (b0, w0), (b1, w1) = own[0], own[-1]
            desde = max(0, w0 - b0 - ANCHOR_MARGIN)
            hasta = min(len(test), w1 + (len(base) - b1) + ANCHOR_MARGIN)
            return Text(test[desde:hasta])
    if TRIM_BY_NGRAMS:
        return trim_window_ngrams(base_txt, txt_witness)
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.trim_window(base_txt, txt_witness, ANCHOR_MARGIN, Text)
    return trim_window_py(base_txt, txt_witness)


#: **Automatic bounds** (docs/PLAN-alineador-de-limites.md; Jorge, 2026-12-12: «la tabla no
#: siempre apunta al lugar exacto del texto para alinear… el alineador automático arregla esto en
#: vivo, sabiendo donde apuntar, dando exactitud»). In place of the fixed `ANCHOR_MARGIN`, each
#: edge of the witness text is where the base's first (last) words align best by letters around
#: the anchors (`alignment.bounds`, in C in `accelerators.bounds_fast`), moved by the edition's
#: own titles and colophons (`AUTO_BOUNDS_LAYOUT`); a rejected alignment keeps today's edge.
#: Phase 0 (2026-12-12, 626 units): 0 of 613 Eᵉ texts and 0 of 601 Cᵉ texts had both edges exact.
#: On since 2026-12-22 (Jorge: «si»), measured on the whole corpus (docs/PLAN-localizacion.md,
#: phase 3): edges within three words, start 86.8 % (Eᵉ) and 87.7 % (Cᵉ), end 82.6 % and 84.3 %,
#: from 21.3, 35.2, 36.6 and 60.5 %. The published XML is of before.
#: `False`: `trim_window`, as before.
AUTO_BOUNDS = True
#: the editions cited by page, whose window holds the neighbouring units; Sᵉ and Kᵉ come by the
#: table's lines, already bounded: trimmed inwards they only lose their own words (SN 11.2, Kᵉ:
#: «dutiyaṃ susimasuttaṃ ekaṃ samayaṃ bhagavā», where the VRI abbreviates the opening)
AUTO_BOUNDS_FOR = ('pts', 'bjt')
AUTO_BOUNDS_LAYOUT = True


@functools.lru_cache(maxsize=64)
def _neighbour_words(uid: str, step: int) -> tuple:
    """The base words (`_for_collation`) of the unit `step` places from `uid` in the table, or
    `()`: the neighbour whose text the automatic bounds look for in the witness."""
    if not uid:
        return ()
    units = _units()
    try:
        i = locate(units, uid) + step
    except Exception:
        return ()
    if not 0 <= i < len(units):
        return ()
    try:
        t = complete_vri_text(units, i)
    except Exception:
        return ()
    return tuple(_for_collation(t or '').split())


#: **The next unit's heading at the end of today's recorte** (2026-12-12, Jorge: «implementa las
#: dos como regla general»): with `AUTO_BOUNDS` off the window still ends on the heading of the
#: rule after (Vin III.34, Eᵉ: «…ādikammikāyā ti. PĀCITTIYA, IX.»), read against the VRI's
#: closing «aṭṭhamasikkhāpadaṃ»: «Eᵉ pācittiya». After the first anchor on the base's last
#: `bounds.EDGE_WORDS` words, the first word the edition lays out as a title ends the recorte,
#: unless it is the base's own title or, by letters (within `OWN_CLOSING_RATE`, alone or with the next
#: word), one of the base's last words: the edition's own closing in another form.
TRIM_TRAILING_TITLES = True
#: **Where the cut is not made** (Jorge, 2026-12-12: «arregla los empeoramientos, de manera
#: individual y excepcional en el código, aunque sea hardcoded»): units and editions where cutting
#: the recorte at a title, right in itself, moves CollateX's alignment of another edition for the
#: worse. Each was measured against the collation before the cut.
TRAILING_TITLE_EXCEPTIONS = {
    # cutting Cᵉ's next nipāta joins «kāpilānī] Eᵉ kapilānī» (published) and «therī] Eᵉ om.» into
    # one reading set aside by its score
    ('Thig 4.1', 'Ce'),
    # cutting Sᵉ's «dasamasaṅghādisesaṃ…» sets Sᵉ, Kᵉ, Cᵉ «khittacittānaṃ» against the VRI's
    # closing «ādikammikānanti navamasaṅghādisesasikkhāpadaṃ»
    ('Vin III.13', 'Se'),
}
#: edits per letter under which a title is the base's closing in another form: «pañcamo vaggo»
#: (0.08), «cullakuṇālavaggo» (0.06); not the next rule's, «navamasikkhāpadaṃ» against
#: «aṭṭhamasikkhāpadaṃ» (0.22)
OWN_CLOSING_RATE = 0.15


def _next_title(word, title: str) -> bool:
    """Whether the edition's `word`, ending as a title does, is the next unit's `title` in another
    form: the one whole inside the other, at least 8 letters and 60 % of the longer (SN 54.6, Cᵉ:
    «kappinasuttaṃ» for «mahākappinasuttaṃ»), or the same beginning over 80 % of the shorter."""
    from foureditions.alignment import bounds as _bounds
    from foureditions.sources.layout_kinds import _HEADING_WORD
    if not _HEADING_WORD.search(str(word)):
        return False                    # not a title's ending (Vin VII.50, Sᵉ: «saddhivihārikena»)
    a, b = _bounds.letters(word), _bounds.letters(title)
    short, long_ = sorted((a, b), key=len)
    if not short:
        return False
    if short in long_ and len(short) >= 8 and len(short) >= .6 * len(long_):
        return True                     # «kappinasuttaṃ» in «mahākappinasuttaṃ»; not «sikkhāpadaṃ»
    n = 0
    while n < len(short) and a[n] == b[n]:
        n += 1
    return n >= .8 * len(short)         # not «kammantikathā» / «kammakathā», «padumavaggo» / «padumajātakaṃ»


def _trailing_titles(base_txt: str, t: str, e: str, uid: str = None) -> str:
    from foureditions.alignment import bounds as _bounds
    from foureditions.sources.layout_kinds import TITLE
    if (uid, SIGLUM[e]) in TRAILING_TITLE_EXCEPTIONS:
        return t
    base, test = base_txt.split(), t.split()
    if not base or not test:
        return t
    tail = [_bounds.letters(x) for x in base[-_bounds.EDGE_WORDS:]]
    own = _bounds.letters(base[0])
    moorings = anchors(base, test)
    if len(moorings) < 2:
        return t
    # the next unit's own title, printed by the edition after the unit has begun, ends it, with
    # or without anchors at the end (SN 54.6, Cᵉ: the BJT abridges the close, then
    # «kappinasuttaṃ»)
    nxt = _neighbour_words(uid, 1) if uid else ()
    cut = len(test)
    if nxt:
        w0 = moorings[0][1]
        for c in range(w0 + 1, len(test)):
            if _bounds.kind_of(test[c], SIGLUM[e]) == TITLE and _next_title(test[c], nxt[0]):
                cut = c
                break
    # from the first anchor on the base's last words: a later one may lie in the next unit, on a
    # formula it repeats (SN 54.6, Cᵉ: «pallaṅkaṃ ābhujitvā ujuṃ kāyaṃ» of the Kappinasutta)
    near_end = [w for bb, w in moorings if bb >= len(base) - _bounds.EDGE_WORDS]
    if not near_end:                    # no anchor at the unit's end (AN 10.130, Cᵉ)
        return Text(test[:cut]) if cut < len(test) else t
    last_b = max(bb for bb, _ in moorings if bb >= len(base) - _bounds.EDGE_WORDS)
    w1 = min(w for bb, w in moorings if bb == last_b)     # the base's latest word (Vin V.47, Cᵉ)

    def near(a):
        return a and any(_bounds.distance(a, x) <= OWN_CLOSING_RATE * max(len(a), len(x))
                         for x in tail)

    def theirs(c):
        # the edition's own closing in another form, or split in two words (Kv I.38, Cᵉ:
        # «pañcamo vaggo» for «pañcamavaggo»; Ja 340, Sᵉ: «cullakuṇālavaggo»)
        a = _bounds.letters(test[c])
        two = a + (_bounds.letters(test[c + 1]) if c + 1 < len(test) else '')
        # ...or its second half (Kv I.125, Cᵉ: «aṭṭhārasamo vaggo»; Vv 37: «visālakkhī vimānaṃ»)
        half = (_bounds.letters(test[c - 1]) if c > 0 else '') + a
        return not (near(a) or near(two) or near(half) or a == own)
    for c in range(w1 + 1, cut):
        if _bounds.kind_of(test[c], SIGLUM[e]) == TITLE and theirs(c):
            cut = c                     # the earlier of the two cuts
            break
    return Text(test[:cut]) if cut < len(test) else t


def bounded(base_txt: str, t: str, e: str, report: dict = None, uid: str = None) -> str:
    """`trim_window` with the edges found by `alignment.bounds`."""
    from foureditions.alignment import bounds as _bounds
    base, test = base_txt.split(), t.split()
    moorings = anchors(base, test)
    if len(moorings) < 2:
        return t
    (b0, w0), (b1, w1) = moorings[0], moorings[-1]
    desde = max(0, w0 - b0 - ANCHOR_MARGIN)
    hasta = min(len(test), w1 + (len(base) - b1) + ANCHOR_MARGIN)
    known = {}

    def neighbour(step: int) -> list:
        if step not in known:
            known[step] = list(_neighbour_words(uid, step))
        return known[step]
    s, how_s = _bounds.start_of(base, test, b0, w0, neighbour(-1))
    f, how_f = _bounds.end_of(base, test, b1, w1, neighbour(1))
    if report is not None:
        for edge, how in (('comienzo', how_s), ('final', how_f)):
            key = f'límites automáticos|{SIGLUM[e]}|{edge}|{how}'
            report[key] = report.get(key, 0) + 1
    if s is None:
        # an opening the edition abbreviates: its own title, printed before the first anchor,
        # is where it starts; else only a mark of its layout moves the edge
        own = _bounds.own_title_at(test, desde, w0, SIGLUM[e], base[0] if base else '')
        s = own if own is not None else _bounds.layout_edge(test, w0, desde, SIGLUM[e])
    elif how_s != 'tras la unidad anterior' and s > desde:
        # without the neighbour's text, only a mark of the edition's layout moves an edge
        s = _bounds.layout_edge(test, s, desde, SIGLUM[e])
    f = hasta if f is None else f
    if how_f != 'tras la unidad anterior' and f < hasta:
        f = _bounds.layout_end(test, f, hasta, SIGLUM[e])
    # no edge takes text of the unit's own away: there today's recorte stays (`bounds.takes_own`)
    s = _bounds.opening_back(base, test, s)
    held = []
    if desde < s < f and _bounds.takes_own(base, test[desde:s], test[s:f], neighbour, -1):
        s = desde
        held.append('comienzo')
    if s < f < hasta and not _opens_next(test[f], SIGLUM[e], neighbour(1)) \
            and _bounds.takes_own(base, test[f:hasta], test[s:f], neighbour, 1):
        f = hasta
        held.append('final')
    # an anchor in a neighbouring unit stretches the unit over it: the neighbour inside
    s0 = _bounds.inner_start(base, test, s, f, neighbour(-1))
    if s0 is not None and _bounds.takes_own(base, test[s:s0], test[s0:f], neighbour, -1):
        s0 = None
        held.append('comienzo, unidad anterior dentro')
    if s0 is not None:
        s = s0
        how_s = 'unidad anterior dentro'
    f0 = _bounds.inner_end(base, test, s, f, neighbour(1), SIGLUM[e])
    if f0 is not None and _bounds.takes_own(base, test[f0:f], test[s:f0], neighbour, 1):
        f0 = None
        held.append('final, unidad siguiente dentro')
    if report is not None:
        for what in held:
            key = f'límites automáticos|{SIGLUM[e]}|{what}|texto propio, no se corta'
            report[key] = report.get(key, 0) + 1
    if f0 is not None:
        f = f0
        how_f = 'unidad siguiente dentro'
    if report is not None:
        for edge, how in (('comienzo', how_s), ('final', how_f)):
            if how.endswith('dentro'):
                key = f'límites automáticos|{SIGLUM[e]}|{edge}|{how}'
                report[key] = report.get(key, 0) + 1
    if AUTO_BOUNDS_LAYOUT:
        s, f = _bounds.by_layout(test, s, f, SIGLUM[e], max(w0, s), min(w1, f - 1),
                                 base[0] if base else '',
                                 base[:_bounds.EDGE_WORDS], base[-_bounds.EDGE_WORDS:],
                                 before=neighbour(-1),
                                 after=neighbour(1))
        s = _bounds.own_title_start(test, s, w0, SIGLUM[e], base[0] if base else '', base[1:])
        s = _bounds.past_vagga(test, s, max(w0, s), SIGLUM[e], base[0] if base else '', neighbour(-1))
    s, f, how_x = _bounds.by_exception(test, s, f, uid, SIGLUM[e])
    if how_x and report is not None:
        key = f'límites: excepción {how_x}|{uid}|{SIGLUM[e]}'
        report[key] = report.get(key, 0) + 1
    if AUTO_BOUNDS_LAYOUT:
        f = _bounds.before_next(test, s, f, w1, base, neighbour(1), SIGLUM[e])
    if f <= s:
        return Text(test[desde:hasta])
    return Text(test[s:f])


#: **The edges looked at again** (`alignment.bounds_settle`; Jorge, 2026-12-22: «si», to the
#: corrections of the review of the notes that change, research/precision/
#: auto_bounds_revision_filologica.md): the unit from its own title to the next one where the
#: edition heads every sutta, nothing of the unit before ahead of the text, nothing after the
#: unit's own «samattaṃ» in the Apadāna. `False`: the edges as `bounded` and the titles leave them.
AUTO_BOUNDS_SETTLE = True


def _settled(base_txt: str, t: str, trimmed: str, siglum: str, uid: str, report: dict = None) -> str:
    """`trimmed`, a stretch of the window `t`, with its edges after `bounds_settle.settle`."""
    from foureditions.alignment import bounds_settle as _settle
    test, kept = t.split(), trimmed.split()
    if not kept or not uid:
        return trimmed
    s = next((i for i in range(len(test) - len(kept) + 1)
              if test[i] is kept[0] and test[i + len(kept) - 1] is kept[-1]), None)
    if s is None:                       # not a stretch of the window: nothing to look at
        return trimmed
    a, z, said = _settle.settle(base_txt.split(), test, s, s + len(kept), siglum, uid,
                                lambda k: _neighbour_words(uid, k))
    if report is not None:
        for rule in said:
            key = f'límites automáticos|{siglum}|repaso|{rule}'
            report[key] = report.get(key, 0) + 1
    return Text(test[a:z]) if said else trimmed


def _opens_next(word, siglum: str, after) -> bool:
    """Whether the edition prints `word` as the title of the next unit (`after`, its base words):
    what follows is that unit's, whatever it repeats (SN 24.10, Cᵉ)."""
    from foureditions.alignment import bounds as _bounds
    from foureditions.sources.layout_kinds import TITLE
    return bool(after) and _bounds.kind_of(word, siglum) == TITLE and _next_title(word, after[0])


def _titled_past_own(base_txt: str, whole: str, titled: str, siglum: str, uid: str) -> str:
    """`titled`, or as much more of `whole` as the titles it was cut at are the unit's own, not the
    next one's (Thag 1.68, Eᵉ: «ekuddāniyo thero»), up to the first that is not."""
    from foureditions.alignment import bounds as _bounds
    from foureditions.sources.layout_kinds import TITLE
    test, base, after = whole.split(), base_txt.split(), _neighbour_words(uid, 1)
    n = cut = len(titled.split())
    while base and n < len(test):
        past = _bounds.own_closing(test, n, siglum, base[-_bounds.EDGE_WORDS:], after) \
            or _bounds.own_title_run(test, n, siglum, base[0], after)
        if past is None:
            break
        n = cut = past
        # the next unit's first words, where the edition prints it no title (Vv 39, Cᵉ)
        if n < len(test) and any(_bounds.like_title(test[n], x) for x in after[:3]):
            break
        while n < len(test) and _bounds.kind_of(test[n], siglum) != TITLE:
            n += 1
        cut = n
    return Text(test[:cut]) if cut > len(titled.split()) else titled


def _title_takes_own(base_txt: str, whole: str, titled: str, siglum: str, uid: str,
                     report: dict = None) -> bool:
    """Whether the cut at a title (`_trailing_titles`) takes the unit's own text from what
    `bounded` left: in a window of like suttas the anchors, and the title after them, can be
    those of one before (SN 45.69, Eᵉ: cut at the heading of SN 45.68)."""
    from foureditions.alignment import bounds as _bounds
    test, n = whole.split(), len(titled.split())
    if n >= len(test) or _opens_next(test[n], siglum, _neighbour_words(uid, 1)) \
            or not _bounds.takes_own(base_txt.split(), test[n:], test[:n],
                                     lambda k: _neighbour_words(uid, k), 1):
        return False
    if report is not None:
        key = f'límites automáticos|{siglum}|título al final|texto propio, no se corta'
        report[key] = report.get(key, 0) + 1
    return True


def trim_window_py(base_txt: str, txt_witness: str) -> str:
    """Retain only the witness span corresponding to the base.

    Page-cited Eᵉ/Cᵉ windows contain neighboring units before and after the
    target. Former minimum-to-maximum coverage retained them: a single
    distant anchor stretched coverage across the window. Extra text can
    align inside the unit and appear as a reading: AN 3.65 Eᵉ "read" the
    next sutta's opening in twenty- and forty-word fragments; Cᵉ accumulated
    131 "omissions" caused solely by its window.

    Derive boundaries from anchors: if the first corresponds to base word
    `b0`, retain that many preceding witness words, and analogously after
    the last. Allow `ANCHOR_MARGIN` because editions express the same text
    with differing word counts.

    **Require at least two anchors to trim**. Extra text is already
    discarded by collation, which records only where the base reads;
    blind trimming would invent omissions, the defect this repairs.
    """
    base, test = base_txt.split(), txt_witness.split()
    moorings = anchors(base, test)
    if len(moorings) < 2:
        return txt_witness
    (b0, w0), (b1, w1) = moorings[0], moorings[-1]
    desde = max(0, w0 - b0 - ANCHOR_MARGIN)
    hasta = min(len(test), w1 + (len(base) - b1) + ANCHOR_MARGIN)
    return Text(test[desde:hasta])


#: **A window with fewer than two anchors** (docs/PLAN-localizacion.md, phase 2): `trim_window`
#: leaves it whole, neighbouring units included (Vin IV.103, Vin V.41, Eᵉ: three units for one).
#: It is cut where the base's first and last words are found by letters in the whole window
#: (`_first_by_letters`), `UNANCHORED_MARGIN` kept on each side; with one edge not found, or less
#: than `UNANCHORED_SPAN` of the unit between them, it stays whole. And an edge is cut only where
#: the neighbour is found beside it (`_begins_at`): an ending the edition words otherwise is
#: taken for a like one before it (SN 22.147, Cᵉ; SN 22.148, Eᵉ). Nor where three
#: words of the base are only in what would go (`_only_there`): Vin VI.88, Cᵉ, and Vin V.43, Eᵉ,
#: open as the neighbour does, and their own text was after the cut. It gives up some 30 good cuts.
#: Unique word pairs (`_ngram_anchors`) were tried first and lost the unit's own text: with so
#: few, two together in a neighbour carry the cut there (SN 24.3, Cᵉ; SN 22.134, SN 34.11, Eᵉ).
#: `False`: the window whole, as before.
TRIM_UNANCHORED = False
#: the editions cited by page; Sᵉ and Kᵉ come by lines, already bounded
TRIM_UNANCHORED_FOR = ('pts', 'bjt')
#: edits per letter under which the base's edge words are taken as found in the window: 93 % of
#: the units' own edges, 0.6 % of another book's, nearly all openings the books share
UNANCHORED_COST = 0.25
#: least share of the base's words between the two edges found: below it the closing formula was
#: found inside a unit the edition abridges (SN 51.9, Vin IV.140, Eᵉ)
UNANCHORED_SPAN = 0.6
#: words kept on each side of the edges found. Not `ANCHOR_MARGIN`: with 20 the neighbour's words
#: left in the unit's last row fall short of `EDGE_SURPLUS` times a three-word lemma, are not taken
#: as surplus, and the edition's own last word goes with them (AN 3.19, SN 46.18, Eᵉ; AN 6.79, Cᵉ)
UNANCHORED_MARGIN = 40


def _by_letters(words, test: list, lo: int, hi: int, guess: int) -> tuple:
    """`(rate, word)`: where the first words of `words`, up to `bounds.SKIP` of them left out,
    align best in `test[lo:hi]`; `(1.0, None)` with nothing to align."""
    from foureditions.alignment import bounds as _bounds
    k = min(_bounds.EDGE_WORDS, max(1, len(words) // 2))
    tries = []
    for skip in range(0, min(_bounds.SKIP, k - 3) + 1) if k > 3 else (0,):
        rate, first, _ = _bounds._match(list(words[skip:k]), test, lo, hi, guess)
        if first is not None:
            tries.append((rate, skip, first))
    if not tries:
        return 1.0, None
    rate, _, first = _bounds.fewest(tries)
    return rate, first


def _first_by_letters(words: list, test: list) -> Optional[int]:
    """The first witness word where the base's first words (`words`) may begin, or None.

    The earliest of the places that match, not the best: a window with few unique words holds
    units nearly alike, and the best match can be the neighbour's (AN 4.17, Cᵉ: 4.19 repeats it
    whole). What lies before the earliest is in no case the unit's."""
    hi, found = len(test), None
    while hi > 0:
        rate, first = _by_letters(words, test, 0, hi, 0)
        if first is None or rate > UNANCHORED_COST:
            break
        found = hi = first
    return found


def _begins_at(words: tuple, test: list, at: int) -> bool:
    """Whether the neighbour whose first words are `words` begins in `test` at `at`, or up to
    `bounds.MAX_GAP` words after it (a title, a closing number)."""
    from foureditions.alignment import bounds as _bounds
    rate, first = _by_letters(words, test, max(0, at - 3),
                              min(len(test), at + _bounds.MAX_GAP + _bounds.EDGE_WORDS), at)
    return first is not None and rate <= UNANCHORED_COST and first - at <= _bounds.MAX_GAP


def _only_there(base: list, gone: list, kept: list) -> bool:
    """Whether three words running of the base are in `gone` and not in `kept`."""
    three = lambda words: set(zip(words, words[1:], words[2:]))
    return bool((three(base) & three(gone)) - three(kept))


def _unanchored(base_txt: str, t: str, report: dict, siglum: str, uid: str = None) -> str:
    """`t` cut around the unit when it has fewer than two anchors (`TRIM_UNANCHORED`) and both
    edges are found; an edge is cut only where the neighbour is found beside it. Else `t`."""
    base, test = base_txt.split(), t.split()
    if not base or not test or len(anchors(base, test)) >= 2:
        return t
    first = _first_by_letters(base, test)
    test_r = [w[::-1] for w in test[::-1]]
    last = _first_by_letters([w[::-1] for w in base[::-1]], test_r)
    if first is None or last is None:
        return t
    last = len(test) - last                                     # exclusive
    if last - first < UNANCHORED_SPAN * len(base):
        return t
    start, end = max(0, first - UNANCHORED_MARGIN), min(len(test), last + UNANCHORED_MARGIN)
    if start and not _begins_at([w[::-1] for w in _neighbour_words(uid, -1)[::-1]], test_r,
                                len(test) - first):
        start = 0
    if end < len(test) and not _begins_at(_neighbour_words(uid, 1), test, last):
        end = len(test)
    kept = test[start:end]
    start = 0 if _only_there(base, test[:start], kept) else start
    end = len(test) if _only_there(base, test[end:], kept) else end
    if start == 0 and end == len(test):
        return t
    report.setdefault('ventanas sin anclas recortadas', {})[siglum] = [start, len(test) - end]
    return Text(test[start:end])


#: **A kept text far longer than the unit** (`report['texto retenido muy mayor que la base']`,
#: siglum → words kept, words of the base): more than twice the base and `ANCHOR_MARGIN` words
#: on each side. A notice for whoever measures; it changes no note.
OVERLONG_TIMES = 2


def _overlong(base_txt: str, trimmed: str, siglum: str, report: dict) -> None:
    n, m = len(base_txt.split()), len(trimmed.split())
    if m > OVERLONG_TIMES * n + 2 * ANCHOR_MARGIN:
        report.setdefault('texto retenido muy mayor que la base', {})[siglum] = [m, n]


def _unique_pairs(base: list, test: list, n: int) -> set:
    """Every `(base index, witness index)` of an n-gram that occurs once in
    each, before any chain is taken (`anchors` and `_ngram_anchors` return
    only their increasing chain)."""
    import collections as _c
    ga = [' '.join(base[i:i + n]) for i in range(len(base) - n + 1)]
    gb = [' '.join(test[i:i + n]) for i in range(len(test) - n + 1)]
    ca, cb = _c.Counter(ga), _c.Counter(gb)
    where = {g: i for i, g in enumerate(ga) if ca[g] == 1}
    return {(where[g], j) for j, g in enumerate(gb) if cb[g] == 1 and g in where}


#: The end edge fixed the same way moved Cᵉ's end in Dhs I.2 and Vin I.33 (bench,
#: 2026-11-24: Cᵉ read against the previous items of a repeated list): off.
TRIM_END_EDGE = False
TRIM_EDGE = 0.25    # share of the base, at each end, where an anchor fixes that edge


def trim_window_ngrams(base_txt: str, txt_witness: str) -> str:
    """`trim_window` with unique words and unique bigrams as anchors
    (`TRIM_BY_NGRAMS`). An anchor in the base's first (last) `TRIM_EDGE` fixes
    the start (end): the anchors beyond it are dropped before the increasing
    chain is taken, so that a neighbouring unit written in full, which shares
    more words with the base than the witness's own abridged unit (SN 38.1
    against 38.2), cannot carry the chain. An edge anchor needs two more pairs
    on its diagonal within 30 words (`run`). The margin past an edge is no wider
    than half the stretch extrapolated, plus two words."""
    base, test = base_txt.split(), txt_witness.split()
    pairs = sorted(_unique_pairs(base, test, 1) | _unique_pairs(base, test, 2))
    if not pairs:
        return txt_witness
    n = len(base)
    first = [q for q in pairs if q[0] <= TRIM_EDGE * n]
    last = [q for q in pairs if q[0] >= (1 - TRIM_EDGE) * n - 1]
    def run(q, sign):
        # a supported anchor: two more pairs within 30 base words on its inner
        # side, on the same diagonal (±5): a lone unique bigram can be chance
        d = q[1] - q[0]
        return sum(1 for r in pairs if r is not q and 0 < sign * (r[0] - q[0]) <= 30
                   and abs((r[1] - r[0]) - d) <= 5) >= 2
    s0 = next((q for q in first if run(q, 1)), None)
    e0 = next((q for q in reversed(last) if run(q, -1)), None) if TRIM_END_EDGE else None
    if s0 and e0 and s0[1] > e0[1]:
        s0 = e0 = None
    keep = [q for q in pairs if (not s0 or q[1] >= s0[1]) and (not e0 or q[1] <= e0[1])]
    chain = _increasing(keep)
    if s0 and (not chain or chain[0] != s0) and (not chain or (s0[0] < chain[0][0] and s0[1] < chain[0][1])):
        chain = [s0] + list(chain)
    if e0 and (not chain or chain[-1] != e0) and (not chain or (e0[0] > chain[-1][0] and e0[1] > chain[-1][1])):
        chain = list(chain) + [e0]
    if len(chain) < 2:
        return txt_witness
    (b0, w0), (b1, w1) = chain[0], chain[-1]
    tail = n - 1 - b1
    # the full margin: a narrower one (2 + b0 // 2) cut 23 words of MN 70's own
    # text on fabricated truth (2026-11-24), where the witness writes more words
    # than the base before the first anchor
    desde = max(0, w0 - b0 - ANCHOR_MARGIN)
    hasta = min(len(test), w1 + tail + 1 + (min(ANCHOR_MARGIN, 2 + tail // 2)
                                            if TRIM_END_EDGE else ANCHOR_MARGIN))
    return Text(test[desde:hasta])


# ------------------------------------------- word-by-word alignment
# Match edition words to locate in a witness
# the text occurring at a given base position.
#
# Two complementary ideas, neither requiring thresholds: unique n-grams
# establish correspondences despite displacement; between anchors,
# a two-pointer traversal follows short spans
# without cumulative drift.
LOOK = 40                 # lookahead words for resynchronization








WORDS_PER_BLOCK = 400   # minimum word count making splitting worthwhile


#: **Largest collated span** (Jorge, 2026-11-01). Measured that day: Paṭṭh I.3's
#: 13,000-word span can be collated (~10 min, 2.8 GB with the Python cube);
#: unanchored Yamaka spans of 14,443, 44,211 and 52,966 words exceed aligner-table
#: capacity, which grows with the base×witness product. This cap excludes those
#: three —Jorge chose error status for them—, preserving previous collations:
#: a choice based on these figures, not a memory measurement.
BLOCK_LIMIT = 14000


class TooBigBlock(Exception):
    """An unanchored span exceeds `BLOCK_LIMIT`: report that the unit is not collated."""


class _Uncollated(str):
    """A witness fragment left uncollated within a span: empty for collation,
    but retaining skipped words (`skipped`) so later witness positions
    —marks, pages, braces— remain correct."""
    skipped = 0


#: **An anchor that long passages contradict** (2026-12-27). A cut falls on a word found once in the
#: base and once in the witness; in a text of formulas that word may be a title printed in another
#: section. Yam I.7: the VRI names «anusayavāra» at its word 4,665 and the Mahāsaṅgīti at its word
#: 69, and from there on each question was collated with that of another section («anuseti» for
#: «nānuseti»: 230 false notes). Passages of `CROSSED_NGRAM` words found once in each text tell it:
#: that word crosses 1,882 of them. A word is not an anchor when it crosses more passages than there
#: are single words crossing the same ones (Vv 33: twenty things given, in a row, are right against
#: one repeated verse). `False`: every single word cuts, as before.
CROSSED_ANCHORS_OUT = True
CROSSED_NGRAM = 8
CROSSED_LEAST = 2

#: **A span of many words, cut by its own long passages** (2026-12-27). In a span of up to
#: `BLOCK_LIMIT` words CollateX lost the place by a paragraph where the witness writes out questions
#: the VRI joins (Yam II.5, Kᵉ, Sᵉ, Cᵉ: some 50 false notes). Over `LONG_SPAN` base words, the span of
#: one witness is cut inside the passages found once in each text, where those in a row at the same
#: distance add up to `LONG_PASSAGE` words: one cut every `WORDS_PER_BLOCK` words, and two around
#: each place where one text has over `LONG_SHIFT` words more. `0`: whole, as before.
LONG_SPAN = 8000
LONG_PASSAGE = 24
LONG_SHIFT = 20
LONG_INSIDE = 4           # words of the passage left on the other side of the cut


def _uncrossed(base: list, witness: list, pairs: list) -> list:
    """The anchors `pairs` without those that long passages contradict (`CROSSED_ANCHORS_OUT`)."""
    import bisect
    if not CROSSED_ANCHORS_OUT or not pairs:
        return pairs
    n = CROSSED_NGRAM
    passages = _ngram_anchors(base, witness, n)
    if len(passages) < CROSSED_LEAST:
        return pairs
    at_b, at_w = [a for a, _ in passages], [j for _, j in passages]     # both increase
    singles_b, singles_w = [b for b, _ in pairs], [w for _, w in pairs]
    out = []
    for b, w in pairs:
        # passages that end before the word in the base and after it in the witness, or the reverse
        b_end, w_end = bisect.bisect_right(at_b, b - n), bisect.bisect_right(at_w, w - n)
        b_next, w_next = bisect.bisect_right(at_b, b), bisect.bisect_right(at_w, w)
        lo, hi = (w_end, b_end) if b_end > w_end else (b_next, w_next)
        if hi - lo >= CROSSED_LEAST:
            a, j = passages[(lo + hi) // 2]
            k, q = bisect.bisect_left(singles_b, a), bisect.bisect_left(singles_w, j)
            if hi - lo > abs(k - q):
                continue
        out.append((b, w))
    return out


def _cut_by_passages(base_segment: str, siglum: str, text) -> list:
    """The span of one witness in the pieces its long passages allow (`LONG_SPAN`)."""
    base, words = base_segment.split(), text.split()
    n, groups = CROSSED_NGRAM, []               # passages in a row with the same shift: `[shift, [[start, end]…]]`
    for a, j in _ngram_anchors(base, words, n):
        if not groups or groups[-1][0] != j - a:
            groups.append([j - a, [[a, a + n]]])
        elif a <= groups[-1][1][-1][1]:
            groups[-1][1][-1][1] = a + n
        else:
            groups[-1][1].append([a, a + n])
    cuts, last, before = [], (0, 0), None
    for shift, passages in groups:
        if sum(end - start for start, end in passages) < LONG_PASSAGE:
            continue
        new = []
        if before and abs(shift - before[1]) > LONG_SHIFT:
            new = [(before[0] - LONG_INSIDE, before[1]), (passages[0][0] + LONG_INSIDE, shift)]
        new += [((start + end) // 2, shift) for start, end in passages]
        for k, (b, d) in enumerate(new):
            around = len(new) - k > len(passages)       # the two of a change of shift
            if b > last[0] and b + d > last[1] and (around or b - last[0] >= WORDS_PER_BLOCK):
                last = (b, b + d)
                cuts.append(last)
        before = (passages[-1][1], shift)
    out, b0, w0 = [], 0, 0
    for b, w in cuts + [(len(base), len(words))]:
        out.append((' '.join(base[b0:b]), {siglum: Text(words[w0:w])}))
        b0, w0 = b, w
    return out


def _long_spans_cut(chunks: list) -> list:
    """The spans of one witness, those over `LONG_SPAN` words cut by its long passages."""
    out = []
    for base_segment, segs in chunks:
        if LONG_SPAN and len(segs) == 1 and len(base_segment.split()) > LONG_SPAN:
            (siglum, text), = segs.items()
            if text and not isinstance(text, _Uncollated):
                out.extend(_cut_by_passages(base_segment, siglum, text))
                continue
        out.append((base_segment, segs))
    return out


def _set_aside_by_passages(chunks: list, siglum: str, text) -> list:
    """The spans of one witness; where the common table set it aside, its own long passages cut the
    stretch when every piece is of `LONG_SPAN` words at most, that is, when it prints the text there.

    Paṭṭh I.3: Kᵉ prints 39,508 words for 40,611 of the VRI and was set aside with Eᵉ, which has
    5,496. Kᵉ gives 102 pieces, the largest of 1,175 words; Eᵉ one of 17,841, and stays out."""
    if not LONG_SPAN:
        return chunks
    words, out, w0, i = text.split(), [], 0, 0
    while i < len(chunks):
        segment = chunks[i][1].get(siglum)
        if not isinstance(segment, _Uncollated):
            out.append(chunks[i])
            w0 += len(segment.split()) if segment else 0
            i += 1
            continue
        j, own = i, 0
        while j < len(chunks) and isinstance(chunks[j][1].get(siglum), _Uncollated):
            own += chunks[j][1][siglum].skipped
            j += 1
        pieces = _cut_by_passages(' '.join(b for b, _ in chunks[i:j]), siglum,
                                  Text(words[w0:w0 + own]))
        fits = max(len(b.split()) for b, _ in pieces) <= min(LONG_SPAN, BLOCK_LIMIT)
        out.extend(pieces if fits else chunks[i:j])
        w0 += own
        i = j
    return out


def blocks(base_txt: str, prepared: dict, aparte: bool = False) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.blocks(sys.modules[__name__], base_txt, prepared, aparte)
    return blocks_py(base_txt, prepared, aparte)


def blocks_py(base_txt: str, prepared: dict, aparte: bool = False) -> list:
    """`_blocks_by_anchors` spans, none exceeding `BLOCK_LIMIT`.

    **Oversized spans** (2026-11-01, Jorge: "implement your proposals")
    are split **internally** with the same rule: words unique within that
    span in base and each witness. If still oversized, **leave the blocking
    witness uncollated there**: exclude the fewest witnesses permitting
    valid subspans, then minimize the largest resulting fragment.
    Paṭṭh II.1's Sinhala witness abbreviates (26,000 versus 70,000 words),
    omitting unique words shared by the others; excluding it splits
    45,608 words into at most 2,660-word spans. **Do not guess its text's
    location**: assert nothing about that witness there, declaring
    `testigo sin cotejar en un tramo`. Otherwise raise `TooBigBlock`.

    **Separate Mahāsaṅgīti collation** (`aparte`, one witness) has no other
    witness to exclude: if unsplittable, leave Ms uncollated in that span
    only; Cᵉ/Eᵉ/Sᵉ already have separate collation. In Paṭṭh II.1, an
    unsplittable 53,529-word Ms span formerly lost the entire unit.
    For ordinary collation, excluding all witnesses means refusal (Yamaka).

    Only oversized spans are affected; others preserve existing behavior.
    """
    excluded = []
    for base_segment, segs in _blocks_by_anchors(base_txt, prepared):
        n = len(base_segment.split())
        if n <= BLOCK_LIMIT:
            excluded.append((base_segment, segs))
            continue
        chunks = _blocks_by_anchors(base_segment, segs, always=True)
        if max(len(b.split()) for b, _ in chunks) <= BLOCK_LIMIT:
            excluded.extend(chunks)
            continue
        excluded.extend(_without_blocker(base_segment, segs, n, aparte))
    return excluded


def _without_blocker(base_segment: str, segs: dict, n: int, aparte: bool = False) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.without_blocker(sys.modules[__name__], base_segment, segs, n, aparte)
    return _without_blocker_py(base_segment, segs, n, aparte)


def _without_blocker_py(base_segment: str, segs: dict, n: int, aparte: bool = False) -> list:
    import itertools
    sigla = sorted(segs)
    if aparte and LONG_SPAN and len(sigla) == 1:        # its long passages, before leaving it out
        out = _cut_by_passages(base_segment, sigla[0], segs[sigla[0]])
        if max(len(b.split()) for b, _ in out) <= BLOCK_LIMIT:
            return out
    for k in range(1, len(sigla) + (1 if aparte else 0)):
        best = None
        for excluded_ in itertools.combinations(sigla, k):
            rest = {s: t for s, t in segs.items() if s not in excluded_}
            if not rest:           # separate collation without its sole witness: entire span
                best = (n, excluded_, [(base_segment, {})])
                break
            chunks = _blocks_by_anchors(base_segment, rest, always=True)
            mayor = max(len(b.split()) for b, _ in chunks)
            if mayor <= BLOCK_LIMIT and (best is None or mayor < best[0]):
                best = (mayor, excluded_, chunks)
        if best:
            _, excluded_, chunks = best
            out = []
            for j, (b, sg) in enumerate(chunks):
                sg = dict(sg)
                for s in excluded_:
                    x = _Uncollated('')
                    x.skipped = len(segs[s].split()) if j == 0 else 0
                    sg[s] = x
                out.append((b, sg))
            return out
    if not aparte:
        out = _cut_by_own_anchors(base_segment, segs)
        if out:
            return out
    raise TooBigBlock(
        f'un tramo de {n} palabras sin anclas para partirlo en trozos de '
        f'{BLOCK_LIMIT} como mucho, ni apartando testigos')


def _tables_apart(base_txt: str, prepared: dict) -> list:
    """`[((siglum,), blocks)]`, one table per witness (`WITNESSES_APART`).

    In a unit over `BLOCK_LIMIT` where `blocks` sets a witness aside, or refuses the unit, that
    decision holds: each witness is collated alone in the spans of the common table, and
    nothing is said of the one set aside, unless its long passages show that it prints the
    text there (`_set_aside_by_passages`). Collated by its own anchors, Eᵉ was said to omit
    some 10,000 places of Paṭṭh I.3, which it abridges and where it is out of scope
    (`docs/rules.md`, «Where Eᵉ is out of scope»)."""
    common = blocks(base_txt, prepared) if len(base_txt.split()) > BLOCK_LIMIT else None
    if common is None or not any(isinstance(t, _Uncollated)
                                 for _, segs in common for t in segs.values()):
        try:
            return [((s,), _long_spans_cut(blocks(base_txt, {s: t})))
                    for s, t in prepared.items()]
        except TooBigBlock:
            if common is None:
                raise
    return [((s,), _long_spans_cut(_set_aside_by_passages(
                [(b, {s: segs[s]} if s in segs else {}) for b, segs in common], s, t)))
            for s, t in prepared.items()]


#: n-gram length of each witness's own anchors with the base, for spans that
#: share no anchor among all witnesses (Jorge, 2026-11-14: «doy luz verde a la
#: propuesta»). Measured on Yam II.3, I.7, II.5: with 5 the PTS keeps more cuts
#: than with 8 (I.7: 0 against ~18,000 PTS words left uncollated).
OWN_ANCHOR_NGRAM = 5
#: candidate cut positions of a witness with many of them are thinned to one in
#: this many base words (the plan's cost, not its result, depends on it).
_OWN_ANCHOR_STEP = 25


def _cuttable(base: list, witness: list, n: int = OWN_ANCHOR_NGRAM) -> dict:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.cuttable(list(base), list(witness), n)
    return _cuttable_py(base, witness, n)


def _cuttable_py(base: list, witness: list, n: int = OWN_ANCHOR_NGRAM) -> dict:
    """`{base position b: witness position}` where the witness can be cut
    exactly before base word `b`: `b - 1` and `b` lie inside the witness's own
    unique n-gram anchors with consecutive witness positions, or the witness
    prints nothing between two anchors that enclose `b` (it is silent there:
    any cut between them takes none of its words to the wrong side)."""
    m = {}
    for a, j in _ngram_anchors(base, witness, n):
        for k in range(n):
            m.setdefault(a + k, j + k)
    out = {b: m[b] for b in m if b - 1 in m and m[b] == m[b - 1] + 1}
    ks = sorted(m)
    for a1, a2 in zip(ks, ks[1:]):
        if a2 - a1 > 1 and m[a2] == m[a1] + 1:
            for b in range(a1 + 1, a2 + 1):
                out.setdefault(b, m[a2])
    return out


def _cut_by_own_anchors(base_segment: str, segs: dict) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.cut_by_own_anchors(sys.modules[__name__], base_segment, segs)
    return _cut_by_own_anchors_py(base_segment, segs)


def _cut_by_own_anchors_py(base_segment: str, segs: dict) -> list:
    """Split a span that no anchor common to every witness can split
    (2026-11-14; the Yamaka's Yam I.7, II.3, II.5): **each witness is placed
    by its own anchors with the base** —unique 5-grams, kept in their
    increasing chain—, not by anchors all must share. The Thai, which carries
    the whole text, gives cuts everywhere; the PTS and the BJT, which abridge,
    only where their own n-grams fall.

    Cuts are chosen by dynamic programming over candidate positions: blocks
    of at most `BLOCK_LIMIT` base words, minimizing the witness words that
    cannot be cut at both ends of their block. A witness not cuttable at a
    boundary is **left uncollated** over the blocks between its two nearest
    cuts (`_Uncollated`, its words counted as skipped in the first), as
    `_without_blocker` does: nothing is said of it there. Returns `[]` when
    no plan keeps every block under the cap."""
    import bisect
    base = base_segment.split()
    L = len(base)
    words = {s: t.split() for s, t in segs.items()}
    C = {s: _cuttable(base, w) for s, w in words.items()}
    K = {s: sorted(c) for s, c in C.items()}
    cand = {0, L}
    for s, c in C.items():
        cand |= set(c) if len(c) < 5000 else {b for b in c if b % _OWN_ANCHOR_STEP == 0}
    cand = sorted(b for b in cand if 0 <= b <= L)

    def cut_at(s, b):
        return b == 0 or b == L or b in C[s]

    def wpos_before(s, p):
        if p == 0:
            return 0
        k = bisect.bisect_right(K[s], p) - 1
        return C[s][K[s][k]] if k >= 0 else 0

    def wpos_after(s, q):
        if q == L:
            return len(words[s])
        k = bisect.bisect_left(K[s], q)
        return C[s][K[s][k]] if k < len(K[s]) else len(words[s])

    INF = float('inf')
    best, prev = [INF] * len(cand), [-1] * len(cand)
    best[0] = 0
    for qi in range(1, len(cand)):
        q = cand[qi]
        for pi in range(bisect.bisect_left(cand, q - BLOCK_LIMIT), qi):
            if best[pi] == INF:
                continue
            p = cand[pi]
            cost = sum(max(0, wpos_after(s, q) - wpos_before(s, p))
                       for s in C if not (cut_at(s, p) and cut_at(s, q)))
            v = best[pi] + cost + 1e-6          # fewer blocks on a tie
            if v < best[qi]:
                best[qi], prev[qi] = v, pi
    if best[-1] == INF:
        return []
    bounds, k = [], len(cand) - 1
    while k > 0:
        bounds.append(cand[k])
        k = prev[k]
    bounds = [0] + sorted(bounds)
    out = [(' '.join(base[p:q]), {}) for p, q in zip(bounds, bounds[1:])]
    for s, w in words.items():
        own = [k for k, b in enumerate(bounds) if cut_at(s, b)]
        wp = {k: (0 if bounds[k] == 0 else len(w) if bounds[k] == L else C[s][bounds[k]])
              for k in own}
        for k0, k1 in zip(own, own[1:]):
            if k1 == k0 + 1:
                out[k0][1][s] = Text(w[wp[k0]:wp[k1]])
                continue
            for k in range(k0, k1):
                x = _Uncollated('')
                x.skipped = wp[k1] - wp[k0] if k == k0 else 0
                out[k][1][s] = x
    return out


def _blocks_by_anchors(base_txt: str, prepared: dict, always: bool = False) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.blocks_by_anchors(sys.modules[__name__], base_txt, prepared, always)
    return _blocks_by_anchors_py(base_txt, prepared, always)


def _blocks_by_anchors_py(base_txt: str, prepared: dict, always: bool = False) -> list:
    """Split base and witnesses into separately collated spans.

    Aligner cost is approximately QUADRATIC: measured 474 words take 2.4 s,
    1,760 take 34.7 s, 3,764 take 225.5 s —98 % of DN 22 time—. Splitting
    into spans of a few hundred words makes cost practically linear:
    each span is inexpensive and few spans are needed.

    Split **only at anchors**, words occurring once in base and once in
    every witness. Shared text at corresponding locations prevents splitting
    variant locations: there is no disagreement at the boundary.

    Without enough shared anchors, return one block, preserving previous
    behavior.
    """
    base = base_txt.split()
    # Require room for TWO blocks: splitting barely oversized units costs more
    # in anchor search than it saves —MN 116 took 7.4 s split, 3.5 s whole—;
    # quadratic cost matters only for large input.
    if (len(base) < 2 * WORDS_PER_BLOCK and not always) or not prepared:
        return [(base_txt, dict(prepared))]

    # base position → each witness position, where ALL are anchored
    por_testigo = {}
    for s, t in prepared.items():
        words_s = t.split()
        por_testigo[s] = dict(_uncrossed(base, words_s, anchors(base, words_s)))
    # (written so that Cython's compiler, which crashes on `sorted(x if c else [])`, takes it)
    comunes = (sorted(set.intersection(*[set(d) for d in por_testigo.values()]))
               if por_testigo else [])
    if not comunes:
        return [(base_txt, dict(prepared))]

    cuts, last = [], 0
    for b in comunes:
        if b - last >= WORDS_PER_BLOCK:
            cuts.append(b)
            last = b
    if not cuts:
        return [(base_txt, dict(prepared))]

    out, desde = [], 0
    words = {s: t.split() for s, t in prepared.items()}
    desde_t = {s: 0 for s in prepared}
    for b in cuts + [len(base)]:
        segment = {}
        for s in prepared:
            hasta_t = por_testigo[s][b] if b in por_testigo[s] else len(words[s])
            segment[s] = Text(words[s][desde_t[s]:hasta_t])
            desde_t[s] = hasta_t
        out.append((' '.join(base[desde:b]), segment))
        desde = b
    return out


def _tokens(t: str) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.tokens(t)
    return _tokens_py(t)


def _tokens_py(t: str) -> list:
    """CollateX tokens of a prepared text, tokenized exactly as its own
    `WordPunctuationTokenizer` does (`\\w+\\s*|\\W+`), each carrying `w`,
    the index of the word it belongs to, so `_cell` can give the cell back
    its `Word`s. Checked 2026-11-12 on five units: the collation with tokens
    is the one with plain text."""
    out = []
    for k, w in enumerate(t.split()):
        for piece in re.findall(r'\w+\s*|\W+', w + ' '):
            out.append({'t': piece, 'n': piece.rstrip(), 'w': k})
    return out


def _cell(cell, words: list = None) -> str:
    """Text of a CollateX cell: token list, each a dict with form in 't'.
    Empty when the witness reads nothing there.

    **Each token already carries its space** —CollateX gives `t: 'kho '`—,
    so plain `' '.join` adds an extra space for each multiword cell:
    `'kho '` + `' '` + `'ahaṃ '` yields `'kho  ahaṃ '`. Found incidentally
    during PLAN-divisiones.md phase 3; repair approved in phase 5
    (2026-10-08): one call site in `_collate`; all consumers of `Variante.base`
    and `.readings` use `.split()` or `.replace(' ', '')`, neither distinguishing
    single from double spaces. Strip EACH token and omit empty tokens,
    so joining inserts exactly one space, also valid for tokens originally
    lacking trailing spaces.
    """
    if not cell:
        return ''
    out = []
    for t in cell:
        piece = (t.get('t', '') if isinstance(t, dict) else str(t)).strip()
        if not piece:
            continue
        k = t.get('w') if isinstance(t, dict) else None
        src = words[k] if words is not None and k is not None and k < len(words) else None
        out.append(Word(piece, origin_of(src)))
    return Text(out)


_PUNCTUATION = re.compile(r'[^\w\s…]+')
_DIGIT = re.compile(r'(?<!\S)\d+(?!\S)')

# ROMAN sutta numbers behave like standalone digits but escaped filtering
# because they use letters. PTS numbers suttas and sections this way;
# AN III p. 258's collation text began
# `ccxxiii pañcime bhikkhave ādīnavā…`.
#
# Across sixteen cataloged volumes: 1,551 candidates in 957,792 words,
# 1,529 (98 %) WELL-FORMED Roman numerals —357 in AN III alone, 4.8 per thousand;
# 165 in DN III; none in MN II—. All inspected contexts are enumerations
# (`vi mahāli sutta`, `vi catasso appamaññāyo`,
# `vi cha saññā kāyā`), never Pāli.
#
# Safety follows from the other measured group: 22 candidates NOT forming
# valid Roman numerals —`icc` 18 times, `vivicc`, `divi`,
# `mic`, `vici`— ARE Pāli fragments, automatically rejected by the strict
# pattern. No calibration or exception list is needed.
#
# Require at least two letters: `is_abbreviation` handles single initials
# using the argument that Pāli
# has no single-letter words.
_ROMAN_NUMERAL = re.compile(
    r'(?<!\S)m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})(?!\S)',
    re.I)

# Abbreviation mark in target notation. Text arrives NORMALIZED;
# `pali_norm` converts each edition's actual forms to `…pe…`. `peyyala`
# determines which forms are marks, based on measurements.
# This pattern therefore recognizes only VRI notation,
# without guessing.
#
# Formerly also searched standalone `pe` and `la` across all four editions,
# improperly borrowing notation between them: `la` marks abbreviation in PTS
# but is text in Thai.
#
# VRI attaches marks to words: remove the MARK, not the token,
# since discarding all `pariyāyo…pe…` would erase `pariyāyo`.
# Try `…pe…` before `…` in alternation,
# counting one actual mark only once.
_PEYYALA = re.compile(r'…pe…|…')


def count_peyyala(t: str) -> int:
    """Count abbreviation marks in normalized text."""
    return len(_PEYYALA.findall(_PUNCTUATION.sub(' ', t or '')))


#: **A mark of the neighbouring unit opens nothing here** (Jorge, 2026-12-26). The marks of a sheet
#: before the unit's first word are noted at base word 0, and a span that begins there passed the
#: inspection with them: SN 15.15, where 15 marks of the suttas before it on p. 290 of Cᵉ let a
#: false span over «pitusuttaṃ sāvatthiyaṃ viharati anamataggoyaṃ» pass, and the omission of
#: «viharati» was no longer told. `False`: as before.
NEIGHBOUR_MARKS_OUT = True


def _inspected(tramos: dict, paradas: dict, t: str) -> set:
    """Indices of witness spans STARTING at its own abbreviation mark.

    Inspect the label once per span: a start where the ant stopped rests
    on printed edition evidence; any other start rests only on discovery.

    **Return indices, not a new list**: `topes` indexes span truncations;
    filtering would shift indices and silently apply `_bound` to the
    wrong span, the worst failure mode.
    """
    sites = (paradas or {}).get(t) or ()
    return {k for k, (a, _) in enumerate((tramos or {}).get(t) or ())
            if a in sites}


def _inside(tramos: dict, topes: dict, t: str, desde: int, hasta: int,
            only: set = None) -> bool:
    """Like `colmena.inside`, with span ends already bounded by earlier
    printed witness text (see `_bound`). Reuse its overlap criterion:
    duplicate rules for one concept become unsynchronized."""
    ts = (tramos or {}).get(t) or ()
    end = (topes or {}).get(t) or {}
    return any((only is None or k in only) and a <= hasta and desde <= end.get(k, b)
               for k, (a, b) in enumerate(ts))


def _bound(tramos: dict, topes: dict, t: str, posicion: int) -> None:
    """Witness prints at `position`: end each containing span immediately
    before it. Leave later-starting spans unchanged —that would trim their
    starts, whereas measured failures concern ends—; retain spans even if
    the reading is their first word, leaving them empty, meaning no
    abbreviation occurred there."""
    ts = (tramos or {}).get(t) or ()
    end = topes.setdefault(t, {})
    for k, (a, b) in enumerate(ts):
        limit = end.get(k, b)
        if a <= posicion <= limit:
            end[k] = posicion - 1


def abbreviate_after(t: str) -> set:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.abbreviate_after(t)
    return abbreviate_after_py(t)


def abbreviate_after_py(t: str) -> set:
    """Words after which this edition places abbreviation marks.

    The witness's own mark is the only direct evidence distinguishing
    abbreviation from omission. Record before removal: marks are not words
    and disappear from collation, but their former presence prevents
    labeling mere nonrepetition `om.`.

    VRI attaches marks to preceding words (`pariyāyo…pe…`); others separate
    them (`evaṃ …pe… hoti`). Record the preceding word in both cases.
    """
    clean = _PUNCTUATION.sub(' ', t or '')
    out = set()
    for m in _PEYYALA.finditer(clean):
        before = clean[:m.start()].split()
        if before:
            previa = _PEYYALA.sub('', before[-1]).strip()
            if previa:
                out.add(previa)
    return out


_FOR_COLLATION: dict = {}


def _for_collation(t: str) -> str:
    """Cached `_for_collation_of` (2026-11-01): eight of ten calls repeated
    previously prepared text."""
    ya = _FOR_COLLATION.get(t)
    if ya is None:
        if len(_FOR_COLLATION) > 50000:
            _FOR_COLLATION.clear()
        ya = _FOR_COLLATION[t] = _for_collation_of(t)
    return ya


def _for_collation_of(t: str) -> str:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.for_collation_of(t)
    return _for_collation_of_py(t)


def _for_collation_of_py(t: str) -> str:
    """Text ready for CollateX: without punctuation, abbreviation marks,
    or standalone Arabic/Roman numbers.

    Editions punctuate differently —Thai rarely uses commas, PTS questions
    where VRI asserts—; this is notation, not text. Collating punctuation
    turns every comma into a variant, obscuring genuine readings.

    Remove digits for the same reason, with an additional guarantee:
    **Pāli is not written in digits**, so no genuine reading can be lost.
    Sutta numbers and footnote calls survive normalization —Sᵉ "reading"
    `65` in AN 3.65, Eᵉ retaining `3` within a sentence—, each generating
    meaningless variants. Remove standalone numbers, not digits attached
    to words, which belong to `pali_norm`; duplication would interfere.

    Remove abbreviation marks likewise: **each edition chooses where to
    abbreviate**; comparing marks compares printing conventions, not
    readings. Of MN 1's 451 variant locations, **161 concerned marks**,
    with meaningless `… ] om. Eᵉ | om. Cᵉ` entries. Former deliberate
    preservation —punctuation patterns exempt `…`— is reversed on this
    evidence. The information remains counted per edition by
    `count_peyyala` and declared in the headnote.

    `tex.form()` uses this function too, excluding marks and numbers from
    the parallel printed-text traversal, preventing lemma displacement.
    Hence filtering belongs here rather than in callers.
    """
    t = _PEYYALA.sub(' ', _PUNCTUATION.sub(' ', t))
    t = _DIGIT.sub(' ', t)
    if not ROMAN_ONLY_PTS:
        t = _ROMAN_NUMERAL.sub(lambda m: ' ' if len(m.group(0)) > 1 else m.group(0), t)
    return re.sub(r'\s+', ' ', t).strip()


# Minimum base vocabulary recurring in a witness to justify collation.
# Below it, the reference points outside this unit, not merely to different
# readings; collation produces a plausible but meaningless apparatus.
# Iti 1 was collated against Udāna, with twenty-word entries
# and "distances" of 80.
#
# Threshold 0.30 occupies a measured gap. Across 200 units, Cᵉ forms two groups:
# 98 below 0.30, 66 above 0.45, **none** between. Set the threshold in that
# gap, minimizing its role. Excludes those 98, three of 144 Eᵉ witnesses,
# and none of the 200
# Sᵉ witnesses.
#
# Deliberately lower than quarantine's 0.5: quarantine asks textual identity,
# here only whether the witness concerns this unit. A weaker question;
# overexclusion loses genuine readings,
# so admission requires less evidence.
WITNESS_THRESHOLD = 0.30
#: **The gate reads Eᵉ with its abbreviations opened** (2026-12-06, Jorge: «la ventana
#: adaptativa debe funcionar para MN 85 y DN 10»). The window holds the whole sutta, but PTS
#: abbreviates passages written elsewhere: DN 10 shares 0.235 of the base's vocabulary, MN
#: 85 0.252. When Eᵉ falls below the threshold, it is measured again on its text with the
#: peyyāla opened (`expansion.expand`) plus the passages PTS itself sends the reader to
#: (`_BORROWED`): DN 10 0.614, MN 100 0.385, SN 46.17 0.712. Only the admission changes:
#: what is collated is what the pages print.
PTS_GATE_EXPANDED = True
#: **The gate reads a witness with its divisions joined to the base's** (2026-12-09, Jorge:
#: «Todas las ediciones»). The preparation joins what the base writes as one word right
#: after the gate admits a witness (`_join_divisions`: Cᵉ `na kusalaṃ` where the VRI prints
#: `nakusalaṃ`), but the gate measured the unjoined text. In the Paccanīya sections of the
#: Paṭṭhāna 29–45 % of the base's words begin with that joined `na`: Cᵉ measured 0.15–0.22
#: there, and 0.72–0.82 once joined. Only the admission changes: what is collated is what
#: the preparation below yields, as before. Measured over the 6,255 units the collation reads
#: (`research/precision/measure_gate_divisions.py`, 2026-12-09, 507 s): no witness leaves
#: in any edition. Cᵉ enters in Paṭṭh VI.2–VI.6 (0.152–0.220 → 0.723–0.818; 1,212 notes
#: Ce:unavailable) and Eᵉ in Dhs I.6 (0.19 → 0.845); Kᵉ, Sᵉ and Mᵉ enter nowhere, and Eᵉ's
#: other admissions (38 by its expanded text, 11 by the Jātaka gate, 1 by exception) do not
#: move. Cᵉ also measured 0.284 → 0.345 in Paṭṭh IV.1 on a window cut at the end of its
#: file: with `BJT_WINDOW_CROSSES_FILES` it passes as printed (0.721), so the join admits
#: exactly the five. In the units Cᵉ enters, the other editions stop speaking of 7 sites
#: (`gate_divisions_silent.tsv`): six are Sᵉ readings that split into two neighbouring
#: notes and are set aside there as crossed pairs.
GATE_AFTER_DIVISIONS = True


def _expanded_overlap(base: str, pts_text: str, sheets) -> float:
    """The base's vocabulary share in Eᵉ with its abbreviations opened."""
    from foureditions.alignment import expansion as _exp
    from foureditions.alignment import index as _ind
    t = pts_text
    if _ind.exists():
        avoid = tuple(r for r, _ in _walk_sheets(sheets).get('pts', []))
        t = _exp.expand(pts_text, 'pts', avoid).texto
    borrowed = ' '.join(_BORROWED.get(pts_text) or [])
    return pn.vocabulary_overlap(base, t + ' ' + borrowed if borrowed else t)


def gate_score(base: str, witness: str) -> tuple:
    """The gate's measure of a witness: `(overlap, overlap joined or None)`.

    The first is the base's vocabulary share in the witness as its edition prints it.
    The second is asked only when the first falls below `WITNESS_THRESHOLD` and
    `GATE_AFTER_DIVISIONS` is on: the same share after `_join_divisions` joins what the
    base writes as one word. The join counts on a report of its own: the one the headnote
    reports is the preparation's, for admitted witnesses. No `elisions` and no `otras`
    here: both are the PTS's printed elisions and depend on the witnesses admitted.
    """
    s = pn.vocabulary_overlap(base, witness)
    if s >= WITNESS_THRESHOLD or not GATE_AFTER_DIVISIONS or not witness:
        return s, None
    joined = _join_divisions(_for_collation(base), _for_collation(witness), {})
    return s, pn.vocabulary_overlap(base, str(joined))


def _report_total(report: dict, otro: dict) -> None:
    """Merge separate Mahāsaṅgīti collation reports with the other witnesses:
    sum counts and combine per-siglum dictionaries."""
    for k, v in otro.items():
        if isinstance(v, dict):
            d = report.setdefault(k, {})
            for kk, vv in v.items():
                d[kk] = d.get(kk, 0) + vv if isinstance(vv, (int, float)) else vv
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            report[k] = report.get(k, 0) + v
        else:
            report.setdefault(k, v)


_HOMORGANIC = {**dict.fromkeys('kgṅ', 'ṅ'), **dict.fromkeys('cjñ', 'ñ'),
               **dict.fromkeys('ṭḍṇ', 'ṇ'), **dict.fromkeys('tdn', 'n'),
               **dict.fromkeys('pbm', 'm')}


def _identical_key(text: str, siglum: str) -> str:
    """Letters of `text` with ONLY the differences Jorge counts as identical
    (2026-11-24) removed: word division (spaces), a quotative `ti` written
    apart (a case of division), `ṃy`/`ññ`, the niggahīta assimilated to the
    following stop (`evaṃnāmo` = `evannāmo`), a word-final `m` for `ṃ`, and
    two PTS notations of the niggahīta: word-final `n` and `ṅ` before
    `s`/`h`. Since 2026-11-25 (Jorge: «ocurre un sandhi de niggahitā, -ñha ->
    -ṃ ha que está documentado. por ejemplo evañhi = evaṃ hi»), the niggahīta
    before `h`, written `ñh` or `ṃh`. Nothing else: no vowel junction, elision,
    double/single consonant, `vya`/`bya`.

    The notations of the niggahīta are read word by word: **pure division is
    asked first, in `same_reading`**, since here a piece ending in `m` or `n`
    is taken for a word."""
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.identical_key(text, siglum == 'Ee')
    words = []
    for w in str(text).lower().split():
        w = re.sub(r'm$', 'ṃ', w)
        if siglum == 'Ee':
            w = re.sub(r'n$', 'ṃ', w)
        words.append(w)
    t = ''.join(words)
    if siglum == 'Ee':
        t = re.sub(r'ṅ(?=[sh])', 'ṃ', t)
    t = t.replace('ññ', 'ṃy')
    t = t.replace('ñh', 'ṃh')
    return re.sub(r'ṃ(?=([kgṅcjñṭḍṇtdnpbm]))',
                  lambda m: _HOMORGANIC[m.group(1)], t)


def same_reading(witness: str, base: str, siglum: str = '') -> bool:
    """Does the witness read the same as the base, by Jorge's list?"""
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.same_reading(witness, base, siglum == 'Ee')
    witness, base = str(witness).lower(), str(base).lower()
    if witness == base:
        return True
    # **Pure word division first** (2026-11-25; the plan: «la división de palabras pura (mismas
    # letras, solo cambia el espacio)»). Asked only of the key, it failed wherever a piece ends
    # in `m`, or in `n` in the PTS: read word by word, `evam evaṃ` became `evaṃevaṃ` (the base,
    # `evamevaṃ`) and the elided negative `n atthi` —the apostrophe of the printed `n' atthi` is
    # gone in the normalised text— became `ṃatthi` (the base, `natthi`). Jorge, 2026-11-25:
    # «son la misma palabra». Measured on the corpus: only those cases change.
    if ''.join(witness.split()) == ''.join(base.split()):
        return True
    return _identical_key(witness, siglum) == _identical_key(base, '')


#: What the collation knows of a witness on a base word when it does not read the base by
#: Jorge's list there (`agree`); one code per witness and lemma in `Variant.quiet`.
SAME, OTHER, BEYOND = 'igual', 'otro', 'fuera'
SILENCE = ('om.', 'abbr.')


def hushed(codes) -> str:
    """The one code of a witness over the several base words of a lemma (`Variant.quiet`):
    the base by Jorge's list on every word; silent on every word, an omission or an
    abbreviation; beyond its text on every one. Any other mixture —text of its own, some
    words as the base and others not— is `OTHER`: not a clean omission. A row of the
    collation gives one code to every word of its base cell; mixtures come from the notes
    the composition joins."""
    codes = list(codes)
    if not codes or all(c == SAME for c in codes):
        return SAME
    if all(c == BEYOND for c in codes):
        return BEYOND
    if all(c in SILENCE for c in codes):
        return 'abbr.' if 'abbr.' in codes else 'om.'
    return OTHER


#: **What each witness has at each word of the base, in one array** (Jorge, 2026-12-26): `agree` and
#: `quiet` are a `per_word_fast.PerWord` where the collation makes them, and not a `dict` for every
#: word; whoever calls `variantes` with a `dict` of its own is given it filled in as before.
try:
    from foureditions.accelerators.per_word_fast import PerWord as _per_word
except ImportError:
    _per_word = dict


def _merge_per_word(whole, own) -> None:
    """`own` over `whole`, word by word: what each witness of `own` has."""
    if hasattr(whole, 'merge'):
        whole.merge(own)
        return
    for p, by_witness in own.items():
        whole.setdefault(p, {}).update(by_witness)


def _hush(quiet: dict, cells: dict, position: int, base: str, abbreviate: list,
          en_llave: set, coverage: dict, i: int, row, split_order: dict, class_b: dict) -> None:
    """Write in `quiet`, for every word of a base row, what each witness of the block has
    there when it is not the base by Jorge's list (`Variant.quiet`). It reads what the row's
    loop decided and decides nothing: a cell with text is `OTHER`; an empty one is `'abbr.'`
    when the loop found the witness abbreviating there, `BEYOND` outside its coverage (its
    text read for the unit ends before or begins after), `OTHER` when the loop set that
    silence aside as no omission (half of a reordering; beside text the witness prints), and
    `'om.'` otherwise. A witness of the unit absent from the block's rows writes nothing:
    there it is beyond its text."""
    n = len(base.split())
    for t, v in cells.items():
        if t == SIGLUM[BASE]:
            continue
        if v:
            if t not in en_llave and same_reading(str(v), str(base), t):
                own, words = str(v).split(), base.split()
                if len(own) == n:
                    # «paṭipattiparidīpanā ti» on `paṭipatti paridīpanāti` is only divided otherwise: its
                    # words are not the base's one by one, and are cited all or none
                    whole = not all(same_reading(w, b, t) for w, b in zip(own, words))
                    for k in range(n):
                        if own[k] != words[k]:
                            at = position - n + 1 + k
                            _SAME_TEXT[(at, t)] = ((position - n + 1, position) if whole else (at, at), own[k])
                continue                        # the base by Jorge's list (`agree`)
            code = OTHER
        elif t in abbreviate:
            code = 'abbr.'
        elif not coverage[t][0] <= i <= coverage[t][1]:
            code = BEYOND
        elif t in split_order.get(id(row), ()) or t in class_b.get(id(row), ()):
            # both map a row to the SIGLA set aside on it, as the row loop reads them
            # (until 2026-12-21 a `(row, siglum)` pair was looked for here and never found:
            # every such silence was written `om.`)
            code = OTHER
        else:
            code = 'om.'
        if hasattr(quiet, 'fill'):
            quiet.fill(position - n + 1, position, t, code)
        else:
            for p in range(position - n + 1, position + 1):
                quiet.setdefault(p, {})[t] = code
        if code == OTHER and v:
            _OTHER_TEXT[(position, t)] = (n, str(v))
        if FUSION_KEEPS_CELLS and code == OTHER and v and n == 1:
            _CF_CELL_TEXT[(position, t)] = str(v)


#: (row's last base position, siglum) → (base words of the row, the witness's text there), for the
#: rows where a witness has text of its own (`OTHER`); cleared with each unit (`Variant.other`)
_OTHER_TEXT: dict = {}
#: (base position, siglum) → (first and last base word it can be cited with, the word as the witness
#: writes it), where by Jorge's list it is the base's (`same_reading`) but not letter by letter;
#: cleared with each unit (`_own_spelling`)
_SAME_TEXT: dict = {}


def _other_text(t: str, positions: range) -> str:
    """The witness's text on exactly the lemma's words: the rows with text of its own that end
    on them, when together they cover every word and none begins before the lemma; else ''."""
    texts, covered = [], set()
    for p in positions:
        got = _OTHER_TEXT.get((p, t))
        if not got:
            continue
        n, text = got
        if p - n + 1 < positions.start:
            return ''
        covered.update(range(p - n + 1, p + 1))
        texts.append(text)
    return ' '.join(texts) if covered == set(positions) else ''


def _ends_not_reached(quiet: dict, words: int, witnesses, report: dict) -> None:
    """`END_NOT_REACHED`: in `report`, the words at the end of the unit that lie beyond the text of
    each witness."""
    for t in witnesses:
        n = 0
        while n < words and (quiet.get(words - n) or {}).get(t) == BEYOND:
            n += 1
        if n >= END_NOT_REACHED:
            report.setdefault('final sin alcanzar', {})[t] = n


def _with_concord(vs: list, agree: dict, quiet: dict = None, witnesses=(),
                  report: dict = None) -> list:
    """`Variant.concord` from the per-word map of identical witnesses: those
    identical on EVERY word of the lemma, less those with a reading. And, given the
    per-word map of what the others have (`quiet`, `_hush`) and the sigla of the witnesses

    the unit collated, `Variant.quiet`: of each of them that is not concordant, the one
    code of its lemma's words (`hushed`), **whether or not it carries a reading**: the
    composition and the filter may take its reading or its omission away from the entry,
    and of what remains the note must be able to tell (`callan` in the acta says it of
    those without a reading; PLAN-ediciones-sin-decir.md). Until 2026-11-26 a witness
    with a reading had no code, and when it lost it afterwards it left no trace.

    The silences of the note and the codes agree (`OMISSION_NEEDS_MAP`): an abbreviation decided
    after the map was written (`FEER_EXPANSION`, `_feer_silences`) is `'abbr.'` here too, and an
    omission where the map has text of the witness's own is not told; `report` counts them."""
    out = []
    for v in vs:
        n = max(1, len(v.base.split()))
        positions = range(v.position - n + 1, v.position + 1)
        if hasattr(agree, 'on_all'):
            c = agree.on_all(positions[0], positions[-1]) - set(v.readings)
        else:
            sets = [agree.get(p, ()) for p in positions]
            c = set(sets[0]).intersection(*sets[1:]) - set(v.readings)
        last = agree.get(v.position) or {}
        pages = {t: last[t] for t in c if hasattr(last, 'items') and last.get(t)}
        callan, emptied = {}, False
        if quiet is not None:
            for t in witnesses:
                if t in c:
                    continue
                code = hushed([(quiet.get(p) or {}).get(t)
                               or (SAME if t in (agree.get(p) or {}) else BEYOND)
                               for p in positions])
                if OMISSION_NEEDS_MAP and v.readings.get(t) == '':
                    if v.silent(t) == 'abbr.':
                        code = 'abbr.'
                    elif code == OTHER:
                        v = dataclasses.replace(
                            v, readings={s: x for s, x in v.readings.items() if s != t})
                        emptied = not v.readings
                        if report is not None:
                            d = report.setdefault('omisión contra el mapa, sin afirmar', {})
                            d[t] = d.get(t, 0) + 1
                callan[t] = code
        if emptied:                      # nothing else was said there
            continue
        other = {t: x for t in callan if callan[t] == OTHER
                 for x in [_other_text(t, positions)] if x}
        if c or callan:
            v = dataclasses.replace(v, concord=tuple(sorted(c)), concord_page=pages or None,
                                    quiet=callan or None, other=other or None)
        out.append(v)
    return out


#: **A note of the Mahāsaṅgīti alone is referred too** (2026-12-12): the notes the Mᵉ alone
#: makes are joined after the other editions are marked as referred (`_mark_referred`,
#: `_mark_referred_line`, `PTS_JA_REFERRAL`), and kept no mark. Since the sutta title of the
#: Mᵉ is collated (`ms.SUTTA_TITLE_IN`), MN 92 «selasuttaṃ» was a note in which Eᵉ, referred
#: whole to the Sutta Nipāta, was not named as referred. Each such note now takes the marks
#: of the other editions' collation, by the same rules.
MS_ONLY_REFERRED = True


def _referred_ms_only(out: list, vs: list, txt: dict) -> list:
    """The referral marks (`Variant.referred`) of the four editions' collation, on the notes
    only the Mᵉ made."""
    own = {(v.position, v.base) for v in vs}
    alone = [v for v in out if (v.position, v.base) not in own]
    if not alone:
        return out
    scratch = {}
    marked = list(alone)
    if PTS_EXPLICIT_REPEAT and txt.get('pts') in _BORROWED:
        marked = _mark_referred(marked, (txt.get(BASE) or '').split(), txt['pts'], scratch)
    for e in LINE_VV_REFERRAL:
        if (e, txt.get(e)) in _LINE_WHOLE_REFERRAL:
            marked = _mark_referred_line(marked, e, scratch)
    if PTS_JA_REFERRAL and 'pts' not in txt and txt.get(BASE) in _JA_REFERRED:
        ee = SIGLUM['pts']
        marked = [dataclasses.replace(v, referred=tuple(v.referred or ()) + (ee,))
                  for v in marked]
    by = {(v.position, v.base): v for v in marked}
    return [by.get((v.position, v.base), v) if (v.position, v.base) not in own else v
            for v in out]


#: **Each edition is collated apart with the base** (2026-12-21), as the Mahāsaṅgīti already was.
#: Aligned together, a word of one edition moved where the others' words fell, and an edition was
#: said to omit words it prints: of 40 such omissions read one by one, 33 were false
#: (`research/precision/omisiones-cotejo-conjunto-2026-12-21.md`). The witnesses are still
#: PREPARED together (gate, joined divisions, abbreviation spans). `False`: one table for all.
WITNESSES_APART = True


#: **What the two texts show and no note tells** (Jorge, 2026-12-27: «Sí a todo, y anota también los cambios de
#: orden»). With the notes of a witness made, its text is compared with the base's directly (`left_out`): a change of
#: order is told whole, on all the words it moves, and a difference between neighbours that agree is told where the
#: columns kept silent about it (`NEAR_MARK`, a silence beside it). `False`: as before that day.
TELL_LEFT_OUT = True


def _tell_left_out(vs: list, t: str, words: list, base_words: list, base_marks_, marks, agree: dict, quiet: dict,
                   sheet_words: dict, pages, unit: str, report: dict) -> list:
    """The notes `vs` of the witness `t` and those `left_out` finds. The notes inside a change of order go: it says
    whole what they said of a half."""
    from foureditions.alignment import left_out
    vs = [v for v in vs if t in v.readings]
    taken = [(v.position - max(len(v.base.split()), 1), v.position) for v in vs]
    counts = report.setdefault('lo que ninguna nota decía', {})
    new = []
    for a, b, c, d, order in left_out.left_out(base_words, words, base_marks_, marks, taken, unit or '',
                                               t == SIGLUM['ms'], counts):
        if not order and any((quiet.get(p) or {}).get(t) in ('abbr.', BEYOND) for p in range(a + 1, max(b, a + 1) + 1)):
            counts['diferencia: la edición abrevia'] = counts.get('diferencia: la edición abrevia', 0) + 1
            continue
        if _UNIT_NASAL_CUT and t == SIGLUM['pts'] and b > a \
                and cut_at_a_nasal(' '.join(base_words[a:b]), ' '.join(words[c:d]), _UNIT_NASAL_CUT):
            counts['diferencia: la edición abrevia'] = counts.get('diferencia: la edición abrevia', 0) + 1
            continue                        # as the rows' loop: cut short at a nasal, with its point
        if a == b:                          # words added hang from the word before
            a, c = a - 1, c - 1
        lemma, reading = ' '.join(base_words[a:b]), Text(words[c:d])
        address = _addresses({t: reading}, sheet_words, report) if d > c else {}
        page = next((p for p in (pages or [])[c:d] if p), None)
        for p in range(a + 1, b + 1):
            (agree.get(p) or {}).pop(t, None)
            quiet.setdefault(p, {})[t] = OTHER if d > c else 'om.'
        if d > c:
            _OTHER_TEXT[(b, t)] = (b - a, str(reading))
        new.append((a, b, order, Variant(b, lemma, {t: str(reading)}, {t: _measure(lemma, str(reading))},
                                         page={t: page} if page else None, address=address or None)))
        k = 'orden' if order else 'diferencia'
        counts[k] = counts.get(k, 0) + 1
    if not new:
        return vs
    out = [v for v, (x, y) in zip(vs, taken) if not any(o and x < b and a < y for a, b, o, _ in new)]
    return sorted(out + [v for *_, v in new], key=lambda v: (v.position, -len(v.base.split())))


def _trim_apart(v, t: str, agree: dict, quiet: dict):
    """The note of witness `t` without the words its reading shares with the lemma at both ends
    (`TRIM_LEMMA`'s rule, for one witness): there it reads the base, and `agree` says so. An
    insertion keeps the word before it; a silence is left as it is."""
    base, words = v.base.split(), v.readings[t].split()
    front = back = 0
    while front < min(len(base), len(words)) and base[front] == words[front]:
        front += 1
    while back < min(len(base), len(words)) - front and base[-1 - back] == words[-1 - back]:
        back += 1
    if front + back == len(base):                   # an insertion
        front, back = (front - 1, back) if front else (front, back - 1)
    if words and front + back == len(words):        # a silence the rows did not see: not told
        front, back = (front - 1, back) if front else (front, back - 1)
    if not words or front + back <= 0:
        return v
    first, last = v.position - len(base) + 1, v.position
    where = (v.address or {}).get(t)
    if where:
        (r1, a), (r2, b) = where['start'], where['end']
        where = {**where, 'start': (r1, a + front), 'end': (r2, b - back)} \
            if r1 == r2 and b - a + 1 == len(words) else None
    page = (v.page or {}).get(t)
    for p in (*range(first, first + front), *range(last - back + 1, last + 1)):
        (quiet.get(p) or {}).pop(t, None)
        agree.setdefault(p, {})[t] = page
    lemma, reading = base[front:len(base) - back], words[front:len(words) - back]
    _OTHER_TEXT.pop((last, t), None)
    _OTHER_TEXT[(last - back, t)] = (len(lemma), ' '.join(reading))
    return dataclasses.replace(
        v, position=last - back, base=' '.join(lemma), readings={t: ' '.join(reading)},
        lectura={t: _measure(' '.join(lemma), ' '.join(reading))},
        address={t: where} if where else None)


#: **The headings of the Mahāsaṅgīti's editors are no part of a reading** (Jorge, 2026-12-28). It heads
#: each group («13. Nīvaraṇanīvaraṇasampayuttaduka»), and the heading hung from the word before or
#: after: Dhs I.1, «nīvaraṇā nīvaraṇanīvaraṇasampayuttaduka» for «nīvaraṇā», «upādinnattika
#: upādinnupādāniyā» for «upādiṇṇupādāniyā». Its words are taken out where that brings the reading
#: nearer the lemma; a reading that is all heading stands, against the VRI's title. `False`: as before.
HEADINGS_OFF_READINGS = True


def _heading_flags(t: str, where: dict, sheet_words) -> list:
    """`[(collation word, whether its segment is a heading)]` from the address of a reading of Mᵉ,
    or `[]` where the segments are not found in one file."""
    from foureditions.sources import layout_kinds, ms, ms_books
    (r1, a), (r2, b) = where['start'], where['end']
    try:
        # one file may hold several rules (`pli-tv-bu-vb-as1-7`)
        sc = ms.file_of(r1.split(':')[0])
        texts = layout_kinds._ms_by_ref(sc) if sc else {}
    except (ms.MSError, FileNotFoundError):
        return []
    refs = list(texts)
    if r1 not in texts or r2 not in texts:
        return []
    out = []
    for r in refs[refs.index(r1):refs.index(r2) + 1]:
        n = len(pn.normalize(texts[r], 'ms').split())
        i, j = a if r == r1 else 1, b if r == r2 else n
        there = _sheet_span(sheet_words, (r, i), (r, j)) if i <= j else []
        if there is None or len(there) != j - i + 1 or j > n:
            return []
        heading = ms_books.segment_kind(sc, r) == ms_books.HEADING
        out += [(x, heading, (r, i + k)) for k, w in enumerate(there) for x in _for_collation(w).split()]
    return out


def _headings_off(v, t: str, sheet_words, agree: dict, quiet: dict, report: dict):
    """The note of Mᵉ without the headings its reading carries (`HEADINGS_OFF_READINGS`); None if
    what is left is the lemma, or differs from it only as sandhi writes it (`saññojanā`)."""
    from foureditions.alignment.bounds import distance
    where = (v.address or {}).get(t)
    if not where or not v.readings.get(t):
        return v
    got = _heading_flags(t, where, sheet_words)
    kept = [x for x in got if not x[1]]
    letters = ''.join(v.readings[t].split()).lower()
    if not kept or len(kept) == len(got) or ''.join(x[0] for x in got).lower() != letters:
        return v
    reading, lemma = ' '.join(x[0] for x in kept), ''.join(v.base.split())
    if distance(''.join(reading.split()), lemma) >= distance(letters, lemma):
        return v
    report['Ms: rótulos quitados de la lectura'] = report.get('Ms: rótulos quitados de la lectura', 0) + 1
    _OTHER_TEXT.pop((v.position, t), None)
    words, own = v.base.split(), reading.split()
    first = v.position - len(words) + 1
    if ''.join(own) == lemma or same_reading(reading, v.base, t):       # as `_hush`
        for p in range(first, v.position + 1):
            (quiet.get(p) or {}).pop(t, None)
            agree.setdefault(p, {})[t] = (v.page or {}).get(t)
        if len(own) == len(words):
            _SAME_TEXT.update({((first + k, t)): ((first + k, first + k), x)
                               for k, (x, y) in enumerate(zip(own, words)) if x != y})
        return None
    _OTHER_TEXT[(v.position, t)] = (len(words), reading)
    if sandhi_only(v.base, reading):                                    # as the rows' loop: no note
        return None
    return dataclasses.replace(
        v, readings={**v.readings, t: reading}, lectura={**(v.lectura or {}), t: _measure(v.base, reading)},
        address={**v.address, t: {**where, 'start': kept[0][2], 'end': kept[-1][2]}})


#: **The unit's title goes in a note of its own** (Jorge, 2026-12-28). One edition's reading ran from the title into the
#: text, and in joining the notes it took the others with it: SN 1.4, «accentisuttaṃ sāvatthinidānaṃ», where Eᵉ prints
#: «Accenti.» and goes on with «Ekamantaṃ», gave «accentisuttaṃ» as the reading of Kᵉ and Sᵉ too, that only lack the place.
#: Each edition's note over the VRI's title and what follows is parted before they are joined: title against title, and
#: text against text; an edition with no text left lacks those words. `False`: as before.
TITLE_NOTE_APART = True
#: words an edition's own title may have before the word that says it is one («pañcamaṃ katicchindisuttaṃ»)
TITLE_NOTE_WORDS = 4
#: edits per letter under which a word is the VRI's title without its «…suttaṃ» («ogho»)
TITLE_NOTE_RATE = 0.34
_TITLE_ORDINAL = re.compile(r'(?:paṭham|dutiy|tatiy|catutth|pañcam|chaṭṭh|sattam|aṭṭham|navam|dasam)(?:o|ā|a[ṃṁ])')


def _title_head(words: list, lemma: list, kinds_: list) -> int:
    """How many of the first `words` of an edition are its title: by its layout (`kinds_`, one per word, or empty), and
    where it does not say so, by the words: «…suttaṃ», or the VRI's title in another form, if it is not the text the
    VRI has next («mettagū himavantass avidūre», Tha-ap 405, Eᵉ)."""
    from foureditions.alignment.bounds import _name, _rate, _whole_title, letters, like_title
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    if not words:
        return 0
    if kinds_ and kinds_[0] in (TITLE, COLOPHON):
        return next((k for k, x in enumerate(kinds_) if x not in (TITLE, COLOPHON)), len(words))
    head = next((k + 1 for k, w in enumerate(words[:TITLE_NOTE_WORDS]) if _whole_title(w)), 0)
    if not head:
        after, name = letters(lemma[1]), _name(lemma[0])
        far = [_rate(letters(w), after) for w in words[:2]]
        head = int((like_title(words[0], lemma[0]) or _rate(letters(words[0]), name) <= TITLE_NOTE_RATE)
                   and far[0] > (far[1] if len(far) > 1 else 0.5))
    while 0 < head < len(words) and _TITLE_ORDINAL.fullmatch(words[head]):       # «puññābhisandavaggo catuttho»
        head += 1
    return head


def _title_apart(v, t: str, sheet_words, agree: dict, quiet: dict, report: dict) -> list:
    """The note of witness `t` as those of its title and of its text, when its lemma begins with the unit's title and
    goes on (`TITLE_NOTE_APART`)."""
    from foureditions.alignment.bounds import _rate, _whole_title, letters
    from foureditions.sources import layout_kinds
    lemma = v.base.split()
    if v.position != len(lemma) or len(lemma) < 2 or t in v.complete or t in (v.unfolded or {}) \
            or not _whole_title(lemma[0]):
        return [v]
    words, where, page = v.readings[t].split(), (v.address or {}).get(t), (v.page or {}).get(t)
    at, kinds_ = [], []                         # the address and the kind of each word, where they are known
    if where and words:
        (r1, a), (r2, b) = where['start'], where['end']
        refs = [r1] if r1 == r2 else [r1, r2]
        for r in refs:
            of, i, j = layout_kinds.kinds(t, r), a if r == r1 else 1, b if r == r2 else None
            j = j or (len(of) if of else 0)
            there = _sheet_span(sheet_words, (r, i), (r, j)) if 1 <= i <= j else None
            for k, w in enumerate(there or ()):
                kind = of[i - 1 + k] if of and i + k <= len(of) else None
                for x in _for_collation(w).split():
                    at.append((r, i + k))
                    kinds_.append(kind)
        if len(at) != len(words):
            at, kinds_ = [], []
    head = _title_head(words, lemma, kinds_)
    if head and _whole_title(lemma[1]) and _rate(letters(words[head - 1]), letters(lemma[1])) \
            < _rate(letters(words[head - 1]), letters(lemma[0])):
        return [v]                              # two titles in a row, and it is the second (Mil 4.1, Mᵉ)
    # a section's heading is not the unit's title: the text was not found there, and nothing says it lacks it
    # («dukanipāte dutiyo santhavavaggo», Ja 169, Kᵉ). Nor is anything said of a long rest (`LONG_REST_SILENT`)
    lost = head == len(words) > 0 and (len(lemma) > LONG_LEMMA or _division_heading(v.readings[t])
                                       and not _division_heading(lemma[0]))
    report['título aparte de su texto'] = report.get('título aparte de su texto', 0) + 1
    _OTHER_TEXT.pop((v.position, t), None)
    out = []
    for first, base, said, cells in ((1, lemma[:1], words[:head], at[:head]), (2, lemma[1:], words[head:], at[head:])):
        front = back = 0
        while front < min(len(base), len(said)) and base[front] == said[front]:
            front += 1
        while back < min(len(base), len(said)) - front and base[-1 - back] == said[-1 - back]:
            back += 1
        if front + back == len(base) < len(said):               # words added hang from the one before
            front, back = (front - 1, back) if front else (front, back - 1)
        end = first + len(base) - 1
        same = [*range(first, first + front), *range(end - back + 1, end + 1)]
        base, said, cells = (x[front:len(x) - back] for x in (base, said, cells))
        first, end = first + front, end - back
        reading, old = ' '.join(said), ' '.join(base)
        if base and said and (''.join(said) == ''.join(base) or same_reading(reading, old, t)):
            if len(said) == len(base):
                _SAME_TEXT.update({(first + k, t): ((first + k, first + k), x)
                                   for k, (x, y) in enumerate(zip(said, base)) if x != y})
            same, base = [*same, *range(first, end + 1)], []
        for p in same:
            (quiet.get(p) or {}).pop(t, None)
            agree.setdefault(p, {})[t] = page
        if not base:
            continue
        for p in range(first, end + 1):
            (agree.get(p) or {}).pop(t, None)
            quiet.setdefault(p, {})[t] = OTHER if said or lost else 'abbr.' if t in v.abbreviate else 'om.'
        if said:
            _OTHER_TEXT[(end, t)] = (len(base), reading)
            if sandhi_only(old, reading):
                continue
        elif lost or set(base) <= {'pe'}:                      # there, the VRI abbreviates and it prints nothing
            continue
        out.append(dataclasses.replace(
            v, position=end, base=old, readings={t: reading}, lectura={t: _measure(old, reading)} if said else None,
            abbreviate=v.abbreviate if not said else (), mark=v.mark if first == 1 else (),
            address={t: {**where, 'start': cells[0], 'end': cells[-1]}} if said and len(cells) == len(said) else None))
    return out


#: A reading over more base words than these, with less than half of them its own in any
#: spelling, does not widen the notes of the others: it stands on its first words, up to the next
#: note, and the witness is silent on the rest (Vin VI.10: the Eᵉ text of another passage over
#: 169 words made one note of them all). It is how the common table laid such text out.
LONG_LEMMA = 10
#: **…and nothing is said of the rest** (2026-12-22, docs/PLAN-omisiones.md, 2a). The witness has text
#: of its own over the whole lemma —the per-word map says `OTHER`—, so its silence on the words after
#: the first is not an omission: it was the layout of one reading over several notes. Vin II.133, Eᵉ,
#: was said to omit «na», «pādukāruḷhassa» and «agilānassa dhammo desetabbo…», which it prints. The
#: card names the edition in the notes of the others there (`quiet`). `True`: silences, as before.
#: A witness with notes set by hand in the unit (`NOTE_EXCEPTIONS`) keeps them: each hand reading was
#: written on the note that stood there, and without it has nowhere to go (AN 9.26, Cᵉ).
LONG_REST_SILENT = False
#: **One silence made of an omission and an abbreviation is an abbreviation** (2026-12-22, 2c), as
#: `hushed` says of the same words: not a clean omission. `False`: an omission, as before.
MIXED_SILENCE_ABBR = True
#: **No omission against the per-word map** (2026-12-22, 2d): where `Variant.quiet` says the witness
#: has text of its own on the lemma, the note does not say it omits it. What is left of these after
#: 2a and 2c is counted in the report. A silence set by hand is one in the map too
#: (`_silences_by_hand`), and stays. `False`: both are told, as before.
OMISSION_NEEDS_MAP = True
#: **The end of the unit a witness does not reach** (2026-12-22, 2e): words from which the report
#: names it (`final sin alcanzar`, siglum → words). No note is made of it: the text read of the
#: witness ends before, and whether it omits them is not known.
END_NOT_REACHED = 5


#: **The base's words put in a reading are told apart** (`Variant.filled`, Jorge, 2026-12-23).
#: `False`: as before, nothing tells them from the edition's own.
FILL_TOLD = True
#: **…and where the edition only spells the word otherwise, it is its own word** (`_own_spelling`,
#: Jorge, 2026-12-23). SN 46.14: Sᵉ «sāyaṇhasamayaṃ paṭasallānā», of which only the second word made
#: a note, was cited with «sāyanhasamayaṃ» in the joined one, as a reliable reading. `False`: the
#: base's word, as before.
FILL_OWN_SPELLING = True
#: **…also where the list says it is the same word** (2026-12-25): the PTS prints «sāriputtam», and in
#: a joined note it was cited with the base's «sāriputtaṃ» (SN 12.32); Cᵉ «kāmasaññojanātigā», with
#: «kāmasaṃyojanātigā» (Kv I.5). `False`: the base's word, as before.
SAME_OWN_SPELLING = True


def _own_spelling(t: str, first: int, last: int, base_words: list) -> list:
    """The base's words `first`-`last` (1-based) for a joined reading of witness `t`: each one as the
    witness spells it, where its own row there is that one word in another spelling
    (`_OTHER_TEXT`). A row with any other text, set aside as no reading, does not come back."""
    out = []
    for p in range(first, last + 1):
        n, text = _OTHER_TEXT.get((p, t)) or (0, '')
        word = base_words[p - 1]
        if not n and SAME_OWN_SPELLING and (p, t) in _SAME_TEXT:
            (a, b), own = _SAME_TEXT[(p, t)]
            out.append(own if first <= a and b <= last else word)
            continue
        out.append(text if n == 1 and len(text.split()) == 1 and _spelling(text) == _spelling(word)
                   else word)
    return out


def _is_insertion(reading: list, lemma: list) -> bool:
    """Whether `reading` is the lemma with words added: every word of it, in order."""
    rest = iter(reading)
    return all(w in rest for w in lemma)


def _filled(own: tuple, lemma: tuple, t: str, agree: dict, known=()) -> tuple:
    """How many words at each end of the lemma `(first, last)` lie outside the words `own` where
    witness `t` has notes and are not known to be in it, by the map of what is as the base or
    because the reading has them in its own spelling (`known`, `_own_spelling`).

    SN 47.43: Eᵉ «maggo sāvatthi» on «maggasuttaṃ sāvatthinidānaṃ», Sᵉ «sāvatthīnidānaṃ» on the
    second word alone. In one note, Sᵉ was said to read «maggasuttaṃ», a title it does not print:
    255 readings of the XML of 2026-12-23, 221 of the words beyond the text read of the edition."""
    front = back = 0
    while lemma[0] + front < own[0] and lemma[0] + front not in known \
            and t not in (agree.get(lemma[0] + front) or ()):
        front += 1
    while lemma[1] - back > own[1] and lemma[1] - back not in known \
            and t not in (agree.get(lemma[1] - back) or ()):
        back += 1
    return front, back


def _join_apart(parts: dict, base_words: list, report: dict, by_hand=(), agree: dict = None) -> list:
    """The notes of the witnesses collated apart (`siglum → variants`), as one list in which no
    two notes share a word (Jorge, 2026-10-28: «notes should not overlap»).

    - A silence is cut where another witness's lemma begins or ends: it says the same of each
      piece, and a long omission does not swallow the others' readings.
    - Readings whose lemmas share a word go into one note over the union of those lemmas, each
      witness with all it has there: its own readings, its silences, and the base's words where
      it has no note, in its own spelling where it is known (`_own_spelling`). Those at the ends that `agree` does not give it are told in
      `Variant.filled`.
    - A passage given `in full` hangs from one marked word and cannot be widened: it only joins
      a note on that same lemma.
    - A long reading that is not of its lemma stands on its first words (`LONG_LEMMA`), and nothing
      is said of the rest (`LONG_REST_SILENT`), but for the witnesses in `by_hand`."""
    entries, whole = [], []
    for t, vs in parts.items():
        for v in vs:
            if t in v.readings:
                entry = (v.position - len(v.base.split()) + 1, v.position, v, t)
                (whole if t in v.complete else entries).append(entry)
    for n, (a, b, v, t) in enumerate(list(entries)):
        reading = v.readings[t].split()
        if b - a < LONG_LEMMA or not reading \
                or 2 * len(_spelled_pairs(base_words[a - 1:b], reading)) >= b - a + 1:
            continue
        edges = [c for x, y, o, u in entries + whole if u != t and o.readings[u] and x <= b and a <= y
                 for c in (x, y + 1) if a < c <= b]
        if edges:
            c = min(edges)
            lemma = ' '.join(base_words[a - 1:c - 1])
            entries[n] = (a, c - 1, dataclasses.replace(
                v, position=c - 1, base=lemma, lectura={t: _measure(lemma, v.readings[t])}), t)
            if LONG_REST_SILENT or t in by_hand:
                entries.append((c, b, dataclasses.replace(
                    v, base=' '.join(base_words[c - 1:b]), readings={t: ''}, lectura=None,
                    address=None), t))
            report['lectura larga sobre notas de otros, a su principio'] = \
                report.get('lectura larga sobre notas de otros, a su principio', 0) + 1
    for e in list(whole):
        # inside another witness's lemma: a reading of that note (Paṭṭh I.3), for of two notes
        # that share a word, one of them marked, the XML keeps only the first
        if any(o.readings[u] and x <= e[1] and e[0] <= y and (x, y) != e[:2]
               for x, y, o, u in entries):
            whole.remove(e)
            entries.append(e)
            report['escrito entero dentro del lema de otro, como lectura'] = \
                report.get('escrito entero dentro del lema de otro, como lectura', 0) + 1
    spans = []                              # the union of the readings' lemmas
    for a, b in sorted((a, b) for a, b, v, t in entries if v.readings[t]):
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(b, spans[-1][1])
        else:
            spans.append([a, b])
    cuts = set()                            # first word after each cut
    for a, b in [(a, b) for a, b, v, t in entries if not v.readings[t]] \
            + [(a, b) for a, b, _, _ in whole] + [tuple(x) for x in spans]:
        cuts |= {a, b + 1}
    cuts = sorted(cuts)
    starts = [a for a, _ in spans]
    groups = {}                             # (first, last) → siglum → [(first, last, variant)]
    for a, b, v, t in entries:
        pieces = [(a, b)]
        if not v.readings[t]:
            inner = cuts[bisect.bisect_right(cuts, a):bisect.bisect_right(cuts, b)]
            pieces = list(zip([a] + inner, [c - 1 for c in inner] + [b]))
        for x, y in pieces:
            k = bisect.bisect_right(starts, x) - 1
            key = tuple(spans[k]) if k >= 0 and x <= spans[k][1] else (x, y)
            groups.setdefault(key, {}).setdefault(t, []).append((x, y, v))
    out = []
    for (a, b), by_witness in groups.items():
        lemma = ' '.join(base_words[a - 1:b])
        readings, measure, page, address, abbreviate, mark = {}, {}, {}, {}, [], []
        filled = {}
        for t, pieces in by_witness.items():
            pieces.sort(key=lambda e: e[:2])
            words, own, known, k = [], [], set(), a
            for x, y, v in [*pieces, (b + 1, b, None)]:
                gap, mine = base_words[k - 1:x - 1], _own_spelling(t, k, x - 1, base_words)
                known.update(k + i for i, (w, m) in enumerate(zip(gap, mine)) if w != m)
                said = v.readings[t].split() if v else []
                words += gap + said
                own += mine + said
                k = y + 1
            reading = ' '.join(words)
            if reading == lemma:
                continue
            # an insertion is told as one («inserts ti»), and says nothing of the lemma's spelling;
            # a reading with nothing but silences of its own is an omission still
            if FILL_OWN_SPELLING and agree is not None and known \
                    and any(v.readings[t] for _, _, v in pieces) \
                    and not _is_insertion(words, base_words[a - 1:b]):
                reading = ' '.join(own)
                report['palabras de la base con la grafía de la edición'] = \
                    report.get('palabras de la base con la grafía de la edición', 0) + len(known)
            else:
                known = set()
            readings[t] = reading
            if FILL_TOLD and agree is not None:
                ends = _filled((pieces[0][0], max(y for _, y, _ in pieces)), (a, b), t, agree,
                               known)
                if any(ends):
                    if not any(v.readings[t] for _, _, v in pieces):
                        ends += ('abbr.' if any(t in v.abbreviate for _, _, v in pieces) else 'om.',)
                    filled[t] = ends
                    report['relleno que la edición no trae'] = \
                        report.get('relleno que la edición no trae', 0) + 1
            only = pieces[0][2] if len(pieces) == 1 and pieces[0][:2] == (a, b) else None
            measure[t] = ((only.lectura or {}).get(t) if only is not None else None) \
                or _measure(lemma, reading)
            if (any if MIXED_SILENCE_ABBR else all)(t in v.abbreviate for _, _, v in pieces) \
                    and not reading:
                abbreviate.append(t)
            # the mark stands before the FIRST word of the silence, not before each piece
            x, _, v = pieces[0]
            if t in v.mark and x == a == v.position - len(v.base.split()) + 1 and not reading:
                mark.append(t)
            for _, _, v in pieces:
                if (v.page or {}).get(t):
                    page.setdefault(t, v.page[t])
            # an address only for a reading made of the witness's own words, in a row
            printed = [(v.address or {}).get(t) for _, _, v in pieces if v.readings[t]]
            covered = sum(y - x + 1 for x, y, _ in pieces) == b - a + 1
            if printed and all(printed) and covered:
                where = printed[0]
                for nxt in printed[1:]:
                    where = _contiguous(where, nxt)
                if where:
                    address[t] = where
        if not readings:
            continue
        if len({e[:2] for es in by_witness.values() for e in es}) > 1:
            report['notas que se pisaban, en una'] = report.get('notas que se pisaban, en una', 0) + 1
        out.append(Variant(b, lemma, readings, measure, tuple(abbreviate), mark=tuple(mark),
                           page=page or None, address=address or None, filled=filled or None))
    out.sort(key=lambda v: (v.position, -len(v.base.split())))
    return _junta_ms(out, [v for _, _, v, _ in whole]) if whole else out


def _junta_ms(vs: list, ms_variants: list) -> list:
    """Place Ms readings in other witnesses' notes sharing base position
    and lemma, or in their own note. **One note per lemma**: composition
    discards second notes on the same word (`tex._casa`), preventing separate
    placement. Preserve other-witness claims through `tex.poda` (prune Ms-only
    notes separately), `tex._collapse_always` (exclude Ms from other witnesses'
    `throughout` requirements), and `v.l.` clauses (never attach to Ms-only notes)."""
    def join(a, b):
        return {**(a or {}), **(b or {})} or None
    por = {(v.position, v.base): k for k, v in enumerate(vs)}
    out = list(vs)
    for m in ms_variants:
        k = por.get((m.position, m.base))
        if k is None:
            por[(m.position, m.base)] = len(out)    # two witnesses, one lemma: one note
            out.append(m)
            continue
        v = out[k]
        out[k] = dataclasses.replace(
            v, readings={**v.readings, **m.readings}, lectura=join(v.lectura, m.lectura),
            abbreviate=tuple(v.abbreviate) + tuple(x for x in m.abbreviate if x not in v.abbreviate),
            citations=join(v.citations, m.citations), complete=tuple(v.complete) + tuple(m.complete),
            partial=tuple(v.partial) + tuple(m.partial), extent=join(v.extent, m.extent),
            mark=tuple(v.mark) + tuple(m.mark), page=join(v.page, m.page),
            address=join(v.address, m.address), unfolded=join(v.unfolded, m.unfolded))
    return sorted(out, key=lambda v: v.position)


def variantes(txt: dict, report: dict = None,
              sheets: dict = None, aparte: bool = False,
              agree: dict = None, quiet: dict = None, collated: list = None,
              more: dict = None) -> list[Variant]:
    """Collate through CollateX and return witness disagreements.

    First apply the gate: **exclude and report witnesses whose references
    do not identify this unit**. Later filters assume all four columns
    concern one passage.

    Two subsequent filters make the apparatus meaningful:

    - Record claims only where the BASE has a reading. Extra PTS/BJT text
      from neighboring pages belongs to other units, not this unit's variants.
    - Inspect each witness only between its first and last readings.
      Outside coverage its page window has ended; reporting `om.` for
      unreached text would misrepresent absence as omission.
    """
    quiet, collated = (_per_word() if quiet is None else quiet), ([] if collated is None else collated)
    # **Collate Mahāsaṅgīti separately** (2026-10-15): adding it to the other three
    # shifted their CollateX alignment (DN 2 lost 15 readings and gained 29).
    # Separate collation preserves Cᵉ/Eᵉ/Sᵉ claims exactly; merge Ms claims
    # into notes sharing the same word (`_junta_ms`),
    # without changing other witnesses' claims.
    if 'ms' in txt and BASE in txt and BASE != 'ms' and any(
            e in txt for e in WITNESSES if e not in (BASE, 'ms')):
        own = agree is None
        agree = _per_word() if own else agree
        vs = variantes({e: t for e, t in txt.items() if e != 'ms'}, report, sheets,
                       agree=agree, quiet=quiet, collated=collated, more=more)
        propio, ms_agree, ms_quiet, su_puesto = {}, _per_word(), _per_word(), []
        ms_variants = variantes({BASE: txt[BASE], 'ms': txt['ms']}, propio, sheets,
                                aparte=True, agree=ms_agree, quiet=ms_quiet, collated=su_puesto)
        if report is not None:               # no report asked for: nothing to merge into
            _report_total(report, propio)
        _merge_per_word(agree, ms_agree)
        _merge_per_word(quiet, ms_quiet)
        collated.extend(su_puesto)           # `Ms` when the gate let the Mahāsaṅgīti in
        out = _junta_ms(vs, ms_variants)
        if MS_ONLY_REFERRED:
            out = _referred_ms_only(out, vs, txt)
        out = _reading_exceptions(out, sheets)
        if own and report is not None:
            _ends_not_reached(quiet, len(_for_collation(txt[BASE]).split()), collated, report)
        return _with_concord(out, agree, quiet, collated, report) if own and CONCORD else out
    from collatex import Collation, collate
    # C aligner, when compiled, unless `FOUREDITIONS_ALINEADOR=python`
    cython_aligner.enable_if_applicable()
    own_agree = agree is None
    agree = _per_word() if own_agree else agree
    if report is None:
        report = {}
    if BASE not in txt:
        return []
    order, discarded = [BASE], {}
    for e in WITNESSES:
        if e == BASE or e not in txt:
            continue
        if e == 'pts' and JA_GATE in report:
            order.append(e)             # passed in `texts`, against verses (`_pts_ja`)
            continue
        if e in LINE_VV_REFERRAL and (e, txt[e]) in _LINE_WHOLE_REFERRAL:
            continue                    # sends the whole unit to the Vimānavatthu: `referred` below
        s, unido = gate_score(txt[BASE], txt[e])
        if s < WITNESS_THRESHOLD and e == 'pts' and PTS_GATE_EXPANDED:
            s2 = _expanded_overlap(txt[BASE], txt[e], sheets)
            if s2 >= WITNESS_THRESHOLD:
                report['pts: admitida por su texto expandido'] = [round(s, 3), round(s2, 3)]
                s = s2
        if s < WITNESS_THRESHOLD and e == 'pts' and txt[BASE] in _GATE_ADMITTED:
            report['pts: admitida por excepción de la puerta'] = round(s, 3)
            s = WITNESS_THRESHOLD
        if s < WITNESS_THRESHOLD and e == 'pts' and PTS_SHORT_GRAMS and txt[e] in _SHORT_ADMITTED:
            report['pts: admitida por fragmentos de letras (unidad corta)'] = round(s, 3)
            s = WITNESS_THRESHOLD
        if s < WITNESS_THRESHOLD and unido is not None and unido >= WITNESS_THRESHOLD:
            report[f'{SIGLUM[e]}: admitida con sus divisiones unidas'] = [round(s, 3), round(unido, 3)]
            s = unido
        if s < WITNESS_THRESHOLD:
            discarded[SIGLUM[e]] = round(s, 3)
        else:
            order.append(e)
    if discarded:
        report.setdefault('testigos descartados', {}).update(discarded)
    if len(order) < 2:
        return []
    # Count each edition's abbreviations before removing marks,
    # preserving information lost by excluding them from collation.
    peyyala = {SIGLUM[e]: n for e in order if (n := count_peyyala(txt[e]))}
    if peyyala:
        report['peyyāla'] = peyyala
    base_txt = _for_collation(txt[BASE])
    global _UNIT_CUT, _UNIT_NASAL_CUT
    _UNIT_CUT = _TRUNCATIONS.get(txt.get('pts'), frozenset()) if PRINTED_TRUNCATION \
        else frozenset()
    _UNIT_NASAL_CUT = _NASAL_CUTS.get(txt.get('pts'), frozenset()) if PRINTED_TRUNCATION else frozenset()
    prepared = {}
    for e in order:
        if e == BASE:
            continue
        elision = _ELISIONS.get(txt[e], frozenset()) if PRINTED_ELISION and e == 'pts' else frozenset()
        other = {canonical_sandhi(w) for o in order if o != e
                 for w in _for_collation(txt[o]).split()} if elision else frozenset()
        t = _with_origins(txt[e], _address_sheets(sheets, e))
        if FEER_EXPANSION and e == 'pts' and txt[e] in _FEER_DEVELOPED:
            t = _feer_marked(t, _FEER_DEVELOPED[txt[e]])
        t = _join_divisions(base_txt, _for_collation_words(t), report, elision, other)
        trimmed = _window_exception(t, sheets, e, report)
        if trimmed is None:
            trimmed = bounded(base_txt, t, e, report, (sheets or {}).get(UNIT_ID)) \
                if AUTO_BOUNDS and e in AUTO_BOUNDS_FOR else trim_window(base_txt, t)
            if TRIM_UNANCHORED and e in TRIM_UNANCHORED_FOR and len(trimmed.split()) == len(t.split()):
                trimmed = _unanchored(base_txt, trimmed, report, SIGLUM[e],
                                      (sheets or {}).get(UNIT_ID))
            if TRIM_TRAILING_TITLES:
                # also after the aligner: an end it rejected keeps the next rule (Vin I.24, Eᵉ)
                titled = _trailing_titles(base_txt, trimmed, e, (sheets or {}).get(UNIT_ID))
                if AUTO_BOUNDS and e in AUTO_BOUNDS_FOR:
                    uid = (sheets or {}).get(UNIT_ID)
                    titled = _titled_past_own(base_txt, trimmed, titled, SIGLUM[e], uid)
                    if _title_takes_own(base_txt, trimmed, titled, SIGLUM[e], uid, report):
                        titled = trimmed
                trimmed = titled
            if AUTO_BOUNDS and AUTO_BOUNDS_SETTLE and e in AUTO_BOUNDS_FOR:
                trimmed = _settled(base_txt, t, trimmed, SIGLUM[e],
                                   (sheets or {}).get(UNIT_ID), report)
        sobra = len(t.split()) - len(trimmed.split())
        if sobra:
            report['palabras de ventana recortadas'] = \
                report.get('palabras de ventana recortadas', 0) + sobra
        _overlong(base_txt, trimmed, SIGLUM[e], report)
        prepared[SIGLUM[e]] = trimmed
    collated.extend(prepared)             # the witnesses collated in this call, after the gate

    # Record each witness's preceding abbreviation word BEFORE removing
    # the still-visible mark.
    tras = {SIGLUM[e]: abbreviate_after(txt[e]) for e in order}
    # …likewise base abbreviation positions (phase 3, PLAN-collate-norma.md).
    marks = base_marks(txt[BASE])
    # Witness text with marks, only when needed for an `in full` candidate,
    # once per witness.
    _facts = {}
    _por_sigla = {SIGLUM[e]: e for e in order}

    def con_marcas(siglum):
        if siglum not in _facts:
            e = _por_sigla[siglum]
            other = {canonical_sandhi(w) for o in order if o != e
                     for w in _for_collation(txt[o]).split()} if e == 'pts' else None
            _facts[siglum] = _WithMarks(text_with_marks(txt[e], base_txt, other))
        return _facts[siglum]
    # …and each mark's extent, which the preceding word cannot establish.
    # The colony walks all four editions together; an abbreviating witness
    # rejoins where the others rediscover it. Repeated formulas within a
    # span make similarity unable to distinguish occurrences,
    # while subsequent traversal can.
    # Walk only editions actually containing this unit. Particularly important
    # for Cᵉ, whose page pointers fail in many books —the gate excludes
    # 98 of 165 units—: an ant traversing another forest finds spurious
    # reunions and declares invented spans.
    # Reuse the gate already passed rather than repeating its threshold.
    admitted = {e: t for e, t in txt.items() if e in order}
    # Two span-location methods, preferring CONTENT evidence. Expanded witness
    # text contains the skipped passage, avoiding ambiguous joins when
    # aligning with the base —where repeated formulas deprive the swarm
    # of a discriminating criterion. Expanded text only locates the span;
    # it never enters the apparatus. Without a built index,
    # expansion is unavailable and the swarm walks.
    from foureditions.alignment import expansion as _exp
    from foureditions.alignment import index as _ind
    base_palabras = _for_collation(txt[BASE]).split()
    #
    # Use BOTH and combine. Distinct evidence, not redundancy: swarm evidence
    # starts from the mark and rejoining location; expansion from the witness's
    # own text written on another page. Each reaches cases the other misses.
    # The first attempt replaced one with the other and worsened measured
    # omission rates: Eᵉ 58 % → 61 %, Cᵉ 58 % → 66 %,
    # losing spans detected
    # only by the swarm.
    walkers = []
    spans = {SIGLUM[e]: list(t) for e, t in
              colony.swarm(admitted, BASE, _walk_sheets(sheets), walkers).items()}
    # Report unlocated spans and causes. Otherwise failures are invisible:
    # the edition abbreviates, the apparatus prints `om.`, and nothing states
    # that abbreviation was known but its extent unknown.
    sin_alcance = {}
    for h in walkers:
        lost = [p for p in h.unclosed
                    if p.cause in ('no se sabe dónde vuelve', 'se acaba la base')]
        if lost:
            sin_alcance[SIGLUM[h.edicion]] = len(lost)
    if sin_alcance:
        report['abrevia sin alcance conocido'] = sin_alcance
    # **Each mark's location in BASE words**: mandatory label inspection
    # (Jorge, 2026-08-16: "is there no mandatory label inspection in the flow?").
    # Previously absent: `abbreviate_after` supplies WORDS, so silence was labeled
    # abbreviation if the last read word carried a mark anywhere in the text
    # —671 occurrences versus 144 actual marks. Require the mark
    # WHERE silence
    # begins.
    #
    # No expensive coordinate conversion: ants already record stops in base
    # coordinates, the same counted by `_collate`. Use both closed spans
    # (`memory`) and unclosed stops (`unclosed`):
    # a mark remains a mark
    # even without a known endpoint.
    stops = {}
    for h in walkers:
        sites = {r.desde for r in h.memory}
        sites |= {p.base for p in h.unclosed if p.base >= 0
                  and not (NEIGHBOUR_MARKS_OUT and p.cause == 'marca de la unidad vecina')}
        if sites:
            stops[SIGLUM[h.edicion]] = sites
    entries = {SIGLUM[h.edicion]: h.entry for h in walkers if h.entry}
    if entries:
        report['palabras de sobra por delante'] = entries
    if _ind.exists():
        for e in order:
            # search index (`indice.py`) lacks Mahāsaṅgīti:
            # only the colony locates its abbreviations
            if e == BASE or e == 'ms':
                continue
            propias = tuple(r for r, _ in _walk_sheets(sheets).get(e, []))
            count_exp = {}
            ts = _exp.spans_in_base(base_palabras, txt[e], e, propias,
                                     report=count_exp)
            if count_exp.get('sin abrir'):
                # ANOTHER count of the same marks, not added to the count above:
                # swarm enumerates stops, expansion enumerates marks not found
                # written out. Addition would double-count overlap;
                # declare separately under distinct names.
                report.setdefault('peyyāla que no se abre', {})[SIGLUM[e]] = \
                    count_exp['sin abrir']
            if ts:
                report['tramos por expansión'] = \
                    report.get('tramos por expansión', 0) + len(ts)
                spans[SIGLUM[e]] = sorted(set(spans.get(SIGLUM[e], []) + ts))

    # Whole collation costs quadratically; block collation nearly sums its
    # parts' costs. Anchor cuts occur where all four agree,
    # preventing split variants.
    # …one table per witness (`WITNESSES_APART`), or one for all.
    apart = WITNESSES_APART and not aparte
    tables = _tables_apart(base_txt, prepared) if apart \
        else [(tuple(prepared), _long_spans_cut(blocks(base_txt, prepared, aparte=aparte)))]
    if max(len(chunks) for _, chunks in tables) > 1:
        report['bloques cotejados'] = max(len(chunks) for _, chunks in tables)
    # Carry `topes` between blocks like `ultimo`: a span bounded in one block
    # must not return complete in the next,
    # where excess formerly accumulated.
    # Witness marks in their collation-word coordinates, by block:
    # boundary marks belong to the block containing their preceding word.
    todas_las_marcas = {s: witness_marks(txt[_por_sigla[s]], base_txt, t)
                        for s, t in prepared.items()}
    if any(todas_las_marcas.values()):
        report['marcas en el texto cotejado'] = {
            s: len(m) for s, m in todas_las_marcas.items() if m}
    # Source page for each page-cited witness word; source segment for
    # segment-cited Mahāsaṅgīti (`mn1:3.2`).
    pages_t = {s: witness_pages((sheets or {}).get(_por_sigla[s]), t)
                 for s, t in prepared.items() if _por_sigla[s] in ('pts', 'bjt', 'ms', 'ke')}
    # sheet words by citation, to check each reading at its address
    all_sheets = [(ref, text) for s in prepared
                  for ref, text in _address_sheets(sheets, _por_sigla[s]) or ()]
    sheet_words = _words_fast.Sheets(all_sheets, _vocab_fast.Vocab()) \
        if WORDS_IN_C and _words_fast is not None else \
        {ref: text.split() for ref, text in all_sheets}
    # PTS words originating in database braces (absent from print).
    braces_t = {s: witness_braces((sheets or {}).get('pts'),
                                      (sheets or {}).get(WITHOUT_BRACES), t)
                for s, t in prepared.items()
                if _por_sigla[s] == 'pts' and not BRACES_ARE_READING}
    limits, parts = {}, {}
    if not aparte:                  # the Mahāsaṅgīti's pass adds to the unit's, does not clear it
        _OTHER_TEXT.clear()
        _SAME_TEXT.clear()
    if FUSION_KEEPS_CELLS:
        _CF_CELL_TEXT.clear()
    global _CE_UNIT
    _CE_UNIT = {'base': base_txt.split(), 'wit': {s: t.split() for s, t in prepared.items()},
                'marks': {s: set(m) for s, m in todas_las_marcas.items()}} if MISALIGNED_EXEMPT else None
    leidas = {s: 0 for s in prepared}
    for ts, chunks in tables:
        out, shift, last = [], 0, {}
        block_starts = set()     # CF: first base position of each block
        # a witness apart fills maps of its own: the repairs of `_coherence` read them, and must
        # not find there what another edition has
        agree_t, quiet_t = (_per_word(), _per_word()) if apart else (agree, quiet)
        for k, (base_segment, segs) in enumerate(chunks):
            block_starts.add(shift)
            if _CE_UNIT is not None:
                _CE_UNIT['offset'] = dict(leidas)   # CE: witness words before this block
            marks_t = {}
            pages = {s: (l, leidas[s]) for s, l in pages_t.items() if l}
            braces = {s: (l, leidas[s]) for s, l in braces_t.items() if any(l)}
            for s, segment in segs.items():
                n = len(segment.split())
                marks_t[s] = [m - leidas[s] for m in todas_las_marcas.get(s, ())
                               if leidas[s] < m <= leidas[s] + n]
                leidas[s] += n
                if isinstance(segment, _Uncollated):
                    # witness left uncollated in this span (`blocks`): report and
                    # skip its words to preserve subsequent positions
                    leidas[s] += segment.skipped
                    if segment.skipped:
                        report.setdefault('testigo sin cotejar en un tramo', {})[s] = \
                            report.get('testigo sin cotejar en un tramo', {}).get(s, 0) \
                            + segment.skipped
            # **Do not collate empty witnesses within a block** (2026-10-29): PTS Jātaka has only
            # verses, while VRI Kuṇāla (Ja 536) contains intervening prose absent from that PTS.
            # CollateX rejects empty witnesses. Make no claims about them there.
            vacios = [s for s, segment in segs.items() if not segment.split()]
            if vacios:
                report['bloques sin el testigo'] = report.get('bloques sin el testigo', 0) + len(vacios)
                segs = {s: segment for s, segment in segs.items() if segment.split()}
                if not segs:
                    shift += len(base_segment.split())
                    continue
            vs, last = _collate(base_segment, segs, report, tras, last, shift,
                                 primero=(k == 0), postrero=(k == len(chunks) - 1),
                                 tramos=spans, topes=limits, paradas=stops,
                                 marcas=marks, con_marcas=con_marcas,
                                 marcas_t=marks_t, paginas=pages, llaves=braces,
                                 sheet_words=sheet_words, agree=agree_t, quiet=quiet_t, free=apart)
            out.extend(vs)
            shift += len(base_segment.split())

        # Transposition is not multiple substitutions. Prune and declare it like
        # abbreviation: "Eᵉ reads *uttarāya* where base has *pacchimāya*"
        # is false when an identical list is reordered.
        # Rare —one three-entry span among 8,526 locations in 48 units—, but false
        # in all three entries, justifying treatment.
        for s, moved in transposed(out).items():
            n = 0
            for a, b in moved:
                for k in range(a, b + 1):
                    if s not in out[k].readings:
                        continue        # unrelated to permutation: leave unchanged and uncounted
                    l = dict(out[k].readings)
                    l.pop(s)
                    out[k] = dataclasses.replace(out[k], readings=l)
                    n += 1
            report.setdefault('transpone', {})[s] = \
                report.get('transpone', {}).get(s, 0) + n
        parts[ts] = (out, agree_t, quiet_t, block_starts)
    # once for all the witnesses, so that an exception is counted once; with the witnesses apart,
    # once their notes are joined: only then does a note end where the exception names it
    together = [v for p in parts.values() for v in p[0]]
    if not apart:
        together = _note_exceptions(together, base_txt.split(), (sheets or {}).get(UNIT_ID), report)
    for ts, (vs, agree_t, quiet_t, block_starts) in parts.items():
        out, together = together[:len(vs)], together[len(vs):]
        out = _coherence(out, report, agree_t, quiet_t, block_starts) if FUSION_KEEPS_CELLS \
            else _coherence(out, report)
        if TRUNCATED_OUT:
            out = _withdraw_truncated(out, report)
        parts[ts] = [v for v in out if v.readings]
        if apart:
            parts[ts] = [_trim_apart(v, ts[0], agree_t, quiet_t) for v in parts[ts]]
        if TELL_LEFT_OUT and len(ts) == 1:
            t = ts[0]
            parts[ts] = _tell_left_out(parts[ts], t, prepared[t].split(), base_txt.split(), marks,
                                       todas_las_marcas.get(t) or (), agree_t, quiet_t, sheet_words, pages_t.get(t),
                                       (sheets or {}).get(UNIT_ID), report)
        if HEADINGS_OFF_READINGS and ts == (SIGLUM['ms'],):
            parts[ts] = [w for v in parts[ts]
                         if (w := _headings_off(v, ts[0], sheet_words, agree_t, quiet_t, report)) is not None]
        if TITLE_NOTE_APART and (apart or ts == (SIGLUM['ms'],)):
            parts[ts] = [w for v in parts[ts]
                         for w in _title_apart(v, ts[0], sheet_words, agree_t, quiet_t, report)]
        if apart:
            _merge_per_word(agree, agree_t)
            _merge_per_word(quiet, quiet_t)
    for sig, own in (more or {}).items() if apart else ():
        # a witness collated on a path of its own (`own_path`): siglum → `patthana_align.OfEdition`
        parts[(sig,)] = own.variants
        _merge_per_word(agree, own.agree)
        _merge_per_word(quiet, own.quiet)
        _OTHER_TEXT.update(own.other)
        collated.append(sig)
    unit = (sheets or {}).get(UNIT_ID)
    out = _join_apart({ts[0]: vs for ts, vs in parts.items()}, base_txt.split(), report,
                      {sig for u, sig in NOTE_EXCEPTIONS if u == unit}, agree) \
        if apart else parts[tuple(prepared)]
    if apart:
        out = [v for v in _note_exceptions(out, base_txt.split(), unit, report) if v.readings]
    _silences_by_hand(out, unit, quiet)
    if PTS_EXPLICIT_REPEAT and 'pts' in order and txt.get('pts') in _BORROWED:
        out = _mark_referred(out, base_txt.split(), txt['pts'], report)
    for e in LINE_VV_REFERRAL:         # the whole unit is referred: Petavatthu → Vimānavatthu
        if (e, txt.get(e)) in _LINE_WHOLE_REFERRAL:
            out = _mark_referred_line(out, e, report)
    if PTS_JA_REFERRAL and 'pts' not in txt and txt.get(BASE) in _JA_REFERRED:
        ee = SIGLUM['pts']
        out = [dataclasses.replace(v, referred=tuple(v.referred or ()) + (ee,)) for v in out]
        report['pts: notas en pasajes remitidos'] = len(out)
    if FEER_EXPANSION and txt.get('pts') in _FEER_DEVELOPED:
        out = _feer_silences(out, txt['pts'], _FEER_DEVELOPED[txt['pts']], report)
    if NIDANA_OPENING and txt.get('pts') in _NIDANA_OPENING:
        out = _nidana_reading(out, base_txt, _NIDANA_OPENING[txt['pts']],
                              _address_sheets(sheets, 'pts'), agree, quiet, report)
    if 'pts' in txt and txt.get(BASE) in _EE_ABBREVIATED_REST:
        _abbreviated_rest(base_txt, quiet, agree)
        report['pts: resto abreviado tras lo impreso'] = 1
    if 'pts' in txt and txt.get(BASE) in _EE_ABBREVIATED_WHOLE:
        ee = SIGLUM['pts']
        n = sum(1 for v in out if ee in v.readings)
        out = [dataclasses.replace(v, readings={k: x for k, x in v.readings.items() if k != ee})
               for v in out]
        out = [v for v in out if v.readings]
        for p in range(1, len(base_txt.split()) + 1):
            (agree.get(p) or {}).pop(ee, None)
            quiet.setdefault(p, {})[ee] = 'abbr.'
        report['pts: la PTS abrevia toda la unidad'] = n
    out = _reading_exceptions(out, sheets)
    if HEAD_WORD_APART:
        out = _head_word_apart(out, report)
    if own_agree:
        _ends_not_reached(quiet, len(base_txt.split()), collated, report)
    return _with_concord(out, agree, quiet, collated, report) if own_agree and CONCORD else out


#: **Readings left out by hand** (2026-12-12; Jorge: «arregla los empeoramientos, de manera
#: individual y excepcional en el código, aunque sea hardcoded»): `unit → {(siglum, lemma)}`.
#: Paṭṭh I.3: with Cᵉ's titles in its text (`CE_TITLES_IN`), CollateX set 3,003 words of the
#: avigata section, which the BJT writes in full and the VRI abridges, against the VRI's one word
#: «avigatasabhāgaṃ»; the publication of 2026-12-07 had no note there.
READING_EXCEPTIONS = {
    'Paṭṭh I.3': {('Ce', 'avigatasabhāgaṃ')},
}


def _reading_exceptions(out: list, sheets: dict) -> list:
    drop = READING_EXCEPTIONS.get((sheets or {}).get(UNIT_ID))
    if not drop:
        return out
    out = [dataclasses.replace(v, readings={k: x for k, x in v.readings.items()
                                             if (k, v.base) not in drop}) for v in out]
    return [v for v in out if v.readings]


_LONG = str.maketrans({'ā': 'a', 'ī': 'i', 'ū': 'u', 'Ā': 'A', 'Ī': 'I',
                         'Ū': 'U',
                         # unify nasals too: `ariyasaccaṃ` and `ariyasaccam` are
                         # alternate spellings of one word; without this,
                         # check (b) missed its motivating case.
                         'ṃ': 'm', 'ṁ': 'm', 'ñ': 'n', 'ṅ': 'n', 'ṇ': 'n'})


def _skeleton(word: str) -> str:
    """Reduce words to a skeleton for containment checks.

    Remove retroflex dots (existing `_without_point`) and vowel length:
    minimal normalization recognizing `isigili` within `isigilītveva`.
    Fusion is not literal concatenation —`i` lengthens before the doubled
    consonant—, so literal comparison misses it.
    """
    return _without_point((word or '').lower().translate(_LONG))


def _merge(first: str, second: str, word: str) -> bool:
    """Does this witness word concatenate BOTH base words?

    **Require the complete second ending** (`nando` in `ānandanando`,
    `tveva` in `aññākoṇḍaññotveva`), but only initial letters of the first
    word: fusion preserves neither end exactly.

    | base | witness | change to first part |
    |---|---|---|
    | `isigili` + `tveva` | `isigilītveva` | `i` lengthens |
    | `ānando` + `nando` | `ānandanando` | `o` becomes `a` |
    | `aññāsikoṇḍañño` + `tveva` | `aññākoṇḍaññotveva` | syllable `si` disappears |

    Initially requiring both exact endings missed the last two cases.
    Requiring both ends prevents invented pairs: formulaic text has many
    words starting with the lemma, few also ending with its successor.
    """
    a, b, x = _skeleton(first), _skeleton(second), _skeleton(word)
    if len(b) < 4 or len(x) < max(6, len(b) + 3) or not x.endswith(b):
        return False
    pref = 0
    while pref < min(len(a), len(x)) and x[pref] == a[pref]:
        pref += 1
    return pref >= min(len(a) - 1, 4) and pref + len(b) <= len(x) + 1


#: CE (revised Cᵉ-regression plan, 2026-11-26, §9): exemption of a reading that is the one-word lemma divided in two,
#: by the witness's own evidence.
MISALIGNED_EXEMPT = True
CE_INTERIOR = (1, 3)
CE_CONTEXT = (2, 12)
#: unit-level texts for the context check, set by `variantes` before the blocks (base words, witness
#: words with their origins, witness mark positions in its collation words).
_CE_UNIT = None


def _ce_eq(w, b, t):
    """Context token equivalence: Jorge's identity list (`same_reading`), nothing new."""
    return same_reading(str(w), str(b), t)


def _ce_exempt(base, v, position, t, report, consumed=None):
    """Evidence that witness `t`'s cell `v` (one base word, 3..5 witness words) is the lemma divided in
    two complete fragments with 1..3 interior words, at THIS place. Returns True (exempt) or False, and
    records the evidence or the reason for abstaining under `report`."""
    def no(reason, **kw):
        report.setdefault('exención CE abstenida', []).append(dict(base=str(base).strip(), t=t, reading=str(v),
                                                                  motivo=reason, **kw))
        return False
    base_s, words = str(base).strip(), str(v).split()
    if len(base_s.split()) != 1:
        return no('lema de más de una palabra')
    if not CE_INTERIOR[0] <= len(words) - 2 <= CE_INTERIOR[1]:
        return no('palabras interiores fuera de 1..3')
    if not _merge(words[0], words[-1], base_s):
        return no('la partición en dos fragmentos completos no se demuestra (_merge)')
    sk_b, sk_last = _skeleton(base_s), _skeleton(words[-1])
    corte = len(sk_b) - len(sk_last)
    particion = (sk_b[:corte], sk_b[corte:])
    # first extreme = first fragment COMPLETE: same letters (skeleton) except at most the last one
    # (the junction vowel `_merge` already admits: `ānando` + `nando` → `ānandanando`)
    f1, w0 = particion[0], _skeleton(words[0])
    comun = 0
    while comun < min(len(f1), len(w0)) and f1[comun] == w0[comun]:
        comun += 1
    if not f1 or abs(len(f1) - len(w0)) > 1 or comun < max(len(f1), len(w0)) - 1:
        return no('el primer extremo no es el primer fragmento completo', particion=particion, extremo=words[0])
    U = _CE_UNIT
    if not U or t not in U['wit']:
        return no('sin textos de la unidad')
    bw, ww, marks = U['base'], U['wit'][t], U['marks'].get(t, set())
    p = position - 1                     # Variant.position is 1-based (as `_hush`)
    if not 0 <= p < len(bw) or str(bw[p]) != base_s:
        return no('posición de base incoherente')
    origins = [origin_of(w) for w in words]
    if all(origins):
        j = next((k for k in range(len(ww) - len(words) + 1)
                  if all(origin_of(ww[k + i]) == origins[i] for i in range(len(words)))), None)
        como = 'origen'
    else:
        # position: witness words read before this block plus those of the block's earlier rows
        off = (U.get('offset') or {}).get(t)
        j = None if off is None or consumed is None else off + consumed
        como = 'posición'
        if j is not None and [str(x) for x in ww[j:j + len(words)]] != [str(x) for x in words]:
            j = None
    if j is None:
        return no('la celda no se localiza en el texto del testigo (ni por origen ni por posición)')
    m = len(words)
    for k in range(CE_CONTEXT[0], CE_CONTEXT[1] + 1):
        if p - k < 0 or p + 1 + k > len(bw) or j - k < 0 or j + m + k > len(ww):
            return no('faltan tokens de contexto', k=k)
        if any(j - k < mk < j + m + k for mk in marks):
            return no('marca de abreviación del testigo dentro del contexto', k=k)
        before, after = bw[p - k:p], bw[p + 1:p + 1 + k]
        if not all(_ce_eq(ww[j - k + i], before[i], t) for i in range(k)) \
                or not all(_ce_eq(ww[j + m + i], after[i], t) for i in range(k)):
            return no('el contexto del testigo no corresponde al de la base', k=k)
        en_base = [q for q in range(k, len(bw) - k)
                   if str(bw[q]) == base_s and [str(x) for x in bw[q - k:q]] == [str(x) for x in before]
                   and [str(x) for x in bw[q + 1:q + 1 + k]] == [str(x) for x in after]]
        rd = [str(x) for x in words]
        en_testigo = [q for q in range(k, len(ww) - m - k + 1)
                      if [str(x) for x in ww[q:q + m]] == rd
                      and all(_ce_eq(ww[q - k + i], before[i], t) for i in range(k))
                      and all(_ce_eq(ww[q + m + i], after[i], t) for i in range(k))]
        if len(en_base) == 1 and len(en_testigo) == 1:
            if en_base != [p] or en_testigo != [j]:
                return no('la única pareja compatible no es esta', k=k)
            report.setdefault('exención CE', []).append(dict(
                base=base_s, t=t, reading=str(v), particion=particion, interiores=words[1:-1],
                k=k, contexto_antes=[str(x) for x in before], contexto_despues=[str(x) for x in after],
                posicion_base=position, inicio_testigo=j, localizada_por=como,
                equivalencias='_merge/_skeleton (sin puntos de retroflejas, cantidad vocálica, nasales) para la '
                              'partición; same_reading (lista de Jorge) para el contexto'))
            return True
        if not en_base or not en_testigo:
            return no('sin pareja compatible', k=k)
    return no('ambigüedad persistente con 12 tokens por lado')


#: CF (revised Cᵉ-regression plan, 2026-11-26, §8): fusion keeps every witness's correspondences of BOTH cells.
FUSION_KEEPS_CELLS = True
#: Rule (b) of `_coherence` (absorbed reading) acts only when the next entry reports the extra word
#: omitted, as its docstring says (2026-11-27; before, a witness reading the next base word as the
#: base also triggered it, and a repeated word it prints was lost).
ABSORBED_NEEDS_OMISSION = True
#: …and only when the next entry stands at most this many words after (2026-12-22,
#: docs/PLAN-omisiones.md, 2b): the next entry of the list may be fifty words away, and `vā ca` on `vā`
#: took away the omission of a `ca` that is not there. Two and not one: DN 27, Sᵉ and Kᵉ `kho vāseṭṭhā
#: te` for `kho te vāseṭṭha`, where they print the word and do not omit it. `None`: any, as before.
ABSORBED_REACH = 2
#: (base position, siglum) → the witness's own text in a ONE-word row where `_hush` wrote `OTHER` (text
#: that was not made a reading): its real tokens, for the fusion. Reset by `variantes`.
_CF_CELL_TEXT = {}


def _cell_part(entry, s, agree, quiet):
    """What witness `s` reads on this single-word entry, from the entry and the per-word map the
    rows' loop wrote (`agree`, `quiet`, `_hush`): ('lee', tokens), ('silencio', '') or
    ('sin_dato', code). The base by Jorge's list gives the base's own tokens; an omission the loop
    declared gives silence; `fuera`, `otro`, `abbr.` or no datum give no tokens."""
    rd = entry.readings or {}
    if s in rd:
        return ('lee', rd[s]) if rd[s] else ('silencio', '')
    p = entry.position
    if s in ((agree or {}).get(p) or {}):
        return ('lee', str(entry.base).strip())
    q = ((quiet or {}).get(p) or {}).get(s)
    if q == 'om.':
        return ('silencio', '')
    texto = _CF_CELL_TEXT.get((p, s))
    if q == 'otro' and texto:
        return ('lee', texto)        # the witness's own tokens in that cell (not made a reading)
    return ('sin_dato', q or 'sin dato')


def _contiguous(x, y):
    """Address of `x` followed by `y` when both are in one sheet and y starts right after x ends."""
    if not x or not y:
        return None
    (rx, ex), (ry, sy) = x['end'], y['start']
    if rx != ry or sy != ex + 1:
        return None
    return {'start': x['start'], 'end': y['end'],
            'check': x['check'] if x['check'] == y['check'] else 'transformed'}


def _fuse_cells(v, w, t, fused, keep_from, report, agree=None, quiet=None, block_starts=None,
                alternative=False):
    """Merged entry over `v.base w.base` for a fusion of witness `t` (reading `fused`), or `None` to
    abstain (both original entries are kept). Every other witness: ordered concatenation of what it
    reads on each cell; agreement with the base on both cells leaves it out; no reading is dropped,
    none is fabricated."""
    a, b = str(v.base).strip(), str(w.base).strip()
    if w.position != v.position + 1:
        report['coherencia: fusión abstenida (no contigua)'] =             report.get('coherencia: fusión abstenida (no contigua)', 0) + 1
        return None
    if block_starts is None or w.position in block_starts:
        report['coherencia: fusión abstenida (bloques distintos)'] =             report.get('coherencia: fusión abstenida (bloques distintos)', 0) + 1
        return None
    if alternative:
        report['coherencia: fusión abstenida (dos ubicaciones compatibles)'] =             report.get('coherencia: fusión abstenida (dos ubicaciones compatibles)', 0) + 1
        return None
    if agree is None or quiet is None:
        report['coherencia: fusión abstenida (sin mapa por palabra)'] =             report.get('coherencia: fusión abstenida (sin mapa por palabra)', 0) + 1
        return None
    base_siglum = SIGLUM[BASE]
    sigla = (set(v.readings or {}) | set(w.readings or {})
             | set((agree.get(v.position) or {})) | set((agree.get(w.position) or {}))
             | set((quiet.get(v.position) or {})) | set((quiet.get(w.position) or {}))) - {t, base_siglum}
    readings, address, page = {t: fused}, {}, {}
    va, wa = dict(v.address or {}), dict(w.address or {})
    if t in va or t in wa:
        address[t] = va.get(t) or wa.get(t)
    vp, wp = dict(v.page or {}), dict(w.page or {})
    if t in vp or t in wp:
        page[t] = vp.get(t) or wp.get(t)
    for s in sorted(sigla):
        k1, p1 = _cell_part(v, s, agree, quiet)
        k2, p2 = _cell_part(w, s, agree, quiet)
        if k1 == 'sin_dato' or k2 == 'sin_dato':
            if k1 == k2 and p1 == p2:
                continue                # same state on both cells (e.g. outside coverage): nothing to say
            report['coherencia: fusión abstenida (cobertura parcial)'] = \
                report.get('coherencia: fusión abstenida (cobertura parcial)', 0) + 1
            return None
        merged = ' '.join(x for x in (p1, p2) if x)
        if merged == f'{a} {b}' and k1 == k2 == 'lee' and s not in (v.readings or {}) and s not in (w.readings or {}):
            continue                     # agrees with the base on both words
        if k1 == k2 == 'silencio':
            readings[s] = ''
            continue
        readings[s] = merged
        in1, in2 = s in (v.readings or {}) and bool(v.readings[s]), s in (w.readings or {}) and bool(w.readings[s])
        if in1 and in2:
            ad = _contiguous(va.get(s), wa.get(s))
            if ad:
                address[s] = ad
        elif in1 and k2 == 'silencio':
            if va.get(s):
                address[s] = va[s]
        elif in2 and k1 == 'silencio':
            if wa.get(s):
                address[s] = wa[s]
        # a reading built with base tokens on one cell has no witness address for that part: none written
        for d in (vp, wp):
            if s in d and s not in page:
                page[s] = d[s]
    report['coherencia: fusión con lecturas conservadas'] = \
        report.get('coherencia: fusión con lecturas conservadas', 0) + 1
    import dataclasses as _dc
    return _dc.replace(keep_from, base=f'{a} {b}', position=max(v.position, w.position), readings=readings,
                       lectura=None, address=address or None, page=page or None,
                       mark=tuple(dict.fromkeys(tuple(v.mark or ()) + tuple(w.mark or ()))),
                       complete=tuple(dict.fromkeys(tuple(v.complete or ()) + tuple(w.complete or ()))),
                       partial=tuple(dict.fromkeys(tuple(v.partial or ()) + tuple(w.partial or ()))),
                       extent={**(w.extent or {}), **(v.extent or {})} or None,
                       abbreviate=tuple(dict.fromkeys(tuple(v.abbreviate or ()) + tuple(w.abbreviate or ()))))


def _other_location(vs, i, t, reading, cell):
    """Is there a second pair, sharing the cell `cell` (i or i+1) that carries `reading`, where the
    witness is silent on the other neighbour and `_merge` also holds? Then the data fit two
    locations and the fusion abstains (§8)."""
    if cell == i:
        j = i - 1                        # pair (i-1, i): reading on i, silence on i-1
        if j < 0:
            return False
        u = vs[j]
        if len(str(u.base).split()) != 1 or u.position + 1 != vs[i].position:
            return False
        return (u.readings or {}).get(t) == '' and _merge(str(u.base).strip(), str(vs[i].base).strip(), reading)
    j = i + 2                            # pair (i+1, i+2): reading on i+1, silence on i+2
    if j >= len(vs):
        return False
    u = vs[j]
    if len(str(u.base).split()) != 1 or vs[i + 1].position + 1 != u.position:
        return False
    return (u.readings or {}).get(t) == '' and _merge(str(vs[i + 1].base).strip(), str(u.base).strip(), reading)


def _hush_shared(entry, t: str, text: str, agree, quiet) -> None:
    """What `_hush` wrote of witness `t` on this one-word entry, written again for the part of
    the absorbed reading it now carries (`_coherence`, rule b): the base by Jorge's list, or
    text of its own. Without it the word after kept the `om.` of the silence just refuted, and
    the word before the text of both."""
    if agree is None or quiet is None:
        return
    p = entry.position
    if same_reading(text, str(entry.base), t):
        (quiet.get(p) or {}).pop(t, None)
        agree.setdefault(p, {})[t] = (entry.page or {}).get(t)
        _OTHER_TEXT.pop((p, t), None)
        _CF_CELL_TEXT.pop((p, t), None)
        if text != str(entry.base) and len(text.split()) == 1:
            _SAME_TEXT[(p, t)] = ((p, p), text)
    else:
        quiet.setdefault(p, {})[t] = OTHER
        _OTHER_TEXT[(p, t)] = (1, text)
        if FUSION_KEEPS_CELLS:
            _CF_CELL_TEXT[(p, t)] = text


def _coherence(vs: list, report: dict = None, agree: dict = None, quiet: dict = None,
               block_starts: set = None) -> list:
    """Two apparatus SELF-consistency checks (2026-10-06).

    Tracing three reviewer contradictions exposed four false omissions
    (`COLACION.md` §3.ter). Neither check reads editions: evidence lies
    in adjacent entries.

    **a) False omission through fusion.** If an entry reports omission and
    the next attributes a word containing that supposedly omitted word
    at either end to the same witness, merge both entries: a division
    variant, not omission (MN 116 `isigili` "omitted", Sᵉ/Cᵉ reading
    `isigilītveva` for `tveva`).

    **b) Absorbed reading.** If one entry attributes MORE words than its
    base and the next reports omission of precisely the extra word,
    the pairing is wrong: distribute the reading between both entries
    (SN 56.11 `dukkhasamudayaṃ` attributed `dukkhasamudayam ariyasaccam`,
    with `ariyasaccaṃ` "omitted").

    Guards against invented formulaic pairs: single-word entries on words
    in a row (in (b), at most `ABSORBED_REACH` apart) and, in (a), the
    lengths and the attachment at either end that `_merge` asks for. (b) has
    no least length: Cᵉ `nandatisuttaṃ evaṃ` (SN 4.8) is a true case of four
    letters. COUNT repairs in the report so composition declares them rather
    than silently changing claims.

    Inspect only FORWARD (omission before its contradicting reading).
    Add reverse cases if a census finds them, with measurements.
    """
    if report is None:
        report = {}
    saltar, changes = set(), {}

    # (b) excess reading followed by an entry reporting that word omitted.
    #     EVERY witness of the pair, each read from the entries as already repaired
    #     (2026-12-21): stopping at the first left the others' false omission, and reading
    #     the original list undid the repair of the pair before.
    for i in range(len(vs) - 1):
        v, w = vs[i], vs[i + 1]
        if len(v.base.split()) != 1 or len(w.base.split()) != 1 \
                or (ABSORBED_REACH and w.position - v.position > ABSORBED_REACH):
            continue
        for t in (v.readings or {}):
            v, w = changes.get(i, vs[i]), changes.get(i + 1, vs[i + 1])
            reading = v.readings.get(t)
            if not reading:
                continue
            nxt = (w.readings or {}).get(t)
            # the next entry must report the extra word OMITTED (''): a witness absent there
            # (None) reads the base word, so its extra word is a repetition it prints, not an
            # absorbed reading (Tha-ap 540 Cᵉ `tadā hi hi`, Vin V.55 Sᵉ `me mahagghāni
            # mahagghāni`; 2026-11-27). `ABSORBED_NEEDS_OMISSION = False` restores the old test.
            if (nxt != '') if ABSORBED_NEEDS_OMISSION else nxt:
                continue
            parts = reading.split()
            n = len(v.base.split())
            if len(parts) <= n:
                continue
            sobra = ' '.join(parts[n:])
            if _skeleton(sobra) != _skeleton(w.base.strip()):
                continue
            read_v = dict(v.readings or {})
            read_v[t] = ' '.join(parts[:n])
            read_w = dict(w.readings or {})
            read_w[t] = sobra
            _hush_shared(v, t, read_v[t], agree, quiet)
            _hush_shared(w, t, sobra, agree, quiet)
            # a part that is the base word itself is agreement, not a reading (SN 4.8, Cᵉ
            # `nandatisuttaṃ evaṃ`; 2026-12-21); an entry left without any falls in `variantes`
            for readings, entry in ((read_v, v), (read_w, w)):
                if readings[t] == str(entry.base).strip():
                    del readings[t]
            changes[i] = dataclasses.replace(v, readings=read_v)
            changes[i + 1] = dataclasses.replace(w, readings=read_w)
            report['coherencia: lectura repartida'] = \
                report.get('coherencia: lectura repartida', 0) + 1

    # (a) fusion: two base words contained in one witness word.
    #     Drop phonological distance (`lectura=None`): `abugida` measures
    #     individual word FORMS, not two-word entries.
    #     Enforced by `test_la_distancia_solo_se_mide_entre_
    #     palabras_sueltas`; the test was correct.
    #     —one word at each end— with one reportedly "omitted".
    #     Inspect BOTH directions, which the apparatus produces:
    #     MN 116 omission before reading (`isigili` · `isigilītveva`);
    #     MN 116 and SN 56.11 omission after reading (`ānandanando` · `nando`,
    #     `aññākoṇḍaññotveva` · `tveva`).
    for i in range(len(vs) - 1):
        if i in saltar:
            continue
        # CF: read the entries as (b) left them, not the stale list
        v, w = (changes.get(i, vs[i]), changes.get(i + 1, vs[i + 1])) if FUSION_KEEPS_CELLS else (vs[i], vs[i + 1])
        if len(v.base.split()) != 1 or len(w.base.split()) != 1:
            continue
        a, b = v.base.strip(), w.base.strip()
        for t, reading in (v.readings or {}).items():
            if not reading:
                # omission first: neighbor reading must start
                # with this word and end with its own
                si = (w.readings or {}).get(t)
                if not si or not _merge(a, b, si):
                    continue
                if FUSION_KEEPS_CELLS:
                    fused = _fuse_cells(v, w, t, si, w, report, agree, quiet, block_starts,
                                        _other_location(vs, i, t, si, i + 1))
                    if fused is None:
                        break
                    changes[i] = fused
                else:
                    readings = dict(w.readings or {})
                    readings[t] = si
                    changes[i] = dataclasses.replace(
                        w, base=f'{a} {b}', position=max(v.position, w.position),
                        readings=readings, lectura=None)
                changes.pop(i + 1, None)
                saltar.add(i + 1)
                report['coherencia: fusión reparada'] = \
                    report.get('coherencia: fusión reparada', 0) + 1
                break
            si = (w.readings or {}).get(t)
            if si is not None and si == '' and _merge(a, b, reading):
                if FUSION_KEEPS_CELLS:
                    fused = _fuse_cells(v, w, t, reading, v, report, agree, quiet, block_starts,
                                        _other_location(vs, i, t, reading, i))
                    if fused is None:
                        break
                    changes[i] = fused
                else:
                    readings = dict(v.readings or {})
                    readings[t] = reading
                    changes[i] = dataclasses.replace(
                        v, base=f'{a} {b}', position=max(v.position, w.position),
                        readings=readings, lectura=None)
                changes.pop(i + 1, None)
                saltar.add(i + 1)
                report['coherencia: fusión reparada'] = \
                    report.get('coherencia: fusión reparada', 0) + 1
                break

    return [changes.get(k, vs[k]) for k in range(len(vs)) if k not in saltar]


EDGE_SURPLUS = 10        # lemma-length ratio distinguishing window excess from a reading


def _window_surplus(base: str, reading: str, i: int, lo: int, hi: int,
                      primero: bool, postrero: bool) -> bool:
    """Is this apparent reading excess window text rather than a reading?

    Symmetric to "an unreached witness does not omit": **a witness that
    CONTINUES does not thereby give that excess as a variant of the base's
    last word**. Page-cited Eᵉ/Cᵉ include neighboring units; `trim_window`
    needs TWO anchors, unavailable in a twenty-word poem. CollateX then
    attaches all excess to the last base cell, reporting an entire next
    sutta as a variant of *paṭhamaṃ*: 250 characters of Iti 2.

    The boundary is **the last row shared by base and THIS witness**,
    identified after two measurements. Not the base's last row: Iti 1
    excess appears one earlier, followed by a matching next-unit heading.
    Not the witness's last row: MN 1 continues past base silence, extending
    coverage beyond the point where the witness deposits its excess.

    Apply only at unit boundaries (`primero`/`postrero`): internal blocks
    have witness text on both sides, where long spans may be genuine.
    The omission rule uses the same caution for the same reason.

    MEASURED THRESHOLD: across 54 units in four nikāyas and five Khuddaka
    books, witness-reading/lemma length exceeds ten **at boundaries in
    27 of 73 readings, internally in 43 of 7,032** —sixtyfold density—,
    with a nearly empty gap below (three cases between sixfold and tenfold).
    Place the threshold in that gap, minimizing decisions like the 0.30
    witness gate. Also require ten absolute words, preventing rejection of
    a three-word reading against a one-word lemma on ratio alone.

    Declare exclusions as `palabras de sobra en el borde`, like all pruning:
    removing apparatus entries does not conceal the finding.
    """
    if not ((primero and i == lo) or (postrero and i == hi)):
        return False
    nb, nl = len(base.split()), len(reading.split())
    return nl > 10 and nl > EDGE_SURPLUS * nb


#: **The reading before the surplus** (2026-12-12): CollateX sets the excess after the base's last
#: word in that word's cell, and the whole reading went as surplus, the witness's own word with
#: it: AN 4.69, Eᵉ «pāpuṇāti yasmiṃ bhikkhave samaye…» for «pāpuṇeti», once Cᵉ no longer carried
#: the next sutta to align that excess with. When the reading's first words (its last, at the
#: start) are as many as the base's and within `UNCROSS_RATE` edits per letter of them, they are
#: kept as the reading and only the rest is surplus.
SURPLUS_KEEPS_READING = True


def _surplus_reading(base: str, reading: str, at_end: bool):
    """The witness's own words at the edge of a surplus reading, or None (see above)."""
    if not SURPLUS_KEEPS_READING:
        return None
    from foureditions.alignment.bounds import distance, letters
    b, w = base.split(), reading.split()
    x = ''.join(letters(z) for z in b)
    best = None
    # as many words as the base, or a few more: the edition may write it divided (Vv 37, Cᵉ:
    # «visālakkhī vimānaṃ pāricchattaka…» for «visālakkhivimānaṃ»)
    for n in range(max(1, len(b) - 1), len(b) + 3):
        part = w[:n] if at_end else w[-n:]
        y = ''.join(letters(z) for z in part)
        if not x or not y or len(part) >= len(w):
            continue
        r = distance(x, y) / max(len(x), len(y))
        if r <= UNCROSS_RATE and (best is None or r < best[0]):
            best = (r, part)
    return Text(best[1]) if best else None


#: PLAN-divisiones.md, phase 3. Same `censo_divisiones.py` threshold distinguishing
#: division-truncated readings from added-word truncation, measured against
#: harness `division_variante` (fabricated and actual MN 22 §234), where joining
#: yields 0.909 and 0.95; versus actual added-word MN 22
#: `cāhaṃ`/`vāhaṃ`+`bhikkhave`, where joining worsens 0.8 to 0.421:
#: a wide separation between the categories.
_ORPHAN_FUSION_THRESHOLD = 0.8



#: A (revised Cᵉ-regression plan, 2026-11-26, phase 4; Jorge: «me parece que A es mejor»): per-witness
#: correspondences before grouping.
A_CORRESPONDENCES = True
A_MAX = 3                     # base words and witness words in one stretch
#: Stretches where A abstains (Jorge, 2026-11-26/27: «se puede dejar como excepción», «ampliar excepciones»),
#: keyed by (witness, base words, witness words) wherever that stretch recurs. Each entry carries the unit
#: where it was found and why. A missing file is an error: A without its exceptions loses readings.
A_EXCEPTIONS_FILE = project_path('editorial', 'cotejo', 'excepciones-a.json')
with open(A_EXCEPTIONS_FILE, encoding='utf-8') as _fh:
    A_EXCEPTIONS = {(e['testigo'], e['base'], e['testigo_palabras']): e for e in json.load(_fh)}


def _any_between(places: list, first: int, last: int) -> bool:
    """Is one of these places, in ascending order, from `first` to `last`?"""
    k = bisect.bisect_left(places, first)
    return k < len(places) and places[k] <= last


def _a_correspondences(rows: list, jb: int, witnesses: list, marcas, marcas_t, report: dict) -> None:
    """Reread each witness on its own between its rows that match the base exactly, in stretches of 1..A_MAX
    base words and 1..A_MAX witness words with no abbreviation mark inside, and move its words (same order,
    same text) to the rows they demonstrably correspond to:
      - a pair is one witness word and one base word with similarity ≥ `_ORPHAN_FUSION_THRESHOLD` (or the same
        reading), mutually unique in the stretch;
      - a one-word-against-one-word stretch between two exact anchors is a forced one-to-one correspondence;
      - inside a stretch with pairs, a gap with base words and no witness words is an omission; a gap with
        witness words, abstention;
      - a crossing (unpaired base words in one gap and witness words in another, or pairs in reversed order)
        leaves the inside undecided: the stretch becomes ONE row, each witness keeping its words in order;
      - two witness words that together make one base word are one unit; one witness word covering two base
        words, abstention;
      - anything else: abstention, the table stays as the aligner left it, with the reason in the report.
    No witness's text or word order changes: only which row each word falls in."""
    if not A_CORRESPONDENCES:
        return
    n = len(rows)
    bpos, k = [], 0                                    # base words before each row
    for r in rows:
        bpos.append(k)
        k += len(str(r[jb]).split())
    merges = []
    at_marks = list(marcas or ())
    at_marks.sort()

    def note(t, a, b, kind, **extra):
        # the log is created on first use: an empty one in a report that `variantes` merges into `None`
        # (the Mahāsaṅgīti collated apart, no report asked for) is a value, and `_report_total` needs a dict
        report.setdefault('A: correspondencias', []).append(dict(t=t, filas=(a, b), base=' '.join(str(rows[x][jb]) for x in range(a, b + 1) if str(rows[x][jb]).strip()),
                        testigo=' '.join(str(rows[x][j_of[t]]) for x in range(a, b + 1) if str(rows[x][j_of[t]]).strip()),
                        decision=kind, **extra))
        key = 'A: ' + kind.split(':')[0]
        report[key] = report.get(key, 0) + 1

    j_of = {t: j for j, t in enumerate(witnesses)}
    for j, t in enumerate(witnesses):
        if j == jb:
            continue
        anchors = [i for i in range(n) if str(rows[i][jb]).strip() and str(rows[i][j]).strip()
                   and same_reading(str(rows[i][j]), str(rows[i][jb]))]
        wpos, k = [], 0                                # witness words before each row
        for r in rows:
            wpos.append(k)
            k += len(str(r[j]).split())
        ms = list((marcas_t or {}).get(t) or ())
        ms.sort()
        for x, y in zip(anchors, anchors[1:]):
            a, b = x + 1, y - 1
            if a > b:
                continue
            B = [(i, w) for i in range(a, b + 1) for w in str(rows[i][jb]).split()]
            W = [w for i in range(a, b + 1) for w in rows[i][j].split()] if any(str(rows[i][j]).strip() for i in range(a, b + 1)) else []
            if not B or not W:
                continue
            _k = (t, ' '.join(str(w) for _, w in B), ' '.join(str(w) for w in W))
            if _k in A_EXCEPTIONS:
                note(t, a, b, 'excepción: ' + A_EXCEPTIONS[_k]['motivo'])
                continue
            if len(B) > A_MAX or len(W) > A_MAX:
                note(t, a, b, 'abstención: tramo largo')
                continue
            w0 = wpos[a]
            if _any_between(ms, w0 + 1, w0 + len(W)) or \
                    _any_between(at_marks, bpos[a] + 1, bpos[b] + len(str(rows[b][jb]).split())):
                note(t, a, b, 'abstención: marca de abreviación en el tramo')
                continue
            if any(len(str(rows[i][jb]).split()) > 1 for i in range(a, b + 1)):
                note(t, a, b, 'abstención: fila de base de varias palabras')
                continue
            # division and compound (`_merge`, the collation's rule, or the same letters, `same_reading`): two
            # witness words that together make one base word are ONE unit; one witness word covering two base
            # words falls in two rows: abstention (the collation and `_coherence` settle it)
            def junta(x, y, w):
                return _merge(str(x), str(y), str(w)) or same_reading(str(x) + str(y), str(w))
            if any(junta(B[p][1], B[p + 1][1], w) for p in range(len(B) - 1) for w in W):
                note(t, a, b, 'abstención: compuesto (una palabra del testigo por dos de la base)')
                continue
            units, q = [], 0
            while q < len(W):
                if q + 1 < len(W) and any(junta(W[q], W[q + 1], bw) for _, bw in B):
                    units.append([W[q], W[q + 1]]); q += 2
                else:
                    units.append([W[q]]); q += 1
            W = [Text(u) for u in units]
            # pairs mutually unique by similarity
            ok = [[(same_reading(str(w), str(bw)) or sequences.ratio(str(w), str(bw)) >= _ORPHAN_FUSION_THRESHOLD)
                   for (_, bw) in B] for w in W]
            pairs = []
            for q, fila in enumerate(ok):
                if sum(fila) == 1:
                    p = fila.index(True)
                    if sum(ok[q2][p] for q2 in range(len(W))) == 1:
                        pairs.append((p, q))
            pairs.sort(key=lambda pq: pq[1])
            crossed = any(p2 < p1 for (p1, _), (p2, _) in zip(pairs, pairs[1:]))
            # gaps between pairs
            edges = [(-1, -1)] + pairs + [(len(B), len(W))]
            gaps = [(list(range(p1 + 1, p2)), list(range(q1 + 1, q2))) for (p1, q1), (p2, q2) in zip(edges, edges[1:])]
            if not crossed and pairs:
                base_alone = [g for g, (gb, gw) in enumerate(gaps) if gb and not gw]
                wit_alone = [g for g, (gb, gw) in enumerate(gaps) if gw and not gb]
                crossed = bool(base_alone and wit_alone and min(base_alone) != min(wit_alone))
            if crossed:
                merges.append((a, b))
                note(t, a, b, 'tramo: una correspondencia (interior ambiguo: orden o adición sin decidir)',
                     parejas=[(str(B[p][1]), str(W[q])) for p, q in pairs])
                continue
            if not pairs and not (len(B) == 1 and len(W) == 1):
                note(t, a, b, 'abstención: nada emparejado')
                continue
            assign = {p: [q] for p, q in pairs}
            bad = None
            for gb, gw in gaps:
                if gw and len(gb) == 1 and len(gw) == 1 and len(B) == 1 and len(W) == 1:
                    assign[gb[0]] = gw          # forced one-to-one: only when it is the whole stretch
                elif gw:
                    bad = 'abstención: palabras del testigo sin correspondencia uno a uno'
                    break
            if bad:
                note(t, a, b, bad)
                continue
            new = {i: [] for i in range(a, b + 1)}
            for p, qs in assign.items():
                new[B[p][0]].extend(w for q in qs for w in W[q].split())
            cells = {i: Text(new[i]) for i in range(a, b + 1)}
            if all(str(cells[i]).split() == str(rows[i][j]).split() for i in range(a, b + 1)):
                continue                                   # the table already said this
            note(t, a, b, 'recolocado', parejas=[(str(B[p][1]), ' '.join(str(W[q]) for q in qs)) for p, qs in assign.items()])
            for i in range(a, b + 1):
                rows[i][j] = cells[i]
    # join the rows of reorderings (back to front; overlapping stretches join into one)
    merges.sort()
    joined = []
    for a, b in merges:
        if joined and a <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(b, joined[-1][1]))
        else:
            joined.append((a, b))
    for a, b in reversed(joined):
        row = [_tjoin(rows[x][c] for x in range(a, b + 1)) for c in range(len(witnesses))]
        rows[a:b + 1] = [row]

#: **A witness that opens without the unit's title** (docs/PLAN-alineador-de-limites.md): with
#: the unit's bounds exact, nothing of the unit before is left to fill the title's row, and the
#: aligner pairs the witness's first word with the title, leaving the next base word silent:
#: Ud 3.2, Eᵉ «evam me sutaṃ», read as «Eᵉ evam» for «nandasuttaṃ» and «Eᵉ omits evaṃ»; Ja 15,
#: «aṭṭhakhuraṃ» for «kharādiyajātakaṃ». When a witness's first word stands in a row with one
#: base word, the next base row is silent for it, and that word is by letters (without
#: diacritics) within `UNCROSS_RATE` edits per letter of that next base word and nearer it than
#: the first, the word goes to that row. The same, mirrored, at the witness's last word.
#: Likewise when the witness's first text stands in a row without base just before the table's
#: first base row, silent for it: the aligner set its title in another form beside the
#: neighbour's ordinal that Sᵉ/Kᵉ carry (SN 8.9, Eᵉ «koṇḍañño», next to «navamaṃ»; SN 1.17
#: «dukkaraṃ or kummo»; SN 2.16 «sudatto»). It goes to that row when the witness's text begins
#: with a run of at least `UNCROSS_COMMON` letters found in the base word, at least half the
#: shorter of the two, and is not a vagga's or nipāta's heading; or, before the title's row, when
#: the edition lays all of it out as a title (`_laid_out_as_title`: Vin III.34, Eᵉ «PĀCITTIYA,
#: VIII.» for «aṭṭhamasikkhāpadaṃ»).
UNCROSS_AT_EDGES = True
UNCROSS_RATE = 0.25
UNCROSS_COMMON = 5


def _common_start_run(a: str, b: str) -> int:
    """Length of the longest run of letters that begins `a` and is found anywhere in `b`: the
    witness's title begins with it (SN 2.16, «sudatto» in «vāsudattasuttaṃ»), not a run inside
    it (Vin I.6, «sāvatthiyaṃ» and «vinītavatthu» share «avatth»)."""
    n = 0
    while n < len(a) and a[:n + 1] in b:
        n += 1
    return n


def _laid_out_as_title(cell, siglum: str) -> bool:
    """Whether every word of a witness's cell is laid out as a title in that edition
    (`layout_kinds`): the edition's own heading for the unit, whatever its words (Vin III.34,
    Eᵉ: «PĀCITTIYA, VIII.» for «aṭṭhamasikkhāpadaṃ»)."""
    from foureditions.alignment.bounds import kind_of
    from foureditions.sources.layout_kinds import TITLE
    words = cell.split()
    return bool(words) and all(kind_of(w, siglum) == TITLE for w in words)


#: endings of a vagga's or nipāta's heading, which is not the sutta's title (SN 35.134, Kᵉ:
#: «devadahavaggo» for «devadahasuttaṃ»)
_DIVISION_ENDINGS = ('vaggo', 'vagga', 'vaggā', 'nipāto', 'nipāta')


def _division_heading(cell: str) -> bool:
    from foureditions.alignment.bounds import letters
    last = cell.split()[-1] if cell.split() else ''
    return any(letters(last).endswith(letters(x)) for x in _DIVISION_ENDINGS)


def _uncross_at_edges(rows: list, jb: int, witnesses: list, report: dict = None) -> None:
    from foureditions.alignment.bounds import distance, letters

    def rate(a, b):
        a, b = letters(a), letters(b)
        return distance(a, b) / max(len(a), len(b), 1)
    n = len(rows)
    for j, t in enumerate(witnesses):
        if j == jb:
            continue
        seen = [i for i in range(n) if rows[i][j]]
        if not seen:
            continue
        for r, step in ((seen[0], 1), (seen[-1], -1)):
            w, b1 = rows[r][j], rows[r][jb]
            if not b1 or len(w.split()) != 1 or len(b1.split()) != 1 or w == b1:
                continue
            r2 = r + step
            while 0 <= r2 < n and not rows[r2][jb] and not rows[r2][j]:
                r2 += step
            if not (0 <= r2 < n) or rows[r2][j] or len(rows[r2][jb].split()) != 1:
                continue
            near, far = rate(w, rows[r2][jb]), rate(w, b1)
            if near <= UNCROSS_RATE and near < far:
                rows[r2][j], rows[r][j] = w, ''
                if report is not None:
                    key = f'palabra del borde a su fila|{t}'
                    report[key] = report.get(key, 0) + 1
        based = [i for i in range(n) if rows[i][jb]]
        if not based:
            continue
        for r2, step in ((based[0], -1), (based[-1], 1)):
            if rows[r2][j]:
                continue
            r = r2 + step
            if not (0 <= r < n) or rows[r][jb] or not rows[r][j] \
                    or any(rows[i][j] for i in (range(r) if step < 0 else range(r + 1, n))):
                continue
            a, b2 = letters(rows[r][j]), letters(rows[r2][jb])
            c = _common_start_run(a, b2)
            if (c >= UNCROSS_COMMON and 2 * c >= min(len(a), len(b2))
                    and not _division_heading(rows[r][j])) \
                    or (step < 0 and _laid_out_as_title(rows[r][j], t)
                        and not _division_heading(rows[r][j])):
                rows[r2][j], rows[r][j] = rows[r][j], ''
                if report is not None:
                    key = f'título del borde a su fila|{t}'
                    report[key] = report.get(key, 0) + 1


def _merge_orphans(rows: list, jb: int, witnesses: list) -> None:
    """Merge an orphan row —without base reading— WITHIN a witness cell
    into its neighbor —with base and witness readings— when their union
    better explains the base word than the neighbor alone.

    PLAN-divisiones.md's "truncated variants": CollateX aligns half a
    witness reading to a base word, leaving its other half in a baseless
    column discarded by `_collate` (`if not base: continue`). Only half
    prints. Motivating case: MN 22 §234, Eᵉ `anekapariyāyena hāvuso`
    for base `anekapariyāyenāvuso`; previously only `anekapariyāyena` printed.

    **Require a nonempty neighbor**. Empty neighbors are `om.` or page-window
    boundaries, outside this phase; merging would invent a reading from silence.

    Mutate `rows` in place BEFORE `_collate` reads any row, so `ultimo`,
    `discrepan`, `_bound` and misalignment filters see the complete reading
    without fusion-specific handling. Empty the witness's orphan cell,
    preventing subsequent double counting as added words.
    """
    n = len(rows)
    for j, t in enumerate(witnesses):
        if t == SIGLUM[BASE]:
            continue
        for i in range(n):
            if rows[i][jb] or not rows[i][j]:
                continue                        # not an orphan for this witness
            orphan = rows[i][j]
            for vecina, side in ((i - 1, 'antes'), (i + 1, 'despues')):
                if not (0 <= vecina < n):
                    continue
                base_neighboring, reading = rows[vecina][jb], rows[vecina][j]
                if not base_neighboring or not reading:
                    continue                    # neighbor is silent or is the base
                joined = (_tjoin((reading, orphan)) if side == 'antes'
                          else _tjoin((orphan, reading)))
                glued = elementary.remove(base_neighboring, ' ')
                r_only = sequences.ratio(elementary.remove(reading, ' '), glued)
                r_joined = sequences.ratio(elementary.remove(joined, ' '), glued)
                if r_joined >= _ORPHAN_FUSION_THRESHOLD and r_joined > r_only:
                    rows[vecina][j] = joined
                    rows[i][j] = ''
                    break


def base_marks(t: str) -> set:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.base_marks(sys.modules[__name__], t)
    return base_marks_py(t)


def base_marks_py(t: str) -> set:
    """BASE abbreviation-mark positions in collation words.

    For each mark, return the zero-based index of its following base word
    in `_for_collation(t)`. Read before that function removes marks, as
    `abbreviate_after` does for witnesses. One wordwise pass; the phase 1
    PLAN-collate-norma.md census repeatedly processed whole prefixes and
    verified positions of 10,785 marks.
    """
    out, count = set(), 0
    for tok in _PUNCTUATION.sub(' ', t or '').split():
        for m in _PEYYALA.finditer(tok):
            out.add(count + len(_for_collation(tok[:m.start()]).split()))
        count += len(_for_collation(tok).split())
    return out


#: PLAN-collate-norma.md, phase 3. Baseless CollateX material is an addition
#: only if it is none of phase 1's three observed categories:
#: boundary text, a base-abbreviated passage,
#: or part of a split replacement.
EDGE_ANCHOR = 3         # consecutive witness words agreeing with base
NEAR_MARK = 5      # base-mark proximity within which witness material
                        # belongs to phase 4, not an addition
ZONE_IN_FULL = 40         # preceding base words inspected for repeated
                          # context (phase 4)
TRANSPOSED_NEIGHBORHOOD = 3  # neighboring rows checked for witness silence matching
                          # its supplied text, indicating transposition
#: Silence forming half a reordering is not printed `omits`
#: (`_split_order`). Switch permits measurement with and without the rule.
SPLIT_ORDER = True
#: Maximum words between silence and witness-supplied text.
SPLIT_ORDER_WORDS = 5


def _edge_anchors(rows: list, jb: int, j: int) -> tuple:
    """First row of the first `EDGE_ANCHOR`-word uninterrupted witness/base
    agreement run, and last row of the last run.

    These bound additions' windows; `juntos` is insufficient. MN 147's
    neighboring unit ends with base-opening `evaṃ`, placing a false single-word
    reunion inside `juntos` before the real unit starts. Three consecutive
    agreeing words require the unit itself."""
    def search(order):
        run, inicio = 0, None
        for i in order:
            f = rows[i]
            if not f[jb]:
                if f[j]:
                    run, inicio = 0, None
                continue
            if f[j] == f[jb]:
                inicio = i if inicio is None else inicio
                run += len(f[jb].split())
                if run >= EDGE_ANCHOR:
                    return inicio
            else:
                run, inicio = 0, None
        return None
    return search(range(len(rows))), search(range(len(rows) - 1, -1, -1))


#: Phase 4b, PLAN-collate-norma.md: resolve phase 4's isolated case through
#: preceding context. Calibrated on 62 fabricated cases with known locations
#: (`calidad-aparato/aislados.py --fabricadas`): margin 2 recovers 46 with no wrong
#: locations; 1.5 introduces three errors. EXACT word comparison:
#: `abugida` recovered 41 with the same zero errors. Long context distinguishes
#: locations, not phonological similarity, as already observed in `align`.
CONTEXT_IN_FULL = 10   # base words ending at the mark
AHEAD_IN_FULL = 16    # witness words preceding each occurrence
GAP_IN_FULL = 0.5     # extra-word cost on either side
MARGIN_IN_FULL = 2.0    # required best-versus-second score margin
BACK_IN_FULL = 30      # additional base words read before the search region


#: Witness mark preserved as a word through collation preparation
#: (`_for_collation`, `_join_divisions`): without numeral letters or punctuation,
#: using `q`, absent from Pāli.
_SENTINEL = 'qpeyyalaq'


def text_with_marks(t: str, base_txt: str, otras=None) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.text_with_marks(sys.modules[__name__], t, base_txt, otras)
    return text_with_marks_py(t, base_txt, otras)


def text_with_marks_py(t: str, base_txt: str, otras=None) -> list:
    """Witness words in collation form, retaining abbreviation marks as
    `_SENTINEL`. Allows checking that `in full` does not abbreviate,
    since ordinary collation removes marks.

    **Join printed elision as in collation** (`PRINTED_ELISION`, 2026-10-31):
    previously `tatr’ amhi` remained two words here versus one in collation,
    breaking wordwise `in full` and `inserts …pe…` checks. `otras` contains
    other editions' unit words (`canonical_sandhi`), as in `variantes`;
    without it, use base only."""
    elision = _ELISIONS.get(t, frozenset()) if PRINTED_ELISION and t else frozenset()
    if elision and otras is None:
        otras = {canonical_sandhi(w) for w in _for_collation(base_txt).split()}
    t = _PEYYALA.sub(f' {_SENTINEL} ', _PUNCTUATION.sub(' ', t or ''))
    return _join_divisions_py(base_txt, _for_collation(t), {}, elision,
                           otras or frozenset()).split()


class _WithMarks:
    """Marked witness text, normalized ONCE, with each word's start.
    Both `in full` checks jump via this index rather than repeatedly
    scanning and renormalizing full text (formerly 6–8 % of `tex.py`
    time in DN 1 and DN 34)."""

    def __init__(self, words: list):
        self.fast = _marked_fast.Marked(list(words), canonical_sandhi, _SENTINEL) \
            if ROWS_IN_C and _marked_fast is not None else None
        if self.fast is not None:
            return
        self.c = [w if w == _SENTINEL else canonical_sandhi(w) for w in words]
        self.donde = {}
        for i, w in enumerate(self.c):
            self.donde.setdefault(w, []).append(i)


def _written_without_mark(words, anchor: list, passage: list) -> bool:
    """Does the witness write pre-mark context followed by the whole passage,
    without its own mark internally or immediately afterward? This is
    `in full`'s claim (Jackson: no abbreviation there). Manual phase 4b
    review found DN 9 Sᵉ `…kho poṭṭhapāda mayā …pe… neva hoti` passing
    because collation ignores marks; phase 4 bounded this at 6 of 67."""
    if not isinstance(words, _WithMarks):
        words = _WithMarks(words)
    pas = [canonical_sandhi(w) for w in passage]
    if words.fast is not None:
        return words.fast.written_without_mark(list(anchor), pas)
    c = words.c
    n = len(anchor)
    for i in (words.donde.get(anchor[0], ()) if anchor else ()):
        if c[i:i + n] != anchor:
            continue
        j = i + n
        for w in pas:
            if j >= len(c) or c[j] != w:
                break                   # a mark or a different word
            j += 1
        else:
            if j >= len(c) or c[j] != _SENTINEL:
                return True
    return False


SIDE_AT_SITE = 6   # witness words on either side of the passage start

#: **A passage written out in part** (docs/PLAN-peyyalas-ce.md, 2b; 2026-12-23): where the VRI has
#: its mark, the edition writes on, and puts a mark of its own further on (MN 10, Cᵉ «nahārusambandhaṃ
#: so imameva kāyaṃ… -pe- evampi…»; DN 3, 1,073 words). It was left out whole, as an edition that
#: abbreviates too. Said now `in full in part` (`Variant.partial`). An edition with its mark where
#: the VRI has its own abbreviates as the VRI does: nothing is said, as before.
WRITTEN_IN_PART = True
#: **A passage with a mark of the edition's own is never `in full`** (docs/PLAN-peyyalas-ce.md,
#: phase 4; Jorge, 2026-12-24). `_without_mark_at_site` looks no further than the passage's first
#: words, and `_written_without_mark` is content with the same words written whole anywhere: a
#: formula written twice, once with its mark, was told as written whole where it is not. Where the
#: marks of this place are known (`_own_marks`), they decide: `in full in part`, or nothing if the
#: mark is where the VRI has its own.
MARKED_IS_NOT_WHOLE = True


def _own_marks(words, previous: list, passage: list) -> Optional[list]:
    """The witness's own marks in `passage`, each as the number of its words before the mark; None
    if the marked text does not have it after `previous`, or has it twice with other marks."""
    if not isinstance(words, _WithMarks):
        words = _WithMarks(words)
    before = [canonical_sandhi(w) for w in previous[-SIDE_AT_SITE:]]
    c = before + [canonical_sandhi(w) for w in passage]
    if words.fast is not None:
        return words.fast.own_marks(c, len(before))
    t = words.c
    found = set()
    for i in (words.donde.get(c[0], ()) if c else ()):
        j, q, marks = i, 0, []
        while j < len(t):
            if t[j] == _SENTINEL:
                if q >= len(before):
                    marks.append(q - len(before))
            elif q == len(c) or t[j] != c[q]:
                break
            else:
                q += 1
            j += 1
        if q == len(c):
            found.add(tuple(marks))
    return list(found.pop()) if len(found) == 1 else None


def _without_mark_at_site(words, previous: list, passage: list,
                        siguiente: list) -> bool:
    """Does this witness avoid abbreviation AT THIS LOCATION? In marked
    text, seek pre-passage context, passage opening, and for short passages
    following context, skipping marks. Accept an occurrence with no mark
    between preceding context and passage end. Unlike global
    `_written_without_mark`, this checks locally: formula `kho poṭṭhapāda mayā`
    may be unmarked elsewhere while followed by `…pe…` here (DN 9, Sᵉ)."""
    before = previous[-SIDE_AT_SITE:]
    seq = before + passage[:SIDE_AT_SITE]
    if len(passage) <= SIDE_AT_SITE:
        seq += siguiente[:1]
    c = [canonical_sandhi(w) for w in seq]
    if not isinstance(words, _WithMarks):
        words = _WithMarks(words)
    if words.fast is not None:
        return words.fast.without_mark_at_site(c, len(before))
    t = words.c
    for i in (words.donde.get(c[0], ()) if c else ()):
        j, q, mark = i, 0, False
        while q < len(c) and j < len(t):
            if t[j] == _SENTINEL:
                if q == 0:
                    break
                if q >= len(before):
                    mark = True
                j += 1
                continue
            if t[j] != c[q]:
                break
            q += 1
            j += 1
        if q == len(c) and not mark:
            return True
    return False


def _ahead_similarity(base: list, witness: list) -> float:
    """Base words reproduced by `witness`, aligned backward from the end:
    consume the whole base against any witness suffix; extra words on
    either side cost `GAP_IN_FULL`. Canonical equality."""
    if ROWS_IN_C and _marked_fast is not None:
        return _marked_fast.ahead_similarity(base, witness, GAP_IN_FULL)
    a, b = base[::-1], witness[::-1]
    n, m = len(a), len(b)
    less = float('-inf')
    dp = [[less] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            v = dp[i][j]
            if v == less:
                continue
            if i < n and j < m:
                dp[i + 1][j + 1] = max(dp[i + 1][j + 1],
                                       v + (1.0 if a[i] == b[j] else 0.0))
            if i < n:
                dp[i + 1][j] = max(dp[i + 1][j], v - GAP_IN_FULL)
            if j < m:
                dp[i][j + 1] = max(dp[i][j + 1], v - GAP_IN_FULL)
    return max(dp[n])


def _occurrence_by_context(rows: list, jb: int, j: int, k: int, b: int,
                            shift: int, c_anchor: list):
    """Witness text after the occurrence of pre-mark words best reproducing
    long base context, or `None` if unknown.

    Search phase 4's region, from `ZONE_IN_FULL` base words before the mark
    through group `b`'s end. A sole occurrence wins; with several, require
    `MARGIN_IN_FULL` over second best. Return consecutive witness words
    from there through the group's end: the passage.
    """
    base, witness, zone, en = [], [], [], shift
    for x in range(b + 1):
        if en >= k - ZONE_IN_FULL - BACK_IN_FULL:
            for w in rows[x][j].split():
                witness.append(w)
                zone.append(x <= b and en >= k - ZONE_IN_FULL)
        if rows[x][jb]:
            for w in rows[x][jb].split():
                if k - CONTEXT_IN_FULL <= en < k:
                    base.append(canonical_sandhi(w))
                en += 1
    c = [canonical_sandhi(w) for w in witness]
    n = len(c_anchor)
    fines = [i + n for i in range(len(c) - n + 1)
             if c[i:i + n] == c_anchor and zone[i]]
    if not fines:
        return None
    if len(fines) > 1:
        pts = sorted(((_ahead_similarity(base, c[max(0, f - AHEAD_IN_FULL):f]), f)
                      for f in fines), reverse=True)
        if pts[0][0] - pts[1][0] < MARGIN_IN_FULL:
            return None
        end = pts[0][1]
    else:
        end = fines[0]
    if not witness[end:]:
        return None
    return witness[end:], witness[max(0, end - SIDE_AT_SITE):end]


#: **An omission shut inside a substitution** (2026-12-21): with one witness per table, CollateX
#: gives «sāriputta bhikkhu → sārīputta» (AN 7.70, Sᵉ), and the note did not say that `bhikkhu`
#: is missing. Where a word of the witness is a word of the base but for its spelling
#: (`_spelling`), the two are paired and the base words left alone become a silence, which the
#: marks, the abbreviation spans and `_split_order` then judge as any other. Only spelling: with
#: words merely alike (similarity ≥ 0.75), 4 false omissions came back out of 40.
FREE_OMISSIONS = True
FREE_OMISSIONS_MAX = 250_000            # base words × witness words in one row


def _spelling(word: str) -> str:
    """The word without what the editions write in different ways: vowel length, retroflex dots,
    nasals, `v`/`b`, single or double consonant. Only to pair words, never to call them equal."""
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.spelling(word)
    w = _skeleton(word).replace('v', 'b')
    w = re.sub(r'm(?=[kgcjtdnylhs])', 'n', w)
    w = re.sub(r'n(?=[pbm])', 'm', w)
    return re.sub(r'(.)\1+', r'\1', w)


def _spelled_pairs(base: list, witness: list) -> list:
    """Longest series, in order, of (base word, witness word) with the same `_spelling`."""
    m, n = len(base), len(witness)
    x, y = [_spelling(w) for w in base], [_spelling(w) for w in witness]
    if ROWS_IN_C and _marked_fast is not None:
        return _marked_fast.series(x, y)
    best = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            best[i][j] = best[i + 1][j + 1] + 1 if x[i] == y[j] \
                else max(best[i + 1][j], best[i][j + 1])
    pairs, i, j = [], 0, 0
    while i < m and j < n:
        if x[i] == y[j]:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


def _rejoined(words: list, base: list) -> list:
    """The witness's words as lists, where a word cut before an enclitic (`gihīsukhañ ca`, Eᵉ)
    makes one item with it: if it ends in a consonant and both together spell a base word, or
    always before `ca` when it ends in `ñ`, which ends no word."""
    known, out, k = {_spelling(w) for w in base}, [], 0
    while k < len(words):
        w = words[k]
        n = 1
        if k + 1 < len(words) and w[-1:] in ('ñ', 'n', 'm', 'd', 't', 'r', 'v', 'y') \
                and ((w[-1:] == 'ñ' and words[k + 1] == 'ca')
                     or _spelling(w + words[k + 1]) in known):
            n = 2
        out.append(words[k:k + n])
        k += n
    return out


def _spelled_parts(base: list, words: list, pairs: list) -> list:
    """The row cut at every pair: each pair, and what stands between two pairs, is a part
    `(base words, items of `_rejoined`)`. Witness words with no base words beside them stay with the
    pair before them (the one after, at the start). Pairs of equal words run together."""
    parts, i0, j0, ahead = [], 0, 0, []
    for i, w in pairs + [(len(base), len(words))]:
        gap, extra = base[i0:i], words[j0:w]
        if gap:
            parts.append((gap, extra))
        elif extra and parts:
            parts[-1] = (parts[-1][0], parts[-1][1] + extra)
        elif extra:
            ahead = extra
        if i < len(base):
            bs, ws = base[i:i + 1], ahead + words[w:w + 1]
            ahead = []
            if [[b] for b in bs] == ws and parts \
                    and [[b] for b in parts[-1][0]] == parts[-1][1]:
                parts[-1] = (parts[-1][0] + bs, parts[-1][1] + ws)
            else:
                parts.append((bs, ws))
        i0, j0 = i + 1, w + 1
    return parts


def _omission_parts(base: list, words: list, pairs: list) -> list:
    """The row cut only where the witness has nothing between two pairs: what stands before and
    after each omission stays together."""
    parts, a, k, i0, j0 = [], 0, 0, 0, 0           # `a`, `k`: start of the part being gathered
    for i, w in pairs + [(len(base), len(words))]:
        if i > i0 and w == j0:
            if i0 > a or w > k:
                parts.append((base[a:i0], words[k:w]))
            parts.append((base[i0:i], []))
            a, k = i, w
        i0, j0 = i + 1, w + 1
    if a < len(base) or k < len(words):
        parts.append((base[a:], words[k:]))
    return parts


#: **The word at the edge of a row that is the base's by Jorge's list** (`same_reading`; Jorge,
#: 2026-12-25; docs/PLAN-peyyalas-extendidos-ce.md, phase 4). The aligner pairs only equal words, so
#: the PTS's final nasal before a vowel or a dental kept the next word inside the difference:
#: Tha-ap 358, «adāpayiṃ vippasannamanan» on «adāsahaṃ vippasannamanaṃ», which is `adāpayiṃ` for
#: `adāsahaṃ`. 261 readings of the XML of that day, all of Eᵉ and all unreliable. `False`: as before.
SAME_AT_EDGES = True


def _free_same_edges(rows: list, jb: int, witnesses: list, report: dict) -> None:
    """`SAME_AT_EDGES`: in a table of ONE witness, part from a row the words at its ends that are the
    base's though written in another way. What is left keeps one word of the base at least; if the
    witness has none for it, it is a silence, judged as any other. Before `_free_omissions`."""
    if len(witnesses) != 2:
        return
    j, out = 1 - jb, []
    t = witnesses[j]
    for row in rows:
        base, words = row[jb].split() if row[jb] else [], row[j].split() if row[j] else []
        if len(base) < 2 or not words or same_reading(row[j], row[jb], t):
            out.append(row)
            continue

        def run(b, w, most):
            """How many words from the start are the same, if the first is not so letter by letter."""
            n = 0
            while n < min(most, len(w)) and same_reading(w[n], b[n], t):
                n += 1
            return n if n and w[0] != b[0] else 0
        back = run(base[::-1], words[::-1], len(base) - 1)
        front = run(base, words, len(base) - 1)
        if front + back > len(words):
            # the same word stands at both ends of the base, «evaṃnāmo … evaṃnāmo» (DN 1): the first,
            # as the rules that follow take it; with the last, an abbreviation of Cᵉ was an omission
            back = run(base[::-1], words[front:][::-1], len(base) - front - 1)
        else:
            front = run(base, words[:len(words) - back], len(base) - back - 1)
        if front and len(words) > len(base):
            # words the witness has over the base go with the one before them, «iman ti» on `imaṃ`;
            # a word it writes in two is none, «idam saṅkilesabhāgiyān ca» (Nett 37)
            after, w = words[front:front + 2], _spelling(base[front])
            if not after or w[:2] != _spelling(after[0])[:2] or not (
                    w.startswith(_spelling(after[0]))
                    or any(_alike(base[front], x) for x in (after[0], ''.join(after)))):
                front = 0
        if not front and not back:
            out.append(row)
            continue
        report['palabra igual en el borde, separada'] = \
            report.get('palabra igual en el borde, separada', 0) + front + back
        cuts = [0, front, len(base) - back, len(base)], [0, front, len(words) - back, len(words)]
        for a, b, c, d in zip(cuts[0], cuts[0][1:], cuts[1], cuts[1][1:]):
            if b > a:
                new = ['', '']
                new[jb], new[j] = Text(base[a:b]), Text(words[c:d]) if d > c else ''
                out.append(new)
    rows[:] = out


def _free_omissions(rows: list, jb: int, witnesses: list, report: dict) -> None:
    """`FREE_OMISSIONS`: split, in a table of ONE witness, the rows where it has words of the
    base in its own spelling (`_spelled_parts`). No word of the witness is lost or moved. A
    split is refused when a part would have two words more than its base words and the row did
    not (the rows' loop would drop that reading as misaligned): then only the omissions leave
    the row (`_omission_parts`), or nothing does."""
    if len(witnesses) != 2:
        return
    j = 1 - jb
    out = []
    for row in rows:
        base, words = row[jb].split() if row[jb] else [], row[j].split() if row[j] else []
        parts = []
        if len(base) > 1 and words and row[jb] != row[j] \
                and len(base) * len(words) <= FREE_OMISSIONS_MAX \
                and _spelling(''.join(base)) != _spelling(''.join(words)):
            items = _rejoined(words, base)
            pairs = _spelled_pairs(base, [''.join(ws) for ws in items])
            for cut in (_spelled_parts, _omission_parts) if pairs else ():
                parts = [(bs, [w for ws in part for w in ws])
                         for bs, part in cut(base, items, pairs)]
                if len(words) - len(base) >= 2 or all(len(ws) - len(bs) < 2 for bs, ws in parts):
                    break
                parts = []
        if len(parts) < 2 or not all(bs for bs, _ in parts):
            out.append(row)
            continue
        freed = sum(not ws for _, ws in parts)
        if freed:
            report['omisión liberada de una sustitución'] = \
                report.get('omisión liberada de una sustitución', 0) + freed
        for bs, ws in parts:
            new = ['', '']
            new[jb], new[j] = Text(bs), Text(ws) if ws else ''
            out.append(new)
    rows[:] = out


#: A reading with this many words more than its lemma, or fewer, is kept if the lemma is in it.
LEMMA_INSIDE_EXTRA = 4


def _lemma_inside(base: str, words: list) -> bool:
    """Is the lemma in the reading, whole or at one end of it, spelled alike? Then the row is
    not misaligned, though the reading has two words or more over its lemma: one word written
    in several (`evam eva kho`, AN 8.54, Eᵉ; `gāmakuṭako cāti dutiyo vaggo`, SN 19.10, Eᵉ), or
    words added beside it (`supaṇṇavaggo paṭhamo tatruddānaṃ suddhakaṃ`, SN 30.17-46, Cᵉ)."""
    n, lemma = len(base.split()), _spelling(base)
    if len(lemma) < 6:                      # `vā`, `taṃ`: found anywhere
        return False
    for m in range(max(1, n - 1), min(len(words), 2 * n + 2) + 1):
        if len(words) - max(m, n) > LEMMA_INSIDE_EXTRA:
            continue
        if any(sequences.ratio(_spelling(''.join(ws)), lemma) >= _ORPHAN_FUSION_THRESHOLD
               for ws in (words[:m], words[-m:])):
            return True
    return False


def _free_edge(rows: list, jb: int, witnesses: list) -> None:
    """At the end of the unit the base closes with its number (`nirodhadhammāti navamaṃ`, SN
    36.9) and the witness goes on into the next sutta (`nirodhadhammā phassamūlakasuttaṃ …`):
    `_surplus_reading` compared the whole lemma, and the witness's last word was lost with the
    surplus. The row is cut after the base words the witness has."""
    if len(witnesses) != 2:
        return
    j = 1 - jb
    r = next((x for x in range(len(rows) - 1, -1, -1) if rows[x][jb] and rows[x][j]), None)
    if r is None:
        return
    base, words = rows[r][jb].split(), rows[r][j].split()
    if len(base) < 2 or len(words) <= 10 or len(words) <= EDGE_SURPLUS * len(base) \
            or _surplus_reading(rows[r][jb], rows[r][j], True):
        return
    for n in range(len(base) - 1, 0, -1):
        # as many words as the base first: `jigucchitabbaṃ tīhi`, with the next sutta's first
        # word, is nearer in letters to `jigucchitabbanti` (AN 3.18)
        part = _surplus_reading(Text(base[:n]), Text(words[:n + 1]), True) \
            or _surplus_reading(Text(base[:n]), rows[r][j], True)
        if part:
            m = len(part.split())
            two = [['', ''], ['', '']]
            two[0][jb], two[0][j] = Text(base[:n]), Text(words[:m])
            two[1][jb], two[1][j] = Text(base[n:]), Text(words[m:])
            rows[r:r + 1] = two
            return


def _free_moved_words(rows: list, jb: int, witnesses: list, report: dict) -> None:
    """`FREE_OMISSIONS`: the words the witness is silent on and prints a few words away, stuck to
    another reading, get a row of their own, where `_split_order` recognises them (SN 6.6: base
    `bhagavato santikā … gaccheyyāsi`, Sᵉ `bhagavato … santikā gacchasi`). The very same words
    only, at an end of a reading longer than its lemma, within `SPLIT_ORDER_WORDS`."""
    if len(witnesses) != 2:
        return
    j = 1 - jb
    for silent in [f for f in rows if f[jb] and not f[j]]:
        lemma = silent[jb].split()
        n, found = len(lemma), None
        r = next(i for i, f in enumerate(rows) if f is silent)
        for step in (1, -1):
            x, away = r + step, 0
            while 0 <= x < len(rows) and away <= SPLIT_ORDER_WORDS:
                base, words = rows[x][jb].split() if rows[x][jb] else [], \
                    rows[x][j].split() if rows[x][j] else []
                if base and len(words) > max(len(base), n) and lemma[0] not in base:
                    side = 'start' if words[:n] == lemma else 'end' if words[-n:] == lemma else None
                    if side and (found is None or away < found[0]):
                        found = (away, x, side, words)
                away += max(len(base), len(words))
                x += step
        if found is None:
            continue
        _, x, side, words = found
        alone = ['', '']
        alone[j] = Text(words[:n] if side == 'start' else words[-n:])
        rows[x][j] = Text(words[n:] if side == 'start' else words[:-n])
        rows.insert(x if side == 'start' else x + 1, alone)
        report['palabra movida, separada de otra lectura'] = \
            report.get('palabra movida, separada de otra lectura', 0) + 1


#: **The phrase repeated after a mark of the base** (docs/PLAN-peyyalas-ce.md, S7; 2026-12-23).
#: Where the base abbreviates and the witness writes the passage out, the witness prints the same
#: phrase twice, and CollateX may pair the base with the second: the first copy, with the words
#: before the mark, was left some rows before as a reading of other words, and those words were
#: said to be absent. MN 10, Cᵉ: «samaṃsalohitaṃ nhārusambandhaṃ…pe…» absent, printed «samaṃsalohitaṃ
#: nahārusambandhaṃ so imameva kāyaṃ…»; AN 3.34, Eᵉ: «yaṃ dosapakataṃ kammaṃ». Rare: in 206 units
#: and five editions, those two. Three steps, for a table of one witness:
#: `_repeated_after_mark` aligns those rows again, `_open_at_mark` parts a cell that holds the
#: marked word and the passage, and `_additions` takes the marked word in another spelling.
#: `False`: as before.
REPEATED_AFTER_MARK = True
REPEATED_CONTEXT = 5        # words before the silence the earlier copy must repeat
REPEATED_ZONE = 400         # words of either side in the rows aligned again, at most
ALIKE = 0.8                 # likeness of two words of over three letters at the same place


@functools.lru_cache(maxsize=100_000)
def _alike(a: str, b: str) -> bool:
    """The same word, or the same in another spelling (`nhāru-`/`nahāru-`). Only where the words
    around already say that it is the same place."""
    if a == b or canonical_sandhi(a) == canonical_sandhi(b) or _spelling(a) == _spelling(b):
        return True
    return min(len(a), len(b)) > 3 and \
        sequences.ratio(a, b, autojunk=False) >= ALIKE


def _pairs_free_at_marks(base: list, witness: list, marks: set) -> list:
    """`_pairs_free_at_marks_py`, over codes and arrays in C when compiled."""
    if not (ROWS_IN_C and _rows_fast is not None):
        return _pairs_free_at_marks_py(base, witness, marks)
    of_b, of_w, alike = _alike_codes([str(w) for w in base], [str(w) for w in witness])
    return _rows_fast.pairs_free_at_marks(of_b, of_w, alike, marks)


def _pairs_free_at_marks_py(base: list, witness: list, marks: set) -> list:
    """Pairs (base word, witness word) of the best alignment in order, where the words the witness
    has over the base cost next to nothing at a mark of the base (`marks`: how many base words
    precede it) and as a gap anywhere else."""
    less, n, m = float('-inf'), len(base), len(witness)
    #: states: 0 a pair, 1 base word alone, 2 witness word alone
    best = [[[less] * 3 for _ in range(m + 1)] for _ in range(n + 1)]
    came = [[[0] * 3 for _ in range(m + 1)] for _ in range(n + 1)]
    best[0][0][0] = 0.0
    for i in range(n + 1):
        for k in range(m + 1):
            if i and k and _alike(base[i - 1], witness[k - 1]):
                s = max(range(3), key=lambda x: best[i - 1][k - 1][x])
                best[i][k][0] = best[i - 1][k - 1][s] + (3.0 if base[i - 1] == witness[k - 1] else 2.0)
                came[i][k][0] = s
            if i:
                v = [best[i - 1][k][x] - (0.5 if x == 1 else 1.5) for x in range(3)]
                s = max(range(3), key=lambda x: v[x])
                best[i][k][1], came[i][k][1] = v[s], s
            if k:
                free = i in marks
                v = [best[i][k - 1][x] - ((0.0 if free else 0.5) if x == 2 else (0.5 if free else 1.5))
                     for x in range(3)]
                s = max(range(3), key=lambda x: v[x])
                best[i][k][2], came[i][k][2] = v[s], s
    pairs, i, k = [], n, m
    s = max(range(3), key=lambda x: best[n][m][x])
    while i or k:
        t = came[i][k][s]
        if s == 0:
            pairs.append((i - 1, k - 1))
            i, k = i - 1, k - 1
        elif s == 1:
            i -= 1
        else:
            k -= 1
        s = t
    return pairs[::-1]


def _row_of(jb: int, base: list, witness: list) -> list:
    """One row of a table of two, of those words."""
    row = ['', '']
    row[jb], row[1 - jb] = Text(base) if base else '', Text(witness) if witness else ''
    return row


def _rows_of_pairs(base: list, witness: list, pairs: list, marks: set, jb: int) -> list:
    """The rows those pairs make: equal words together; a word in another spelling, alone; what
    neither pairs, one against the other, except after a mark, where the witness's words
    have a row without base. A base word the witness writes as several keeps them all
    (`evaṃanatītoti`, «etaṃ anatītoti»)."""
    rows = []

    def like(a, b):
        return sequences.ratio(a, b, autojunk=False)

    def add(b, w):
        row = ['', '']
        row[jb], row[1 - jb] = Text(b) if b else '', Text(w) if w else ''
        rows.append(row)
    i0 = k0 = 0
    equal = [[], []]
    for i, k in pairs + [(len(base), len(witness))]:
        gap, extra = base[i0:i], witness[k0:k]
        if equal[0] and (gap or extra or i == len(base) or base[i] != witness[k] or i0 in marks):
            add(*equal)
            equal = [[], []]
        if extra and i0 in marks:
            add([], extra)
            extra = []
        joined = []
        if extra and not gap and i < len(base) and base[i] != witness[k] and \
                like(base[i], ''.join(extra) + witness[k]) > like(base[i], witness[k]):
            joined, extra = extra, []
        if extra and i in marks and gap:
            add(gap, [])
            add([], extra)
        elif gap and extra and len(gap) > len(extra):
            # fewer words than the base: against the most alike, and silence on either side
            n = len(extra)
            x = max(range(len(gap) - n + 1),
                    key=lambda y: sum(like(b, w) for b, w in zip(gap[y:y + n], extra)))
            for part, words in ((gap[:x], []), (gap[x:x + n], extra), (gap[x + n:], [])):
                if part:
                    add(part, words)
        elif gap or extra:
            add(gap, extra)
        if i < len(base):
            if base[i] == witness[k]:
                equal[0].append(base[i])
                equal[1].append(witness[k])
            else:
                add([base[i]], joined + [witness[k]])
        i0, k0 = i + 1, k + 1
    return rows


def _repeated_after_mark(rows: list, jb: int, witnesses: list, shift: int, marks: set,
                         report: dict) -> None:
    """Aligns again the rows between an earlier copy of the phrase and a silence at a mark of
    the base (`REPEATED_AFTER_MARK`). Kept only if more base words find their own, and all the
    silent ones up to the mark do (Vin I.13, Sᵉ: a silence set by hand, which stays)."""
    if len(witnesses) != 2 or not marks:
        return
    j, e = 1 - jb, len(rows) - 1
    while e >= 0:                               # backwards: new rows do not move those before
        if not rows[e][jb] or rows[e][j]:
            e -= 1
            continue
        a = e
        while a and rows[a - 1][jb] and not rows[a - 1][j]:
            a -= 1
        found = _repeated_from(rows, jb, j, a, e, shift, marks)
        if found is not None:
            start, n = found
            first = sum(len(r[jb].split()) for r in rows[start:a])
            base = [w for r in rows[start:e + 1] for w in r[jb].split()]
            witness = [w for r in rows[start:e + 1] for w in r[j].split()]
            ahead = shift + sum(len(r[jb].split()) for r in rows[:start])
            here = {m - ahead for m in marks if 0 < m - ahead <= len(base)}
            if max(len(base), len(witness)) <= REPEATED_ZONE:
                pairs = _pairs_free_at_marks(base, witness, here)
                had = sum(len(_pairs_free_at_marks(r[jb].split(), r[j].split(), set()))
                          for r in rows[start:e + 1] if r[jb] and r[j])
                if len(pairs) > had and set(range(first, first + n)) <= {i for i, _k in pairs}:
                    rows[start:e + 1] = _rows_of_pairs(base, witness, pairs, here, jb)
                    report['frase repetida tras la marca, alineada de nuevo'] = \
                        report.get('frase repetida tras la marca, alineada de nuevo', 0) + 1
                    a = start
        e = a - 1


def _repeated_from(rows: list, jb: int, j: int, a: int, e: int, shift: int, marks: set):
    """First row to align again for the silence of rows `a`–`e`, and how many of its words come
    before the mark; None if the witness does not
    print, before it, the same context followed by the silent words up to the mark."""
    before = shift + sum(len(r[jb].split()) for r in rows[:a])
    silent = [w for r in rows[a:e + 1] for w in r[jb].split()]
    n = min((m - before for m in marks if 0 < m - before <= len(silent)), default=0)
    if not n:
        return None
    words, row_of = [], []
    for x in range(a - 1, -1, -1):              # the witness's words, last first
        ws = rows[x][j].split()
        words += ws[::-1]
        row_of += [x] * len(ws)
        if len(words) > REPEATED_ZONE:
            break
    context = words[:REPEATED_CONTEXT]
    if len(context) < REPEATED_CONTEXT:
        return None
    ahead = silent[:n][::-1]
    for q in range(1, len(words) - n - REPEATED_CONTEXT + 1):
        if all(_alike(x, y) for x, y in zip(words[q:q + n], ahead)) and \
                all(_alike(x, y) for x, y in zip(words[q + n:], context)):
            k = q + n                           # as far back as both copies go on alike
            while k < len(words) and _alike(words[k], words[k - q - n]):
                k += 1
            x, seen = row_of[k - 1], 0
            while x and seen < REPEATED_ZONE // 4:      # and on to the last sure agreement
                r = rows[x - 1]
                if r[jb] and r[j] == r[jb] and len(r[jb].split()) >= EDGE_ANCHOR:
                    break
                seen += len(r[jb].split())
                x -= 1
            return x, n
    return None


def _open_at_mark(rows: list, jb: int, witnesses: list, shift: int, marks: set) -> list:
    """A cell with the marked word in the witness's spelling and the passage after it is parted at
    the mark (`REPEATED_AFTER_MARK`): MN 10, Cᵉ «nahārusambandhaṃ so imameva kāyaṃ…» on
    «nhārusambandhaṃ…pe…». `_additions` then judges the passage as any other. Returns the rows
    parted (the marked word, the passage and, if any, the silent words), for `_close_at_mark`."""
    opened = []
    if len(witnesses) != 2 or not marks:
        return opened
    j, x, position = 1 - jb, 0, shift
    while x < len(rows):
        base, words = rows[x][jb].split(), rows[x][j].split()
        position += len(base)
        n = len(base)
        if n and position in marks and len(words) >= n + 2 \
                and all(_alike(b, w) for b, w in zip(base, words)):
            rest = ['', '']
            rest[j] = Text(words[n:])
            rows[x][j] = Text(words[:n])
            rows.insert(x + 1, rest)
            opened.append((rows[x], rest))
            x += 1
        elif CE_PEYYALA and n > 1 and position in marks and witnesses[j] == SIGLUM['bjt']:
            k = _extended_after_silence(base, words)
            if k:
                silent, rest = ['', ''], ['', '']
                silent[jb], rest[j] = Text(base[:-k]), Text(words[k:])
                rows[x][jb], rows[x][j] = Text(base[-k:]), Text(words[:k])
                rows[x:x + 1] = [silent, rows[x], rest]
                opened.append((rows[x + 1], rest, silent))
                x += 2
        x += 1
    return opened


def _extended_after_silence(base: list, words: list) -> int:
    """How many words of the base stand before its mark and begin what Cᵉ has there, when a marked
    passage follows them (`CE_PEYYALA`); 0 if none. Tha-ap 111: the base «catupaññāsito kappe …
    paṭisambhidā catasso …pe…», Cᵉ «paṭisambhidā catasso ca vimokkhāpi ca aṭṭhime …»: some words Cᵉ
    has not, and a passage written whole, were one reading. The passage must reach the end, and hold
    none of the words that would be said absent: in Dhātuk I.6 they are further on, in the same text."""
    for k in range(min(len(base) - 1, len(words) - EXTENDED_WORDS), 1, -1):
        if words[:k] == base[-k:]:
            rest = words[k:]
            silent = {canonical_sandhi(w) for w in base[:-k]}
            return k if any(a <= EXTENDED_AHEAD and b == len(rest) - 1 for a, b, _ in _extended_in(rest)) \
                and not silent & {canonical_sandhi(w) for w in rest} else 0
    return 0


def _close_at_mark(rows: list, jb: int, opened: list, report: dict) -> set:
    """What `_additions` did not say `in full` goes back to its cell, as it was: no text is lost.
    Returns those rows: a reading too long for its lemma keeps there the marked word."""
    j, closed = 1 - jb, set()
    for row, rest, *silent in opened:
        if rest[j]:
            row[j], rest[j] = _tjoin((row[j], rest[j])), ''
            if silent:                  # the words parted as silent too (`_extended_after_silence`)
                row[jb], silent[0][jb] = _tjoin((silent[0][jb], row[jb])), ''
            closed.add(id(row))
        else:
            report['pasaje separado de la palabra marcada'] = \
                report.get('pasaje separado de la palabra marcada', 0) + 1
    return closed


def _marked_word(base: str, reading: str) -> str:
    """The words of a row closed again that stand for the base's, if they are not the same."""
    words = reading.split()[:len(base.split())]
    return Text(words) if ' '.join(words) != ' '.join(base.split()) else ''


#: **A passage a few words from the mark, taken to it** (docs/PLAN-peyyalas-ce.md, 2c; 2026-12-23).
#: Where a passage begins with the words it is followed by, the aligner may pair either copy, and
#: leaves the passage before or after the words it belongs with: DN 5, VRI «cittaṃ abhinīharati
#: abhininnāmeti…pe…», Cᵉ those words, 1,119 more and the same words again. The passage moves to the
#: mark only over words equal in the two editions, copy for copy, so that no pair of words changes
#: its text; with two marks it could be taken to, it stays where it was and nothing is said.
MOVED_TO_MARK = True


def _words_beside(rows: list, jb: int, j: int, x: int, step: int, count: int) -> tuple:
    """`count` base words from row `x` on, by `step`, if the witness has the same: (words, last
    row, words of that row not taken); (None, …) if it does not or its text is not continuous."""
    words = []
    while 0 <= x < len(rows) and len(words) < count:
        base, own = rows[x][jb].split(), rows[x][j].split()
        if not base or base != own:
            return None, x, []
        n = min(len(base), count - len(words))
        words = words + own[:n] if step > 0 else own[-n:] + words
        if len(words) == count:
            return words, x, own[n:] if step > 0 else own[:-n]
        x += step
    return None, x, []


def _moved_to_mark(rows: list, jb: int, witnesses: list, shift: int, first: bool, last: bool,
                   marks: set, report: dict) -> None:
    """Takes each passage without base that is up to `NEAR_MARK` words from a mark to that mark,
    where the text allows it (`MOVED_TO_MARK`)."""
    if len(witnesses) != 2 or not marks:
        return
    j = 1 - jb
    start, end = _edge_anchors(rows, jb, j)
    if start is None:
        return
    groups, position, x = [], shift, 0
    while x < len(rows):
        if rows[x][jb]:
            position += len(rows[x][jb].split())
        elif rows[x][j]:
            a = x
            while x + 1 < len(rows) and not rows[x + 1][jb]:
                x += 1
            if not (first and a < start) and not (last and x > end) and position not in marks:
                groups.append((a, x, position))
        x += 1
    for a, b, k in reversed(groups):            # backwards: the rows before keep their number
        passage = [w for x in range(a, b + 1) for w in rows[x][j].split()]
        places = []
        for m in sorted(marks):
            d = abs(m - k)
            if not 0 < d <= NEAR_MARK:
                continue
            step = 1 if m > k else -1
            beside, x, rest = _words_beside(rows, jb, j, b + 1 if m > k else a - 1, step, d)
            if beside is None:
                continue
            text = passage + beside if m > k else beside + passage
            if (text[:d] if m > k else text[-d:]) == beside:
                places.append((m > k, d, text, x, rest))
        if len(places) != 1:
            if places:
                report['pasaje con dos marcas a su alcance'] = \
                    report.get('pasaje con dos marcas a su alcance', 0) + 1
            continue
        after, d, text, x, rest = places[0]

        def row(own, base):
            r = ['', '']
            r[j], r[jb] = Text(own), Text(base) if base else ''
            return r
        if after:
            new = [row([w], [w]) for w in text[:d]] + [row(text[d:], None)]
            new += [row(rest, rest)] if rest else []
            rows[a:x + 1] = new
        else:
            new = [row(rest, rest)] if rest else []
            new += [row(text[:-d], None)] + [row([w], [w]) for w in text[-d:]]
            rows[x:b + 1] = new
        report['pasaje llevado a la marca de al lado'] = \
            report.get('pasaje llevado a la marca de al lado', 0) + 1


def _split_order(rows: list, jb: int, witnesses: list) -> dict:
    """Silences forming half a reordering: `{id(row): {siglum}}`.

    VRI `khemo maggo`, Thai `maggo khemo` (MN 19): CollateX matches one
    word and splits the other into a baseless witness column and a
    witnessless base column. The former was already suppressed by
    `_additions`, counted as `añadido que el testigo calla al lado` or left
    beside silence; the latter printed `omits` although present one row
    earlier. `verdad.py` measured the converse: adjacent swaps become
    omission plus insertion, 0 of 17 recognized by `transposed`.

    Recognize in CollateX's own table, without another aligner: witness
    silence plus a baseless row group within `SPLIT_ORDER_WORDS`
    words containing **exactly identical letters** (`canonical_sandhi`,
    ignoring spaces).

    **Measure word distance, not row distance.** The first version used
    three rows, like `_additions`, erasing genuine omissions in fabricated
    truth (`calidad-aparato/medir_orden.py`): one row may combine a whole
    agreement span, making an omitted word here and its counterpart moved
    twenty-five words later "two rows apart".

    **Exact letters, not containment.** Corpus census
    (`calidad-aparato/censo_orden.py`, 2,768 units, 60 rowwise inspections):
    exact equality gave 39 of 40 reorderings plus one uncertain case;
    mere containment in longer text gave 9 of 20, the rest different
    division, reading, or failed pairing.

    Each witness fragment justifies ONE nearest silence: if the base has
    `ca` twice and the witness one extra, only one moved; the other remains
    an omission.
    """
    def letters(txt):
        return ''.join(canonical_sandhi(w) for w in txt.split())

    sb, excluded = SIGLUM[BASE], {}
    for j, t in enumerate(witnesses):
        if t == sb:
            continue
        groups, i = [], 0
        while i < len(rows):
            if not rows[i][jb] and rows[i][j]:
                a = i
                while i + 1 < len(rows) and not rows[i + 1][jb]:
                    i += 1
                groups.append((a, i, letters(' '.join(
                    rows[x][j] for x in range(a, i + 1) if rows[x][j]))))
            i += 1
        if not groups:
            continue
        pairs = []
        for r, f in enumerate(rows):
            if not f[jb] or f[j]:
                continue
            lemma = letters(f[jb])
            for g, (a, b, lt) in enumerate(groups):
                if not lemma or lt != lemma:
                    continue
                # distance in WORDS: rows combine whole agreement spans,
                # so "three rows away" may mean twenty-five words
                entre = sum(max(len(rows[x][jb].split()), len(rows[x][j].split()))
                            for x in (range(b + 1, r) if r > b else range(r + 1, a)))
                if entre <= SPLIT_ORDER_WORDS:
                    pairs.append((entre, r, g))
        used_r, used_g = set(), set()
        for _, r, g in sorted(pairs):
            if r in used_r or g in used_g:
                continue
            used_r.add(r)
            used_g.add(g)
            excluded.setdefault(id(rows[r]), set()).add(t)
    return excluded


#: **Text beside the witness's own silence** («clase b», decision P2 withdrawn by Jorge,
#: 2026-11-22: «no»; docs/planes/PLAN-consulta-informe.md, phase 5). CollateX leaves the
#: witness's word in a column without base next to the base words it gives as silent: the
#: XML said the witness omits them while it prints a word there (Vin VII.47: base
#: `paripphositvā pariphositvā`, PTS `parippositvā`, «Eᵉ omits» twice). When that text resembles
#: the silent base words as much as an orphan must to be fused (`_ORPHAN_FUSION_THRESHOLD`),
#: it becomes the witness's reading of them; otherwise no reading is invented and the silence
#: is not printed either (`_class_b`). Window edges are left alone, as in `_additions`.
CLASS_B = True


def _class_b(rows: list, jb: int, witnesses: list, split_order: dict, primero: bool,
             postrero: bool, report: dict) -> dict:
    """`CLASS_B`: `{id(row): {siglum}}`, the silences not to print; mutates `rows` for the
    text that becomes a reading. After `_split_order` (equal letters are a reordering)."""
    out = {}
    if not CLASS_B:
        return out
    n = len(rows)
    for j, t in enumerate(witnesses):
        if t == SIGLUM[BASE]:
            continue
        desde, hasta = _edge_anchors(rows, jb, j)
        if desde is None:
            continue
        i = 0
        while i < n:
            if rows[i][jb]:
                i += 1
                continue
            a = i
            while i + 1 < n and not rows[i + 1][jb]:
                i += 1
            b = i
            i += 1
            if (primero and a < desde) or (postrero and b > hasta):
                continue
            text = _tjoin(rows[x][j] for x in range(a, b + 1))
            if not str(text).strip():
                continue
            cands = [v for v in (a - 1, b + 1) if 0 <= v < n and rows[v][jb] and not rows[v][j]
                     and t not in split_order.get(id(rows[v]), ())]
            if not cands:
                continue
            glued = elementary.remove(str(text), ' ')
            score, best = max((sequences.ratio(glued, elementary.remove(rows[v][jb], ' ')), v)
                              for v in cands)
            if score >= _ORPHAN_FUSION_THRESHOLD:
                rows[best][j] = text
                for x in range(a, b + 1):
                    rows[x][j] = ''
                report['añadido junto a un silencio: unido como lectura'] = \
                    report.get('añadido junto a un silencio: unido como lectura', 0) + 1
            else:
                for v in cands:
                    out.setdefault(id(rows[v]), set()).add(t)
    return out


#: **What `_additions` does with a witness's text without base, by edition**
#: (docs/PLAN-peyyalas-ce.md, S10; 2026-12-23): the counts it adds to the report are of all the
#: witnesses together, and did not say whose text was left out. `BY_EDITION` keeps the same
#: counts as `siglum|key`; the totals stay as they were (the headnote reads them). No note changes.
BY_EDITION = 'texto de más por edición'
COUNTED_BY_EDITION = (
    'escrito entero donde la base abrevia', 'in full situado por el contexto',
    'in full con sitio ambiguo', 'in full donde el testigo también abrevia',
    'escrito en parte donde la base abrevia', 'texto delante de un in full, sin imprimir', 'en la marca, con otra lectura delante',
    'añadido junto a la marca de la base', 'añadido junto a un silencio',
    'añadido que el testigo calla al lado', 'añadido sin palabra delante', 'adiciones',
    'in full situado por su peyyāla extendido')

#: **The extended peyyālas of Cᵉ** (docs/PLAN-peyyalas-extendidos-ce.md, phase 3; Jorge, 2026-12-25):
#: passages that Cᵉ writes whole where their formula can be abbreviated, found before the collation
#: by the formulas alone (`sources.ce_peyyala`, `data/support/ce-peyyala.json`). At a mark of the VRI
#: the text of Cᵉ without base that begins with one of them is what that mark leaves out, also where
#: the words before the mark are repeated and the place was not known: MN 63, «asassato lokoti vā
#: …pe…», 36 words. It is said `in full` (D1). **A mark is not a reason to be silent**: a word of Cᵉ
#: inside a passage that the VRI writes too is a reading as any other («taṃ tatiyaṃ jhānaṃ»), and
#: where the VRI has no mark a passage is still an addition. `False`: as before.
CE_PEYYALA = True
EXTENDED_WORDS = 3          # words of a marked passage, at least
EXTENDED_AHEAD = 2          # words of the text without base before the passage, at most: «abhikkantaṃ
                            # bhante [abhikkantaṃ bhante seyyathāpi…]» (Vin V.34)
EXTENDED_OTHER = 'palabra distinta dentro de un peyyāla extendido de Cᵉ'
EXTENDED_ALIKE = 0.5        # words two passages of one formula must share to be compared


def _extended_in(words: list) -> list:
    """`[(first, last, ref)]`: the marked passages of Cᵉ that are whole in `words`, by their indexes."""
    from foureditions.sources import ce_xml
    at = {}
    for i, w in enumerate(words):
        for ref, n in origin_of(w):
            at.setdefault(ref, {}).setdefault(n, i)
    first, last = {}, {}
    for ref, places in at.items():
        file, _, page = str(ref).rpartition(':')
        got = ce_xml.page(file, int(page)) if file and page.isdigit() else None
        for p in got.passages if got else ():
            if p.part in ('', ce_xml.FIRST) and p.first in places:
                first[p.ref] = places[p.first]
            if p.part in ('', ce_xml.LAST) and p.last in places:
                last[p.ref] = places[p.last]
    return sorted((first[r], last[r], r) for r in first
                  if r in last and last[r] - first[r] + 1 >= EXTENDED_WORDS)


def _extended_at_mark(rows: list, jb: int, j: int, q: int, words: list) -> bool:
    """Do these words of Cᵉ, without base at a mark, begin with a marked passage, and do the two
    editions go on alike after them (row `q`)?"""
    if q >= len(rows) or not rows[q][j] or not rows[q][jb] \
            or not _alike(rows[q][jb].split()[0], rows[q][j].split()[0]):
        return False
    return any(a <= EXTENDED_AHEAD for a, _, _ in _extended_in(words))


def _extended_other_words(words: list) -> list:
    """`[[ref, word, usual word]]`: where the marked passages in `words` differ from what Cᵉ prints most
    often for the same formula (`ananucchaviyaṃ`, vp-mv:94; `ananucchavikaṃ`). For the report: the
    note says that the passage is written whole, not how."""
    from foureditions.sources import ce_peyyala
    out = []
    for _, _, ref in _extended_in(words):
        here, usual = (_for_collation(x).split() for x in ce_peyyala.usual(ref))
        if not usual:
            continue
        a, b = ([canonical_sandhi(w) for w in x] for x in (here, usual))
        if sequences.ratio(a, b, autojunk=False) < EXTENDED_ALIKE:
            continue                    # the same beginning and end, but another text
        out += [[ref, ' '.join(here[i:k]), ' '.join(usual[m:n])]
                for kind, i, k, m, n in sequences.opcodes(a, b)
                if kind != 'equal' and ''.join(a[i:k]) != ''.join(b[m:n])]     # not `nāgo va`, `nāgova`
    return out


def _additions(rows: list, jb: int, witnesses: list, shift: int,
               primero: bool, postrero: bool, marcas: set, report: dict,
               con_marcas=None, apart: bool = False) -> tuple:
    """Attach witness additions to the preceding base row as `Y X` (N18),
    returning addition cells: `{(id(row), siglum)}`, those at a mark, and those written
    in part, with the number of the witness's own marks in each.

    Previously discarded baseless CollateX material (`if not base: continue`)
    is classified as in the phase 1 census:

    - **Window boundary**: before first or after last agreement run
      (`_edge_anchors`), in outermost blocks only. Discard as another unit.
    - **Exactly at a base mark**: witness supplies the full abbreviated
      passage (N16, phase 4). Attach like an addition but mark separately
      (`completas`) for `in full` printing.
    - **Near a mark but not at it**: fragments CollateX displaced a few
      words (control observed one and five). Count without printing:
      passage identity is unknown.
    - **Beside same-witness silence**: half a split replacement (DN 4
      pattern). Not an addition; repair is question P2. Count, do not print.
    - **Everything else is an addition**, attached to the preceding base row.

    **Text omitted by the witness a few rows away** is transposition,
    likewise counted without printing.

    If the preceding row groups words, split to attach only to its last
    word, provided all witnesses agree exactly with base; other splitting
    would shift their entries.

    Identify rows by object, not index: splitting shifts later indices;
    `_collate` traverses the already split rows.

    `apart`: a table of one witness has longer rows, so «a few rows away» is measured in words
    (`SPLIT_ORDER_WORDS`), and a passage does not take with it the text before its marked word
    when it does not need it (AN 9.29: each of two marks in a row has its own passage).
    """
    sb = SIGLUM[BASE]
    añadidas, completas, partial = set(), set(), {}
    for j, t in enumerate(witnesses):
        if t == sb:
            continue
        already = {key: report.get(key, 0) for key in COUNTED_BY_EDITION}
        desde, hasta = _edge_anchors(rows, jb, j)
        groups, i = [], 0
        while i < len(rows):
            if not rows[i][jb]:
                a = i
                while i + 1 < len(rows) and not rows[i + 1][jb]:
                    i += 1
                if any(rows[x][j] for x in range(a, i + 1)):
                    groups.append((a, i))
            i += 1
        k_de, position = [], shift
        for f in rows:
            k_de.append(position)
            if f[jb]:
                position += len(f[jb].split())
        for a, b in reversed(groups):          # backwards: splitting does not
            if desde is None or (primero and a < desde) \
                    or (postrero and b > hasta):  # shift pending groups
                continue                        # window boundary
            if not any(rows[x][j] for x in range(a, b + 1)):
                continue                        # already included in a complete passage
            k = k_de[a]
            p, q = a - 1, b + 1
            # **Exactly at the base mark** (N16, phase 4): witness supplies the
            # abbreviated passage. Attach to the marked word —VRI attaches marks
            # to preceding words— only if witness and base agree there.
            # A different preceding reading leaves its end/passage start ambiguous:
            # count without printing.
            en_marca = k in marcas
            # …or in the witness's own spelling (`REPEATED_AFTER_MARK`): one word against one
            spelled = (REPEATED_AFTER_MARK and apart and en_marca and p >= 0
                       and rows[p][j] != rows[p][jb]
                       and len(rows[p][j].split()) == len(rows[p][jb].split()) == 1
                       and _alike(rows[p][jb].split()[0], rows[p][j].split()[0]))
            if en_marca and not spelled and (p < 0 or rows[p][j] != rows[p][jb]):
                report['en la marca, con otra lectura delante'] = \
                    report.get('en la marca, con otra lectura delante', 0) + 1
                continue
            if not en_marca and any(abs(k - m) <= NEAR_MARK for m in marcas):
                report['añadido junto a la marca de la base'] = \
                    report.get('añadido junto a la marca de la base', 0) + 1
                continue
            if p < 0:
                report['añadido sin palabra delante'] = \
                    report.get('añadido sin palabra delante', 0) + 1
                continue
            if not rows[p][j] or (q < len(rows) and not rows[q][j]):
                report['añadido junto a un silencio'] = \
                    report.get('añadido junto a un silencio', 0) + 1
                continue
            text = _tjoin(rows[x][j] for x in range(a, b + 1))
            # Text supplied here but omitted a few rows away is not an addition:
            # the same word reordered (DN 11, Sᵉ `kevaṭṭa so` for `so kevaṭṭa`).
            # Attaching it would print both `inserts` and
            # `omits` for one word.
            calladas = set()
            for r in (*range(max(0, a - 1 - TRANSPOSED_NEIGHBORHOOD), a),
                      *range(b + 1, min(len(rows), b + 2 + TRANSPOSED_NEIGHBORHOOD))):
                if rows[r][jb] and not rows[r][j]:
                    if apart and sum(max(len(rows[x][jb].split()), len(rows[x][j].split()))
                                     for x in (range(r + 1, a) if r < a else range(b + 1, r))) \
                            > SPLIT_ORDER_WORDS:
                        continue
                    calladas |= {canonical_sandhi(w) for w in rows[r][jb].split()}
            if not en_marca and calladas & {canonical_sandhi(w) for w in text.split()}:
                report['añadido que el testigo calla al lado'] = \
                    report.get('añadido que el testigo calla al lado', 0) + 1
                continue
            # **Full passages may begin BEFORE the marked word** (phase 4; reviewer
            # contradicted 27 %). A repeated word —`vedanaṃ … vedanaṃ vedanāya…`,
            # MN 44— may align to its repetition in CollateX, leaving preceding
            # text baseless immediately before it. The witness reading
            # then consists of its continuous preceding text,
            # matched word and following text.
            sin_partir = in_part = False
            if en_marca:
                # **Do not trust which repetition CollateX matched to the marked word**
                # (Jorge, 2026-10-09, option b). Read CONTINUOUS witness text in the
                # region —preceding row, baseless pre-mark text, marked word—
                # and search the two words immediately before the base mark.
                # If unique, the passage is subsequent witness text,
                # exactly the model's claim.
                # If absent or repeated, the mark's witness location
                # remains unknown:
                # do not print.
                r = p - 1
                while r >= 0 and not rows[r][jb]:
                    r -= 1
                previas = [x for x in range(r + 1, p) if rows[x][j]]
                before = _tjoin(rows[x][j] for x in previas)
                after = text.split()
                ahead = rows[r][j].split()[-1:] if r >= 0 and rows[r][j] else []
                followed = ahead + before.split() + rows[p][j].split()
                base_words = rows[p][jb].split()
                anchor = (base_words[-2:] if len(base_words) > 1 else
                         (rows[r][jb].split()[-1:] if r >= 0 else []) + base_words)
                if spelled:
                    # the word before it too, if it is that word in the witness's spelling (MN 10,
                    # Cᵉ «nimmaṃsalohitamakkhitaṃ nahārusambandhaṃ»)
                    first_word = ahead if ahead and anchor[:-1] and _alike(anchor[0], ahead[0]) \
                        else anchor[:-1]
                    anchor = first_word + rows[p][j].split()
                c_anchor = [canonical_sandhi(w) for w in anchor]
                c_segment = [canonical_sandhi(w) for w in followed]
                n_a = len(c_anchor)
                where = [i for i in range(len(c_segment) - n_a + 1)
                         if c_segment[i:i + n_a] == c_anchor]
                # …unique **throughout the region**, not only adjacent to the mark:
                # countdowns (DN 22, `pañca vassāni` … `cattāri vassāni`) repeat
                # the preceding context within the passage; the first occurrence
                # lies in another row. Inspect witness text from `ZONE_IN_FULL`
                # base words before the mark through its written end;
                # multiple occurrences leave identity unknown,
                # so do not print.
                zone, en = [], shift
                for x in range(b + 1):          # calculate positions as needed:
                    if en >= k - ZONE_IN_FULL:  # splitting rows invalidates `k_de`
                        zone += [canonical_sandhi(w) for w in rows[x][j].split()]
                    if rows[x][jb]:
                        en += len(rows[x][jb].split())
                times = sum(1 for i in range(len(zone) - n_a + 1)
                            if zone[i:i + n_a] == c_anchor)
                elegido = None
                if len(where) != 1 or times > 1:
                    # Phase 4b: decide using LONG preceding context.
                    elegido = _occurrence_by_context(rows, jb, j, k, b,
                                                      shift, c_anchor)
                    if elegido is None and CE_PEYYALA and apart and t == SIGLUM['bjt'] \
                            and _extended_at_mark(rows, jb, j, q, after):
                        # …or Cᵉ's own formulas say that the passage begins here
                        elegido = after, [w for x in range(max(0, p - 2 * SIDE_AT_SITE), p + 1)
                                          for w in rows[x][j].split()][-SIDE_AT_SITE:]
                        how = 'in full situado por su peyyāla extendido'
                    elif elegido is None:
                        report['in full con sitio ambiguo'] = \
                            report.get('in full con sitio ambiguo', 0) + 1
                        continue
                    else:
                        how = 'in full situado por el contexto'
                    report[how] = report.get(how, 0) + 1
                    text = Text(elegido[0])
                    previous = elegido[1]
                    sobra = 0
                else:
                    text = Text(followed[where[0] + n_a:] + text.split())
                    sobra = where[0] - len(ahead)
                    previous = ([w for x in range(max(0, r - 8), max(0, r))
                               for w in rows[x][j].split()]
                              + (rows[r][j].split()[:-1] if r >= 0 else [])
                              + followed[:where[0] + n_a])
                if apart and text.split() == after:
                    previas, sobra = [], 0          # the text before is another matter
                if sobra > 0:
                    report['texto delante de un in full, sin imprimir'] = \
                        report.get('texto delante de un in full, sin imprimir',
                                    0) + sobra
                # **The witness must not abbreviate here either**: marked text must
                # contain preceding context followed by the complete unmarked passage.
                siguiente = next((rows[x][j].split() for x in range(b + 1, len(rows))
                                  if rows[x][j]), [])
                whole = con_marcas is not None and _written_without_mark(
                    con_marcas(t), c_anchor, text.split()) \
                    and _without_mark_at_site(con_marcas(t), previous, text.split(), siguiente)
                if con_marcas is not None and (MARKED_IS_NOT_WHOLE if whole else WRITTEN_IN_PART):
                    # …or it does further on, and what it writes until then is told (2b)
                    own = _own_marks(con_marcas(t), previous, text.split())
                    whole = whole and not own
                if not whole and WRITTEN_IN_PART and con_marcas is not None:
                    in_part = bool(own) and own[0] > 0
                if not whole and not in_part:
                    report['in full donde el testigo también abrevia'] = \
                        report.get('in full donde el testigo también abrevia',
                                    0) + 1
                    continue
                for x in previas:
                    rows[x][j] = ''
                if not spelled:
                    rows[p][j] = rows[p][jb]
                # preceding text already distributed: exclude from reading, but
                # prevent row splitting (not all witnesses share the junction)
                sin_partir = bool(previas)
            n = len(rows[p][jb].split())
            # Split only when ALL agree with base: identical word counts with
            # different readings cannot establish correspondence
            # (MN 27, Eᵉ `saṅgho ti` for `bhagavato sāvakasaṅghoti`
            # was incorrectly split into `saṅgho` | `ti`).
            if n > 1 and not sin_partir and all(c == rows[p][jb] for c in rows[p]):
                head = [Text(c.split()[:-1]) for c in rows[p]]
                tail = [Text(c.split()[-1:]) for c in rows[p]]
                rows[p:p + 1] = [head, tail]
                a, b, p = a + 1, b + 1, p + 1
            rows[p][j] = _tjoin((rows[p][j], text))
            for x in range(a, b + 1):
                rows[x][j] = ''
            añadidas.add((id(rows[p]), t))
            if en_marca:
                completas.add((id(rows[p]), t))
                key = 'escrito entero donde la base abrevia'
                if in_part:
                    partial[id(rows[p]), t] = len(own)
                    key = 'escrito en parte donde la base abrevia'
                report[key] = report.get(key, 0) + 1
                if CE_PEYYALA and t == SIGLUM['bjt']:
                    other = _extended_other_words(text.split())
                    if other:
                        report.setdefault(EXTENDED_OTHER, []).extend(other)
            else:
                report['adiciones'] = report.get('adiciones', 0) + 1
        for key, n in already.items():
            if report.get(key, 0) > n:
                d = report.setdefault(BY_EDITION, {})
                d[f'{t}|{key}'] = d.get(f'{t}|{key}', 0) + report[key] - n
    return añadidas, completas, partial


def witness_marks(raw: str, base_txt: str, preparado: str) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.witness_marks(sys.modules[__name__], raw, base_txt, preparado)
    return witness_marks_py(raw, base_txt, preparado)


def witness_marks_py(raw: str, base_txt: str, preparado: str) -> list:
    """Witness abbreviation marks in ITS OWN collation words (`preparado`):
    `m` locates a mark between words `m-1` and `m`.

    Direct `inserts …pe…` evidence —the witness's printed mark and preceding
    word— bypasses colony and expansion, which estimate extent and may
    overreach. Marked text (`text_with_marks`) and collation text share
    normalization; if wordwise agreement still fails (trimmed windows,
    mark-blocked junctions), match content and exclude marks whose preceding
    word cannot be matched, making no claim about them."""
    sin, position = [], []
    for w in text_with_marks_py(raw, base_txt):
        if w == _SENTINEL:
            if sin and (not position or position[-1] != len(sin)):
                position.append(len(sin))
        else:
            sin.append(w)
    rec = preparado.split()
    if not position or not rec:
        return []
    if sin == rec:
        return position
    a_rec = {}
    for a, b, n in sequences.blocks(sin, rec):
        for k in range(n):
            a_rec[a + k] = b + k
    return sorted({a_rec[m - 1] + 1 for m in position if m - 1 in a_rec})


# **Database-braced PTS words are not attributed to the edition**
# (Jorge, 2026-10-11: "must be verifiable against a scan… treat them as absent";
# see `pts._BRACE`). Braces contain corrected forms replacing printed forms,
# absent from the database. Keep words in collated text —removing them would
# falsely report "Eᵉ omits" where print contains text—, but count
# rather than print PTS readings containing them.
#
# **Since 2026-11-02, braces ARE readings** (Jorge: "all braces contain valid readings
# to consider"): GRETIL Vinaya braces include official PTS errata (Pruitt, VinCorr:
# 176 corrections already braced); the earlier rule suppressed those readings.
# `LLAVES_SON_LECTURA = False` restores the 2026-10-11 rule.
BRACES_ARE_READING = True
WITHOUT_BRACES = 'pts·sin llaves'       # in `sheets`: pages without those words
BETWEEN_BRACES = 'lecturas de la PTS con una palabra entre llaves, no afirmadas'


def witness_braces(sheets_e: list, hojas_sin: list, preparado: str) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.witness_braces(sys.modules[__name__], sheets_e, hojas_sin, preparado)
    return witness_braces_py(sheets_e, hojas_sin, preparado)


def witness_braces_py(sheets_e: list, hojas_sin: list, preparado: str) -> list:
    """For each PTS collation word, whether it originates in database braces.
    Match by content, not counts, as in `witness_pages`.

    Each page exists with and without braced words. Differences originate
    in braces, including partly braced words (`{pubbe-}nivāso`). Match that
    list against collation text; unmatched junction words count as braced
    if any word occupying their gap was braced."""
    rec = preparado.split()
    if not sheets_e or not hojas_sin or not rec:
        return [False] * len(rec)
    # **By position when both lists correspond** (2026-10-31): PTS Jātaka arrives as verse
    # pieces, several sharing a page (`Ja V 92`). Reference matching compared every piece
    # with the page's LAST piece; Ja 519 falsely marked 327/493 unbraced words as braced,
    # suppressing readings. With unique pages, behavior is unchanged.
    if [r for r, _ in sheets_e] == [r for r, _ in hojas_sin]:
        pairs = [(t, s) for (_, t), (_, s) in zip(sheets_e, hojas_sin)]
    else:
        sin = dict(hojas_sin)
        pairs = [(t, sin.get(r, t)) for r, t in sheets_e]
    pal, mark = [], []
    for text, texto_sin in pairs:
        con = _for_collation(text).split()
        rest = _for_collation(texto_sin).split()
        m = [True] * len(con)
        for a, b, n in sequences.blocks(con, rest):
            for k in range(n):
                m[a + k] = False
        pal.extend(con)
        mark.extend(m)
    out = [False] * len(rec)
    if not any(mark):
        return out
    for op, a0, a1, b0, b1 in sequences.opcodes(pal, rec):
        if op == 'equal':
            out[b0:b1] = mark[a0:a1]
        elif op == 'replace' and any(mark[a0:a1]):
            out[b0:b1] = [True] * (b1 - b0)
    return out


def witness_pages(sheets_e: list, preparado: str) -> list:
    if PREP_IN_C and _prep_fast is not None:
        return _prep_fast.witness_pages(sys.modules[__name__], sheets_e, preparado)
    return witness_pages_py(sheets_e, preparado)


def witness_pages_py(sheets_e: list, preparado: str) -> list:
    """Source page for every page-cited witness collation word: one citation
    (`mn-1:136`) per `preparado` word, or `None`.

    Witness text combines pages (`texts`), followed by whole-window
    normalization, junctions (`_join_divisions`) and trimming. Do not count:
    pass each page through `_for_collation` and match content against
    collation text. Unmatched words —junctions, normalization joining across
    pages— inherit the last matched word's page, lying between words of
    known provenance."""
    pal, pag = [], []
    for ref, text in sheets_e or ():
        w = _for_collation(text).split()
        pal.extend(w)
        pag.extend([ref] * len(w))
    rec = preparado.split()
    if not pal or not rec:
        return []
    out = [None] * len(rec)
    for a, b, n in sequences.blocks(pal, rec):
        for k in range(n):
            out[b + k] = pag[a + k]
    ultima = None
    for k, x in enumerate(out):
        if x is None:
            out[k] = ultima
        else:
            ultima = x
    return out


def _rows_of(rows: list, j: int) -> list:
    """Row containing each word of witness `j`, in order."""
    return [i for i, f in enumerate(rows) for _ in f[j].split()]


def _part(rows: list, jb: int, fa: list, k: int, untouchable: set,
           marcas: list):
    """Split row `fa` after its first `k` words, inserting their new row
    before it. Return that row, or `None` if unsplittable: additions,
    `in full`, or any witness/base disagreement prevent identifying cell
    boundaries. Transfer recorded marks (`[siglum, column, row, preceding
    cell words]`) to their corresponding half."""
    if id(fa) in untouchable or any(c and c != fa[jb] for c in fa) \
            or not 0 < k < len(fa[jb].split()):
        return None
    ahead = [Text(c.split()[:k]) for c in fa]
    for q in range(len(fa)):
        fa[q] = Text(fa[q].split()[k:])
    rows.insert(next(i for i, g in enumerate(rows) if g is fa), ahead)
    for e in marcas:
        if e[2] is fa and ahead[e[1]]:
            if e[3] <= k:
                e[2] = ahead
            else:
                e[3] -= k
    return ahead


def _pull(rows: list, jb: int, e: list, untouchable: set, marcas: list) -> None:
    """Join words left by the aligner before a witness mark to preceding
    printed witness text (`e`, updated).

    Witness `… dīghaṃ assasāmīti pajānāti …pe…`, base formula repeated four
    times: the aligner matches `dīghaṃ` to repetition two, `assasāmīti` to
    three, `pajānāti` to four, displacing the mark eighteen words (MN 10,
    §107). Keep continuous pre-mark witness text continuous: move each
    isolated word to the START of silence following printed text, only
    if base text agrees exactly there. Preserve the same matches, moving
    the whole gap after them as the mark indicates. Split rows with
    additional base words (`_part`)."""
    j = e[1]

    def num(f):
        return next(i for i, g in enumerate(rows) if g is f)
    r = num(e[2])
    con = [i for i in range(r + 1) if rows[i][j]]
    islands = []
    while len(con) >= 2 and len(islands) < _ISLANDS:
        p, x = con[-2], con[-1]
        if not any(rows[i][jb] and not rows[i][j] for i in range(p + 1, x)):
            break
        islands.append(rows[x])
        con.pop()
    for fx in reversed(islands):
        x = num(fx)
        if fx[jb] != fx[j]:
            continue                    # not a match: do not move
        p = max((i for i in range(x) if rows[i][j]), default=-1)
        a = next((i for i in range(p + 1, x) if rows[i][jb] and not rows[i][j]),
                 None)
        if a is None:
            continue
        fa, island = rows[a], fx[j].split()
        pb = fa[jb].split()
        if pb[:len(island)] != island:
            continue
        if len(pb) > len(island):
            fa = _part(rows, jb, fa, len(island), untouchable, marcas)
            if fa is None:
                continue
        fa[j], fx[j] = fx[j], ''
        for o in marcas:                # THIS witness's marks in that cell
            if o[2] is fx and o[1] == j:
                o[2] = fa


_ISLANDS = 12     # isolated words before a mark considered for joining


#: **What the witness prints before its mark belongs to the words it prints,
#: not to the next ones** (2026-11-13, docs/planes/PLAN-defectos-fase4.md phase
#: 2; Jorge: uncross only with the mark glued and the same letters). Base
#: `phasso na sukhavedaniyo na dukkhavedaniyo…pe…`, PTS `phasso na
#: sukhavedanīyo —pe—`: the aligner pairs the witness's `na sukhavedanīyo`
#: with the base's second pair (`na` = `na`, `sukhavedanīyo` against
#: `dukkhavedaniyo`) and leaves the first silent: «Eᵉ omits na sukhavedaniyo»,
#: which the book prints (Kv I.60, p. 353). When a silence is followed, with
#: no other silence between, by rows of that witness ending at its own mark,
#: and the witness's words in those rows are, letter for letter (by
#: `canonical_sandhi`, or without diacritics), the silent base words, the
#: witness's words go to the silent row and the rows after it stay silent,
#: with the mark after the words it was printed after. Nothing else is moved.
UNCROSS_AT_MARK = True
_UNCROSS_ROWS = 4        # rows between the silence and the mark


def _bare(text: str) -> str:
    import unicodedata
    s = unicodedata.normalize('NFD', canonical_sandhi(text))
    return ''.join(ch for ch in s if not unicodedata.combining(ch))


def _uncross_at_mark(rows: list, jb: int, anotadas: list, untouchable: set,
                     report: dict) -> None:
    for e in anotadas:
        t, j, f, q = e
        if f is None or not f[j] or q != len(f[j].split()) or f[j] == f[jb] or not f[jb]:
            continue                    # the mark closes a row where the witness differs
        s = next(i for i, g in enumerate(rows) if g is f)
        r = s - 1
        while r >= 0 and s - r <= _UNCROSS_ROWS and rows[r][jb] and rows[r][j] \
                and rows[r][j] == rows[r][jb]:
            r -= 1
        if r < 0 or s - r > _UNCROSS_ROWS or not rows[r][jb] or rows[r][j]:
            continue                    # no silence right before
        span = rows[r + 1:s + 1]
        if any(id(g) in untouchable for g in rows[r:s + 1]) \
                or any(o is not e and o[1] == j and any(o[2] is g for g in rows[r:s + 1])
                       for o in anotadas):
            continue
        said = _tjoin(g[j] for g in span)
        silent = rows[r][jb]
        if canonical_sandhi(said) != canonical_sandhi(silent) and _bare(said) != _bare(silent):
            continue
        rows[r][j] = said
        for g in span:
            g[j] = Text([])
        e[2], e[3] = rows[r], len(said.split())
        report['omisión ante la marca, descruzada'] = \
            report.get('omisión ante la marca, descruzada', 0) + 1


#: **A keyword between two marks resumes the text where its word is** (2026-12-12,
#: docs/PLAN-alineador-de-limites.md). The PTS abridges the Apadāna's refrain to the first word
#: of each stanza: «kilesā …pe… sāgataṃ …pe… paṭisambhidā …pe…» (Tha-ap 439). The aligner set
#: «sāgataṃ» in the first silent row after «kilesā …pe…», «jhāpitā mayhaṃ», and the rows of
#: «svāgataṃ vata me āsi» stayed silent: «jhāpitā mayhaṃ] Eᵉ sāgataṃ». When a witness's single
#: word stands between its marks, in a row of several base words or of one it does not resemble,
#: and that row or one of the next `_RESUME_ROWS` rows, all silent for it, has a base word within
#: `UNCROSS_RATE` edits per letter of it (without diacritics), that row is split around that word
#: (`_part_before`) and the witness's word, with its mark, goes there (Tha-ap 399: the VRI writes
#: more of the refrain, «jhāpitā mayhaṃ … svāgataṃ vata me āsi», in one row). Nothing else is
#: moved.
RESUME_AFTER_MARK = True
_RESUME_ROWS = 8


def _part_before(rows: list, jb: int, fa: list, k: int, marcas: list):
    """`_part` for a row that may carry additions at its end (`_additions`: `Y X`): every cell
    with text begins with the row's base words, the first `k` go to a new row before it, and the
    row keeps the rest with its additions and its identity. `None` when a cell does not begin
    with the base words."""
    base = fa[jb].split()
    if not 0 < k < len(base):
        return None
    for c in fa:
        if c and [str(x) for x in c.split()[:len(base)]] != [str(x) for x in base]:
            return None
    ahead = [Text(c.split()[:k]) if c else Text([]) for c in fa]
    for q in range(len(fa)):
        if fa[q]:
            fa[q] = Text(fa[q].split()[k:])
    rows.insert(next(i for i, g in enumerate(rows) if g is fa), ahead)
    for e in marcas:
        if e[2] is fa and ahead[e[1]]:
            if e[3] <= k:
                e[2] = ahead
            else:
                e[3] -= k
    return ahead


def _resume_after_mark(rows: list, jb: int, anotadas: list, own_additions: set,
                       report: dict) -> None:
    """`own_additions`: `(id(row), siglum)` of the rows where that witness has an addition or
    text in full (`_additions`): its word is not moved out of them; the other witnesses'
    additions stay at the end of their row (`_part_before`)."""
    from foureditions.alignment.bounds import distance, letters

    def rate(a, b):
        a, b = letters(a), letters(b)
        return distance(a, b) / max(len(a), len(b), 1)

    def at(g):
        return next(i for i, x in enumerate(rows) if x is g)
    for e in list(anotadas):
        t, j, f, q = e
        if f is None or not f[j] or q != len(f[j].split()):
            continue                    # a mark that closes its cell
        s = at(f)
        r = next((i for i in range(s + 1, len(rows)) if rows[i][j]), None)
        if r is None or not rows[r][jb] or (id(rows[r]), t) in own_additions:
            continue
        w = rows[r][j]
        if len(w.split()) != 1 or not any(o[1] == j and o[2] is rows[r] and o[3] == 1
                                          for o in anotadas):
            continue                    # one word, closed by its own mark
        here = rows[r][jb].split()
        k = next((i for i, b in enumerate(here) if rate(w, b) <= UNCROSS_RATE), None)
        if k is not None and len(here) == 1:
            continue                    # it is where its word is
        found = (r, k) if k is not None else None
        for x in range(r + 1, min(len(rows), r + 1 + _RESUME_ROWS)) if found is None else ():
            if rows[x][j]:
                break
            words = rows[x][jb].split()
            k = next((i for i, b in enumerate(words) if rate(w, b) <= UNCROSS_RATE), None)
            if k is not None:
                found = (x, k)
                break
        if found is None:
            continue
        x, k = found
        old, target = rows[r], rows[x]
        old[j] = Text([])               # the witness's word leaves its row before any split
        if k > 0 and _part_before(rows, jb, target, k, anotadas) is None:
            old[j] = w
            continue
        if len(target[jb].split()) > 1:
            head = _part_before(rows, jb, target, 1, anotadas)
            if head is None:
                old[j] = w
                continue
            target = head
        target[j] = w
        for o in anotadas:
            if o[1] == j and o[2] is old:
                o[2] = target
        report['palabra tras la marca, a su fila'] = \
            report.get('palabra tras la marca, a su fila', 0) + 1


#: **A mark that closes a shorter reading splits the row** (2026-11-24,
#: docs/planes/PLAN-marca-en-lectura.md). Witness `apaṃ …pe…`, base `āpaṃ
#: āpato saññatvā`: the aligner puts `apaṃ` in one row with the three base
#: words, the mark closes the witness's cell, and the abbreviated words came
#: out as part of the reading's lemma (`āpaṃ āpato saññatvā] Eᵉ apaṃ`) or as
#: `om.`. The row is split where the witness's letters fit a *prefix* of the
#: base clearly better than the whole base (else it is a division,
#: `cha vassāni` / `chabbassāni`, and is left whole) and better than any other
#: prefix; ties are not split.
SPLIT_AT_MARK = True
_SPLIT_MIN = 60          # resemblance of the witness to the chosen prefix
_SPLIT_MARGIN = 10       # over the whole base and over every other prefix


def _split_at_mark(rows: list, jb: int, anotadas: list, untouchable: set,
                   report: dict, shift: int = 0, marcas=()) -> None:
    from rapidfuzz import fuzz

    def letters(s):
        return _bare(s).replace(' ', '')

    for e in anotadas:
        t, j, f, q = e
        if f is None or not f[j] or not f[jb] or q != len(f[j].split()) \
                or id(f) in untouchable or f[j] == f[jb]:
            continue
        said, base = f[j].split(), f[jb].split()
        if len(said) >= len(base):
            continue
        if any(o is not e and o[2] is f for o in anotadas):
            continue
        w = letters(f[j])
        whole = fuzz.ratio(w, letters(f[jb]))
        score = [(fuzz.ratio(w, letters(' '.join(base[:k]))), k) for k in range(1, len(base))]
        score.sort(reverse=True)
        best, k = score[0]
        second = score[1][0] if len(score) > 1 else -1
        if best < _SPLIT_MIN or best < whole + _SPLIT_MARGIN:
            continue                                  # a division, or not this
        if best < second + _SPLIT_MARGIN:
            report['marca tras una lectura, sin partir'] = \
                report.get('marca tras una lectura, sin partir', 0) + 1
            continue
        # the other witnesses must be splittable: silent, or reading as the base
        if any(c and q2 not in (j, jb) and c != f[jb] for q2, c in enumerate(f)):
            report['marca tras una lectura, sin partir'] = \
                report.get('marca tras una lectura, sin partir', 0) + 1
            continue
        r = next(i for i, g in enumerate(rows) if g is f)
        if shift + sum(len(g[jb].split()) for g in rows[:r]) + k in (marcas or ()):
            continue                                  # the base abbreviates there too
        ahead = []
        for q2, c in enumerate(f):
            if q2 == j:
                ahead.append(c)
                f[q2] = Text([])
            elif c:
                ahead.append(Text(c.split()[:k]))
                f[q2] = Text(c.split()[k:])
            else:
                ahead.append(Text([]))
        rows.insert(next(i for i, g in enumerate(rows) if g is f), ahead)
        e[2], e[3] = ahead, len(said)
        report['marca tras una lectura, partida'] = \
            report.get('marca tras una lectura, partida', 0) + 1


def _addresses(disagree: dict, sheet_words: dict, report: dict) -> dict:
    """Word address of each reading in `disagree` (phase B of
    PLAN-direccion-por-palabra.md): first and last sheet address among its
    words' origins, and what the sheet carries there —`literal` (the same
    words), `division` (the same letters, divided otherwise), `transformed`
    (other letters: the preparation changed them). A reading none of whose
    words has an origin gets no address and is counted. Silences get none
    (DECIDE 2). The sheet is looked at exactly at the address, never around."""
    out = {}
    for t, v in disagree.items():
        if not v:
            continue
        words = v.split()
        origins = [o for w in words for o in origin_of(w)]
        d = report.setdefault('direcciones', {}).setdefault(t, {})
        if not origins:
            d['sin origen'] = d.get('sin origen', 0) + 1
            continue
        start, end = origins[0], origins[-1]
        there = _sheet_span(sheet_words, start, end)
        if there is None:
            kind = 'transformed'
        else:
            prepared_ = [x for w in there for x in _for_collation(w).split()]
            mine = [str(w) for w in words]
            if [x.lower() for x in prepared_] == [x.lower() for x in mine]:
                kind = 'literal'
            elif ''.join(prepared_).lower() == ''.join(mine).lower():
                kind = 'division'
            else:
                kind = 'transformed'
        d[kind] = d.get(kind, 0) + 1
        out[t] = {'start': start, 'end': end, 'check': kind}
    return out


def in_full_text(partial: bool, words) -> str:
    """What the note says of a passage written out: `in full (1150 words)`, `in full in part (1
    word)`; without the number where it was not counted (docs/PLAN-peyyalas-ce.md, 3b)."""
    text = 'in full in part' if partial else 'in full'
    return text + (f" ({words} word{'' if int(words) == 1 else 's'})" if words else '')


#: **The marked word is a reading of its own, and the passage after it another claim** (Jorge,
#: 2026-12-24; docs/PLAN-peyyalas-ce.md, phase 6). AN 7.49, «patilīyati …pe…»: Eᵉ Sᵉ Kᵉ write
#: «paṭilīyati paṭikuṭati…». Told whole as `in full`, which is never reliable, the variant
#: «paṭilīyati» was not reliable either: 80 readings in 38 units of the XML of that day.
HEAD_WORD_APART = True


def _head_word_apart(vs: list, report: dict) -> list:
    """`vs` with each passage written out after a word that is not the base's in `Variant.unfolded`,
    and that word as the reading (`HEAD_WORD_APART`). Only another spelling of the marked word:
    what answers to it in another way (`_nidana_reading`) stays as it is."""
    out = []
    for v in vs:
        base, apart = v.base.split(), {}
        for t in v.complete or ():
            words = v.readings[t].split()
            head = words[:len(base)]
            if len(words) > len(base) and head != base \
                    and all(a == b or _alike(a, b) for a, b in zip(base, head)):
                apart[t] = {'reading': v.readings[t], 'partial': t in v.partial,
                            'extent': (v.extent or {}).get(t), 'address': (v.address or {}).get(t)}
        if not apart:
            out.append(v)
            continue
        readings, measure, address = dict(v.readings), dict(v.lectura or {}), dict(v.address or {})
        for t, x in apart.items():
            readings[t] = ' '.join(x['reading'].split()[:len(base)])
            measure[t] = _measure(v.base, readings[t])
            if t in address:            # the passage's address begins with the word's
                ref, first = address[t]['start']
                address[t] = {**address[t], 'end': type(address[t]['start'])(
                    (ref, first + len(base) - 1))}
        report['palabra marcada con otra grafía, aparte de su pasaje'] = \
            report.get('palabra marcada con otra grafía, aparte de su pasaje', 0) + len(apart)
        out.append(dataclasses.replace(
            v, readings=readings, lectura=measure, address=address or None, unfolded=apart,
            complete=tuple(t for t in v.complete if t not in apart),
            partial=tuple(t for t in v.partial if t not in apart),
            extent={t: x for t, x in (v.extent or {}).items() if t not in apart} or None))
    return out


def written_out(v) -> dict:
    """siglum → `(reading, partial, extent)` of every passage a note says is written out where the
    base abbreviates, the marked word apart or not (`HEAD_WORD_APART`)."""
    return {**{t: (v.readings[t], t in v.partial, (v.extent or {}).get(t) or {})
               for t in v.complete or ()},
            **{t: (x['reading'], x['partial'], x['extent'] or {})
               for t, x in (v.unfolded or {}).items()}}


def _extent(base: str, reading, marks: int) -> dict:
    """How much of its own a witness writes at the base's mark (`Variant.extent`): `reading` is
    the marked word, as many words as `base`, and the passage."""
    passage = reading.split()[len(base.split()):]
    out = {'words': len(passage)}
    for key, origins in (('from', origin_of(passage[0])[:1]), ('to', origin_of(passage[-1])[-1:])) \
            if passage else ():
        if origins:
            out[key] = origins[0][0]
    if marks:
        out['marks'] = marks
    return out


def _sheet_span(sheet_words, start: tuple, end: tuple):
    """The sheet words from `start` to `end` (1-based ordinals, inclusive),
    across sheets when the reading crosses a page or segment; `None` if
    the span cannot be read (unknown sheet, backwards). `sheet_words` is the
    `{ref: words}` dict or a `words_fast.Sheets` (phase 2), which gives the same."""
    if _words_fast is not None and isinstance(sheet_words, _words_fast.Sheets):
        return sheet_words.span(start, end)
    if not sheet_words or start[0] not in sheet_words or end[0] not in sheet_words:
        return None
    if start[0] == end[0]:
        return sheet_words[start[0]][start[1] - 1:end[1]] if start[1] <= end[1] else None
    refs = list(sheet_words)
    a, b = refs.index(start[0]), refs.index(end[0])
    if a > b:
        return None
    out = list(sheet_words[start[0]][start[1] - 1:])
    for r in refs[a + 1:b]:
        out.extend(sheet_words[r])
    out.extend(sheet_words[end[0]][:end[1]])
    return out


#: **A silence goes to the witness's own mark** (Jorge, 2026-12-26). Where a passage comes several
#: times almost in the same words, CollateX pairs the witness with whichever copy gives it more
#: equal words, without regard to where the witness puts its «…pe…»: several copies tie, and the
#: text lands on the wrong one, with false readings there and false silences further on. Vin VI.89,
#: where Cᵉ joins sections 2 and 3 of six and writes them once. Where `OWN_MARK_SILENCE` words or
#: more are left alone with no mark beside them, the two texts are paired again: a word weighs less
#: the more often its three words come in the base, and one in another spelling counts too
#: (`_alike`). The table is then cut only at a silence of the base that falls on a mark of the
#: witness —and, with one of those, at words of the witness that fall on a mark of the base—, with
#: `OWN_MARK_ANCHOR` equal words on either side, and each piece is aligned as always. Kept only if
#: the words left alone fall by half. Cuts at a mark of the base alone are not taken: they told
#: false silences in MN 115 (Cᵉ) and Vin I.34 (Sᵉ, Kᵉ). `False`: as before.
SILENCE_AT_OWN_MARK = True
OWN_MARK_SILENCE = 20       # words left alone, for the table to be looked at; and of each cut
OWN_MARK_ANCHOR = 10        # equal words between a cut and the next one, or the edge
OWN_MARK_CELLS = 3_000_000  # base words by witness words, at most
OWN_MARK_ALIKE = 0.7        # what a word in another spelling counts, against 1 for the same
OWN_MARK_FLOOR = 0.05       # the weight of a word, over one divided by the times its three come


def _alike_codes(base: list, witness: list) -> tuple:
    """`_alike_codes_py`, in arrays (`ints_fast.Ints`), for the kernels of `rows_fast`."""
    return _rows_fast.alike_codes(base, witness, (canonical_sandhi, _spelling), _alike, ALIKE)


def _alike_codes_py(base: list, witness: list) -> tuple:
    """The two texts in codes, one per different word, and the pairs of codes of the different words
    that are alike (`_alike`). Every pair is asked only where its letters allow it."""
    code = {w: k for k, w in enumerate(dict.fromkeys(base + witness))}
    of_b, of_w = list(dict.fromkeys(base)), list(dict.fromkeys(witness))
    alike = set()
    for form in (canonical_sandhi, _spelling):
        same = {}
        for w in of_w:
            same.setdefault(form(w), []).append(w)
        alike |= {(code[b], code[w]) for b in of_b for w in same.get(form(b), ()) if b != w}
    near = ((b, w) for b in of_b for w in of_w)
    alike |= {(code[b], code[w]) for b, w in near
              if b != w and (code[b], code[w]) not in alike and _alike(b, w)}
    return [code[w] for w in base], [code[w] for w in witness], alike


def _weighted_pairs(base: list, witness: list, weights: list) -> list:
    """Pairs (base word, witness word) of the alignment in order of most weight, where each run of
    words alone costs 1, whatever its length."""
    in_c = ROWS_IN_C and _rows_fast is not None
    of_b, of_w, alike = (_alike_codes if in_c else _alike_codes_py)([str(w) for w in base], [str(w) for w in witness])
    return (_rows_fast.weighted_pairs if in_c else _weighted_pairs_py)(of_b, of_w, alike, weights, OWN_MARK_ALIKE, 1.0)


def _weighted_pairs_py(base: list, witness: list, alike: set, weights: list, less: float,
                       opening: float) -> list:
    """`_weighted_pairs` over the words' codes: `alike` counts `less`, the same code 1."""
    low, n, m = -1e18, len(base), len(witness)
    if not n or not m:
        return []
    #: a pair, base word alone, witness word alone: the best up to here, by row of the base
    P, X, Y = [0.0] + [low] * m, [low] * (m + 1), [low] + [-opening] * m
    came = [[(0, 0, 2)] * (m + 1)]
    for i in range(1, n + 1):
        nP, nX, nY, row = [low] * (m + 1), [low] * (m + 1), [low] * (m + 1), []
        for k in range(m + 1):
            q = r = 0
            if k:
                b, w = base[i - 1], witness[k - 1]
                v = 1.0 if b == w else less if (b, w) in alike else None
                x, y, z = P[k - 1], X[k - 1], Y[k - 1]
                q = 0 if x >= y and x >= z else 1 if y >= z else 2
                nP[k] = (x, y, z)[q] + (low if v is None else v * weights[i - 1])
                x, y, z = nP[k - 1] - opening, nX[k - 1] - opening, nY[k - 1]
                r = 2 if z >= x and z >= y else 0 if x >= y else 1
                nY[k] = (x, y, z)[r]
            x, y, z = P[k] - opening, X[k], Y[k] - opening
            u = 1 if y >= x and y >= z else 0 if x >= z else 2
            nX[k] = (x, y, z)[u]
            row.append((q, u, r))
        P, X, Y = nP, nX, nY
        came.append(row)
    s = 0 if P[m] >= X[m] and P[m] >= Y[m] else 1 if X[m] >= Y[m] else 2
    pairs, i, k = [], n, m
    while i and k:
        t = came[i][k][s]
        if s == 0:
            pairs.append((i - 1, k - 1))
        i, k, s = i - (s != 2), k - (s != 1), t
    return pairs[::-1]


def _alone_in_rows(rows: list, jb: int) -> list:
    """`[base word, how many, witness word, how many]` of each run where one side has more words."""
    out, b, w = [], 0, 0
    for r in rows:
        n, m = len(r[jb].split()), len(r[1 - jb].split())
        if n != m:
            z = out[-1] if out else None
            if z and not (n and m) and (z[0] + z[1], z[2] + z[3]) == (b, w) and \
                    (z[1] == 0) == (n == 0):
                z[1] += n
                z[3] += m
            else:
                out.append([b, n, w, m])
        b, w = b + n, w + m
    return out


def _unexplained(alone: list, own: set, marks: set, end: int) -> int:
    """Words alone with no mark beside them; the base's before the witness begins or after it ends
    are not of its text and do not count."""
    total = 0
    for b, n, w, m in alone:
        if n > m and not (w in own or w + m in own) and not (m == 0 and w in (0, end)):
            total += n - m
        elif m > n and not (b in marks or b + n in marks):
            total += m - n
    return total


def _silence_at_own_mark(rows: list, jb: int, witnesses: list, shift: int, marks: set, own: set,
                         report: dict) -> None:
    """Aligns the table again by pieces cut at the witness's own marks (`SILENCE_AT_OWN_MARK`)."""
    if len(witnesses) != 2 or not own:
        return
    base = [w for r in rows for w in r[jb].split()]
    witness = [w for r in rows for w in r[1 - jb].split()]
    n, m = len(base), len(witness)
    here = {x - shift for x in marks if 0 <= x - shift <= n}
    alone = _alone_in_rows(rows, jb)
    had = _unexplained(alone, own, here, m)
    if had < OWN_MARK_SILENCE or not n or not m:
        return
    if n * m > OWN_MARK_CELLS:
        report['texto demasiado largo para llevar el silencio a la marca'] = \
            report.get('texto demasiado largo para llevar el silencio a la marca', 0) + 1
        return
    if ROWS_IN_C and _marked_fast is not None:
        weights = _marked_fast.by_threes(base, OWN_MARK_FLOOR)
    else:
        threes = [tuple(base[max(0, i - 1):i + 2]) for i in range(n)]
        times = collections.Counter(threes)
        weights = [OWN_MARK_FLOOR + 1.0 / times[x] for x in threes]
    pairs = _weighted_pairs(base, witness, weights)
    cuts, b, w = [], 0, 0
    for i, k in pairs + [(n, m)]:
        if (w == k and i - b >= OWN_MARK_SILENCE and k in own) or \
                (b == i and k - w >= OWN_MARK_SILENCE and i in here):
            cuts.append((b, i, w, k))
        b, w = i + 1, k + 1
    ends = [0] + [c[1] for c in cuts]
    starts = [c[0] for c in cuts] + [n]
    equal = [sum(a <= i < z and base[i] == witness[k] for i, k in pairs)
             for a, z in zip(ends, starts)]
    cuts = [c for x, c in enumerate(cuts) if min(equal[x], equal[x + 1]) >= OWN_MARK_ANCHOR]
    if not any(c[1] > c[0] for c in cuts):
        return
    new, b, w = [], 0, 0
    for b1, b2, w1, w2 in cuts + [(n, n, m, m)]:
        for side_b, side_w in ((base[b:b1], witness[w:w1]), (base[b1:b2], witness[w1:w2])):
            if side_b and side_w:
                new += _aligned(' '.join(side_b), {witnesses[1 - jb]: Text(side_w)})[1]
            elif side_b or side_w:
                row = ['', '']
                row[jb], row[1 - jb] = Text(side_b) if side_b else '', Text(side_w) if side_w else ''
                new.append(row)
        b, w = b2, w2
    after = _alone_in_rows(new, jb)

    def edges(runs):
        return sum(r[1] for r in runs if r[3] == 0 and r[2] in (0, m))
    left = _unexplained(after, own, here, m) + max(0, edges(after) - edges(alone))
    if left <= had - OWN_MARK_SILENCE and 2 * left <= had:
        rows[:] = new
        report['silencio llevado a la marca del testigo'] = \
            report.get('silencio llevado a la marca del testigo', 0) + 1


#: **A stretch that slipped to another repetition is paired again** (2026-12-27). CollateX does not
#: look for the best pairing of the whole: one word equal by chance —the only «paṭikūlasaññī» of
#: Cᵉ, which writes «paṭikkūla», in SN 46.54— ties a clause to the next one, and all that follows
#: slips by a clause: SN 12.66 told «passanti → dakkhinti», DN 34 «bahukārā → uppādetabbā». In a
#: table of the base and one witness, the two are paired in order again (`rows_fast.weighted_pairs`,
#: by `_spelling`: an equal word 1, an alike one `PAIRED_ALIKE`, each run of words alone
#: `-PAIRED_OPENING`). Between two pairs both arrangements share, the new one is taken only if it
#: wins `PAIRED_GAIN` and sets at least `PAIRED_FACED` words fewer against words that are not
#: theirs: a silence that only moves among equal passages stays. `False`: as before.
PAIRED_AGAIN = True
#: Where the witness tells each term with the PTS's «k. h.», `TERMS_TOLD` times or more, the new pairs
#: must keep this share of the equal words: in Vin VI.3 one long silence cost less than the forty short
#: ones, which were right. Not asked elsewhere: of 260 units drawn it changed six, and in AN 2.230-279
#: and Tha-ap 503 it kept equal words of other sentences (2026-12-27).
PAIRED_KEPT = 0.8
TERMS_TOLD = 3
PAIRED_ALIKE = 0.4
PAIRED_OPENING = 1.5
PAIRED_GAIN = 3.0
PAIRED_FACED = 2
PAIRED_CELLS = 60_000_000   # base words by witness words, at most


def _spelled_paired(base: list, witness: list) -> list:
    """The pairs `(base word, witness word)` of the best pairing in order, of words by `_spelling`."""
    in_c = ROWS_IN_C and _rows_fast is not None
    of_b, of_w, alike = (_alike_codes if in_c else _alike_codes_py)(base, witness)
    return (_rows_fast.weighted_pairs if in_c else _weighted_pairs_py)(
        of_b, of_w, alike, [1.0] * len(base), PAIRED_ALIKE, PAIRED_OPENING)


def _pairs_worth(pairs: list, base: list, witness: list, start: tuple, end: tuple) -> float:
    """What those pairs win from `start` to `end`, less what each run of words alone costs."""
    worth, (b, w) = 0.0, start
    for i, k in [*pairs, end]:
        worth -= PAIRED_OPENING * ((i > b) + (k > w))
        if (i, k) != end:
            worth += 1.0 if base[i] == witness[k] else PAIRED_ALIKE if _alike(base[i], witness[k]) else 0.0
        b, w = i + 1, k + 1
    return worth


def _words_faced(pairs: list, base: list, witness: list, start: tuple, end: tuple) -> int:
    """How many words those pairs set against others: alike ones, and in each gap the fewer."""
    faced, (b, w) = 0, start
    for i, k in [*pairs, end]:
        faced += min(i - b, k - w) + ((i, k) != end and base[i] != witness[k])
        b, w = i + 1, k + 1
    return faced


def _pairs_of_rows(rows: list, jb: int, base: list, witness: list) -> tuple:
    """`(pairs, equal ones, words alone of the base, of the witness)` of the table as it is."""
    pairs, equal, b, w, alone_b, alone_w = [], set(), 0, 0, 0, 0
    for r in rows:
        n, m = len(r[jb].split()), len(r[1 - jb].split())
        if n == m and r[jb] == r[1 - jb]:
            here = [(b + x, w + x) for x in range(n)]
            equal.update(here)
        elif n == m == 1:
            here = [(b, w)] if base[b] == witness[w] or _alike(base[b], witness[w]) else []
        else:
            here = [(b + i, w + k) for i, k in
                    _spelled_paired(base[b:b + n], witness[w:w + m])] if n and m else []
        pairs += here
        alone_b, alone_w = alone_b + n - len(here), alone_w + m - len(here)
        b, w = b + n, w + m
    return pairs, equal, alone_b, alone_w


def _near(a: str, b: str) -> bool:
    """Two forms of one word that `_alike` does not join."""
    a, b = _spelling(str(a)), _spelling(str(b))
    return a[:2] == b[:2] and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.6


def _stretch_rows(pairs: list, jb: int, base: list, witness: list, start: tuple, end: tuple) -> list:
    """The rows of those pairs: equal runs in one row, the rest between them in another, whose last
    words have a row of their own if they are near: «upapajja → uppajje», AN 3.34, Eᵉ."""
    rows, (b, w), run = [], start, None

    for i, k in [*pairs, end]:
        if run and (i > b or k > w or (i, k) == end or (base[i] == witness[k]) != run[4]):
            rows.append(_row_of(jb, base[run[0]:run[1]], witness[run[2]:run[3]]))
            run = None
        if i > b or k > w:
            last = i > b and k > w and (i - b > 1 or k - w > 1) and _near(base[i - 1], witness[k - 1])
            rows.append(_row_of(jb, base[b:i - last], witness[w:k - last]))
            if last:
                rows.append(_row_of(jb, base[i - 1:i], witness[k - 1:k]))
        if (i, k) != end:
            run = [run[0], i + 1, run[2], k + 1, run[4]] if run else \
                [i, i + 1, k, k + 1, base[i] == witness[k]]
        b, w = i + 1, k + 1
    return rows


#: **An omission the witness's own text disproves** (Jorge, 2026-12-27: «las lecturas falsas de
#: ausencia se pueden descartar usando comparación simple con la referencia»). Counted, not looked
#: for once: where every word of a run told as omitted stands in the witness between the same
#: `PRINTED_BESIDE` words before and after, as many times as in the base, the witness prints it, and
#: the stretch is paired again however little it wins (MN 148, Sᵉ: «etaṃ mama»). A formula the base
#: has three times and the witness two is still an omission (AN 2.33-42, Cᵉ: «namo tassa…»).
#: `False`: only what wins `PAIRED_GAIN`.
DISPROVED_BY_COUNT = True
PRINTED_BESIDE = 2


def _disproved(pairs: list, base: list, witness: list) -> list:
    """The runs `(first, after the last)` of base words with no pair that the witness prints."""
    k = PRINTED_BESIDE
    runs, b = [], 0
    for i in [i for i, _ in pairs] + [len(base)]:
        if i > b:
            runs.append((b, i))
        b = i + 1
    if not runs:
        return []

    def around(words):
        edged = [''] * k + words + [''] * k
        return [tuple(edged[i:i + 2 * k + 1]) for i in range(len(words))]
    of_b = around(base)
    asked = {of_b[i] for a, z in runs for i in range(a, z)}
    n_b = collections.Counter(g for g in of_b if g in asked)
    n_w = collections.Counter(g for g in around(witness) if g in asked)
    return [(a, z) for a, z in runs if all(n_w[g] >= n_b[g] for g in of_b[a:z])]


def _paired_again(rows: list, jb: int) -> list:
    """`rows`, of the base and one witness, with the stretches that slipped paired again
    (`PAIRED_AGAIN`)."""
    base = [w for r in rows for w in r[jb].split()]
    witness = [w for r in rows for w in r[1 - jb].split()]
    n, m = len(base), len(witness)
    if not n or not m or n * m > PAIRED_CELLS:
        return rows
    b_form, w_form = [_spelling(str(w)) for w in base], [_spelling(str(w)) for w in witness]
    now, equal, alone_b, alone_w = _pairs_of_rows(rows, jb, b_form, w_form)
    printed = _disproved(now, b_form, w_form) if DISPROVED_BY_COUNT and alone_b else []
    if not printed and min(alone_b, alone_w) < 2 and max(alone_b, alone_w) < 8:
        return rows
    best = _spelled_paired(b_form, w_form)
    zones, start = [], (0, 0)
    for end in sorted(equal.intersection(best)) + [(n, m)]:
        if end != start:
            a = now[bisect.bisect_left(now, start):bisect.bisect_left(now, end)]
            z = best[bisect.bisect_left(best, start):bisect.bisect_left(best, end)]
            if a != z:
                won = _pairs_worth(z, b_form, w_form, start, end) \
                    - _pairs_worth(a, b_form, w_form, start, end)
                same = {i for i, k in z if b_form[i] == w_form[k]}
                told = sum(w_form[k:k + 2] == ['k', 'h'] for k in range(start[1], end[1]))
                if told >= TERMS_TOLD \
                        and len(same) < PAIRED_KEPT * sum(b_form[i] == w_form[k] for i, k in a):
                    pass
                elif won >= PAIRED_GAIN and _words_faced(a, b_form, w_form, start, end) \
                        - _words_faced(z, b_form, w_form, start, end) >= PAIRED_FACED \
                        or won > 0 and any(start[0] <= x and y <= end[0] and same.issuperset(range(x, y))
                                           for x, y in printed):
                    zones.append((start, end, z))
        start = (end[0] + 1, end[1] + 1)
    if not zones:
        return rows
    placed, b, w = [], 0, 0             # (base word, witness word, row)
    for r in rows:
        b1, w1 = b + len(r[jb].split()), w + len(r[1 - jb].split())
        left = [(b, b1, w, w1)]         # the row, or what of an equal one stays outside
        for (zb, zw), (yb, yw), _ in zones:
            outside = []
            for b2, b3, w2, w3 in left:
                if (b3 <= zb and w3 <= zw) or (b2 >= yb and w2 >= yw):
                    outside.append((b2, b3, w2, w3))
                    continue
                if b2 < zb:
                    outside.append((b2, zb, w2, zw))
                if b3 > yb:
                    outside.append((yb, b3, yw, w3))
            left = outside
        for b2, b3, w2, w3 in left:
            if (b2, b3, w2, w3) == (b, b1, w, w1):
                placed.append((b2, w2, r))
            else:
                placed.append((b2, w2, _row_of(jb, base[b2:b3], witness[w2:w3])))
        b, w = b1, w1
    for start, end, pairs in zones:
        b, w = start
        for r in _stretch_rows(pairs, jb, base, witness, start, end):
            placed.append((b, w, r))
            b, w = b + len(r[jb].split()), w + len(r[1 - jb].split())
    placed.sort(key=lambda x: (x[0] + x[1], x[0]))
    return [r for _, _, r in placed if r[0] or r[1]]


def _aligned(base_txt: str, prepared: dict) -> tuple:
    """(witnesses, rows) of the table of the base and those texts."""
    witnesses, rows = _table_of(base_txt, prepared)
    if PAIRED_AGAIN and len(witnesses) == 2:
        rows = _paired_again(rows, witnesses.index(SIGLUM[BASE]))
    return witnesses, rows


def _table_of(base_txt: str, prepared: dict) -> tuple:
    """(witnesses, rows) of the CollateX table of the base and those texts."""
    if ALIGN_IN_C and ROWS_IN_C and _text_fast is not None:
        # from the texts to the rows in C, without a `dict` per word
        rows = _text_fast.table_rows(str(base_txt), list(prepared.values()))
        if rows is not None:
            return [SIGLUM[BASE], *prepared], rows
    from collatex import Collation, collate
    # C aligner, when compiled, unless `FOUREDITIONS_ALINEADOR=python`
    cython_aligner.enable_if_applicable()
    table = None
    if ALIGN_IN_C:
        # PLAN-cython-colacion.md, phase 5: the whole `collate(col, output='json')` in C
        try:
            table = cython_aligner.table(
                [(SIGLUM[BASE], base_txt)] + [(s, _tokens(t)) for s, t in prepared.items()])
        except LookupError:
            table = None
    if table is None:
        col = Collation()
        col.add_plain_witness(SIGLUM[BASE], base_txt)
        for s, t in prepared.items():
            col.add_witness({'id': s, 'tokens': _tokens(t)})
        table = collate(col, output='json')
    if isinstance(table, str):          # CollateX returns a JSON string
        table = json.loads(table)
    witnesses = table['witnesses']
    # `table` contains ROWS, one per witness; read collation by columns.
    columns = list(zip(*table['table']))

    words_of = {s: t.split() for s, t in prepared.items()}
    rows = [[_cell(c, words_of.get(w)) for c, w in zip(col, witnesses)]
            for col in columns]
    return witnesses, rows


def _collate(base_txt: str, prepared: dict, report: dict, tras: dict,
            last: dict, shift: int,
            primero: bool = True, postrero: bool = True,
            tramos: dict = None, topes: dict = None,
            paradas: dict = None, marcas: set = None,
            con_marcas=None, marcas_t: dict = None,
            paginas: dict = None, llaves: dict = None,
            sheet_words: dict = None, agree: dict = None, quiet: dict = None,
            free: bool = False) -> tuple:
    """Collate ONE block, returning (variants, each witness's last read word).

    `free`: set free the omissions shut inside substitutions (`FREE_OMISSIONS`).
    `agree` receives, per base word, the witnesses that read the base by Jorge's list
    there; `quiet`, those that do not and what they have (`_hush`).

    Carry `ultimo` across blocks: identifying abbreviation requires the
    immediately preceding witness word, possibly in the previous block.

    `primero`/`postrero` identify unit boundaries, needed because an unreached
    witness does not omit. The rule concerns ITS window boundaries, not
    arbitrary block cuts: internal blocks have witness coverage on both
    sides, since anchors are shared by all. Applying boundary logic there
    suppresses real omissions: one of DN 22's 465, a 26-word Sᵉ/Eᵉ silence,
    coincided with a cut.
    """
    witnesses, rows = _aligned(base_txt, prepared)
    # PLAN-divisiones.md, phase 3: first merge CollateX orphans into their
    # own neighbors. This precedes `coverage`, derived from rows each
    # witness "sees": fusion changes that coverage, removing the orphan
    # and making the neighbor contain
    # the complete reading.
    jb = witnesses.index(SIGLUM[BASE])
    before = {t: [w for f in rows for w in f[j].split()] for j, t in enumerate(witnesses)
              if (marcas_t or {}).get(t)}
    if free and SILENCE_AT_OWN_MARK and len(witnesses) == 2:
        _silence_at_own_mark(rows, jb, witnesses, shift, marcas or set(),
                             set((marcas_t or {}).get(witnesses[1 - jb]) or ()), report)
    _merge_orphans(rows, jb, witnesses)
    if UNCROSS_AT_EDGES:
        _uncross_at_edges(rows, jb, witnesses, report)
    _a_correspondences(rows, jb, witnesses, marcas, marcas_t, report)
    # PLAN-collate-norma.md, phase 3: after fusion —division is not addition—
    # and before `coverage`, for the same reason as fusion.
    # Before `_additions`, on the measured post-fusion table. Identify rows
    # by object; later splitting at a mark loses their identity,
    # restoring previous silence behavior.
    if free and SAME_AT_EDGES:
        _free_same_edges(rows, jb, witnesses, report)
    if free and FREE_OMISSIONS:
        _free_omissions(rows, jb, witnesses, report)
        _free_moved_words(rows, jb, witnesses, report)
        if postrero:
            _free_edge(rows, jb, witnesses)
    opened, closed = [], set()
    if free and REPEATED_AFTER_MARK:
        _repeated_after_mark(rows, jb, witnesses, shift, marcas or set(), report)
    if free and MOVED_TO_MARK:
        _moved_to_mark(rows, jb, witnesses, shift, primero, postrero, marcas or set(), report)
    if free and REPEATED_AFTER_MARK:
        opened = _open_at_mark(rows, jb, witnesses, shift, marcas or set())
    split_order = _split_order(rows, jb, witnesses) if SPLIT_ORDER else {}
    class_b = _class_b(rows, jb, witnesses, split_order, primero, postrero, report)
    añadidas, completas, partial = _additions(rows, jb, witnesses, shift,
                                              primero, postrero, marcas or set(), report,
                                              con_marcas, apart=free)
    if opened:
        closed = _close_at_mark(rows, jb, opened, report)

    # **Row after which each witness places its mark** (2026-10-10). Word `m-1`
    # immediately precedes it; that word's row locates the mark in base text.
    # Before `coverage`, because `_pull` moves cells. If fusion/additions
    # removed words, original counts remain valid:
    # row objects are unchanged.
    after_mark = {}
    # mark: [siglum, column, row, preceding words in its cell]
    anotadas = []
    for j, t in enumerate(witnesses):
        ms = (marcas_t or {}).get(t)
        if not ms:
            continue
        where = _rows_of(rows, j)
        # **Fusion and additions may have moved or removed words** (2026-11-13,
        # PLAN-defectos-fase4.md phase 3a): the row numbers taken before them
        # no longer name the same rows, and the mark landed on another row
        # (Vin I.33: 31 of 44 PTS marks of one block, on rows where the
        # witness is silent; the silence at the mark printed `omits`). The
        # word before the mark is followed by content into the rows as they
        # are now; a mark whose word is no longer there is counted.
        now = [w for f in rows for w in f[j].split()]
        if now == before[t]:
            new_of = None
        else:
            new_of = {}
            for a, b, n in sequences.blocks(before[t], now):
                for k in range(n):
                    new_of[a + k] = b + k
        for m in ms:
            if not 0 < m <= len(before[t]):
                continue
            k = m - 1 if new_of is None else new_of.get(m - 1)
            if k is None:
                d = report.setdefault('marcas sin su palabra tras la fusión', {})
                d[t] = d.get(t, 0) + 1
                continue
            r = where[k]
            anotadas.append([t, j, rows[r], k + 1 - where.index(r)])
    # addition or `in full` rows cannot be split: identified by `id`
    untouchable = {f for f, _ in añadidas | completas}
    for e in anotadas:
        t, j, f, q = e
        if q < len(f[j].split()):
            # Mark within a cell: the aligner attached its preceding word to
            # following text (`cakkhuṃ udapādi …pe… āloko udapādi`, SN 56.11).
            # If the base cell has its own mark at the same point, both
            # abbreviate alike and no claim is needed. Otherwise split at
            # the mark; unsplittable rows remain
            # unlocated and counted.
            r = next(i for i, g in enumerate(rows) if g is f)
            antes_de = sum(len(g[jb].split()) for g in rows[:r])
            if f[j] == f[jb] and \
                    (shift + antes_de + q) in (marcas or ()):
                d = report.setdefault('marcas donde la base abrevia igual', {})
                d[t] = d.get(t, 0) + 1
                e[2] = None
                continue
            if _part(rows, jb, f, q, untouchable, anotadas) is None:
                d = report.setdefault('marcas dentro de una lectura', {})
                d[t] = d.get(t, 0) + 1
                e[2] = None
                continue
        _pull(rows, jb, e, untouchable, anotadas)
    if SPLIT_AT_MARK:
        _split_at_mark(rows, jb, anotadas, untouchable, report, shift, marcas)
    if UNCROSS_AT_MARK:
        _uncross_at_mark(rows, jb, anotadas, untouchable, report)
    if RESUME_AFTER_MARK:
        _resume_after_mark(rows, jb, anotadas, añadidas | completas, report)
    number = {id(f): i for i, f in enumerate(rows)}
    for t, j, f, q in anotadas:
        if f is not None and q == len(f[j].split()):
            after_mark.setdefault(t, set()).add(number[id(f)])

    # each witness's coverage: first to last reading
    coverage = {}
    for j, t in enumerate(witnesses):
        seen = [i for i, f in enumerate(rows) if f[j]]
        if not seen:
            coverage[t] = (0, -1)                  # read nothing in this block
        else:
            coverage[t] = (min(seen) if primero else 0,
                            max(seen) if postrero else len(rows) - 1)

    # First and last rows SHARED by base and each witness: boundaries
    # used by `_window_surplus`; neither edition's individual boundaries
    # suffice — see its docstring.
    together = {}
    for j, t in enumerate(witnesses):
        if t == SIGLUM[BASE]:
            continue
        k = [n for n, f in enumerate(rows) if f[jb] and f[j]]
        together[t] = (k[0], k[-1]) if k else (-1, -1)

    out, position = [], shift
    if topes is None:                   # isolated call: trimming does not persist
        topes = {}
    buenos = {}                         # spans passing inspection, by witness
    # `viva[t]`: witness just placed a mark without resuming text.
    # State 1 until first silence against a base word —the `inserts …pe…`
    # location—, then 2 throughout continuing silence.
    viva = {}
    # words read by each witness in this block, locating each row in ITS
    # text and thereby on its page
    vistas = {t: 0 for t in (paginas or {})}
    ll_seen = {t: 0 for t in (llaves or {})}
    for i, row in enumerate(rows):
        cells = dict(zip(witnesses, row))
        # witnesses reading a database-braced PTS word in this row:
        # make no claim about them here
        en_llave = set()
        for t in ll_seen:
            n = len(cells.get(t, '').split())
            lista, desde = llaves[t]
            if any(lista[desde + ll_seen[t]:desde + ll_seen[t] + n]):
                en_llave.add(t)
            ll_seen[t] += n
        aqui = {}
        row_pages = {}                  # witness → (its page list, index of the row's first word, words)
        for t in vistas:
            n = len(cells.get(t, '').split())
            lista, desde = paginas[t]
            row_pages[t] = (lista, desde + vistas[t], n)
            # current word, or last read word if silent
            k = desde + vistas[t] - (0 if n else 1)
            if lista and 0 <= k < len(lista) and lista[k]:
                aqui[t] = lista[k]
            vistas[t] += n
        # update EVERY row, including base-silent rows: retain the word read
        # immediately before witness silence.
        for t, v in cells.items():
            if v:
                last[t] = v.split()[-1]
        if ROW_TAP is not None:              # diagnosis only: the rows as the loop sees them
            ROW_TAP.append((position, cells, {t for t, s in after_mark.items() if i in s}))
        base = cells.get(SIGLUM[BASE], '')
        if not base:
            for t, v in cells.items():
                if v and viva.get(t):
                    if viva[t] == 1:
                        # after its mark, prints text absent from the base here
                        d = report.setdefault(
                            'marcas seguidas de texto que la base no trae', {})
                        d[t] = d.get(t, 0) + 1
                    viva.pop(t)
            for t, sites in after_mark.items():
                if i in sites:
                    viva[t] = 1
            continue                                  # outside the base span
        position += len(base.split())
        if agree is not None:
            same = [t for t, v in cells.items()
                    if t != SIGLUM[BASE] and v and t not in en_llave
                    and same_reading(str(v), str(base), t)]
            if same:
                # witness → the page of ITS word at each base word, for the verification
                # of `concord`: an identical run is one row of up to hundreds of words
                # (SN 22.38: the Ms's whole unit), so the row's first page is not enough
                # (own names: `i`, `n` and `p` belong to the row loop and are read below)
                nb_ = len(base.split())
                if hasattr(agree, 'row_of'):
                    agree.row_of(position - nb_ + 1, nb_, same, row_pages, aqui)
                    nb_ = 0                  # done
                for i_, p_ in enumerate(range(position - nb_ + 1, position + 1) if nb_ else ()):
                    here_ = {}
                    for t_ in same:
                        l_, a_, n_ = row_pages.get(t_, (None, 0, 0))
                        j_ = a_ + (i_ * n_) // nb_ if n_ else a_ - 1
                        here_[t_] = l_[j_] if l_ and 0 <= j_ < len(l_) and l_[j_] \
                            else aqui.get(t_)
                    agree.setdefault(p_, {}).update(here_)
        disagree, abbreviate, leen = {}, [], []
        sin_inspeccion, con_marca = [], []
        for t, v in cells.items():
            if t != SIGLUM[BASE] and v and viva.get(t):
                if viva[t] == 1:
                    # prints the next word after its mark: no silence to record.
                    # Either the base abbreviates there too —no claim needed—
                    # or the aligner left the gap elsewhere.
                    # Count separately.
                    equal = (position - len(base.split())) in (marcas or ())
                    d = report.setdefault(
                        'marcas donde la base abrevia igual' if equal
                        else 'marcas sin silencio detrás', {})
                    d[t] = d.get(t, 0) + 1
                viva.pop(t)
            if t == SIGLUM[BASE] or v == base:
                continue
            lo, hi = coverage[t]
            if not (lo <= i <= hi):                   # outside its window
                continue
            if _window_surplus(base, v, i, *together[t], primero, postrero):
                kept = _surplus_reading(base, v, i == together[t][1] and postrero)
                report['palabras de sobra en el borde'] = \
                    report.get('palabras de sobra en el borde', 0) + len(v.split()) - \
                    (len(kept.split()) if kept else 0)
                if kept is None:
                    continue
                v = kept
                report['lectura conservada ante la sobra del borde'] = \
                    report.get('lectura conservada ante la sobra del borde', 0) + 1
            if sandhi_only(base, v):
                report['sandhi externo'] = report.get('sandhi externo', 0) + 1
                continue                      # same sequence, different junction
            if only_abbreviation(base, v) or is_abbreviation(v):
                report['abreviatura'] = report.get('abreviatura', 0) + 1
                continue                      # formula abbreviated by initials
            if _UNIT_NASAL_CUT and t == SIGLUM['pts'] and cut_at_a_nasal(base, v, _UNIT_NASAL_CUT):
                report['abreviatura por truncamiento'] = report.get('abreviatura por truncamiento', 0) + 1
                leen.append(t)
                continue                      # cut short at a nasal, with its point
            if _UNIT_CUT and t == SIGLUM['pts'] and (tr := truncated(base, v, _UNIT_CUT)) is not None:
                k_ = 'abreviatura por truncamiento' if tr \
                    else 'truncamiento que no abrevia la base'
                report[k_] = report.get(k_, 0) + 1
                leen.append(t)                # it prints here: its span is bounded as before
                continue                      # word cut short with its point
            if v and t in en_llave:
                # Reading contains a database-braced PTS word: corrected form,
                # not printed form, unverifiable against the scan.
                # Make no claim about this witness here;
                # count the exclusion.
                report[BETWEEN_BRACES] = report.get(BETWEEN_BRACES, 0) + 1
                continue
            disagree[t] = v
            if v:
                leen.append(t)          # prints text here: bound its span
            # **Witness's own mark immediately before** (2026-10-10): direct
            # evidence requiring no span or inspection. First subsequent silence
            # receives `inserts …pe…`; continuing silences belong
            # to the same abbreviation.
            if not v and viva.get(t):
                abbreviate.append(t)
                if viva[t] == 1 and (position - len(base.split())) in (marcas or ()):
                    # **Base abbreviates at the same point** (Jorge, 2026-10-15: "you are
                    # not detecting …pe… as peyyāla"): MN 9 VRI
                    # `pahāya…pe… dukkhassantakaro hoti`, Sᵉ/Cᵉ `pahāya …pe…
                    # ettāvatāpi`. Both abbreviate; skipping VRI's post-mark
                    # ending does not make the witness mark an `inserts …pe…`.
                    # Count with the preceding category.
                    viva[t] = 2
                    d = report.setdefault('marcas donde la base abrevia igual', {})
                    d[t] = d.get(t, 0) + 1
                elif viva[t] == 1:
                    con_marca.append(t)
                    viva[t] = 2
                    d = report.setdefault('marcas con inserts …pe…', {})
                    d[t] = d.get(t, 0) + 1
                continue
            # Half a reordering is not omission: witness has identical letters
            # one or two rows away (`_split_order`).
            # Count without printing, like its other half.
            if not v and t in split_order.get(id(row), ()):
                del disagree[t]
                report['cambios de orden partidos'] = \
                    report.get('cambios de orden partidos', 0) + 1
                continue
            # Silence beside text the witness prints there, not like the base words
            # (`_class_b`): not printed, no reading invented either.
            if not v and t in class_b.get(id(row), ()):
                del disagree[t]
                report['silencio junto a texto del testigo, sin imprimir'] = \
                    report.get('silencio junto a texto del testigo, sin imprimir', 0) + 1
                continue
            # Silence immediately after the witness's own marked word
            # indicates abbreviation, not omission.
            if not v and (last.get(t) in tras.get(t, ())
                          or _inside(tramos, topes, t,
                                     position - len(base.split()), position - 1)):
                # **Inspect labels before emitting them** (Jorge, 2026-08-16:
                # "is there no mandatory label inspection in the flow?" Previously none).
                # Each preceding signal alone is weak: `abbreviate_after` supplies WORDS,
                # accepting any occurrence of a word marked elsewhere
                # —671 occurrences versus 144 actual marks—;
                # spans also overreach
                # even after `_bound`.
                # Inspection adds the missing requirement: **mark at the START
                # of silence**, in base-word coordinates
                # already recorded by the ant.
                #
                # Failed inspection neither loses evidence nor makes a claim: count,
                # declare in headnote, print silence as `om.` —as `corrupcion`
                # reports without deciding.
                # **Evidence unit is the SPAN, not each fragment.** Requiring a mark
                # at every fragment start broke MN 14: CollateX split one abbreviation
                # into about thirty fragments,
                # only the first starting at the stop. Inspect the span once:
                # does it start at the ant's mark?
                # All fragments inherit the result. Swarm spans satisfy this
                # by construction; content-located
                # expansion spans may not.
                if (position - len(base.split())) in (paradas or {}).get(t, ()) \
                        or _inside(tramos, topes, t, position - len(base.split()),
                                   position - 1, only=buenos.setdefault(
                                       t, _inspected(tramos, paradas, t))):
                    abbreviate.append(t)
                else:
                    sin_inspeccion.append(t)
        if quiet is not None:
            # what every witness of the block has on these base words (`Variant.quiet`), once
            # the loop over the witnesses has decided
            _hush(quiet, cells, position, base, abbreviate, en_llave, coverage, i, row,
                  split_order, class_b)
        # **End spans before printed witness text** (Jorge, 2026-08-16).
        # Abbreviating witnesses do not print omitted formula text; a reading
        # within a span proves abbreviation has ended there, so truncate before it.
        # Apply AFTER this row's decision —a reading row is not silence and needs
        # no label—, affecting subsequent rows
        # where excess accumulated.
        #
        # Across 60 units, excessive extent falls from 79.2 % to 53.5 %;
        # 115 spans shorten (median 18 words), **MN 14 remains intact**:
        # Eᵉ's 470-word span has 467 silences, no readings, hence no truncation.
        # Truncating also at witness/base AGREEMENT was measured and rejected:
        # excess falls tautologically to 0 % —cut exactly what the metric counts—
        # and MN 14 loses 46 words through three isolated matches,
        # alignment noise
        # inside real abbreviation.
        for t in leen:
            _bound(tramos, topes, t, position - len(base.split()))
        for t, sites in after_mark.items():
            if i in sites:
                viva[t] = 1
        if disagree:
            # **Do not print readings failing wordwise correspondence with the lemma**
            # (Jorge, 2026-09-30). CollateX struggles when witnesses join base-separated
            # text —PTS `paṭhavimme ti` versus VRI `pathaviṃ meti`—, putting the
            # whole group in one column and **comparing one word with three**:
            # the entry becomes
            # `for maññi Eᵉ reads maññī paṭhavimme ti`.
            #
            # Root repair requires sequence recognition at junctions; four attempts
            # were made. Joined indexes use BASE SPELLING, but editions spell the
            # same sequence differently through `ṭ`/`t` —`paṭhavi`/`pathavi`—,
            # not neutralized by `canonical_sandhi`: a vocabulary decision,
            # not a junction.
            # Broadening keys **erased 78 genuine MN 1 variants** (119 entries to 51),
            # rewriting witnesses in base spelling
            # and evaporating variants. Treat the defect where documented:
            # preserve alignment
            # and omit composition of the entry.
            #
            # **Remove the ENTRY, not just the reading**: removing only a misaligned
            # witness leaves a lemma claiming edition disagreement through a malformed
            # entry. A missing entry is a declared gap;
            # a partial entry
            # makes an unsupported claim.
            #
            # **Only when readings contain MORE words than lemmas**, the unsupported
            # case: one base word cannot correspond to three witness words.
            # The reverse —witness joining base-separated words— is ordinary division
            # convention. Requiring both directions is costly: across DN 1,
            # MN 1 and MN 14, bidirectional filtering removes **253 readings**
            # versus **174** here; DN 1 loses 126 entries with broad criteria
            # versus 105 here.
            # Saved readings do correspond to their lemmas but previously disappeared
            # because they shared an entry
            # with a misaligned witness.
            cuadran, no_match = {}, {}
            for t, v in disagree.items():
                # Three guards, all measured against `test_verdad`'s harness,
                # prevented this filter from removing
                # genuine variants:
                #
                # · EMPTY cells represent silence, not misalignment, handled
                #   by omission/abbreviation rules;
                # · narrow direction —readings with MORE words only— excludes
                #   ordinary division conventions;
                # · **at least two extra words**: one-word readings printed as two
                #   —fabricator `yena` → `tena yena`— are legitimate. A one-word
                #   threshold lowered entry precision to 0.718,
                #   below the 0.74 floor. Two extra words remove unsupported
                #   correspondences:
                #   one base word versus at least three witness words.
                # Additions (`Y X`) intentionally contain extra words:
                # not misalignment, the sole exemption from this filter.
                if v and len(v.split()) - len(base.split()) >= 2 \
                        and (id(row), t) not in añadidas \
                        and not (free and _lemma_inside(str(base), str(v).split())) \
                        and not (MISALIGNED_EXEMPT and _ce_exempt(
                            base, v, position, t, report,
                            sum(len(str(dict(zip(witnesses, r_)).get(t, '')).split()) for r_ in rows[:i]))):
                    no_match[t] = v
                    if id(row) in closed and (word := _marked_word(base, v)):
                        cuadran[t] = word
                else:
                    cuadran[t] = v
            if no_match:
                for t, v in no_match.items():
                    report.setdefault('lecturas desalineadas', []).append(
                        (base.strip(), t, len(base.split()), len(v.split())))
                disagree = cuadran
            if not disagree:
                continue
            if FEER_EXPANSION:
                # a reading made of words developed from Feer's `°` is not what the PTS
                # prints: Eᵉ abbreviates there (`FEER_EXPANSION`, Jorge 2026-12-07: «1»)
                dev = [t for t, v in disagree.items() if v and any(
                    o[0] == FEER_REF for w in v.split() for o in origin_of(w))]
                if dev:
                    disagree = {t: ('' if t in dev else v) for t, v in disagree.items()}
                    abbreviate = list(abbreviate) + [t for t in dev if t not in abbreviate]
                    report['pts: lecturas sobre palabras desarrolladas de Feer (abbr.)'] = \
                        report.get('pts: lecturas sobre palabras desarrolladas de Feer (abbr.)', 0) + len(dev)
            reading = {t: _measure(str(base), str(v)) for t, v in disagree.items()}
            address = _addresses(disagree, sheet_words, report)
            extent = {t: _extent(base, v, partial.get((id(row), t), 0))
                      for t, v in disagree.items() if v and (id(row), t) in completas}
            disagree = {t: str(v) for t, v in disagree.items()}
            out.append(Variant(position, str(base), disagree, reading, tuple(abbreviate),
                                mark=tuple(t for t in con_marca if t in disagree),
                                page={t: aqui[t] for t in disagree
                                        if t in aqui} or None,
                                address=address or None,
                                complete=tuple(t for t in disagree
                                               if (id(row), t) in completas),
                                partial=tuple(t for t in disagree if (id(row), t) in partial),
                                extent=extent or None))
            if abbreviate:
                report['abreviaciones no llamadas om.'] = \
                    report.get('abreviaciones no llamadas om.', 0) + len(abbreviate)
            # Declare failed inspections by edition, preventing readers seeing `om.`
            # without knowing abbreviation was suspected
            # but unsupported.
            for x in sin_inspeccion:
                report.setdefault('abreviación sin marca en su sitio', {})[x] = \
                    report.get('abreviación sin marca en su sitio', {}).get(x, 0) + 1
    for t, n in viva.items():
        if n == 1:              # block ends without resumed witness text
            d = report.setdefault('marcas al final de lo cotejado', {})
            d[t] = d.get(t, 0) + 1
    return out, last


def aparato(units: list, i: int):
    """(base text, variants, texts, report). Count phenomena resolved before
    collation so the headnote can declare them."""
    report = {}
    sheets = {}
    txt = texts(units, i, report, sheets=sheets)
    from foureditions.alignment import own_path
    if BASE == 'vri' and txt.get(BASE) and own_path.whole(units[i]['id']):
        from foureditions.alignment import patthana_align
        return txt[BASE], patthana_align.variantes(units[i]['id'], report), txt, report
    if BASE == 'vri' and own_path.ee_apart(units[i]['id']):
        from foureditions.alignment import ee_apart
        return ee_apart.aparato(units[i]['id'], txt, report, sheets)
    vs = variantes(txt, report, sheets)
    if units[i].get('book') == 'Ja' and JA_GATE in report:
        vs = _without_pts_in_prose(units, i, txt, vs, report)
    return (txt.get(BASE, ''), vs, txt, report)


def _without_pts_in_prose(units: list, i: int, txt: dict, vs: list, report: dict) -> list:
    """**PTS Jātaka makes no claim about base prose** (2026-10-29). Only its
    verses are read; VRI prose —Kuṇāla (Ja 536) mūla, 1,281 words, or brief
    section/vagga index headings elsewhere— is unexamined, not omitted.
    Remove PTS readings from entries whose lemmas touch nonverse blocks
    (`rend` not beginning `gatha`, neither title nor colophon); remove
    entries left without readings. Count collation positions blockwise with
    the base's `_for_collation(normalize(…))`. If totals disagree with the
    base, remove nothing and report the mismatch."""
    sig = SIGLUM['pts']
    prose, n = set(), 0
    for rend, t in layout_vri(units, i):
        k = len(_for_collation(pn.normalize(t, BASE)).split())
        if not str(rend).startswith('gatha') and rend not in ('subhead', 'centre', 'title'):
            prose.update(range(n, n + k))
        n += k
    if n != len(_for_collation(txt[BASE]).split()):
        report['pts: prosa de la base sin situar'] = 1
        return vs
    out, removed = [], 0
    for v in vs:
        # `position` is the lemma END (word after its last): Ja 536 measured
        # `nekapupphamālyavitate` at collation word 4, entry position 5
        length = max(1, len((v.base or '').split()))
        if sig in v.readings and prose.intersection(range(v.position - length, v.position)):
            removed += 1
            lect = {s: x for s, x in v.readings.items() if s != sig}
            if not lect:
                continue
            sin = lambda d: {s: x for s, x in d.items() if s != sig} if d else d   # noqa: E731
            v = dataclasses.replace(v, readings=lect, lectura=sin(v.lectura), page=sin(v.page),
                                    abbreviate=tuple(s for s in v.abbreviate if s != sig),
                                    always=tuple(s for s in v.always if s != sig),
                                    complete=tuple(s for s in v.complete if s != sig),
                                    partial=tuple(s for s in v.partial if s != sig),
                                    extent=sin(v.extent) or None,
                                    mark=tuple(s for s in v.mark if s != sig))
        out.append(v)
    if removed:
        report['pts: lecturas sobre la prosa de la base, quitadas'] = removed
    return out


# ---------------------------------------------------------------- search
def locate(units: list, query: str) -> Optional[int]:
    """Find the requested unit's row using `ref`'s tolerant lookup.

    `Dhp 1` is not a table id —master rows group verses as `Dhp 1-20`—;
    exact equality falsely reported absence. Reuse `ref.py`'s existing
    tested cascade: exact → SuttaCentral code → containing group → prefix.

    If several units match, report candidates rather than selecting or
    collating one arbitrarily.
    """
    from foureditions.cli import ref as ref
    found, como = ref.search(units, query)
    if not found:
        print(f'no encuentro la unidad {query!r}', file=sys.stderr)
        return None
    if len(found) > 1:
        cuales = ', '.join(u['id'] for u in found[:8])
        print(f'{query!r} no señala una sola unidad ({como}). Podría ser: '
              f'{cuales}{" …" if len(found) > 8 else ""}', file=sys.stderr)
        return None
    u = found[0]
    if como != 'exacta':
        print(f'{query} → {u["id"]} ({como})', file=sys.stderr)
    return next(k for k, v in enumerate(units) if v is u)


# ---------------------------------------------------------------- output
def print_out(unit: dict, base: str, vars_: list[Variant], txt: dict,
            report: dict = None) -> None:
    report = report or {}
    unidas = report.get('divisiones unidas')
    excluded = report.get('testigos descartados') or {}
    print(f"{unit['id']}   {unit.get('title', '')}")
    cotejados = [e for e in txt if e == BASE or SIGLUM[e] not in excluded]
    print(f"testigos: {', '.join(f'{SIGLUM[e]} ({pn.NAMES[e]})' for e in cotejados)}")
    for s, v in excluded.items():
        print(f"  SIN COTEJAR {s}: el texto al que lleva su referencia no es esta "
              f"unidad — solo comparte el {v:.0%} de su vocabulario")
    if report.get('peyyāla'):
        split = ', '.join(f'{s} {n}' for s, n in report['peyyāla'].items())
        print(f"  la marca de abreviación (peyyāla) no se coteja; la traen: {split}")
    if report.get('tramo base sin acotar'):
        print("  AVISO: el tramo de la base no se ha podido acotar; lo que sigue es "
              "el pasaje suelto que trae la tabla, no la unidad entera")
    print(f"base: {len(base.split())} palabras · {len(vars_)} puntos de variante"
          + (f" · {unidas} divisiones de palabra unidas" if unidas else '') + "\n")
    print(base, '\n')
    print('─' * 78)
    print('APARATO')
    print('─' * 78)
    if not vars_:
        print('  (sin discrepancias)')
    for v in vars_:
        print(f'  {v.position:>5}.  {v}')


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip())
        return 2
    como_json = '--json' in argv
    q = ' '.join(a for a in argv if not a.startswith('--')).strip()
    units = _units()
    i = locate(units, q)
    if i is None:
        return 1
    base, vars_, txt, report = aparato(units, i)
    if not base:
        print(f'{units[i]["id"]}: sin texto de la edición base', file=sys.stderr)
        return 1
    if como_json:
        excluded = report.get('testigos descartados') or {}
        print(json.dumps({'id': units[i]['id'], 'base': base,
                          # only actually collated witnesses: excluded witnesses belong
                          # in `report`, preventing assumptions they were examined
                          'witnesses': {SIGLUM[e]: e for e in txt
                                        if e == BASE or SIGLUM[e] not in excluded},
                          'report': report,
                          'variants': [{'pos': v.position, 'base': v.base,
                                        'readings': v.readings,
                                        'distance': v.distance} for v in vars_]},
                         ensure_ascii=False, indent=1))
    else:
        print_out(units[i], base, vars_, txt, report)
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
