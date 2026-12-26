#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""peyyala — detector of the abbreviation mark, one edition at a time.

Foundation of the colony. Four ants each walk their own edition; when one
meets a peyyāla it announces it and skips the span, and the swarm uses that announcement to
coordinate the other three. If the announcement does not arrive —because the mark is not seen— the
ant walks past its own skip and the four fall out of step from
there on. That is why this goes first and why the vocabulary is CLOSED and MEASURED.

What the census of the corpus found, counting over the raw text of each
edition, before normalising anything:

    Bᵉ VRI        `…pe…` glued to the word (23,213) and loose (557); `…` alone
    Sᵉ Thai       `.pe.` (9,922) **and loose runs of dots (4,947)**
    Eᵉ PTS        runs of dots (18,923; 47 % without `pe` inside), `pe`/`la`
                  loose or between hyphens (`--pe--`, `-- la --`), `pe.`, `.pe.`
    Cᵉ BJT        `…pe…`, `…`, `-pe-`, loose `pe`

Two of those forms nobody here saw until 2026-08-11 —the runs of dots
of the PTS and those of the Thai—, and both had been taken as non-existent without
measuring them. Hence the rule: an edition's notation is counted in its corpus, not
assumed, and **it is not lent between editions** (`la` is a mark in the PTS and not in the
Thai; `…` is a mark in the VRI and noise in the PTS).

A false positive that does exist and must be kept out: the word *peyyāla*
written as running text —`nayā peyyālam eva ca`, `cakkapeyyālaṁ niṭṭhitaṁ`,
`Aṭṭhakaniggahapeyyālā`—, 59 cases in the corpus. No form here touches it,
because all of them require dots or ellipses around.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.peyyala')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import re
from dataclasses import dataclass

EDITIONS = ('vri', 'se', 'ke', 'pts', 'bjt', 'ms')

# The forms, by edition and IN ORDER OF PRIORITY: the first to match at a
# site keeps it. The order matters where one form lives inside another —
# the sentence's full stop glued to a `.pe.` («kālamakāsi. .pe. so bhikkhu») would be
# a run of dots if looked at first, and it is not a mark but its neighbour.
_FORMS = {
    # SuttaCentral's Mahāsaṅgīti (Jorge, 2026-10-15). It starts from the VRI and abbreviates
    # with the same forms, but they are ITS OWN and are declared here, not lent: measured
    # in the four nikāyas, `…pe…` 6,543, loose `…` 5,675, and one of its own, `(…)` in
    # parentheses, 43 (DN 16: `(…) `), which goes first so that the `…` inside does not split it.
    'ms': [
        ('(…)',  re.compile(r'\(\s*…\s*\)')),
        ('…pe…', re.compile(r'…\s*pe\s*…')),
        ('…',    re.compile(r'…')),
    ],
    'vri': [
        ('…pe…', re.compile(r'…\s*pe\s*…')),
        ('…',    re.compile(r'…')),
    ],
    'se': [
        # The Thai also abbreviates WITH WORDS: `(peyyālo)`, `(soyeva
        # peyyālo)`, `(yathā sāmaññaphale evaṁ vitthāretabbaṁ)`. It is a
        # declaration of repetition, not text: it says "here goes the formula I already
        # gave", and until today nobody saw it.
        #
        # Counted over the whole corpus, footers excluded: **62 cases in 10
        # files** (SN V 29, DN I 12, SN III 7, SN IV 4, Yamaka 3, AN IV 2,
        # AN V 2, DN III 1, Vv-Pv-Th-Thī 1, Paṭṭhāna 1), all with the same
        # form — a parenthesis with `peyyāl`, `vitthār` or `gaṇitabb` inside.
        # The only relative left out is `(evaṁ ubhatobaddhakaṁ
        # kātabbaṁ .)`, from the Vinaya, which declares not repetition but arrangement.
        #
        # **The parenthesis is what separates it from running text**, and that is why
        # this form does not reopen the false positive the module documents above:
        # `nayā peyyālam eva ca`, `cakkapeyyālaṁ niṭṭhitaṁ`,
        # `Aṭṭhakaniggahapeyyālā` — the word written as ordinary Pāli — are not
        # in parentheses and still do not match. Measured: none of the 120
        # `peyyāl*` of the corpus that are not a declaration enters here.
        #
        # It goes FIRST by priority: its span contains dots, note calls and
        # digits, and any form inside that claimed it first would split it
        # into two marks where there is one.
        #
        # Measured consequence (2026-10-06): the declaration becomes a mark and the
        # silence it covers is labelled `abbr.` instead of `om.`; its own
        # words stop reaching the collation as if they were a reading.
        ('declaración', re.compile(r'\([^()]{0,120}?(?:peyyāl|vitthār|gaṇitabb)[^()]{0,120}?\)')),
        ('.pe.', re.compile(r'(?<!\w)\.\s*pe\s*\.(?!\w)')),
        ('puntos', re.compile(r'\.\s*\.(?:\s*\.)*')),
        ('…pe…', re.compile(r'…\s*pe\s*…')),
    ],
    # On `pa`, which is NOT in this list but is in `_BOOK_FORMS`: Feer declares it beside `la`
    # as an abbreviation mark —SN V §III, "the burmese by la or pa"— and in the
    # text it is: 398 occurrences in the Saṃyutta (SN I 62, II 4, III 164,
    # IV 72, V 96), counted over the raw text discounting line-break splits.
    # Read one by one they are unmistakable marks, always between the PTS's `║`
    # and at a peyyāla's site: «dosa ║ pa ║ mohavinayapariyosānā»,
    # «Khīṇā jāti ║ pa ║ nāparam itthattāyāti».
    #
    # Measured consequence: since this module does not see it, `pali_norm` does not translate it
    # and the token `pa` reaches the collation LOOSE — some 420 phantom words in the
    # Saṃyutta that CollateX treats as text. It is the same damage the
    # PTS's initials did before `es_abreviatura`.
    #
    # That is why it goes BY VOLUME and not here: `pa` is exclusive to Feer's Saṃyutta
    # —zero in the eleven volumes of the Dīgha, Majjhima and Aṅguttara—, so
    # putting it in the list of "the PTS" would extend to fourteen volumes a form
    # that five use, which is the crossing of vocabularies this project forbids.
    'pts': [
        ('.pe.',   re.compile(r'(?<!\w)\.\s*(?:pe|la)\s*\.(?!\w)')),
        ('pe/la',  re.compile(r'(?<![\w])(?:pe|la)(?![\w])')),
        ('puntos', re.compile(r'\.\s*\.(?:\s*\.)*')),
    ],
    'bjt': [
        ('…pe…',  re.compile(r'…\s*pe\s*…')),
        ('pe/la', re.compile(r'(?<![\w])pe(?![\w])')),
        ('…',     re.compile(r'…')),
    ],
}

# The Cambodian edition uses the same conventions as the Thai corpus exported
# here: its Canonical files are derived from the same source format.
_FORMS['ke'] = _FORMS['se']

# ------------------------------------------- forms that belong to ONE volume
# The PTS does not have one notation, it has one per volume: nearly every book was edited by
# another person in another decade. `pts.APPARATUS` has it surveyed, and here
# is gathered the only consequence that bears today on detecting marks.
#
# `pa` is declared by Feer for his Saṃyutta —"the burmese by la or pa", SN V §III—
# and only there does it appear: measured over the text, discounting line-break splits,
# it comes out 62/4/164/72/96 in its five volumes and ZERO in the eleven of the Dīgha, the
# Majjhima and the Aṅguttara. Declaration and measurement agree, so it applies to
# SN I-V and to nothing else. The formal declaration is volume V's; the measurement says
# he uses it in all five, and that is the reason for giving it the five and not only V.
#
# The books are `pts`'s `book_no`: 12-16 = SN I…V.
_BOOK_FORMS = {
    'pts': {
        n: [('pa', re.compile(r'(?<![\w])pa(?![\w-])'))] for n in range(12, 17)
    },
}
# **The compound mark, only in SN V** (2026-10-11; `informe.md`, §32). That
# volume also prints `║ la-pe ║`, two marks joined by a hyphen: measured
# over the raw text of the 16 volumes of the four nikāyas, `la-pe` 251 times,
# `pa-pe` 18, `pe-la` 5 and `la-pa` 1, all in SN V and none in another. Without this
# form the hyphen was removed as if it split a word and the mark reached the
# collation as the word `lape`: 104 notes «Eᵉ in full» where the PTS abbreviates and
# 46 readings with `lape` inside. It goes before `pa`, which is shorter.
#
# `pali_norm` needs it BEFORE rejoining the PTS's hyphens (which is where
# it was lost), and that is why it is apart and named: `COMPOUND`.
COMPOUND = {
    'pts': {16: re.compile(r'(?<![\w-])(?:la|pa|pe)\s*-\s*(?:pe|la|pa)(?![\w-])')},
}
_BOOK_FORMS['pts'][16] = [('la-pe', COMPOUND['pts'][16])] \
    + _BOOK_FORMS['pts'][16]
# **Fausbøll's "etc.", in the six volumes of the Jātaka** (Jorge, 2026-10-29). His edition does not
# repeat a verse already printed: it writes its beginning and `etc.` («Koñcā mayūrā diviyā ca haṃsā vaggussarā
# kokilā sampatanti, etc.»), 161 verses in 15 jātakas. It is that editor's abbreviation mark; without
# declaring it, the collation read «Eᵉ omits» where he abbreviates, and `etc` arrived as a word. The books of
# `pts` 30-35 are Ja I…VI. Inside an editor's parenthesis («(p. 10,4 etc.)») it does not arrive: the Jātaka
# reader (`emparejar_ja.piezas_pts`) removes those notes before. **It also goes among the compound ones**:
# Fausbøll sometimes writes the beginning of the word, a hyphen and the mark («vessantaraṃ vinā,
# ve- etc.», «sassū- etc.»), and without translating it before rejoining hyphens the word `veetc` arrived
# (17 verses of Ja 547). The beginning of the word goes with the mark: it is the start of what is abbreviated.
for _n in range(30, 36):
    COMPOUND['pts'][_n] = re.compile(r'(?<![\w-])(?:\w+-\s*)?etc\b\.?')
    _BOOK_FORMS['pts'][_n] = [('etc', COMPOUND['pts'][_n])]
# **Oldenberg's `--pa--` and `--gha--`, and the `--pa--` of the Th & Th** (Jorge, 2026-11-22:
# «para la marca --pa-- sugiero considerarla como peyyala desde un comienzo»; «sí, con --gha--
# también»). GRETIL's Vinaya writes the abbreviation between two hyphens on each side: `--la--` and
# `--pe--` were already marks (`pe/la`), `--pa--` was not, and the collation read it as the word
# `pa` (Vin IV 187: `(nisīdanti) --pa--. na` gave «Eᵉ nisīdanti pana»;
# docs/planes/PLAN-auditoria-tipitaka-app.md). Measured over all the PTS volumes: `--pa--` in
# Vin I 8, Vin III 718, Vin IV 427, Vin V 25 and the Th & Th 31, always in the place of a repeated
# formula; `--gha--` in Vin I 17, Vin III 1, Vin IV 5, Vin V 1. Elsewhere `pa` between hyphens is a line-break split
# (`brāhmaṇa-pa-↵risā`), so the form asks for TWO hyphens on each side on the same line. It goes
# among the compound ones, translated before the hyphens are rejoined. `pts` books: 1, 3, 4, 5
# = Vin I, III, IV, V; 29 = Th & Th.
for _n, _marks in ((1, 'pa|gha'), (3, 'pa|gha'), (4, 'pa|gha'), (5, 'pa|gha'), (29, 'pa')):
    COMPOUND['pts'][_n] = re.compile(r'(?<!-)--[ \t]*(?:%s)[ \t]*--(?!-)' % _marks)
    _BOOK_FORMS['pts'][_n] = [('--pa--', COMPOUND['pts'][_n])]
# **The Sinhala Paṭṭhāna cuts a phrase or a word with a hyphen and a point**
# (2026-11-13, docs/planes/PLAN-defectos-fase4.md phase 3b): `…apariyāpanno dhammo-.
# Dve`, `…dhammassa kammapacca-. Bhāvanāya…`. Measured over the whole BJT: 15,869
# times in the `ap-pat` books and once elsewhere (`kn-nc-5`, a verse end); 30 read at
# random, 30 abbreviations. Undeclared, the silence after it printed «Cᵉ omits»
# (Paṭṭh VI.18). Only the hyphen is the mark, only before a point, only in those books.
_BOOK_FORMS['bjt'] = {'ap-pat': [('-.', re.compile(r'(?<=[^\W\d_])-(?=\.)'))]}


class _CountForm:
    """**The Paṭṭhāna abbreviates with a count** (Jorge, 2026-11-22, «sí»: `tīṇi` counts as the
    witness's abbreviation; docs/planes/PLAN-consulta-informe.md, phase 5). After a question
    closed by its condition (`… uppajjati hetupaccayā`) an edition writes how many answers it
    does not repeat: `hetupaccayā: tīṇi.`, `hetupaccayā tīṇi paṭiccasadiso`, `hetupaccayā nava
    pañhā`. Measured over the five editions with `uppajj… …paccayā` + a count: Thai 1,138,
    BJT 825, PTS 386, Cambodian 11, VRI 24 (the VRI also abbreviates so: `hetupaccayā ekaṃ.
    (Saṃkhittaṃ.)`). Not when a noun of the answer follows (`hetupaccayā – ekaṃ mahābhūtaṃ
    paṭicca tayo mahābhūtā`): that count is text. Only the count is the mark; the condition
    stays. The numerical section (`Napacchājātapaccayā nava`) has no `uppajjati` and is not
    reached. Behaves as a compiled form for `marks` (`finditer`, `fullmatch`)."""
    _NUM = (r'(?:eka[ṃṁ]|dve|tīṇi|cattāri|pañca|cha|satta|aṭṭha|nava|dasa|ekādasa|dvādasa'
            r'|terasa|cuddasa|pannarasa|soḷasa)')
    # the count may open a sentence: after a full stop the editions write it with a capital
    # (`hetupaccayā. Tīṇi.`, `hetupaccayā. Ekaṃ, …`; 2026-11-22, measured in the Paṭṭhāna:
    # VRI +250, Cᵉ +503, Eᵉ +102, Sᵉ and Kᵉ +0, every one read at random the same phenomenon)
    _RX = re.compile(r'uppajj\w*[ \t]+\w*paccayā[ \t]*[:.,;–-]?[ \t]*(?P<n>(?i:' + _NUM
                     + r'))(?![^\W\d_])(?![ \t]+(?i:mahābhū|khandh))')
    _ONE = re.compile('(?i:' + _NUM + ')')

    class _M:
        def __init__(self, span):
            self._span = span

        def span(self):
            return self._span

    def finditer(self, text):
        for m in self._RX.finditer(text):
            yield self._M(m.span('n'))

    def fullmatch(self, s):
        return self._ONE.fullmatch(s)


COUNT_FORM = _CountForm()
for _ed in _FORMS:
    _FORMS[_ed] = [('cuenta', COUNT_FORM)] + _FORMS[_ed]


#: **Each form as an automaton** (`PLAN-cython-colacion.md`, phase 3): the spec that
#: `accelerators.forms_fast` matches, keyed by the pattern's exact text. A form whose pattern is
#: not here is run by `re` (none today; `test_cython_infra` checks every form has one).
_SPEC = {
    r'\(\s*…\s*\)': ('paren_ellipsis',),
    r'…\s*pe\s*…': ('ellipsis_pe',),
    r'…': ('ellipsis',),
    r'\([^()]{0,120}?(?:peyyāl|vitthār|gaṇitabb)[^()]{0,120}?\)': ('decl',),
    r'(?<!\w)\.\s*pe\s*\.(?!\w)': ('dotpe', ('pe',)),
    r'(?<!\w)\.\s*(?:pe|la)\s*\.(?!\w)': ('dotpe', ('pe', 'la')),
    r'\.\s*\.(?:\s*\.)*': ('dots',),
    r'(?<![\w])(?:pe|la)(?![\w])': ('word', ('pe', 'la'), False),
    r'(?<![\w])pe(?![\w])': ('word', ('pe',), False),
    r'(?<![\w])pa(?![\w-])': ('word', ('pa',), True),
    r'(?<![\w-])(?:la|pa|pe)\s*-\s*(?:pe|la|pa)(?![\w-])': ('compound',),
    r'(?<![\w-])(?:\w+-\s*)?etc\b\.?': ('etc',),
    r'(?<!-)--[ \t]*(?:pa|gha)[ \t]*--(?!-)': ('dashdash', ('pa', 'gha')),
    r'(?<!-)--[ \t]*(?:pa)[ \t]*--(?!-)': ('dashdash', ('pa',)),
    r'(?<=[^\W\d_])-(?=\.)': ('bjt_hyphen',),
}


def spec_of(rx):
    """The automaton spec of a form, or None (then `re` runs it)."""
    if rx is COUNT_FORM:
        return ('count',)
    return _SPEC.get(getattr(rx, 'pattern', None))


def bjt_book(name):
    """The key of `_BOOK_FORMS['bjt']` for a BJT file name (`ap-pat-2-47` → `ap-pat`)."""
    return 'ap-pat' if (name or '').startswith('ap-pat') else None


# The final `(?!-)` is not a detail: the PTS splits words with a hyphen at the
# end of a line, and without it `pa- hoti`, `pa- jāneyyaṃ` and `pa- rimuccanti`
# enter as a mark. With the hyphen inside there were 171 false marks in SN V and 73
# in a volume of the Aṅguttara that has none.

# The shortest Pāli word has two letters (`ca`, `ti`, `pi`), so a loose `pe`
# cannot be anything but the mark — the same argument that licenses
# `collate.es_abreviatura`. But `pe` INSIDE a word is Pāli, and that is why
# all the forms above require a boundary.


@dataclass(frozen=True)
class Mark:
    """An abbreviation mark placed in the text."""
    start: int
    fin: int
    form: str
    before: str = ''             # the word preceding it
    after: str = ''           # the word following it

    def __str__(self) -> str:
        return f'{self.before} ⟨{self.form}⟩ {self.after}'.strip()


# The neighbouring word is searched by LETTERS, not by "whatever is not a space": the PTS
# wraps its mark in hyphens (`Āpaṃ --pe-- tejaṃ`) and the Thai glues it to the
# sentence's full stop, so the immediate neighbour is usually punctuation. Returning
# `--` as an anchor is not a cosmetic detail: they are exactly the two words with which
# the swarm has to find again the ant that skipped.
_WORD_BEFORE = re.compile(r'([^\W\d_][\w’\']*)[^\w]*$')
_WORD_AFTER = re.compile(r'^[^\w]*([^\W\d_][\w’\']*)')


#: How many characters are looked at on each side of a mark to find the neighbouring
#: word. **Bounding it is not cosmetic**: on 2026-10-06 the whole suite hung
#: more than eight hours in `test_los_localizadores_del_proyecto_devuelven_texto`
#: because `_words` searched over the **whole** `texto[:ini]` for each mark, and the
#: pattern ends in `$`: the engine walked the file backwards for each one, and
#: with thousands of marks per file that is quadratic. A Pāli word does not reach
#: 40 characters; 64 leave room to spare, and the result is the same.
_WINDOW = 64


def _words(text: str, ini: int, end: int) -> tuple:
    """The word before the mark and the one after, looking only at the neighbourhood.

    `_WINDOW` characters are looked at on each side instead of the whole text: it costs O(1)
    per mark instead of O(text), and the word it returns is the same —`_PALABRA_
    ANTES` requires that after it there be only non-letters up to the cut, so a cut
    mid-word does not confuse it with the neighbour—.
    """
    a = _WORD_BEFORE.search(text[max(0, ini - _WINDOW):ini])
    d = _WORD_AFTER.search(text[end:end + _WINDOW])
    return (a.group(1) if a else '', d.group(1) if d else '')


def marks(text: str, edicion: str, libro=None) -> tuple:
    """The abbreviation marks of a text, in the order they appear.

    Two passes, and both are needed:

    1. **The forms compete for the site.** They are tried by priority and the one that
       wins occupies its span; a later form overlapping what is already occupied
       is discarded. So the sentence's full stop glued to a `.pe.` is not counted as
       a separate run.

    2. **What only a space separates is ONE mark.** The PTS writes
       `. . . pe . . .`: three matches —run, `pe`, run— and a single
       abbreviation. Without joining them, the per-edition count the
       front page declares would triple the Dīgha's, and the colony would see three skips where
       there is one.
    """
    if edicion not in _FORMS:
        raise ValueError(f'edición desconocida: {edicion!r}')
    # The volume's own forms go FIRST: they are more specific, and the
    # forms compete for their site in order of priority.
    forms = _BOOK_FORMS.get(edicion, {}).get(libro, []) + _FORMS[edicion]
    if MARKS_IN_C and _marks_fast is not None:
        return _marks_fast.marks(text, forms, [spec_of(rx) for _, rx in forms])
    return _marks_py(text, forms)


#: **`marks` in C** (`PLAN-cython-colacion.md`, phase 3): the bookkeeping of `marks` goes
#: through `accelerators.marks_fast` when compiled; same patterns, same result. `False`, or
#: without the `.so`, `_marks_py`.
MARKS_IN_C = True
try:
    from foureditions.accelerators import marks_fast as _marks_fast
    Mark = _marks_fast.Mark             # the same record, with its fields in C
except ImportError:
    _marks_fast = None


def _marks_py(text: str, forms: list) -> tuple:
    busy = [False] * len(text)
    crudas = []
    for name, rx in forms:
        for m in rx.finditer(text):
            a, b = m.span()
            if any(busy[a:b]):
                # It overlaps a form already claimed. **It is not thrown away whole: it is
                # trimmed to its free part**, and only accepted if what is left
                # is still that same form from top to bottom.
                #
                # The PTS writes `. . . pe . . .`, and there the dots pattern
                # matches `. . .` overlapping by ONE dot the `. pe .` the
                # previous form already took. Discarding it whole, the two outer
                # dots on each side were left outside the mark: one was
                # counted —which is right— but its SPAN covered only
                # `. pe .`, so on translating four loose dots
                # survived. `…pe…` came out as `. . …pe… . .`, and in a second
                # pass those leftovers were read as new marks: three where
                # there is one. It did not jar because `_para_cotejar` eats them
                # afterwards as punctuation — and for that very reason it had to be
                # looked for, not waited for.
                while a < b and (busy[a] or text[a].isspace()):
                    a += 1
                while b > a and (busy[b - 1] or text[b - 1].isspace()):
                    b -= 1
                if a >= b or not rx.fullmatch(text[a:b]):
                    continue
            crudas.append((a, b, name))
            for k in range(a, b):
                busy[k] = True
    crudas.sort()

    merged = []
    for a, b, name in crudas:
        if merged and not text[merged[-1][1]:a].strip():
            pa, _, pn = merged[-1]
            merged[-1] = (pa, b, pn if pn != 'puntos' else name)
        else:
            merged.append((a, b, name))

    return tuple(Mark(a, b, name, *_words(text, a, b))
                 for a, b, name in merged)


def how_many(text: str, edicion: str) -> int:
    """How many times this edition abbreviates in this text."""
    return len(marks(text, edicion))


def part(text: str, edicion: str) -> list:
    """The text split by its marks: the pieces the edition DOES print.

    It is what an ant needs to walk: it reads a piece, announces the
    mark, skips, goes on with the next.
    """
    ms = marks(text, edicion)
    chunks, desde = [], 0
    for m in ms:
        chunks.append(text[desde:m.start])
        desde = m.fin
    chunks.append(text[desde:])
    return chunks
