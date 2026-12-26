#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""colmena — four ants walk their texts and the swarm coordinates them.

Jorge's idea (2026-08-11). Each edition is an ant walking its own
text. When one meets a peyyāla it **announces it and skips the span**; the announcement
goes to the swarm, which has the four cursors in view and decides where it
rejoins. What the colony delivers are the ABBREVIATED SPANS in words of
the base — it does not replace CollateX, which is still the only one producing the
apparatus.

**What problem it solves, that neither CollateX nor `align` solved.** When the
abbreviated formula repeats inside the span itself, there are two equally
valid ways of splicing the witness with the base and string similarity cannot
choose: in MN 14 the PTS prints `ādīnavo …pe… ayaṃ mahānāma kāmānaṃ ādīnavo`, and
that second half matches the repetition at word 591 as well as
the one at 786. CollateX chose one and `align` the other, and each got one
end of the span right.

The tie-break is not similarity: **it is what happens afterwards**. The ant that
resumes where it should keeps walking in step with the others; the one that resumes at the
wrong repetition falls out of step within a few words, because the text that
follows is not its own. That is why the swarm scores not the rejoin site but
the march afterwards, and that is why the ants need to walk at the same time.

There is no threshold to calibrate: among the candidates the one with the GREATEST later
agreement is chosen, and on a tie the nearest. If no candidate agrees more
than chance, **no span is asserted** — saying `om.` is preferred
to inventing an abbreviation, the same rule that governs the whole project.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.colony')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import os
from dataclasses import dataclass, field

from foureditions.alignment import pali_norm as pn
from foureditions.alignment import peyyala as peyyala

# How far past the rejoin is looked to judge it. It is not a threshold —there is no
# cut to clear—: it is the length of the march test with which the
# candidates are compared with each other. Twenty words are enough to tell the good
# repetition from the bad, and overshooting only costs time.
WINDOW = 20

#: **The walk's comparisons, in integers** (phase 5 of `PLAN-cython.md`). Measured:
#: `_same` costs 520 ns per call and the comparison it makes inside is 132, so
#: what is paid is the trip back to the interpreter; with one integer per canonical form the
#: comparison stays an `==` and the step before compiling the walk is done.
#: It can be switched off to compare the two paths: identical `spans` is the
#: gate of this phase, and it is measured with this on and off.
CODES = True

#: **The compiled walk** (phase 5 of `PLAN-cython.md`, 2026-10-07): the three functions
#: further down —`_code_agreement`, `_short_step`, `_rejoin`— calling each other in
#: C, over the same integer codes `encode` already computes. Same pattern as
#: `cython_alineador`: it is switched on with `FOUREDITIONS_COLMENA=c`, and without the
#: compiled `.so` —another machine, another Python version— the switch does nothing and the
#: walk runs in Python exactly as before. It is checked live, not once on
#: loading the module, to be able to measure with the variable on and off in the same
#: session.
_FAST_MODULE = None


def _fast_available() -> bool:
    global _FAST_MODULE
    if _FAST_MODULE is None:
        try:
            from foureditions.accelerators import colony_fast
            _FAST_MODULE = colony_fast
        except ImportError:
            _FAST_MODULE = False
    return _FAST_MODULE is not False


def _fast_requested() -> bool:
    return os.environ.get('FOUREDITIONS_COLMENA', '').lower() in (
        'c', 'cython', '1', 'sí', 'si')

# How far an ant looks to resynchronise **while walking**, which is not the same
# as rejoining after a stop and cannot use the same search. While walking,
# what separates two editions is a variant or one word more: the pair
# is one or two steps away, and the NEAREST is taken. Searching here with the long
# reach was this module's first error — an ordinary word appears a hundred
# times in twelve hundred, and the base cursor landed on 1,268 before
# reaching the first stop. It is the same figure and the same reason as in
# `collate.LOOK`.
LOOK = 40


# Each ant walks a different forest, and that is why it adapts to its own although
# it sends the same signals as the others. What changes, measured and not assumed:
#
#   · **What it prints that is not text.** The PTS does not repeat a formula already given: it
#     abbreviates it by initials —`c u` for `cittassa upakkileso`, `dh. d.`—, and
#     Pāli has no one-letter words (the shortest, `ca`, already has two), so
#     a loose letter can only be that. If the ant rejoins
#     right behind a mark with its initials, searching by them
#     finds nothing: in MN 14 it happens in six of its eight stops.
#
#   · **Where it enters.** The Thai is cited by lines and its forest IS the
#     unit: it enters at the first word. The PTS and the BJT are cited by page,
#     and a page carries text of the neighbouring units, so they enter with
#     dozens of words in front that are not from here. Assuming the four
#     start together burns those two's short resynchronisation before
#     reaching their first stop.
_WITH_SURPLUS = {'pts', 'bjt'}             # those cited by page

# **The PTS is not one forest, it is many** (Jorge's warning, 2026-08-11). Nearly every
# book was edited by another person in another decade and each printed in their own way, so
# one single ant for the whole edition assumes a homogeneity that does not
# exist. What really changes for walking is whether the book abbreviates BY
# INITIALS —`c u`, `dh. d.`—, because those loose letters are not text and cannot
# anchor a rejoin.
#
# Measured book by book over 90 pages of each (forms per 10,000 words):
# **it is Trenckner's habit and not the PTS's**. MN I, his, uses them; MN II and III,
# Chalmers's, do not use them at all. The Jātaka IV-VI spends them lavishly
# (61-85) and the Yamaka II is off the chart (1,382).
PTS_INITIALS = {
    'Vin I', 'Vin II', 'Vin III', 'Vin IV', 'Vin V',        # Oldenberg
    'MN I',                                                  # Trenckner
    'Ja IV', 'Ja V', 'Ja VI',
    'Yam I', 'Yam II', 'Tikap III', 'Th & Th',
}


def _book(referencia: str) -> str:
    """From `MN I 92` to `MN I`: the PTS citation carries the book in front."""
    parts = (referencia or '').rsplit(' ', 1)
    return parts[0].strip() if len(parts) == 2 and parts[1].isdigit() else ''


def abbreviate_by_initials(edicion: str, references: list) -> bool:
    """Does the book this ant walks abbreviate by initials?

    Without references it is not known which book it is, and then **it is not assumed**: the
    answer is no. Assuming yes would discard as an abbreviation letters that in
    another book could be something else.
    """
    if edicion != 'pts' or not references:
        return False
    return _book(references[0]) in PTS_INITIALS


def _is_initial(word: str) -> bool:
    return len(word) == 1 and word.isalpha()


_canonical = None


def _same(a: str, b: str) -> bool:
    """Do these two words read the same, for the purpose of walking?

    **Not with exact equality**, which here is blindness. Two editions write the
    same sequence with the nasal assimilated or unassimilated —`bhavaṃ hi` against
    `bhavañhi`— and that is a rule of the language, not a different reading: the
    project already has it solved in `canonical_sandhi`, which is the same yardstick with
    which the apparatus decides not to record those differences. Using a
    different one here would be measuring with two yardsticks.

    Measured: with exact equality, 14 % of Sᵉ's stops that did not close
    had the rejoin in front and it was not seen.
    """
    if a == b:
        return True
    global _canonical
    if _canonical is None:
        from foureditions.alignment.collate import canonical_sandhi
        _canonical = canonical_sandhi
    return _canonical(a) == _canonical(b)


@dataclass
class Codes:
    """A unit's words translated to integers, to compare cheaply.

    One code per **canonical form**, and the vocabulary is shared between the base and the
    ant —otherwise, two equal forms would have different codes and the comparison
    would lie—. The code of a junction (`x+y`) is asked for with the text, because the canonical
    form is not compositional: `canonica('tam') + canonica('enaṃ')` is not
    `canonica('tamenaṃ')`.

    Phase 5 of `PLAN-cython.md`: what the walk costs is the trip back to the interpreter, not
    the comparison, so the step before compiling it is leaving the comparisons in
    integers.
    """

    #: **Two dictionaries, and the outer one is the one consulted.** The code is assigned
    #: by CANONICAL form —`dhammaṃ` and `dhammaṁ` have to share it—, but it is asked for
    #: by the text as is: searching a vocabulary indexed by the canonical form using
    #: the raw text fails nearly always, and then each failure canonised, which is
    #: exactly what the codes come to remove. Measured before fixing it: the
    #: gain on DN 1 was 1.11× when the profile said there was 26 % to scrape.
    por_texto: dict = field(default_factory=dict)
    by_form: dict = field(default_factory=dict)
    base: list = field(default_factory=list)
    ant: list = field(default_factory=list)
    #: **The junctions, precomputed** (phase 5 of `PLAN-cython.md`): the code of the
    #: concatenation of each word with the next, one entry fewer than `base` and
    #: `ant` respectively. It is what `_code_agreement` asked for on the fly with
    #: `self.de(base[b+k] + base[b+k+1])`; computing it whole in advance does not change
    #: what compares equal —the canonical form decides equality, not the order in which the
    #: code was asked for— and leaves the walk comparing integers without going back to Python.
    jb: list = field(default_factory=list)
    jh: list = field(default_factory=list)
    #: A 0/1 per word of the ant: whether it is a loose initial (`_is_initial`), which
    #: is the way Trenckner's PTS abbreviates and counts neither for nor
    #: against when walking. A vector and not a function, so that the compiled walk does not have
    #: to go back to Python to ask it at each word.
    is_initial: list = field(default_factory=list)
    #: The `colony_fast.Walk` object, if the `.so` is there and it was asked for by the
    #: environment variable; `None` in any other case, and then the three
    #: functions below run in Python exactly as before this phase.
    fast: object = None
    #: **The base index, code → positions** (`PLAN-generacion.md`): where
    #: each code appears, as a word (`index_base`) and as a junction of two
    #: (`joined_index`), in ascending order —they are filled walking `base` and `jb` in
    #: order, so there is no need to sort afterwards—. It is what allows generating the
    #: candidates of `_rejoin` instead of enumerating the whole base.
    index_base: dict = field(default_factory=dict)
    joined_index: dict = field(default_factory=dict)

    def de(self, text: str) -> int:
        """The code of any text (one word, or a junction of two)."""
        c = self.por_texto.get(text)
        if c is None:
            from foureditions.alignment.collate import canonical_sandhi
            c = self.by_form.setdefault(canonical_sandhi(text),
                                          len(self.by_form))
            self.por_texto[text] = c
        return c


def encode(base: list, h: Ant) -> Codes:
    """Translates the base and an ant's words to codes, with one vocabulary.

    **Once per ant and base** (`PLAN-cython-colacion.md`, phase 5): `spans` and `by_chunks`
    ask for the same codes of the same ant against the same base list; the second call gets the
    first's. The compiled walk can be shared: its only state, the stamp of `rejoin`, grows
    monotonically and is compared only against itself."""
    memo = getattr(h, '_codes', None)
    if memo is not None and memo[0] is base and memo[1] == len(base) \
            and memo[2] == (CODES, _fast_available() and _fast_requested()):
        return memo[3]
    codes = _encode(base, h)
    h._codes = (base, len(base), (CODES, _fast_available() and _fast_requested()), codes)
    return codes


def _encode(base: list, h: Ant) -> Codes:
    fast = _fast_available() and _fast_requested()
    if fast and ENCODE_IN_C and hasattr(_FAST_MODULE, 'encode'):
        from foureditions.alignment.collate import canonical_sandhi
        codes = Codes()
        (codes.base, codes.ant, codes.jb, codes.jh, initial, codes.por_texto,
         codes.by_form) = _FAST_MODULE.encode(base, h.words, canonical_sandhi)
        codes.is_initial = list(initial)
        # `index_base`/`joined_index` are left empty: only the Python `_candidates` reads them,
        # and with the compiled walk `Walk` builds its own index (CSR)
        codes.fast = _FAST_MODULE.Walk(
            codes.base, codes.jb, codes.ant, codes.jh, initial,
            h.abbreviate_by_initials, WINDOW, LOOK, len(codes.by_form))
        return codes
    return _encode_py(base, h)


#: The codes in one C loop (`colony_fast.encode`), with the compiled walk.
ENCODE_IN_C = True


def _encode_py(base: list, h: Ant) -> Codes:
    codes = Codes()
    codes.base = [codes.de(w) for w in base]
    codes.ant = [codes.de(w) for w in h.words]
    codes.jb = [codes.de(base[i] + base[i + 1]) for i in range(len(base) - 1)]
    codes.jh = [codes.de(h.words[i] + h.words[i + 1])
             for i in range(len(h.words) - 1)]
    codes.is_initial = [1 if _is_initial(w) else 0 for w in h.words]
    for i, x in enumerate(codes.base):
        codes.index_base.setdefault(x, []).append(i)
    for i, x in enumerate(codes.jb):
        codes.joined_index.setdefault(x, []).append(i)
    if _fast_available() and _fast_requested():
        codes.fast = _FAST_MODULE.Walk(
            codes.base, codes.jb, codes.ant, codes.jh, bytes(codes.is_initial),
            h.abbreviate_by_initials, WINDOW, LOOK, len(codes.by_form))
    return codes


def _code_agreement(base: list, cb: list, b: int, ant_: Ant, ch: list,
                 codes: Codes, h: int) -> int:
    """`_agreement` with integers: the same, without canonising or comparing strings.

    The code of a junction is asked for only when needed —the two branches that cover
    one edition splitting what the other joins—, and then the text is composed with
    the real words, not with their codes.

    **With the compiled walk** (`cod.fast`), the whole count runs in C over the
    junctions already computed: what is below is the Python path, which is still the
    default.
    """
    if codes is not None and codes.fast is not None:
        return codes.fast.agreement(b, h)
    n = k = j = 0
    while k < WINDOW:
        if b + k >= len(base) or h + j >= len(ant_.words):
            break
        if ant_.abbreviate_by_initials and _is_initial(ant_.words[h + j]):
            j += 1
            continue
        x, y = cb[b + k], ch[h + j]
        if x == y:
            n += 1; k += 1; j += 1
        elif (b + k + 1 < len(base)
              and codes.de(base[b + k] + base[b + k + 1]) == y):
            n += 1; k += 2; j += 1
        elif (h + j + 1 < len(ant_.words)
              and x == codes.de(ant_.words[h + j] + ant_.words[h + j + 1])):
            n += 1; k += 1; j += 2
        else:
            k += 1; j += 1
    return n


@dataclass(frozen=True)
class Memory:
    """A peyyāla the ant has already passed, with everything it knows of it.

    It is what it brings to the centre of the colony. Without the reference, "Eᵉ abbreviates here"
    cannot be cited or checked; with it, it is said **on which page of its
    edition** it does so, which is what an apparatus has to declare.
    """
    stop: int                 # where it stopped, in its own words
    desde: int                  # first word of the base it does not print
    hasta: int                  # last
    referencia: str = ''        # where it was on stopping (its page, its leaf)
    brought: int = 0            # its own words read so far
    derive: int = 0             # path integration: base walked − its own

    @property
    def skipped(self) -> int:
        return self.hasta - self.desde + 1

    def __str__(self) -> str:
        where = f' [{self.referencia}]' if self.referencia else ''
        return f'{self.desde}-{self.hasta} ({self.skipped} palabras){where}'


@dataclass(frozen=True)
class Stop:
    """A mark the ant passed and the swarm could NOT close.

    It is kept with its cause because silencing it would be the worst of both worlds: the
    edition abbreviates there, the apparatus will say `om.`, and nothing would warn that it is
    known to abbreviate but not how far. A silence that looks like a success.
    """
    stop: int
    cause: str
    referencia: str = ''
    base: int = -1              # where the BASE cursor stayed, or -1

    def __str__(self) -> str:
        where = f' [{self.referencia}]' if self.referencia else ''
        near = f' (base {self.base})' if self.base >= 0 else ''
        return f'palabra {self.stop}{where}{near}: {self.cause}'


@dataclass
class Ant:
    """An edition walking its text, with its stops noted.

    `words` is the text as the collation sees it. `stops` keeps, for
    each mark, the index of the word BEFORE which it stops: that is, the
    first it prints on rejoining. They are counted when splitting the text by its
    marks and converting each piece by the same path as the collation, not
    afterwards: counting positions in one text and using them in another is the error that in
    this project has spoiled three measurements.
    """
    edicion: str
    words: list
    stops: list = field(default_factory=list)
    abbreviate_by_initials: bool = False     # the PTS: `c u`, `dh. d.`
    carries_surplus: bool = False                # cited by page: enters late
    referencias: list = field(default_factory=list)   # its citation, word by word
    memory: list = field(default_factory=list)       # what it brings back
    unclosed: list = field(default_factory=list)    # and what it could not close
    entry: int = 0                # at which of ITS words it entered the unit

    def donde(self, i: int) -> str:
        """Which of its pages or passages its word `i` falls on."""
        if not self.referencias:
            return ''
        return self.referencias[min(i, len(self.referencias) - 1)]

    def __len__(self) -> int:
        return len(self.words)

    def __str__(self) -> str:
        return (f'{self.edicion}: {len(self.words)} palabras, '
                f'{len(self.stops)} paradas')


def ant(text=None, edicion: str = '', ya_normalizado: bool = True,
            sheets: list = None) -> Ant:
    """Prepares an ant: its text split by its marks, with the stops.

    With `ya_normalizado` the text comes from `collate.texts`, where `pali_norm`
    already translated each mark into the target notation. With raw text `peyyala`
    is asked, which is who knows how each edition marks.

    `sheets` is [(reference, text)] — its pages, its leaves or its passages, each
    with the citation it has in ITS edition. Given them, the ant knows
    at every moment where it is and can say so on coming back; without them it walks
    the same, but what it brings cannot be cited.
    """
    from foureditions.alignment import collate as collate                      # late: collate imports this module
    pieces = sheets if sheets is not None else [('', text or '')]
    words, stops, references = [], [], []
    for reference, piece in pieces:
        if ya_normalizado:
            chunks = collate._PEYYALA.split(piece or '')
        else:
            chunks = [pn.normalize(t, edicion)
                      for t in peyyala.part(piece or '', edicion)]
        for k, chunk in enumerate(chunks):
            if k:
                stops.append(len(words))
            nuevas = collate._for_collation(chunk).split()
            words.extend(nuevas)
            references.extend([reference] * len(nuevas))
    return Ant(edicion, words, stops,
                   abbreviate_by_initials=abbreviate_by_initials(edicion, references),
                   carries_surplus=edicion in _WITH_SURPLUS,
                   referencias=references)


def _agreement(base: list, b: int, ant_: Ant, h: int) -> int:
    """How many of the next VENTANA words the two read the same.

    The initials with which its edition abbreviates count neither for nor against:
    they are not its text, they are its way of not repeating it.
    """
    n = k = j = 0
    while k < WINDOW:
        if b + k >= len(base) or h + j >= len(ant_.words):
            break
        y = ant_.words[h + j]
        if ant_.abbreviate_by_initials and _is_initial(y):
            j += 1                      # its initial counts neither for nor against
            continue
        x = base[b + k]
        if _same(x, y):
            n += 1; k += 1; j += 1
        elif b + k + 1 < len(base) and _same(x + base[b + k + 1], y):
            n += 1; k += 2; j += 1      # the base splits what the ant joins
        elif h + j + 1 < len(ant_.words) and _same(x, y + ant_.words[h + j + 1]):
            n += 1; k += 1; j += 2      # and the reverse
        else:
            k += 1; j += 1
    return n


def enters(base: list, h: Ant, codes: Codes = None) -> int:
    """At which base word this ant enters the unit.

    Those cited by page arrive with text of the neighbouring units in front;
    starting the four together burns those two's short resynchronisation
    before their first stop. The one cited by lines enters at the first.

    **With the codes** (`cod`, 2026-11-01) the count is `_code_agreement` —in C if the
    walk is compiled—: the same equality (the canonical form decides), without
    canonising strings at each of the ant's words; it was ~8 % of the collation.
    """
    if not h.carries_surplus or not h.words or not base:
        return 0
    best, best_n = 0, 0
    for k in range(len(h.words)):
        n = (_agreement(base, 0, h, k) if codes is None
             else _code_agreement(base, codes.base, 0, h, codes.ant, codes, k))
        if n > best_n:
            best, best_n = k, n
    return best if best_n > 2 else 0


def _short_step(base: list, b: int, h: Ant, cursor: int, limit: int,
                codes: Codes = None) -> tuple:
    """How to get past a disagreement while walking: (base advance, ant advance).

    The SHORTEST resynchronisation is searched for —the base has one word more, or
    the ant has— and not the one that resembles most from afar. If none appears
    within the look-ahead, it is a substitution: both advance, which is
    what keeps drift from accumulating.

    **The jump of more than one step requires TWO consecutive words.** Before,
    one was enough, and that asymmetry was the hole the cascade was born through: the
    rejoin asks for three words because a single one is common chance in
    formulaic text, but the walk accepted ONE for a jump of up to
    forty. Instrumented on known truth: a word inserted by the
    witness —common, because it comes from its own vocabulary— finds that
    spurious match a few words away and the base cursor jumps
    falsely; hence the 71 % of failures with the rejoin behind. Two
    after-the-fact fixes (tying to bigrams, searching backwards) failed;
    this attacks where the information is destroyed, not downstream. The step of ONE
    position keeps one word: there chance can hardly deflect.

    **With the compiled walk**, it delegates wholly to C (`codes.fast.short_step`); without it
    it runs as always.
    """
    if codes is not None and codes.fast is not None:
        return codes.fast.short_step(b, cursor, limit)
    lim = min(limit, len(h.words))
    if codes is not None:
        cb, ch = codes.base, codes.ant

        def equal(i, j):
            return 0 <= i < len(cb) and 0 <= j < len(ch) and cb[i] == ch[j]
    else:
        def equal(i, j):
            return 0 <= i < len(base) and 0 <= j < len(h.words) \
                and _same(base[i], h.words[j])

    for d in range(1, LOOK + 1):
        if b + d < len(base) and equal(b + d, cursor):
            if d <= 1 or (cursor + 1 < lim and equal(b + d + 1, cursor + 1)):
                return d, 0
        if cursor + d < lim and equal(b, cursor + d):
            if d <= 1 or (b + 1 < len(base) and equal(b + 1, cursor + d + 1)):
                return 0, d
    return 1, 1


#: **Generating the rejoin candidates, instead of enumerating them** (Jorge,
#: 2026-10-07: "the underlying problem is not the filter, it is that the generation is
#: indiscriminate"; `PLAN-generacion.md`). With `GENERATE` off, `_rejoin`
#: tries each base position; on, it asks `Codes`'s index for them. It
#: can be switched off to compare the two paths, like `CODES`.
GENERATE = True


def _candidates(codes: Codes, h: Ant, p: int, ini: int, n_base: int) -> list:
    """The sites where the rejoin CAN win, generated from the index.

    **Why it is exact, and not an approximation.** A candidate with agreement 0 never
    wins —`_rejoin` starts from `acuerdo(desde) >= 0`—, and every candidate with
    agreement ≥ 1 has a FIRST match at `(b+k, h+j)`. Before it,
    `_code_agreement` has only done two things: advance `k` and `j` together on a
    mismatch, or advance only `j` when skipping an initial of the ant —the
    junction branches are only taken AT a match, never before—. So at the
    first match the offset is fixed by `j`: `k = (j - p) - s`, with
    `s` the initials skipped between `p` and `j`. Hence it is enough to walk the
    ant's window and ask the index where each word —and
    each junction— appears, instead of trying each base position.

    The first match is of three forms, and all three are generated, each
    searching in the index that corresponds to it (`cod.index_base` for a word
    of the base, `cod.joined_index` for a junction of two):

    | in `_code_agreement` | here |
    |---|---|
    | `cb[b+k] == ch[h+j]` | the word `h+j` in `index_base` |
    | `jb[b+k] == ch[h+j]` (the base splits what it joins) | the word `h+j` in `joined_index` |
    | `cb[b+k] == jh[h+j]` (it splits what the base joins) | the junction `h+j` in `index_base` |

    **Measured against the sweep, before adopting it** (`PLAN-generacion.md` §2 and
    §4, steps 0-3): 0 differences in `spans()`/`by_chunks()` of ten units of
    the four nikāyas and in a property test on fabricated text. What
    changes is how much is tried: 7-20 % of the base positions instead of
    100 %, and up to 6× faster in pure Python (DN 1: 7.53 s → 1.18 s).

    Returned in ascending order, without duplicates — the order is what keeps
    ties: between two candidates scoring the same, the earliest still wins,
    as in the sweep.
    """
    if codes.base and not codes.index_base:
        # codes made by the C encoder leave the index to `Walk`; built here if asked
        for i, x in enumerate(codes.base):
            codes.index_base.setdefault(x, []).append(i)
        for i, x in enumerate(codes.jb):
            codes.joined_index.setdefault(x, []).append(i)
    seen = set()
    excluded = []
    s = 0                        # initials of the ant skipped between p and j
    j = p
    while j < len(h.words):
        k = (j - p) - s
        if k >= WINDOW:
            break
        if h.abbreviate_by_initials and codes.is_initial[j]:
            s += 1
            j += 1
            continue
        candidatos_aqui = codes.index_base.get(codes.ant[j], ())
        if j < len(codes.jh):
            # it splits what the base joins: the junction `h+j` among the words
            candidatos_aqui = (*candidatos_aqui,
                               *codes.index_base.get(codes.jh[j], ()))
        # the base splits what it joins: the word `h+j` among the junctions
        candidatos_aqui = (*candidatos_aqui,
                           *codes.joined_index.get(codes.ant[j], ()))
        for position in candidatos_aqui:
            b = position - k
            if ini <= b < n_base and b not in seen:
                seen.add(b)
                excluded.append(b)
        j += 1
    excluded.sort()
    return excluded


def _rejoin(base: list, desde: int, h: Ant, stop: int,
                 floor: int = None, codes: Codes = None) -> int:
    """Where the ant comes back to the base after a stop, or -1 if not established.

    Of the candidate sites —see `_candidates`, which generates them instead of
    enumerating them— the one after which **they keep walking together** longest
    is chosen. That is the tie-break similarity cannot give: the two repetitions
    of the formula resemble alike, but only after one of them is the text
    that comes the one the ant brings.

    **Until 2026-10-07 each base position was tried.** Jorge: "more than 20
    million comparisons is an error that shows an absence of a candidate
    filter or indiscriminate generation… the underlying problem is not the
    filter, it is that the generation is indiscriminate". Measured on DN 1: of 435,238
    candidates scored, 91.3 % had agreement 0 and could never win, and only
    0.8 % was viable (`PLAN-generacion.md`). With `GENERATE` on (by
    default), the candidates are generated from `Codes`'s index —7-20 % of
    the base positions, depending on the unit— with the SAME result,
    proven and verified against the sweep (`test_colmena.py`,
    `test_cython.py`): 0 differences in ten units of the four nikāyas and in
    11,760 fabricated cases. `GENERA = False` goes back to the sweep, to compare
    the two paths.

    **And it also searches BACKWARDS, down to `suelo`** (Jorge, 2026-08-16). It is not
    an invented tolerance: `suelo` is the start of the last closed span,
    the last position at which the two are known to have gone together. It is needed
    because the cursor runs ahead when a stop fails, and then the
    good rejoin is behind and looking only forward it is never
    found. Read in MN 75: the Thai resumes with `kāyaviññeyyehi
    phoṭṭhabbehi iṭṭhehi…`, which the base carries at 584, 821 and **1011**; the cursor
    was at 1184 and the only candidate ahead was at 1445, so the
    span came out at 257 words the edition prints whole.

    This was built and discarded in August, and **it is brought back because then
    it was judged with yardsticks blind to the defect**: the count of spans and the ±3 of the
    fabricated truth, which does not reproduce the excess. Against the over-reach of the
    corpus, which does see it: **79.4 % → 63.6 %** over 25 units, with the spans
    from 114 to 93 and the words inside a span nearly halved. It costs 3 points
    of exact placement and 7 of ±3 on the fabricated yardstick, and **MN 14 does not move**.
    Both figures are in `CLAUDE.md`, and are read together.

    **With the compiled walk**, generation and scoring both run in C
    (`codes.fast.rejoin`, with the same CSR index as `_candidates` in
    Python); without it, Python as always, generating or not according to `GENERATE`.
    """
    if codes is not None and codes.fast is not None:
        return codes.fast.rejoin(desde, stop, -1 if floor is None else floor)
    if stop >= len(h.words):
        return -1
    # It is not anchored on the first word matching: it cannot be. The PTS resumes
    # with `ayaṃ` where the VRI writes `ayampi`, and requiring equality there left
    # unclosed exactly the span that motivated all this. What decides is the march.
    while (h.abbreviate_by_initials and stop < len(h.words)
           and _is_initial(h.words[stop])):
        stop += 1                     # its initials are an anchor for nothing
    # Up to the end of the base, without a ceiling. There was one (1,200 words) and it was a
    # figure by eye in a module whose doctrine is not to have them: it cost two
    # real failures in DN 34, and removing it improves placement on both yardsticks with
    # known truth (hard 55.9 → 58.8 % exact, clean 57.7 → 61.5 % — the
    # fabricated blocks reach 2,716 words and the ceiling cut them). The
    # guard against chance is not the ceiling: it is the march test.
    def agreement(b):
        if codes is None:
            return _agreement(base, b, h, stop)
        return _code_agreement(base, codes.base, b, h, codes.ant, codes, stop)

    best, best_n = -1, agreement(desde)
    start = desde + 1 if floor is None else floor
    # **The candidates are generated, not enumerated** (`PLAN-generacion.md`): without
    # codes there is no index to ask —`_same` compares by canonical form,
    # which cannot be indexed by equality without redoing what the codes already do—, so
    # that path still tries each position.
    candidatos = (_candidates(codes, h, stop, start, len(base))
                 if codes is not None and GENERATE else range(start, len(base)))
    for b in candidatos:
        if b == desde:
            continue                    # staying still already scores higher
        n = agreement(b)
        if n > best_n:
            best, best_n = b, n
    # Two conditions, and neither is a figure chosen by eye. Rejoining has
    # to go BETTER than not doing it —hence the starting score is that of
    # staying where it is—, and the agreement has to reach three words,
    # because two match by chance all the time in formulaic text.
    # Unless the ant has not three left: then it is asked for those it
    # has, which is what it can give. If it is not met, no span is asserted.
    minimum = min(3, len(h.words) - stop)
    return best if best_n >= minimum and best_n > 0 else -1


# How many base words can separate three aligned ones for them to count as
# a run and not as three coincidences. It comes from the same place as the rest of
# this module: two words match by chance all the time in formulaic text,
# three together no longer.
NEIGHBORHOOD = 6


def _chunks(h: Ant) -> list:
    """The ant's text split by its marks: [(desde, hasta), …].

    `stops` is the index of the first word it prints ON REJOINING,
    so each piece goes from a rejoin to the next mark.
    """
    cuts, prev = [], 0
    for p in h.stops:
        cuts.append((prev, p))
        prev = p
    cuts.append((prev, len(h.words)))
    return cuts


def _anchor(sites: list) -> Optional[int]:
    """Where a piece really starts: the first site that OPENS A RUN.

    Neither the minimum nor the first match: **a single spurious pairing
    ruins the edge**, and in MN 14 one is enough for the 470-word gap
    to disappear. Three aligned together tell an anchor from an accident, which
    is the same criterion with which `_rejoin` decides not to trust two.
    """
    if not sites:
        return None
    for k, s in enumerate(sites[:-2]):
        if sites[k + 2] - s <= NEIGHBORHOOD:
            return s
    return sites[0]


def _end_in_short(base: list, h: Ant, arranca: int, ini: int, end: int,
                  codes: Codes = None) -> int:
    """The end of a piece walked short from its known start. For
    the pieces the rejoin places: twenty words do not give room to drift."""
    if codes is not None and codes.fast is not None and hasattr(codes.fast, 'walk_to'):
        return codes.fast.walk_to(arranca, ini, end)[0] - 1
    b, c = arranca, ini
    while c < end and b < len(base):
        if (codes.base[b] == codes.ant[c] if codes is not None
                else _same(base[b], h.words[c])):
            b += 1; c += 1; continue
        db, dh = _short_step(base, b, h, c, end, codes)
        b += db; c += dh
    return b - 1


def by_chunks(base: list, h: Ant) -> list:
    """An ant's spans **without walking**: the runner places each piece.

    Jorge's design (2026-08-16), and the functions are separate on purpose:

    - **The analyst** —this ant— knows where ITS marks are and how its
      volume abbreviates. That the runner does not know nor needs to.
    - **The runner** only has the duty of placing a piece in the base. It goes out
      once per piece, so **between piece and piece it jumps**: each one is
      aligned against what is left of the base and can land four hundred
      words further on without anything dragging it.

    The gap between where one piece ends and where the next starts IS the
    abbreviated span. It does not have to be searched for or tie-broken: it falls by itself.

    **Why it does not walk.** The walk's cursor integrates: each mismatch
    resolved by eye adds error that is not corrected, and in MN 75 that gives 9 → 17 → 89 →
    183 words of drift. Without a cursor of its own there is no drift. Measured over 25
    units, the over-reach goes from 63.6 % to 13.6 % with the median per
    span at ZERO, and MN 14 comes out 359-831 against the 359-828 read in the source.

    **What it costs, read in the source and accepted** (Jorge, 2026-08-17: "leave
    by pieces"). Where the marks go DENSE it fails: in MN 147 the walk
    closes the eight abbreviations of the anicca litany one by one —it silences
    21-22 of 22-23, the witness prints nothing inside—, and here the pieces between
    mark and mark have eight or sixteen words, get no run anchor,
    and everything fuses into one block (284-534) that loses two whole spans and puts in
    some hundred words Eᵉ does print. Those abbreviations reach the foot as
    omission. It is the mirror failure of the one it fixes: the walk loses where the
    rejoin is ambiguous at a distance (MN 75), this loses where the marks
    crowd (MN 147). It stays because the excess —which is what erases evidence—
    drops to a third, and the loss was measured and written instead of hidden.

    **And the law left by six architectures measured in one day** (walking
    63.6 %, by pieces 13.6 %, from zero 87.1 %, parked 90.8 %, gap
    per piece 94.5 %, checkpoint 96.2 %): in this corpus, EVERY mechanism that
    closes more gaps produces more garbage, because in formulaic text there is always
    a three-word anchor somewhere and the bad path also
    advances — the dead end is not detected. Before building the seventh
    retry, read `ARNES.md`.
    """
    from foureditions.alignment import collate as collate

    codes = encode(base, h) if CODES else None
    excluded, b0, previous_end = [], 0, None
    for start, end in _chunks(h):
        stop = start                    # the piece starts where it resumes
        chunk = h.words[start:end]
        if not chunk or b0 >= len(base):
            previous_end = None
            continue
        pair = collate.align(base[b0:], chunk)
        sites = sorted(b0 + b for b, t in enumerate(pair) if t is not None)
        arranca = _anchor(sites)
        ends = _anchor([-x for x in reversed(sites)])
        ends = -ends if ends is not None else None
        # **The start is THE NEARER of two witnesses** (Jorge, 2026-08-17:
        # "refine by pieces to solve the loss problem"). The runner's
        # anchor can fall on the wrong occurrence —the
        # farther one—: in MN 147 the piece «no hetaṃ bhante taṃ…» repeats six
        # times, its near occurrences give no unique n-gram and a far one does,
        # and that jump fused everything into one block. The second witness is the
        # analyst's rejoin FROM THE ANCHORED FLOOR —not from a drifted
        # cursor—, and the nearer of the two always wins: a directional
        # rule, by the principle of `_bound` — a gap inside which the piece's own
        # text matches is not declared abbreviated. When the
        # rejoin wins, the end of the piece is walked short.
        #
        # Measured (25 units): excess 20.6 % → 18.0 %, MN 14 goes from (359,831)
        # to **(359,828), exact against the source**, and MN 147 recovers
        # (495,517). Also hardening the anchors to a strict run was measured and
        # MAKES IT WORSE (41.2 %): more runner silence is more of the
        # rejoin route, the law in miniature. Do not repeat it.
        v = None
        if previous_end is not None:
            v = _rejoin(base, previous_end, h, start, None, codes)
            if v is not None and v <= previous_end:
                v = None
        if v is not None and (arranca is None or v < arranca):
            arranca = v
            ends = _end_in_short(base, h, arranca, start, end, codes)
        if arranca is None or ends is None:
            previous_end = None
            continue
        if previous_end is not None and arranca > previous_end + 1:
            excluded.append((stop, previous_end + 1, arranca - 1))
        previous_end, b0 = ends, ends + 1
    return excluded


def spans(base: list, ants: list) -> dict:
    """The spans each ant skips, in base words.

    The swarm makes them walk at the same time. While all read the same they advance
    together; when one reaches a stop it stays still, the others go on, and
    the span of base walked with it stopped is what that edition does not
    print. It is closed when the swarm finds where it rejoins.

    **The base also abbreviates, and yet here it acts as the floor.** Passing it
    its own stops was tried, so that what the witness carries extra where the
    base was silent would not count as a disagreement. It does not change one figure: of 8,405
    disagreements while walking, only 104 —1.2 %— fall right where the base
    abbreviated. The hypothesis that this explained the 28 % of failures with "the
    trigram is not in the base" was mine and is false: that text is missing through
    real divergence between the editions, not because the base abbreviated it.
    """
    output = {}
    for h in ants:
        h.memory.clear()
        h.unclosed.clear()
        if not h.stops or not h.words:
            output[h.edicion] = []
            continue
        marks = []
        codes = encode(base, h) if CODES else None
        b = 0                                   # cursor in the base
        floor = 0                               # how far back it can look
        cursor = enters(base, h, codes)            # each enters at its own site
        h.entry = cursor                      # and it is noted: it is auditable
        for stop in h.stops:
            if stop < cursor:
                # Two very different situations under the same "stays behind", and
                # joining them contaminated the figure. Before the ENTRY the mark
                # belongs to the neighbouring unit sharing the page —counting it made Eᵉ
                # declare a span of 427 words from word 0 of the
                # base, measuring its own surplus—. After the entry it is a
                # mark the walk left behind when jumping: ground already crossed,
                # which is our failure and not a feature of the edition.
                cause = ('marca de la unidad vecina' if stop < h.entry
                         else 'queda en terreno ya cruzado')
                h.unclosed.append(Stop(stop, cause, h.donde(stop), b))
                continue
            # it walks up to the stop, resynchronising SHORT
            if codes is not None and codes.fast is not None and hasattr(codes.fast, 'walk_to'):
                b, cursor = codes.fast.walk_to(b, cursor, stop)
            while cursor < stop and b < len(base):
                if (codes.base[b] == codes.ant[cursor] if codes is not None
                        else _same(base[b], h.words[cursor])):
                    b += 1
                    cursor += 1
                    continue
                db, dh = _short_step(base, b, h, cursor, stop, codes)
                b += db
                cursor += dh
            if cursor < stop:
                h.unclosed.append(
                    Stop(stop, 'se acaba la base', h.donde(stop), b))
                break                           # the base is over: nothing more is asserted
            vuelve = _rejoin(base, b, h, stop, floor, codes)
            if 0 <= vuelve < b:
                # It falls BEHIND the cursor: the walk had gone ahead, so it is
                # repositioned and **no span is asserted**. A drifting cursor cannot
                # act as a start —it would be declaring abbreviated what the
                # edition prints—, but leaving it where it was also condemns
                # the following stops: in MN 75 they come in triplets and a single
                # drift drags the two coming behind.
                h.unclosed.append(
                    Stop(stop, 'el reencuentro queda detrás: se recoloca',
                           h.donde(stop), b))
                b, cursor = vuelve, stop
                continue
            if vuelve < 0 or vuelve <= b:
                # Two very different situations under the same "not established", and they
                # have to be separated or the failure figure lies: that staying still
                # ALREADY is right —the base abbreviates that same frame and there
                # nothing is missing— or that where it comes back is really not known.
                still = (_code_agreement(base, codes.base, b, h, codes.ant, codes,
                                       stop) if codes is not None
                          else _agreement(base, b, h, stop))
                minimum = min(3, len(h.words) - stop)
                cause = ('la base abrevia lo mismo' if still >= minimum and still
                         else 'no se sabe dónde vuelve')
                # Where the BASE cursor stayed is kept, not only its own
                # word: a gap without a position in the base cannot be
                # crossed with anything —nor with the spans the other route did place—
                # and then it is not known whether the failure came to cost anything.
                h.unclosed.append(Stop(stop, cause, h.donde(stop), b))
                cursor = stop                 # the mark skips nothing visible
                continue
            marks.append((b, vuelve - 1))
            h.memory.append(Memory(stop, b, vuelve - 1,
                                      referencia=h.donde(stop),
                                      brought=stop, derive=b - stop))
            floor = b                           # here it is established they went together
            b, cursor = vuelve, stop
        output[h.edicion] = marks
    return output


def swarm(texts: dict, base: str = 'vri', sheets: dict = None,
             ants: list = None) -> dict:
    """From the four texts of a unit to each one's abbreviated spans.

    It is the only thing the colony delivers to the collation: where, in base words,
    each edition declines to repeat. What is done with that —printing `abbr.` instead
    of `om.`— is the apparatus's business.

    `hormigas`, if given a list, receives the ants of the walk. It is
    needed because **what could not be closed is also data**: each one comes back
    with its stops without a span and their cause, and by returning only the spans that was
    thrown away just before reaching whoever could declare it.
    """
    from foureditions.alignment import collate as collate
    if base not in texts:
        return {}
    base_word_list = collate._for_collation(texts[base]).split()
    hs = colony(texts, base, sheets)
    # **The ants no longer walk: they are placed by pieces** (Jorge, 2026-08-16).
    # `spans` is still called because its bookkeeping is what feeds
    # `gaia`, the headnote and the inspection of the label —which stops
    # there were, which did not close and why—, but the SPANS delivered are
    # those of `by_chunks`, and the memory is rebuilt with them so that what is
    # declared and what is asserted are the same.
    spans(base_word_list, hs)
    output = {}
    for h in hs:
        chunks = by_chunks(base_word_list, h)
        output[h.edicion] = [(a, b) for _p, a, b in chunks]
        h.memory.clear()
        for stop, desde, hasta in chunks:
            h.memory.append(Memory(stop, desde, hasta,
                                      referencia=h.donde(stop),
                                      brought=stop, derive=desde - stop))
    if ants is not None:
        ants.extend(hs)
    return output


def colony(texts: dict, base: str = 'vri', sheets: dict = None) -> list:
    """The ants of a unit, each with its leaves if there are any."""
    return [ant(t, e, sheets=(sheets or {}).get(e))
            for e, t in texts.items() if e != base]


def carry(units: list, i: int) -> list:
    """What the ants of a unit bring to the centre of the colony.

    The whole walk, in one go: each walks its edition, notes the peyyālas
    it passes with the reference of its own page, and on reaching the end
    of the unit deposits what it brings. It is the view that serves to declare in the
    apparatus where each edition abbreviates, and not only how many times.
    """
    from foureditions.alignment import collate as collate
    sheets = {}
    txt = collate.texts(units, i, sheets=sheets)
    hs = colony(txt, collate.BASE, sheets)
    spans(collate._for_collation(txt[collate.BASE]).split(), hs)
    return hs


def inside(spans_: list, desde: int, hasta: int) -> bool:
    """Do the base words `desde..hasta` fall in an abbreviated span?"""
    return any(a <= hasta and desde <= b for a, b in spans_ or ())


def _run_as_main():
    import sys

    from foureditions.alignment import collate as collate
    units = collate._units()
    which = sys.argv[1] if len(sys.argv) > 1 else 'MN 14'
    i = next(k for k, x in enumerate(units) if x['id'] == which)
    txt = collate.texts(units, i)
    words = collate._for_collation(txt['vri']).split()
    print(f'{which}: base de {len(words)} palabras\n')
    for e, t in txt.items():
        if e == 'vri':
            continue
        h = ant(t, e)
        print(f'  {h}')
    print()
    for e, ts in swarm(txt).items():
        print(f'  {e}: {len(ts)} tramos abreviados')
        for a, b in ts[:6]:
            print(f'      {a}-{b} ({b - a + 1} palabras): '
                  f'…{" ".join(words[a:a + 5])} … {" ".join(words[max(a, b - 4):b + 1])}…')


if __name__ == '__main__':
    _run_as_main()
