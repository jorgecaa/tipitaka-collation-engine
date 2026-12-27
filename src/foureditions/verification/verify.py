#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""verifica — how many routes reconstruct what each XML note asserts?

    python3 verifica.py                 # XML → tipitaka-collated/CONCORDANCIA.tsv,
                                        # plus `agree3="…" agree2="…"` on each note

**How to describe the result** (Jorge, 2026-11-11: "Your methods share
sources of error… describe the results as 'triple concordance' and
'double concordance', avoiding presenting acceptance by two methods as
a demonstrated truth"). The routes read the same page and the same normalized
text (§37): agreement is concordance, not proof. Internally, the
code still calls acceptance by two or more routes VERDAD (`verdict`);
externally, it reports triple (all three), double (two), single (one)
or no concordance. Apparatus subvariants have two routes (form and order) and
require both: their maximum is double concordance.
    python3 verifica.py --sin-marcar    # the table only; leave the XML unchanged
    python3 verifica.py "MN 10"         # one unit, with details
    python3 verifica.py --con-revisor   # also require no contradiction by the reviewer

A review phase reporting just one result for each claim in
`tipitaka-collated/` —one per note and cited witness—: VERDAD or NO (Jorge,
2026-10-10: "only say whether the note is VERDAD or NO. Nothing else").

**What VERDAD means** (Jorge's definition, same day):

> A note is VERDAD if and only if its claim alone can be
> reconstructed from the sources that generated it, at the location it cites,
> by at least two distinct methods yielding the same result.

**"Distinct", not "independent"** (corrected on 2026-10-11; `informe.md`,
§37). The definition originally said "independent"; measurements show they are
not independent in any class: the routes fail together more often than separate
failures would predict —two to six times as often for text, 15 to 28 for PTS
subvariants, and still more for `inserts …pe…`— because they share their inputs
(the page, the text returned by each module, the lemma and the reading). The
measured joint error rates are valid; success probabilities cannot be multiplied.

In practice **VERDAD = DEMONSTRATED**, and **NO = not demonstrated**, which is
not the same as false: a faithful note reconstructed by only one method receives
NO. This is the accepted cost of prioritizing truth.

**Textual claims —readings, omissions, additions— are checked
by three routes; a claim is VERDAD if any two reconstruct it.** All checks
use the page cited by the note and the corresponding VRI span
(`tramo`):

    letras    searches the page's contiguous letters for "previous +
              reading + next". For an omission, "previous + word"
              must be absent and "previous + next" present. No location or alignment.
    orden     aligns the span with the page word by word —order assigns each
              repetition of a formula to its counterpart— and reads what the
              witness has at that location.
    general   finds the passage by similarity of a long context, then compares
              two hypotheses there: the note's form and the VRI's form.

The three reach the location differently and fail on partly different cases.
**They are not independent:** they read through the same modules and
normalization, and all three share an error in the input text.

Measured against fabricated ground truth (`calidad-aparato/mide_metodos.py`,
10,547 claims) and inspected in the corpus (`informe.md`, §18 and §19):

    reading    of claims rated VERDAD, 0.3 % are unfaithful · recovers 91.7 % of faithful claims
    omission                             0.2 %            ·          75.6 %
    addition                             0 %              ·          97.8 %

**Other classes** (Jorge, 2026-10-11; measured in `informe.md`, §31):

    subvariant    ("Eᵉ ᵛ·ˡ· X") the footnote containing X must have its call
                  attached to a word resembling the lemma, AND that word
                  must align by order with the lemma's location. Presence of
                  the reading in the footnotes is insufficient: 99 % of readings
                  belonging to another word on the same page satisfy that test.
    inserts …pe…  two of three: preceding context by similarity, by order,
                  and the two exact preceding words before the mark.
    in full       NOT demonstrated: no method distinguishes the location
                  (shifting the note three words still gave VERDAD in 44 %).
                  Except `in full in part` (`IN_PART`): the three routes of `in_full`; and any
                  passage found whole in the edition's text (`collated.PRINTED_IN_FULL`).
    throughout    beyond its own location, the reading must occur at EVERY
                  occurrence of the lemma in the unit.

**What still does NOT satisfy the definition**, as the output reports:

- `in full`: no method here; every such claim receives NO, but `in part` (`IN_PART`) and those the
  collation proved with the edition's text (`impreso`).
- `throughout` for additions, `inserts …pe…` and subvariants: this occurrence only.
- At the other occurrences of a `throughout`, the reading is sought by just
  one route (letters), not two.
- Sigla: the reading is checked, not its attribution.

**Independent of collation, even in details.** It does not use `collate`,
`colmena` or `revision` to decide, and has its own word tokenizer
(`words`): the collation tokenizer removes `vi`, `ci`, `di` as apparent
Roman numerals, so a witness writing `vi vicceva` arrived as
`vicceva`.

**Concordance is recorded in the XML** (Jorge, 2026-10-11: mark it; 2026-11-11:
`agree3`/`agree2` instead of `proved`): each note carries `agree3="Ce"
agree2="Ee"`, listing witnesses that pass with triple and double concordance
(`Ee-vl` for a subvariant; empty if none). An absent witness is not thereby
reported as false.

**It could also filter** what enters the XML (`write_not_demonstrated`, which
`colacionada.py` can read). **Not enabled**: a decision remains pending.
"""
from __future__ import annotations
# Runs compiled by Cython when its compiled copy is sealed to this very source
# (`PLAN-cython-colacion.md`, phase 8; `accelerators/pure.py`).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.verify')
from foureditions.config.runtime import workspace_root, project_path, output_path, module_file, resource_path, workers

import collections
from foureditions.alignment import elementary
import functools
import os
import re
import sys

ROOT = workspace_root()
pass  # Package imports do not depend on the workspace directory.
OUTPUT = output_path('tipitaka-collated', 'CONCORDANCIA.tsv')

CONTEXT = 24          # letters on each side for comparing the hypotheses
SITE = 60             # letters on each side for finding the passage on the page
THRESHOLD = 0.85          # context similarity when the reading contains letters
GAP_THRESHOLD = 0.93    # and when the hypothesis skips the passage
MARGIN = 40            # letters around the located position for comparison
MINIMUM = 8             # no decision with fewer context letters on either side
MARK = '¶'            # abbreviation mark within the letter string

_NOT_LETTER = re.compile(r'[\W\d_]+')
_TXT_MARK = re.compile(r'…\s*pe\s*…|…')
_TXT_MARK_KEPT = re.compile(r'(…\s*pe\s*…|…)')


#: the nasal before a consonant is the same letter written `ṃ` or `ñ` (`upagaṃchi` =
#: `upagañchi`): comparison maps it to `ṃ`, the reviewer's form
#: (`revision._canonica`), without changing the string length.
_NASAL = re.compile(r'[ṃṁmnñṅṇ](?=[kgcjṭḍtdpbmnñṅṇyrlḷvsh])')


def _nasal(text: str) -> str:
    return _NASAL.sub('ṃ', text or '')


def letters(text: str) -> str:
    """Contiguous letters, lowercased. Abbreviation marks disappear.

    Memoized for short strings: a pure function of the string, called millions of times
    during verification with the same words (2,954,340 calls for 5,357 claims, measured on
    2026-10-15). **Not for long ones** (2026-11-22, phase 3 of the verification's memory):
    the 300 + 200 words of context of each claim reached the cache too, and it kept them
    —input and result— though each is asked under twice (13,505 calls for 7,223 distinct
    strings in s0402m3, against 3.5 million short calls): ~680 MB per verification process."""
    if text is not None and len(text) > LONG_TEXT:
        return _letters(text)
    return _letters_cached(text)


LONG_TEXT = 200


#: **The letter string in C** (`PLAN-cython-colacion.md`, phase 8): `accelerators.verify_fast`
#: when it is compiled; `False`, or without the `.so`, the Python (`_letters_py`).
LETTERS_IN_C = True
try:
    from foureditions.accelerators import verify_fast as _verify_fast
except ImportError:
    _verify_fast = None


def _letters(text: str) -> str:
    if LETTERS_IN_C and _verify_fast is not None:
        return _verify_fast.letters(str(text) if text else '')
    return _letters_py(text)


def _letters_py(text: str) -> str:
    return _nasal(_NOT_LETTER.sub('', _TXT_MARK.sub(' ', text or '').lower()))


_letters_cached = functools.lru_cache(maxsize=1 << 18)(_letters)


_WORD_PATTERN = re.compile(r'[^\W\d_]+')


def words(text: str) -> list:
    """Words of an already normalized text, lowercased, **without using
    `collate._para_cotejar`**: its Roman numeral filter consumes two-letter
    Pāli words (`vi`, `ci`, `di`), so a witness writing
    `vi vicceva` arrived as `vicceva`. This is a known collation defect; an
    independent check must not inherit it (`informe.md`, §18)."""
    return _WORD_PATTERN.findall(_TXT_MARK.sub(' ', text or '').lower())


def with_marks(text: str) -> tuple:
    """(contiguous letters, positions in that string where the witness abbreviates)."""
    out, marks, n = [], [], 0
    for chunk in _TXT_MARK_KEPT.split(text or ''):
        if _TXT_MARK.fullmatch(chunk or ''):
            marks.append(n)
        else:
            l = elementary.only_letters(chunk.lower())
            out.append(l)
            n += len(l)
    return _nasal(''.join(out)), marks


def _similarity(a: str, b: str) -> float:
    from rapidfuzz import fuzz
    return fuzz.ratio(a, b) / 100.0 if a and b else 0.0


def _region(pag: str, ahead: str, middle: str, behind: str) -> tuple:
    """Locate `delante + medio + detras` on the page using the long context:
    (similarity, start, end)."""
    from rapidfuzz import fuzz
    needle = ahead[-SITE:] + middle + behind[:SITE]
    if not needle or not pag:
        return 0.0, 0, 0
    r = fuzz.partial_ratio_alignment(needle, pag)
    return (r.score / 100.0, r.dest_start, r.dest_end) if r else (0.0, 0, 0)


def _fit(pag: str, desde: int, hasta: int, ahead: str, middle: str,
            behind: str) -> float:
    """How well `medio` fits between `delante` and `detras` in this portion of
    the page: the best location, scored by its weaker side."""
    b, a = ahead[-CONTEXT:], behind[:CONTEXT]
    if len(b) < MINIMUM and len(a) < MINIMUM:
        return 0.0
    lo, hi = max(0, desde - MARGIN), min(len(pag), hasta + MARGIN)

    def side(i, j):
        left = _similarity(pag[max(0, i - len(b)):i], b) if len(b) >= MINIMUM else None
        right = _similarity(pag[j:j + len(a)], a) if len(a) >= MINIMUM else None
        return min(x for x in (left, right) if x is not None)
    best = 0.0
    if middle:
        i = pag.find(middle, lo)
        while 0 <= i <= hi:
            best = max(best, side(i, i + len(middle)))
            i = pag.find(middle, i + 1)
    else:
        for i in range(lo, hi + 1):
            best = max(best, side(i, i))
    return best


def decide(kind: str, ahead: str, lemma: str, reading: str, behind: str,
           pag: str, marcas=(), footer: str = '') -> bool:
    """The core, without input or output: everything in contiguous letters.

    `delante`/`detras` are the VRI letters on either side of the lemma (or
    the note if there is no lemma); `pag` contains the witness's letters;
    `marks` gives abbreviation positions; `pie` contains its footnote letters.
    """
    if kind == 'v.l.':
        return bool(reading) and reading in footer
    if not pag:
        return False
    if kind == 'inserts …pe…':
        b = ahead[-CONTEXT:]
        if len(b) < MINIMUM:
            return False
        return any(_similarity(pag[max(0, m - len(b)):m], b) >= THRESHOLD
                   for m in marcas)
    if kind == 'in full':
        b = ahead[-CONTEXT:]
        if len(b) < MINIMUM:
            return False
        s, desde, hasta = _region(pag, ahead, '', '')
        if s < THRESHOLD:
            return False
        end = min(len(pag), hasta + 4)
        # continues writing, without abbreviating at this exact location
        return end < len(pag) - MINIMUM and \
            not any(hasta - 4 <= m <= hasta + CONTEXT for m in marcas)
    # reading, omission, addition: two hypotheses at the same location
    note, otra = (reading, lemma)
    if note == otra:
        return False                # the note asserts no difference from the base
    sites = [_region(pag, ahead, m, behind) for m in (note, otra)]
    s, desde, hasta = max(sites)
    if s < 0.6:
        return False                # the passage is not on this page
    e_note = _fit(pag, desde, hasta, ahead, note, behind)
    e_other = _fit(pag, desde, hasta, ahead, otra, behind)
    return e_note >= (THRESHOLD if note else GAP_THRESHOLD) and e_note > e_other


# ───────────────────────────────────────────────── from XML to `decide`
_OURS = re.compile(r'<note type="collation(-unit|-sources|-dop)?"[^>]*>.*?</note>', re.S)
_THEIRS = re.compile(r'<note>(.*?)</note>', re.S)
_MARKED_LEMMA = re.compile(r'<seg type="collation(?:-sub)?" n="\d+"(?: wit="[^"]*")?>|</seg>')
_SUB_FIN = re.compile(r'<seg type="collation-sub"[^>]*>|<seg [^>]*>|</seg>')
_LABEL = re.compile(r'<[^>]*>')
_OMITS_INNER = re.compile(r'^(omits?|absent) °.*°$')
_NO_READING = re.compile(r'omits?|absent|in full(?: in part)?(?: \(\d+ words?\))?|inserts? …pe…')
_INSERTS_AHEAD = re.compile(r'^inserts?\s+')
_TAIL = re.compile(r'\s+(?:similarly\s+)?throughout(?:,\s*except as noted)?\s*$')
_SIGLUM = re.compile(r'^(?:(?:[BCES]ᵉ|Kᵉ|Mᵉ|Ms|[BC][¹²])(?: ᵛ·ˡ·)?\s+)+')


def _words(chunk: str) -> list:
    """VRI words in an XML fragment: without tags or notes,
    whether ours or the VRI's."""
    from foureditions.alignment import pali_norm as pn
    # lemma-marking tags (`colacionada.MARKED_LEMMA`) may open
    # within a compound (`vivāda-<seg>tuvaṃ`): remove them without inserting spaces
    t = _LABEL.sub(' ', _THEIRS.sub(' ', _OURS.sub(' ', _MARKED_LEMMA.sub('', chunk))))
    # **Apply VRI normalization before removing punctuation.** The VRI
    # attaches quotations to words with intervening quotation marks
    # —`sassatisama’’nti`—; removing punctuation without normalization split
    # the word in two (`sassatisama` + `nti`): 3,605 claims had an incorrect
    # lemma, causing 2,279 verification failures (`informe.md`, §5).
    return words(pn.normalize(elementary.unescape(t), 'vri'))


def _reading(clause: str) -> str:
    """The text that the clause attributes to the witness."""
    c = _TAIL.sub('', _SIGLUM.sub('', clause.strip() + ' ').strip())
    # a subsegment encloses its reading in degree signs (`°x°`, `omits °lema°`)
    c = elementary.remove(_OMITS_INNER.sub(r'\1', c), '°')
    if _NO_READING.fullmatch(c):
        return ''
    return _INSERTS_AHEAD.sub('', c)


def _lemma(note_text: str, kind: str, before: list) -> int:
    """How many VRI words immediately before the note constitute the lemma."""
    if kind in ('inserts …pe…', 'in full', 'adición (inserts X)'):
        return 0
    if '] ' not in note_text:
        return 1
    header = note_text.split('] ', 1)[0]
    if ' … ' in header:
        first = words(header.split(' … ')[0])
        if first:
            for n in range(3, min(len(before), 80) + 1):
                if before[-n] == first[0]:
                    return n
        return 0
    return len(words(header))


@functools.lru_cache(maxsize=256)
def _page(edicion: str, nikaya: str, unit: str, ref: str) -> tuple:
    """(letters, marks, footnote letters, words) of the cited page, including
    the end of the previous page and the start of the next. Read once per execution where the
    filter rounds keep what the pages say (`collated._Facts`)."""
    from foureditions.apparatus import collated
    return collated._fact('página', (edicion, nikaya, unit, ref), _page_read)


def _page_read(edicion: str, nikaya: str, unit: str, ref: str) -> tuple:
    from foureditions.apparatus import xml_notes
    t = xml_notes.page({'edicion': edicion, 'nikaya': nikaya,
                            'unidad': unit, 'referencias': {edicion: ref},
                            'aparato': False})
    if t.get('falta'):
        return '', (), '', ()
    txt = ' '.join(t.get(k) or '' for k in ('anterior', 'texto', 'siguiente'))
    l, m = with_marks(txt)
    return (l, tuple(m), letters(' '.join(str(x) for x in t.get('aparato') or [])),
            tuple(words(txt)))


@functools.lru_cache(maxsize=256)
def _page_letters(edicion: str, nikaya: str, unit: str, ref: str) -> tuple:
    """The letters of each word of the cited page (`_page`)."""
    return tuple(letters(w) for w in _page(edicion, nikaya, unit, ref)[3])


_FILE_LETTERS: dict = {}


def _file_letters(file: str) -> tuple:
    """The letters of each VRI word of a file (`_index`), of the last file asked for."""
    W = _index(file)[0]
    got = _FILE_LETTERS.get(file)
    if got is None or got[0] is not W:
        _FILE_LETTERS.clear()
        got = _FILE_LETTERS[file] = (W, tuple(letters(w) for w in W))
    return got[1]


def _letters_before(ws: list, need: int) -> str:
    """The last `need` letters or more of `letters(''.join(ws))`, read from its last words."""
    n = 16
    while n < len(ws):
        got = letters(''.join(ws[-n:]))
        if len(got) >= need + 10:
            return got
        n *= 2
    return letters(''.join(ws))


def _letters_after(ws: list, need: int) -> str:
    """The first `need` letters of `letters(''.join(ws))`, or all if fewer."""
    n = 16
    while n < len(ws):
        got = letters(''.join(ws[:n]))
        if len(got) >= need + 10:       # the last letter read may change with the one after it
            return got[:need]
        n *= 2
    return letters(''.join(ws))


BEFORE, AFTER = 300, 200   # VRI words retained on each side
CUSHION = 30                # words from the adjacent span, beyond the marks
WINDOW = 120               # words on each side where page marks are absent
SPAN_LIMIT = 400            # a longer span indicates a missing mark
NEIGHBORS = 4                 # maximum word distance for seeking a matching neighbor
_PB = {'Ee': 'P', 'Se': 'T'}    # how the VRI marks each edition's pages
#: files whose VRI P marks use different pagination from the collated PTS:
#: Cariyāpiṭaka (VRI pp. 73–102, GRETIL pp. 1–37; `colacionada.EE_FROM_COLLATION`, 2026-10-29)
#: and Jātaka, which has no P marks (`colacionada.EE_FROM_COLLATION`, 2026-10-29)
_EE_WITHOUT_MARKS = ('s0511m', 's0512m', 's0513m', 's0514m',
                  'abh03m4', 'abh03m5', 'abh03m6')   # Yamaka, without P marks (2026-11-01)
_PB_NUMBER = re.compile(r'\bn="([^"]+)"')
_PB_MARK = re.compile(r'<pb ed="([PT])"[^>]*>')


@functools.lru_cache(maxsize=32)
def _index(file: str) -> tuple:
    """VRI words of a file, read once: `(words, {file position:
    number of preceding words}, {edition: [positions of its page marks],
    'origen': {(edition, position): tag location}})`.

    Split the file at our notes and at the PTS and Thai page marks carried
    by the VRI, then tokenize each fragment separately: this determines each
    note's and mark's word position without renormalizing the preceding text
    for every item (which previously made the full traversal take 45 minutes)."""
    from foureditions.apparatus import xml_notes
    with open(os.path.join(xml_notes.XML, file + '.mul.xml'),
              encoding='utf-16') as fh:
        raw = fh.read()
    points, marks = set(), {'P': [], 'T': []}
    for m in _OURS.finditer(raw):
        points.update((m.start(), m.end()))
    from foureditions.apparatus import collated as cl
    # marks misplaced by the VRI, relocated to the actual start of the
    # page (`colacionada.MOVED_MARKS`, `corrige_marcas.py`)
    moved = {}
    if cl.MOVED_MARKS():
        cl.walk(raw, marcas=moved)
    ultima, origin = {}, {}
    for m in _PB_MARK.finditer(raw):
        n_pb = _PB_NUMBER.search(m.group(0))
        n_pb = n_pb.group(1) if n_pb else None
        if cl.ignore_pb(m.group(1), ultima.get(m.group(1)), n_pb):
            continue                      # mark erroneously moving backwards in the VRI (D4)
        ultima[m.group(1)] = n_pb
        site = moved.get((m.group(1), m.start()), m.start())
        points.add(site)
        marks[m.group(1)].append(site)
        origin[(m.group(1), site)] = m.start()
    for ms in marks.values():
        ms.sort()
    # location of each mark's tag (its page number), including relocated marks
    marks['origen'] = origin
    # where each subsegment ends (a note within another, `colacionada.NEST`):
    # this is its claims' location. Always ends at a word boundary.
    stack = []
    for m in _SUB_FIN.finditer(raw):
        if m.group(0) == '</seg>':
            if stack and stack.pop():
                points.add(m.start())
        else:
            stack.append(m.group(0).startswith('<seg type="collation-sub"'))
    W, before, previous = [], {}, 0
    for pt in sorted(points):
        W += _words(raw[previous:pt])
        before[pt] = len(W)
        previous = pt
    W += _words(raw[previous:])
    return W, before, marks, raw


def claims() -> list:
    """Each XML claim with the information required by the checks: VRI words
    on both sides (`_antes`, `_despues`), the note's word index in the file
    (`_wi`), and any adjacent VRI footnote (`_pie_vri`)."""
    import hashlib
    import io
    from foureditions.apparatus import xml_notes
    population = []
    for name in xml_notes.archivos():
        # **Per file, and only if changed** (Jorge, 2026-11-01: do not repeat completed work
        # between rounds). A file's claims depend only on its bytes: filter
        # rounds rebuild a few files; rereading and tokenizing the remaining
        # files took ~60 s per round (measured: 63 and 67 s, versus 0.4 s for cached
        # verdicts). Return copies: callers add fields to them.
        file = name[:-len('.mul.xml')]
        with open(os.path.join(xml_notes.XML, name), 'rb') as fh:
            bytes_ = fh.read()
        fingerprint = hashlib.sha1(bytes_).hexdigest()
        guardadas = _FILE_CLAIMS.get(file)
        if not guardadas or guardadas[0] != fingerprint:
            # like `open(…, encoding='utf-16')`: normalized newlines
            raw_ = io.StringIO(bytes_.decode('utf-16'), newline=None).read()
            guardadas = _FILE_CLAIMS[file] = (
                fingerprint, _enrich(xml_notes.population_of(name, raw_)))
        population += [Claim(p) for p in guardadas[1]]
    return put_printed(put_passages(population))


#: claims for each file, with the fingerprint of its bytes (`claims`)
_FILE_CLAIMS: dict = {}


class Claim(dict):
    """A claim whose VRI context (`_antes`, the `BEFORE` words before its site, and
    `_despues`, the `AFTER` words from it) is cut from its file's word list when read,
    not stored (2026-11-22, phase 2 of the verification's memory, Jorge: «inicia la fase
    2»): stored, the two lists held 500 references per claim, ~1.4 GB over the corpus, which
    every verification process inherited. `_W` is the file's word list —one object
    shared by all its claims— and `_wi` the site; the slices are the same as before."""
    _LAZY = ('_antes', '_despues')

    def __missing__(self, key):
        if key == '_antes':
            wi = dict.__getitem__(self, '_wi')
            return dict.__getitem__(self, '_W')[max(0, wi - BEFORE):wi]
        if key == '_despues':
            wi = dict.__getitem__(self, '_wi')
            return dict.__getitem__(self, '_W')[wi:wi + AFTER]
        raise KeyError(key)

    def get(self, key, default=None):
        if key in self._LAZY and not dict.__contains__(self, key) and dict.__contains__(self, '_W'):
            return self[key]
        return dict.get(self, key, default)

    def __contains__(self, key):
        return dict.__contains__(self, key) or (key in self._LAZY and dict.__contains__(self, '_W'))


def _enrich(population: list) -> list:
    population[:] = [Claim(p) for p in population]
    for p in population:
        W, before, _, raw = _index(p['archivo'])
        key = p.get('_site', p['_ini'])
        wi = before.get(key)
        if wi is None:
            # with complete XML (`<app>`/`<seg>`), a claim's location
            # may fall between two `before` boundaries: use the preceding one.
            import bisect
            ks = sorted(before)
            i = bisect.bisect_right(ks, key) - 1
            wi = before[ks[i]] if i >= 0 else 0
        p['_wi'] = wi
        p['_W'] = W
        if p['edicion'] == 'Be' and p['aparato']:       # who reads it: `check`
            p['_pie_vri'] = letters(' '.join(_THEIRS.findall(
                raw[max(0, p['_ini'] - 400):p['_fin'] + 400])))
    return population


def _span_idx(p: dict) -> tuple:
    """`(start, end, lemma words)`: the span, in file word indices
    (`_index`)."""
    import bisect
    W, before, marks, _ = _index(p['archivo'])
    wi = p['_wi']
    k = _lemma(p['texto'], p['clase'], p['_antes'])
    lo, hi = wi - WINDOW, wi + WINDOW
    ms = marks.get(_PB.get(p['edicion']), [])
    if p['edicion'] == 'Ee' and p['archivo'] in _EE_WITHOUT_MARKS:
        ms = []         # the VRI P mark uses different pagination: use a window, as for Sinhala
    if ms:
        i = bisect.bisect_right(ms, p['_ini']) - 1
        a = before[ms[i]] if i >= 0 else lo
        b = before[ms[i + 1]] if i + 1 < len(ms) else hi
        if b - a <= SPAN_LIMIT:
            lo, hi = a - CUSHION, b + CUSHION
    return max(0, lo), min(len(W), hi), k


def tramo(p: dict) -> tuple:
    """`(VRI words, lemma start, lemma end)`: the VRI span corresponding
    to the page cited by the note.

    For PTS and Thai, use the span between that edition's page marks in the
    VRI (`<pb ed="P">`, `<pb ed="T">`), with padding on both sides for notes
    near the boundaries. Sinhala has no marks: use a window. Measurements
    (`informe.md`, §28): marks agree with the page in 92–94 % of cases,
    padding of 30 is necessary, and a window of 120 performs like the marks
    — order determines the location, not the span boundaries."""
    W = _index(p['archivo'])[0]
    lo, hi, k = _span_idx(p)
    return W[lo:hi], p['_wi'] - lo - k, p['_wi'] - lo


# ───────────────────────────────────────────────── the three routes
def letter_route(kind: str, ant: str, lemma: str, reading: str, sig: str,
                  anchor_chain: str) -> bool:
    """**By letters, with neighbors** (Jorge's idea, 2026-10-10). No locating
    or aligning: search for a string in the page's contiguous letters.

    Reading or addition: "previous + reading + next" is present. Omission:
    "previous + word" is NOT present and "previous + next" IS, contiguously —
    removing the word must yield the witness's actual span. Including the
    neighbor makes this useful for particles: `ca` occurs anywhere;
    `hoti ca` followed by the next word does not."""
    if not ant or not sig:
        return False
    if kind == 'omisión':
        return (ant + lemma) not in anchor_chain and (ant + sig) in anchor_chain
    return (ant + reading + sig) in anchor_chain


@functools.lru_cache(maxsize=4096)
def _mapping(B: tuple, T: tuple) -> dict:
    """Word alignment between a VRI span (`B`) and a witness page (`T`),
    both reduced to letters: `{index in B: index in T}`. Used by the order
    routes. **Cached** (2026-10-16): notes on a given PTS or Thai page share
    the same span —between the page marks— which was formerly aligned once
    per note. The returned object is shared and read only."""
    # `sequences.blocks` = `difflib`'s `get_matching_blocks()` with `autojunk=False`, in C
    # when compiled (2026-11-22; `test_secuencias.py` checks it equal)
    from foureditions.alignment import sequences
    mapa = {}
    for x, y, n in sequences.blocks(B, T, autojunk=False):
        for k in range(n):
            mapa[x + k] = y + k
    return mapa


def order_route(B: list, ia: int, ip: int, reading: str, T: list):
    """**By order.** Align the VRI span (`B`) with the page (`T`) word by
    word, both reduced to letters; order places the third repetition of a
    formula against the third, which similarity search cannot do. Then read
    the witness at that location, between the lemma's matching neighbors.
    Return True, False or None (no matching neighbors).

    If the neighbors also vary and the fragment does not match letter for
    letter, compare the two hypotheses within that already located fragment."""
    from rapidfuzz import fuzz
    mapa = _mapping(tuple(B), tuple(T))
    left = next((i for i in range(ia - 1, max(-1, ia - 1 - NEIGHBORS), -1)
                if i in mapa), None)
    right = next((i for i in range(ip, min(len(B), ip + NEIGHBORS)) if i in mapa), None)
    if left is None or right is None:
        return None
    carries = ''.join(T[mapa[left] + 1:mapa[right]])
    lemma = ''.join(B[ia:ip])
    pre, post = ''.join(B[left + 1:ia]), ''.join(B[ip:right])
    if carries == pre + reading + post:
        return True
    if carries == pre + lemma + post:
        return False
    rn = fuzz.ratio(carries, pre + reading + post)
    rb = fuzz.ratio(carries, pre + lemma + post)
    if reading:
        return rn > rb and reading in carries
    return rn > rb and (not lemma or lemma not in carries)


# ─────────────────────────────────────────────────── the routes strengthened (phase 2)
#: **Two candidates, each behind a switch** (phase 2 of
#: docs/planes/PLAN-ediciones-sin-decir.md), measured three times: fabricated truth
#: (`research/precision/measure_truth.py`), the corpus (`measure_routes.py`) and the external
#: contrast (`measure_contrast.py`). Both are additive: they run only where their route did not
#: carry the claim, and never undo a yes. Jorge decided on 2026-11-25, reading the three: the
#: letters one **on** («enciende»), the order one **off**.
#:
#: **Letters with one neighbour** (`ONE_NEIGHBOUR`). Measured on the unfiltered XML (phase 0b):
#: `letras` fails on 17,441 readings and additions at the door of the routes, and in 76 % of
#: them because the word before or the word after the reading differs in the witness: the
#: reading is on the page with one neighbour. The route then carries the claim if «reading +
#: next» is on the page ONCE. The reading must have letters to spare (`SPARE`): a particle is
#: anywhere, and keeps demanding both neighbours. **On since 2026-11-25**: it would let 2,353
#: readings in that the routes kept out, and in the fabricated truth it lets 2 false readings
#: more in for 333 true ones.
#:
#: **Only «reading + next»** (`NEIGHBOUR_SIDE`), against what the plan first said («previous +
#: reading» or «reading + next»). Measured on fabricated truth (175 books): with both, the
#: false readings of the collation that pass go from 96 to 429; with «previous + reading»
#: alone, to 427; with «reading + next» alone, to 98, for 333 true readings more. The cause is
#: structural: where the witness omits or abbreviates from the lemma on, the collation pairs
#: the text that follows with the lemma, and on the page that text comes right after the
#: lemma's preceding word. `'both'` and `'ante'` are kept to be measured, not to be used.
ONE_NEIGHBOUR = True
NEIGHBOUR_SIDE = 'post'
SPARE = 5
#: **The order route judging the claim alone** (`ORDER_ALONE`): where `order_route` does not
#: carry the claim, `run_route`, with the lemma's aligned neighbours sought up to `ORDER_REACH`
#: base words away (`FAR`; `NEIGHBORS` is the route's own reach). The route asks the whole
#: stretch between the neighbours to be the VRI's letter for letter, and gives up without a
#: neighbour within `NEIGHBORS`. Measured on the unfiltered XML: it would carry 7,117 of the
#: claims at the door — 4,678 against a decision of the route, 2,439 where the route gave up.
#: `ORDER_OVER_NO` says whether it may carry what the route decided against. The plan's rule
#: is that it may not; **the exception was open to explore** (Jorge, 2026-11-25: «abre una
#: excepción por razones de exploración, quizás hallemos algo bueno»). Measured on fabricated
#: truth, the false claims that pass rise with it: readings 96 → 106 (where it gave up) and
#: 113 (over a decided no, 20 words away); omissions 24 → 32 and 57. **It stays off**: Jorge
#: left it so, reading the three banks.
ORDER_ALONE = False
ORDER_REACH = 20
ORDER_OVER_NO = False


def letter_route_one(ant: str, reading: str, sig: str, anchor_chain: str) -> bool:
    """**By letters, with one neighbour** (`ONE_NEIGHBOUR`): «reading + next» is on the page
    once (`NEIGHBOUR_SIDE`), and the reading is no particle (`SPARE`)."""
    if not ant or not sig or len(reading) < SPARE:
        return False
    if NEIGHBOUR_SIDE in ('both', 'post') and anchor_chain.count(reading + sig) == 1:
        return True
    return NEIGHBOUR_SIDE in ('both', 'ante') and anchor_chain.count(ant + reading) == 1


def order_alone(Bp: list, ia: int, ip: int, reading: str, T: list, sig: str) -> bool:
    """The order route's candidate (`ORDER_ALONE`), on the texts `run_route` takes: the claim
    carried judging it alone, with the neighbours sought up to `ORDER_REACH`; only where the
    route gave up, unless `ORDER_OVER_NO`."""
    if not ORDER_OVER_NO and run_route(Bp, ia, ip, reading, T, sig, NEIGHBORS)[0] is not None:
        return False
    return run_route(Bp, ia, ip, reading, T, sig, ORDER_REACH)[0] is True


def carried(Bp: list, ia: int, ip: int, kind: str, reading: str, T: list, chain: str,
            sig: str, read: tuple = None) -> dict:
    """`{'letras': …, 'orden': …}`: the two routes that read the witness at the lemma's site,
    on given texts. `Bp`: the VRI words of the span, the lemma `Bp[ia:ip]`; `reading`: the
    words the claim says the witness has there (of an addition, only what it inserts; of an
    omission, none); `T`: the witness's words, `chain` their letters run together; `sig`: the
    witness. The candidates of phase 2 enter where their switches are on. The same code for
    the real pages (`caminos`) and for the fabricated witnesses of `measure_truth`. `read`: the
    letters of `Bp` and of `T`, word by word, if already known."""
    B, Tl = read if read is not None else ([letters(w) for w in Bp], [letters(w) for w in T])
    lemma, said = ''.join(B[ia:ip]), letters(reading)
    ant, next_ = B[ia - 1], B[ip]
    letras = letter_route(kind, ant, lemma, said, next_, chain)
    if not letras and ONE_NEIGHBOUR and kind != 'omisión':
        letras = letter_route_one(ant, said, next_, chain)
    orden = order_route(B, ia, ip, said, Tl) is True
    if not orden and ORDER_ALONE:
        orden = order_alone(Bp, ia, ip, reading, T, sig)
    return {'letras': bool(letras), 'orden': orden}


ROUTES = ('letras', 'orden', 'general')
#: **Letters and general only at the site** (2026-11-24, Jorge: «debes corregir todo»).
#: Both searched the whole page and accepted the phrase from another repetition of the
#: formula (PLAN-concordancia-con-la-base.md, phase 2: the control fell from 0.2 % to
#: 0.02 % of false yes). The site in the witness is the stretch between the lemma's
#: nearest neighbours that the word alignment (`_mapping`, the order route's) places,
#: up to `SITE_REACH` VRI words away, plus `SITE_PAD` witness words on each side; with
#: no aligned neighbour there is no evidence. `False` goes back to the whole page.
#: **The note's form in another repetition** (Jorge, 2026-11-24: «usa la posición en
#: la página para decidirlos», «sí»; `repetition.wrong_repetition`): a claim whose
#: cited page carries both the note's form and the base's between the same
#: neighbours, and whose own repetition the witness reads as the VRI, is not
#: demonstrated. Measured in `research/precision/both_forms.py`.
REPETITION_CHECK = False   # off 2026-11-24: 12 of 54 read were right notes; see the plan
AT_SITE = False      # measured on the corpus 2026-11-24: loses true notes; see PLAN-concordancia-con-la-base.md
SITE_PAD = 15


@functools.lru_cache(maxsize=4096)
def _optimal_mapping(B: tuple, T: tuple) -> dict:
    """Word alignment of minimum edit distance (`rapidfuzz` Levenshtein opcodes, in C):
    `{index in B: index in T}` for equal words. Unlike `_mapping` (difflib's
    longest blocks, taken first and never undone), it does not jump to another
    repetition of a formula for a long block, and it crosses zones of dense
    variation (measured 2026-11-24, PLAN-concordancia-con-la-base.md)."""
    from rapidfuzz.distance import Levenshtein
    mapa = {}
    for tag, i1, i2, j1, j2 in Levenshtein.opcodes(list(B), list(T)):
        if tag == 'equal':
            for k in range(i2 - i1):
                mapa[i1 + k] = j1 + k
    return mapa


def site_window(B: list, ia: int, ip: int, T: list):
    """`(lo, hi)`: the words of the witness page `T` around the site of the VRI
    lemma `B[ia:ip]` (`AT_SITE`): between the nearest aligned neighbours on each
    side (`_optimal_mapping`; the page edge where there is none), plus `SITE_PAD`."""
    mapa = _optimal_mapping(tuple(B), tuple(T))
    left = next((i for i in range(ia - 1, -1, -1) if i in mapa), None)
    right = next((i for i in range(ip, len(B)) if i in mapa), None)
    lo = 0 if left is None else mapa[left]
    hi = len(T) if right is None else mapa[right] + 1
    return max(0, lo - SITE_PAD), hi + SITE_PAD
TEXT_CLASSES = ('lectura', 'omisión', 'adición (inserts X)')


def caminos(p: dict):
    """What each of the three routes says about a textual claim (reading,
    omission or addition): `{'letras': …, 'orden': …, 'general': …}`, or
    None if evidence is missing (no page, neighbors or lemma)."""
    ref = p['referencias'].get(p['edicion'])
    if not ref:
        return None
    anchor_chain, _, _, T = _page(p['edicion'], p['nikaya'], p['unidad'], ref)
    if not T:
        return None
    Bp, ia, ip = tramo(p)
    if ia < 1 or ip >= len(Bp) or (ia == ip and p['clase'] != 'adición (inserts X)'):
        return None
    lo = p['_wi'] - ip                  # `tramo` cuts the file's words from here
    B = _file_letters(p['archivo'])[lo:lo + len(Bp)]
    reading = letters((p.get('lectura') or _reading(p['clausula'])))
    lemma = ''.join(B[ia:ip])
    if p['clase'] != 'omisión' and reading == lemma:
        # the note asserts no difference from the base (`puna` → `5puna`, DN 34):
        # there is no claim to demonstrate
        return {c: False for c in ROUTES}
    Tl = _page_letters(p['edicion'], p['nikaya'], p['unidad'], ref)
    site = None
    if AT_SITE:
        win = site_window(B, ia, ip, Tl)
        if win is None:
            return {'letras': False,
                    'orden': order_route(B, ia, ip, reading, Tl) is True,
                    'general': False}
        site = letters(' '.join(T[win[0]:win[1]]))
        anchor_chain = site
    try:
        general = bool(check(p, site=site))
    except Exception:                       # an unreadable page
        general = False
    r = carried(Bp, ia, ip, p['clase'], p.get('lectura') or _reading(p['clausula']), T,
                anchor_chain, p['edicion'], (B, Tl))
    r['general'] = general
    if p.get('tras') and r['orden'] and not r['letras']:        # `PASSAGE_CONTEXT`
        r['letras'] = letter_route('lectura', B[ia - 1], lemma, reading, letters(p['tras']),
                                   anchor_chain)
    p.pop('_otra_repeticion', None)
    if REPETITION_CHECK and sum(r.values()) >= 2:
        from foureditions.verification import repetition
        lo, hi, k = _span_idx(p)
        if repetition.wrong_repetition(p, anchor_chain, _index(p['archivo'])[0],
                                       lo, hi, k, reading):
            p['_otra_repeticion'] = True
    if DIAGNOSE:
        p['_porque'] = why(p, r)
    return r


# ─────────────────────────────────────────────────── why a route does not carry a claim
#: **Why each route does not carry a claim** (phase 0b of
#: docs/planes/PLAN-ediciones-sin-decir.md). `caminos` says which routes carry it; for the
#: claims the filter sets aside (fewer than two), `why` says why the others do not, and what
#: the candidates of the plan's phase 2 would do with it. It decides nothing: with
#: `DIAGNOSE`, `caminos` keeps in the claim (`_porque`) what `why` found; off, no verdict
#: changes and nothing is kept.
DIAGNOSE = False
#: how far, in base words, `run_route` looks for the lemma's aligned neighbours when the
#: route's `NEIGHBORS` (4) do not reach one
FAR = 20
#: words at most that an addition inserts (`collated` composes up to three)
ADDED = 3
NO_EVIDENCE = 'sin evidencia'


def missing(p: dict) -> str:
    """Which evidence `caminos` lacks for a textual claim, in the order it asks for it: the
    page the note cites, the lemma, a word of the span on either side of it."""
    ref = p['referencias'].get(p['edicion'])
    if not ref:
        return 'la nota no cita página de esta edición'
    if not _page(p['edicion'], p['nikaya'], p['unidad'], ref)[3]:
        return 'la página citada no se pudo leer'
    Bp, ia, ip = tramo(p)
    if ia == ip and p['clase'] != 'adición (inserts X)':
        return 'el lema no se pudo identificar'
    return 'el lema está en el borde de lo leído de la página'


def run_route(Bp: list, ia: int, ip: int, reading: str, T: list, sig: str, reach: int) -> tuple:
    """The order route judging only what the claim asserts: `(carries?, how far the neighbours
    were, words of the witness between them)`. `order_route` asks the whole stretch between
    the neighbours to be the VRI's letter for letter and seeks them within `NEIGHBORS`: a
    neighbouring word that varies, or a stretch of dense variation, makes it give up.

    `Bp` are the VRI words of the span, the lemma `Bp[ia:ip]`; `reading`, the words the claim
    says the witness has there; `T`, the witness's words. Readings are compared by Jorge's
    list (`collate.same_reading`), as the concordance's route does (`concord._lemma_at_site`),
    which this generalizes to readings, omissions and additions.

    `W` are the witness's whole words between the neighbours; a run is one word of `W` or
    two or more side by side, of up to two words more than the lemma has (`ADDED` for an
    addition, whose reading is what it inserts). A reading is carried when a run is the
    reading and none is the lemma. An omission, when no run is the lemma (a lemma of no
    letters decides nothing). An addition, when the words inserted are a run and taking it
    out leaves the VRI's words between the neighbours. `None` without an aligned neighbour
    on either side."""
    from foureditions.alignment import collate as co
    B = [letters(w) for w in Bp]
    mapa = _mapping(tuple(B), tuple(letters(w) for w in T))
    left = next((i for i in range(ia - 1, max(-1, ia - 1 - reach), -1) if i in mapa), None)
    right = next((i for i in range(ip, min(len(B), ip + reach)) if i in mapa), None)
    if left is None or right is None:
        return None, None, None
    W = list(T[mapa[left] + 1:mapa[right]])
    lemma = ' '.join(Bp[ia:ip])
    far, entre = max(ia - 1 - left, right - ip), len(W)
    top = min(len(W), ADDED if ia == ip else ip - ia + 2)
    runs = [(k, i, ' '.join(W[i:i + k])) for k in range(1, top + 1) for i in range(len(W) - k + 1)]

    def is_run(text):
        return bool(text) and any(co.same_reading(r, text, sig) for _, _, r in runs)

    if not reading:                                   # an omission
        return (not is_run(lemma)) if ''.join(B[ia:ip]) else None, far, entre
    if ia == ip:                                      # an addition
        rest = ' '.join(Bp[left + 1:right])
        return any(co.same_reading(r, reading, sig)
                   and co.same_reading(' '.join(W[:i] + W[i + k:]), rest, sig)
                   for k, i, r in runs), far, entre
    return is_run(reading) and not is_run(lemma), far, entre


def why(p: dict, r: dict = None) -> dict:
    """Why each route does not carry a textual claim (`r`: what `caminos` said of it), and
    what the candidates of phase 2 would do with it. The reasons are words to count by; the
    numbers are kept, for the tabulation to cut where it will. With nothing to reconstruct
    the claim from (`caminos` gives `None`), `{'lleva': NO_EVIDENCE, 'falta': …}`."""
    r = caminos(p) if r is None else r
    if r is None:
        return {'lleva': NO_EVIDENCE, 'falta': missing(p)}
    ref = p['referencias'][p['edicion']]
    chain, _, _, T = _page(p['edicion'], p['nikaya'], p['unidad'], ref)
    Bp, ia, ip = tramo(p)
    B = [letters(w) for w in Bp]
    kind = p['clase']
    said = p.get('lectura') or _reading(p['clausula'])
    reading = letters(said)
    lemma, ant, sig = ''.join(B[ia:ip]), B[ia - 1], B[ip]
    out = {'lleva': ' '.join(c for c in ROUTES if r[c]) or 'ninguna',
           'palabras': ip - ia, 'letras de la lectura': len(reading)}
    # — letras: which of «previous + reading + next» is missing from the page
    if not r['letras']:
        if not ant or not sig:
            out['letras'] = 'una vecina no tiene letras'
        elif not reading:                             # an omission
            trae, hueco = chain.count(ant + lemma), chain.count(ant + sig)
            out.update(trae=trae, hueco=hueco)
            out['letras'] = ('la página trae las dos formas' if trae and hueco else
                             'el testigo trae la palabra' if trae else
                             'ni la palabra ni el hueco están en la página')
        else:
            sola, con_ant, con_sig = (chain.count(x) for x in (reading, ant + reading, reading + sig))
            frase = chain.count(ant + lemma + sig)
            out.update(sola=sola, con_ant=con_ant, con_sig=con_sig, frase=frase)
            if not sola:
                out['letras'] = 'la lectura no está en la página'
            elif not con_ant and not con_sig:
                out['letras'] = ('la página trae la frase de la base' if frase else
                                 'la lectura está, sin ninguna de las dos vecinas')
            elif con_ant and not con_sig:
                out['letras'] = 'difiere la palabra siguiente'
            elif con_sig and not con_ant:
                out['letras'] = 'difiere la palabra anterior'
            else:
                out['letras'] = 'la lectura está con cada vecina por separado'
    # — orden: the neighbours, near and far
    c4, _, _ = run_route(Bp, ia, ip, said, list(T), p['edicion'], NEIGHBORS)
    c20, lejos, entre = run_route(Bp, ia, ip, said, list(T), p['edicion'], FAR)
    out.update(c4=c4, c20=c20, lejos=lejos, entre=entre)
    if r['orden'] is not True:
        if not lemma and not reading:
            out['orden'] = 'el lema no tiene letras'
        elif c20 is None:
            out['orden'] = 'ninguna vecina alineada a 20 palabras'
        elif c4 or c20:
            out['orden'] = ('lo que la nota dice está entre las vecinas, con otras palabras'
                            if reading else 'el hueco está entre las vecinas, con otras palabras')
        elif c4 is None:                # the route gave up: `caminos` keeps a `None` as `False`
            out['orden'] = f'sin vecina a {NEIGHBORS} palabras'
        else:
            out['orden'] = ('la lectura no está entre las vecinas' if reading else
                            'el testigo trae el lema entre las vecinas')
    # — general: as `check` goes
    if not r['general']:
        before = p['_antes']
        n = _lemma(p['texto'], kind, before)
        note = letters((p.get('lectura') or _reading(p['clausula'])).replace('º', ' '))
        otra = ''.join(before[len(before) - n:]) if n else ''
        if note == otra:
            out['general'] = 'la nota no afirma diferencia'
        elif n == 0 and kind in ('lectura', 'omisión'):
            out['general'] = 'el lema no se pudo identificar'
        else:
            ahead = ''.join(before[:len(before) - n] if n else before)
            behind = letters(''.join(p['_despues']))
            sitio, desde, hasta = max(_region(chain, ahead, m, behind) for m in (note, otra))
            out['region'] = round(sitio, 2)
            if sitio < 0.6:
                out['general'] = 'no sitúa el pasaje en la página'
            else:
                e_note = _fit(chain, desde, hasta, ahead, note, behind)
                out.update(ajuste=round(e_note, 2),
                           base=round(_fit(chain, desde, hasta, ahead, otra, behind), 2))
                out['general'] = ('el ajuste no llega al umbral'
                                  if e_note < (THRESHOLD if note else GAP_THRESHOLD)
                                  else 'la base encaja igual o mejor')
    return out


def check(p: dict, site: str = None) -> bool:
    vl = p['aparato']
    kind = 'v.l.' if vl else p['clase']
    reading = letters((p.get('lectura') or _reading(p['clausula'])).replace('º', ' '))
    if vl:
        if p['edicion'] == 'Be':
            return decide('v.l.', '', '', reading, '', '', footer=p['_pie_vri'])
        ref = p['referencias'].get(p['edicion'])
        if not ref:
            return False
        _, _, footer, _ = _page(p['edicion'], p['nikaya'], p['unidad'], ref)
        return decide('v.l.', '', '', reading, '', '', footer=footer)
    ref = p['referencias'].get(p['edicion'])
    if not ref:
        return False
    pag, marks, _, _ = _page(p['edicion'], p['nikaya'], p['unidad'], ref)
    before = p['_antes']
    n = _lemma(p['texto'], p['clase'], before)
    if n == 0 and p['clase'] in ('lectura', 'omisión'):
        return False                        # the lemma could not be identified
    lemma = ''.join(before[len(before) - n:]) if n else ''
    ahead = _letters_before(before[:len(before) - n] if n else before, SITE)
    kind = {'adición (inserts X)': 'adición'}.get(kind, kind)
    if site is not None:
        pag = site              # only at the site (`AT_SITE`); marks are not used there
    # `decide` looks at `SITE` letters on each side at most
    return decide(kind, ahead, letters(lemma), reading,
                  _letters_after(p['_despues'], SITE), pag, marks)


# ─────────────────────────────────────────────────── subvariants
SIMILARITY = 60       # out of 100: minimum word similarity to the lemma
BEHIND_VRI = 7      # the VRI places its call up to seven words later


def _adjust(T: list, j: int, w: str):
    """Index of `w` in `T` near `j` (normalizing the fragment preceding a
    footnote call does not always count like normalizing the whole page)."""
    for d in (0, -1, 1, -2, 2, -3, 3):
        if 0 <= j + d < len(T) and T[j + d] == w:
            return j + d
    return None


@functools.lru_cache(maxsize=512)
def _pts_calls(unit: str, ref: str):
    """From the PTS page as printed: `(words reduced to letters,
    [(letters of each footnote, [word carrying its call, …])])`."""
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import pts as pts
    from foureditions.apparatus import xml_notes
    r = (xml_notes._unit(unit).get('pts') or {}).get('ref')
    x = pts.parse_ref(r.split(' – ')[0]) if r else None
    if not x or not getattr(x, 'resolvable', False):
        return None
    p = pts.page(x.book_no, int(ref.split('.')[1]), raw=True)
    if not p:
        return None
    T = [letters(w) for w in words(pn.normalize(p.text, 'pts'))]
    notes = []
    for m in re.finditer(r'(?m)^\s*(\d+)\s+(.*(?:\n(?!\s*\d+\s).*)*)',
                         p.apparatus or ''):
        where = []
        for c in re.finditer(r'(?<=[^\W\d_])' + m.group(1) + r'(?!\d)', p.text):
            before = words(pn.normalize(p.text[:c.start()], 'pts'))
            if before:
                where.append(_adjust(T, len(before) - 1, letters(before[-1])))
        notes.append((letters(pn.normalize(m.group(2), 'pts')),
                      tuple(d for d in where if d is not None)))
    return tuple(T), tuple(notes)


@functools.lru_cache(maxsize=512)
def _bjt_calls(nikaya: str, ref: str):
    """The same for Sinhala (`{1}` is its footnote call)."""
    from foureditions.sources import bjt as bjt
    from foureditions.apparatus import collated
    from foureditions.alignment import pali_norm as pn
    vol, pag = (int(v) for v in ref.split('.'))
    p = None
    group = {'Snp': 'kn-snp', 'Khp': 'kn-khp', 'Dhp': 'kn-dhp', 'Ud': 'kn-ud', 'Iti': 'kn-iti', 'Vv': 'kn-vv', 'Pv': 'kn-pv', 'Bv': 'kn-bv', 'Cp': 'kn-cp', 'Ja': 'kn-jat', 'Nidd I': 'kn-mn', 'Nidd II': 'kn-nc', 'Tha-ap': 'kn-ap', 'Ps': 'kn-ps', 'Nett': 'kn-nett', 'Peṭ': 'kn-petk', 'Thag': 'kn-thag', 'Thig': 'kn-thig', 'Vin': 'vp', 'Dhs': 'ap-dhs', 'Vibh': 'ap-vbh', 'Dhātuk': 'ap-dhk', 'Pp': 'ap-pug', 'Kv': 'ap-kvu', 'Yam': 'ap-yam', 'Paṭṭh': 'ap-pat'}.get(nikaya, nikaya.lower())
    for a, v in collated.bjt_volumes().items():
        if collated.bjt_group(a) == group and v == vol:
            p = bjt.page(a, pag)
            if p:
                break
    if not p:
        return None

    def norm(t):
        return [letters(w) for w in words(pn.normalize(bjt.clean(t), 'bjt'))]
    T = norm(p.crudo)
    notes = []
    for note in p.apparatus:
        num = str(note.numero).split('-')[0]
        where = []
        for c in re.finditer(r'\{' + re.escape(num) + r'\}', p.crudo):
            before = norm(p.crudo[:c.start()])
            if before:
                where.append(_adjust(T, len(before) - 1, before[-1]))
        notes.append((' '.join(letters(l or '') for l, _ in note.readings),
                      tuple(d for d in where if d is not None)))
    return tuple(T), tuple(notes)


def _resembles(w: str, lemma: list) -> bool:
    from rapidfuzz import fuzz
    return bool(w) and any(w == l or fuzz.ratio(w, l) >= SIMILARITY
                           for l in lemma + [''.join(lemma)])


def _at_its_site(B: list, ia: int, ip: int, T: list, j: int):
    """Does witness word `T[j]` occupy the location of lemma `B[ia:ip]`?
    By order, like `order_route`. True / False / None (not located)."""
    mapa = _mapping(tuple(B), tuple(T))
    casan = [mapa[i] for i in range(ia, ip) if i in mapa]
    if casan:
        return j in casan
    left = next((i for i in range(ia - 1, ia - 1 - NEIGHBORS, -1) if i in mapa), None)
    right = next((i for i in range(ip, ip + NEIGHBORS) if i in mapa), None)
    if left is None or right is None:
        return None
    return mapa[left] < j < mapa[right]


def vl_routes(p: dict) -> dict:
    """A subvariant ("Eᵉ ᵛ·ˡ· X") asserts that the cited page's apparatus
    contains reading X **and attributes it to that word**. `{'pie', 'forma',
    'orden'}`:

        pie     the reading occurs in the footnotes. Does not locate it:
                99 % of readings for another word on the same page pass.
        forma   the footnote call is attached to a witness word resembling
                the lemma
        orden   that word, aligned word by word between the VRI span and
                the page, occupies the lemma's location

    VERDAD requires both form and order. Controls (`informe.md`, §31): with
    a reading from another note on the same page or a lemma shifted five
    words, both together accept 0.5 % (PTS) and 0.1 % (Sinhala).

    **In the VRI**, the base, the call is in the XML itself and occurs up to
    seven words after the annotated word: `orden` requires the VRI note to
    be within that distance —which alone cannot locate within eight words—;
    `form` is stricter than for the others: among the eight words before
    the call, the lemma must be the MOST similar to the reading."""
    from rapidfuzz import fuzz
    out = {'pie': False, 'forma': False, 'orden': False}
    R = letters((p.get('lectura') or _reading(p['clausula'])).replace('º', ' '))
    if not R:
        return out
    W = _index(p['archivo'])[0]
    k = _lemma(p['texto'], p['clase'], p['_antes']) or 1
    wi = p['_wi']
    if p['edicion'] == 'Be':
        raw = _index(p['archivo'])[3]
        chunk = _OURS.sub('', raw[p['_ini']:p['_ini'] + 1500])
        for m in _THEIRS.finditer(chunk):
            if R not in letters(m.group(1)):
                continue
            out['pie'] = True
            d = len(_words(chunk[:m.start()]))
            if d > BEHIND_VRI:
                break
            out['orden'] = True
            end = wi + d
            candidate = [letters(w) for w in W[max(0, end - 8):end]]
            n = len(words((p.get('lectura') or _reading(p['clausula'])).replace('º', ' '))) or 1
            best = max((fuzz.ratio(R, ''.join(candidate[i - n + 1:i + 1])
                                    if i - n + 1 >= 0 else candidate[i]), i)
                        for i in range(len(candidate)))[1]
            out['forma'] = best == len(candidate) - d - 1
            break
        return out
    ref = p['referencias'].get(p['edicion'])
    if not ref:
        return out
    pag = _pts_calls(p['unidad'], ref) if p['edicion'] == 'Ee' else \
        _bjt_calls(p['nikaya'], ref)
    if not pag:
        return out
    T, notes = pag
    class_rows = [n for n in notes if R in elementary.remove(n[0], ' ') or R in n[0].split()]
    out['pie'] = bool(class_rows)
    where = [j for n in class_rows for j in n[1]]
    if not where:
        return out
    lemma = [letters(w) for w in W[wi - k:wi]]
    out['forma'] = any(_resembles(T[j], lemma) for j in where)
    lo, hi, _ = _span_idx(p)
    B = [letters(w) for w in W[lo:hi]]
    out['orden'] = any(_at_its_site(B, wi - k - lo, wi - lo, list(T), j) is True
                       for j in where)
    return out


# ────────────────────────────────────────────────────────── inserts …pe…
@functools.lru_cache(maxsize=256)
def _with_mark(edicion: str, nikaya: str, unit: str, ref: str) -> tuple:
    """Words of the cited page (including the previous page's end and the
    next page's start), reduced to letters, with `¶` between them wherever
    the witness places an abbreviation mark."""
    from foureditions.apparatus import xml_notes
    t = xml_notes.page({'edicion': edicion, 'nikaya': nikaya,
                            'unidad': unit, 'referencias': {edicion: ref},
                            'aparato': False})
    if t.get('falta'):
        return ()
    txt = ' '.join(t.get(k) or '' for k in ('anterior', 'texto', 'siguiente'))
    out, previous = [], 0
    for m in _TXT_MARK.finditer(txt):
        out += [letters(w) for w in words(txt[previous:m.start()])] + [MARK]
        previous = m.end()
    return tuple(out + [letters(w) for w in words(txt[previous:])])


def pe_routes(p: dict) -> dict:
    """`inserts …pe…`: the witness places its abbreviation mark after the
    word preceding the note. Three routes; VERDAD requires two:

        general   the preceding 24 letters, by similarity, end at a mark
        orden     after word alignment of span and page, the preceding
                  word is followed by the mark
        exacto    the two exact preceding words immediately before a mark

    Control (`informe.md`, §31): shifting the note three words gives VERDAD
    in 2.5 % — a litany has a mark every two words."""
    out = {'general': False, 'orden': False, 'exacto': False}
    ref = p['referencias'].get(p['edicion'])
    if not ref:
        return out
    T = _with_mark(p['edicion'], p['nikaya'], p['unidad'], ref)
    if not T:
        return out
    try:
        out['general'] = bool(check(p))
    except Exception:
        pass
    Bp, ia, _ = tramo(p)
    B = [letters(w) for w in Bp]
    if ia < 2:
        return out
    ahead = tuple(B[ia - 2:ia])
    out['exacto'] = any(T[j] == MARK and T[j - 2:j] == ahead
                        for j in range(2, len(T)))
    sin = [n for n, w in enumerate(T) if w != MARK]
    mapa = {x: sin[y] for x, y in             # index in T, including marks
            _mapping(tuple(B), tuple(T[n] for n in sin)).items()}
    left = next((i for i in range(ia - 1, ia - 1 - NEIGHBORS, -1) if i in mapa), None)
    if left is not None:
        y, d = mapa[left], ia - 1 - left
        out['orden'] = MARK in T[y + 1:y + 2 + d]
    return out


# ────────────────────────────────────────────────────────── throughout
_UNIT = re.compile(r'<note type="collation-unit"[^>]*>')
_PB_N = re.compile(r'<pb ed="([PT])" n="(\d+)\.(\d+)"')
NEAR_CE = 150      # word distance within which another note's cited page is usable


@functools.lru_cache(maxsize=None)
def _walk(file: str) -> dict:
    """Information needed to traverse a lemma's occurrences: file words
    reduced to letters and joined into one space-separated string (with each
    word's start) for regular expression search; each unit's start; and the
    word position and identity of every page mark."""
    W, before, marks, raw = _index(file)
    Wl = [letters(w) for w in W]
    position, n = [], 1
    for w in Wl:
        position.append(n)
        n += len(w) + 1
    pags = {}
    for ed, letter in _PB.items():
        pags[ed] = []
        for off in marks[letter]:
            m = _PB_N.match(raw, marks['origen'].get((letter, off), off))
            if m:
                pags[ed].append((before[off], f'{int(m.group(2))}.{int(m.group(3))}'))
    return {'W': Wl, 'cadena': ' ' + ' '.join(Wl) + ' ', 'pos': position,
            'unidades': sorted(before[m.start()] for m in _UNIT.finditer(raw)),
            'pags': pags}


def occurrences(p: dict, near_ce: list, con_nota: set) -> tuple:
    """For a `throughout` claim (reading or omission): `(number of other
    lemma occurrences in the unit, occurrences demonstrating the reading,
    occurrences where the witness has the VRI form)`. Excludes occurrences
    with their own note for that edition. None if there is no lemma.

    **With regular expression search** (Jorge, 2026-10-11, for speed): find
    occurrences in the unit's string, then search the relevant page for
    "previous + reading + next" — the letters route. One route per other
    occurrence; the note's own location still requires two.

    Each occurrence's page: for PTS and Thai, use the VRI page mark; for
    Sinhala, the nearest note's citation (within `NEAR_CE` words)."""
    import bisect
    r = _walk(p['archivo'])
    W, ed = r['W'], p['edicion']
    k = _lemma(p['texto'], p['clase'], p['_antes'])
    R = letters((p.get('lectura') or _reading(p['clausula'])))
    if not k or (p['clase'] == 'lectura' and not R):
        return None
    wi = p['_wi']
    lemma = W[wi - k:wi]
    us = r['unidades']
    i = bisect.bisect_right(us, wi) - 1
    start, end = us[max(0, i)], us[i + 1] if i + 1 < len(us) else len(W)
    place = ' ' + ' '.join(lemma) + ' '
    total = is_ok = against = 0
    desde = r['pos'][start] - 1
    hasta = r['pos'][end] if end < len(W) else len(r['cadena'])
    at = desde - 1
    while (at := r['cadena'].find(place, at + 1, hasta)) >= 0:
        a = bisect.bisect_left(r['pos'], at + 1)
        b = a + k
        if b == wi or b in con_nota or a < 1 or b >= len(W):
            continue
        total += 1
        if ed in ('Ce', 'Ms', 'Ke'):
            # no VRI marks: use the nearest note's citation for that edition
            # (BJT page, Mahāsaṅgīti segment, Cambodian page)
            j = bisect.bisect_left(near_ce, (b, ''))
            candidate = [near_ce[x] for x in (j - 1, j) if 0 <= x < len(near_ce)]
            candidate = [c for c in candidate if abs(c[0] - b) <= NEAR_CE]
            ref = min(candidate, key=lambda c: abs(c[0] - b))[1] if candidate else None
        else:
            ms = r['pags'][ed]
            j = bisect.bisect_right(ms, (b, '~')) - 1
            ref = ms[j][1] if j >= 0 else None
        if not ref:
            continue
        anchor_chain = _page(ed, p['nikaya'], p['unidad'], ref)[0]
        ant, sig, L = W[a - 1], W[b], ''.join(lemma)

        def is_present(middle):
            return ant + middle + sig in anchor_chain
        if p['clase'] == 'omisión':
            si = is_present('') and ant + L not in anchor_chain
        else:
            si = is_present(R)
        is_ok += si
        against += (not si) and is_present(L)
    return total, is_ok, against


NOTES = output_path('informes', 'notas-del-xml.json')
NOT_DEMONSTRATED = output_path('informes', 'no-demostradas.json')


#: the notes of the round being checked, while `write_not_demonstrated` runs: three of its steps
#: ask for them and each read the whole file
_NOTES_HELD: list = []


def _stamp_of(path: str):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return path, st.st_mtime_ns, st.st_size


def _notes() -> dict:
    """For each XML note, by unit and number: its collation record key,
    whether it is `inserts …pe…`, and the reviewer's result. Produced by
    `colacionada.py --todos`."""
    import json
    if _NOTES_HELD and _NOTES_HELD[0] == _stamp_of(NOTES):
        return _NOTES_HELD[1]
    if not os.path.exists(NOTES):
        raise SystemExit(f'No está {NOTES}: lo escribe `colacionada.py --todos`.')
    with open(NOTES, encoding='utf-8') as fh:
        return json.load(fh)


def put_readings(population: list, notas: dict = None, *, replace: bool = False) -> None:
    """Restore literal readings omitted by compact XML, without adding opinions.

    Complete XML remains authoritative. The optional historical reviewer path
    retains its previous replacement behavior through ``reemplaza=True``.
    """
    if notas is None:
        if not os.path.exists(NOTES):
            return
        notas = _notes()
    for p in population:
        if not replace and (p.get('clase') != 'lectura' or p.get('lectura')):
            continue
        # the COMPLETE reading comes from the data sidecar (`readings`), not the compact
        # XML: this is the appropriate layer to ensure `COMPLETE`/`--aplica-verdad`
        # cannot deprive verification of its data.
        for sg_, x_ in ((notas.get(f"{p['unidad']}|{p['nota']}") or {}).get('lecturas')
                        or {}).items():
            # `de`: a copy of a VRI apparatus siglum (`C¹`), for
            # the reader; verification still reads only the `Be-vl` key
            if (x_.get('lectura') and not x_.get('de') and x_.get('aparato') == p.get('aparato')
                    and (sg_ == (p.get('sigla') or '').split(' ')[0]
                         or (p['edicion'] != 'Be'
                             and sg_ == p['edicion'] + ('-vl' if p['aparato'] else '')))):
                p['lectura'] = x_['lectura']
                break


#: **A marked word that is a reading of its own, with its passage as context** (Jorge, 2026-12-24;
#: docs/PLAN-peyyalas-ce.md). Where an edition writes out what the VRI abbreviates and spells the
#: marked word otherwise (`collate.HEAD_WORD_APART`), what follows the word on the page is the
#: passage, not the words the VRI has after its mark, so the letters route could never hold. It
#: holds here too if «previous word + reading + the passage's first words» is on the page **and
#: the order route places it**: the passage was read on that page, so it proves the word and not
#: the place. Measured on the 207 of the second regeneration (`measure_passages_verified`): 18 → 140
#: carried; of 413 moved three words, 10 before and after; of 48 at another repetition where the
#: edition reads as the VRI, 4 → 5. Without asking for the order, 15 of 413 moved ones passed.
PASSAGE_CONTEXT = True


@functools.lru_cache(maxsize=2)
def _passages(stamp) -> dict:
    """`{'unit|note': {siglum: the word and the first words of its passage}}`, from the sidecar."""
    try:
        notes = _notes()
    except SystemExit:
        return {}
    return {k: {e: x.get('lectura') or '' for e, x in v['desplegados'].items()}
            for k, v in notes.items() if v.get('desplegados')}


def put_passages(population: list) -> list:
    """In each reading of a marked word whose passage goes apart, the passage's first words
    (`tras`)."""
    try:
        stamp = os.path.getmtime(NOTES)
    except OSError:
        return population
    known = _passages(stamp) if PASSAGE_CONTEXT else {}
    for p in population if known else ():
        if p['clase'] != 'lectura' or p['aparato'] or p.get('dentro') is not None:
            continue
        written = (known.get(f"{p['unidad']}|{p['nota']}") or {}).get(p['edicion'], '').split()
        said = (p.get('lectura') or _reading(p['clausula'])).split()
        if said and written[:len(said)] == said and len(written) > len(said):
            p['tras'] = ' '.join(written[len(said):])
    return population


@functools.lru_cache(maxsize=1)
def _printed(stamp) -> dict:
    """`{'unit|note': the editions whose claim gives what they print}`, from the sidecar (`impreso`)."""
    try:
        notes = _notes()
    except SystemExit:
        return {}
    return {k: v['impreso'] for k, v in notes.items() if v.get('impreso')}


def put_printed(population: list) -> list:
    """Mark (`impreso`) the claims `collated.PRINTED_TEXT` let in: they were compared with the edition's text
    at their place, and pass whatever their routes say (`_of_the_routes`). A field of the claim, so that its
    verdict is not taken from a round where it had not the mark."""
    stamp = _notes_stamp()
    known = _printed(stamp) if stamp is not None else {}
    for p in population if known else ():
        key = f"{p['unidad']}|{p['nota']}"
        if p.get('dentro') is not None:
            key += f"|°{p['dentro']}|{p['edicion']}"
        if not p['aparato'] and p['clase'] in (*TEXT_CLASSES, 'in full') and p['edicion'] in known.get(key, ()):
            p['impreso'] = True
    return population


def put_reviewer(population: list, notas: dict = None) -> None:
    """For each claim, the result from `revision.py`: `confirmada`,
    `desmentida`, `no concluyente` or `''` (not examined)."""
    notas = notas if notas is not None else _notes()
    put_readings(population, notas, replace=True)
    for p in population:
        e_ = notas.get(f"{p['unidad']}|{p['nota']}|°{p['dentro']}|{p['edicion']}"
                       if p.get('dentro') is not None
                       else f"{p['unidad']}|{p['nota']}") or {}
        witness_claim = e_.get('revisor') or {}
        mios = [v for s, v in witness_claim.items()
                if s.split('-')[0] == p['edicion'] and ('-vl' in s) == p['aparato']]
        # multiple items (two `v.l.` of one edition in the note): use the worst
        p['revisor'] = next((x for x in ('desmentida', 'no concluyente',
                                         'confirmada') if x in mios), '')


#: **The printed page, one more route** (Jorge, 2026-12-08: «inicia la etapa 2»): a reading the
#: edition's printed page has at the note's place, checked deterministically
#: (`verification/ee_validators.py`, `editorial/cotejo/pagina-confirmada.json`), counts as a
#: route beside the three: with one of them it stands with `agree2`, with two `agree3`; alone it
#: is «solo la reconstruye un camino: página». Matched on unit, place (base position of the
#: lemma's last word, since 2026-12-22: the notes' numbers and order change) and edition, the
#: reading's letters equal; the edition's own reading only, not an
#: apparatus v.l.
#: **Off since 2026-12-13** (see `collated.RECOVER_CHECKED`).
PRINTED_PAGE = False
PAGE_ROUTE = 'página'


@functools.lru_cache(maxsize=1)
def confirmed_by_page() -> dict:
    """(unit, base position, edition) → the confirmed reading's letters."""
    path = project_path('editorial', 'cotejo', 'pagina-confirmada.json')
    if not os.path.exists(path):
        return {}
    import json
    with open(path, encoding='utf-8') as fh:
        return {(x['unidad'], x['posicion'], x['testigo']): letters(x['lectura'])
                for x in json.load(fh)['lecturas'] if x.get('posicion') is not None}


def _place(p: dict) -> int | None:
    """The base position of the claim's note, as its `<app>` writes it."""
    from foureditions.apparatus.unknown import site_of
    position = site_of(_index(p['archivo'])[3][p['_ini']:p['_fin']])[1]
    return int(position) if position else None


def by_page(p: dict) -> bool:
    """Whether the printed page confirmed this claim (`PRINTED_PAGE`)."""
    if not PRINTED_PAGE or p.get('aparato') or p.get('clase') != 'lectura' or p.get('dentro') is not None:
        return False
    table = confirmed_by_page()
    if not table:
        return False
    want = table.get((p.get('unidad'), _place(p), p.get('edicion')))
    return bool(want) and want == letters(p.get('lectura') or '')


def one_by_one(p: dict) -> bool:
    """Whether this claim is in the short list checked one by one on the page
    (`collated.ONE_BY_ONE`): a reading with the same letters, or the omission of the lemma."""
    if p.get('aparato') or p.get('dentro') is not None or p.get('clase') not in ('lectura', 'omisión'):
        return False
    from foureditions.apparatus.collated import confirmed_one_by_one
    table = confirmed_one_by_one()
    if not any(u == p.get('unidad') for u, _, _ in table):
        return False
    want = table.get((p.get('unidad'), _place(p), p.get('edicion')))
    if want is None or bool(want) != (p['clase'] == 'lectura'):
        return False
    return not want or letters(want) == letters(p.get('lectura') or '')


#: **A reading the collation read and scored enters without the routes** (Jorge, 2026-12-10:
#: «Las lecturas que vienen con buen puntaje de procedimientos deterministas que en esencia son
#: fieles, no deberían pasar por el verificador. El verificador debería activarse por puntaje y
#: por categoría»; «1, las de comprobación literal; umbral 0,93»; «sí, impleméntalo»). A reading
#: (class `lectura`, not of an apparatus) whose word address the collation checked literally on
#: the witness's sheet (`at-check="literal"`) and whose reliability score (`collated.puntaje`,
#: kept in the sidecar as `puntajes`) reaches `collated.THRESHOLD`, passes whatever its routes
#: say —unless the address method puts it in another repetition of the passage
#: (`repetition.address_site` says `base`): that one the routes decide, as before. The routes are
#: still asked, so that the concordance written (`agree2`, `agree3`) is the one they found.
#: Measured on the fabricated bench (35 units × 2 seeds, readings and additions with the score
#: at the threshold): enter 1,302 valid more and 53 not valid; precision 99.26 % → 99.03 %. Of
#: the corpus readings it set aside, 6,585 had a literal address (2026-12-10).
#: **Off since 2026-12-13** (see `collated.RECOVER_CHECKED`).
DETERMINISTIC = False


@functools.lru_cache(maxsize=2)
def _scores(stamp) -> dict:
    """`{'unit|note': {siglum: score}}` from the sidecar (`stamp`: its modification time)."""
    try:
        notes = _notes()
    except SystemExit:
        return {}
    return {k: v.get('puntajes') or {} for k, v in notes.items()}


def deterministic(p: dict) -> bool:
    """Does the claim enter without its routes (`DETERMINISTIC`)? Which of the rule's four
    conditions stopped a claim is kept too (`DECISIONS`, `previa: …`): the log writes it for
    the claims set aside."""
    if not DETERMINISTIC:
        return False
    if p.get('aparato') or p.get('clase') != 'lectura':
        DECISIONS[id(p)] = ('previa: no es lectura de la edición', None, None)
        return False
    if (p.get('direccion') or {}).get('at-check') != 'literal':
        DECISIONS[id(p)] = (f"previa: dirección {(p.get('direccion') or {}).get('at-check')}",
                            None, None)
        return False
    try:
        stamp = os.path.getmtime(NOTES)
    except OSError:
        DECISIONS[id(p)] = ('previa: sin registro de notas', None, None)
        return False
    from foureditions.apparatus.collated import THRESHOLD
    q = (_scores(stamp).get(f"{p['unidad']}|{p['nota']}") or {}).get(p['edicion'])
    if q is None or q < THRESHOLD:
        DECISIONS[id(p)] = ('previa: sin puntaje' if q is None else 'previa: puntaje bajo el umbral',
                            None, q)
        return False
    from foureditions.verification import repetition
    repetition.LAST.clear()
    try:
        said = repetition.address_site(p, _span_idx(p)[2])
    except Exception as e:     # an address that cannot be read: the routes decide
        said = f'error: {type(e).__name__}'
    DECISIONS[id(p)] = (said, repetition.LAST.get('here'), q)
    return said not in ('base',) and not said.startswith('error')


#: **The rule's decisions, round by round** (Jorge, 2026-12-10: «sí, añade el registro por
#: ronda»): of every claim the rule weighed (literal address, score at the threshold), what the
#: address method said, its context score, the reading's score and the verdict, written by
#: `write_not_demonstrated` to `DECISIONS_LOG`, one JSON line per claim, with the round. Measured
#: after the regeneration of 2026-12-10: 98 readings it would let in at the end were set aside in
#: a round, cause unknown. A file whose verdicts a round reuses (`memoized_verdicts`) is not
#: weighed again and adds no line that round.
DECISIONS: dict = {}
#: the decisions of each file's verdicts, under the same key as `_FILE_VERDICTS`: a file
#: unchanged since the last round is not verified again, and its decisions are those it had
_FILE_DECISIONS: dict = {}
DECISIONS_LOG = output_path('informes', 'regla-determinista.jsonl')
_ROUND = [0]


def _of_the_routes(p: dict, r, con_revisor: bool = False) -> tuple:
    """Verdict on a textual claim given its three routes (and the printed page, `by_page`)."""
    if one_by_one(p):       # read on the page itself: two routes at least, as any that passes
        return True, '', max(2, sum((r or {}).values()))
    if p.get('impreso'):    # by the edition's own text; the routes counted are those it has
        return True, '', sum((r or {}).values())
    det = deterministic(p)
    if r is None:
        if det:
            return True, '', 0
        return False, 'no hay página, lema o vecinas con que reconstruirla', 0
    if by_page(p):
        r = {**r, PAGE_ROUTE: True}
    cuantos = sum(r.values())
    if det:
        return True, '', cuantos
    if cuantos < 2:
        return False, ('ningún camino la reconstruye' if not cuantos else
                       'solo la reconstruye un camino: '
                       + next(c for c in (*ROUTES, PAGE_ROUTE) if r.get(c))), cuantos
    if p.get('_otra_repeticion'):
        return False, ('la forma de la nota está en otra repetición de la página; '
                       'en la suya el testigo lee como la base'), cuantos
    if con_revisor and p.get('revisor') in ('desmentida', 'no concluyente'):
        return False, ('el revisor la desmiente' if p['revisor'] == 'desmentida'
                       else 'el revisor no llega a confirmarla'), cuantos
    return True, '', cuantos


#: **Eᵉ's printed introduction on the SN's opening «Sāvatthinidānaṃ»** (Jorge, 2026-12-08:
#: option 1 of three). Feer prints the sutta's title, then «1-2 Sāvatthi ║», then «Tatra ║
#: voca ║»: neither the title nor the «tatra voca» is the base's neighbour, so the letters and
#: general routes cannot carry the reading (of 60 measured in SN III, 45 carried by order alone
#: and 10 by none). Here the claim passes with two checks: (1) its printed address is
#: `literal` on the page it cites, and (2) that page has a line which is an introduction by
#: `collate._NIDANA_LINE` (the line begins with the form, closed by «║» or «.») and reads
#: what the note says. **Limitation**: (2) is the rule that made the reading, so it is not
#: independent of the collation in the sense of the other routes. Only for Eᵉ readings, in
#: the SN, on the base's «sāvatthinidānaṃ».
#: **Off since 2026-12-13** (see `collated.RECOVER_CHECKED`).
NIDANA_ROUTE = False


def _nidana_route(p: dict) -> bool:
    """Whether a reading of Eᵉ on the opening «Sāvatthinidānaṃ» is the page's printed
    introduction (`NIDANA_ROUTE`)."""
    if not (NIDANA_ROUTE and p.get('edicion') == 'Ee' and p.get('nikaya') == 'SN'
            and not p.get('aparato') and p.get('clase') == 'lectura'):
        return False
    before = p.get('_antes') or []
    if not before or not letters(before[-1]).startswith(letters('sāvatthinidān')):
        return False
    d = p.get('direccion') or {}
    m = re.fullmatch(r'(SN [IV]+) (\d+)#\d+(?:-\d+)?', d.get('at') or '')
    if not m or d.get('at-check') != 'literal':
        return False
    reading = letters(p.get('lectura') or '')
    if not reading:
        return False
    from foureditions.alignment import collate as co
    from foureditions.sources import pts
    pn = co.pn
    book = next((b for b in pts.books() if b.abbr == m.group(1)), None)
    page = pts.page(book.book_no, int(m.group(2))) if book else None
    if page is None:
        return False
    for line in page.text.split('\n'):
        x = co._NIDANA_LINE.match(line)
        if x and letters(pn.normalize(re.sub(r'[\s║]+', ' ', x.group('intro')), 'pts')) == reading:
            return True
    return False


#: **Editions whose `in full in part` is verified** (Jorge, 2026-12-24: «hay que decidir por
#: clases»), by the three routes of `in_full`, all three asked for. Fabricated and passing them, 170
#: of 170 outside the units they were set on; a passage `in full` without a mark of the edition's own
#: stays without a method (357 of 367).
#: Sᵉ, Kᵉ and Eᵉ since 2026-12-25, measured in the same way (`measure_in_full_truth --edition`): 245 of 246, 228
#: of 228 and 244 of 245; of 456 notes moved three words, none passes. Mᵉ is not measured.
IN_PART = ('Ce', 'Se', 'Ke', 'Ee')


@functools.lru_cache(maxsize=8)
def _abbreviations(file: str) -> tuple:
    """Before which words of the file (`_index`) the VRI abbreviates, in order."""
    import bisect
    _, before, _, raw = _index(file)
    points = sorted(before)
    noted = sorted((m.start(), m.end()) for x in (_OURS, _THEIRS) for m in x.finditer(raw))
    out = []
    for m in _TXT_MARK.finditer(raw):
        i = bisect.bisect_right(noted, (m.start(), len(raw))) - 1
        if i >= 0 and m.start() < noted[i][1]:
            continue                    # inside a note, ours or the VRI's
        k = bisect.bisect_right(points, m.start()) - 1
        out.append(before[points[k]] + len(_words(raw[points[k]:m.start()])) if k >= 0
                   else len(_words(raw[:m.start()])))
    return tuple(out)


def passage_claim(p: dict) -> dict | None:
    """The claim `in_full.routes` asks about, from a claim `in full` of the XML; `None` where the
    edition or the class has no method (`IN_PART`) or the note does not say the passage's pages."""
    import bisect
    from foureditions.verification import in_full
    said = p.get('pasaje') or {}
    if p['edicion'] not in IN_PART or said.get('full') != 'partial' or not (
            said.get('full-words') and said.get('full-from') and said.get('full-to')):
        return None
    k = _lemma(p['texto'], 'lectura', p['_antes'])
    start = (said.get('reading') or '').split()[k:]
    if not k or not start:
        return None
    W, wi, marks = p['_W'], p['_wi'], _abbreviations(p['archivo'])
    side = 2 * in_full.SPAN

    def marked(lo: int, hi: int) -> list:
        out, here = [], marks[bisect.bisect_left(marks, lo):bisect.bisect_right(marks, hi)]
        for n in range(lo, hi):
            if n > lo and n in here:
                out.append(MARK)
            out.append(letters(W[n]))
        return out
    return {'before': marked(max(0, wi - side), wi), 'after': marked(wi, min(len(W), wi + side)),
            'start': [letters(w) for w in start[:in_full.SIDE]], 'words': int(said['full-words']),
            'from': said['full-from'], 'to': said['full-to']}


#: how each edition's page is written in the note: what comes before its number, and the number
_REF = {'Se': re.compile(r'(\d+):(\d+)'), 'Ke': re.compile(r'Kh (\d+):(\d+)'), 'Ee': re.compile(r'(.+?) ?(\d+)')}


@functools.lru_cache(maxsize=256)
def _page_text(edition: str, unit: str, volume: str, number: int) -> str | None:
    """One page as the edition's file has it; None if there is none."""
    from foureditions.apparatus import xml_notes
    ref = f"{'1' if edition == 'Ee' else volume}.{number}"      # Eᵉ's volume is that of the unit
    t = xml_notes.page({'edicion': edition, 'nikaya': '', 'unidad': unit, 'referencias': {edition: ref},
                        'aparato': False})
    return None if t.get('falta') else t.get('texto') or ''


@functools.lru_cache(maxsize=64)
def _edition_words(edition: str, unit: str, first: str, last: str) -> tuple | None:
    """As `in_full.page_words`, of Sᵉ, Kᵉ or Eᵉ; None where a page the note names is not found."""
    a, b = (_REF[edition].fullmatch(x) for x in (first, last))
    if not a or not b or a[1] != b[1] or int(b[2]) < int(a[2]):
        return None
    texts = [_page_text(edition, unit, a[1], n) for n in range(int(a[2]) - 1, int(b[2]) + 2)]
    if None in texts[1:-1]:
        return None
    from foureditions.verification import in_full
    return in_full.words_of(' '.join(x or '' for x in texts))


def passage_routes(p: dict) -> dict | None:
    """What each route of `in_full` says of a passage written out, or `None` without a method."""
    from foureditions.verification import in_full
    claim = passage_claim(p)
    if not claim or p['edicion'] == 'Ce':
        return in_full.routes(claim) if claim else None
    page = _edition_words(p['edicion'], p['unidad'], claim['from'], claim['to'])
    return in_full.routes(claim, page) if page else dict.fromkeys(in_full.ROUTES, False)


def own_verdict(p: dict) -> tuple | None:
    """The verdict on a claim of the works collated on their own path (`own_path`), or None: there each
    note was reconstructed at its place when it was made, and its score says whether it was. The routes of
    this module look for the reading on the page it cites, where the formula stands many times."""
    from foureditions.alignment import own_path
    if p.get('aparato') or not own_path.covers(p.get('unidad', ''), p.get('edicion', '')):
        return None
    from foureditions.apparatus.collated import THRESHOLD
    try:
        stamp = os.path.getmtime(NOTES)
    except OSError:
        return False, own_path.UNPROVED, 0
    q = (_scores(stamp).get(f"{p['unidad']}|{p['nota']}") or {}).get(p['edicion'])
    if p.get('impreso') and (q is None or q < THRESHOLD):
        return True, '', 0
    return (True, '', 2) if q is not None and q >= THRESHOLD else (False, own_path.UNPROVED, 0)


def verdict(p: dict, con_revisor: bool = False) -> tuple:
    """`(VERDAD?, reason for failure, number of accepting routes)`. Here
    VERDAD is the internal name for acceptance by two or more routes (double
    or triple concordance; Jorge, 2026-11-11: not a demonstrated truth).
    The original definition (2026-10-10):

    > A note is VERDAD if and only if its claim alone can be reconstructed
    > from the sources that generated it, at the location it cites,
    > by at least two distinct methods yielding the same result.

    **Readings, omissions and additions: any two of the three routes**
    (`caminos`). Measured against fabricated ground truth (`calidad-aparato/
    mide_metodos.py`, `informe.md` §18): 0.3 % / 0.2 % / 0 % unfaithful claims
    among those rated VERDAD, recovering 91.7 % / 75.6 % / 97.8 % of faithful ones.

    **Subvariants**: both form and order (`vl_routes`). **`inserts …pe…`**:
    two of three (`pe_routes`). **`in full`**: `impreso`, `passage_routes`, or no method and NO
    (`informe.md`, §31). `throughout` is checked by `verdicts`, which
    has the entire population.

    `con_revisor` additionally requires `revision.py` neither to contradict
    the claim nor to leave it inconclusive, if examined."""
    kind = p['clase']
    own = own_verdict(p)
    if own is not None:
        return own
    if not p['aparato'] and kind in TEXT_CLASSES:
        got = _of_the_routes(p, caminos(p), con_revisor)
        if not got[0] and _nidana_route(p):
            return True, '', 2
        return got
    try:
        if p['aparato']:
            r = vl_routes(p)
            routes = r['forma'] + r['orden']
            if not (r['forma'] and r['orden']):
                return False, (
                    'la lectura no está en el aparato de la página citada'
                    if not r['pie'] else
                    'la nota al pie está, pero su llamada no se sitúa en el lema'
                    if not (r['forma'] or r['orden']) else
                    'la llamada solo se sitúa en el lema por '
                    + ('la forma' if r['forma'] else 'el orden')), routes
        elif kind == 'in full':
            r = passage_routes(p)
            if p.get('impreso'):            # by the edition's own text (`collated.PRINTED_IN_FULL`)
                return True, '', sum((r or {}).values())
            if r is None:
                return False, 'no hay método que demuestre «escribe entero» en su sitio', 0
            routes = sum(r.values())
            if not all(r.values()):
                return False, 'no pasa los tres caminos del pasaje escrito en parte', routes
        else:                               # inserts …pe…
            r = pe_routes(p)
            routes = sum(r.values())
            if routes < 2:
                return False, 'la marca del testigo no se demuestra en ese sitio', routes
    except Exception:                       # an unreadable page
        return False, 'no se demuestra en la página que la nota cita', 0
    if con_revisor and p.get('revisor') in ('desmentida', 'no concluyente'):
        return False, ('el revisor la desmiente' if p['revisor'] == 'desmentida'
                       else 'el revisor no llega a confirmarla'), routes
    return True, '', routes


ROUNDS = 3      # number of rechecks using newly demonstrated neighbors
# Demonstrated neighbors are implemented but DISABLED (2026-10-11; `informe.md`, §30).
# In the benchmark, 2 % of newly accepted readings are wrong; in the
# corpus, of 20 randomly selected and inspected in rows, 14 hold at their location,
# 4 do not and 2 are unreadable. Enabling this requires Jorge's decision.
NEIGHBORING = False


def with_neighbors(W: list, lo: int, hi: int, a: int, b: int, changes: list) -> tuple:
    """Span `W[lo:hi]` with this witness's ALREADY DEMONSTRATED notes applied,
    and the resulting location of lemma `W[a:b]`: `(words, start, end)`.

    `changes` contains ordered `(start, end, witness words)` tuples in `W`
    indices: a reading replaces `W[start:end]`, an omission removes it
    (empty list), and an addition inserts at a point (`start == end`).
    No change overlapping the lemma is applied."""
    out, i, ia, ip = [], lo, None, None
    for start, end, toks in changes:
        if start < lo or end > hi or (start < b and end > a) or start < i:
            continue                        # outside the span, or overlaps the lemma
        while i < start:
            if i == a:
                ia = len(out)
            if i == b and ip is None:
                ip = len(out)
            out.append(W[i])
            i += 1
        if start == b and ip is None:
            ip = len(out)                   # this follows the lemma
        out += toks
        i = end
    while i < hi:
        if i == a:
            ia = len(out)
        if i == b and ip is None:
            ip = len(out)
        out.append(W[i])
        i += 1
    return out, ia, ip


def _what_it_carries(p: dict) -> tuple:
    """`(start, end, words)` of a demonstrated claim, for use as a neighbor:
    which file words it covers and what the witness has instead."""
    k = _lemma(p['texto'], p['clase'], p['_antes'])
    return (p['_wi'] - k, p['_wi'],
            [] if p['clase'] == 'omisión' else words((p.get('lectura') or _reading(p['clausula']))))


def verdicts(population: list, con_revisor: bool = False, known: dict = None) -> list:
    """Verdict for each claim in `pob`, in order: `(VERDAD?, reason for
    failure)`. Apply `verdict` to each, plus **demonstrated neighbors** for
    readings (Jorge, 2026-10-10; `informe.md`, §29).

    Most losses occurred when an adjacent word also varied in the witness:
    "previous + reading + next" is absent because the previous word also
    differs from the VRI. Readings not rated VERDAD get another chance with
    neighbors **as supplied by another note of that witness that independently
    received VERDAD**: apply only demonstrated notes to the span, then retry
    letters and order, the same two unchanged routes. Work in rounds: a newly
    demonstrated note becomes a usable neighbor in the next round.

    **Only where the neighbor actually changes**: a demonstrated claim must
    lie within `NEIGHBORS` words of the lemma. Otherwise the span is unchanged
    and there is nothing new to test. Order is decided as usual, by reading
    the witness AT THAT LOCATION: an initial version inserted the reading in
    the span and required a contiguous match against the page, which matched
    another repetition of the formula (of 20 inspected in rows, at least 4
    had the VRI word at their location; the benchmark cannot detect this,
    since its alterations do not repeat).

    **An undemonstrated note is never used.** This distinguishes the method
    from reconstructing the span with all notes, which accepted false pairs
    that compensated for each other (§20): here a false note cannot become
    a neighbor. Each note is still checked alone —its reading, at its
    location—; only the context is borrowed.

    Measured in the benchmark in this form: reading recovery rises from
    91.7 % to 93.3 %, with 3 wrong among 134 newly accepted claims. **This
    does not hold in the corpus**, so it is disabled (`NEIGHBORING`): applying
    demonstrated notes shifts alignment of the whole span against the page;
    in formulaic text, order then reads another repetition. **Readings only**:
    omissions and additions already performed worse in the benchmark."""
    # `known`: index → verdict of claims VERIFIED in an earlier round and unchanged
    # (`memoized_verdicts`); they are not recomputed, but their positions still count for
    # the `throughout` of the others
    known = known or {}
    cam, out = {}, []
    for n, p in enumerate(population):
        if n in known:
            out.append(known[n])
            continue
        own = own_verdict(p)
        if own is not None:
            out.append(own)
            continue
        es_texto = not p['aparato'] and p['clase'] in TEXT_CLASSES
        if es_texto:
            cam[id(p)] = caminos(p)
        out.append(_of_the_routes(p, cam.get(id(p)), con_revisor) if es_texto
                   else verdict(p, con_revisor))
    # `throughout`: beyond its own location, all other occurrences of the lemma
    near_ce = collections.defaultdict(list)
    con_nota = collections.defaultdict(set)
    for p in population:
        for e_ in ('Ce', 'Ms', 'Ke'):
            if e_ in p['referencias']:
                near_ce[(p['archivo'], e_)].append((p['_wi'], p['referencias'][e_]))
        con_nota[(p['archivo'], p['edicion'])].add(p['_wi'])
    for v in near_ce.values():
        v.sort()
    for n, p in enumerate(population):
        if n in known or not out[n][0] or p['aparato'] or 'throughout' not in p['clausula'] \
                or p['clase'] not in ('lectura', 'omisión'):
            continue
        x = occurrences(p, near_ce[(p['archivo'], p['edicion'])],
                        con_nota[(p['archivo'], p['edicion'])])
        if x is None:
            continue
        total, is_ok, against = x
        if against:
            out[n] = (False, f'`throughout`: en {against} de sus otras {total} '
                             'apariciones el testigo trae la forma de la VRI', out[n][2])
        elif is_ok < total:
            out[n] = (False, f'`throughout`: la lectura solo se demuestra en '
                             f'{is_ok} de sus otras {total} apariciones', out[n][2])
    # demonstrated neighbors, for readings that did not pass
    por = collections.defaultdict(list)
    for n, p in enumerate(population):
        if id(p) in cam and cam[id(p)] is not None:
            por[(p['archivo'], p['edicion'])].append(n)
    for _ in range(ROUNDS if NEIGHBORING else 0):
        nuevas = 0
        for (file, edition), ns in por.items():
            W = _index(file)[0]
            changes = sorted(_what_it_carries(population[n]) for n in ns if out[n][0])
            if not changes:
                continue
            won = []
            for n in ns:
                p = population[n]
                if out[n][0] or p['clase'] != 'lectura' or \
                        out[n][1].startswith('el revisor'):
                    continue
                lo, hi, k = _span_idx(p)
                a, b = p['_wi'] - k, p['_wi']
                near = [c for c in changes if lo <= c[0] and c[1] <= hi
                         and not (c[0] < b and c[1] > a)]
                # only if a neighbor actually changes: a demonstrated claim within reach
                # of the order route (`NEIGHBORS` words on either side of the lemma)
                if not any(c[1] >= a - NEIGHBORS and c[0] <= b + NEIGHBORS
                           for c in near):
                    continue
                B, ia, ip = with_neighbors(W, lo, hi, a, b, near)
                if ia is None or ip is None or ia < 1 or ip >= len(B):
                    continue
                anchor_chain, _, _, T = _page(edition, p['nikaya'], p['unidad'],
                                       p['referencias'][edition])
                Bl = [letters(w) for w in B]
                lemma, reading = ''.join(Bl[ia:ip]), letters((p.get('lectura') or _reading(p['clausula'])))
                r = cam[id(p)]
                si = ((r['letras'] or letter_route('lectura', Bl[ia - 1], lemma,
                                                    reading, Bl[ip], anchor_chain))
                      + (r['orden'] or order_route(
                          Bl, ia, ip, reading, [letters(w) for w in T]) is True)
                      + r['general'])
                if si >= 2:
                    won.append(n)
            for n in won:               # this round's results become usable in the next
                out[n] = (True, 'por la vecina de una nota ya demostrada', 2)
            nuevas += len(won)
        if not nuevas:
            break
    return out


_FILE_VERDICTS: dict = {}


def memoized_verdicts(population: list, con_revisor: bool = False) -> list:
    """Like `verdicts(pob, con_revisor)`, but **without reprocessing an
    unchanged XML file** (Jorge, 2026-10-15: "I cannot wait half an hour
    for every change").

    A claim's verdict depends only on its file —its VRI text, pages and
    other notes for `throughout`—, and `verdicts` processes each file
    completely; thus a file's computed results remain valid while its bytes
    are unchanged. `colacionada --todos` verifies XML after every filter
    round and again when marking it: many files arrive unchanged, and the
    final XML was checked twice in succession. The cache belongs to this
    process: no execution uses another execution's cache."""
    import hashlib
    por_archivo = collections.OrderedDict()
    for n, p in enumerate(population):
        por_archivo.setdefault(p['archivo'], []).append(n)
    out = [None] * len(population)
    keys = {}
    for file, ns in por_archivo.items():
        path = os.path.join(os.path.dirname(OUTPUT), file + '.mul.xml')
        with open(path, 'rb') as fh:
            fingerprint = hashlib.sha1(fh.read()).hexdigest()
        keys[file] = (file, fingerprint, bool(con_revisor), bool(NEIGHBORING),
                           hashlib.sha1(repr([(population[n]['unidad'], population[n]['nota'],
                                               population[n]['edicion'], population[n]['aparato'],
                                               population[n]['clausula'], population[n].get('lectura'),
                                               population[n].get('tras'), population[n].get('impreso'),
                                               population[n].get('revisor') if con_revisor else None) for n in ns]
                                             ).encode()).hexdigest())
    # distribute remaining work across cores, one file per task, largest
    # first (2026-10-16): each file is independent of the others
    falta = sorted((a for a in por_archivo if keys[a] not in _FILE_VERDICTS),
                   key=lambda a: -len(por_archivo[a]))
    global _TASKS
    _TASKS = {}
    stamp = _notes_stamp()
    for a in falta:
        pa = [population[n] for n in por_archivo[a]]
        known = {} if (NEIGHBORING or not SKIP_VERIFIED) else {
            i: _CLAIM_STATE[k] for i, k in enumerate(map(_claim_key, pa))
            if _CLAIM_STATE.get(k, (False,))[0]}
        if SKIP_VERIFIED and not NEIGHBORING and SAME_NOTE:
            for i, q in enumerate(pa):
                if i in known or 'throughout' in q['clausula']:
                    continue
                got = _NOTE_STATE.get(_same_note_key(q, stamp))
                if got and got[0]:
                    known[i] = got
        _TASKS[a] = (pa, con_revisor, known)
    try:
        cores = min(len(falta), CORES or workers('FOUREDITIONS_VERIFY_CORES'))
        if cores > 1:
            import concurrent.futures
            import gc
            import multiprocessing
            # what the children inherit is not touched by the collector, so its pages stay shared
            gc.collect()
            gc.freeze()
            try:
                # a child killed (memory) raises `BrokenProcessPool` instead of leaving the round
                # waiting forever for its task, as `multiprocessing.Pool` did (2026-11-22)
                with concurrent.futures.ProcessPoolExecutor(
                        cores, mp_context=multiprocessing.get_context('fork')) as pool:
                    bins = _bins(falta, {a: len(por_archivo[a]) for a in falta}, cores) \
                        if BY_BOOK else [[a] for a in falta]
                    for done in pool.map(_verdicts_of_bin, bins):
                        for file, vs, decided in done:
                            _FILE_VERDICTS[keys[file]] = vs
                            _FILE_DECISIONS[keys[file]] = decided
            finally:
                gc.unfreeze()
        else:
            for file in falta:
                _, vs, decided = _verdicts_of(file)
                _FILE_VERDICTS[keys[file]] = vs
                _FILE_DECISIONS[keys[file]] = decided
    finally:
        _TASKS = {}
    for file, ns in por_archivo.items():
        for n, d in zip(ns, _FILE_DECISIONS.get(keys[file]) or ()):
            if d is not None:
                DECISIONS[id(population[n])] = d
        for n, v in zip(ns, _FILE_VERDICTS[keys[file]]):
            out[n] = v
            if SKIP_VERIFIED and v[0] and 'throughout' not in population[n]['clausula']:
                _CLAIM_STATE[_claim_key(population[n])] = v      # VERIFIED
                if SAME_NOTE:
                    k = _same_note_key(population[n], stamp)
                    if k is not None:
                        _NOTE_STATE[k] = v
    return out


#: **A claim VERIFIED in an earlier round is not verified again if it arrives unchanged**
#: (Jorge, 2026-11-22: «state = VERIFIED y state = NON-VERIFIED»). Filter rounds rebuild files
#: whose other claims did not change; a claim's verdict depends only on its own fields and on
#: the VRI and witness texts, which do not change between rounds — except `throughout`, which
#: also looks at where the file's other notes are, and is always verified again. The state
#: belongs to this process (the parent lives through all rounds). Unknown or NON-VERIFIED
#: claims are verified as before.
SKIP_VERIFIED = True
_CLAIM_STATE: dict = {}
#: positional or derived fields that change between rounds without changing the claim
_VOLATILE = frozenset({'nota', '_ini', '_fin', '_W', '_antes', '_despues', 'q'})


#: **A claim VERIFIED keeps its verdict while its note and edition are the same** (Jorge,
#: 2026-12-11: «aplica el arreglo»). Between rounds the collation does not change; only other
#: witnesses leave, and then the composer trims the note's lemma to what the remaining ones
#: need (`collated.trim_note`): the claim's reading and word address are narrowed, or the
#: address is dropped when it does not map word for word (`trim_address`). The claim changed,
#: so `_claim_key` verified it again, now without an address: the rule did not apply and the
#: routes found nothing. Measured on abh03m9, s0201m and vin02m3 (2026-12-11): 7 readings the
#: rule let in in round 1 were set aside in round 2 so. Same note: the unit, the collation
#: record's note key and `inserts …pe…` (as `NOT_DEMONSTRATED` keys them), the edition, whether
#: it is apparatus, and the claim's class.
SAME_NOTE = True
_NOTE_STATE: dict = {}


@functools.lru_cache(maxsize=2)
def _same_note_keys(stamp) -> dict:
    """`{'unit|note[|°inner|siglum]': (record key, inserts …pe…?)}` from the sidecar."""
    try:
        notes = _notes()
    except SystemExit:
        return {}
    return {k: (v.get('k'), bool(v.get('pe'))) for k, v in notes.items()}


def _notes_stamp():
    try:
        return os.path.getmtime(NOTES)
    except OSError:
        return None


def _same_note_key(p: dict, stamp=None):
    """What `SAME_NOTE` identifies a claim by, or `None` without the sidecar's note."""
    if stamp is None:
        stamp = _notes_stamp()
    if stamp is None:
        return None
    got = _same_note_keys(stamp).get(
        f"{p['unidad']}|{p['nota']}|°{p['dentro']}|{p['edicion']}"
        if p.get('dentro') is not None else f"{p['unidad']}|{p['nota']}")
    if got is None or got[0] is None:
        return None
    return (p['unidad'], got[0], got[1], p['edicion'], bool(p['aparato']), p['clase'])


def _claim_key(p: dict) -> str:
    """What identifies a claim between rounds: every field but its note number and its byte
    positions (renumbered and shifted when other notes leave)."""
    return repr(sorted((k, v) for k, v in dict.items(p) if k not in _VOLATILE))


CORES = None      # verification process count, for the measurements; None = the collation's (three)
#: memory one verification process adds to what it shares with the parent (GB); measured
#: 2026-11-22, phase 2 of the verification's memory. The measurements limit their processes to what
#: fits in the available memory, keeping `MEMORY_RESERVE` for the rest of the machine; the collation
#: works always with three (Jorge, 2026-12-26).
PER_PROCESS_GB = 1.7
MEMORY_RESERVE_GB = 3.0


def _env_cores():
    v = os.environ.get('FOUREDITIONS_VERIFY_CORES')
    return int(v) if v and v.isdigit() and int(v) > 0 else None


def _cores_that_fit() -> int:
    """How many verification processes the available memory holds (at least 1)."""
    try:
        with open('/proc/meminfo') as fh:
            info = {l.split(':')[0]: int(l.split()[1]) for l in fh}
        free = info['MemAvailable'] / 1048576
    except (OSError, KeyError, ValueError):
        return os.cpu_count() or 1
    return max(1, int((free - MEMORY_RESERVE_GB) / PER_PROCESS_GB))
_TASKS: dict = {}


#: **One child per book's files** (2026-11-22, phase 2): a child keeps the edition text it
#: has read; given files of every book, each of the four ended up holding nearly the whole
#: corpus. Files are grouped by book (`_book_of`) and the groups packed into one list per
#: child, largest first; a group larger than a child's share is split.
BY_BOOK = True


def _book_of(file: str) -> str:
    """The book whose edition text a file's claims read: DN/MN/SN/AN by nikāya, each
    Khuddaka book apart (the two Apadāna files and the two Jātaka files together), the
    Vinaya, and each Abhidhamma file group."""
    if file.startswith(('s01', 's02', 's03', 's04', 'vin')):
        return file[:3]
    if file in ('s0510m1', 's0510m2'):
        return 's0510'
    if file in ('s0513m', 's0514m'):
        return 'ja'
    if file.startswith('abh03m'):
        n = int(file[6:])
        return 'yam' if 4 <= n <= 6 else 'patth' if n >= 7 else file
    return file


def _bins(files: list, weight: dict, cores: int) -> list:
    """`cores` lists of files: whole books, longest-processing-time packing."""
    groups = collections.defaultdict(list)
    for f in files:
        groups[_book_of(f)].append(f)
    share = sum(weight.values()) / cores
    pieces = []
    for fs in groups.values():
        piece, w = [], 0
        for f in sorted(fs, key=lambda f: -weight[f]):
            if piece and w + weight[f] > share:
                pieces.append((w, piece))
                piece, w = [], 0
            piece.append(f)
            w += weight[f]
        pieces.append((w, piece))
    bins = [[0, []] for _ in range(cores)]
    for w, piece in sorted(pieces, key=lambda x: -x[0]):
        b = min(bins, key=lambda b: b[0])
        b[0] += w
        b[1].extend(piece)
    return [b[1] for b in bins if b[1]]


def _verdicts_of_bin(files: list) -> list:
    return [_verdicts_of(f) for f in files]


def _verdicts_of(file: str) -> tuple:
    """Verdicts for one file in a child process (inherited through `fork`:
    the population is not copied; only the result is returned)."""
    population, con_revisor, known = _TASKS[file]
    # the rule's decisions are taken here, in the child: they go back with the verdicts, by
    # the claim's place in the file (the parent's `DECISIONS` is another dict)
    DECISIONS.clear()
    from foureditions.apparatus import collated
    with collated._Facts(file + '-comprobada'):
        vs = verdicts(population, con_revisor, known)
    decided = [DECISIONS.get(id(p)) for p in population]
    DECISIONS.clear()
    return file, vs, decided


def write_not_demonstrated(accumulate: bool = False) -> int:
    """What `colacionada.py` must set aside in its second pass: by unit,
    `collation record key|inserts …pe…?|edition|v.l.?` → reason. Return the
    number of claims.

    If a note has two subvariants of the same edition and one is not
    demonstrated, both are removed: XML cannot distinguish their record entries.

    `acumula` adds to items set aside in earlier passes instead of replacing
    them: removing notes may cause another to acquire `throughout` over
    occurrences that cannot be demonstrated, so repeat until none remain.
    Return the count for THIS pass."""
    # XML may have been regenerated since the previous round in this process
    _index.cache_clear()
    _walk.cache_clear()
    notes = _notes()
    _NOTES_HELD[:] = [_stamp_of(NOTES), notes]
    try:
        return _write_not_demonstrated(accumulate, notes)
    finally:
        _NOTES_HELD.clear()


def _write_not_demonstrated(accumulate: bool, notes: dict) -> int:
    import json
    population = claims()
    excluded, n = {}, 0
    if accumulate and os.path.exists(NOT_DEMONSTRATED):
        with open(NOT_DEMONSTRATED, encoding='utf-8') as fh:
            excluded = json.load(fh)
    # exactly the same rule as `VERDAD.tsv` (Jorge, 2026-10-11)
    from foureditions.apparatus import collated
    _ROUND[0] = _ROUND[0] + 1 if accumulate else 1
    DECISIONS.clear()
    vs = memoized_verdicts(population)
    os.makedirs(os.path.dirname(DECISIONS_LOG), exist_ok=True)
    with open(DECISIONS_LOG, 'a' if accumulate else 'w', encoding='utf-8') as fh:
        for p, (si, reason, *_) in zip(population, vs):
            got = DECISIONS.get(id(p))
            # every claim the rule weighed, and every claim set aside: of these, also the
            # ones the rule never weighed, with the condition that stopped them (2026-12-10)
            weighed = got is not None and not got[0].startswith('previa')
            if not (weighed or not si):
                continue
            got = got or ('sin pasar por la regla', None, None)
            d = p.get('direccion') or {}
            note = notes.get(f"{p['unidad']}|{p['nota']}|°{p['dentro']}|{p['edicion']}"
                             if p.get('dentro') is not None else f"{p['unidad']}|{p['nota']}") or {}
            fh.write(json.dumps({
                'vuelta': _ROUND[0], 'unidad': p['unidad'], 'nota': p['nota'],
                'k': note.get('k'), 'pe': note.get('pe'), 'edicion': p['edicion'],
                'aparato': bool(p['aparato']), 'clase': p['clase'],
                'lectura': p.get('lectura') or _reading(p['clausula']),
                'at': d.get('at'), 'at-check': d.get('at-check'), 'puntaje': got[2],
                'metodo': got[0], 'contexto': got[1], 'pasa': bool(si), 'motivo': reason},
                ensure_ascii=False) + '\n')
    DECISIONS.clear()
    for p, (si, reason, *_) in zip(population, vs):
        if si:
            continue
        # the VRI apparatus always enters (`colacionada.VRI_VL_ALWAYS`): do not
        # count it as something to set aside, or filter rounds would never finish
        if collated.VRI_VL_ALWAYS and p['edicion'] == 'Be' and p['aparato']:
            continue
        note = notes.get(f"{p['unidad']}|{p['nota']}|°{p['dentro']}|{p['edicion']}"
                         if p.get('dentro') is not None else f"{p['unidad']}|{p['nota']}")
        if not note:
            continue
        n += 1
        excluded.setdefault(p['unidad'], {})[
            f"{note['k']}|{int(note['pe'])}|{p['edicion']}|{int(p['aparato'])}"] = reason
    with open(NOT_DEMONSTRATED, 'w', encoding='utf-8') as fh:
        json.dump(excluded, fh, ensure_ascii=False)
    return n


# ───────────────────────────────────────────── concordance in the XML
_Q = re.compile(r'( q="[^"]*")')
_CONCORDANCE = re.compile(r' (?:proved|agree3|agree2)="[^"]*"')
LEVELS = {3: 'triple', 2: 'doble', 1: 'simple', 0: 'ninguna'}


def level(si: bool, routes: int) -> str:
    """Readable concordance name for a claim: number of accepting routes.
    `si` indicates whether it passes (two or more routes, and every occurrence
    for `throughout`): if a claim with two or three routes fails for another
    reason, the name reports that."""
    n = LEVELS[min(int(routes or 0), 3)]
    return n if si or routes < 2 else n + ' en su sitio; no pasa'


def concordant(lista: list) -> tuple:
    """A note's `agree3` and `agree2` values: passing witnesses, by siglum
    (`Ce Ee`; an apparatus subvariant as `Ee-vl`), with triple and double
    concordance. `lista` contains `(claim, passes?, routes)` tuples for that
    note. If an edition has multiple claims of the same class in the note
    (two subvariants), include it only if all pass, using their lowest
    concordance: readers could not otherwise distinguish them."""
    todas = collections.defaultdict(list)
    for p, v, routes in lista:
        # VRI apparatus entries use their own sigla (`C¹`, `Kᵉ`…), as displayed
        key = p['sigla'] if p.get('sigla') in ('C¹', 'B¹', 'B²') else \
            p['edicion'] + ('-vl' if p['aparato'] else '')
        todas[key].append((v, routes))
    pasan = {k: min(r for _, r in vs) for k, vs in todas.items() if all(v for v, _ in vs)}
    return (' '.join(sorted(k for k, r in pasan.items() if r >= 3)),
            ' '.join(sorted(k for k, r in pasan.items() if r < 3)))


def with_concordance(attributes: str, agree3: str, agree2: str) -> str:
    """Note attributes with `agree3="…" agree2="…"` inserted (after `q`),
    or updated if already present; remove any old `proved` attribute."""
    attributes = _CONCORDANCE.sub('', attributes)
    new = f' agree3="{agree3}" agree2="{agree2}"'
    if _Q.search(attributes):
        return _Q.sub(lambda m: m.group(1) + new, attributes, count=1)
    return attributes + new


def mark(population: list, vs: list) -> int:
    """Write each XML note's passing witnesses and their concordance
    (Jorge, 2026-10-11: "mark", "only the witnesses";
    2026-11-11: triple and double concordance, not "demonstrated"):

        <note type="collation" n="7" q="0.99" agree3="Ce" agree2="Ee" …>

    Both empty means no witness passes, which does not mean false.
    No note is removed or changed. Before writing each file, check that
    removing our notes recovers the original content and that the XML
    remains well formed. Return the number of marked notes."""
    import xml.etree.ElementTree as ET
    from foureditions.apparatus import xml_notes
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    for p, (v, _, routes) in zip(population, vs):
        por[p['archivo']][p['_ini']].append((p, v, routes))
    n = 0
    for file, notes in por.items():
        # match notes by file order: positions in `pob`
        # were counted with normalized newlines, whereas the file
        # is rewritten with its original newlines (CRLF)
        path = os.path.join(xml_notes.XML, file + '.mul.xml')
        # text with normalized newlines, as read by `claims` (formerly obtained
        # from `_index`, which also tokenizes the entire file: ~60 s unnecessarily)
        with open(path, encoding='utf-16') as fh:
            order = {m.start(): k for k, m in enumerate(
                m for m in xml_notes._NOTE.finditer(fh.read()) if not m.group(1))}
        value = {order[start]: concordant(lista) for start, lista in notes.items()}
        with open(path, encoding='utf-16', newline='') as fh:
            raw = fh.read()
        k = -1

        def put(m):
            nonlocal k, n
            if m.group(1):
                return m.group(0)
            k += 1
            n += 1
            # Only the opening tag changes. The match also spans the note's
            # `<app>` block (each witness's complete reading); rebuilding the
            # note from its text alone dropped it (defect documented 2026-10-26,
            # fixed 2026-11-12: "the XML MUST carry the complete form").
            opening = f'<note type="collation"{m.group(2)}>'
            whole = m.group(0)
            assert whole.startswith(opening), whole[:80]
            return (f'<note type="collation"{with_concordance(m.group(2), *value.get(k, ("", "")))}'
                    f'>' + whole[len(opening):])
        new = xml_notes._NOTE.sub(put, raw)
        if k + 1 != len(order) or \
                xml_notes._NOTE.sub('', new) != xml_notes._NOTE.sub('', raw):
            raise SystemExit(f'{file}: al marcar cambiaría algo más que el '
                             'atributo; no se escribe')
        if new == raw:
            continue                                # already marked this way: do not rewrite
        ET.fromstring(new.encode('utf-16'))       # well formed, or raises an error
        with open(path, 'w', encoding='utf-16', newline='') as fh:
            fh.write(new)
    _index.cache_clear()                   # positions have changed
    return n


def main(argv: list) -> int:
    _index.cache_clear()       # current XML, not a previous round's version
    _walk.cache_clear()
    requested = [a for a in argv if not a.startswith('--')]
    con_revisor = '--with-reviewer' in argv
    population = claims()
    if requested:
        population = [p for p in population if p['unidad'] in requested]
    if con_revisor:
        put_reviewer(population)
    else:
        put_readings(population)
    count = collections.Counter()
    rows = []
    por_vecina = 0
    vs = memoized_verdicts(population, con_revisor)
    levels = collections.Counter()
    for p, (v, reason, routes) in zip(population, vs):
        por_vecina += v and bool(reason)
        kind = 'declarada por un aparato (v.l.)' if p['aparato'] else p['clase']
        count[(kind, v)] += 1
        levels[(kind, level(v, routes))] += 1
        rows.append((p['unidad'], p['nota'], edition_name(p['edicion']),
                      kind, level(v, routes)))
        if requested:
            print(f'{level(v, routes):<12}', p['unidad'], p['nota'],
                  p['edicion'], '|', p['texto'][:80], '|', reason)
    if not requested:
        with open(OUTPUT, 'w', encoding='utf-8') as fh:
            fh.write('Unidad\tNº de nota\tEdición\tClase de afirmación\t'
                     'Concordancia de las rutas\n')
            for f in rows:
                fh.write('\t'.join(str(x) for x in f) + '\n')
        print(OUTPUT, file=sys.stderr)
        if '--no-mark' not in argv:
            print(f'{mark(population, vs)} notes marked with `agree3`/`agree2` in the XML',
                  file=sys.stderr)
    total = collections.Counter()
    for (kind, v), n in count.items():
        total[kind] += n
    out = sys.stderr if not requested else sys.stdout
    print(f'{"clase":<34}{"afirmaciones":>13}{"triple":>9}{"doble":>9}{"pasan":>9}',
          file=out)
    for kind in sorted(total, key=lambda c: -total[c]):
        si = count[(kind, True)]
        print(f'{kind:<34}{total[kind]:>13}{levels[(kind, "triple")]:>9}'
              f'{levels[(kind, "doble")]:>9}{si:>9}'
              f'   {100 * si / total[kind]:.1f} % con concordancia doble o triple', file=out)
    n, si = sum(total.values()), sum(v for (c, x), v in count.items() if x)
    if n:
        tri = sum(v for (c, x), v in levels.items() if x == 'triple')
        print(f'{"total":<34}{n:>13}{tri:>9}{si - tri:>9}{si:>9}'
              f'   {100 * si / n:.1f} %', file=out)
    print('lectura, omisión y adición: dos de tres caminos. Subvariantes: la '
          'llamada de la nota al pie, en el lema por forma y por orden. '
          'inserts …pe…: dos de tres.', file=out)
    print('in full: sale NO, salvo «en parte» en Cᵉ (tres caminos). '
          'throughout (lecturas y omisiones): además, en todas las apariciones '
          'del lema, y ahí por un solo camino.', file=out)
    print('Las rutas comparten fuentes de error: concordancia no es verdad demostrada.',
          file=out)
    print(f'lecturas que pasan por la vecina de una nota que ya pasaba: '
          f'{por_vecina}', file=out)
    return 0


def edition_name(siglum: str) -> str:
    return {'Be': 'VRI', 'Ce': 'cingalesa', 'Ee': 'PTS', 'Se': 'tailandesa',
            'Ms': 'Mahāsaṅgīti', 'Ke': 'camboyana'}[siglum]


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
