#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
r"""compuestos — the XML's elision cuts at words, not at letters.

The previous rule (`tex.elide`) prints the difference plus one letter on each side.
In a short word it reads well; in a long compound it produces fragments that
mean nothing: `-pa-`, `-ddha-`, `-ivit-`, `-siriṃ-`, `-ant-`. Jorge said so
on 2026-10-20 with six cases of the XML and the solution: **cut at the
word level**, keeping whole the compound member that differs and eliding
the others with a hyphen.

    suppatiṭṭhitacittassa / supatiṭṭhitacittassa   → supatiṭṭhita-
    bhaddasālamūlaṃ / bhaddhasālamūlaṃ             → bhaddha-
    cetoparivitakkamaññāya / cetoparivivitakkamaññāya → -parivivitakka-
    sappurisadhammassa / sapurisadhammassa         → sapurisa-
    Ḍaṃsamakasavātātapasarīṃsapasamphassānaṃ /
      ...siriṃsapa...                              → -siriṃsapa-
    parisuddhakāyakammataṃ / parisuddhakāyakammantaṃ → -kammantaṃ

**Where the words come from.** From the DPD's compound decomposition
(`data/dpd/dpd.db`, read only), which the fingerprint of
`colacionada` counts as a dependency. Only the entries whose grammar
says `comp` are used: the DPD's other constructions are morphological analyses
(`abhi + saṃ + khā + si`), not compound members, and cutting by them would be
returning to the problem by another road. If the DPD is not there, or does not know the word,
`None` is returned and the XML goes on with the usual elision: **the new policy
improves what it can, it does not invent boundaries**.

The form that is segmented is the witness's reading; if it is not in the DPD (a
spelling only it carries), the base is segmented and the boundaries are carried over by
the alignment of the two forms. A member that differs is printed whole; those
on the sides go with a hyphen. If the difference falls on the boundary between two
members (a geminate, a sandhi `n`), the word containing them is kept
—`kammanta`, not `kamma-` nor `-anta`—, which is what Jorge asked for
`parisuddhakāyakammataṃ`.

Only for the XML: `elide_xml` calls here; the PDF stays with `tex.elide` and its
rule of the difference plus one letter.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.compounds')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
import os
import re
import sqlite3

from foureditions.alignment import sequences
from foureditions.config import ram

#: Aspirates are written with two characters and are ONE letter: `kh` is not
#: split. The same unit `tex.elide` uses, copied here so as not to tie this
#: module to the apparatus (which imports it).
_LETTER = re.compile(r'[kgcjṭḍtdpb]h|.', re.S)

#: Vowels: a difference of quantity or timbre in the last letter of a
#: member does not move the boundary (`kaṅkhī` / `kaṅkhi`, `māna` / `mānu`).
_VOWELS = set('aāiīuūeo')

#: Jorge's decisions on the hard cases (`revisa_abreviaciones.py`).
#: Applied in the XML and not in the PDF. The key is `lema|lectura`.
DECISIONS = project_path('revision-abreviaciones', 'decisiones.json')


def letters(word: str) -> list:
    """The word in Pāli letters: `dukkhā` → `d u k kh ā`."""
    return _LETTER.findall(word or '')


# ---------------------------------------------------------------- the lexicon
class Lexicon:
    """What the segmentation needs to know about words.

    The interface is separated from the source so that the tests fabricate a tiny
    lexicon and do not depend on the DPD being on disk.
    """

    def known(self, word: str) -> bool:
        """Is it attested as a word (or member) in the lexicon?"""
        raise NotImplementedError

    def compuestos(self, word: str):
        """The compound's members, from left to right, or `None`.

        Each member is a string as the DPD's construction writes it
        (it may carry an ending different from the surface's; the
        search adjusts it). `None` means "I do not know how to split this word".
        """
        raise NotImplementedError

    def segment(self, word: str):
        """The stretches of `palabra`, in letters, or `None` if there is no compound.

        The last stretch absorbs the leftover ending: in `bhaddasālamūlaṃ`
        the members are `bhadda` and `sālamūla`, and the final `ṃ` travels with the
        second.
        """
        if word in self._segments:
            return self._segments[word]
        spans = None
        members = self.compuestos(word)
        if members:
            spans = _mapping(word, members, self)
        if not spans:
            # A form the DPD does not have whole may be the member plus an
            # ending: `parisuddhakāyakammanta` + `taṃ`. Tails of up to three letters
            # are tried and the tail is glued back to the last stretch.
            T = letters(word)
            for tail in (1, 2, 3):
                if len(T) <= tail + 3:
                    continue
                recortada = ''.join(T[:-tail])
                members = self.compuestos(recortada)
                if not members:
                    continue
                spans = _mapping(recortada, members, self)
                if spans:
                    spans = list(spans)
                    spans[-1] = (spans[-1][0], len(T))
                    break
        self._segments[word] = spans
        return spans

    _segments: dict = None

    def __init__(self):
        self._segments = {}


#: The DPD's path: the project's own (`data/dpd/dpd.db`), and without it the copy another program
#: left in memory. It is always read from memory (Jorge, 2026-12-26: `config.ram`), and the file on
#: disk goes first so that an old copy in memory never stands for a new dictionary. Nothing here looks outside the project (Jorge, 2026-12-09: «por
#: diseño, no debería llamar a algún repositorio externo»; «DPD ahora vive aquí»): until
#: that day the second route was the neighbouring `dpd-db` repository. `FOUREDITIONS_DPD`
#: rules if set.
def _dpd_routes() -> tuple:
    puesta = os.environ.get('FOUREDITIONS_DPD')
    if puesta:
        return (puesta,)
    root = workspace_root()
    return (resource_path('dpd', os.path.join(root, 'data', 'dpd', 'dpd.db')), '/dev/shm/dpd.db')


def dpd_path() -> str:
    """The DPD the lexicon opens —the first of `_dpd_routes` that exists and is not empty—,
    or the first of them when there is none: a path to name. What is opened is its copy in
    memory (`config.ram`). The
    fingerprint of `colacionada` and `criterion_b` read it here, not on their own."""
    routes = _dpd_routes()
    return next((p for p in routes if os.path.isfile(p) and os.path.getsize(p)), routes[0])


class DpdLexicon(Lexicon):
    """The DPD, read only and without touching it (`immutable=1`)."""

    def __init__(self, path: str = None):
        super().__init__()
        self.path = path
        self._connection = None
        self._seen = False
        self._known = {}
        self._constructions = {}

    def _db(self):
        if self._connection is not None or self._seen:
            return self._connection
        self._seen = True
        for path in ([self.path] if self.path else _dpd_routes()):
            # an empty file is not the database: SQLite opens without complaint a 0-byte `/dev/shm/dpd.db`
            # (it appeared on 2026-10-31 at 22:08, with the database served from disk) and the XML of that
            # night came out with the readings cut by letters
            if not path or not os.path.exists(path) or not os.path.getsize(path):
                continue
            path = ram.dictionary(path)
            try:
                self._connection = sqlite3.connect(
                    f'file:{path}?mode=ro&immutable=1', uri=True,
                    check_same_thread=False)
                self._connection.execute('PRAGMA query_only=1')
                return self._connection
            except sqlite3.Error:
                self._connection = None
        return None

    def hay(self) -> bool:
        return self._db() is not None

    def known(self, word: str) -> bool:
        key = (word or '').lower()
        if key in self._known:
            return self._known[key]
        con = self._db()
        if con is None:
            self._known[key] = False
            return False
        try:
            row = con.execute(
                'SELECT 1 FROM lookup WHERE lookup_key = ? LIMIT 1',
                (key,)).fetchone()
        except sqlite3.Error:
            row = None
        self._known[key] = bool(row)
        return bool(row)

    def _analysis(self, word: str) -> list:
        """The word's constructions, with their grammar."""
        key = (word or '').lower()
        if key in self._constructions:
            return self._constructions[key]
        con = self._db()
        output = []
        if con is not None:
            try:
                row = con.execute(
                    'SELECT headwords FROM lookup WHERE lookup_key = ?',
                    (key,)).fetchone()
            except sqlite3.Error:
                row = None
            if row and row[0]:
                ids = [int(x) for x in re.findall(r'\d+', row[0])]
                for i in ids:
                    try:
                        h = con.execute(
                            'SELECT lemma_1, grammar, construction '
                            'FROM dpd_headwords WHERE id = ?', (i,)).fetchone()
                    except sqlite3.Error:
                        continue
                    if not h or not h[2]:
                        continue
                    for alternative in h[2].split('\n'):
                        parts = [x.strip() for x in alternative.split(' + ')]
                        output.append((h[0], h[1] or '', parts))
        self._constructions[key] = output
        return output

    def compuestos(self, word: str):
        mejores = []
        for _lemma, grammar, parts in self._analysis(word):
            # **Only compounds**: `abhi + saṃ + khā + si` is the analysis of a
            # verb, not four words; cutting there leaves `-ṅkhāresi`.
            if 'comp' not in grammar:
                continue
            members = []
            after_root = False
            for x in parts:
                if not x:
                    continue
                if x.startswith('√') or any(c in x for c in '<>*'):
                    after_root = True
                    continue
                if after_root:
                    continue
                if len(letters(x)) < 2:
                    continue
                members.append(x)
            if len(members) >= 2:
                mejores.append(members)
        if not mejores:
            return None
        return max(mejores, key=len)


#: The production lexicon. Opened lazily; without DPD, `abbreviate` returns
#: `None` and the XML keeps the usual elision.
LEXICON = DpdLexicon()


def dpd_available() -> bool:
    """Is there a DPD to consult? For the tests that do not fabricate it."""
    return LEXICON.hay()


# ---------------------------------------------------------------- segment
def _only_distinct_vowels(a: list, b: list) -> bool:
    """Do the two forms differ only in vowels? (`kaṅkhī` / `kaṅkhi`)."""
    distinct = [(x, y) for x, y in zip(a, b) if x.lower() != y.lower()]
    return bool(distinct) and all(
        x.lower() in _VOWELS and y.lower() in _VOWELS for x, y in distinct)


def _search(T: list, compound: str, position: int):
    """Where `compuesto` ends in `T` from `pos`, or `None`.

    Tried, in this order: the exact match (also one letter earlier,
    because sandhi shares the junction's vowel), the same length with
    a change of final vowel, and the longest common prefix. Returning the length
    of the member, not that of the matching piece, is what avoids cutting
    `kaṅkhī` into `kaṅkh` when the witness writes `kaṅkhi`.
    """
    C = letters(compound)
    n = len(C)
    if not n:
        return None
    for s in (position - 1, position, position + 1):
        if s < 0 or s + n > len(T):
            continue
        if T[s:s + n] == C:
            return s + n
    if position + n <= len(T) and _only_distinct_vowels(T[position:position + n], C):
        return position + n
    best = (0, None)
    for s in (position - 1, position, position + 1, position + 2):
        if s < 0:
            continue
        k = 0
        while k < n and s + k < len(T) and T[s + k].lower() == C[k].lower():
            k += 1
        if k > best[0]:
            best = (k, s + k)
    return best[1] if best[0] >= 2 else None


def _mapping(word: str, members: list, lexico: Lexicon):
    """The stretches of `palabra` according to `miembros`, or `None`."""
    T = letters(word)
    if not T:
        return None
    position = 0
    spans = []
    for member in members[:-1]:
        end = _search(T, member, position)
        if end is None or end <= position:
            end = min(len(T), position + len(letters(member)))
        end = max(position + 1, min(end, len(T)))
        spans.append((position, end))
        position = end
        if position >= len(T):
            break
    if position < len(T):
        spans.append((position, len(T)))
    # A member that did not fit may leave an empty or overlapping stretch: they are joined.
    output = []
    for a, b in spans:
        if b <= a:
            continue
        if output and a < output[-1][1]:
            a = output[-1][1]
        output.append((a, b))
    return output if len(output) >= 2 else None


# ---------------------------------------------------------------- align
def _operations(base: str, reading: str):
    a, b = letters(base), letters(reading)
    return a, b, sequences.opcodes(a, b)


def _touches(op: tuple, k: int, side: str) -> bool:
    """Does the operation touch boundary `k` on that side?"""
    tag, i1, i2, j1, j2 = op
    if tag == 'equal':
        return False
    if side == 'a':
        if tag == 'delete':
            return i1 <= k <= i2
        if tag == 'insert':
            return k == i1
        return i1 < k < i2
    if tag == 'insert':
        return j1 <= k <= j2
    if tag == 'delete':
        return k == j1
    return j1 < k < j2


def _inside(op: tuple, a: int, b: int, side: str) -> bool:
    """Does the operation fall inside stretch [a, b) on that side?"""
    tag, i1, i2, j1, j2 = op
    if tag == 'equal':
        return False
    if side == 'a':
        if tag == 'delete':
            return a <= i1 and i2 <= b
        if tag == 'insert':
            return a < i1 < b
        return a <= i1 and i2 <= b
    if tag == 'insert':
        return a <= j1 and j2 <= b
    if tag == 'delete':
        return a < j1 < b
    return a <= j1 and j2 <= b


def _reasonable(lexico: Lexicon, text: str) -> bool:
    """Does the changed piece read as a word? Five letters and known."""
    L = letters(text)
    if len(L) < 5:
        return False
    if lexico.known(text):
        return True
    # An ending can make the piece not be in the lexicon; it is enough
    # that its start is: `kammantat` starts with `kammanta`.
    return any(lexico.known(''.join(L[:k]))
               for k in range(5, len(L) + 1))


def _refine(word: str, tramos: list, ops: list, side: str,
            lexico: Lexicon) -> list:
    """Opens the stretches containing a difference, if the cut is a word.

    First the neighbouring stretches whose boundary an operation touches are joined (a
    geminate or a sandhi nasal is not cut mid-word). Then, a
    stretch containing the difference is tried to be split into its members; it is only
    accepted if the changed piece is a reasonable word. So `kāyakammanta`
    goes down to `kāya | kammanta`, but `parivitakka` stays whole and `-ivi-` does not
    come out again.
    """
    change = True
    while change and len(tramos) > 1:
        change = False
        for k in range(1, len(tramos)):
            if any(_touches(op, tramos[k][0], side) for op in ops):
                tramos = (tramos[:k - 1]
                          + [(tramos[k - 1][0], tramos[k][1])]
                          + tramos[k + 1:])
                change = True
                break
    T = letters(word)
    output = []
    for a, b in tramos:
        if not any(_inside(op, a, b, side) for op in ops):
            output.append((a, b))
            continue
        if b - a <= 1:
            output.append((a, b))
            continue
        subs = lexico.segment(''.join(T[a:b]))
        if not subs or len(subs) < 2:
            output.append((a, b))
            continue
        subs = [(a + x, a + y) for x, y in subs]
        # If an operation touches an internal boundary, the cut is not at a word:
        # the whole stretch is kept.
        if any(_touches(op, s[0], side) for op in ops for s in subs[1:]):
            output.append((a, b))
            continue
        inside = [i for i, (x, y) in enumerate(subs)
                  if any(_inside(op, x, y, side)
                         or _touches(op, x, side) or _touches(op, y, side)
                         for op in ops)]
        if inside:
            x, y = subs[inside[0]][0], subs[inside[-1]][1]
            if _reasonable(lexico, ''.join(T[x:y])):
                output.extend(_refine(word, subs, ops, side, lexico))
                continue
        output.append((a, b))
    return output


def _candidate(tramos: list, ops: list, side: str):
    """The stretch (start, end) covering the difference, or `None`."""
    inside = [i for i, (a, b) in enumerate(tramos)
              if any(_inside(op, a, b, side)
                     or _touches(op, a, side) or _touches(op, b, side)
                     for op in ops)]
    if not inside:
        return None
    return tramos[inside[0]][0], tramos[inside[-1]][1]


def _border(ops: list, k: int, n_b: int) -> int:
    """The base's boundary `k`, in the reading."""
    for tag, i1, i2, j1, j2 in ops:
        if i1 <= k <= i2:
            if tag == 'equal':
                return j1 + (k - i1)
            if tag == 'replace':
                if i2 == i1:
                    return j1
                return j1 + round((k - i1) * (j2 - j1) / (i2 - i1))
            if tag == 'delete':
                return j1
            if tag == 'insert':
                return j1 if k == i1 else j2
        if k < i1:
            return max(0, j1 - (i1 - k))
    return n_b



# ---------------------------------------------------------------- decisions
_DECISIONS = None


def reload_decisions() -> None:
    """Forgets what was read; used by the page when saving an answer."""
    global _DECISIONS
    _DECISIONS = None


class UnreadableDecisions(RuntimeError):
    """`decisiones.json` exists and cannot be read. Taking it as empty would make the XML come out
    without any of Jorge's decisions, silently."""


def decisions() -> dict:
    """`{lema|lectura: text}` of Jorge's decisions, or `{}` if there is no file yet.
    A file that exists and cannot be read is an error, not «no decision»."""
    global _DECISIONS
    if _DECISIONS is None:
        if not os.path.exists(DECISIONS):
            return {}
        try:
            with open(DECISIONS, encoding='utf-8') as fh:
                leidas = json.load(fh).get('decisiones') or {}
        except (OSError, ValueError, AttributeError) as err:
            raise UnreadableDecisions(
                f'{os.path.basename(DECISIONS)} no se deja leer ({err}). Sin él, el XML saldría '
                'sin tus decisiones de abreviaciones: hay que arreglar el archivo.') from err
        _DECISIONS = leidas
    return _DECISIONS


def decision(lemma: str, reading: str):
    """The text Jorge set for this pair, or `None` if there is no decision.

    Those of mode `dudoso` are not applied: they leave the case as it was. The others
    return the text already resolved (new, old, whole or other), which is what
    `tex.elide_xml` prints.
    """
    x = decisions().get(f'{lemma}|{reading}')
    if not x or x.get('modo') == 'dudoso':
        return None
    return x.get('texto') or None


def abbreviate(base: str, reading: str, lexico: Lexicon = None):
    """The reading elided by words, or `None` if there is nothing to cut with.

    `None` is not a failure: it is "this word cannot be split with what
    we know", and the caller goes on with the usual elision.
    """
    if not base or not reading or ' ' in base or ' ' in reading:
        return None
    lexico = lexico or LEXICON
    a, b, ops = _operations(base, reading)
    if all(op[0] == 'equal' for op in ops):
        return None
    candidatos = []
    for side, word in (('a', base), ('b', reading)):
        spans = lexico.segment(word)
        if not spans:
            continue
        spans = _refine(word, spans, ops, side, lexico)
        c = _candidate(spans, ops, side)
        if c:
            candidatos.append((side, c))
    if not candidatos:
        return None
    # **The most specific cut**: the one starting furthest to the right; at equality,
    # the shortest. So `parisuddhakāyakammanta` prefers `-kammantaṃ` to
    # `-kāyakammantaṃ`, and `-siriṃsapa-` to the whole word.
    candidatos.sort(key=lambda x: (x[1][0], -(x[1][1] - x[1][0])))
    side, (start, end) = candidatos[-1]
    if side == 'b':
        text = ''.join(b[start:end])
        left, right = start > 0, end < len(b)
    else:
        all_ops = sequences.opcodes(a, b)
        i2 = _border(all_ops, start, len(b))
        f2 = _border(all_ops, end, len(b))
        text = ''.join(b[i2:f2])
        left, right = i2 > 0, f2 < len(b)
    if not text or len(letters(text)) < 3:
        return None
    return ('-' if left else '') + text + ('-' if right else '')
