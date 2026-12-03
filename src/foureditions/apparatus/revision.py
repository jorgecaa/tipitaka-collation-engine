#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""revision — check apparatus claims against sources through another route.

**It is not collation and must remain separate** (Jorge, 2026-10-06: "it must
be a separate algorithm, so it does not judge its own work"). Asking collation
to check itself would certify its own decisions: an aligner making the same
error twice would approve both. This reviewer instead reads the sources
—the four modules— and printed claims —the **collation record** written by
`tex` during composition—, comparing them with its own algorithm.

**What it shares and what it does not.** It shares NOTATION, necessary for
comparison: `pali_norm` plus its own cleanup must reach the same collation
form as the record's lemma, or two alphabets would be compared. It shares
no DECISIONS: neither `collate.variantes`, `colmena`, `expansion`, `tex.poda`,
`_casa`, nor aligner coordinates. It locates independently, sliding base
context over the witness window and counting positional word matches.
`test_revision.py` enforces this by reading this file, as the project already
enforces database access only through the PTS module.

**Three possible results per claim**: *confirmada* —the source agrees with
the apparatus—, *desmentida* —it says otherwise—, or *no concluyente* —the
location could not be found or is not distinctive—. The third is essential:
a reviewer always deciding may decide at an arbitrary location; here the
location is precisely what remains unobserved.

**Locate all notes together** (2026-10-06, `PLAN-colocacion.md`). Previously,
each note was located independently with eight context words on either side;
in formulaic text, the same context may fit twenty locations. Now traverse
notes **in order**, choosing one location per note with nondecreasing
positions and distances resembling the base —a Viterbi chain over candidate
locations—. Against constructed ground truth, **wrong-occurrence placement
falls from 9 % to 1 %**, correct verdicts rise from 81 % to 91 %, and across
five records inconclusive verdicts fall from 44 to 11 without additional
contradictions. Monotonicity alone supplies almost all the gain.

**Since 2026-10-07, also review `v.l.` clauses** (Jorge: "update the review
algorithm for newly read variant sources"). These originate in each edition's
apparatus, not collation; their claim is different —"this edition's apparatus,
at this locus, reports this reading"—, as is the source. Follow the **citation**
written in the record by the compositor (`s0201m:19` a VRI passage, `9:178` a
PTS page, `mn-1:18` a Jayanti page), read that locus's apparatus —VRI and
Jayanti through their modules, PTS by independently splitting its notes—,
and check for the reading. Where sigla attribute readings, also check that
support does not come **solely from witnesses excluded by the umbrella**:
in the base, PTS and the Siamese manuscript tradition; in Jayanti, the three
editions collated on the page. Missing or unreadable citations produce
*no concluyente* with a reason.

**What this verdict does NOT certify**: that the note within the locus
concerns the word stated by the clause. Mapping apparatus positions to base
coordinates is the aligner's job, and this module shares no collation
decisions, including coordinates. The citation bounds the passage or page;
the exact "here" remains outside certification.

**What it cannot report: missing material.** Checking claims measures
precision. No reviewer reading the apparatus can certify completeness:
that requires a sweep by another method, which can flag but not judge.

**Canonical weighting was tested and NOT adopted** (2026-10-06,
`PLAN-idf.md`). Instead of window frequency, matches were weighted by
canonical rarity —`idf-pali.json`, 49,611 forms, `idf.weight`—. Against
constructed ground truth on five units and 333 cases, `idf_local` yields
**213 correct versus 209**, the same 8 contradictions, and 67 % versus
69 % precision. It meets the prespecified numerical criterion but **was
not adopted because the advantage is indistinguishable from chance**:
26 discordant cases, 15 favorable and 11 unfavorable, exact McNemar
**p ≈ 0.56**. The shuffled control —the same table with `df` permuted among
forms— is 13 below the current method, also nonsignificant (p ≈ 0.15).
The criterion, also set beforehand, required reporting and stopping if
gains remained within noise. The diagnosis concerns information, not
judgment: **IDF reweights existing locator evidence**, adding none —the ant
principle. Selector `WEIGHT` and the table remain —11 s and 1.13 MB, enabled
by one constant— for possible coverage: `idf_local` confirms 304 of 351
rather than 299 and reduces inconclusive results from 44 to 34, with the
same contradictions; its extra decisions are 58 % correct, below average.

Usage: `python3 revision.py <acta.json> [--json] [--informe <ruta.md>]`
"""
from __future__ import annotations
# Runs compiled by Cython when its compiled copy is sealed to this very source
# (`PLAN-cython-colacion.md`, phase 8; `accelerators/pure.py`).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.revision')
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
from foureditions.alignment import elementary
import difflib
import functools
import json
import os
import re
import sys
from dataclasses import dataclass

from foureditions.alignment import pali_norm as pn
from foureditions.alignment import peyyala as peyyala
from foureditions.apparatus import sigla

ROOT = workspace_root()
TABLE = project_path('foureditions.json')

# Context words on each side of the lemma and minimum matches needed to
# accept a location. The reviewer's only two figures, both MEASURED:
# on MN 1, whose formulas repeat extensively, four context words locate
# 35 % of claims and eight locate 57 %, without one additional
# contradiction. Three matches is the minimum beyond which a random
# window ceases to be plausible. Ties remain unresolved:
# if two locations score equally, the reviewer abstains, as commonly
# happens in formulaic text.
CONTEXT = 8
MINIMUM = 3
#: Maximum lemma-position drift within the witness before rejecting the apparatus.
#: PTS splits `mābhinandi` in two and joins `paṭhavimme ti` where the VRI
#: has `pathaviṃ meti`: word division shifts indices one or two positions
#: without contradicting the claim. Reading confirmation allows this margin;
#: contradicting silence does **not**: require the exact position, since
#: a word two positions away may belong to another occurrence.
SLACK = 2
#: A contradiction also requires a FIRM LOCATION. With weak context, abstain:
#: making uncertain accusations destroys a reviewer's credibility.
FIRM = MINIMUM + 2

# Forbidden dependencies, enforced by tests: a reviewer consulting the
# original judge's decisions ceases to be a reviewer.
FORBIDDEN = ('variantes', 'colmena', 'expansion', 'poda', '_casa', '_mark',
             'alinea', 'textos', 'abrevia_tras', 'aparto')


#: Apparatus siglum to module edition: a table of names, not a decision.
#: The record uses sigla; source modules use editions.
_EDITION = {v: k for k, v in sigla.INTERNAL.items()}


def _words(text: str) -> list:
    """Words of a text in the reviewer's collation form.

    Must reach the SAME form as the compositor's record lemma to permit
    comparison; each implementation chooses its own method. Remove
    abbreviation marks and all nonletters, matching collation's treatment
    of punctuation and digits.
    """
    t = re.sub(r'…\s*(?:pe|la)\s*…|…', ' ', text or '')
    t = re.sub(r"(?<!\w)\.\s*(?:pe|la)\s*\.(?!\w)", ' ', t)
    t = re.sub(r'\.\s*\.(?:\s*\.)*', ' ', t)
    t = re.sub(r"[^\w'’]+", ' ', t)
    t = re.sub(r"(?<!\w)\d+(?!\w)", ' ', t)
    return re.sub(r'\s+', ' ', t).strip().split()


def _for_locating(word: str) -> str:
    """The reviewer's SEARCH form, distinct from its JUDGMENT form.

    Location asks "is this the same passage?"; edition spelling differences
    —`paṭhaviṃ` versus `pathaviṃ`, `dhammaṃ` versus `dhammaṁ`— count as the same
    word written differently. Treating them as different caused locator ties.
    Judgment asks "is this the same word?"; spelling then matters, since the
    apparatus records `paṭhaviṃ` versus `pathaviṃ` as a variant.

    Two separately written rules: search is broader than judgment; conflating
    them would lose confirmations or contradictions.
    """
    return re.sub(r'[ṭḍṇ]', lambda m: {'ṭ': 't', 'ḍ': 'd', 'ṇ': 'n'}[m.group(0)],
                  _canonical(word))


@functools.lru_cache(maxsize=100_000)
def _canonical(word: str) -> str:
    """`_canonical_of` form, cached per word (2026-11-01): the reviewer requested
    it a million times across six units for only a few thousand words.

    Canon reconstruction also supplies millions of distinct phrases. Bound
    cache memory; evicting a pure result merely requires recalculation.
    """
    return _canonical_of(word)


def _canonical_of(word: str) -> str:
    """The reviewer's form for comparing two words.

    Its own explicit rule: lowercase, no spaces, and unified final or
    preconsonantal nasal —`bhavaṃ hi` and `bhavañhi` are one word written
    differently—. Do NOT import collation's rule: using the original judge's
    standard would compromise independence.
    """
    # **The elision apostrophe is notation, not a letter** (phase 5): PTS has
    # `niggahīto 'si` and `mā 'yasmā` where the VRI has `si` and `yasmā`;
    # the apparatus cites the unmarked reading. Previously the judge treated one
    # word as two distinct forms and contradicted it. Measured example: `DN 1 [18.3]`.
    t = elementary.remove(elementary.remove((word or '').lower(), "'"), '’')
    t = re.sub(r'\s+', '', t)
    t = re.sub(r'[ṃṁmnñṅṇ](?=[kgcjṭḍtdpbmnñṅṇyrlḷvsh])', 'ṃ', t)
    return re.sub(r'[ṃṁmnñṅṇ]$', 'ṃ', t)


@dataclass
class Verdict:
    """The reviewer's result for ONE claim about ONE witness."""
    witness: str
    clase: str                  # 'lectura' | 'silencio'
    claimed: str               # reading, or '' for silence
    label: str = ''          # 'om.' | 'abbr.' for silence
    place: int = None           # located position, in witness words
    verdict: str = 'no concluyente'
    detail: str = ''
    #: Context words matching AT THE LOCATION, and whether location came from
    #: the chain or the per-note locator. This exposes the evidence supporting
    #: each verdict: without decision provenance, a reviewer cannot be audited
    #: (phase 3 of `PLAN-revisor-robusto.md`).
    firmness: int = None
    origin: str = ''

    def __str__(self) -> str:
        qué = self.claimed or self.label
        return (f'{self.clase} de {self.witness}: {qué!r} → {self.verdict}'
                + (f' ({self.detail})' if self.detail else ''))


# --------------------------------------------------------------- windows
#: Project table, read once, and unit index by id.
#: `_windows` read the whole table on EVERY call —once per measured unit—
#: then found the unit with `next(...)` and `us.index(...)`, two traversals of
#: 6,995 rows. Deliberately independent of `collate`: the reviewer reads the table itself.
_TABLE = None
_INDEX = None


def _table() -> list:
    global _TABLE
    if _TABLE is None:
        # shared with the other reader of the table (`config.unit_table`, 2026-11-24)
        from foureditions.config import unit_table
        _TABLE = unit_table.load(TABLE)
    return _TABLE


def _index() -> dict:
    """`{unit id: row}`, avoiding two table traversals per unit."""
    global _INDEX
    if _INDEX is None:
        _INDEX = {u.get('id'): i for i, u in enumerate(_table())}
    return _INDEX


def _windows(record: dict) -> tuple:
    """Each witness's text at its locus, plus raw text for reading marks.

    Request from MODULES —each reads its source—, not the collation pipeline:
    use none of its windows, spans or decisions. Scope follows citations
    alone: Thai is line-cited and read entirely; PTS and BJT are page-cited,
    so read from the cited page through the next unit's starting page in the
    table —extra text cannot falsify confirmation, but insufficient text
    could prevent it—. Return `({edition: words}, {edition: raw},
    {edition: reason})`. The third distinguishes two conditions (phase 4,
    `PLAN-revisor-robusto.md`): **no edition locus** versus **reading failure**.
    Previously both appeared as "no witness text", making swallowed
    exceptions indistinguishable from source silence.
    """
    from foureditions.sources import bjt as bjt
    from foureditions.sources import ke as ke
    from foureditions.sources import pts as pts
    from foureditions.sources import se as se
    us = _table()
    k = _index().get(record.get('unidad'))
    if k is None:
        raise SystemExit(f"la unidad {record.get('unidad')!r} no está en la tabla")
    u = us[k]
    words, crudos, failures = {}, {}, {}
    for ed, l in (record.get('loci') or {}).items():
        if ed == record.get('base'):
            continue                      # base already present in the record, in collation form
        try:
            if ed == 'se':
                raw = se._body_of(f"{l['fichero']}:{l['lineas']}")
            elif ed == 'ke':
                # the Cambodian edition is line-cited like the Thai: read whole (2026-11-24;
                # before, every Kᵉ claim came out «sin texto de ese testigo»)
                raw = ke._body_of(f"{l['fichero']}:{l['lineas']}")
            elif ed == 'pts':
                r = pts.parse_ref((l.get('cita') or '').split(' – ')[0])
                if r.resolvable:
                    book, start = r.book_no, r.page_no
                    end = _until_the_next(us, k, 'pts')
                else:
                    # cited by unit or verse number: the page from the sources (Jorge, 2026-11-27)
                    p0 = _pts_unit_page(u)
                    if not p0:
                        failures[ed] = 'la cita no resuelve a una página'
                        continue
                    book, start = p0
                    end = _until_the_next_unit(us, k, book, start)
                raw = ' '.join(p.text for n in range(start, end + 1)
                                 if (p := pts.page(book, n)))
            elif ed == 'bjt':
                end = _until_the_next(us, k, 'bjt')
                raw = ' '.join(p.crudo for n in range(l['pagina'], end + 1)
                                 if (p := bjt.page(l['fichero'], n)))
            else:
                continue
        except Exception as ex:                               # noqa: BLE001
            # Record rather than swallow: reading failure and an edition without a
            # locus formerly looked identical externally, despite being distinct.
            failures[ed] = f'{type(ex).__name__}: {ex}'
            continue
        if not raw.strip():
            failures[ed] = 'la fuente no devolvió texto para ese locus'
            continue
        crudos[ed] = raw
        words[ed] = _words(pn.normalize(raw, ed))
    return words, crudos, failures


#: PTS volumes of the books whose table citation is a unit or verse number and whose start page is the PTS
#: page mark the VRI carries, recorded in the table (`cst.pages.pts`)
_PTS_BY_VRI_MARK = {'Snp': 'Sn', 'Thag': 'Th & Th', 'Thig': 'Th & Th', 'Ud': 'Ud', 'Iti': 'It',
                    'Thī-ap': 'Ap'}


def _pts_unit_page(u: dict):
    """`(book_no, page)` where a unit starts in the PTS, for the books the table cites by unit or
    verse number (`Ud 1.1`, `Ps 1.0`, `Dhp 1-20`), which `pts.parse_ref` cannot turn into a page;
    `None` otherwise (Jorge, 2026-11-27: «dale al revisor la página de Eᵉ»). Read from the sources
    alone —the VRI's own PTS page mark in the table, GRETIL's verse, chapter and vimāna labels—,
    never from the collation: the same evidence the collation reads, not its decision."""
    from foureditions.sources import pts as pts
    from foureditions.sources import gretil as gretil
    book, uid = u.get('book'), u.get('id') or ''
    ref = ((u.get('pts') or {}).get('ref') or '').split(' – ')[0]
    mark = ((u.get('cst') or {}).get('pages') or {}).get('pts') or {}
    try:
        if book in _PTS_BY_VRI_MARK:
            page = mark.get('page')
            if not page and (u.get('cst') or {}).get('paragraph'):
                # absent from the table (Snp 1.1, Thig 1.1): the P mark of the paragraph itself
                from foureditions.sources import vri as vri
                pair = vri.paragraph(u['cst']['file'], u['cst']['paragraph'])
                m = ((pair.pages or {}).get('P') or '') if pair else ''
                page = m.split('.')[1] if '.' in m else None
            if not page:
                return None
            return pts.book(_PTS_BY_VRI_MARK[book]).book_no, int(page)
        if book == 'Ps':
            if mark.get('volume') not in (1, 2) or not mark.get('page'):
                return None
            return pts.book('Patis I' if mark['volume'] == 1 else 'Patis II').book_no, int(mark['page'])
        if book == 'Dhp':
            m = re.match(r'Dhp (\d+)-', uid)
            p = gretil.verse_pages('Dhp').get(m.group(1)) if m else None
        elif book == 'Khp':
            m = re.match(r'Khp (\d+)$', uid)
            p = gretil.chapter_pages('Khp').get(int(m.group(1))) if m else None
        elif book in ('Vv', 'Pv'):
            m = re.match(book + r' (\d+)$', uid)
            p = gretil.vimana_pages(book).get(int(m.group(1))) if m else None
        elif book == 'Cp':
            m = re.match(r'Cp (\d+)\.(\d+)$', ref)
            p = gretil.cariya_pages('Cp').get((int(m.group(1)), int(m.group(2)))) if m else None
        elif book == 'Bv':
            m = re.match(r'Bv (\d+)$', ref)
            p = gretil.buddhavamsa_pages().get(int(m.group(1))) if m else None
        else:
            return None
        return (pts.book(book).book_no, int(p)) if p else None
    except Exception:                                         # noqa: BLE001
        return None


def _until_the_next_unit(us: list, k: int, book: int, start: int) -> int:
    """The next unit's starting page, for a unit placed by `_pts_unit_page`: the first following
    row of the same PTS volume placed at or after `start`; one more page otherwise."""
    for v in us[k + 1:k + 40]:
        q = _pts_unit_page(v)
        if q and q[0] == book and q[1] >= start:
            return q[1]
    return start + 1


def _until_the_next(us: list, k: int, ed: str) -> int:
    """The next unit's starting page according to the table.

    Scope follows the citation —a page may contain several units—, read
    from the TABLE, not collation code. If the next unit cannot bound it
    (different volume, earlier page, or absent), read one additional page.
    """
    current = us[k]
    if ed == 'pts':
        r = (current.get('pts') or {}).get('ref') or ''
        inicio = r.split(' – ')[0]
        p0 = _pts_page(inicio)
        if not p0:
            return 0
        book, pag = p0
        for v in us[k + 1:k + 40]:
            r2 = (v.get('pts') or {}).get('ref') or ''
            q = _pts_page(r2.split(' – ')[0])
            if q and q[0] == book and q[1] >= pag:
                return q[1]
        return pag + 1
    pag = (current.get('bjt') or {}).get('page')
    if pag is None:
        return 0
    fichero = current['bjt'].get('file')
    for v in us[k + 1:k + 40]:
        b = v.get('bjt') or {}
        if b.get('file') == fichero and (b.get('page') or 0) >= pag:
            return b['page']
    return pag + 2


def _pts_page(cita: str):
    from foureditions.sources import pts as pts
    try:
        r = pts.parse_ref(cita)
        return (r.book_no, r.page_no) if r.resolvable else None
    except Exception:                                         # noqa: BLE001
        return None


#: Match weighting for location. The reviewer's only selector; default preserves
#: **existing behavior**: `local` weights by window word frequency
#: (`1/cuenta[w]`), `idf` by canonical rarity (`idf.weight`),
#: `idf_local` by their product.
#:
#: **All three arms WERE MEASURED; the default prevailed by not losing**
#: (2026-10-06, `medir_idf.py`, 333 cases from five units with known truth).
#: `idf_local` yields 213 correct versus 209 for `local`, with identical contradictions:
#: it meets the numerical criterion but **was not adopted because its advantage is
#: indistinguishable from chance** (15 favorable discordances, 11 unfavorable, McNemar p ≈ 0.56).
#: No need to repeat measurements to rediscover this; further investigation would
#: require changing the table —the entire span rather than the cited passage—,
#: the hypothesis left open by the null result.
#:
#: Without the table —or if `idf` cannot be imported— all three arms fall back to
#: local weight, **partly silently**: do not invent unavailable rarity data.
WEIGHT = 'local'

_IDF = None


def _idf_table():
    """Canonical weighting function, or None if the artifact is unavailable.

    Lazy import in one direction at a time: `idf` imports `revision` for its
    location standard; `revision` imports `idf` only inside this function.
    A module-level cycle would break imports depending on load order.
    """
    global _IDF
    if _IDF is None:
        try:
            from foureditions.alignment import idf as _mod
            _IDF = _mod.weight if _mod.load() is not None else False
        except Exception:                                      # noqa: BLE001
            _IDF = False
    return _IDF or None


def _weigh(w: str, count, weight: str = None) -> float:
    """Match weight under the active arm."""
    kind = weight or WEIGHT
    local = 1.0 / count[w] if count.get(w) else 1.0
    if kind == 'local':
        return local
    table = _idf_table()
    if table is None:                 # no table: use the existing weight
        return local
    rare = table(w)
    return rare if kind == 'idf' else rare * local


#: Seed locations per note and witness passed to the chain, permitted score
#: drop from best to last seed, and expansion around each seed. Three
#: parameters requiring calibration (`PLAN-colocacion.md` §3).
#:
#: **All three measured against fabricated ground truth** (2026-10-06, 233 notes
#: with truth known by construction): the problem was not ties but
#: displacement by one to three words:
#:
#: | generation | ground truth among candidates |
#: |---|---|
#: | eps 0.25 · 8 seeds · no expansion | 87/233 (37 %) |
#: | eps 0.25 · 8 seeds · **±3** | 212/233 (91 %) |
#: | eps 0.60 · 16 seeds · **±3** | **230/233 (99 %)** |
#:
#: Without expansion, the median is **one** candidate per note: no choice remains
#: and the chain can repair nothing —its ceiling is the existing locator's 37 %—.
#: The three values below raise the ceiling to 99 %, at the cost of a median
#: 14 candidates, a set the chain can traverse.
CANDIDATES = 16
EPSILON = 0.60
DILATE = 3



def _prepare(window: list) -> tuple:
    """Window in search form and its word counts, prepared once.

    `_candidates` and `_place` need both and formerly recalculated them on
    EVERY call —one per note and witness—: 336 notes with 8,000-word windows
    imply millions of regular expression passes per unit for unchanged
    results. Prepare once per witness and pass the result.
    """
    anchors = [_for_locating(p) for p in window]
    return anchors, collections.Counter(anchors)


def _candidates(context: list, window: list, k: int = CANDIDATES,
                eps: float = EPSILON, dilate: int = DILATE,
                weight: str = None, prep: tuple = None) -> list:
    """A note's candidate locations and scores: `[(score, location)]`.

    The same sliding comparison as `_place`, but returns the LIST instead
    of only the best location or none on ties. The existing locator discards
    runners-up, precisely the information needed for joint chain decisions.
    "Inconclusive because tied" becomes "fourteen candidates, resolved by
    neighboring notes' context".

    Take the top `k` SEEDS scoring at least `1 - eps` times the best score,
    with at least `MINIMUM` exact matches; **expand each by `dilata` words
    on either side**. Typical location errors are one or two words away,
    not a lost passage. Each expanded position retains its OWN score, not
    its seed's: the chain must be able to favor a neighbor over its seed.
    """
    if not context or not window:
        return []
    c = [_for_locating(p) for p in context]
    anchors, count = prep if prep is not None else _prepare(window)
    if len(anchors) < len(c):
        return []
    points = {}
    for i in range(0, len(anchors) - len(c) + 1):
        p = sum(_weigh(w, count, weight) for j, w in enumerate(c) if anchors[i + j] == w)
        if p <= 0:
            continue
        if sum(1 for j, w in enumerate(c) if anchors[i + j] == w) >= MINIMUM:
            points[i] = p
    if not points:
        return []
    best = max(points.values())
    seeds = sorted((i for i, p in points.items() if p >= best * (1.0 - eps)),
                      key=lambda i: (-points[i], i))[:k]
    excluded = {}
    for s in seeds:
        for d in range(-dilate, dilate + 1):
            i = s + d
            if i in points:
                excluded[i] = points[i]
    return sorted(((p, i) for i, p in excluded.items()), key=lambda x: (-x[0], x[1]))


#: Chain weights: penalty for deviation of inter-note distance from the base
#: (`LAMBDA`, per word), and distance beyond which deviation stops counting
#: (`LIMIT`). The cap handles divergent witnesses —DN 32 stanzas— whose
#: distances differ substantially and must not override text; without it,
#: a distant note would displace all the others.
#:
#: **Explicit limits of this weight** (phase 4, `PLAN-revisor-robusto.md`):
#: `lam · min(deviation, cap)` reaches **1.0**, equal to one score point;
#: deviation can therefore weigh as much as **one entire match**. `_put_in_place`
#: formerly claimed "distance only breaks ties", beyond what this number guarantees.
#: On five chain-calibration units (233 cases, two seeds), **it makes no difference**:
#: `0.0` · `0.02` · `0.04` · `0.05` · `0.10` give identical figures
#: —exact 30 %, within 1–3 words 64 %, beyond 20 words 6 %, verdict 93 %—.
#: The weight is currently **inert**: text and order support the chain. Retain
#: it because it is harmless and may help divergent witnesses, but remove
#: claims promising more than it delivers.
LAMBDA = 0.05
LIMIT = 20

#: Locate notes **jointly** (chain) or individually as before.
#: **Enabled since 2026-10-06**, satisfying all four criteria in
#: `PLAN-colocacion.md` §6 on 309 notes with constructed ground truth
#: (`medir_colocacion.py`, 5 units × 3 seeds):
#:
#: | | without chain | with chain |
#: |---|---|---|
#: | exact location | 81 (26 %) | **92 (30 %)** |
#: | **wrong occurrence** | **28 (9 %)** | **4 (1 %)** |
#: | unlocated | 27 (9 %) | 17 (6 %) |
#: | correct verdict | 249 (81 %) | **280 (91 %)** |
#:
#: Across five real records: confirmed 299 → **333**, contradicted 8 → **7**
#: (one former contradiction came from a wrong location), inconclusive 44 → **11**.
#: Both controls hold with the chain enabled: no condemnation of the clean record
#: (3/64), and detection of the planted reading.
#:
#: **Since phase 1, the chain no longer fails as a whole** (`PLAN-revisor-robusto.md` §2ter):
#: a monotonicity break opens a new segment rather than discarding the unit;
#: reconstruct each segment separately. Across seven units, with constructed truth
#: where available: **DN 1 rises from 0 to 1,006 placed locations** (12 breaks),
#: wrong occurrences fall from 13 % to 5–6 %, verdict accuracy from 69 % to 92 %;
#: MN 77 rises from 254 to 762 locations, verdicts from 76 % to 95 %. Across 20 unseen
#: units and the same 1,032 cases: exact 22 % → **27 %**, wrong occurrence
#: 7 % → **3 %**, unlocated 9 % → **0 %**, verdict 82 % → **94 %**.
#:
#: Almost all gain comes from **monotonicity** alone (9 % → 3 %); distance
#: weighting adds the rest. Retain the weight for measured benefit, not decoration.
PLACE = True


def _put_in_place(por_nota: list, bases: list, lam: float = LAMBDA,
            limit: float = LIMIT) -> tuple:
    """The chain: jointly choose ONE location per note and return the cost.

    `por_nota[i]` lists note *i*'s `(score, location)` candidates; locations
    are witness word positions where the lemma STARTS, not context starts,
    making distances comparable. `bases[i]` is the corresponding base position.

    Viterbi over the lattice: `V[k][c] = -score(c) + min over c' (V[k-1][c'] +
    lam·deviation)`. Two conditions:

    - **Nondecreasing locations**: if note *i* follows *i-1* in the base,
      it cannot precede it in the witness. Equality is allowed —`>=`, not
      `>`— because silence is located where the deleted span *would have
      begun*, possibly the next word's start, where another note is located.
    - **Inter-note distances resemble the base**, with loss capped by
      `limit`. Text decides; distance contributes **at most one score point**.
      Measured over the five calibration units, weights from `0.0` to `0.10`
      are equivalent. Thus it breaks ties rather than dominating, but "at
      most one point" does not mean "never decides"; state the number explicitly.

    A note **without candidates does not break the chain**: skip it and
    measure distances between notes having candidates. Breaking there would
    remove the constraint exactly where most needed, around a gap.

    **A monotonicity break splits the SEGMENT, not the unit** (phase 1,
    `PLAN-revisor-robusto.md`, 2026-10-06). Previously, if no candidate could
    follow the preceding location, its row became empty, subsequent rows
    inherited emptiness, and the entire unit returned **unlocated**. The
    reviewer silently fell back to per-note location. On DN 1, the sample's
    most formulaic unit and the chain's intended use, this meant **0 of 336
    notes placed**; the repair places **336 with one break**. A note unable
    to continue now **starts a new segment**, as if first; count the break.
    Order and distances hold within segments, not between them, correctly
    reflecting unreliable distances across a break.

    Return `(locations, cost, breaks)`, with `None` for skipped notes.
    """
    step = [(i, c) for i, c in enumerate(por_nota) if c]
    if not step:
        return [None] * len(por_nota), None, 0
    V, back, restart = [], [], [False] * len(step)
    for k, (i, candidates) in enumerate(step):
        row, previa = {}, {}
        for points, site in candidates:
            if k == 0:
                row[(points, site)] = -points
                previa[(points, site)] = None
                continue
            j = step[k - 1][0]
            dbase = abs(bases[i] - bases[j])
            best, de = None, None
            for (pp, sp), v in V[k - 1].items():
                if sp > site:
                    continue
                cost = v + lam * min(abs(dbase - abs(site - sp)), limit)
                if best is None or cost < best:
                    best, de = cost, (pp, sp)
            if best is not None:
                row[(points, site)] = -points + best
                previa[(points, site)] = de
        if not row:
            # No candidate continues this segment: the note starts a new one.
            restart[k] = True
            for points, site in candidates:
                row[(points, site)] = -points
                previa[(points, site)] = None
        V.append(row)
        back.append(previa)

    # **Reconstruct each segment separately.** Backtracking must not cross breaks:
    # at a segment start, `previa` is `None`; continuing lost notes before the
    # break and raised an error. Segments are disjoint, so separate reconstruction
    # has the same cost.
    spans, start = [], 0
    for k in range(1, len(step)):
        if restart[k]:
            spans.append((start, k - 1))
            start = k
    spans.append((start, len(step) - 1))
    sites = [None] * len(por_nota)
    cost = 0.0
    for a, b in spans:
        key = min(V[b], key=lambda c: V[b][c])
        cost += V[b][key]
        for k in range(b, a - 1, -1):
            sites[step[k][0]] = key[1]
            if k > a:
                key = back[k][key]
    return sites, cost, len(spans) - 1


def _matches(context: list, window: list, site: int) -> int:
    """Context words matching AT THEIR POSITIONS at this location.

    This measures `FIRM`, not the score: `_candidates` weights by rarity
    and permits seeds with `MINIMUM` matches; `FIRM` counts exact matches,
    distinguishing firm locations from those merely meeting the minimum.
    The chain chooses among that range of candidates; its location may be
    weak, so **measure rather than assume** (phase 0,
    `PLAN-revisor-robusto.md`).
    """
    if site < 0:
        return 0
    c = [_for_locating(p) for p in context]
    a = [_for_locating(p) for p in window[site:site + len(c)]]
    return sum(1 for x, y in zip(c, a) if x == y)


def _place_record(notas: list, base: list, words: dict) -> tuple:
    """`{(key, edition): location}` — all record notes placed jointly.

    Traverse the **whole** record for each witness, not note by note:
    order and distance constraints exist only jointly. Exclude references
    to other notes (no new claim) and notes without lemmas. Each witness
    has its own chain because it has its own text.
    """
    utiles = [n for n in notas
              if not n.get('remite') and _words(n.get('lema') or '')]
    excluded, cuts = {}, {}
    for edition, window in words.items():
        prep = _prepare(window)
        por_nota, bases, keys, antes_de, contexts = [], [], [], [], []
        siglum = sigla.INTERNAL.get(edition)
        for n in utiles:
            lemma = _words(n['lema'])
            position = int(n.get('posicion') or 0)
            start = max(0, position - len(lemma))
            left = base[max(0, start - CONTEXT):start]
            context = left + ([] if _whole(n, siglum) else base[position:position + CONTEXT])
            before = len(left)
            por_nota.append([(p, i + before)
                             for p, i in _candidates(context, window, prep=prep)])
            bases.append(start)
            keys.append(n['clave'])
            antes_de.append(before)
            contexts.append(context)
        sites, _, n_cuts = _put_in_place(por_nota, bases)
        cuts[edition] = n_cuts
        # **Location includes measured firmness**, never assumed: chain candidates
        # originate at the minimum; without measuring the chosen location,
        # contradictions were permitted precisely where the chain operates. Before
        # repair, SN 56.11 had 128 of 128 locations below `FIRM`, supporting
        # both contradictions.
        for key, context, before, s in zip(keys, contexts, antes_de, sites):
            if s is not None:
                excluded[(key, edition)] = (s, _matches(context, window,
                                                            s - before))
    return excluded, cuts


#: **The anchor has a measured −1-word bias, NOT repaired** (2026-10-06).
#:
#: Compute the anchor as `location + context words preceding the lemma`.
#: Against fabricated ground truth (233 notes), this lands **one word early
#: in 146 of 225 cases**. Diagnosed cause: matched context is `izq + der`,
#: **excluding the lemma**; the witness's lemma realization —the rare word
#: discussed by the note— falls into a pattern position expecting a common
#: word. The matcher prefers shifting one word to paying for that rarity.
#: **Not ties**: in 148 of 233 cases (64 %), an adjacent location scores
#: HIGHER than the correct one.
#:
#: **Four repairs measured and rejected that day**, all worse than the
#: existing method (exact 27 % · within 1–3 words 55 %):
#:
#: | attempt | exact location |
#: |---|---|
#: | current: 16-word pattern, `MINIMUM` matches | **27 %** |
#: | anchor from preceding word sequence | 8 % |
#: | include lemma in context | 2 % |
#: | two anchors with variable gap (0–6 words) | 4 % |
#: | anchor from following context alone | 4 % |
#:
#: All four target the correct symptom but fail alike: they change location
#: scoring; the long thresholded pattern is more specific than all of them.
#: Future work should start with the diagnosis, not another idea.
#:
#: Useful result: of **seven contradictions** across five units,
#: **four arose from this bias** —the apparatus was right and the anchor
#: two or three words late: `khvāhaṃ` versus `kho 'haṃ`, `byādhipi`
#: versus `vyādhi pi`, `Paccekamevajjhagamaṃsu` versus `paccekam evajjhagamuṃ`,
#: `bhāsitaṃ abhinandunti` versus `bhāsitam abhinanduṃ`—; **three point to
#: actual apparatus issues**: both MN 116 `‘isigili` cases (Se and Ce fuse
#: the word with `tveva`, rather than omit it) and SN 56.11 `ariyasaccaṃ`
#: (PTS prints `ariyasaccam` at the corresponding occurrence).
def _place(context: list, window: list, minimum: int = MINIMUM,
           weight: str = None, prep: tuple = None) -> tuple:
    """Locate base context within the witness window.

    Deliberately independent and without alignment: score each possible
    context position by POSITIONAL word matches, weighted by window rarity
    —a word occurring once weighs one, twenty times weighs one twentieth—.
    Distinctive rather than repeated material decides, as a reader seeks
    the organ name rather than `bhikkhave`.

    **On ties, inspect what does NOT match** (2026-10-06). Formulaic text
    frequently ties: MN 1 has 27 of 63 claims tied; only 2 ties involve
    identical windows, the other 25 differing. Discriminating information
    lies at mismatching positions, discarded by exact counts. Break ties
    by character distance there, distinguishing alternative spelling from
    different text. If still tied, abstain.
    """
    if not context or not window:
        return None
    c = [_for_locating(p) for p in context]
    anchors, count = prep if prep is not None else _prepare(window)
    if len(anchors) < len(c):
        return None
    best, sites = 0.0, []
    for i in range(0, len(anchors) - len(c) + 1):
        points = sum(_weigh(w, count, weight)
                     for k, w in enumerate(c) if anchors[i + k] == w)
        if points > best + 1e-9:
            best, sites = points, [i]
        elif abs(points - best) <= 1e-9 and points:
            sites.append(i)
    if best <= 0:
        return None
    tie_broken = False
    if len(sites) > 1:
        one = _break_tie(context, window, sites)
        if one is None:
            return None
        sites, tie_broken = [one], True
    matches = sum(1 for k, w in enumerate(c) if anchors[sites[0] + k] == w)
    return ((sites[0], matches, tie_broken) if matches >= minimum
            else None)


def _break_tie(context: list, window: list, sites: list) -> int:
    """Among locations tied in exact matches, choose the MOST SIMILAR.

    Measure only mismatching positions, which carry information: witness
    `paṭhaviṃ` at one candidate and `nibbānaṃ` at another produce equal exact
    counts, but only one is correct. Distance is 0 for the same word written
    differently under the broader rule; otherwise `1 - similarity`, character
    by character. Return `None` if this also ties: no choice is made.
    """
    best, elegidos = None, []
    for s in sites:
        ds = [_distance(context[k], window[s + k]) for k in range(len(context))
              if _for_locating(context[k]) != _for_locating(window[s + k])]
        d = sum(ds) / len(ds) if ds else 0.0
        if best is None or d < best - 0.05:
            best, elegidos = d, [s]
        elif abs(d - best) <= 0.05:
            elegidos.append(s)
    return elegidos[0] if len(elegidos) == 1 else None


def _distance(a: str, b: str) -> float:
    """Distance between forms: 0 if equivalent, 1 if entirely different."""
    x, y = _for_locating(a), _for_locating(b)
    if not x or not y:
        return 1.0
    if x == y:
        return 0.0
    return 1.0 - difflib.SequenceMatcher(None, x, y).ratio()


def _repeated_lemma(lemma: list, base: list, ini: int, position: int) -> bool:
    """Does the base repeat the lemma immediately adjacent to itself?

    Pāli **distribution** —`paripphosakaṃ paripphosakaṃ`, `satthā satthā`—:
    the apparatus marks ONE occurrence while the witness retains the other.
    The ambiguity guard inspected surrounding context but missed this,
    causing `MN 77 [251.6]` to contradict a correct `om.` after finding the
    lemma one word before its location. Phase 5, `PLAN-revisor-robusto.md`.
    """
    n = position - ini
    if n <= 0:
        return False
    before = ini - n >= 0 and base[ini - n:ini] == base[ini:position]
    after = base[position:position + n] == base[ini:position]
    # Check both sides: the apparatus may mark the first occurrence while the
    # witness retains the second, or vice versa. `MN 77 [251.6]` marks the first,
    # also retained by Thai: looking only backwards missed it.
    return before or after


def _how_many(context: list, base: list) -> int:
    """Count occurrences of this context in the unit's base.

    This determines whether a contradiction holds: repeated context prevents
    identifying WHICH occurrence the apparatus concerns —one may be abbreviated
    in the witness while another is not—, requiring abstention. Without this,
    MN 116 and SN 56.11 yielded five and three such contradictions.
    """
    c = [_canonical(p) for p in context]
    if not c:
        return 0
    b, where = _base_canonical(base)
    n = len(c)
    return sum(1 for i in where.get(c[0], ()) if i + n <= len(b) and b[i:i + n] == c)


#: Canonical unit base and each form's positions (2026-11-01): `_how_many`
#: rebuilt it twice per note —8.8 % of six-unit collation time—. Rebuild
#: only for a different list or changed length; counts remain identical
#: (inspect only possible context-start positions, the only positions that
#: could match).
_CANONICAL_BASE = [None, 0, None, None]


def _base_canonical(base: list) -> tuple:
    if _CANONICAL_BASE[0] is not base or _CANONICAL_BASE[1] != len(base):
        b = [_canonical(p) for p in base]
        where = {}
        for i, x in enumerate(b):
            where.setdefault(x, []).append(i)
        _CANONICAL_BASE[:] = [base, len(base), b, where]
    return _CANONICAL_BASE[2], _CANONICAL_BASE[3]


# ---------------------------------------------------------------- verdict
def _whole(nota: dict, siglum: str) -> bool:
    """Does the note claim full witness text where the base abbreviates?

    Locate using **preceding context only** (phase 4,
    PLAN-collate-norma.md). Following base context occurs AFTER the witness's
    passage, not adjacent to the lemma, so the two-sided pattern is absent
    and location shifted to another formula repetition: the reviewer
    contradicted 25 % of `in full` claims although 96 % of readings occurred
    contiguously in the witness. This is the model's claim (Jackson, SN IV):
    after the base's pre-mark text, the witness continues writing. Exclude
    the asserted reading from context to avoid checking it against itself."""
    return bool(((nota.get('testigos') or {}).get(siglum) or {}).get('completa'))


def _review_note(nota: dict, base: list, words: dict, crudos: dict,
                 minimum: int = MINIMUM, weight: str = None,
                 forced: dict = None, failures: dict = None,
                 preparadas: dict = None, marcas: dict = None) -> list:
    """Verdicts for a record entry, witness by witness."""
    lemma = _words(nota.get('lema') or '')
    if not lemma:
        return []
    position = int(nota.get('posicion') or 0)
    start = max(0, position - len(lemma))
    left = base[max(0, start - CONTEXT):start]
    right = base[position:position + CONTEXT]
    context = left + right
    # Repeated unit context does not identify the occurrence; a contradiction
    # at that location would prove nothing.
    ambiguous = (_how_many(left, base) > 1 or _how_many(right, base) > 1
               or _repeated_lemma(lemma, base, start, position))
    excluded = []
    for witness, witness_claim in (nota.get('testigos') or {}).items():
        # `in full`: locate using PRECEDING context only (see `_whole`).
        context = left if witness_claim.get('completa') else left + right
        # **Do not check `v.l.` clauses against witness text**
        # (Jorge, 2026-10-07): their claims come from the edition's APPARATUS
        # —a footnote, a printed apparatus—, whereas the reviewer has only
        # texts. Declare inconclusive with a reason, as for all claims
        # this module cannot check; inventing a verdict would
        # misrepresent their nature.
        if re.fullmatch(r'[a-z]+-vl\d*', witness):
            # **Check a `v.l.` clause against its APPARATUS**, the source making
            # the claim, not witness text —which need not contain it:
            # it is a manuscript variant—. Follow the citation written by
            # the compositor in the record.
            excluded.append(_judge_vl(nota, witness, nota.get('citas')))
            continue
        edition = _EDITION.get(witness, witness.lower())
        window = words.get(edition)
        if not window:
            reason = (failures or {}).get(edition)
            excluded.append(Verdict(
                witness, '?', '', '', None, 'no concluyente',
                'sin texto de ese testigo' + (f' — {reason}' if reason else '')))
            continue
        colocado = (forced or {}).get((nota.get('clave'), edition))
        if colocado is not None:
            # The chain chose the location: no tie remains, but **measure firmness
            # identically**. Assuming it would permit contradictions precisely
            # where the chain operates, since its candidates start at `MINIMUM`
            # while `FIRM` requires two additional matches.
            site, matches = colocado
            firm, tie_broken = matches >= FIRM, False
            firmness, origin = matches, 'cadena'
        else:
            site = _place(context, window, minimum, weight,
                           (preparadas or {}).get(edition))
            firm = bool(site) and site[1] >= FIRM
            tie_broken = bool(site) and len(site) > 2 and site[2]
            firmness, origin = (site[1], 'situador') if site else (None, '')
            if site:
                site = site[0]
        v = Verdict(witness, 'lectura' if witness_claim.get('lectura') else 'silencio',
                      witness_claim.get('lectura') or '', witness_claim.get('silencio') or '',
                      firmness=firmness, origin=origin)
        if site is None:
            v.detail = 'no se pudo situar el contexto, o el sitio empata'
            excluded.append(v)
            continue
        # Lemma location in the window: context start plus context words
        # PRECEDING the lemma.
        before = start - max(0, start - CONTEXT)
        startup = site if colocado is not None else site + before
        v.place = startup
        if colocado is not None:
            v.detail = ('sitio colocado por la cadena'
                         + ('' if firm else f' (firmeza {matches} < {FIRM})'))
        # **Report tie-broken locations.** Against constructed ground truth
        # —long-context location then comparison—, proximity tie-breaking adds
        # coverage with BELOW-average accuracy: among 196 cases, it decides 9 more,
        # 5 correctly and 4 at another location. Keep the five additional correct
        # locations, but expose which decisions rest on
        # weaker evidence.
        if tie_broken:
            v.detail = 'sitio desempatado por cercanía'
        span = window[startup:startup + len(lemma)]
        if witness_claim.get('lectura'):
            # `in full`: witnesses write formulas abbreviated by the base, so preceding
            # context may repeat IN THEIR TEXT even if unique in the base.
            # Apply `ambiguo`'s rule to the witness: without an identified occurrence,
            # contradiction proves nothing.
            repetido = bool(witness_claim.get('completa')) \
                and _how_many(left[-2:] + lemma, window) > 1
            v.verdict, reason = _judge_reading(
                witness_claim['lectura'], lemma, window, startup, firm,
                ambiguous or repetido)
            v.detail = '; '.join(x for x in (v.detail, reason) if x)
        else:
            v.verdict, reason = _judge_silence(
                lemma, span, witness_claim.get('silencio') or 'om.', witness,
                startup, crudos.get(edition, ''), window or [], firm, ambiguous,
                (marcas or {}).get(edition))
            v.detail = '; '.join(x for x in (v.detail, reason) if x)
        excluded.append(v)
    return excluded


#: **Two-vowel junction** (2026-10-09, measured before implementation). One
#: edition writes `mā āyasmā` or `atthaṅgamo iti`, another fuses `māyasmā` or
#: `atthaṅgamoti`: the same reading with another junction, like word division.
#: Collation already handles it (`collate._join_divisions`, 2026-10-08),
#: unlike the reviewer: in the `PLAN-collate-norma.md` sample, **17 of 63
#: reading contradictions were only this**, mostly `iti` across all three
#: editions; a control 50 words away "found" none. The reviewer implements
#: its own rule, without sharing collation's.
_VOWELS = 'aāiīuūeo'
_LONG = {'a': 'ā', 'i': 'ī', 'u': 'ū'}
_FORM_LIMIT = 256


def _merges(a: str, b: str) -> set:
    """Possible junction spellings for vowels `a` and `b`: either vowel
    (eliding the other), either lengthened vowel, or `e`/`o` when `a`
    joins `i`/`u`."""
    o = {a, b, _LONG.get(a, a), _LONG.get(b, b)}
    if a in 'aā':
        if b in 'iī':
            o.add('e')
        if b in 'uū':
            o.add('o')
    return o


def _grow(forms: set, word: str) -> set:
    """Append a word to each form: literally joined, plus fused when both
    boundary letters are vowels. Sort before truncating so results do not
    depend on set ordering."""
    nuevas = set()
    for f in forms:
        nuevas.add(f + word)
        # Require at least two letters in each: otherwise elision could remove an
        # entire word (`a` + `iti` → `iti`), shifting the reading's start.
        if len(f) > 1 and len(word) > 1 \
                and f[-1] in _VOWELS and word[0] in _VOWELS:
            nuevas |= {f[:-1] + v + word[1:] for v in _merges(f[-1], word[0])}
    return set(sorted(nuevas)[:_FORM_LIMIT])


#: Bound boundary-search cost: pathological readings or regions must not turn
#: O(n²) `_canonical` calls on growing concatenations into hours of work
#: (Thig 16.1, note 162.26: `largo` 2611, ~351 words).
_LIMIT_X = 60
_ZONE_LIMIT = 80


def _search_by_borders(x: list, zone: list):
    """Where `x` starts in `zona` **ignoring word boundaries**.

    Return the starting word index, or `None`. Compare CONCATENATED
    canonical forms —`_canonical` already removes spaces—, making `itipi`
    and `iti pi` equivalent, but not `dhamme` and `dhammā`: ignore word
    boundaries, not letters. **Also ignore two-vowel junctions** (`_merges`):
    `mā āyasmā` and `māyasmā` are one reading. Inspect all possible junctions
    in both strings, since either may contain fusion.

    Phase 2, `PLAN-revisor-robusto.md`: the reviewer's acknowledged blind spot
    was comparing token sequences and treating different division as
    disagreement. Almost all 26 triaged contradictions were of this kind.

    **Canonicalize the ALREADY JOINED string, not individual words**
    (phase 5, correcting a phase 2 error): `_canonical` maps final nasals
    to `ṃ`; standalone `tam` becomes `taṃ`, but `m` within `tamenaṃ` is not
    final. Joining wordwise canonical forms yielded `taṃenaṃ…` versus
    `tamenaṃ…`, concealing equivalent readings with different boundaries.
    """
    if not x:
        return None
    x = x[:_LIMIT_X]
    zone = zone[:_ZONE_LIMIT]
    forms = {x[0]}
    for w in x[1:]:
        forms = _grow(forms, w)
    targets = {_canonical(f) for f in forms} - {''}
    if not targets:
        return None
    length = max(len(o) for o in targets)
    for k in range(len(zone)):
        acumulado = {zone[k]}
        for j in range(k, len(zone)):
            if j > k:
                acumulado = _grow(acumulado, zone[j])
            canonical = {_canonical(f) for f in acumulado}
            if canonical & targets:
                return k
            if min(len(f) for f in canonical) > length:
                break
    return None



# --------------------------------------------- `v.l.` clauses
#: **Deliberate apparatus exclusions** (Jorge, 2026-10-07), enforced by
#: the reviewer: in the base, readings supported solely by PTS and the
#: Siamese manuscript tradition; in Jayanti, reports on the three editions
#: collated on the page. PTS has no witness-based exclusion:
#: its apparatus enters entirely, excluding categories instead —silence,
#: agreement and abbreviation—, so no attribution needs
#: checking there.
VL_EXCLUDED = {'vri': ('pī', 'syā'), 'bjt': ('Bᵉ', 'Sᵉ', 'Eᵉ', 'Cᵉ'), 'pts': ()}


def _notes_of_pts(apparatus: str) -> list:
    """Split a PTS page's apparatus into notes with an independent rule.

    **Do not import the compositor's splitting function**: sharing the
    extractor's code would merely confirm itself, not check it. Independently
    implement the edition's rule: start at numbered lines, continue through
    more-indented lines.
    """
    out, n, buf, sangria = [], None, [], None
    for line in (apparatus or '').replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        m = re.match(r'^(\s*)(?:&(\d+)|(\d+)[,.]?)(?:\s+(.*))?$', line)
        if m and (sangria is None or len(m.group(1)) <= sangria):
            if n is not None:
                out.append(' '.join(buf).strip())
            n, buf = (m.group(2) or m.group(3)), [m.group(4) or '']
        elif n is not None:
            buf.append(line.strip())
        if line.strip():
            sangria = len(line) - len(line.lstrip())
    if n is not None:
        out.append(' '.join(buf).strip())
    return [t for t in out if t]


def _vl_apparatus(edicion: str, locus: str):
    """[(attributions, readings, text)] from an edition's cited apparatus.

    **Follow the CITATION** written by the compositor in the record: the
    source passage or page for each `v.l.` clause —`s0201m:19`, `9:178`,
    `mn-1:18`—. This avoids the aligner, whose decisions this module does
    not share. It still needs apparatus parsing: VRI and Jayanti modules
    already return parsed notes; PTS notes are split with the reviewer's
    own rule.
    """
    if not locus:
        return None
    fichero, _, page = locus.partition(':')
    try:
        if edicion == 'vri':
            from foureditions.sources import vri as vri
            p = vri.at(locus)
            if p is None:
                return None
            return [(tuple(s for _l, ss in (n.readings or ()) for s in ss),
                     [l for l, _ss in (n.readings or ())], n.texto)
                    for n in (p.apparatus or ())]
        if edicion == 'bjt':
            from foureditions.sources import bjt as bjt
            p = bjt.page(fichero, int(page))
            if p is None:
                return None
            excluded = []
            for n in (p.apparatus or ()):
                signatures, readings = set(), []
                for lec, ss in (n.readings or ()):
                    readings.append(lec)
                    for sig in ss:
                        v = bjt.visual_siglum(sig)
                        if v:
                            signatures.add(v[0])
                excluded.append((tuple(sorted(signatures)), readings, ''))
            return excluded
        if edicion == 'pts':
            from foureditions.sources import pts as pts
            p = pts.page(int(fichero), int(page))
            if p is None:
                return None
            return [((), [], t) for t in _notes_of_pts(p.apparatus or '')]
    except Exception:
        return None
    return None


def _appears(reading: str, text: str) -> bool:
    """Does this note's text contain the reading word by word?

    Apparatus `bahūpāyāsā (sī. syā. pī.)`, clause `bahūpāyāsā`: seek that
    sequence using the reviewer's standard.
    """
    if not text:
        return False
    objetivo = [_canonical(w) for w in _words(text)]
    want = [_canonical(w) for w in (reading or '').split() if w.strip()]
    if not want or len(want) > len(objetivo):
        return False
    for k in range(len(objetivo) - len(want) + 1):
        if objetivo[k:k + len(want)] == want:
            return True
    return False


def _judge_vl(nota: dict, witness: str, citations: dict = None) -> 'Verdict':
    """The reviewer's result for a `v.l.` clause.

    Check one testable claim: **this edition's apparatus at this locus
    reports this reading**, supported not solely by umbrella-excluded
    witnesses where sigla provide attribution. Check against the source
    apparatus, not collation, which did not produce the clause.

    **Not checked**: whether the note within that locus concerns the word
    stated by the clause. Mapping apparatus positions to base coordinates
    requires the aligner; this module shares no collation decisions,
    including coordinates. The citation bounds the locus; exact location
    remains outside this verdict's certification.
    """
    edition = witness.split('-vl')[0]
    witness_claim = (nota.get('testigos') or {}).get(witness) or {}
    reading = (witness_claim.get('lectura') or '').strip()
    citation = ((citations or {}).get(witness) or '').strip()
    if not reading:
        return Verdict(witness, 'lectura', '', '', None, 'no concluyente',
                         'cláusula v.l. sin lectura: no hay nada que comprobar')
    apparatus = _vl_apparatus(edition, citation)
    if not apparatus:
        return Verdict(witness, 'lectura', reading, '', None, 'no concluyente',
                         f'no se pudo leer el aparato de {edition} en «{citation}»')
    for signatures, readings, text in apparatus:
        if not any(_canonical(l) == _canonical(reading) for l in readings) \
                and not _appears(reading, text):
            continue
        excluidas = VL_EXCLUDED.get(edition) or ()
        if excluidas and signatures and set(signatures) <= set(excluidas):
            return Verdict(
                witness, 'lectura', reading, '', None, 'desmentida',
                f'en {citation} esa lectura la firma solo lo que el paraguas excluye '
                f"({', '.join(sorted(signatures))})")
        return Verdict(witness, 'lectura', reading, '', None, 'confirmada',
                         f'lo declara el aparato de {edition} en {citation}')
    return Verdict(witness, 'lectura', reading, '', None, 'desmentida',
                     f'el aparato de {edition} en «{citation}» no declara esa lectura')


def _judge_reading(reading: str, lemma: list, window: list, startup: int,
                   firm: bool, ambiguous: bool = False) -> tuple:
    """Is the attributed witness reading present at the lemma's location?

    Search the window **allowing word-division displacement**, now essential:
    compare CONCATENATIONS, not token sequences, since PTS `mā abhinandī`
    corresponds to VRI `mābhinandi` with a different word count. Previously,
    present readings were contradicted —three times in MN 1's first run,
    and almost all 26 triaged contradictions—. Contradiction requires a
    firm location: weak context cannot distinguish absent reading from
    wrong location.
    """
    x = _words(reading)
    if not x:
        return 'no concluyente', 'la lectura afirmada no tiene palabras'
    desde = max(0, startup - SLACK)
    hasta = min(len(window), startup + len(lemma) + SLACK + len(x))
    k = _search_by_borders(x, window[desde:hasta])
    if k is not None:
        corrimiento = (desde + k) - startup
        if corrimiento:
            return 'confirmada', (f'con la división corrida {corrimiento:+d} '
                                  f'palabra(s)')
        return 'confirmada', ''
    # **Report a nearby reading rather than contradict it** (phase 5). Measured
    # anchor bias is **−3** words, but confirmation allows only 2; in that band,
    # neither confirm —it may be another occurrence— nor contradict —the reading
    # is present—. Search slightly farther and, if found, report
    # its exact distance in the verdict.
    width = [max(0, startup - SLACK - 3), min(len(window),
                                                 startup + len(lemma) + SLACK + 3
                                                 + len(x))]
    k2 = _search_by_borders(x, window[width[0]:width[1]])
    if k2 is not None:
        corrimiento = (width[0] + k2) - startup
        return 'no concluyente', (f'la lectura está a {corrimiento:+d} palabras del '
                                  f'sitio, fuera de la holgura de {SLACK}')
    if not firm:
        return 'no concluyente', 'la lectura no aparece, y el sitio no es firme'
    if ambiguous:
        return 'no concluyente', ('la lectura no aparece, y el contexto se repite '
                                  'en la unidad: no se sabe de qué aparición habla')
    return 'desmentida', 'donde el aparato la pone, el testigo dice ' + \
        ' '.join(window[startup:startup + max(1, len(x))] or
                 window[startup:startup + 1])


def _judge_silence(lemma: list, span: list, label: str, witness: str,
                   startup: int, raw: str, window: list,
                   firm: bool = True, ambiguous: bool = False,
                   marcas: tuple = None) -> tuple:
    """Is the witness silent where the apparatus claims silence?

    **Contradict silence only at the EXACT location**, without a margin:
    a word two positions away does not demonstrate presence here —it may
    be another occurrence, usually so in formulaic text—. Only a match at
    the lemma's location proves presence of the supposedly omitted text.

    If silent, is an abbreviation mark visible? `abbr.` asserts both
    nonrepetition of an earlier formula **and an explicit witness mark**;
    without a nearby initial mark, the label is unsupported.

    **Differently divided lemma text still counts as present** (phase 2):
    compare concatenations from the location, accumulating words to cover
    the lemma; writing two words where the base has one is not omission.
    """
    x = [_canonical(p) for p in lemma]
    if not span:
        return 'no concluyente', 'el testigo se acaba antes del sitio'
    objetivo = _canonical(''.join(lemma))
    acumulado, n = '', 0
    while (startup + n) < len(window) and len(acumulado) < len(objetivo):
        acumulado = _canonical(''.join(window[startup:startup + n + 1]))
        n += 1
    if acumulado == objetivo:
        if not firm:
            return 'no concluyente', 'parece que lo trae, y el sitio no es firme'
        if ambiguous:
            return 'no concluyente', ('el testigo lo trae aquí, pero el contexto se '
                                      'repite: puede estar hablando de otra aparición')
        return 'desmentida', 'el testigo SÍ trae ahí lo que se dice que omite'
    if label == 'abbr.':
        if not raw:
            # Without raw text, the mark cannot be checked; that does not mean absence.
            # Condemnation here would be blind.
            return 'no concluyente', 'no hay texto crudo que leer para la marca'
        if marcas is None:
            marcas = peyyala.marks(raw,
                                    _EDITION.get(witness, witness.lower()))
        if not marcas:
            return 'desmentida', 'se le llama abreviación y no tiene marca'
        near = [m for m in marcas
                 if 0 <= startup - _count(raw, m.start,
                                            _EDITION.get(witness,
                                                         witness.lower())) <= 3]
        if not near:
            return ('no concluyente' if not firm else 'desmentida'), \
                'la marca no está donde empieza el silencio'
        return 'confirmada', ''
    return 'confirmada', ''


_COUNTS: dict = {}


def _count(raw: str, cut: int, edicion: str = None) -> int:
    """Cached `_count_of` (2026-11-01): formerly renormalized the page
    opening for every mark of every note; eight of ten calls repeated."""
    k = (raw, cut, edicion, pn.SIGNS, pn.APOSTROPHE_BY_SITE)
    ya = _COUNTS.get(k)
    if ya is None:
        if len(_COUNTS) > 20000:
            _COUNTS.clear()
        ya = _COUNTS[k] = _count_of(raw, cut, edicion)
    return ya


def _count_of(raw: str, cut: int, edicion: str = None) -> int:
    """WINDOW words preceding this raw-text position.

    **Window words, not raw words** (phase 4, `PLAN-revisor-robusto.md`,
    2026-10-06): the window is `_words(pn.normalize(crudo))`, with
    `arranque` in its coordinates; `_words(crudo[:corte])` instead counts
    UNNORMALIZED text. Measured abbreviation marks in four units were
    displaced in **100 % of cases** —even one per thousand would matter—;
    checking for nearby marks compared two coordinate systems, deciding
    arbitrarily. `edicion` normalizes the prefix like the full text.
    """
    if edicion:
        return len(_words(pn.normalize(raw[:cut], edicion)))
    return len(_words(raw[:cut]))          # without edition, use the previous count


# ---------------------------------------------------------------------- citations
def _citations(record: dict) -> dict:
    """Does the record's declared locus exist for each edition?

    The cheapest check catches coordinate drift: a table may cite a file
    no longer having those lines, or a nonexistent page. It checks location
    existence, not text.
    """
    from foureditions.sources import bjt as bjt
    from foureditions.sources import ke as ke
    from foureditions.sources import pts as pts
    from foureditions.sources import se as se
    from foureditions.sources import vri as vri
    loci = record.get('loci') or {}
    out = {}
    for ed, l in loci.items():
        try:
            if ed == 'vri':
                p = vri.paragraph(l['fichero'], l['paranumeros'][0])
                out[ed] = bool(p and p.crudo.strip())
            elif ed in ('se', 'ke'):
                t = (se if ed == 'se' else ke).at(f"{l['fichero']}:{l['lineas']}")
                out[ed] = bool(t and t.strip())
            elif ed == 'pts':
                r = pts.parse_ref((l.get('cita') or '').split(' – ')[0])
                out[ed] = bool(r.resolvable and pts.page(r.book_no, r.page_no))
            elif ed == 'bjt':
                out[ed] = bjt.page(l['fichero'], l['pagina']) is not None
        except Exception as ex:                                # noqa: BLE001
            out[ed] = f'{type(ex).__name__}: {ex}'
    return out


# ------------------------------------------------------------------ report
def review(record: dict, minimum: int = MINIMUM, weight: str = None,
           windows: dict = None, coloca: bool = None) -> dict:
    """Full report: citations, per-note verdicts and counts.

    `ventanas` is an **explicit measurement entry point**: passing
    `{edition: [words]}` makes the reviewer inspect THAT text instead of
    reading sources. Used for fabricated ground truth (`medir_colocacion.py`),
    where witnesses have truth known by construction; normal behavior is
    unchanged without the argument. Injection supplies no raw text
    —abbreviation marks belong to each edition's raw text—; the silence
    judge reports this rather than condemning unseen evidence.
    """
    if windows is None:
        words, crudos, failures = _windows(record)
    else:
        words, crudos, failures = windows, {}, {}
    if coloca is None:
        coloca = PLACE
    forced, cuts = ((None, {}) if not coloca else _place_record(
        record.get('notas') or [],
        base=[str(p) for p in (record.get('lema_base') or [])], words=words))
    # Prepare once per witness for the entire unit: neither its window nor
    # abbreviation marks change within the unit.
    preparadas = {ed: _prepare(v) for ed, v in words.items()}
    marcas_de = {}
    for ed, raw in crudos.items():
        try:
            marcas_de[ed] = peyyala.marks(raw, ed)
        except ValueError:
            continue                      # edition unknown to `peyyala`
    base = [str(p) for p in (record.get('lema_base') or [])]
    notes, counts = [], {'confirmada': 0, 'desmentida': 0, 'no concluyente': 0}
    for note in (record.get('notas') or []):
        if note.get('remite'):
            continue                    # refers elsewhere: no new claim
        vs = _review_note(note, base, words, crudos, minimum, weight, forced,
                          failures, preparadas, marcas_de)
        for v in vs:
            counts[v.verdict] = counts.get(v.verdict, 0) + 1
        notes.append({'clave': note.get('clave'), 'id': note.get('id'),
                      'n': note.get('n'), 'ancla': note.get('ancla'),
                      'ancla_cotejo': note.get('lema'),
                      'veredictos': [vars(v) for v in vs]})
    total = sum(counts.values())
    # **Numerical unit confidence** (phase 3): verdicts supported by firm
    # locations, weak locations, no location, and locations chosen by
    # the chain. Without this, a report with half weak locations looks
    # identical to one with all firm locations.
    confidence = {'firmes': 0, 'flojos': 0, 'sin_sitio': 0, 'de_la_cadena': 0}
    for n in notes:
        for v in n['veredictos']:
            if v['lugar'] is None:
                confidence['sin_sitio'] += 1
            elif v['firmeza'] is not None and v['firmeza'] >= FIRM:
                confidence['firmes'] += 1
            else:
                confidence['flojos'] += 1
            if v['origen'] == 'cadena':
                confidence['de_la_cadena'] += 1
    return {'unidad': record.get('unidad'), 'base': record.get('base'),
            'citas': _citations(record), 'cuentas': counts,
            # **Report the chain**: placed locations and required segment splits.
            # Without this, a failed chain is indistinguishable from an
            # unnecessary one.
            'confianza': confidence,
            # Why witness text is missing: reading failure does not mean
            # an edition lacks a locus.
            'fallos': failures,
            'cadena': {'encendida': bool(coloca),
                       'sitios': len(forced or {}), 'cortes': cuts or {},
                       'por_testigo': {e: sum(1 for (_c, x) in (forced or {})
                                              if x == e)
                                       for e in (cuts or {})}},
            'peso': weight or WEIGHT,
            'peso_de_verdad': 'canon (idf)' if (weight or WEIGHT) != 'local'
            and _idf_table() is not None else 'ventana (local)',
            'afirmaciones': total,
            'desmentidas': [n for n in notes
                            if any(v['veredicto'] == 'desmentida'
                                   for v in n['veredictos'])],
            'notas': notes}


def vars(v: Verdict) -> dict:                # noqa: A001  (short name)
    return {'testigo': v.witness, 'clase': v.clase, 'afirmado': v.claimed,
            'etiqueta': v.label, 'lugar': v.place, 'firmeza': v.firmness,
            'origen': v.origin, 'veredicto': v.verdict, 'detalle': v.detail}


def informe(r: dict) -> str:
    """Report in prose, suitable for reading or pasting into a document."""
    c = r['cuentas']
    total = r['afirmaciones'] or 1
    out = [f"# Revisión · {r['unidad']}", '',
           f"Afirmaciones revisadas: **{r['afirmaciones']}** — "
           f"confirmadas {c.get('confirmada', 0)} "
           f"({c.get('confirmada', 0) / total:.0%}), "
           f"desmentidas {c.get('desmentida', 0)} "
           f"({c.get('desmentida', 0) / total:.0%}), "
           f"no concluyentes {c.get('no concluyente', 0)} "
           f"({c.get('no concluyente', 0) / total:.0%}).", '',
           '## Los locus', '']
    for ed, ok in (r['citas'] or {}).items():
        out.append(f'- {ed}: {"vivo" if ok is True else ok}')
    cf = r.get('confianza')
    if cf:
        out += ['', '## En qué se apoya', '',
                f"- sitios firmes (≥{FIRM} coincidencias): **{cf['firmes']}** · "
                f"flojos: **{cf['flojos']}** · sin sitio: **{cf['sin_sitio']}**",
                f"- sitios puestos por la cadena: **{cf['de_la_cadena']}**"]
    if r['desmentidas']:
        out += ['', '## Desmentidas', '']
        for n in r['desmentidas']:
            for v in n['veredictos']:
                if v['veredicto'] != 'desmentida':
                    continue
                qué = v['afirmado'] or v['etiqueta']
                out.append(f"- **[{n['clave']}] {n['ancla']}** — "
                           f"{v['testigo']} {v['clase']} {qué!r}: {v['detalle']}")
    return '\n'.join(out) + '\n'


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip())
        return 2
    path = argv[0]
    record = json.load(open(path))
    r = review(record)
    if '--json' in argv:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print(informe(r))
    if '--report' in argv:
        target = argv[argv.index('--report') + 1]
        with open(target, 'w') as fh:
            fh.write(informe(r))
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
