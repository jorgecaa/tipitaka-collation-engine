#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""pali_norm — brings the Pāli of the four editions to a common notation.

The principal edition is the **VRI**: its notation is the one taken as the target,
and the other three are translated into it. That it is the VRI is a decision, not a
property of the text — `TARGET` changes it the day another is wanted.

    >>> import pali_norm
    >>> pali_norm.normalize('athakho 1- dve brāhmaṇā [492] jiṇṇā', 'se')
    'athakho dve brāhmaṇā jiṇṇā'

It serves to compare: each edition marks the footnote, the passage number, the
quotation mark and the elision its own way, and those marks are not text. Once removed, what
is left different between two editions is real difference.

**The NOTATION is normalised, never the reading.** Not a single letter of the
Pāli is touched: neither `paṭhavī`/`pathavī` are unified, nor is a spelling that looks
old fixed, nor are sandhis undone. Those differences are the object of study; if
the normaliser erased them, the comparison would say two editions agree
just where they disagree. The exceptions are the niggahīta's —the Thai
writes it `ṁ` and the other three `ṃ`, and before `k`/`g` inside the word the PTS
writes `ṃ` where the VRI puts `ṅ`—: it is the same letter in another typographic
convention, not a different reading.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.pali_norm')

import cython                     # its records are C types when compiled (`cython.cclass`)
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
from foureditions.alignment import elementary
import functools
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass

from foureditions.alignment import peyyala as peyyala

EDITIONS = ('vri', 'se', 'ke', 'pts', 'bjt', 'ms')
TARGET = 'vri'

NAMES = {'vri': 'VRI (CST birmana)', 'se': 'Syāmaraṭṭha (tailandesa)',
           'ke': 'Kambūja (camboyana)',
           'pts': 'PTS (Ee romana)', 'bjt': 'Buddha Jayanti (cingalesa)',
           'ms': 'Mahāsaṅgīti (SuttaCentral)'}

# ---------------------------------------------------------------- pieces
# The niggahīta: same letter, two conventions. It is the only letter touched.
_NIGGAHITA = str.maketrans({'ṁ': 'ṃ', 'Ṁ': 'Ṃ'})

# The nasal before a velar inside the word: the PTS —and sometimes the BJT— writes
# niggahīta (`upasaṃkamitvā`, `kabaḷiṃkāro`, `kiṃkiṇiyo`) where the VRI writes the
# nasal of its class (`upasaṅkamitvā`). It is the same letter in another notation (Jorge,
# 2026-10-15: "it is a purely notational matter"): without this the same reading came out
# split into two groups of one note (24 in the XML). Only before glued `k`/`g`: between
# words (`evaṃ kho`) the niggahīta is the word's and is not touched.
_NASAL_VELAR = re.compile(r'ṃ(?=[kg])')

# Quotation marks: the four editions mark them differently —the VRI doubles the single
# (‘‘…’’), the PTS uses “ ”, the BJT “ ” ’ and the Thai hardly puts them—, so
# to compare they are removed in all.
#
# The straight apostrophe ' is NOT touched. In the PTS it marks elision and is text —`n'
# upalabbhati`, `dukkhass antaṃ`, `tath eva`—, it goes glued to the end of the word
# and removing it would mutilate it. That a loose quotation mark survives does not matter: on
# splitting into words the apostrophe never joins two tokens.
_QUOTATION_MARKS = re.compile(r'[‘’“”]')

#: **Apostrophes and hyphens, by their site** (Jorge, 2026-10-28: "several similar
#: characters are used for the apostrophe… normalise them"; "normalise the ' to the one
#: the VRI uses"; "respect where it is"; the quotation marks "are removed, because they make no
#: sense if only one part comes out"; "preserve the hyphens in the words, as
#: nāma-rūpa"). With `SIGNS`:
#:
#:   · each apostrophe or single quotation mark (`' ’ ‘ ʼ` and the grave accent) is classed
#:     by its site (`_is_elision`): the quotation mark is removed; the elision stays
#:     EXACTLY where the edition put it —`tath’ eva`, `pi ’ssa`,
#:     `labhanto’va`—, written with the VRI's `’`, and its two halves are no longer
#:     joined (`ten’ upasaṅkami` = `tenupasaṅkami` is sandhi analysis, not
#:     notation: whoever compares does it, `for_comparison`);
#:   · the hyphen between letters inside the line belongs to the word and stays in the
#:     PTS (`suci-bhūtena`); the line-end one is joined if the PTS writes that
#:     word joined elsewhere, and stays if it writes it more with a hyphen
#:     (`_line_break_hyphen`).
#:
#: Off, everything stays as before. Switching it on requires whoever compares to use
#: `for_comparison` (step 4 of the plan): the hyphen and apostrophe that stay
#: would split words in `collate._para_cotejar`.
SIGNS = True
_APOSTROPHES = "'’‘ʼʻ`´′"
_APOSTROPHE = re.compile('[' + _APOSTROPHES + ']+')
_INITIAL_VOWELS = set('aāiīuūeoAĀIĪUŪEO')
#: what can stand between the sign and the next letter without changing what it is:
#: blanks, a call's number (`appakasiren'7 eva`), a brace, the `║`
#: and, since the audit of 2026-10-31, the punctuation the PTS puts between the elided word
#: and the next: `pan', Udāyi` (MN II–III, 250), `c'-eva`, `kayirath' -enaṃ`,
#: `*pupphapūjāy'* idaṃ` (Ap), `Ath’ "assa`, `[pan’ ] etaṃ`. Without it the apostrophe was taken
#: for a quotation mark and erased: for comparing it did not matter, for printing the reading it did.
_SKIP = re.compile(r'[\s\d{}║,.;:!?*()\[\]"“”\-]*')
#: the word closing a quotation: `gotamo’ti`, `kusala’nti`, `loko’ ti`, `’itipi`
_FOLLOWED_BY_ITI_S = re.compile(r'iti(?![^\W\d_])', re.I)
_AFTER_QUOTE = re.compile(r'\s*(?:n?ti|iti[^\W\d_]*)(?![^\W\d_])', re.I)


def _is_elision(sign: str, before: str, rest: str) -> bool:
    """Does this sign mark an elided vowel (and not a quotation mark)?

    Measured in the four nikāyas (2026-10-28): after a consonant and before a vowel it is the
    elision of the final vowel (PTS `tath' eva`, `diṭṭh'eva`, ~12,600); glued to the
    start of a word, that of the initial (PTS `pi 'ssa`, ~2,250 with the
    straight apostrophe; BJT `labhanto’va`, `ayaṃ’pi`; VRI `yaṃ’sa`). Everything else is a
    quotation mark: before `ti`/`nti`/`iti`, double (`‘‘`, `’’`), or opening a quotation (`‘`).
    """
    if len(sign) > 1:
        return False                    # `‘‘…’’`: the VRI's double quotation mark
    glued = bool(rest) and not rest[0].isspace() and rest[0].isalpha()
    m = _SKIP.match(rest)
    sig = rest[m.end():m.end() + 1]
    letter = before.isalpha()
    if letter and before not in _INITIAL_VOWELS and before not in 'ṃṁ':
        if before in 'mnñṅ' and _FOLLOWED_BY_ITI_S.match(rest[m.end():]):
            return False                # `rajassâyatanam' iti` (Sn): quotation mark
        return sig in _INITIAL_VOWELS      # `tath' eva`; `jhānan’ti` not
    if _AFTER_QUOTE.match(rest):
        return False
    if sign == '‘':                    # opens a quotation, unless glued after a letter
        return letter and glued         # (BJT `so‘Dha`)
    if letter and glued:
        return True                     # `labhanto’va`, `sotāpannā'mha`
    return glued and sign == "'"      # PTS `pi 'ssa`; the VRI and the BJT do not use it


def _apostrophes(t: str) -> str:
    """Each apostrophe or single quotation mark: out if a quotation mark, `’` if elision."""
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.apostrophes(t)
    return _apostrophes_py(t)


def _apostrophes_py(t: str) -> str:
    chunks, desde = [], 0
    for m in _APOSTROPHE.finditer(t):
        chunks.append(t[desde:m.start()])
        before = t[m.start() - 1] if m.start() else ' '
        if _is_elision(m.group(), before, t[m.end():]):
            chunks.append('’')
        desde = m.end()
    chunks.append(t[desde:])
    return ''.join(chunks)

#: apostrophe, note number and the next word (`appakasiren'7 eva7`). The elision
#: rule (`_ELISION`) reads the number as the next letter, removes the apostrophe
#: against the `7` and never reaches the vowel: the PTS came out with `appakasiren eva` where
#: the other editions carry `appakasireneva` (Jorge, 2026-10-15; 223 cases on 178
#: pages). Here it is joined as if the number were not there. Only if a LETTER
#: comes after: before a brace or the end of the text the usual rule still does its job.
#: Only the straight apostrophe, like `_ELISION`: the typographic `’` is a closing
#: quotation mark and is not joined (`ājānissāmī’5 ti` is still `ājānissāmī ti`).
_NOTE_AFTER_APOSTROPHE = re.compile(r"(\w)'\d{1,3}\s*([^\W\d_])")
_ELISION_PTS = re.compile(r'║')                  # the PTS's sentence separator
# The PTS's hyphen, which is ONE single thing although written three ways.
#
# The edition uses the hyphen for two things the VRI does not tell apart: it splits
# the word when jumping a line (`paṭi-\npanno`) and prints compounds
# separated (`bhikkhu-saṃghena`, `addhāna-magga-paṭipanno`), where the VRI
# writes `bhikkhusaṅghena` and `addhānamaggappaṭipanno` together. Both ask
# the same when comparing: join. Before only the first was joined —the pattern required a
# line break— and the 27,856 of the second kind became word separation
# when collating, so a PTS compound appeared split into two or three
# words against a single one of the base.
#
# And it has to admit ANY blank, not only the break: the hand
# transcription loses the break now and then and leaves `sakkhi- diṭṭho`, `abhiṇhaṃ-
# sannipātā` (12 cases in the sixteen volumes). Without that, that word stays
# split and its second half —`diṭṭho`, `hoti`— is a real word, so
# the error does not show: it enters as one more reading.
#
# MEASURED, and the measure could come out against. Over 2,428 hyphenated chains of
# 60 catastro units, asking whether the JOINED form is attested in the
# VRI of that same unit and whether its parts are separately:
#
#     1,888 (77 %)  only the joined     joining is right
#        68 ( 2 %)  only the separate   joining would spoil
#        46 ( 1 %)  both                indifferent
#       426 (17 %)  neither             the hyphen does not decide there
#
# Twenty-eight to one. The 68 against are PROPER NAMES the VRI writes in
# two words —`Makkhali Gosālo`, `Pasenadi Kosala`—; for those, the collation's `_join_divisions`
# brings the witness to the base's division, which is its job and goes in
# both directions. The remaining 17 % is not a vote against but the limit of the
# check: `addhāna-magga-paṭipanno` joined gives `addhānamaggapaṭipanno` and the
# base writes `addhānamaggappaṭipanno`, with the stop doubled by the juncture,
# which `canonica_sandhi` does not unify.
#
# What is NOT joined, and that is why the pattern asks for a letter glued to the hyphen: the double
# hyphen (`--pe--`, and the separating rules `------`) and the loose hyphen between
# spaces (`Evaṃ - paṭipanno`), which splits nothing.
# The `║` counts as a blank HERE, and only here: the edition puts it as a sentence
# separator and it can fall right between the splitting hyphen and the word that
# completes it —`ativela-║\ncārī`—. Without admitting it, the hyphen is not rejoined in this
# pass; the `║` goes afterwards, and the join does not come until the next one. It came out
# `ativela- cārī`, two words where there is one (2026-08-14).
_PTS_HYPHEN = re.compile(r'([^\W\d_])-[\s║]*(?=[^\W\d_])')
_SE_CALL = re.compile(r'(?:(?<=\s)|^)(\d+(?:-\d+)*)-(?!\d)')
_BRACES = re.compile(r'\{[^}]*\}')               # calls of the BJT's apparatus
# The BJT's emphasis is removed WITHOUT leaving anything in its place, not with a space: the
# edition sometimes puts it INSIDE a word —`ajapāla**nigrodhamūle**`— and
# replacing it with a space splits it in two. `bjt.clean` always removed it right
# (`sub('')`), and this discrepancy between the two stayed hidden while the
# consumers cleaned before normalising; it came to light on 2026-08-14, on
# making the module deliver its text already normalised. It cost two phantom
# words in SN 6.1 and as many in DN 1 and SN 52.6.
#
# The forced break `↴` is a separator and goes apart: just removing it would glue
# the end of one line to the start of the next.
_BJT_MARKS = re.compile(r'\*\*|##|__|~~')
_BJT_JUMP = re.compile('↴')
# The call glued to the word — and **also the one glued to its closing
# quotation mark**, `ājānissāmī’5 ti`, which is the same with a sign in between. The quotation mark
# is kept in the substitution because `_common` takes care of it, which goes
# AFTER; without this the call was not seen in this pass and only fell in the
# next, which was one of the things preventing the fixed point (2026-08-14).
_PTS_NOTE = re.compile(r'(?<=[^\W\d_])([’\'‘"”“]?)\d+')
# And the call glued IN FRONT (2026-10-11; `informe.md`, §33). When the footnote
# covers several words the PTS puts its number twice: before the
# first and after the last —`2socayato kilamayato2`, `2So takka-…`—. The one
# behind is removed by the pattern above; the one in front stayed glued to the
# word and reached the collation as `2so`: 145 words in the 16 volumes of
# the four nikāyas, 68 notes in the XML (49 of them «Eᵉ 2so» where the witness
# reads `so`, like the base). It does not touch the paragraph number (`10. Evaṃ`: it carries
# a full stop and a space) nor the strophe's (`[330]`): it asks that there be no letter
# or digit before and a glued letter after. It does hold after a sign without
# space (`Ānanda.1So`, `22.5Tatra`, `desitā,2te`), which is another third
# of the cases. **It goes BEFORE rejoining hyphens**: in `eka-2navuto` the digit
# is between the hyphen and the word, and with it in between the hyphen is not rejoined.
_PTS_NOTE_AHEAD = re.compile(r'(?<![\w\d\[(])\d{1,2}(?=[^\W\d_])')
_REF_SE = re.compile(r'\(pts\.\s*[a-z]+(?:\s*\([a-z]+\))?(?:\s+[ivxl]+)?,\s*\d+\)')
# The abbreviation mark is recognised by `peyyala`, which is where the
# closed and measured vocabulary of each edition lives: the PTS marks four ways
# —runs of dots, with `pe` inside or without, and `pe`/`la` between hyphens—, the
# Thai two, and neither lends its notation to the other. Here it is only
# translated to the target's.
#
# Translating it here and not in `collate` is not a preference of place: there the
# punctuation is erased BEFORE looking for the mark, so when the searcher looks
# there are no dots left to see. And the mark is not ornament — it is the only testimony
# that a silence is abbreviation and not omission, which is what separates `abbr.` from
# an `om.` that asserts what is not established.
_SPACES = re.compile(r'\s+')
_DASHES = re.compile(r'[–—]')

#: An abbreviation mark ALREADY in the target notation. It is captured
#: so that `re.split` keeps it: `_mark` leaves it intact instead of searching
#: inside it again (see there why, and why it does not live in `peyyala`).
_ALREADY_MARKED = re.compile(r'(…\s*pe\s*…)')


#: **The square brackets.** To collate, the four editions go in the same
#: format, and that excludes what each editor ADDS in square brackets (Jorge,
#: 2026-10-10): it reached the collation as a loose word, because there the
#: punctuation is erased and what is inside stays — 136 notes «Cᵉ inserts bhagavā» from a
#: label `[bhagavā:]` that only says who speaks.
#:
#: **But the bracket is removed with its content only when that does not take
#: real text** (Jorge, same day). The Sinhalese puts whole
#: passages of the sutta in brackets, and the PTS letters the editor restores inside
#: a word (`sa[bba]ṃ`): that is text, and from there only the signs go —
#: without leaving a gap, or the word splits—. The whole list was read classified
#: (`informes/corchetes-clasificados.tsv`) and Jorge decided the doubtful cases:
#:
#:   removed with what it carries  the Sinhalese's speaker label
#:                                 (`[bhagavā:]`, 343), the instruction
#:                                 (`[evaṃ kātabbaṃ]`, `[Uddānaṃ]`), the
#:                                 PTS editor's reference and note
#:                                 (`[II. XVI. §1-5.]`, `[Text as in …]`, the
#:                                 running heads), and the numbered subheading of the
#:                                 Sinhalese (`[1. Aññanimittapabbaṃ.]`)
#:   stays, without the signs      everything else: `[sāvatthinidānaṃ]` (597),
#:                                 the passages, and the Thai's
#:                                 attributions (`[kāmadāti bhagavā]`), which the
#:                                 VRI prints in its text
#:
#: **The abbreviation mark is always kept**, also inside what is
#: removed (`[pe § 16]` leaves its `…pe…`): it is the only testimony that a
#: silence is abbreviation and not omission. That is why this goes AFTER `_mark`.
#:
#: Each rule holds only for the edition where it was read: the final `:` is a label
#: in the Sinhalese and in the PTS it closes a question of the text. Without nested
#: brackets and with a length cap, so that an unclosed `[` does not take half a
#: page; what goes past the cap stays as it was.
_BRACKET = re.compile(r'\[([^\[\]]{0,1200})\]')
_INSTRUCTION = re.compile(
    r'kātabb|vitthāret|vitthārit|peyyāl|niṭṭhit|uddān|daṭṭhabb', re.I)
_BJT_SUBTITLE = re.compile(r'\s*\d+\.\s*\S+\s*')
_PTS_REFERENCE = re.compile(
    r'§'
    r'|\b[ivxl]{1,7}\.'                           # ii. · xxxiii. · II. XVI.
    r'|\b(?:text|as|in|the|see|same|similar|suttas?|of|repeated|preceding'
    r'|ante|follow|exac\w*|nikāya)\b',
    re.I)
_UPPERCASE_RUN = re.compile(r'[A-ZĀĪŪṂṆÑṬḌḶṄ]{4,}')    # VAGGO DUTIYO


def _is_added_py(c: str, edicion: str) -> bool:
    if _INSTRUCTION.search(c):
        return True
    if edicion == 'bjt':
        return ((c.rstrip().endswith(':') and len(c.split()) <= 2)
                or bool(_BJT_SUBTITLE.fullmatch(c)))
    if edicion == 'pts':
        return bool(_PTS_REFERENCE.search(c) or _UPPERCASE_RUN.search(c))
    return False


def _without_brackets(t: str, edicion: str) -> str:
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.without_brackets(t, edicion)
    return _without_brackets_py(t, edicion)


def _is_added(c: str, edicion: str) -> bool:
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.is_added(c, edicion)
    return _is_added_py(c, edicion)


def _without_brackets_py(t: str, edicion: str) -> str:
    def one(m):
        c = m.group(1)
        marks = _ALREADY_MARKED.findall(c)
        if not re.search(r'[^\W\d_]', _ALREADY_MARKED.sub('', c)):
            return ' ' + ' '.join(marks) + ' '   # the mark alone, or only digits
        if _is_added_py(c, edicion):
            return ' ' + ' '.join(marks) + ' '
        return c
    return _BRACKET.sub(one, t)


#: **`pali_norm` in C** (`PLAN-cython-colacion.md`, phase 3): `_common`, `_apostrophes` and
#: `for_comparison` go through `accelerators.norm_fast` when it is compiled — character
#: scanners with the exact classes of `re`, checked against the Python below by input/output
#: tests. `False`, or without the `.so`, the Python (`_common_py`, `_apostrophes_py`,
#: `_for_comparison_py`).
NORM_IN_C = True
try:
    from foureditions.accelerators import norm_fast as _norm_fast
except ImportError:
    _norm_fast = None


def _common(t: str, edicion: str = '') -> str:
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.common(t, edicion, SIGNS, _norm_fast.without_brackets)
    return _common_py(t, edicion)


def _common_py(t: str, edicion: str = '') -> str:
    t = t.translate(_NIGGAHITA)
    t = _NASAL_VELAR.sub('ṅ', t)
    if SIGNS:
        t = _apostrophes(t)
        t = elementary.remove(elementary.remove(t, '“'), '”')
    else:
        t = _QUOTATION_MARKS.sub('', t)
    t = _without_brackets(t, edicion)
    t = _DASHES.sub(' ', t)
    return _SPACES.sub(' ', t).strip()


def _mark(t: str, edicion: str, libro=None) -> str:
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.mark(t, edicion, libro, peyyala.marks)
    return _mark_py(t, edicion, libro)


def _mark_py(t: str, edicion: str, libro=None) -> str:
    """Each abbreviation mark, in the notation of the principal edition.

    Who is a mark is decided by `peyyala`, and only by it: it is where it is measured what
    each edition writes and where it is written that notation is not lent between
    them. Here it is only translated.

    `libro` is the PTS volume, which there has forms of its own: `pa` is a
    mark in Feer's Saṃyutta and does not exist in the other eleven volumes. Without
    it those marks are lost and their token arrives loose at the collation.

    What is ALREADY in the target notation is left still and not looked at again
    inside, that is: **normalising twice gives the same as normalising once.**
    Without that the PTS was wrecked on the second pass — its `pe/la` pattern matches
    the `pe` of an already converted `…pe…`, because the ellipsis is not a
    word character, and wrapped it again: `…pe…` came out `……pe……`. Measured
    on 2026-08-13: vri, se and bjt withstood the second pass and the PTS did not.

    Today no path normalises twice, so this fixes nothing visible:
    it is a defused trap. It is left in place because the day a module
    normalises before returning —the ground rule about raw Pāli goes in that
    direction— the second pass arrives by itself, and this defect gives no error: it changes
    the text and carries on.

    It goes here and not in `peyyala` on purpose: its tables say what each edition
    **writes**, and the PTS does not write `…pe…`; giving it that form would be the crossing
    of vocabularies that module forbids. This is not a PTS form, it is
    the target's, and recognising the target is the translator's business.
    """
    parts = _ALREADY_MARKED.split(t)
    if len(parts) > 1:
        return ''.join('…pe…' if k % 2 else _mark(p, edicion, libro)
                       for k, p in enumerate(parts))
    ms = peyyala.marks(t, edicion, libro)
    if not ms:
        return t
    chunks, desde = [], 0
    for m in ms:
        chunks.append(t[desde:m.start])
        chunks.append('…pe…')
        desde = m.fin
    chunks.append(t[desde:])
    return ''.join(chunks)


# The VRI's mark split by a page break: the book prints `…pe.` at the
# foot of one and `…` at the start of the next (`yepi te…pe. <pb/>… yepi te`, 16
# times in the four nikāyas). It is ONE mark (Jorge, 2026-10-15: "the VRI sometimes
# reads the peyyāla like this: …pe. …"); without this `…pe…pe. …pe…` came out and the collation
# received a word `pe` the VRI does not write. `…pe.` alone, the half left
# in a piece when the page break cuts it, is also the mark.
_PE_SPLIT_VRI = re.compile(r'…pe\.(?:\s*…)?')


def _from_vri(t: str, libro=None) -> str:
    if NORM_IN_C and _norm_fast is not None:
        return _mark(_norm_fast.pe_split_vri(t), 'vri')
    return _from_vri_py(t, libro)


def _from_vri_py(t: str, libro=None) -> str:
    return _mark(_PE_SPLIT_VRI.sub('…pe…', t), 'vri')


def _from_ms(t: str, libro=None) -> str:
    # The Mahāsaṅgīti writes the niggahīta `ṁ` (`_common` evens it out), dashes and curly
    # quotation marks (likewise), and its abbreviation marks, declared in `peyyala` as its own.
    return _mark(t, 'ms')


def _from_se(t: str, libro=None) -> str:
    if NORM_IN_C and _norm_fast is not None:
        return _mark(_norm_fast.se_call(_norm_fast.ref_se(t)), 'se')
    return _from_se_py(t, libro)


def _from_se_py(t: str, libro=None) -> str:
    # The Thai edition carries embedded its citation of the PTS —«(pts. a ii, 27)»—
    # inside the running text. It is apparatus, not Pāli, and the VRI does not write it.
    t = _REF_SE.sub(' ', t)
    t = _SE_CALL.sub(' ', t)
    return _mark(t, 'se')


#: **The Cambodian `nṭ` is read as `nt`** (Jorge, 2026-11-20, option (ii) of
#: defect D1 in `docs/planes/PLAN-khmer-fase3.md`). The Cambodian copy has
#: 7,169 `nṭ` (Thai 1, VRI 0), concentrated by volume (AN 9 1,073, DN 1 27):
#: `bhanṭe`, `sanṭo`. Read as notation, knowing that an `nṭ` the edition
#: really prints is also written `nt`.
def _from_ke(t: str, libro=None) -> str:
    return _from_se(t.replace('nṭ', 'nt'), libro)


# The PTS marks elision with an apostrophe: `ten' upasaṅkami`, `aññatr' eva`,
# `Pañc' ime`. The two halves are ONE word —the VRI writes `tenupasaṅkami`,
# `pañcime`— so they are joined and the apostrophe goes with them.
#
# Removing it is essential, not cosmetic: the collation turns everything that is not
# a letter into a space, so an apostrophe that survives splits the
# word again. Leaving it filled the apparatus with fragments —«Eᵉ c u», «Eᵉ c p»— that are
# readings of nothing.
_ELISION = re.compile(r"(\w)'\s*(\w)")
#: **After the niggahīta and before a space, the apostrophe closes a quotation** (2026-10-31): elision
#: leaves the word's consonant (`ten' upasaṅkami`), never a `ṃ`, so `'na dassaṃ' iti`
#: is the quotation and its `iti`, not `dassaṃiti`; and in the Cūḷaniddesa, `…ṃ' vuccati` (53 in GRETIL; in its
#: files, on the order of a hundred `ṃ' ` + letter). It is a rule of the language, not a measurement.
_CITATION_AFTER_NIGGAHITA = re.compile(r"([ṃṁ])'\s+")


#: **The PTS's apostrophe, by its site** (2026-10-31, audit of apostrophe, hyphen and
#: `ti`). No Pāli word ends in a consonant except the nasal, so an apostrophe after
#: a consonant and before a word starting with a vowel is the elision of the final vowel
#: (`tath' eva`), whether there is a blank, comma, full stop, hyphen, asterisk, bracket or the digit of
#: a note in between: `pan', Udāyi` (MN II, 250 cases), `c'-eva`, `Sir' -avhāyanaṃ`, `kayirath' -enaṃ`,
#: `*pupphapūjāy'* idaṃ` (Ap), `Ath’ "assa`, `[pan’ ] etaṃ`. Before it was only joined with blanks
#: in between, and the rest reached the collation as `pan`, `c`, `kayirath`. **Not the brace**: what
#: GRETIL puts in braces is followed by `collate.llaves_del_testigo` by content, and joining
#: across it would put it out of step (`ten’ {upasaṃkami}` stays as two words, which the collation
#: joins as a division). Nor the nasal before `iti` (`rajassâyatanam' iti`, Sn: quotation mark).
#:
#: **After a vowel and with a blank behind, the apostrophe is a closing quotation mark**: the elision of the
#: final vowel does not leave the vowel. It was joined all the same, and at a line's end the quotation mark glued
#: the word of the next line (`jānātīti'⏎sabbaññutañāṇaṃ` → `jānātītisabbaññutañāṇaṃ`:
#: 270 cases, 206 in the Paṭisambhidāmagga). Now it is only joined so with `ti`/`nti`, which is the
#: VRI's form (`hotī'⏎ti` → `hotīti`, as always); before `iti` not (`vassāni'3 iti` gave
#: `vassāniiti`). Glued to the next word (`pi'ssa`, `attanā'va`) it is still joined: it is the
#: initial elision written together, and the VRI writes `pissa`, `attanāva`.
_PTS_APOSTROPHE = re.compile(
    r"([^\W\d_])(\d{0,3})(['’])(\d{0,3})"
    r"((?:[\s,.;:!?*()\[\]\"“”‘\-]|\d)*?)"
    r"(?=([^\W\d_]))")
#: Switch of `_pts_apostrophe`; off it goes back to the three earlier rules.
APOSTROPHE_BY_SITE = True
_PTS_VOWELS = set('aāiīuūeoAĀIĪUŪEO')
_FOLLOWED_BY_TI = re.compile(r'n?ti(?![^\W\d_])', re.I)
_FOLLOWED_BY_ITI = re.compile(r'iti(?![^\W\d_])', re.I)


def _pts_apostrophe(t: str) -> str:
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.pts_apostrophe(t)
    return _pts_apostrophe_py(t)


def _pts_apostrophe_py(t: str) -> str:
    """Joins the PTS's elision (see `_PTS_APOSTROPHE`); what it does not join it leaves as it was.
    Only with `SIGNS` off: on, the apostrophe stays where it is (`_is_elision`)."""
    def one(m):
        letter, figures, ap, figures2, middle = m.groups()[:5]
        sig = m.group(6)
        rest = t[m.end():]
        blank = bool(re.search(r'\s', middle))
        if letter in 'ṃṁ' and ap == "'" and blank and re.fullmatch(r'\s*', middle):
            return letter + figures + ' '                 # `dassaṃ' iti`: closes a quotation
        if letter in _PTS_VOWELS or letter in 'ṃṁ':
            if ap != "'" or _FOLLOWED_BY_ITI.match(rest):
                return m.group(0)
            if _FOLLOWED_BY_TI.match(rest) and re.fullmatch(r'[\s\d]*', middle):
                return letter                            # `hotī'⏎ti`, `parāyano'1 ti`: the VRI's form
            if re.fullmatch(r'\d*', middle):
                # glued (`pi'ssa`), or with a note's digit in between
                return letter
            return m.group(0)                           # closing quotation mark: not touched
        # after a consonant: `kusalan' ti` is `kusalan` + `iti` with the `i` elided, and the VRI
        # writes `kusalanti`
        if ap == "'" and _FOLLOWED_BY_TI.match(rest) and re.fullmatch(r'[\s\d]*', middle):
            return letter
        # after a consonant: elision of the final vowel if a vowel follows
        if sig not in _PTS_VOWELS:
            return m.group(0)                           # `etan’ ti`: quotation mark
        if letter in 'mnñṅ' and _FOLLOWED_BY_ITI.match(rest):
            return m.group(0)                           # `-am' iti`: quotation mark
        if '{' in middle or '}' in middle:
            return m.group(0)
        if ap == '’' and not re.search(r'[\s\-]', middle) and middle:
            return m.group(0)
        return letter
    t = _PTS_APOSTROPHE.sub(one, t)
    # the one not joined and carrying a note's digit behind (`Sakya-puttiy'3⏎{amhāti}`,
    # `tatrāvatiṭṭhatī'13`): it goes, as it went before, and `_PTS_NOTE` removes the digit
    return _APOSTROPHE_BEFORE_DIGIT.sub(r'\1', t)


_APOSTROPHE_BEFORE_DIGIT = re.compile(r"([^\W\d_]\d{0,3})'(?=\d)")


#: **The Sutta Nipāta's circumflex** (2026-10-16): Andersen and Smith's edition
#: marks with a circumflex the long vowel that comes from a contraction (`nâccasārī`,
#: `yassânusayā`). It is typography, not a reading: `â` is the others' `ā`. Measured in
#: GRETIL's 17 volumes: 451 (â 403, î 26, û 11, ô 6, ê 5), all in the Sn.
_CIRCUMFLEX = str.maketrans('âîûêôÂÎÛÊÔ', 'āīūeoĀĪŪEO')


#: **The abbreviation sign `º` is the same `°` as the Saṃyutta's** (Jorge, 2026-10-22:
#: "it is enough to treat them the same way"). Unicode classes `º` (U+00BA) as a
#: LETTER and `°` (U+00B0) as a symbol, so the collation erased the second and left
#: the first glued to the word (`bhagavatāº`, `ºpāvuso`). Here it is evened out, and the
#: collation does with both what it already did with `°`. Only in the PTS: what is delivered by
#: `gretil`/`pts.page` does not change.
_OMISSION_SIGN = str.maketrans('º', '°')


# **The PTS's Roman numerals, told from Pāli by their signals** (Jorge, 2026-11-23:
# «debes identificar los patrones que delatan un número romano»). GRETIL numbers
# suttas, sections and rules with Roman letters; some of those numbers are also
# Pāli words (`ci`, `vi`, `mi`, `di`) or pieces of them. Measured over the
# 2,571 loose Roman-shaped words of the PTS text: a numeral is written in capitals
# (`VI. 1.`, `CHAPTER IX.`, `PĀCITTIYA, LI.`: 1,898), stands alone in brackets
# (`(vi)`, `(viii, a)`: 250), is followed by a full stop and a number or a capital,
# or by a number (`vi. Cattāri`, `ii. Yattha`: 366), or sits in the editor's English
# (`paṭi. in cl. 5`) or a range (`(i.- iv.)`). Pāli is followed by the elision
# apostrophe (`kavacam iv' attasambhavan`: 24) or `°` (`vi° nirayam`), is glued to
# GRETIL's italics mark `*` (`ci*ttena`), or is the `ci` after a pronoun (`ye nu ke
# ci`, `kiñ ci`, `na kuto ci`: 15). A word with no signal is left as it stands.
_PTS_ROMAN_WORD = re.compile(r"(?<![^\W\d_'’*°\-])([IVXLCDMivxlcdm]{2,15})(?![^\W\d_'’*°])")
_PTS_ROMAN_FORM = re.compile(r'm{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})')
_PTS_PRONOUN_BEFORE = re.compile(r'(?<![^\W\d_])[kyKY][^\W\d_]*\s*$')
_PTS_OPEN_BRACKET = re.compile(r'\(\s*$')
_PTS_CLOSE_BRACKET = re.compile(r'\s*\.?\s*(?:,\s*[a-z]\s*)?\)')
_PTS_NUMBER_AFTER = re.compile(r'\.\s*(?:\d|[A-ZĀĪŪṬḌṆÑṄṂ*])|\s*\d')
_PTS_ENGLISH_BEFORE = re.compile(r'(?<![^\W\d_])(?:in|cl)\.?\s*$|\(i\.-\s*$')


def _pts_numeral(t: str, m) -> bool:
    w = m.group(1)
    if not _PTS_ROMAN_FORM.fullmatch(w.lower()):
        return False
    left, right = t[max(0, m.start() - 40):m.start()], t[m.end():m.end() + 12]
    if w.lower() == 'ci' and _PTS_PRONOUN_BEFORE.search(left):
        return False
    return (w.isupper()
            or bool(_PTS_OPEN_BRACKET.search(left) and _PTS_CLOSE_BRACKET.match(right))
            or bool(_PTS_NUMBER_AFTER.match(right))
            or bool(_PTS_ENGLISH_BEFORE.search(left)))


# **The PTS's English running heads go with their numeral** (Jorge, 2026-11-24: «resuelve el
# punto 3»). The Saṃyutta and the Dīgha head their divisions with an English word in capitals
# and a Roman numeral (`CHAPTER II ANICCAVAGGO DUTIYO`, `BOOK I.`, `DIVISION I.`, `SECTION I`):
# measured over the PTS text, CHAPTER 198, BOOK 56, DIVISION 4, SECTION 5, always in capitals
# and followed by the numeral. The numeral rule removed the number and left `chapter`, which
# the collation then printed inside readings (SN 22.11 «Eᵉ vuccati chapter», SN 35.22, 35.32,
# 47.10). The word and its numeral are removed; the Pāli title after them stays (the VRI
# collates its own vagga titles). `VAGGA I.` (Ud) is Pāli and is not touched.
_PTS_ENGLISH_HEAD = re.compile(r'(?<![^\W\d_])(?:CHAPTER|BOOK|DIVISION|SECTION|PART)[ \t]+[IVXLC]+(?![^\W\d_])')


def _pts_numerals(t: str) -> str:
    """The PTS text without its English running heads and the Roman numerals its signals
    give away."""
    t = _PTS_ENGLISH_HEAD.sub(' ', t)
    return _PTS_ROMAN_WORD.sub(lambda m: ' ' if _pts_numeral(t, m) else m.group(0), t)


# **The PTS's `-pe-` between two words is the mark, apart** (Jorge, 2026-11-23: «cuando haya
# -pe- entre medio, trátalo aparte. sepáralo y déjalo como …pe…»). `yadā-pe-yā` (Peṭ 25) is
# `yadā …pe… yā`: the hyphens are not part of either word. Left glued, the mark came out
# `yadā-…pe…-yā`, and across a line break it was rejoined as a split word
# (`rogato-pe-↵gaṇḍato` → `rogatopegaṇḍato`, 7 times in Mil, Peṭ, Ja V). Every `-pe-` of
# the PTS text was read (71, single hyphens) and every one is the mark; `--pe--`
# (Vinaya) is the same mark and goes the same way. `la` is not touched: `kodaṇḍa-la-↵guḷa`.
_PTS_PE_BETWEEN = re.compile(r'[ \t]*-+pe-+\s*')


def _from_pts(t: str, libro=None) -> str:
    t = _pts_numerals(t)
    t = _PTS_PE_BETWEEN.sub(' …pe… ', t)
    if NORM_IN_C and _norm_fast is not None and SIGNS:
        return _from_pts_c(t, libro)
    return _from_pts_py(t, libro)


def _from_pts_c(t: str, libro=None) -> str:
    """`_from_pts_py`, its scanners in C (phase 3)."""
    t = t.translate(_CIRCUMFLEX).translate(_OMISSION_SIGN)
    if not SIGNS:
        if APOSTROPHE_BY_SITE:
            t = _norm_fast.pts_apostrophe(t)
        else:
            t = _norm_fast.note_after_apostrophe(t)
            t = _norm_fast.elision(_norm_fast.citation_after_niggahita(t))
    t = _norm_fast.pts_note_ahead(t)
    compuesta = peyyala.COMPOUND.get('pts', {}).get(libro)
    if compuesta:
        t = compuesta.sub(' …pe… ', t)
    t = _norm_fast.pts_hyphen(t, _pts_lexicon) if SIGNS else _norm_fast.pts_hyphen_join(t)
    t = t.replace('║', ' ')
    t = _norm_fast.pts_note(t)
    return _mark(t, 'pts', libro)


def _from_pts_py(t: str, libro=None) -> str:
    t = t.translate(_CIRCUMFLEX).translate(_OMISSION_SIGN)
    if not SIGNS:  # with SIGNOS the elision stays where it is (`_apostrophes`)
        if APOSTROPHE_BY_SITE:
            t = _pts_apostrophe(t)
        else:
            t = _NOTE_AFTER_APOSTROPHE.sub(r'\1\2', t)     # before the elision: the note number is not the vowel
            t = _ELISION.sub(r'\1\2', _CITATION_AFTER_NIGGAHITA.sub(r'\1 ', t))
    # A volume's compound mark (`║ la-pe ║`, SN V) is translated HERE,
    # before rejoining hyphens: otherwise its hyphen is removed like that of a
    # split word and the word `lape` reaches the collation (2026-10-11).
    t = _PTS_NOTE_AHEAD.sub('', t)
    compuesta = peyyala.COMPOUND.get('pts', {}).get(libro)
    if compuesta:
        t = compuesta.sub(' …pe… ', t)
    if SIGNS:
        t = _PTS_HYPHEN.sub(_line_break_hyphen, t)
    else:
        t = _PTS_HYPHEN.sub(r'\1', t)             # rejoins splitting and compound
    t = _ELISION_PTS.sub(' ', t)
    t = _PTS_NOTE.sub(r'\1', t)
    return _mark(t, 'pts', libro)


_LEFT_PIECE = re.compile(r'[^\W\d_]+$')
_RIGHT_PIECE = re.compile(r'[^\W\d_]+')

#: Version of the PTS lexicon computation. It is raised when the schema of the
#: saved file changes; a change in the code computing it also invalidates it, because
#: its fingerprint enters the key (see `_lexicon_signature`).
_LEXICON_SCHEMA = 1
#: The lexicon takes some 6 s to compute and does not change while GRETIL's files
#: and the code computing it do not change. It is saved under the profile's derived cache
#: (`.cache-cotejo/derivados/`), which is not versioned; absent, corrupt or of another signature,
#: it is computed again.
_LEXICON_PATH = None


def _lexicon_cache_path() -> str:
    return _LEXICON_PATH or project_path('.cache-cotejo', 'derivados', 'lexico-pts.json')


def _sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def _lexicon_signature() -> dict:
    """Fingerprint of everything that decides the lexicon: each GRETIL file (content, not
    just date) and the code that walks it. It does not include editorial layers or decisions:
    the lexicon is computed over GRETIL's text as it is, before filtering anything."""
    from foureditions.sources import gretil as gretil
    files = []
    for vol in gretil.FILES:
        for path in gretil.rutas(vol):
            try:
                est = os.stat(path)
                files.append({'volumen': vol, 'ruta': path, 'bytes': est.st_size,
                                 'mtime_ns': est.st_mtime_ns, 'sha256': _sha256_of(path)})
            except OSError:
                files.append({'volumen': vol, 'ruta': path, 'ausente': True})
    code = {}
    for name in ('foureditions.alignment.pali_norm', 'foureditions.sources.gretil',
                   "foureditions.alignment.elementary"):
        try:
            code[name] = _sha256_of(module_file(name))
        except (OSError, ImportError):
            code[name] = None
    return {'esquema': _LEXICON_SCHEMA, 'archivos': files, 'codigo': code}


def _read_lexicon(path: str, signature: dict):
    """The saved lexicon if the signature matches; `None` if it is missing, cannot be read,
    is corrupt or of another version. It never propagates the error: the caller recomputes."""
    try:
        with open(path, encoding='utf-8') as fh:
            datum = json.load(fh)
        if datum.get('esquema') != _LEXICON_SCHEMA or datum.get('firma') != signature:
            return None
        pairs = collections.Counter()
        for a, b, n in datum['pares']:
            pairs[(a, b)] = int(n)
        words = collections.Counter({w: int(n) for w, n in datum['palabras']})
        return pairs, words
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def _write_lexicon(path: str, signature: dict, pairs, words) -> None:
    """Atomic write: a half-written file is not taken as good when read."""
    datum = {'esquema': _LEXICON_SCHEMA, 'firma': signature,
            'pares': [[a, b, n] for (a, b), n in sorted(pairs.items())],
            'palabras': [[w, n] for w, n in sorted(words.items())]}
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, temporal = tempfile.mkstemp(prefix='.lexico-pts-', suffix='.tmp', dir=folder)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(datum, fh, ensure_ascii=False, separators=(',', ':'))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporal, path)
    except BaseException:
        try:
            os.unlink(temporal)
        except OSError:
            pass
        raise


def _compute_pts_lexicon() -> tuple:
    """How the PTS writes each word outside line ends: the pairs joined
    by a hyphen inside the line (`sīla-sampanno`) and the words without a hyphen."""
    from foureditions.sources import gretil as gretil                       # here and not above: gretil does not depend on this
    pairs, words = collections.Counter(), collections.Counter()
    for vol in gretil.FILES:
        try:
            pages = gretil.paginas(vol)
        except OSError:
            continue
        for pg in pages.values():
            t = elementary.remove(elementary.remove(pg.texto, '{'), '}')
            if NORM_IN_C and _norm_fast is not None:
                _norm_fast.lexicon_page(t, pairs, words)
            else:
                _lexicon_page_py(t, pairs, words)
    return pairs, words


def _lexicon_page_py(text: str, pairs, words) -> None:
    """One page of the lexicon (braces already removed)."""
    t = _PTS_HYPHEN.sub('\x00', text)
    for w in re.findall(r"[^\W\d_][^\s]*", t):
        if '\x00' in w:
            continue            # pieces of a split word: they say nothing
        chunks = [x.lower() for x in re.findall(r'[^\W\d_]+', w)]
        if '-' in w:
            pairs.update(zip(chunks, chunks[1:]))
        words.update(chunks)


@functools.lru_cache(maxsize=1)
def _pts_lexicon() -> tuple:
    """The lexicon, from the disk cache if the signature matches; if not, computed and saved.

    The cache is only of the computation: it keeps no editorial text or decisions, and its key
    includes the content of GRETIL's files and of the three modules that
    walk it. An absent, truncated, corrupt or other-signature cache is recomputed; if it
    cannot be written, start-up carries on the same (only the next time is lost).

    `FOUREDITIONS_CACHE_LEXICO_PTS=0` switches it off altogether (revert switch):
    then it is computed in memory in each process, as before the intervention.
    """
    if os.environ.get('FOUREDITIONS_CACHE_LEXICO_PTS') == '0':
        return _compute_pts_lexicon()
    try:
        signature = _lexicon_signature()
    except (OSError, ImportError):
        return _compute_pts_lexicon()
    path = _lexicon_cache_path()
    leido = _read_lexicon(path, signature) if path else None
    if leido is not None:
        return leido
    pairs, words = _compute_pts_lexicon()
    if path:
        try:
            _write_lexicon(path, signature, pairs, words)
        except OSError:
            pass
    return pairs, words


def _left_piece(t: str, end: int):
    """The consecutive letters ending at `fin`, like `_PIEZA_IZQ.search(t, 0, fin)`,
    but searching backwards in a window that grows only if the word reaches its
    edge: the search from 0 walked the whole text for each hyphen (reading DN I
    whole took 57 s, 45 of them here; 2026-11-01). Same result."""
    start = max(0, end - 64)
    while True:
        left = _LEFT_PIECE.search(t, start, end)
        if left is None or left.start() > start or start == 0:
            return left
        start = max(0, start - 256)


def _line_break_hyphen(m) -> str:
    """The PTS's hyphen between two letters: inside the line it stays; at a line's
    end, it is joined unless the PTS writes that juncture more with a hyphen than joined.

    Measured in the four nikāyas (2026-10-28, 41,178 at a line's end): the same
    word is joined elsewhere in 77.9 % (`brāh-|maṇā`), with a hyphen in
    2.2 % (`diṭṭha-|dhamma`), both ways in 9.7 % and neither in
    10.3 %; in those last two the more frequent rules, and with neither it is joined.
    """
    entre = m.group(0)[len(m.group(1)) + 1:]
    if not entre:
        return m.group(1) + '-'         # inside the line: it belongs to the word
    t, i = m.string, m.start()
    left = _left_piece(t, i + 1)
    right = _RIGHT_PIECE.match(t, m.end())
    a = (left.group() if left else m.group(1)).lower()
    b = right.group().lower() if right else ''
    pairs, words = _pts_lexicon()
    return m.group(1) + ('-' if pairs[(a, b)] > words[a + b] else '')


def for_comparison(t: str) -> str:
    """The normalised text in the form with which it is COMPARED: without hyphens or
    apostrophes (`suci-bhūtena` → `sucibhūtena`, `pi ’ssa` → `pi ssa`). **Nothing the
    edition prints separated is joined** (Jorge, 2026-10-28: "you cannot join things
    without the evidence of the printed text"; "the base texts are sacred"): `tath’ eva`
    is compared `tath eva`, two words, as printed; if another edition writes
    `tatheva`, it is a difference of division and the collation resolves it, not this. What
    is printed is the text of `normalize(..., signos=True)` (step 5)."""
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.for_comparison(t)
    return _for_comparison_py(t)


def _for_comparison_py(t: str) -> str:
    t = elementary.remove(t, '’')
    t = re.sub(r'(?<=[^\W\d_])-(?=[^\W\d_])', '', t)
    # `evaṃ-gatikā` joined is `evaṅgatikā`: the nasal before a velar, as in `_common`
    return _NASAL_VELAR.sub('ṅ', t)


# The BJT's Kathāvatthu heads every step of the argument with a label: the stage, as its
# commentary names it (`Anu. Ṭha:` anulomaṭhapanā, `Anu. Pā:` anulomapāpanā, `Paṭi. Ā:`
# paṭilomaāropanā), or the party and its move (`Sa. Pu:`, `Pa. Paṭiññā:`, `Sa. Anu:`); at the
# book's start it writes them whole (`Sakavādīpucchā:`, `Anuloma āropanā:`, `Nigamanaṃ:`).
# They are the edition's labels, not text, and do not enter the collation (Jorge, 2026-11-23:
# «son rótulos, quítalos del cotejo»). Abbreviated: the party or the direction (`Sa`, `Saka`,
# `Pa`, `Anu`, `Paṭi`), a dot, colon, comma or space, the step, and a colon or a dot (after a
# dot, also none before `āmantā`). Whole: only with its colon. Read over the nine `ap-kvu` files.
_KV_FIRST = r'(?:saka|sa|pa|anu|anū|paṭi)'
_KV_STEP = (r'(?:ṭha|pā|pa|ā|a|anu|paṭiññā|paṭikammaṃ|paṭikamma|paṭikkhepo|paṭi|paññā|pu|niga|ni'
            r'|vi|ci|udā|udāharaṇaṃ|pucchā|avajānanā|anuyogo|vanu|su|u)')
_KV_WHOLE = (r'(?:(?:sakavād[iī]|paravād[iī])\s?(?:pucchā|paṭiññā|anuyogo|paṭikkhepo|niggaho|paṭikammaṃ)'
             r'|(?:anuloma|paṭiloma)\s?(?:ṭhapanā|pāpanā|āropanā)|nigamanaṃ|paṭiññā)')
_KV_LABEL = re.compile(rf"(?<![\w’'])(?:{_KV_FIRST}\.\s*{_KV_STEP}(?:\s*[:.]|(?=\s+āmantā))"
                       rf"|{_KV_FIRST}(?:\s*[:,]\s*|\s+){_KV_STEP}\s*[:.]"
                       rf"|{_KV_WHOLE}\s*:)(?!\w)", re.I)


def _without_kv_labels(t: str, libro=None) -> str:
    return _KV_LABEL.sub(' ', t) if (libro or '').startswith('ap-kvu') else t


# **The BJT's Roman verse numbers are not text** (Jorge, 2026-11-24: «resuelve el punto 3»).
# The BJT never numbers with Roman letters in its body text except two stanzas of the
# Mahāvagga (`vp-mv-6` p. 614: `I. Aggihuttamukhā …`, `Ii. Nakkhattānaṃ …`): measured over
# every BJT page, a capitalised Roman numeral with its full stop before a capitalised word
# occurs those two times and nowhere else. Since Roman numerals are removed only in the PTS
# (bac16f4) the second reached the XML as «Cᵉ inserts ii» (Vin V.36).
_BJT_VERSE_NUMERAL = re.compile(r"(?<![\w’'])[IVX][ivx]{0,3}\.(?=\s+[“\"‘']?[A-ZĀĪŪṄÑṬḌṆḶ])")


def _without_bjt_numerals(t: str) -> str:
    return _BJT_VERSE_NUMERAL.sub(' ', t)


def _from_bjt(t: str, libro=None) -> str:
    t = _without_bjt_numerals(_without_kv_labels(t, libro))
    if NORM_IN_C and _norm_fast is not None:
        return _mark(_norm_fast.bjt_pre(t), 'bjt', peyyala.bjt_book(libro))
    return _from_bjt_py(t, libro)


def _from_bjt_py(t: str, libro=None) -> str:
    t = _without_bjt_numerals(_without_kv_labels(t, libro))
    t = _BJT_JUMP.sub(' ', _BJT_MARKS.sub('', t))
    return _mark(_BRACES.sub('', t), 'bjt', peyyala.bjt_book(libro))


_FROM = {'vri': _from_vri, 'se': _from_se, 'ke': _from_ke,
         'pts': _from_pts, 'bjt': _from_bjt, 'ms': _from_ms}


_NORMALIZED: dict = {}

#: **Every abbreviation mark is `…pe…`, apart** (Jorge, 2026-11-23: «convertir todos los
#: peyyalas como pe, en …pe… y nunca contiguo a otra palabra, siempre con un espacio atrás y
#: otro adelante»). The VRI glues its mark to the word before (`yepi te…pe…`), the BJT wraps it
#: in hyphens (`-…pe…-`), the PTS in one or two (`-…pe…-`, `--…pe…--`): after normalising,
#: the hyphens that only wrap the mark go and a space stands on each side of it. The
#: collation drops the mark anyway (`collate._for_collation`); this is for the text that is
#: read. `False` restores the marks as each edition glues them. **Off** (Jorge, 2026-11-23: «deja
#: el espaciado de las marcas fuera del cotejo»): on the control bench it changed 7 Cᵉ silences
#: between `omits` and `abbr.`, and read in rows 5 of them got worse (Kv I.123, Vibh I.16).
MARK_SPACED = False
_MARK_WRAPPED = re.compile(r'-*…pe…-*')
_MARK_GLUED_LEFT = re.compile(r'(?<=\S)(?=…pe…)')
_MARK_GLUED_RIGHT = re.compile(r'(?<=…pe…)(?=\S)')


def _spaced_marks(t: str) -> str:
    if '…pe…' not in t:
        return t
    t = _MARK_WRAPPED.sub('…pe…', t)
    return _MARK_GLUED_RIGHT.sub(' ', _MARK_GLUED_LEFT.sub(' ', t))


def normalize(text: str, source: str, target: str = TARGET,
              fold_case: bool = True, libro=None, signs: bool = False) -> str:
    """`_normalize`, kept (2026-11-01): in six units of the collation, four of
    every ten calls repeated an already normalised text. The key carries the module's two
    switches that change the output."""
    k = (text, source, target, fold_case, libro, signs, SIGNS, APOSTROPHE_BY_SITE)
    try:
        return _NORMALIZED[k]
    except KeyError:
        pass
    except TypeError:                       # something unhashable: it is normalised without keeping
        return _normalize(text, source, target, fold_case, libro, signs)
    if len(_NORMALIZED) > 20000:
        _NORMALIZED.clear()
    ya = _NORMALIZED[k] = _normalize(text, source, target, fold_case, libro, signs)
    return ya


def _normalize(text: str, source: str, target: str = TARGET,
               fold_case: bool = True, libro=None, signs: bool = False) -> str:
    """Brings a text from `source` to the notation of `target` (the VRI, for now).

    With `SIGNS` on, what it returns by default is the form with which it is
    COMPARED (`for_comparison`: without hyphens or apostrophes, the elision joined), and
    so everyone who compares receives it without having to ask for it one by one;
    `signos=True` returns it with its signs, for printing (step 5).

    `fold_case=True` turns everything to lower case, and it is what is needed to compare:
    the Thai corpus **has no capitals** —not one in the whole sample—,
    while the VRI capitalises each sentence. Restoring them would be inventing them, so
    the honest alternative is to remove them on both sides.

    `libro` is used only by the PTS, which does not have ONE notation but one per volume:
    `pa` is an abbreviation mark in Feer's Saṃyutta and does not exist in the other
    eleven. Without saying which volume the text comes from, those marks are not seen and their
    token arrives loose at the collation. The other three editions ignore it.
    """
    if source not in _FROM:
        raise ValueError(f'edición desconocida: {source!r}; usa una de {EDITIONS}')
    if target != 'vri':
        raise NotImplementedError(
            f'por ahora la edición principal es la VRI; {target!r} pediría su '
            f'propio juego de reglas de destino')
    t = _common(_FROM[source](text or '', libro), source)
    if MARK_SPACED:
        t = _spaced_marks(t)
    if SIGNS and not signs:
        t = for_comparison(t)
    return t.lower() if fold_case else t


def lectura(text: str, source: str, libro=None) -> str:
    """The reading of an apparatus note, normalised. **Never raw.**

    It exists so that no one has to decide on their own what to do with a
    reading just taken out of a note. `testimonio.declarations` kept it
    as it came out of `parse_note` —a literal slice of the line— and whoever
    printed it normalised it by hand, with an `or lectura.lower()` behind just in
    case: reading raw with a net, and the net covering the problem instead of
    solving it (Jorge, 2026-08-13: "there must be no raw reading… it is never read
    raw").

    A reading is not running text, and that is why bare `normalize` is not enough:
    **here emptiness means something**. The empty string is *declared absence* —the
    edition asserts that witness does NOT carry the reading— and the foot prints it with
    other words (*does not have it*). If a reading that carried something were
    left with nothing on normalising, returning it empty **would change what the note
    says**: from "reads X" to "does not carry it". That cannot happen silently, so it
    blows up.

    The case has not arisen: 661 readings of eight suttas (MN 14, MN 1, MN 116,
    DN 2, AN 3.65, SN 22.59, MN 10, DN 16), none is emptied. The
    error is raised instead of setting up a retreat path because a path that is never
    walked cannot be checked either.

    Returns '' only if `text` already came empty, which is the declared absence.
    """
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.lectura(text, source, libro, normalize)
    if not (text or '').strip():
        return ''
    t = normalize(text, source, libro=libro)
    if not t.strip():
        raise ValueError(
            f'la lectura {text!r} de {source!r} se queda vacía al normalizar: '
            f'imprimirla así diría que el testigo no la trae, que es lo '
            f'contrario de lo que la nota declara')
    return t


def tokens(text: str, source: str, min_len: int = 1) -> list[str]:
    """The words of the already normalised text, for comparing."""
    t = normalize(text, source)
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.letter_words(t, min_len)
    return [w for w in re.findall(r'[^\W\d_]+', t) if len(w) >= min_len]


def vocabulary_overlap(a: str, b: str, min_len: int = 4) -> float:
    """How much of the first's vocabulary reappears in the second, over text
    that ALREADY comes normalised. 0 if either is left without words to compare.

    The measure is asymmetric on purpose: it looks at the FIRST's vocabulary. So,
    asking from the base text towards a witness, the latter is not penalised for carrying
    extra text —a page carries several units— and is penalised for not carrying the
    unit. It is just what is needed to know whether a witness speaks of what
    is being collated or of something else.
    """
    if NORM_IN_C and _norm_fast is not None:
        return _norm_fast.vocabulary_overlap(a, b, min_len)
    return _vocabulary_overlap_py(a, b, min_len)


def _vocabulary_overlap_py(a: str, b: str, min_len: int = 4) -> float:
    x = {w for w in re.findall(r'[^\W\d_]+', a or '') if len(w) >= min_len}
    y = {w for w in re.findall(r'[^\W\d_]+', b or '') if len(w) >= min_len}
    return len(x & y) / len(x) if x and y else 0.0


def overlap(a: str, sa: str, b: str, sb: str, min_len: int = 4) -> float:
    """The same, starting from raw text: each is normalised with the
    notation of its edition and then they are compared."""
    return vocabulary_overlap(normalize(a, sa), normalize(b, sb), min_len)


# ---------------------------------------------------------------- documents
@cython.cclass
@dataclass(frozen=True)
class Document:
    """A canonical unit in the four editions, all in VRI notation."""
    id: str
    title: str
    texts: dict                                  # edition → normalised text
    raw: dict = None                             # edition → text as is

    @property
    def editions(self) -> tuple[str, ...]:
        return tuple(e for e in EDITIONS if self.texts.get(e))

    def overlap(self, a: str, b: str) -> float:
        if NORM_IN_C and _norm_fast is not None:
            return _norm_fast.overlap_long(self.texts.get(a, ''), self.texts.get(b, ''))
        x = set(w for w in re.findall(r'[^\W\d_]+', self.texts.get(a, '')) if len(w) > 3)
        y = set(w for w in re.findall(r'[^\W\d_]+', self.texts.get(b, '')) if len(w) > 3)
        return len(x & y) / len(x) if x and y else 0.0

    def __str__(self) -> str:
        return f'{self.id} ({", ".join(self.editions)})'


def document(unit: dict, fold_case: bool = True) -> Document:
    """Builds the document of a foureditions unit.

    It fetches the text from each module by the locator the row itself
    carries, and returns it normalised. Editions the row does not have
    simply do not appear: gaps are not filled.

    Warning: the PTS and the BJT are cited by page, so of those two the
    cited page **and the next** are brought —the unit often continues on the other side— and what
    is returned is that whole stretch, not the trimmed unit. Comparing against
    them measures whether the unit IS there, not whether the stretch says the same.
    """
    from foureditions.sources import bjt as _bjt
    from foureditions.sources import ke as _ke
    from foureditions.sources import pts as _pts
    from foureditions.sources import se as _se
    from foureditions.sources import vri as _vri

    raw = {}
    c = unit.get('cst', {})
    if c.get('paragraph'):
        try:
            pg = c.get('pages', {}).get('myanmar')
            p = _vri.paragraph(c['file'], c['paragraph'],
                               page=f"{pg['volume']}.{pg['page']:04d}" if pg else None)
            if p:
                raw['vri'] = p.crudo
        except _vri.VRIError:
            pass
    s = unit.get('se', {})
    if s.get('lines'):
        raw['se'] = _se._body_of(f"{s['file']}:{s['lines']}")
    r = unit.get('pts', {}).get('ref')
    if r:
        x = _pts.parse_ref(r.split(' – ')[0])
        if x.resolvable:
            ps = [_pts.page(x.book_no, x.page_no + d) for d in (0, 1)]
            if any(ps):
                raw['pts'] = ' '.join(p.text for p in ps if p)
    k = unit.get('ke', {})
    if k.get('file') and k.get('lines'):
        raw['ke'] = _ke._body_of(f"{k['file']}:{k['lines']}")

    b = unit.get('bjt', {})
    if b.get('file') and b.get('page') is not None:
        ps = [_bjt.page(b['file'], b['page'] + d) for d in (0, 1)]
        if any(ps):
            raw['bjt'] = ' '.join(_bjt.clean(p.crudo) for p in ps if p)

    # **Each module is asked for its RAW text, not its text** (2026-08-14). Since
    # the four editions deliver already in common notation, asking them for `text` gave a
    # `raw` that was not raw: `document.raw` lied, and with it fell the measure
    # that justifies all this —the overlap goes from 0.61 to 0.88 on normalising—,
    # because the "before" already came normalised. It came out 0.89 against 0.89.
    #
    # Here the raw text is really needed and it is not a convenience hatch:
    # this object exists to be able to look at both versions at once.
    return Document(unit['id'], unit.get('title', ''),
                    {k: normalize(v, k, fold_case=fold_case) for k, v in raw.items()},
                    raw)


def _run_as_main():
    import json
    import os
    import sys
    args = sys.argv[1:]
    if not args:
        print(__doc__.strip())
        raise SystemExit(2)
    tabla = project_path('foureditions.json')
    us = json.load(open(tabla))
    q = ' '.join(args).strip().lower()
    u = next((x for x in us if x['id'].lower() == q), None)
    if u is None:
        print(f'no encuentro la unidad {q!r}')
        raise SystemExit(1)
    d = document(u)
    print(f'{d.id}   {d.title}\n')
    for e in d.editions:
        print(f'── {NAMES[e]} ──')
        print(d.texts[e][:600] + ('…' if len(d.texts[e]) > 600 else ''), '\n')
    print('solapamiento con la VRI:',
          ', '.join(f'{e} {d.overlap("vri", e):.2f}' for e in d.editions if e != 'vri'))


if __name__ == '__main__':
    _run_as_main()
