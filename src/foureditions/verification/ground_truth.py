#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""verdad — the ground-truth ledger for a fabricated apparatus.

Harness phase 1: **format only**. Nothing is fabricated or judged here;
define how to record what a correct apparatus should report, so subsequent
phases need not invent the structure as they proceed.

The decisions embodied in this format are explained in `ARNES.md`. Two
are deliberately implemented in code, not merely documented:

**Coordinates.** Record spans as zero-based, half-open indices into base
words **in collation form** (`collate._for_collation`), like Python slices.
`Alteracion.position` converts this to the apparatus's convention
—`Variante.position`, the one-based INCLUSIVE final word— rather than leaving
conversion to the judge. This is the project's first trap, encountered
three times: positions counted before a transformation and used afterward.
Making conversion a type property, rather than a subtraction repeated at
each use, prevents recurrence.

**Expected absence.** `expected_ok` may be `nada`, which is NOT a missing
expectation: it expects no output. Half this project's apparatus work
consists of not printing —external sandhi, word division, peyyāla marks,
initial-letter abbreviation, transposition, window excess—; a harness that
only counts correct entries would be as blind to excess as the cosine locator.
"""
from __future__ import annotations
# Runs compiled by Cython when its compiled copy is sealed to this very source
# (`PLAN-cython-colacion.md`, phase 8; `accelerators/pure.py`).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.ground_truth')
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import json
from dataclasses import dataclass
from foureditions.config.records import constructor_values, record_values

# Supported alteration types. A closed list: each corresponds to a measured
# corpus phenomenon, not a hypothetical idea. Each is inventoried in
# `ARNES.md`, alongside the pipeline's treatment.
TYPES = (
    'respelling',      # another spelling of the same word → entry
    'omision',         # witness lacks a block → `om.`
    'abreviacion',     # witness substitutes `…pe…` for the block → `abbr.`
    'division',        # split or join words → NOTHING, unified beforehand
    'sandhi',          # `evaṃ cāhaṃ` / `evañcāhaṃ` → NOTHING when Jorge's list counts it the same
                       # reading (`collate.same_reading`); otherwise (`imaṃ lokaṃ` / `imallokaṃ`)
                       # an entry (Jorge, 2026-12-13: «hoy entra todo por razones de transparencia»)
    'sandhi_geiger',   # Geiger's phrase sandhi (§§ 69-74): `tamenaṃ aññataro` / `tamenaññataro`,
                       # `muni pakāsayi` / `munippakāsayi` → entry (2026-12-13; `_geiger_sandhi`)
    'iniciales',       # `c u` for `cittassa upakkileso` → NOTHING, a printing convention
    'transposicion',   # same list in a different order → NOTHING, pruned
    'insercion',       # witness-only text → NOTHING attributed to the base
    'sobrante',        # neighboring text at page-window boundaries
    'everywhere',      # witness reads identically at ALL lemma occurrences
    'ajeno',           # witness is NOT this unit → the gate must exclude it

    # The three cases from PLAN-divisiones.md (2026-10-08, phase 1): `division`
    # already covers literal joining. **`division_vocal` and `division_geminada`
    # have been handled by `_join_divisions` since phase 2** (`collate._junta_fonologica`)
    # — they failed in `judge` when this was written and stopped failing that
    # day; retained in `TYPES` because they still exercise the phenomenon.
    # **`division_variante` remains open**: a split WITH a real variant in one
    # half remains unresolved — phase 3.
    'division_vocal',    # `anekapariyāyena āvuso` for `…yenāvuso` → NOTHING (vowel fusion)
    'division_geminada', # `na paṭihaññati` for `nappaṭihaññati` → NOTHING (doubled consonant)
    'division_variante', # split WITH a real variant in one half → entry, COMPLETE READING (phase 3, pending)

    # The four cases from PLAN-collate-norma.md (phase 2, 2026-10-09), only with
    # `fabricate(..., norma=True)`: material currently lost in CollateX columns
    # without base text. The first two are required printed output; the last
    # two were found misplaced by the phase 1 census.
    'adicion',         # witness has words absent from base → entry on the
                       # preceding word, `Y X` (N18, `inserts X`)
    'completa',        # base uses its abbreviation mark while witness writes
                       # the passage → entry on the marked word (N16, `in full`)
    'partida',         # DN 4 pattern: one witness changes three consecutive
                       # words, the others change the second differently →
                       # CollateX splits the replacement; expected output is the readings
    'sobrante_pegado', # boundary text ends with the base's first word
                       # (MN 147, `evaṃ`) → NOTHING, even if inside `juntos`
)

# Expected apparatus outcome for each alteration.
WAITS = (
    'entrada',         # an entry containing `lectura` must appear
    'nada',            # NO entry may appear within that span
    'abbr',            # a silence labeled `abbr.`, not `om.`, must appear
    'declarado',       # the headnote must also count it
)


@dataclass(frozen=True)
class Alteration:
    """A witness alteration and its expected apparatus outcome."""
    witness: str                  # 'Se' | 'Ee' | 'Ce' | 'Ke'
    tipo: str
    desde: int                    # zero-based index into base words
    hasta: int                    # exclusive, as in a slice
    lectura: str = ''             # witness text at this location; '' = nothing
    expected_ok: str = 'entrada'
    declare: tuple = ()           # ((report key, count), …)
    note: str = ''                # for a human inspecting a failure

    _record_fields = {'witness': 'testigo', 'expected_ok': 'espera', 'declare': 'declara', 'note': 'nota'}

    @property
    def position(self) -> int:
        """The `Variante.position` a correct apparatus would emit for this.

        **Conversion belongs here alone.** `Variante.position` counts the
        final word INCLUSIVELY from one, so a half-open `[desde, hasta)`
        span maps exactly to `hasta`. Verified against the production
        pipeline: in an eleven-word base, a variant on the seventh word
        —indices [6, 7)— returns 7.

        Deliberately a property rather than an isolated subtraction: the
        same confusion between "count through" and "index of" cost 1 %
        accuracy in `testimonio` until measured; there too, a subtraction
        had been written manually at the wrong location.
        """
        return self.hasta

    @property
    def words(self) -> int:
        return self.hasta - self.desde

    def __str__(self) -> str:
        que = self.lectura or '∅'
        return f'{self.witness} {self.tipo} [{self.desde}:{self.hasta}] → {que} ({self.expected_ok})'


@dataclass(frozen=True)
class Book:
    """A complete fabricated unit: base, witnesses and recorded alterations."""
    unit: str                   # real unit supplying the base
    base: str                     # ALREADY in collation form (see `ARNES.md`)
    witnesses: dict                # siglum → fabricated text, in the same form
    alterations: tuple = ()
    semilla: int = 0
    _record_fields = {'unit': 'unidad', 'witnesses': 'testigos', 'alterations': 'alteraciones'}
    # Store the seed: a harness yielding different numbers each run cannot
    # compare code versions, precisely its purpose. All phase 2 randomness
    # originates here.

    @property
    def words(self) -> tuple:
        return tuple(self.base.split())

    def de(self, witness: str) -> tuple:
        """A witness's alterations, in order."""
        return tuple(sorted((a for a in self.alterations if a.witness == witness),
                            key=lambda a: a.desde))

    def expected_items(self, expected_ok: str) -> tuple:
        return tuple(a for a in self.alterations if a.expected_ok == expected_ok)


# ---------------------------------------------------------------- validation
def review(libro: Book) -> tuple[str, ...]:
    """Inconsistencies in a ledger. Empty means well formed.

    Check **before** fabrication: a malformed ledger does not raise an
    error; it produces a plausible verdict. A span outside the base or
    overlapping alterations would yield a meaningless judgment
    indistinguishable from poor apparatus performance.
    """
    failures = []
    n = len(libro.words)
    if not n:
        failures.append('la base no tiene palabras')
    for a in libro.alterations:
        if a.tipo not in TYPES:
            failures.append(f'tipo desconocido: {a.tipo!r}')
        if a.expected_ok not in WAITS:
            failures.append(f'espera desconocida: {a.expected_ok!r}')
        if not 0 <= a.desde < a.hasta <= n:
            failures.append(f'tramo fuera de la base: [{a.desde}:{a.hasta}] de {n}')
        # An entry without a reading is valid only for an OMISSION, where
        # emptiness is the datum, not missing information: the apparatus prints
        # `om.` precisely because the witness has nothing. The same distinction
        # underlies `pali_norm.lectura`, which refuses empty output for nonempty input:
        # confusing "absent" with "unknown" changes the note's assertion.
        if a.expected_ok == 'entrada' and not a.lectura and a.tipo != 'omision':
            failures.append(f'{a}: espera entrada pero no dice qué se lee')
        if a.witness not in libro.witnesses:
            failures.append(f'{a}: ese testigo no está en el libro')
    for witness in libro.witnesses:
        previous = None
        # Excess text occupies no base position: it belongs to neighboring units,
        # not a base span; `[0:1]` merely supplies a location for it.
        # Counting it as a span caused collisions with every alteration
        # at the first word.
        for a in (x for x in libro.de(witness)
                  if x.tipo not in ('sobrante', 'sobrante_pegado')):
            if previous is not None and a.desde < previous.hasta:
                failures.append(f'se pisan en {witness}: {previous} y {a}')
            previous = a
    return tuple(failures)


# ---------------------------------------------------------------- round trip
def to_json(libro: Book, indent: int | None = None) -> str:
    d = record_values(libro)
    d['alteraciones'] = [record_values(a) for a in libro.alterations]
    return json.dumps(d, ensure_ascii=False, indent=indent, sort_keys=True)


def of_json(text: str) -> Book:
    d = json.loads(text)
    alt = tuple(Alteration(**constructor_values(Alteration, {**a, 'declara': tuple(tuple(x) for x in a['declara'])}))
                for a in d.pop('alteraciones', []))
    return Book(**constructor_values(Book, {'alteraciones': alt, **d}))


# ---------------------------------------------------------------- fabrication
# **Rates were measured, not chosen** (phase 2, 2026-08-14), over 48,596 base
# words in 24 catalog units across the four nikāyas.
# These measurements describe apparatus OUTPUT per base word:
#
#     witness   reading     om.    abbr.   peyyāla
#     Sᵉ         4,562 %  0,719 %  0,327 %  0,410 %
#     Eᵉ         5,484 %  0,712 %  1,259 %  0,696 %
#     Cᵉ         3,858 %  0,784 %  0,716 %  0,833 %
#
#     external sandhi  2.274 %      (aggregate of all three)
#     division         9.149 %      (aggregate of all three)
#     initials         0.027 %      (aggregate; only Eᵉ uses them)
#
# Applied rates CANNOT equal these; the difference matters: an applied alteration
# does not always emerge as output. Respelling may be filtered as sandhi;
# omission of three contiguous words produces ONE entry; word division is
# unified before collation. These constants are therefore INPUT rates
# calibrated so OUTPUT reproduces the figures above. Calibration is the phase's
# acceptance criterion: fabricated text must yield the 7–15 % variant-location
# rate observed in real text.
RATES = {
    'Se': {'respelling': .046, 'omision': .008, 'abreviacion': .004,
           'division': .030, 'sandhi': .023, 'iniciales': .000},
    'Ee': {'respelling': .055, 'omision': .008, 'abreviacion': .013,
           'division': .030, 'sandhi': .023, 'iniciales': .001},
    'Ce': {'respelling': .039, 'omision': .008, 'abreviacion': .007,
           'division': .030, 'sandhi': .023, 'iniciales': .000},
    # Kᵉ, the Cambodian edition (Jorge, 2026-11-20): Sᵉ's rates. Measured on
    # 24 catalog units (`PLAN-khmer-fase3.md` §8.3), Kᵉ's output per base word
    # on single-span loci is Sᵉ's (reading 4.77 vs 4.52 %, om. 0.58 vs 0.52 %,
    # abbr. 0.16 vs 0.14 %); its higher omission elsewhere came from gaps in
    # multi-span locators, not from the edition.
    'Ke': {'respelling': .046, 'omision': .008, 'abreviacion': .004,
           'division': .030, 'sandhi': .023, 'iniciales': .000},
}

# Eᵉ and Cᵉ are cited BY PAGE, including neighboring units' text on both sides;
# Sᵉ is cited by lines and enters at the boundary. Fabricating all three alike
# would erase the "a witness that never arrived does not omit" rule and
# `_window_surplus`, both part of what must be measured.
SURPLUS = {'Se': 0, 'Ee': 40, 'Ce': 40, 'Ke': 0}   # Kᵉ is cited by lines, like Sᵉ


def _respell(word: str, rng) -> str:
    """Another spelling of the same word, as produced by transmission.

    Operations are those already cataloged as real orthographic variants:
    vowel quantity (`kaṇhā`/`kiṇhā`), retroflexion (`pathavī`/`paṭhavī`) and
    `b`/`v` (`byākareyyaṃ`/`vyākareyyaṃ`). Never introduce non-Pāli letters.

    **Niggahīta is excluded; removing it was the phase 5 finding.** `ṃ`/`ṅ`
    formerly generated 44 % of judge "failures" —`paṭhamaṃ`/`paṭhamaṅ`,
    `āpaṃ`/`āpaṅ`, `ahaṃ`/`ahaṅ`—: the pipeline suppressed them, **correctly**,
    because this is the one letter deliberately unified by the project,
    neutralized by `sandhi_only` by design. Fabricating a difference the
    pipeline must not print asks the apparatus to violate its rule and
    penalizes compliance.
    """
    pairs = (('ā', 'a'), ('ī', 'i'), ('ū', 'u'),
             ('ṭ', 't'), ('ḍ', 'd'), ('ṇ', 'n'), ('ḷ', 'l'),
             ('b', 'v'))
    # Preserve aspirates: `bhagavā` → `vhagavā` is not Pāli because `vh` does not
    # exist. Alterations must produce POSSIBLE forms; otherwise the harness would
    # measure collation behavior on text no edition could print.
    def vale(c):
        i = word.find(c)
        return i >= 0 and word[i + 1:i + 2] != 'h'
    possible = [(a, b) for a, b in pairs if vale(a) or vale(b)]
    if not possible:
        return None
    a, b = rng.choice(possible)
    if vale(a):
        return word.replace(a, b, 1)
    return word.replace(b, a, 1)


# **Witnesses sharing each location**, measured across 1,103 real locations in
# 10,729 words from twelve MN, SN and AN units: one 644, two 245, three 214 —
# mean 1.61 witnesses per location—; at 25 % of locations, two or more have
# the SAME reading. Shared transmission creates agreement far above chance.
#
# **Without this, fabricated locations reached 16.8 % against 7–15 % in real text**,
# due to distribution, not excessive alterations: independent witness alterations
# yield 1.1 witnesses per location, making the same readings produce 50 % more
# apparatus. The phase acceptance criterion caught this, as intended.
WITNESS_COUNT = ((1, 644), (2, 245), (3, 214))
READ_THE_SAME = 0.60      # among locations with two or more witnesses, fraction agreeing in reading


def _how_many(rng) -> int:
    total = sum(n for _, n in WITNESS_COUNT)
    x = rng.randrange(total)
    for k, n in WITNESS_COUNT:
        if x < n:
            return k
        x -= n
    return 1


#: `y` and `v` are not here (2026-12-13): `ṃ` + `y` gives `ññ` replacing the `y` (`evaññeva`,
#: in `_sandhi`), not `ñy`; before `v` the niggahīta does not assimilate (`idaṃ vatthu`), and
#: `mv` was a form absent from Pāli
_ASSIMILATE = {'k': 'ṅ', 'g': 'ṅ', 'c': 'ñ', 'j': 'ñ', 't': 'n', 'd': 'n',
            'p': 'm', 'b': 'm', 'm': 'm', 'l': 'l'}


def _sandhi(span: list):
    """`evaṃ cāhaṃ` → `evañcāhaṃ`: join AND assimilate the nasal.

    **Joining alone is word division, not external sandhi**; the pipeline
    handles them separately —`_join_divisions` before collation, `sandhi_only`
    during comparison—. The fabricator used `''.join(tramo)` and called it
    sandhi; the judge exposed this when checking declarations: 55 expected,
    5 produced. Without assimilation, this alteration measured a different
    phenomenon under the wrong name.

    Return None when the pair does not permit sandhi —not every word pair
    does— rather than forcing a form absent from Pāli.
    """
    a, b = span
    if not a.endswith('ṃ') or not b:
        return None
    if b[0] == 'y':
        return a[:-1] + 'ññ' + b[1:]      # ṃ + y → ññ: evaṃ yeva → evaññeva
    nasal = _ASSIMILATE.get(b[0])
    return None if nasal is None else a[:-1] + nasal + b


#: words with Geiger's phrase sandhi per witness (2026-12-13): an assumption, not measured
GEIGER_RATE = .010


def _geiger_sandhi(span: list, rng):
    """The pair joined by one of Geiger's phrase-sandhi rules (§§ 69-74) that the engine prints
    (not the same reading by Jorge's list): elision of a vowel, contraction, the niggahīta
    before a vowel, the regained initial group before `pa-`. **The rate is an assumption**
    (2026-12-13, `RATES`): 1 % of the words, not measured on the corpus.

    Only forms that `alignment/sandhi.py` derives: what is fabricated is what the rules say is
    phrase sandhi. None when the pair admits none."""
    a, b = span
    if not a or not b:
        return None
    V, LONG = 'aāiīuūeo', {'a': 'ā', 'i': 'ī', 'u': 'ū'}
    out = []
    if a[-1] in V and b[0] in V:
        if a[-1] not in 'eo' or (len(b) > 2 and b[1] not in V and b[2] not in V):
            out.append(a[:-1] + b)                           # § 69-70: the final vowel elided
        else:                                                # § 71.1b: y' āham from ye aham
            out.append(a[:-1] + LONG.get(b[0], b[0]) + b[1:])
        if a[-1] in 'aā' and b[0] in 'iī':
            out.append(a[:-1] + 'e' + b[1:])                 # § 70.1a: a + i → e
        if a[-1] in 'aā' and b[0] in 'uū':
            out.append(a[:-1] + 'o' + b[1:])                 # § 70.1a: a + u → o
        if a[-1] in 'aā' and b[0] in 'aā':
            out.append(a[:-1] + 'ā' + b[1:])                 # § 69: a + a → ā
        if a[-1] in 'eo':
            out.append(a + b[1:])                            # § 71.1a: the initial vowel elided
    elif a.endswith('ṃ') and b[0] in V and len(b) > 2 and b[1] not in V:
        out.append(a[:-1] + b[1:])                           # § 71.2: tamenaṃ aññataro
    elif a[-1] in V and b.startswith('pa') and len(b) > 3 and b != 'pana':
        # § 74.1: muni ppakāsayī, the long vowel shortened before the double consonant; not
        # `pana`, whose `p` is no old group (pra-)
        out.append(a[:-1] + {'ā': 'a', 'ī': 'i', 'ū': 'u'}.get(a[-1], a[-1]) + 'p' + b)
    from foureditions.alignment import collate as _co, sandhi as _sandhi
    out = [j for j in dict.fromkeys(out) if not _co.same_reading(j, a + ' ' + b)
           and _sandhi.phrase_sandhi([a, b], [j])]
    return rng.choice(out) if out else None


# Romanized Pāli vowels — the same alphabet used by `collate.py` to
# recognize fusion or gemination, so fabrication and measurements from
# `censo_divisiones.py` describe the same phenomenon.
_VOWELS = 'aāiīuūeo'


def _vowel_division(pal: list, busy: list, sites: list):
    """Find a word with internal `ā` and split it at vowel fusion:
    `anekapariyāyenāvuso` → (`anekapariyāyena`, `āvuso`), exactly Sᵉ's
    reading in MN 22 §234.

    Return `(position, half1, half2)` or `None` if no available word has
    the phenomenon. Joining both halves without a space does not produce
    the base word —one has `a`, the other `ā`, never a single vowel—, so
    this NEVER accidentally fabricates literal joining.
    """
    for i in sites:
        if busy[i]:
            continue
        w = pal[i]
        if len(w) < 7:
            continue
        for j in range(2, len(w) - 3):
            if w[j] == 'ā':
                return i, w[:j] + 'a', 'ā' + w[j + 1:]
    return None


def _geminate_division(pal: list, busy: list, sites: list):
    """Find a word with a doubled consonant after a vowel and split it,
    reversing gemination: `nappaṭihaññati` → (`na`, `paṭihaññati`), the same
    phenomenon as Sᵉ and Cᵉ in AN 4.27 §78.

    Return `(position, half1, half2)` or `None`. Use the same condition
    and index order as `censo_divisiones._mechanism`: `a` ends in a vowel,
    `b` begins with the consonant doubled in the base.
    """
    for i in sites:
        if busy[i]:
            continue
        w = pal[i]
        for j in range(1, len(w) - 2):
            if (w[j] == w[j + 1] and w[j] not in _VOWELS
                    and w[j - 1] in _VOWELS):
                return i, w[:j], w[j + 1:]
    return None


FORMULAS = 2                # number of formulas abbreviated by the base with `norma`
WORDS_PER_ADDITION = 500        # one addition per this many base words (minimum 2)


def _formulas(pal: list, rng, cuantas: int = FORMULAS) -> tuple:
    """Remove `how_many` formulas of 4–8 words **already written earlier**
    from the base, as real peyyāla does: abbreviate text present elsewhere.
    Repetition lets CollateX align parts of the witness passage to its
    earlier occurrence or leave them a few words from the mark, the case
    found by the phase 1 census.

    Return the shortened base and `[(k, passage)]`, with `k` the index of
    the word following the mark in the shortened base.
    """
    marks = []
    for _ in range(cuantas):
        candidates = []
        for length in range(8, 3, -1):
            first = {}
            for i in range(2, len(pal) - length - 2):
                g = tuple(pal[i:i + length])
                if g in first and i >= first[g] + length \
                        and all(abs(i - k) > 12 for k, _ in marks):
                    candidates.append((i, length))
                first.setdefault(g, i)
            if candidates:
                break
        if not candidates:
            break
        i, length = rng.choice(candidates)
        passage = ' '.join(pal[i:i + length])
        pal = pal[:i] + pal[i + length:]
        marks = [(k - length if k > i else k, p) for k, p in marks]
        marks.append((i, passage))
    return pal, sorted(marks)


def _norm(pal: list, marcas: list, busy: list, sites: list, sigla: tuple,
           rng, alterations: list) -> None:
    """PLAN-collate-norma.md alterations, except attached excess (added when
    constructing the boundary). Separate each by two words from any other
    alteration: adjacent changes would no longer be the stated phenomenon."""
    n = len(pal)

    def isolated(length, margin=2):
        for i in sites:
            if i < 1 or i + length + margin > n \
                    or any(busy[max(0, i - margin):i + length + margin]):
                continue
            for x in range(max(0, i - margin), min(n, i + length + margin)):
                busy[x] = True
            return i
        return None

    # full text: all three witnesses write the passage abbreviated by the base
    for k, passage in marcas:
        for siglum in sigla:
            alterations.append(Alteration(
                siglum, 'completa', k - 1, k, f'{pal[k - 1]} {passage}', 'entrada',
                note='la base pone su marca aquí; el testigo lo escribe entero'))

    # addition: 1–3 words from elsewhere in the unit, after word `i`
    for _ in range(max(2, n // WORDS_PER_ADDITION)):
        i = isolated(1)
        if i is None:
            break
        near = set(pal[max(0, i - 3):i + 4])
        for _attempt in range(20):
            length = rng.randint(1, 3)
            o = rng.randrange(0, max(1, n - length))
            x = pal[o:o + length]
            if x and not near & set(x):
                break
        else:
            continue
        alterations.append(Alteration(
            rng.choice(sigla), 'adicion', i, i + 1, f'{pal[i]} {" ".join(x)}',
            'entrada', note=f'añade {" ".join(x)!r}, tomado de la palabra {o}'))

    # split: DN 4 pattern, once per unit
    for _attempt in range(20):
        i = isolated(3)
        if i is None:
            break
        r0, r1, s2 = (_respell(pal[i + d], rng) for d in range(3))
        q1 = _respell(pal[i + 1], rng)
        if None in (r0, r1, s2, q1) or q1 == r1:
            continue
        one = rng.choice(sigla)
        for siglum in sigla:
            readings = ((i, r0), (i + 1, r1), (i + 2, s2)) if siglum == one \
                else ((i + 1, q1), (i + 2, s2))
            for k, lect in readings:
                alterations.append(Alteration(siglum, 'partida', k, k + 1, lect,
                                               'entrada'))
        break


def fabricate(unit: str, base: str, seed: int = 0,
            rates: dict | None = None, vecinos: tuple = ('', ''),
            norm: bool = False) -> Book:
    """Fabricate three witnesses from a real base and record their alterations.

    **`vecinos` contains adjacent units' text** (previous and next, already
    in collation form), making phase 8 excess realistic: Eᵉ and Cᵉ page
    windows enter and leave within neighboring units, carrying THAT text.
    Without neighbors, repeat the base's opening instead, the earlier
    implementation but not what the pipeline encounters. The alteration's
    `note` records this so verdicts state the conditions measured.

    `base` must **already be in collation form** (`ARNES.md`, decision 2):
    otherwise transformation enters the measured object and shifts positions,
    the project's first trap.

    All randomness derives from `semilla`, stored in the ledger: a harness
    producing different numbers each time cannot compare code versions,
    precisely its purpose.

    **Plan alterations on the BASE, then distribute them among witnesses**,
    not the reverse. Independent witness alterations yield 1.1 witnesses per
    location, apparently independent editions; the corpus has 1.61 through
    shared transmission. This matters: independent distribution produced
    16.8 % of words with variant locations, versus 7–15 % in real text.

    Spans do NOT overlap: two changes on the same words would produce text
    whose truth the ledger could not state; a false ledger produces a verdict,
    not an error.
    """
    import random
    rng = random.Random(seed)
    pal = base.split()
    # `norma`: the base abbreviates some previously written formulas, whereas
    # witnesses do not. Cut BEFORE planning because all other coordinates
    # change; without `norma`, randomness is untouched and the ledger remains
    # identical to previous output (measured baselines are unchanged).
    marks = []
    if norm:
        pal, marks = _formulas(pal, rng)
    n = len(pal)
    rates = rates or RATES
    siglas = tuple(rates)
    alterations = []

    # Counts per type, averaged across three witnesses: each alteration will
    # go to one, two or three witnesses, so planning per witness would
    # count it three times.
    # **The factor 3/1.61 is arithmetic, not an adjustment.** Rates are PER
    # WITNESS; each planned span goes to 1.61 witnesses on average, requiring
    # `3/1.61` times as many spans to give each witness its rate.
    # Without it, locations reached 5.8 % against 7–15 % in real text —half—,
    # after the first version reached 16.8 % for the opposite reason.
    # Both failures were caught by the phase acceptance criterion.
    averages = {tipo: sum(t[tipo] for t in rates.values()) / len(rates)
              for tipo in RATES['Se']}
    split = sum(k * c for k, c in WITNESS_COUNT) / sum(c for _, c in WITNESS_COUNT)
    plan = []
    for tipo, rate in averages.items():
        plan += [tipo] * int(n * rate * len(siglas) / split)
    rng.shuffle(plan)

    busy = [False] * n
    if norm:
        busy[0] = True                     # attached excess is judged here
        for k, _ in marks:                   # marked word and its surroundings
            for x in range(max(0, k - 3), min(n, k + 2)):
                busy[x] = True
    sites = list(range(n))
    rng.shuffle(sites)

    # ── `everywhere` comes FIRST: all occurrences of a word must be available;
    # already occupied positions would prevent finding them.
    #
    # **This rule saves the most apparatus —44 % measured across 1,147 entries—
    # and was the only `tex.prune` rule untested by this harness.** Without it,
    # `pruned` stayed at 0: no `espera='nada'` alteration survived to pruning,
    # because word divisions and sandhi are resolved before collation.
    # Here they do: second and subsequent occurrences ARE collation entries,
    # removed by pruning.
    occurrences: dict = {}
    for k, w in enumerate(pal):
        occurrences.setdefault(w, []).append(k)
    repeated = [w for w, ks in occurrences.items()
                 if 3 <= len(ks) <= 8 and len(w) > 3]
    rng.shuffle(repeated)
    for w in repeated[:max(1, n // 400)]:
        ks = occurrences[w]
        if any(busy[k] for k in ks):
            continue
        reading = _respell(w, rng)
        if reading is None or reading == w:
            continue
        siglum = rng.choice(siglas)
        for j, k in enumerate(ks):
            busy[k] = True
            alterations.append(Alteration(
                siglum, 'everywhere', k, k + 1, reading,
                'entrada' if j == 0 else 'nada',
                declare=() if j == 0 else (('everywhere', 1),),
                note=f'{len(ks)} apariciones de {w!r}'))

    def coge(length):
        for i in sites:
            if i + length > n or any(busy[i:i + length]):
                continue
            for k in range(i, i + length):
                busy[k] = True
            return i
        return None

    # ── One transposition per unit deliberately overrepresents it: the real
    # corpus has 3 entries out of 8,526 (0.04 %). Fabricate one because
    # an unexercised rule is untested, and one of 180 alterations does not
    # change aggregate figures. Record this so no one mistakes the
    # fabricated rate for the corpus rate.
    #
    # **Permute items SEPARATED by text, not adjacent words**; the distinction
    # matters: measured adjacent permutations NEVER trigger the rule
    # (0 of 17, with two, three and four words), while separated permutations
    # ALWAYS do (6 of 6). The cause is the aligner, not the rule:
    # an adjacent swap reaches the apparatus as omission plus insertion,
    # with the latter unreported by a base-relative apparatus, so there are
    # never two consecutive entries with permuted readings. Real editions
    # reorder this way — the four cardinal directions in DN 9,
    # each with intervening text.
    # All three must be NEARBY —the rule requires consecutive entries—, so seek
    # a start with available companions five and ten words later,
    # not three unrelated positions throughout the unit.
    for startup in sites:
        trio = [startup, startup + 5, startup + 10]
        if trio[-1] >= n or any(busy[k] for k in trio):
            continue
        items = [pal[i] for i in trio]
        # Distinct, substantial words **occurring infrequently in the unit**.
        # The last condition is not selecting easy cases: permuting three
        # occurrences of `maññati`, present 144 times in MN 1, is not a transposition
        # visible to readers or the aligner: each item can match any of the
        # other 143. A permutable list requires identifiable items,
        # such as DN 9's four cardinal
        # directions.
        if (len(set(items)) < 3 or any(len(x) <= 3 for x in items)
                or any(occurrences[x] and len(occurrences[x]) > 3 for x in items)):
            continue
        for k in trio:
            busy[k] = True
        siglum = rng.choice(siglas)
        for i, lect in zip(trio, items[1:] + items[:1]):
            alterations.append(Alteration(
                siglum, 'transposicion', i, i + 1, lect, 'nada',
                declare=(('transpone', 1),)))
        break

    # ── Three PLAN-divisiones.md divisions, one of each per unit —like
    # `everywhere` and `transposicion` above, deterministic and outside `RATES`:
    # no real frequency is available for calibration (these phenomena are
    # only beginning to be measured). Mixing them into `plan` would shift
    # the 2026-08-14 calibration using an invented rate.
    #
    # Search AFTER marking the previous position occupied; searching all three
    # before marking would make `division_vocal` and `division_variante`
    # (the same search) return the same position twice.
    finding = _vowel_division(pal, busy, sites)
    if finding:
        position, a_pieza, b_piece = finding
        busy[position] = True
        alterations.append(Alteration(
            rng.choice(siglas), 'division_vocal', position, position + 1,
            f'{a_pieza} {b_piece}', 'nada', declare=(('divisiones unidas', 1),)))

    finding = _geminate_division(pal, busy, sites)
    if finding:
        position, a_pieza, b_piece = finding
        busy[position] = True
        alterations.append(Alteration(
            rng.choice(siglas), 'division_geminada', position, position + 1,
            f'{a_pieza} {b_piece}', 'nada', declare=(('divisiones unidas', 1),)))

    finding = _vowel_division(pal, busy, sites)
    if finding:
        # Same fusion as `division_vocal`, but the second half is altered
        # —prefix `h`, as in Eᵉ MN 22 §234 (`anekapariyāyena
        # hāvuso` for `…yenāvuso`)—: this time there IS a real variant,
        # so expect the complete reading, not NOTHING.
        position, a_pieza, b_piece = finding
        busy[position] = True
        alterations.append(Alteration(
            rng.choice(siglas), 'division_variante', position, position + 1,
            f'{a_pieza} h{b_piece}', 'entrada'))

    if norm:
        _norm(pal, marks, busy, sites, siglas, rng, alterations)

    for tipo in plan:
        length = {'omision': rng.randint(1, 4), 'abreviacion': rng.randint(2, 6),
                 'iniciales': 2, 'sandhi': 2, 'sandhi_geiger': 2, 'division': 1,
                 'respelling': 1}[tipo]
        i = coge(length)
        if i is None:
            continue
        span = pal[i:i + length]
        quienes = rng.sample(siglas, min(_how_many(rng), len(siglas)))
        if tipo == 'iniciales':
            quienes = [s for s in quienes if rates[s].get('iniciales')] or []
        # Do witnesses sharing a location read alike? In the corpus, 60 % do.
        together = rng.random() < READ_THE_SAME
        common = None
        for siglum in quienes:
            if tipo == 'respelling':
                if common is None or not together:
                    common = _respell(span[0], rng)
                if common is None:      # this word admits no operation
                    continue
                alterations.append(Alteration(siglum, tipo, i, i + 1, common, 'entrada'))
            elif tipo == 'omision':
                alterations.append(Alteration(siglum, tipo, i, i + length, '', 'entrada'))
            elif tipo == 'abreviacion':
                alterations.append(Alteration(siglum, tipo, i, i + length, '', 'abbr',
                                               declare=(('peyyāla', 1),)))
            elif tipo == 'division':
                w = span[0]
                if len(w) < 4:
                    continue
                alterations.append(Alteration(siglum, tipo, i, i + 1,
                                               w[:2] + ' ' + w[2:], 'nada',
                                               declare=(('divisiones unidas', 1),)))
            elif tipo == 'sandhi':
                joined = _sandhi(span)
                if joined is None:            # this pair does not permit external sandhi
                    continue
                from foureditions.alignment import collate as _co
                expected = 'nada' if _co.same_reading(joined, ' '.join(span)) else 'entrada'
                alterations.append(Alteration(siglum, tipo, i, i + 2,
                                               joined, expected,
                                               declare=(('sandhi externo', 1),)))
            elif tipo == 'sandhi_geiger':
                if common is None or not together:
                    common = _geiger_sandhi(span, rng)
                if common is None:            # this pair admits none
                    continue
                alterations.append(Alteration(siglum, tipo, i, i + 2, common, 'entrada',
                                               declare=(('sandhi externo', 1),)))
            elif tipo == 'iniciales':
                alterations.append(Alteration(siglum, tipo, i, i + 2,
                                               ' '.join(w[0] for w in span), 'nada',
                                               declare=(('abreviatura', 1),)))

    # ── Geiger's phrase sandhi (2026-12-13), from a random stream of its own and after every
    # other alteration: added to the plan, it reshuffled the whole book, and MN 1 seed 3 lost an
    # addition the collation then paired badly (`test_las_adiciones_fabricadas_salen`). Its rate,
    # GEIGER_RATE, is an assumption, not measured on the corpus.
    g_rng = random.Random(f'{seed}|sandhi_geiger')
    for _ in range(int(n * GEIGER_RATE * len(siglas) / split)):
        i = coge(2)
        if i is None:
            break
        span = pal[i:i + 2]
        common, together = None, g_rng.random() < READ_THE_SAME
        for siglum in g_rng.sample(siglas, min(_how_many(g_rng), len(siglas))):
            if common is None or not together:
                common = _geiger_sandhi(span, g_rng)
            if common is None:                # this pair admits none
                continue
            alterations.append(Alteration(siglum, 'sandhi_geiger', i, i + 2, common, 'entrada',
                                           declare=(('sandhi externo', 1),)))

    # Now construct each witness's text, replacing its spans in order.
    witnesses = {}
    for siglum in siglas:
        class_rows = sorted((a for a in alterations if a.witness == siglum),
                      key=lambda a: a.desde)
        chunks, cursor = [], 0
        for a in class_rows:
            chunks.append(' '.join(pal[cursor:a.desde]))
            if a.tipo == 'abreviacion':
                chunks.append('…pe…')
            elif a.lectura:
                chunks.append(a.lectura)
            cursor = a.hasta
        chunks.append(' '.join(pal[cursor:]))
        text = ' '.join(x for x in chunks if x)

        # Excess for page-cited witnesses, at both boundaries. Use NEIGHBORING
        # text when available —what the window actually carries—;
        # otherwise use the base itself, supplying Pāli rather than filler.
        s = SURPLUS.get(siglum, 0)
        if s:
            before = ' '.join((vecinos[0] or '').split()[-s:])
            after = ' '.join((vecinos[1] or '').split()[:s])
            real = bool(before or after)
            if not real:                 # without neighbors, use the base opening
                before = after = ' '.join(pal[:s])
            if norm and before:
                # The neighboring unit ends with the base's first word:
                # the boundary falls inside `juntos` (phase 1 census, MN 147).
                before = f'{before} {pal[0]}'
                alterations.append(Alteration(
                    siglum, 'sobrante_pegado', 0, 1, '', 'nada',
                    note=f'el borde acaba en {pal[0]!r}, como la base empieza'))
            text = ' '.join(x for x in (before, text, after) if x)
            # `declare` with 1 checks PRESENCE, not counts:
            # the routes count different things (trimmed words versus words
            # remaining at the end); requiring an exact number would
            # require one route to trigger instead of the other.
            alterations.append(Alteration(
                siglum, 'sobrante', 0, 1, '', 'nada',
                declare=(('palabras de ventana recortadas', 1),),
                note=f'{s} palabras por cada borde, '
                     + ('de las unidades vecinas' if real
                        else 'de la propia base (sin vecinos)')))
        witnesses[siglum] = text

    if norm:
        # Attach the mark to the preceding word, as the VRI does
        # (`pariyāyo…pe…`): preserve the base word count so ledger coordinates
        # remain identical to collation coordinates.
        con_marca = list(pal)
        for k, _ in marks:
            con_marca[k - 1] += '…pe…'
        base = ' '.join(con_marca)
    return Book(unit=unit, base=base, witnesses=witnesses,
                 alterations=tuple(alterations), semilla=seed)


# ═══════════════════════════════════════════════════ phase 3 · pipeline runner
@dataclass(frozen=True)
class Output:
    """Production pipeline output for a fabricated ledger.

    **Retain pruned AND raw entries: this is the phase's decision.** Printed
    entries alone cannot distinguish two ways of satisfying `espera='nada'`:
    the pipeline detected and pruned the alteration —as required—, or never
    detected it. Both leave a clean apparatus but mean different things:
    the former validates pruning; the latter gives a clean result by chance.
    A harness failing to distinguish them repeats the cosine locator's
    structural inability to detect excessive trimming.
    """
    unit: str
    printed_items: tuple          # entries reaching the apparatus, after `tex.prune`
    raw_items: tuple            # collation output before pruning
    declared: dict          # headnote declarations: pruning + report
    spans: dict = None      # siglum → [(start, end)] spans deemed abbreviated by
                             # the pipeline: colony + expansion, in base
                             # coordinates. Collected during traversal because absent
                             # from the report; without them, excessive coverage cannot
                             # be measured externally (phase 11).

    def en(self, posicion: int, crudas: bool = False) -> tuple:
        """Entries at this base word, in apparatus numbering (one-based inclusive
        end), as returned by `Alteracion.position`, requiring no subtraction
        during judgment."""
        return tuple(v for v in (self.raw_items if crudas else self.printed_items)
                     if v.position == posicion)


#: **Sheets for the fabricated witnesses** (Jorge, 2026-12-10: «el camino 1, da hojas a los
#: testigos fabricados»): each witness's text cut into sheets of this many words, cited
#: `fab-<siglum>:<n>`, so that the collation gives each reading its word address as it does on
#: the real pages (`collate._addresses`). Only under the address key (`collate.ADDRESS_SHEETS`):
#: the page citations, the colony and the expansion walk no sheet, as before.
SHEET_WORDS = 250


def sheets_of(libro: Book, size: int = SHEET_WORDS) -> dict:
    """`{address key: [(ref, text)]}` of every fabricated witness, `size` words a sheet."""
    from foureditions.alignment import collate as co
    out = {}
    for siglum, edition in (('Se', 'se'), ('Ke', 'ke'), ('Ee', 'pts'), ('Ce', 'bjt')):
        words = (libro.witnesses.get(siglum) or '').split()
        if words:
            out[co.ADDRESS_SHEETS + edition] = [
                (f'fab-{siglum}:{n + 1}', ' '.join(words[i:i + size]))
                for n, i in enumerate(range(0, len(words), size))]
    return out


def passes(libro: Book, sheets: dict = None) -> Output:
    """Run a fabricated ledger through production and collect the output.

    **Reimplement nothing.** Call `collate.variantes` and `tex.prune` with
    the same arguments and order as `tex.document`, including
    `fuera.update(informe)` merging both declaration sources. A parallel
    pipeline here would certify a different program —the reason phase 0
    checked this boundary before writing the plan.

    **Explicit stopping point**: where data becomes LaTeX. Subsequent
    `document` work —apparatus composition, sigla, headnote— is not judged
    here; the harness cannot detect composition failures. This is the same
    boundary as decision 1 with `pali_norm`: two distinct checks, which
    should be recognized as such.

    `sheets` (`sheets_of`): the witnesses' sheets, for the word addresses; None, none.
    """
    from foureditions.alignment import collate as co
    from foureditions.rendering import tex as tex

    report: dict = {}
    txt = {'vri': libro.base}
    for siglum, edition in (('Se', 'se'), ('Ke', 'ke'), ('Ee', 'pts'), ('Ce', 'bjt')):
        if siglum in libro.witnesses:
            txt[edition] = libro.witnesses[siglum]
    # Spans deemed abbreviated are absent from the report —only the expansion's
    # contribution count is reported—, so collect the argument passed by
    # `variantes` to `_collate`. **Observation, not a parallel pipeline**:
    # recalculate nothing; record what production already passes internally.
    # Without this, excessive coverage cannot be measured externally.
    captured: dict = {}
    original = co._collate

    def spy(*a, **k):
        captured['tramos'] = k.get('tramos')
        return original(*a, **k)

    co._collate = spy
    try:
        crudas = co.variantes(txt, report, sheets)
    finally:
        co._collate = original
    impresas, declared = tex.prune(list(crudas), libro.base, txt)
    declared = dict(declared)
    declared.update(report)
    return Output(libro.unit, tuple(impresas), tuple(crudas), declared,
                  captured.get('tramos') or {})


# ═══════════════════════════════════════════════════════ phase 4 · judge
@dataclass(frozen=True)
class Verdict:
    """Recorded expectations against actual output.

    **Excess is integral, not an appendix.** Accuracy alone cannot fail:
    an apparatus printing an entry at every word would find 100 % of
    expected entries. `surplus` —printed readings unexplained by any
    alteration— falsifies that apparent success, precisely what the cosine
    locator could not detect. Read both figures together or neither.

    Successful `espera='nada'` outcomes have three categories, for the phase 3
    reason: detection is pipeline success; nondetection is an accidentally
    clean apparatus. **Three, not two, because pruning occurs at three
    stages**. Combining them was my error, exposed by this measure: the
    first run reported "pruned 0 · blind 285", apparently no pruning ever,
    when `_join_divisions` and `sandhi_only` actually resolve cases BEFORE
    collation, leaving no raw entry. Evidence of detection is therefore
    the headnote count, not an entry.
    """
    unit: str
    is_ok: tuple                   # satisfied alterations
    wrong: tuple                    # (alteration, reason)
    surplus: tuple              # unexplained (position, lemma, siglum, reading)
    pruned: int                  # detected during collation and pruned afterward
    declared_items: int               # …or resolved BEFORE collation and declared
    blind: int                   # …no evidence of detection
    declarations: dict           # name → (expected, actual)
    links: tuple = ()         # (alteration, stage) for each failure
    reach: tuple = (0, 0, 0, 0)  # (covered abbreviations, total abbreviations,
                                   #  span words, unabridged words among them)

    def coverage(self) -> float:
        """Number of fabricated abbreviations falling within some span."""
        return self.reach[0] / self.reach[1] if self.reach[1] else 0.0

    def excess_scope(self) -> float:
        """**The counterpart that can fail.** A span covering the entire unit
        would have perfect coverage; falsify that success by measuring how
        much text labeled abbreviated was never abbreviated.

        This is substantive: within a span, witness silence is labeled
        `abbr.` rather than `om.` and removed from the apparatus by
        `tex.prune`. Excessive coverage does not inflate the apparatus:
        **it erases real omissions**, the kind of loss this project
        disallows in the opposite direction.
        """
        return self.reach[3] / self.reach[2] if self.reach[2] else 0.0

    def by_link(self) -> dict:
        """Scores by pipeline stage: where each failure occurred.

        Separate from `motivos()`, not a replacement: that describes WHAT
        failed in the apparatus —missing entry, wrong reading—; this describes
        WHERE it was lost. The same reason can arise at different stages;
        until phase 1, the aggregate figure conflated them."""
        c: dict = {}
        for _, e in self.links:
            c[e] = c.get(e, 0) + 1
        return dict(sorted(c.items(), key=lambda x: -x[1]))

    @property
    def hits(self) -> float:
        n = len(self.is_ok) + len(self.wrong)
        return len(self.is_ok) / n if n else 0.0

    def by_wait(self) -> dict:
        """Successes by expectation type: the four expectations differ completely,
        and an average conflates them."""
        out: dict = {}
        for a in self.is_ok:
            out.setdefault(a.expected_ok, [0, 0])[0] += 1
        for a, _ in self.wrong:
            out.setdefault(a.expected_ok, [0, 0])[1] += 1
        return {k: tuple(v) for k, v in out.items()}

    def motivos(self) -> dict:
        c: dict = {}
        for _, m in self.wrong:
            c[m.split(':')[0]] = c.get(m.split(':')[0], 0) + 1
        return dict(sorted(c.items(), key=lambda x: -x[1]))


# The pipeline may resolve one alteration through several routes, each
# declaring its own name. Sandhi exposed this: `_join_divisions` reverses
# `evaṃ me` → `evamme` using `sandhisplitter`, declaring "sandhi joins";
# another pair reaches comparison and exits through `sandhi_only` as
# "external sandhi". Which route triggers depends on whether word
# division was also reversed, not on the alteration.
#
# **This is not an invented tolerance to force agreement**: both routes
# correctly resolve the same phenomenon; naming only one would classify
# success as blindness. Absence of both declarations
# still indicates blindness.
ROUTES = {
    'sandhi externo': ('sandhi externo', 'junturas de sandhi'),
    'divisiones unidas': ('divisiones unidas', 'junturas de sandhi'),
    # Two rules trim page-window excess, counting different quantities:
    # `trim_window` counts words removed at boundaries;
    # `_window_surplus` counts words the witness continues after the base
    # ends. Which triggers depends on the availability of trimming anchors,
    # so either is accepted.
    'palabras de ventana recortadas': ('palabras de ventana recortadas',
                                       'palabras de sobra en el borde'),
}


def _span_of(v) -> tuple:
    """The base span covered by an entry, in ledger coordinates.

    `Variante.position` is the one-based INCLUSIVE final word, so an
    `n`-word lemma covers zero-based half-open `[posicion - n, posicion)`.
    Conversion belongs here alone, just as `Alteracion.position` alone
    implements the reverse: repeating subtraction at multiple locations
    reintroduces the first trap.
    """
    return (v.position - len(v.base.split()), v.position)


def _overlap(a: Alteration, span: tuple) -> bool:
    return a.desde < span[1] and span[0] < a.hasta


# ═══════════════════════════════════════════ phase 8 · scores by pipeline stage
#
# **A single figure measures a chain but is read as measuring its final stage.**
# The project documents this rule for interpreting its own figures, but
# the verdict violated it: "accuracy 92.7 %" combines window, gate, aligner
# and pruning into one number; a regression in any of the four looks
# identical, obscuring the changed stage.
#
# Attribution requires no new fabrication: existing output evidence was
# overlooked. `raw_items` is aligner output BEFORE pruning, `printed_items` the
# surviving entries. Their difference identifies loss during alignment
# versus pruning —distinct defects requiring repairs in
# different places.
GATE = 'la puerta del testigo'
BLIND_COLLATION = 'el cotejo no la vio'
ONE_EYED_COLLATION = 'el cotejo la emparejó mal'
PRUNE_REMOVE = 'la poda la quitó del pie'
PRUNE_KEEP = 'la poda no la quitó'
WITHOUT_MARK = 'la marca de abreviación no se vio'


def _set_aside(s: Output) -> set:
    """Witnesses excluded by the sanity gate. A gate failure is not an
    aligner failure: no witness reached alignment."""
    x = (s.declared or {}).get('testigos descartados') or {}
    return set(x if isinstance(x, dict) else x or ())


def foreign_book(unit: str, base: str, ajeno: str, witness: str = 'Ce',
                fraction: float = 1.0, others: dict = None) -> Book:
    """A ledger with a witness that is NOT this unit, exercising the gate.

    This was the only scored stage never observed triggering: a witness
    fabricated from the base resembles it too closely for exclusion, so
    the stage existed in verdicts but not actual runs.

    `fraccion` is the fraction replaced by unrelated text at the end:
    a window landing on the wrong page is truncated this way, not through
    scattered substitutions. **Only two values supply ground truth; the
    rest is calibration**: at 1.0 the witness is another work and the gate
    MUST exclude it; at 0.0 it is this unit and MUST NOT be excluded. Between
    lies the measured 0.30 threshold, a decision rather than a fact; there
    this produces a curve, not a pass/fail judgment.
    """
    pal = base.split()
    cut = int(len(pal) * (1 - fraction))
    foreign = ajeno.split()[:max(1, len(pal) - cut)]
    text = ' '.join(pal[:cut] + foreign)
    witnesses = dict(others or {})
    witnesses[witness] = text
    return Book(unit=unit, base=base, witnesses=witnesses, semilla=0,
                 alterations=(Alteration(
                     witness, 'ajeno', 0, len(pal), '', 'nada',
                     declare=(('testigos descartados', 1),),
                     note=f'{fraction:.0%} del testigo es otra unidad'),))


def _link(a: Alteration, touches_i: list, touches_c: list, set_aside: set) -> str:
    """The pipeline stage where this alteration failed.

    Check from outside inward: if the witness never entered, asking about
    alignment is meaningless. The most useful distinction is the final one:
    a variant detected correctly by the aligner but removed by pruning is
    not an alignment failure, though both leave the same apparatus gap.
    """
    if a.witness in set_aside:
        return GATE
    # The gate can fail BOTH ways: excluding the correct unit —above— or
    # admitting the wrong one. Without this case, an unrelated witness
    # admitted by the gate would be blamed on pruning, where
    # nobody would fix it.
    if a.tipo == 'ajeno':
        return GATE
    if a.expected_ok == 'nada':
        return PRUNE_KEEP
    if a.expected_ok == 'abbr':
        # **Since N16 (2026-10-09), abbreviation is printed** as `abridges`.
        # An omission result means the mark was missed; no output means collation
        # missed the abbreviation or pruning removed it.
        if touches_i:
            return WITHOUT_MARK
        if any(a.witness in v.abbreviate for v in touches_c):
            return PRUNE_REMOVE
        return WITHOUT_MARK
    if not touches_c:
        return BLIND_COLLATION
    if not any(v.readings.get(a.witness) == a.lectura for v in touches_c):
        return ONE_EYED_COLLATION
    return PRUNE_REMOVE


def judge(libro: Book, output: Output = None) -> Verdict:
    """Compare the ledger's recorded expectations with pipeline output.

    Judge each expectation by its own rule, since they differ:

    - `entry` — a PRINTED entry must cover the span, include this witness
      and report the fabricated reading. For omission, an empty reading
      **is** the datum, as in `pali_norm.lectura`.
    - `abbr` — must print **as abbreviation** (`abridges`): since N16
      (`NORMA-aparato.md`, 2026-10-09), abbreviation is collated, as in the
      model. From 2026-08-13 to 2026-10-09 it was pruned and the opposite
      was required here. Reporting omission remains the serious failure:
      an invented `om.`, and two editions "agreeing in an omission" is
      the classic argument for a genealogical relationship.
    - `nada` — no printed reading of this witness may overlap the span.
    - `declared` — the headnote count must also match.

    No tolerance in comparisons. The fabricated reading is literally what
    must print; exact equality is appropriate. If too strict, measure and
    report that rather than silently relaxing it.
    """
    s = output if output is not None else passes(libro)
    impresas = [(v, _span_of(v)) for v in s.printed_items]
    crudas = [(v, _span_of(v)) for v in s.raw_items]

    # Declarations with matching counts prove detection of phenomena resolved
    # before collation, which leave no trace in entries.
    _declaration = _declarations(libro, s)
    cuadran = {n for n, (esp, sal) in _declaration.items() if sal >= esp > 0}
    # …and alternative routes, absent from expectations because the ledger
    # does not name them: a pipeline count suffices.
    cuadran |= {n for alias in ROUTES.values() for n in alias
                if isinstance(s.declared.get(n), int) and s.declared[n] > 0
                or isinstance(s.declared.get(n), dict) and s.declared[n]}
    is_ok, wrong, pruned, declaradas, blind = [], [], 0, 0, 0
    explained = set()
    set_aside = _set_aside(s)
    links = []

    def fails(a, motivo, touches_i, touches_c):
        """Record a failure's reason AND pipeline stage together, in one place:
        separate recording allows them to become unsynchronized."""
        wrong.append((a, motivo))
        links.append((a, _link(a, touches_i, touches_c, set_aside)))

    for a in libro.alterations:
        touches_i = [v for v, t in impresas if _overlap(a, t) and a.witness in v.readings]
        touches_c = [v for v, t in crudas if _overlap(a, t) and a.witness in v.readings]
        for v in touches_i:
            explained.add((id(v), a.witness))

        if a.expected_ok == 'entrada':
            if not touches_i:
                fails(a, 'no sale entrada', touches_i, touches_c)
            elif not any(v.readings[a.witness] == a.lectura for v in touches_i):
                leido = touches_i[0].readings[a.witness]
                fails(a, f'lee otra cosa: {leido!r} por {a.lectura!r}',
                      touches_i, touches_c)
            else:
                is_ok.append(a)
        elif a.expected_ok == 'abbr':
            como_omision = [v for v in touches_i
                            if not v.readings[a.witness]
                            and v.silent(a.witness) != 'abbr.']
            if como_omision:
                fails(a, 'se imprime, y como omisión inventada',
                      touches_i, touches_c)
            elif not any(a.witness in v.abbreviate for v in touches_c):
                fails(a, 'el cotejo no la vio abreviar', touches_i, touches_c)
            elif not touches_i:
                fails(a, 'la abreviación no llega al pie', touches_i, touches_c)
            else:
                is_ok.append(a)
        elif a.expected_ok == 'nada':
            if touches_i:
                fails(a, 'sale entrada donde no debía', touches_i, touches_c)
            else:
                is_ok.append(a)
                if touches_c:
                    pruned += 1
                elif any(alias in cuadran
                     for n, _ in a.declare for alias in ROUTES.get(n, (n,))):
                    declaradas += 1
                else:
                    blind += 1
        else:                                    # 'declarado'
            is_ok.append(a)

    # Excess: printed readings unexplained by any alteration.
    surplus = tuple(
        (v.position, v.base, sig, lec)
        for v, _ in impresas for sig, lec in v.readings.items()
        if (id(v), sig) not in explained)

    return Verdict(libro.unit, tuple(is_ok), tuple(wrong), surplus,
                     pruned, declaradas, blind, _declarations(libro, s),
                     tuple(links), _reach(libro, s))


def _reach(libro: Book, s: Output) -> tuple:
    """Spans deemed abbreviated by the pipeline against fabricated spans.

    Read both figures together, like accuracy and excess: **how many
    abbreviations fall within a span** and **how much text labeled
    abbreviated was never abbreviated**. The first alone cannot fail:
    a span covering the entire unit would score perfectly.

    Spans use INCLUSIVE final endpoints, as in `colmena.dentro`; conversion
    belongs here alone.
    """
    covered = words = de_mas = 0
    total = sum(1 for a in libro.alterations if a.tipo == 'abreviacion')
    for siglum in libro.witnesses:
        ts = (s.spans or {}).get(siglum) or []
        ground_truth = {i for a in libro.alterations
                  if a.tipo == 'abreviacion' and a.witness == siglum
                  for i in range(a.desde, a.hasta)}
        cover = {i for x, y in ts for i in range(x, y + 1)}
        covered += sum(1 for a in libro.alterations
                         if a.tipo == 'abreviacion' and a.witness == siglum
                         and any(x <= a.desde and a.hasta - 1 <= y for x, y in ts))
        words += len(cover)
        de_mas += len(cover - ground_truth)
    return (covered, total, words, de_mas)


def _declarations(libro: Book, s: Output) -> dict:
    """Name → (expected, actual).

    **Compare totals, not individual alterations**: headnote counts are
    aggregates without attribution to individual alterations. This is weaker
    than comparing entries and should be interpreted accordingly: it shows
    that the pipeline resolved at least that many cases, not which ones.
    """
    expected: dict = {}
    for a in libro.alterations:
        for name, n in a.declare:
            expected[name] = expected.get(name, 0) + n
    out = {}
    for name, n in expected.items():
        came_out = s.declared.get(name, 0)
        out[name] = (n, sum(came_out.values()) if isinstance(came_out, dict) else came_out)
    return out


def _neighboring(units: list, k: int) -> tuple:
    """Base text of the preceding and following units, in collation form.

    Request through `complete_vri_text`, which returns the span without
    collation: neighbors supply window padding, not witnesses; collating
    them would cost two additional units for every judged unit.
    """
    from foureditions.alignment import collate as collate

    out = []
    for j in (k - 1, k + 1):
        t = ''
        if 0 <= j < len(units):
            try:
                t = collate._for_collation(collate.complete_vri_text(units, j) or '')
            except Exception:
                t = ''                   # an unresolved neighbor is not an error
        out.append(t)
    return tuple(out)


# ═════════════════════════════════════════════ phase 7 · user command
_REASONS = {
    'no sale entrada': 'el aparato no dice nada de una variante que existe',
    'lee otra cosa': 'la entrada sale, pero atribuye una lectura que no es',
    'sale entrada donde no debía': 'imprime lo que es convención, no variante',
    'se imprime, y como omisión inventada': 'una abreviación llega al pie como '
                                            'omisión: dice que el testigo calla '
                                            'donde solo declina repetirse',
    'el cotejo no la vio abreviar': 'la abreviación no se reconoció como tal',
    'la abreviación no llega al pie': 'la abreviación se cotejó pero no se imprime',
}


def informe(v: Verdict, output: Output = None) -> str:
    """A Spanish verdict readable without opening the code.

    Present accuracy and excess together: separately they mislead. Accuracy
    alone would be perfect for an apparatus printing an entry at every word.
    """
    n = len(v.is_ok) + len(v.wrong)
    L = [f'{v.unit} · {n} alteraciones fabricadas',
         '',
         f'  aciertos          {v.hits:6.1%}  ({len(v.is_ok)} de {n})']
    names = {'entrada': 'tenía que salir una entrada',
               'nada': 'no tenía que salir nada',
               'abbr': 'tenía que constar como abreviación',
               'declarado': 'tenía que contarlo la nota preliminar'}
    for k, (b, m) in sorted(v.by_wait().items()):
        L.append(f'      {names.get(k, k):<34} {b / (b + m):6.1%}  ({b} de {b + m})')
    L += ['',
          f'  entradas que nadie pidió   {len(v.surplus)}   '
          '← el aparato imprime lo que ninguna alteración explica']
    if v.reach[1] or v.reach[2]:
        L += ['',
              f'  abreviaciones dentro de un tramo   {v.coverage():6.1%}  '
              f'({v.reach[0]} de {v.reach[1]})',
              f'  de lo que los tramos dan por abreviado, sin abreviar   '
              f'{v.excess_scope():6.1%}  ({v.reach[3]} de {v.reach[2]} '
              f'palabras)   ← ahí un `om.` se vuelve `abbr.`']
    if v.pruned or v.declared_items or v.blind:
        L.append('')
        L.append('  de lo que NO tenía que salir, cómo consta que el camino lo vio:')
        L.append(f'      lo vio cotejando y lo podó al final   {v.pruned}')
        L.append(f'      lo resolvió antes de cotejar, y lo declara   {v.declared_items}')
        L.append(f'      sin prueba de que lo viera   {v.blind}'
                 + ('   ← el pie sale limpio por casualidad' if v.blind else ''))
    if v.wrong:
        L += ['', '  qué falló:']
        for reason, cuantas in v.motivos().items():
            L.append(f'      {cuantas:>4}  {_REASONS.get(reason, reason)}')
        # …and WHERE it was lost, a separate question: one reason can arise at
        # different stages requiring repairs in different places.
        L += ['', '  de qué eslabón se cayó:']
        for eslabon, cuantas in v.by_link().items():
            L.append(f'      {cuantas:>4}  {eslabon}')
    if v.declarations:
        L += ['', '  lo que la nota preliminar tenía que contar (esperado → dicho):']
        for name, (esp, sal) in sorted(v.declarations.items()):
            other_route_note = ''
            if sal < esp:
                # Reporting an undercount alone is insufficient: the pipeline counts the
                # same phenomenon through multiple routes —a join reversed before collation
                # is not declared as sandhi—; omitting this would report a
                # nonexistent gap.
                other = [n for n in ROUTES.get(name, ()) if n != name]
                por_otra = 0
                for n in other:
                    x = (output.declared.get(n, 0) if output else 0)
                    por_otra += sum(x.values()) if isinstance(x, dict) else x
                other_route_note = (f'   (+{por_otra} por otra ruta: {", ".join(other)})'
                         if por_otra else '   ← se queda corta')
            L.append(f'      {name:<34} {esp:>5} → {sal}{other_route_note}')
    return '\n'.join(L)


def _run_as_main():
    import sys

    from foureditions.alignment import collate as collate

    args = [a for a in sys.argv[1:]]
    semilla = 3
    if '--seed' in args:
        semilla = int(args.pop(args.index('--seed') + 1))
        args.remove('--seed')
    units = collate._units()
    if '--book' in args:
        libro = args[args.index('--book') + 1]
        limit = int(args[args.index('--limit') + 1]) if '--limit' in args else 5
        idx = [k for k, u in enumerate(units)
               if u['id'].split()[0] == libro
               and 'quarantine' not in (u.get('flags') or [])][:limit]
    else:
        idx = []
        for consulta in (args or ['MN 1']):
            k = collate.locate(units, consulta)
            if k is not None:
                idx.append(k)

    total = [0, 0, 0, 0]          # correct, incorrect, excess, printed readings
    for k in idx:
        base = collate._for_collation(collate.aparato(units, k)[0] or '')
        if not base.split():
            print(f'{units[k]["id"]}: sin texto base', file=sys.stderr)
            continue
        lib = fabricate(units[k]['id'], base, seed=semilla,
                      vecinos=_neighboring(units, k))
        fallos = review(lib)
        if fallos:
            # A malformed ledger produces a plausible verdict, not an error.
            # Report it without judging.
            print(f'{lib.unit}: libro mal formado · {fallos[0]}', file=sys.stderr)
            continue
        s = passes(lib)
        v = judge(lib, s)
        print(informe(v, s))
        print()
        total[0] += len(v.is_ok)
        total[1] += len(v.wrong)
        total[2] += len(v.surplus)
        total[3] += sum(len(x.readings) for x in s.printed_items)

    if len(idx) > 1 and total[0] + total[1]:
        print(f'TOTAL {len(idx)} unidades · aciertos '
              f'{total[0] / (total[0] + total[1]):.1%} '
              f'({total[0]} de {total[0] + total[1]}) · '
              f'exceso {total[2]} de {total[3]} lecturas impresas '
              f'= {total[2] / max(1, total[3]):.1%}')
    print('\nLo fabricado no es el corpus: mide qué hace el camino con '
          'alteraciones conocidas.\nLas dos cifras se leen juntas — la de '
          'aciertos sola la sacaría perfecta\nun aparato que imprimiera una '
          'entrada en cada palabra.')


if __name__ == '__main__':
    _run_as_main()
