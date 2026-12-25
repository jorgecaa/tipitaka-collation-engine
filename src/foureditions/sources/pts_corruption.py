# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Which stretches of a page of the PTS are corrupt, and why: what goes into `<corruption>`.

`verification.corruption` says **how much** is wrong with a text about to be delivered; this says
**where**, over the page as it is printed, before its notation is translated. The signals are the same
where they serve (a digit inside a word, a letter Pāli does not have) and four are not:

    type                 what is seen                                     example
    crux                 the editor's own dagger before a word            †vabbhācitam (MN I 172)
    foreign-character    a letter neither Pāli nor Sanskrit writes        Å (Vin II 248)
    foreign-letter       f, w, q, x, z in a word that is not a numeral    Guldtxrning (Ja VI 596)
    digit-in-word        a number welded to a word                        1t.
    joined-words         a capital inside a word: two words run together  NagareBandhumatiyā (Ap 522)
    impossible-niggahita ṃ before a vowel in a word                       nāṃarūpaṃ (SN II 114)
    control-character    a character XML cannot write                     U+0007

Not corruption, though they look like it: a Roman numeral (`ccxxiii`), the circumflex of Andersen and
Smith (`nâgacchanti`), Sanskrit quoted, the sign of abbreviation (`rūpadhº`), the number of a section with
its letter (`10b`, Pp), the text in braces (GRETIL's corrections), the capital DN III prints inside its
compounds (`MahāPurisa`), `evaṃ` and `kiṃ` before a vowel in a compound (`kiṃanusayo`, MN I 303), and the
editor's English, between brackets (`<editorial>`) or not («reading saṅkhārā for rūpaṃ», Kv 12).

**It marks, it does not decide**: the words stay in the text and are collated as before, by the rule of
`verification.corruption`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.pts_corruption')

import re
import unicodedata
from typing import NamedTuple

from foureditions.verification import corruption as _corr


class Segment(NamedTuple):
    start: int
    end: int
    kind: str               # one type or more, separated by blanks


TYPES = ('crux', 'foreign-character', 'foreign-letter', 'digit-in-word', 'joined-words',
         'impossible-niggahita', 'control-character')

#: what the volumes write with digits glued to letters that is not a word: the references of Stede
_REFERENCES = ('Nidd II',)
#: the volume whose editor writes a capital inside a compound
_CAPITALS_INSIDE = ('DN III',)
_LETTERS = frozenset('abcdefghijklmnopqrstuvwxyzāīūṃṁṅñṭḍṇḷ' 'ṣśṛṝḹēōâîûêô' 'º°')
#: a word with what may be welded to it; the braces of GRETIL's corrections do not cut it
_WORD = re.compile(r'[^\W_](?:[^\W_]|[{}](?=[^\W_]))*')
_CRUX = re.compile(r'†\s*[^\s.,;:?!]+')
_LOWER_UPPER = re.compile(r'[^\W\d_A-ZĀĪŪṂṄÑṬḌṆḶº°][A-ZĀĪŪṂṄÑṬḌṆḶ][^\W\d_A-ZĀĪŪṂṄÑṬḌṆḶº°]')
_NIGGAHITA = re.compile(r'(?<!\beva)(?<!\bki)[ṃṁ][aāiīuūeo]')
_SECTION = re.compile(r'\d+(?:[a-z]|[ivx]+)')
#: English the editors write in the text without brackets (Kv, Tikap III, Vibh), with a letter Pāli lacks
_ENGLISH = frozenset('for of off if from with without followings following follows follow followed first '
                     'next now likewise referred briefly after text texts footnotes footnote quotation which '
                     'where when will would were word words way ways between below know known show shown two '
                     'twelve twenty few half five fifth four fourth six sixth size exception except example '
                     'explained prefix suffix view viewed whole how answer answers question questions '
                     'fragment formula twofold threefold fourfold however full was work finished down '
                     'before foregoing offers new wherein affirmative form always final expl f ff cf cfr'.split())
_NOT_XML = re.compile('[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')


def _kinds(word: str, volume: str) -> list:
    references = volume in _REFERENCES
    low = unicodedata.normalize('NFC', word.lower())
    letters = [c for c in low if c.isalpha()]
    out = []
    if any(c not in _LETTERS for c in letters):
        out.append('foreign-character')
    has_digit = any(c.isdigit() for c in low)
    if letters and _corr._FOREIGN.search(low) and not _corr._ROMAN_NUMERAL.fullmatch(low) \
            and low not in _ENGLISH and low != 'x' and not (references and has_digit):
        out.append('foreign-letter')
    if has_digit and letters and not references and not _SECTION.fullmatch(low):
        out.append('digit-in-word')
    if volume not in _CAPITALS_INSIDE and _LOWER_UPPER.search(word):
        out.append('joined-words')
    if _NIGGAHITA.search(low):
        out.append('impossible-niggahita')
    return out


def segments(text: str, volume: str = '', skip=()) -> list:
    """The corrupt stretches of `text`, in order and without overlap. `skip`: spans `(start, end)` not
    looked at (what the editor says)."""
    if not text:
        return []
    skip = sorted(skip)
    found = [Segment(m.start(), m.end(), 'control-character') for m in _NOT_XML.finditer(text)]
    crux = [(m.start(), m.end()) for m in _CRUX.finditer(text)] if '†' in text else []
    k = 0
    for m in _WORD.finditer(text):
        a, b = m.span()
        while k < len(skip) and skip[k][1] <= a:
            k += 1
        if k < len(skip) and skip[k][0] < b:
            continue
        kinds = _kinds(m.group(0), volume)
        c = next((x for x in crux if x[0] < b and a < x[1]), None)
        if c is not None:
            crux.remove(c)
            a, b = min(a, c[0]), max(b, c[1])
            kinds.insert(0, 'crux')
        if kinds:
            found.append(Segment(a, b, ' '.join(kinds)))
    found.sort()
    out = []
    for s in found:                       # a dagger over two words takes both
        if out and s.start < out[-1].end:
            kinds = dict.fromkeys(out[-1].kind.split() + s.kind.split())
            out[-1] = Segment(out[-1].start, max(out[-1].end, s.end), ' '.join(kinds))
        else:
            out.append(s)
    return out
