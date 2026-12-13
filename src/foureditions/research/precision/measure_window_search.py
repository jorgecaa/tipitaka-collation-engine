#!/usr/bin/env python3
"""measure_window_search — a reading found by searching the witness's text, not by aligning it.

    PYTHONPATH=src python3 -m foureditions.research.precision.measure_window_search \
        [--population unreliable|undemonstrated|both] [--limit N] [--processes 3]

Jorge, 2026-12-10: «un nuevo método de verificación podría ser buscar la palabra en el texto
directamente, abrir una ventana ahí y luego comparar»; «combinar con wrong repetition sería una
gran idea»; measured over both populations. **It measures; it writes no XML and changes no
verdict.**

For each case (an edition, a note, a reading or an omission):

1. **Search.** In the letters of the witness's whole unit span (`collate.texts`, the text the
   collation reads), every occurrence of the note's form with its VRI neighbours —«previous +
   reading + next»; for an omission «previous + next»— and of the base's form, «previous +
   lemma + next». No alignment is used.
2. **Window.** Around each occurrence, `WINDOW` words on each side of the witness, compared
   with the same stretch of the VRI around the lemma (`rapidfuzz.fuzz.ratio` over their letters).
3. **Which repetition.** If the base's form is also in the span and its best window resembles
   the VRI at least as much as the note's best window, the note's form belongs to another
   repetition: at this site the witness reads as the VRI (`other-repetition`). Where the window
   finds the note's form, `repetition.wrong_repetition` —the check the verifier already applies
   when two routes agree— is asked too, over the same span (column `wrong_repetition`).

**Reading at the site** (Jorge, 2026-12-10: «hay que robustecer un poco el algoritmo, para que sea
capaz de detectar la lectura correcta. quizás puedas obtener información desde la alineación»;
the analysis of the first trial found the exact search too rigid: a neighbour spelt otherwise
(`sāriputta`/`sārīputta`), a note's reading that takes in its neighbour, words joined or divided
otherwise (`ganthācevaganthaniyāca`), omissions whose word is there, joined):

1. **Situate.** The alignment's own address of the reading (`at` in the XML: sheet and word, as
   `collate.texts(…, sheets=…)` numbers them); else the address of the nearest note of the unit
   for the same edition, moved by the VRI words between them; else the whole span.
2. **Anchor with tolerance**, by letters and without spaces: the `CONTEXT_WORDS` VRI words before
   the lemma are matched in the witness near the site (`rapidfuzz.fuzz.partial_ratio_alignment`),
   then the words after it, a little further on. Both must score ≥ `ANCHOR_MIN`; a neighbour
   note further than `HINT_REACH` VRI words is no hint, and where the site's region does not
   anchor, the whole span is tried.
3. **Read** what the witness has there: the VRI's «context + lemma + context» is aligned letter
   by letter with the witness from one anchor to the other (`Levenshtein.opcodes`), and the
   lemma's edges are carried across. That is the witness's reading here.
4. **Classify** (`site_verdict`): `abbreviates` (a `…pe…` at the site), `reads-note` (the note's form, also when it takes in a
   neighbour or is a partial form `-x-`; for an omission, nothing), `reads-base` (the VRI's
   letters: the note is a division or a false omission), `like-note` / `like-base` (similarity ≥ `LIKE_MIN`,
   nearer the one than the other; for an omission, any letters like the lemma's: the word is there), `other` (something else; `site_letters` and
   `witness_text` say what), `unanchored`.

The search verdict of the first version stays, as `verdict`, for comparison.

Verdicts: `confirms` (the note's form is there, its window ≥ `THRESHOLD`, and it is not another
repetition), `other-repetition`, `distant` (found, but no window like the VRI's), `absent` (not in
the span), `no-text` (the edition has no text for the unit), `out` (an addition, an abbreviated
lemma, or no VRI neighbours). The TSV keeps every score, so other thresholds can be read from it.

Outputs, in `research/precision/`: `window_search.tsv` (one row per case) and
`window_search_summary.json`.

Populations:
- `unreliable`: every `<rdg unreliable="true">` of Sᵉ and Kᵉ in the published XML (set aside by
  the collation, put in the note as unreliable since 2026-12-10);
- `undemonstrated`: `informes/no-demostradas.json`, the claims the verification rounds could not
  demonstrate by two of their three routes, with the reason they give.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, output_path

import argparse
import bisect
from bisect import bisect_right
import collections
import html
import json
import os
import re
import sys

ROOT = workspace_root()
WINDOW = 8
THRESHOLD = 0.6
CONTEXT_WORDS = 4         # VRI words on each side that anchor the site
ANCHOR_MIN = 75           # `partial_ratio` (0-100) an anchor must reach
REGION = 300              # letters searched on each side of the site
#: VRI marks of abbreviation (`saṅkhittaṃ` in the Paṭṭhāna): no word of the text to look for
VRI_MARKS = {'saṃkhittaṃ', 'pe'}
LIKE_MIN = 0.75           # similarity (0-1) for `like-note` / `like-base`
HINT_REACH = 60           # a neighbour note further than this (VRI words) is no hint
_PE = re.compile(r'(?:…|\.)\s*pe\s*(?:…|\.)|^pe$', re.I)
#: an abbreviation among words read together: also Eᵉ's `-- pe`, glued to the next word
#: (`vītadoso -- pesacchikātabbaṃ`, Kv I.10)
_PE_RUN = re.compile(r'(?:…|\.)\s*pe\s*(?:…|\.)|(?:^|\s)pe(?:\s|$)|-{2,}\s*pe', re.I)


def _has_pe(ws) -> bool:
    return bool(_PE_RUN.search(' '.join(ws)))
THRESHOLDS = (0.5, 0.6, 0.7, 0.8)
EDITION_KEY = {'Ce': 'bjt', 'Ee': 'pts', 'Se': 'se', 'Ke': 'ke', 'Ms': 'ms'}
OUT_TSV = os.path.join(ROOT, 'research', 'precision', 'window_search.tsv')
OUT_JSON = os.path.join(ROOT, 'research', 'precision', 'window_search_summary.json')
_NOTE = re.compile(r'<note type="collation" ([^>]*)>(.*?)</note>', re.S)
_UNIT = re.compile(r'<note type="collation-unit" status="collated" unit="([^"]*)"')
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')
_RDG = re.compile(r'<rdg ([^>]*)/>')
_APP = re.compile(r'<app ([^>]*)>')


# ──────────────────────────────────────────────────────────── populations
def _unreliable_cases(xml_dir: str) -> list:
    out = []
    for name in sorted(os.listdir(xml_dir)):
        if not name.endswith('.mul.xml'):
            continue
        raw = open(os.path.join(xml_dir, name), encoding='utf-16').read()
        units = [(m.start(), html.unescape(m.group(1))) for m in _UNIT.finditer(raw)]
        starts = [s for s, _ in units]
        for m in _NOTE.finditer(raw):
            if 'unreliable="true"' not in m.group(2):
                continue
            i = bisect.bisect_right(starts, m.start()) - 1
            if i < 0:
                continue
            a = dict(_ATTR.findall(m.group(1)))
            app = _APP.search(m.group(2))
            lemma = html.unescape(dict(_ATTR.findall(app.group(1))).get('lemma', '')) if app else ''
            for r in _RDG.finditer(m.group(2)):
                ra = dict(_ATTR.findall(r.group(1)))
                if ra.get('unreliable') != 'true' or ra.get('wit') not in ('Se', 'Ke'):
                    continue
                silent = ra.get('silence')
                out.append({'population': 'unreliable', 'file': name[:-len('.mul.xml')],
                            'unit': units[i][1], 'n': int(a.get('n', 0)), 'ed': ra['wit'],
                            'kind': 'omisión' if silent in ('absent', 'omits') else
                                    ('abbreviates' if silent else 'lectura'),
                            'reading': html.unescape(ra.get('reading', '')), 'lemma': lemma,
                            'why': 'unreliable' + (' with address' if ra.get('at') else ''),
                            'at': ra.get('at', '')})
    return out


def _addresses(xml_dir: str) -> tuple:
    """`{(file, unit): [(n, wit, at)]}` of every reading with an address, and `{(file, unit, n):
    lemma}`, from the XML."""
    at, lemmas = collections.defaultdict(list), {}
    for name in sorted(os.listdir(xml_dir)):
        if not name.endswith('.mul.xml'):
            continue
        f = name[:-len('.mul.xml')]
        raw = open(os.path.join(xml_dir, name), encoding='utf-16').read()
        units = [(m.start(), html.unescape(m.group(1))) for m in _UNIT.finditer(raw)]
        starts = [s for s, _ in units]
        for m in _NOTE.finditer(raw):
            i = bisect.bisect_right(starts, m.start()) - 1
            if i < 0:
                continue
            n = int(dict(_ATTR.findall(m.group(1))).get('n', 0))
            app = _APP.search(m.group(2))
            if app:
                lemmas[(f, units[i][1], n)] = html.unescape(
                    dict(_ATTR.findall(app.group(1))).get('lemma', ''))
            for r in _RDG.finditer(m.group(2)):
                ra = dict(_ATTR.findall(r.group(1)))
                if ra.get('at'):
                    for w in ra.get('wit', '').split():
                        at[(f, units[i][1])].append((n, w, ra['at']))
    return at, lemmas


def _undemonstrated_cases(path: str, claims_by: dict) -> list:
    out = []
    data = json.load(open(path, encoding='utf-8'))
    for unit, entries in data.items():
        for key, why in entries.items():
            n, _, ed, _ = (key.split('|') + ['', '', '', ''])[:4]
            if not n.isdigit():
                continue
            for p in claims_by.get((unit, int(n), ed), ()):
                out.append({'population': 'undemonstrated', 'file': p['archivo'], 'unit': unit,
                            'n': int(n), 'ed': ed, 'kind': p['clase'],
                            'reading': p.get('lectura') or '', 'lemma': '', 'why': why})
                break
    return out


# ──────────────────────────────────────────────────────────── the method
#: how far from the lemma a neighbour is looked for: the VRI interleaves enumeration marks
#: (`ka`, `kha`) the editions do not print, so the neighbour is the nearest VRI word the
#: witness's span has as a word
NEIGHBOUR_REACH = 3


def _lemma_span(W: list, wi: int, lemma: str, L) -> int | None:
    """How many file words before `wi` the lemma covers, by letters: the words of the
    `<app>` lemma read backwards, a file word that is not part of it (`ka`) skipped."""
    target = L(lemma.replace(' ', ''))
    if not target:
        return None
    got, j = '', wi
    while j > 0 and len(got) < len(target) and wi - j < len(lemma.split()) + 4:
        j -= 1
        w = L(W[j])
        if target.endswith(w + got):
            got = w + got
        elif got:
            continue                         # a mark inside the lemma
        else:
            return None
    return wi - j if got == target else None


def _neighbour(W: list, idx, vocab: set, L) -> str | None:
    for j in idx:
        w = L(W[j])
        if w and w in vocab:
            return w
    return None


def _occurrences(chain: str, needle: str) -> list:
    return [m.start() for m in re.finditer('(?=' + re.escape(needle) + ')', chain)] if needle else []


def _best(chain, offsets, tl, needle, bwin):
    """The best window score of `needle` in the witness, and its word index."""
    from rapidfuzz import fuzz
    best, at = -1.0, None
    for o in _occurrences(chain, needle):
        j = bisect.bisect_right(offsets, o) - 1
        win = ''.join(tl[max(0, j - WINDOW):j + WINDOW + 3])
        s = fuzz.ratio(win, bwin) / 100
        if s > best:
            best, at = s, j
    return best, at


def judge_case(c: dict, p: dict, text: str) -> dict:
    from foureditions.verification import verify as ve
    row = {**c, 'verdict': '', 'note_hits': 0, 'base_hits': 0, 'note_score': '', 'base_score': '',
           'wrong_repetition': ''}
    if p is None:
        row['verdict'] = 'out'
        row['detail'] = 'no claim of this note to give the VRI site'
        return row
    if not text:
        row['verdict'] = 'no-text'
        return row
    if c['kind'] not in ('lectura', 'omisión') or '…' in (c.get('lemma') or ''):
        row['verdict'] = 'out'
        row['detail'] = c['kind']
        return row
    W, wi = p['_W'], p['_wi']
    L = ve.letters
    tw = text.split()
    tl = [L(w) for w in tw]
    vocab = set(tl)
    k = _lemma_span(W, wi, c.get('lemma') or '', L)
    if k is None:
        k = ve._lemma(p['texto'], p['clase'], p['_antes'])
    lemma = L(''.join(W[wi - k:wi])) if k else ''
    prev = _neighbour(W, range(wi - k - 1, max(-1, wi - k - 1 - NEIGHBOUR_REACH), -1), vocab, L)
    nxt = _neighbour(W, range(wi, min(len(W), wi + NEIGHBOUR_REACH)), vocab, L)
    if k < 1 or prev is None or nxt is None:
        row['verdict'] = 'out'
        row['detail'] = 'no VRI neighbours in the witness'
        return row
    reading = L(c['reading'])
    if c['kind'] == 'lectura' and (not reading or reading == lemma):
        row['verdict'] = 'out'
        row['detail'] = 'no difference from the base'
        return row
    note_needle = prev + (reading if c['kind'] == 'lectura' else '') + nxt
    base_needle = prev + lemma + nxt
    bwin = ''.join(L(w) for w in W[max(0, wi - k - WINDOW):wi + WINDOW])
    offsets, n = [], 0
    for w in tl:
        offsets.append(n)
        n += len(w)
    chain = ''.join(tl)
    row['note_hits'] = len(_occurrences(chain, note_needle))
    row['base_hits'] = len(_occurrences(chain, base_needle))
    ns, _ = _best(chain, offsets, tl, note_needle, bwin)
    bs, _ = _best(chain, offsets, tl, base_needle, bwin)
    row['note_score'] = round(ns, 3) if ns >= 0 else ''
    row['base_score'] = round(bs, 3) if bs >= 0 else ''
    if ns < 0:
        row['verdict'] = 'absent'
    elif bs >= 0 and bs >= ns:
        row['verdict'] = 'other-repetition'
    elif ns >= THRESHOLD:
        row['verdict'] = 'confirms'
    else:
        row['verdict'] = 'distant'
    if ns >= 0 and row['base_hits']:
        try:
            from foureditions.verification import repetition
            q = ve.Claim({**p, 'clase': c['kind'], 'edicion': c['ed']})
            lo, hi, _ = ve._span_idx(q)
            row['wrong_repetition'] = bool(repetition.wrong_repetition(
                q, chain, W, lo, hi, k, reading))
        except Exception as error:          # recorded, not hidden
            row['wrong_repetition'] = f'error: {type(error).__name__}'
    return row


# ──────────────────────────────────────────────────────────── the reading at the site
def _parse_at(at: str):
    """`17:269#60`, `17:269#60-62`, `a#1..b#2` → (ref, ordinal) of the first word."""
    first = at.split('..')[0]
    ref, _, o = first.rpartition('#')
    o = o.split('-')[0]
    return (ref, int(o)) if ref and o.isdigit() else None


def sheet_words(sheets: dict, key: str):
    """The witness's words as its addresses count them, and each sheet's offset."""
    from foureditions.alignment import collate as co
    pieces = co._address_sheets(sheets, key) or ()
    words, offset = [], {}
    for ref, text in pieces:
        if ref not in offset:
            offset[ref] = len(words)
        words.extend(text.split())
    return words, offset


def _letters_index(words: list, L):
    """The witness letters without spaces, and the first letter of each word."""
    starts, parts, n = [], [], 0
    for w in words:
        x = L(w)
        starts.append(n)
        parts.append(x)
        n += len(x)
    return ''.join(parts), starts


def site_ok(site, words) -> bool:
    return site is not None and 0 <= site < len(words)


def _mapped(src: str, dest: str, s0: int, s1: int) -> tuple:
    """Where the span `src[s0:s1]` falls in `dest`, by a letter alignment of the two
    (`Levenshtein.opcodes`). Letters the witness adds at an edge of the span stay outside it:
    an omission is read as nothing, not as the neighbour's extra letters."""
    from rapidfuzz.distance import Levenshtein
    ops = Levenshtein.opcodes(src, dest)
    start = end = None
    for tag, i1, i2, j1, j2 in ops:
        if start is None:
            if tag == 'insert' and i1 == s0:
                start = j2
            elif i1 <= s0 < i2 or (i1 == i2 == s0):
                start = j1 + (min(s0 - i1, j2 - j1) if tag in ('equal', 'replace') else 0)
        if tag == 'insert' and i1 == s1:
            end = j1 if end is None else end
        elif i1 < s1 <= i2:
            end = j1 + (min(s1 - i1, j2 - j1) if tag in ('equal', 'replace') else 0)
    if start is None:
        start = len(dest)
    if end is None or end < start:
        end = start
    return start, end


def _one_anchor(out: dict, regions: list, lc: str, rc: str, lem: str, note: str) -> dict:
    """Only one side anchors: the letters right after the left anchor, or right before the
    right one, are compared with the note and the lemma; nothing more is read."""
    from rapidfuzz import fuzz
    for lo, region in regions:
        a = fuzz.partial_ratio_alignment(lc, region) if lc else None
        if a and a.score >= ANCHOR_MIN:
            after = region[a.dest_end:]
            if note and after.startswith(note):
                v = 'reads-note'
            elif lem and after.startswith(lem):
                v = 'reads-base'
            elif not note and rc and after.startswith(rc[:len(lem) or 8]):
                v = 'reads-note'          # an omission: the right context follows at once
            else:
                continue
            out.update(site_verdict=v, site_from=out['site_from'] + '; left anchor only')
            return out
        b = fuzz.partial_ratio_alignment(rc, region) if rc else None
        if b and b.score >= ANCHOR_MIN:
            before = region[:b.dest_start]
            if note and before.endswith(note):
                v = 'reads-note'
            elif lem and before.endswith(lem):
                v = 'reads-base'
            else:
                continue
            out.update(site_verdict=v, site_from=out['site_from'] + '; right anchor only')
            return out
    out['site_verdict'] = 'unanchored'
    return out


def site_reading(c: dict, p: dict, words: list, offset: dict, hints: list) -> dict:
    """Where the witness's site is and what it reads there (see «Reading at the site»)."""
    from rapidfuzz import fuzz
    from rapidfuzz.distance import Levenshtein
    from foureditions.verification import verify as ve
    out = {'site_verdict': '', 'site_from': '', 'site_letters': '', 'witness_text': '',
           'anchor_scores': ''}
    if p is None or not words or c['kind'] not in ('lectura', 'omisión') \
            or '…' in (c.get('lemma') or '') \
            or set(ve.letters(w) for w in (c.get('lemma') or '').split()) & VRI_MARKS:
        out['site_verdict'] = 'out'
        return out
    L = ve.letters
    W, wi = p['_W'], p['_wi']
    k = _lemma_span(W, wi, c.get('lemma') or '', L) or \
        ve._lemma(p['texto'], p['clase'], p['_antes'])
    if not k:
        out['site_verdict'] = 'out'
        return out
    lc = ''.join(L(w) for w in W[max(0, wi - k - CONTEXT_WORDS):wi - k])
    lem = L(''.join(W[wi - k:wi]))
    rc = ''.join(L(w) for w in W[wi:wi + CONTEXT_WORDS])
    note = L(c['reading']) if c['kind'] == 'lectura' else ''
    partial = c['kind'] == 'lectura' and (c['reading'].startswith('-') or c['reading'].endswith('-'))
    note = note.strip('-')
    chain, starts = _letters_index(words, L)
    site = None
    own = c.get('at') and _parse_at(c['at'])
    if own and own[0] in offset:
        site, out['site_from'] = offset[own[0]] + own[1] - 1, 'own address'
    elif hints:
        wi_ref, (ref, o) = min(hints, key=lambda h: abs(h[0] - wi))
        if ref in offset and abs(wi - k - wi_ref) <= HINT_REACH:
            site = offset[ref] + o - 1 + (wi - k - wi_ref)
            out['site_from'] = f'neighbour note ({wi - k - wi_ref:+d} VRI words)'
    regions = []
    if site is not None and 0 <= site < len(words):
        centre = starts[site]
        lo = max(0, centre - REGION)
        regions.append((lo, chain[lo:centre + len(lem) + REGION]))
    if not regions or len(chain) > 2 * REGION:
        regions.append((0, chain))              # the whole span, if the site's region fails
    if not site_ok(site, words):
        out['site_from'] = 'whole span'
    if not lc or not rc:
        out['site_verdict'] = 'unanchored'
        return out
    got = None
    for lo, region in regions:
        a = fuzz.partial_ratio_alignment(lc, region)
        e = a.dest_end
        tail = region[e:e + len(lem) + len(note) + len(rc) + 60]
        b = fuzz.partial_ratio_alignment(rc, tail)
        out['anchor_scores'] = f'{a.score:.0f}/{b.score:.0f}'
        if a.score >= ANCHOR_MIN and b.score >= ANCHOR_MIN:
            got = (lo, region, a, e, b)
            if lo == 0 and len(regions) > 1:
                out['site_from'] += '; anchored in the whole span'
            break
    if got is None:
        return _one_anchor(out, regions, lc, rc, lem, note)
    lo, region, a, e, b = got
    # the exact edges: VRI «context + lemma + context» aligned letter by letter with the
    # witness from the start of the left anchor to the end of the right one
    seg_lo, seg_hi = a.dest_start, e + b.dest_end
    seg = region[seg_lo:seg_hi]
    src = lc + lem + rc
    x0, x1 = _mapped(src, seg, len(lc), len(lc) + len(lem))
    x = seg[x0:x1]
    out['site_letters'] = x
    ab, ae = lo + seg_lo + x0, lo + seg_lo + x1
    i0 = max(0, bisect_right(starts, ab) - 1)
    i1 = bisect_right(starts, max(ab, ae - 1))
    inside = [w for j, w in enumerate(words) if ab <= starts[j] <= ae and j < len(words)] \
        if ae - ab < 400 else []
    out['witness_text'] = ' '.join(words[max(0, i0 - 1):i1 + 1])
    around = seg[max(0, x0 - len(note)):x1 + len(note)]
    if _has_pe(inside):
        v = 'abbreviates'
    elif x == note or (note and (seg[x0:x0 + len(note)] == note or seg[max(0, x1 - len(note)):x1] == note
                                 or (partial and note in around))):
        v = 'reads-note'
    elif x == lem:
        v = 'reads-base'
    else:
        # nearness in proportion to length (`Levenshtein.normalized_similarity`); for an
        # omission the note has no letters, so letters like the lemma's mean the word is there
        sn = Levenshtein.normalized_similarity(x, note) if note else 0.0
        sb = Levenshtein.normalized_similarity(x, lem)
        if c['kind'] == 'omisión' and (sb >= LIKE_MIN or (lem and lem in x)):
            v = 'like-base'
        elif sn >= LIKE_MIN and sn > sb:
            v = 'like-note'
        elif sb >= LIKE_MIN and sb > sn:
            v = 'like-base'
        else:
            v = 'other'
    out['site_verdict'] = v
    return out


# ──────────────────────────────────────────────────────────── omissions
#: Omissions are judged apart (Jorge, 2026-12-10: «las omisiones, por su naturaleza, deberían
#: tener un algoritmo aparte … cuando uno busca una lectura, una busca algo, cuando buscas
#: omisiones, no»). Nothing is looked for: what is tested is whether the lemma's two VRI
#: neighbours stand together in the witness. The steps:
#:
#: 1. **Bracket.** An omission has no address of its own; the witness is searched between the
#:    addresses of the nearest notes of the same edition before and after it in the VRI
#:    (`OMISSION_MARGIN` words beyond each), else from the one there is; where nothing anchors
#:    there, the whole span is tried (Jorge, 2026-12-10: the four corrections after the Kᵉ
#:    analysis: 188 unanchored Kᵉ omissions had both neighbours outside the bracket).
#: 2. **Anchor each side on its own, uniquely.** The VRI words before the lemma and those after
#:    (`OMISSION_CONTEXTS`, from 4 words); a context that matches about as well elsewhere
#:    (within `AMBIGUITY` points) grows; still not unique: `ambiguous`. A neighbour the witness
#:    lacks is skipped: the context starts `OMISSION_SKIPS` words further off (the Apadāna
#:    refrain: Kᵉ has no `kataṃ buddhassa` before `sāsanaṃ`); the skipped words enter both
#:    hypotheses below, so they do not tip the comparison.
#: 3. **Pair the anchors**: both unique and in order, close enough; else the other side is
#:    looked for next to the unique one.
#: 4. **Compare two hypotheses** on the stretch between the anchors: «left + skipped + right»
#:    (nothing where the lemma was) and «left + skipped + lemma + skipped + right», by letter
#:    distance. Nearer the second → the word is there: `has-base` (its letters) or
#:    `has-like-base` (another form); no omission. Otherwise the letters at the junction
#:    (`Levenshtein.opcodes`) are the gap: none or one (sandhi), and the witness reads the
#:    neighbours as the VRI does but for `OMIT_TOLERANCE` of their letters (at least 2; skipped
#:    neighbours optional) → `omits` (the omission holds: the neighbours stand together);
#:    else → `has-other` (another word there; `site_letters` gives it). A `…pe…` at the
#:    junction (within `PE_NEAR` letters) → `abbreviates`: the witness abbreviates the passage.
OMISSION_CONTEXTS = (4, 6, 9, 13)
OMISSION_MARGIN = 15
AMBIGUITY = 2
SANDHI_GAP = 1
OMISSION_SKIPS = (0, 1, 2, 3, 5, 8, 12)
PE_NEAR = 10
OMIT_TOLERANCE = 0.15    # share of the neighbours' letters the witness may read otherwise
JUNCTION_SLACK = 2       # letters from the junction an insert may stand and be the gap


def _bracket(wi0: int, wi1: int, hints: list, offset: dict, n: int) -> tuple:
    """Witness word range (from, to) to search for an omission at VRI words [wi0, wi1)."""
    before = [(w, pa) for w, pa in hints if w < wi0 and pa[0] in offset]
    after = [(w, pa) for w, pa in hints if w >= wi1 and pa[0] in offset]
    idx = lambda pa: offset[pa[0]] + pa[1] - 1
    lo = hi = None
    if before:
        w, pa = max(before, key=lambda h: h[0])
        lo = idx(pa) - OMISSION_MARGIN
    if after:
        w, pa = min(after, key=lambda h: h[0])
        hi = idx(pa) + OMISSION_MARGIN
    if lo is None and hi is not None:
        lo = hi - (min(after)[0] - wi0) - 3 * OMISSION_MARGIN
    if hi is None and lo is not None:
        hi = lo + (wi1 - max(before)[0]) + 3 * OMISSION_MARGIN
    if lo is None or hi is None or hi <= lo:
        return 0, n, 'whole span'
    return max(0, lo), min(n, hi), 'between notes' if before and after else 'one note'


def _second_best(needle: str, region: str, a) -> float:
    """The best score of `needle` in `region` outside the span `a` found."""
    from rapidfuzz import fuzz
    masked = region[:a.dest_start] + '\x00' * (a.dest_end - a.dest_start) + region[a.dest_end:]
    return fuzz.partial_ratio_alignment(needle, masked).score


def _junction_gap(left: str, right: str, seg: str, reach: int) -> tuple:
    """The letters `seg` has between `left` and `right` aligned as one string, and where they
    are in `seg`: what the witness inserts at the junction (within `reach` letters of it) and
    a replacement that straddles it. A change inside a neighbour (`anissaṭṭhā` for `anissaṭā`,
    `vohāroti` for `vohāro`) is not a gap: it was counted as one in 12 of the 40 undemonstrated
    omissions that did not hold (Jorge, 2026-12-10)."""
    from rapidfuzz.distance import Levenshtein
    j = len(left)
    gap, start, end = [], None, None
    for tag, i1, i2, j1, j2 in Levenshtein.opcodes(left + right, seg):
        if tag == 'equal' or j1 == j2:
            continue
        at_junction = (tag == 'insert' and abs(i1 - j) <= reach) or \
                      (tag == 'replace' and i1 < j < i2)
        if not at_junction:
            continue
        gap.append(seg[j1:j2])
        start = j1 if start is None else start
        end = j2
    return ''.join(gap), start, end


def _context(W, wi, k, side, skip, n, L):
    """(context letters, skipped letters) on `side` of the lemma W[wi-k:wi]."""
    if side == 'left':
        a = max(0, wi - k - skip)
        return ''.join(L(w) for w in W[max(0, a - n):a]), ''.join(L(w) for w in W[a:wi - k])
    b = min(len(W), wi + skip)
    return ''.join(L(w) for w in W[b:b + n]), ''.join(L(w) for w in W[wi:b])


def _find_side(W, wi, k, side, region, L, skips=OMISSION_SKIPS):
    """The first skip at which `side`'s context anchors in `region`, grown until unique.
    → {'a', 'unique', 'ctx', 'skipped', 'skip'} or None."""
    from rapidfuzz import fuzz
    for skip in skips:
        found = None
        for n in OMISSION_CONTEXTS:
            ctx, skipped = _context(W, wi, k, side, skip, n, L)
            if not ctx:
                break
            a = fuzz.partial_ratio_alignment(ctx, region)
            if a.score < ANCHOR_MIN:
                break
            edge = (wi - k - skip - n <= 0) if side == 'left' else (wi + skip + n >= len(W))
            unique = _second_best(ctx, region, a) < a.score - AMBIGUITY
            found = {'a': a, 'unique': unique, 'ctx': ctx, 'skipped': skipped, 'skip': skip}
            if unique or edge:
                break
        if found:
            return found
    return None


def _shift(f, by):
    """`f`'s alignment moved by `by` letters (it was found in a slice)."""
    from rapidfuzz.distance import ScoreAlignment
    a = f['a']
    return {**f, 'a': ScoreAlignment(a.score, a.src_start, a.src_end,
                                     a.dest_start + by, a.dest_end + by)}


def _pair(W, wi, k, region, lem, L):
    """Anchor both sides (see «omissions», steps 2-3). → (left, right) found dicts, or a
    verdict string ('ambiguous' | 'unanchored')."""
    left = _find_side(W, wi, k, 'left', region, L)
    right = _find_side(W, wi, k, 'right', region, L)
    reach = lambda l, r: 2 * len(lem) + len(l['skipped'] if l else '') \
        + len(r['skipped'] if r else '') + 60
    if left and right and (left['unique'] or right['unique']) \
            and left['a'].dest_end <= right['a'].dest_start <= left['a'].dest_end + reach(left, right):
        return left, right
    if left and left['unique']:
        e = left['a'].dest_end
        r = _find_side(W, wi, k, 'right', region[e:e + reach(left, None)], L)
        if r:
            return left, _shift(r, e)
    if right and right['unique']:
        h = max(0, right['a'].dest_start - reach(None, right))
        l = _find_side(W, wi, k, 'left', region[h:right['a'].dest_start], L)
        if l:
            return _shift(l, h), right
    return 'ambiguous' if left or right else 'unanchored'


def omission_reading(c: dict, p: dict, words: list, offset: dict, hints: list) -> dict:
    """Does the witness read nothing between the lemma's neighbours? (see «omissions» above)"""
    from rapidfuzz.distance import Levenshtein
    from foureditions.verification import verify as ve
    L = ve.letters
    out = {'site_verdict': '', 'site_from': '', 'site_letters': '', 'witness_text': '',
           'anchor_scores': ''}
    lemma = c.get('lemma') or ''
    if p is None or not words or '…' in lemma \
            or set(L(w) for w in lemma.split()) & VRI_MARKS:
        out['site_verdict'] = 'out'
        return out
    W, wi = p['_W'], p['_wi']
    k = _lemma_span(W, wi, lemma, L) or ve._lemma(p['texto'], p['clase'], p['_antes'])
    if not k:
        out['site_verdict'] = 'out'
        return out
    lem = L(''.join(W[wi - k:wi]))
    w0, w1, how = _bracket(wi - k, wi, hints, offset, len(words))
    tries = [(w0, w1, how)]
    if (w0, w1) != (0, len(words)):
        tries.append((0, len(words), 'whole span'))
    got, verdicts = None, []
    for w0, w1, how in tries:
        chain, starts = _letters_index(words[w0:w1], L)
        if not chain:
            continue
        got = _pair(W, wi, k, chain, lem, L)
        if isinstance(got, tuple):
            out['site_from'] = how if how == tries[0][2] else f'{tries[0][2]} → {how}'
            break
        verdicts.append(got)
        got = None
    if got is None:
        out['site_verdict'] = 'ambiguous' if 'ambiguous' in verdicts else 'unanchored'
        out['site_from'] = ' → '.join(t[2] for t in tries)
        return out
    left, right = got
    out['anchor_scores'] = f"{left['a'].score:.0f}/{right['a'].score:.0f}"
    if left['skip'] or right['skip']:
        out['site_from'] += f"; skipped {left['skip']}/{right['skip']} neighbour words"
    s0, s1 = left['a'].dest_start, right['a'].dest_end
    seg = chain[s0:s1]
    lc, ls, rs, rc = left['ctx'], left['skipped'], right['skipped'], right['ctx']
    # skipped neighbours are optional: the witness may lack them too
    d_omits = min(Levenshtein.distance(lc + ls + rs + rc, seg), Levenshtein.distance(lc + rc, seg))
    d_has = min(Levenshtein.distance(lc + ls + lem + rs + rc, seg),
                Levenshtein.distance(lc + lem + rc, seg))
    gap, g0, g1 = _junction_gap(lc + ls, rs + rc, seg, JUNCTION_SLACK)
    pos = s0 + (g0 if g0 is not None else len(lc + ls))
    i = max(0, bisect_right(starts, pos) - 1)
    j = bisect_right(starts, s0 + (g1 if g1 is not None else len(lc + ls)))
    out['witness_text'] = ' '.join(words[w0 + max(0, i - 2):w0 + j + 2])
    # a `…pe…` at the junction (within `PE_NEAR` letters of the gap), not anywhere between
    # the anchors: in repeated formulas the anchors may stand a few `…pe…` apart
    j0 = s0 + (g0 if g0 is not None else len(lc + ls)) - PE_NEAR
    j1 = s0 + (g1 if g1 is not None else len(lc + ls)) + PE_NEAR
    near = [words[w0 + x] for x in range(len(starts))
            if j0 <= starts[x] <= j1 and left['a'].dest_end - 1 <= starts[x] <= right['a'].dest_start]
    if _has_pe(near):
        v = 'abbreviates'
    elif d_has < d_omits:
        # the witness is nearer «… lemma …»: the word is there
        x0, x1 = _mapped(lc + ls + lem + rs + rc, seg, len(lc + ls), len(lc + ls + lem))
        out['site_letters'] = seg[x0:x1]
        v = 'has-base' if lem in seg[max(0, x0 - 2):x1 + 2] else 'has-like-base'
    else:
        out['site_letters'] = gap
        close = d_omits <= max(2, round(OMIT_TOLERANCE * len(lc + rc)))
        if len(gap) <= SANDHI_GAP and close:
            v = 'omits'
        elif gap and Levenshtein.normalized_similarity(gap, lem) >= LIKE_MIN:
            v = 'has-like-base'          # a tie of the two distances, with the word's letters
        else:
            v = 'has-other'
            if not gap:                  # the witness reads otherwise around the junction
                out['site_letters'] = seg[len(lc):max(len(lc), len(seg) - len(rc))]
    out['site_verdict'] = v
    return out


# ──────────────────────────────────────────────────────────── running
_CLAIMS = {}
_AT, _LEMMAS = {}, {}


def _unit_rows(job):
    """All the cases of one unit: the witness texts are read once."""
    from foureditions.apparatus import collated as cl
    from foureditions.alignment import collate as co
    file, unit, cases = job
    us = cl.units_of(file)
    i = next((j for j, u in enumerate(us) if u['id'] == unit), None)
    sheets = {}
    texts = co.texts(us, i, sheets=sheets) if i is not None else {}
    words_of = {}
    out = []
    for c in cases:
        p = _CLAIMS.get((file, unit, c['n']))
        if not c.get('lemma'):
            c = {**c, 'lemma': _LEMMAS.get((file, unit, c['n']), '')}
        if not c.get('at'):
            c = {**c, 'at': next((a for n, w, a in _AT.get((file, unit), ())
                                  if n == c['n'] and w == c['ed']), '')}
        key = EDITION_KEY.get(c['ed'], '')
        t = texts.get(key, '') or ''
        try:
            row = judge_case(c, p, t)
        except Exception as error:
            row = {**c, 'verdict': 'error', 'detail': f'{type(error).__name__}: {error}'}
        try:
            if key not in words_of:
                words, offset = sheet_words(sheets, key)
                if not words and t:             # no sheets: the span, without addresses
                    words, offset = t.split(), {}
                words_of[key] = (words, offset)
            words, offset = words_of[key]
            hints = []
            for n, w, a in _AT.get((file, unit), ()):
                q = _CLAIMS.get((file, unit, n))
                pa = _parse_at(a)
                if w == c['ed'] and n != c['n'] and q is not None and pa:
                    kq = _lemma_span(q['_W'], q['_wi'], _LEMMAS.get((file, unit, n), ''),
                                     __import__('foureditions.verification.verify',
                                                fromlist=['letters']).letters) or 1
                    hints.append((q['_wi'] - kq, pa))
            if c['kind'] == 'omisión':
                row.update(omission_reading(c, p, words, offset, hints))
            else:
                row.update(site_reading(c, p, words, offset, hints))
        except Exception as error:
            row.update({'site_verdict': 'error', 'detail': f'{type(error).__name__}: {error}'})
        out.append(row)
    return out


def main(argv: list) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--population', default='both', choices=('unreliable', 'undemonstrated', 'both'))
    ap.add_argument('--limit', type=int, default=0, help='at most this many units (a trial)')
    ap.add_argument('--processes', type=int, default=3)
    ap.add_argument('--sample', type=int, default=0, help='a random sample of this many cases')
    ap.add_argument('--units', default='', help='only these units, separated by «;»')
    a = ap.parse_args(argv)
    from foureditions.apparatus import xml_notes
    from foureditions.verification import verify as ve
    print('reading the claims…', file=sys.stderr, flush=True)
    by_note, by_ed = {}, collections.defaultdict(list)
    for p in ve.claims():
        by_note.setdefault((p['archivo'], p['unidad'], p['nota']), p)
        by_ed[(p['unidad'], p['nota'], p['edicion'].replace('ᵉ', 'e'))].append(p)
        by_ed[(p['unidad'], p['nota'], p['edicion'])].append(p)
    _CLAIMS.update(by_note)
    at, lemmas = _addresses(xml_notes.XML)
    _AT.update(at)
    _LEMMAS.update(lemmas)
    cases = []
    if a.population in ('unreliable', 'both'):
        cases += _unreliable_cases(xml_notes.XML)
    if a.population in ('undemonstrated', 'both'):
        cases += _undemonstrated_cases(output_path('informes', 'no-demostradas.json'), by_ed)
    if a.units:
        keep = set(a.units.split(';'))
        cases = [c for c in cases if c['unit'] in keep]
    if a.sample:
        import random
        random.seed(20261210)
        cases = random.sample(cases, min(a.sample, len(cases)))
    groups = collections.defaultdict(list)
    for c in cases:
        groups[(c['file'], c['unit'])].append(c)
    jobs = [(f, u, cs) for (f, u), cs in sorted(groups.items())]
    if a.limit:
        jobs = jobs[:a.limit]
    print(f'{len(cases)} cases in {len(groups)} units; measuring {len(jobs)} units…',
          file=sys.stderr, flush=True)
    rows = []
    if a.processes > 1:
        import multiprocessing as mp
        with mp.get_context('fork').Pool(a.processes) as pool:
            for k, r in enumerate(pool.imap_unordered(_unit_rows, jobs, chunksize=4), 1):
                rows += r
                if k % 100 == 0:
                    print(f'  {k}/{len(jobs)} units', file=sys.stderr, flush=True)
    else:
        for job in jobs:
            rows += _unit_rows(job)
    cols = ['population', 'file', 'unit', 'n', 'ed', 'kind', 'reading', 'lemma', 'why', 'verdict',
            'note_hits', 'base_hits', 'note_score', 'base_score', 'wrong_repetition',
            'site_verdict', 'site_from', 'anchor_scores', 'site_letters', 'witness_text', 'at',
            'detail']
    rows.sort(key=lambda r: (r['population'], r['file'], r['unit'], r['n'], r['ed']))
    with open(OUT_TSV, 'w', encoding='utf-8') as fh:
        fh.write('\t'.join(cols) + '\n')
        for r in rows:
            fh.write('\t'.join(str(r.get(k, '')).replace('\t', ' ') for k in cols) + '\n')
    summary = {}
    for pop in sorted({r['population'] for r in rows}):
        rs = [r for r in rows if r['population'] == pop]
        s = {'cases': len(rs),
             'site verdicts': dict(collections.Counter(r.get('site_verdict') for r in rs).most_common()),
             'site verdicts by edition': {
                 ed: dict(collections.Counter(r.get('site_verdict') for r in rs if r['ed'] == ed))
                 for ed in sorted({r['ed'] for r in rs})},
             'site verdicts by kind': {
                 k: dict(collections.Counter(r.get('site_verdict') for r in rs if r['kind'] == k))
                 for k in sorted({r['kind'] for r in rs})},
             'site found from': dict(collections.Counter(
                 (r.get('site_from') or '').split(' (')[0] for r in rs)),
             'search verdict × site verdict': {
                 f"{a} → {b}": n for (a, b), n in collections.Counter(
                     (r['verdict'], r.get('site_verdict')) for r in rs).most_common()},
             'verdicts': dict(collections.Counter(r['verdict'] for r in rs).most_common()),
             'by edition': {ed: dict(collections.Counter(r['verdict'] for r in rs if r['ed'] == ed))
                            for ed in sorted({r['ed'] for r in rs})},
             'by kind': {k: dict(collections.Counter(r['verdict'] for r in rs if r['kind'] == k))
                         for k in sorted({r['kind'] for r in rs})},
             'confirms at threshold': {
                 str(t): sum(1 for r in rs if r['verdict'] in ('confirms', 'distant')
                             and isinstance(r['note_score'], float) and r['note_score'] >= t)
                 for t in THRESHOLDS},
             'wrong_repetition where both forms are found': dict(collections.Counter(
                 str(r['wrong_repetition']) for r in rs if r['wrong_repetition'] != ''))}
        if pop == 'undemonstrated':
            s['by reason'] = {w: dict(collections.Counter(r['verdict'] for r in rs if r['why'] == w))
                              for w in sorted({r['why'] for r in rs})}
        summary[pop] = s
    summary['parameters'] = {'WINDOW': WINDOW, 'THRESHOLD': THRESHOLD,
                             'CONTEXT_WORDS': CONTEXT_WORDS, 'ANCHOR_MIN': ANCHOR_MIN, 'LIKE_MIN': LIKE_MIN,
                             'HINT_REACH': HINT_REACH,
                             'REGION': REGION}
    with open(OUT_JSON, 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
