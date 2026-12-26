#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""corrupcion — what is rotten in a text that is about to go out the door.

The four source modules run it **before delivering** their already
translated Pāli (Jorge, 2026-08-14). The ground rule says none takes out its own
notation; this checks that it really does not, at the place and at the moment when
it is still known which edition is being talked about.

**What counts as corruption, and why each thing.** None of these signals is
invented: all are defects this project has already met, and the list
is the record of what went wrong.

    marca de edición   `║` of the PTS, `↴` and `**…**` of the BJT, `{1}` of its
                       apparatus, `[492]` of the Thai. If they survive, the
                       translation was not done or was done halfway — as when the
                       BJT's emphasis split `ajapālanigrodhamūle` in two.

    llamada pegada     a digit welded to a word (`ājānissāmī5`). It reached
                       CollateX as part of the Pāli and they are 182 in the four
                       nikāyas.

    letra ajena        f, w, q, x, z: Pāli does not use them. If they appear, what
                       is there is not Pāli — it is the English instruction the PTS
                       prints inside the text, or text of another language.

    numeral romano     `ccxxiii`, `xlv`: they are sutta numbers written with
                       letters, so the digits rule never saw them.

    comentario         the formula `X ti attho`, «*X*, that is the sense», with
                       which a commentary glosses its lemma.

                       **This signal does NOT say «corrupt»: it says «this is
                       commentary», and whether that is wrong or right depends on the
                       work** (Jorge, 2026-08-14). In the Jātaka it is wrong: the
                       PTS prints the Jātakaṭṭhavaṇṇanā —Fausbøll put the
                       verses inside the commentary— while our base is
                       the mūla, and that is why the apparatus gave its glosses as
                       readings. The witness gate cannot catch it, because
                       the commentary quotes the verses it comments and shares their
                       vocabulary: it passes 0.30 in 88 % of the units of the
                       Jātaka, with median overlap 0.70.

                       But in the **Mahāniddesa and the Cūḷaniddesa it is right**:
                       they are CANONICAL commentary —of the Aṭṭhakavagga and of the
                       Pārāyanavagga— and glossing is what they do. There the formula
                       is their text. Reading it as a defect would be the same error
                       this project has documented with the sigla: a signal
                       does not mean the same in two different works, and whoever
                       interprets it has to know which one they are reading.

**It warns, it does not decide.** It returns what it finds and raises no exception:
what to do with a corrupt text —set it aside, mark it, collate it anyway— is a
decision of the project and not of a detector. A detector that decides is a detector
nobody hears about.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.corruption')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import re
from collections import Counter

try:
    from foureditions.accelerators import signals_fast as _signals_fast
except ImportError:
    _signals_fast = None

# ---------------------------------------------------------------- signals
# The marks of the four editions, all already translated: if one survives, the
# translation did not arrive. `…pe…` is NOT here — it is the TARGET notation, and seeing it
# is exactly the sign that the translation was done.
_MARK = re.compile(r'║|↴|\*\*|##|__|~~|\{[^}]*\}|\[\s*\d[\d\-, ]*\]')

# A digit welded to a letter. Loose digits do not count: Pāli is not
# written with figures, so a separate number is a sutta number and the
# collation discards it on its own; the serious one is the one INSIDE the word.
_CALL = re.compile(r'(?<=[^\W\d_])\d+|\d+(?=[^\W\d_])')

# Romanised Pāli does not use these five letters. It is the same argument with which
# `pts.separa_editorial` tells the editor's instruction from the text.
_FOREIGN = re.compile(r'[fwqxz]', re.IGNORECASE)

# Well-formed Roman numeral of two letters or more: the strict form rejects by
# itself the Pāli fragments that resemble it (`icc`, `vivicc`, `divi`).
_ROMAN_NUMERAL = re.compile(r'(?<![^\W\d_])(?=[ivxlcdm]{2,})m*(?:cm|cd|d?c*)'
                     r'(?:xc|xl|l?x*)(?:ix|iv|v?i*)(?![^\W\d_])', re.IGNORECASE)

# The formula with which the commentary glosses its lemma: «X ti attho».
_COMMENT = re.compile(r'\bti\s+attho\b')

_TESTS = (
    ('marca de edición', _MARK),
    ('llamada pegada', _CALL),
    ('letra ajena', _FOREIGN),
    ('numeral romano', _ROMAN_NUMERAL),
    ('comentario', _COMMENT),
)


def _review_fast(text: str) -> dict:
    """`_review_by_patterns` with the patterns tried only where they can match."""
    words, mark, digit, foreign = _signals_fast.signals(text)
    if any(_ROMAN_NUMERAL.match(text, k) for k in words):
        return _review_by_patterns(text)
    out = {}
    for name, n in (('marca de edición', len(_MARK.findall(text)) if mark else 0),
                    ('llamada pegada', len(_CALL.findall(text)) if digit else 0),
                    ('letra ajena', foreign),
                    ('comentario', len(_COMMENT.findall(text)) if 'attho' in text else 0)):
        if n:
            out[name] = n
    return out


def review(text: str, edicion: str = '') -> dict:
    """What has been found, and how much of each thing. Empty = clean.

    `edicion` does not change what is searched —the five signals are corruption wherever
    they come from— and is accepted so that whoever reports can say whose
    the text is without having to remember on their own.
    """
    if not text:
        return {}
    return _review_by_patterns(text) if _signals_fast is None else _review_fast(text)


def _review_by_patterns(text: str) -> dict:
    """The reference of `review`."""
    # The Roman numeral is searched FIRST and covered: it carries `x` inside —`ccxxiii`
    # has two— and without covering it each Roman numeral also fired «letra ajena», which
    # is the same finding counted twice. A detector that counts double
    # exaggerates exactly where it is going to be believed.
    roman_numerals = len(_ROMAN_NUMERAL.findall(text))
    rest = _ROMAN_NUMERAL.sub(' ', text)
    out = {name: n for name, rx in _TESTS
           if name != 'numeral romano' and (n := len(rx.findall(rest)))}
    if roman_numerals:
        out['numeral romano'] = roman_numerals
    return out


def hay(text: str, edicion: str = '') -> bool:
    """Is it corrupt? It is `review` in one word, for whoever only wants that."""
    return bool(review(text, edicion))


#: What the PTS APPARATUS can carry besides ASCII, which is English, sigla and
#: numbers: the letters of Pāli and those of the Sanskrit the editor quotes (`ṣ ś ṛ ṝ ḹ …`),
#: Andersen–Smith's circumflex, the dagger, the quotes and the dashes.
#: Deliberately NOT in `review`: the apparatus is English, and the signal «letra
#: ajena» (`f w q x z`) would fire in every sentence. This looks at something else: a character
#: that neither Pāli, nor the quoted Sanskrit, nor English writes, which is what
#: a badly made conversion leaves (`sqÅàḥ`, `ßī̀ñere`; PLAN-caracteres-gretil.md, phase 8).
_ALLOWED_APPARATUS = frozenset('aāiīuūeoəkgṅcjñṭḍṇtdnpbmyrlvshḷṃḥṁ'
                               'ṣśṛṝḹēōḻṟṉḵṯâîûêô†§‘’“”–—…°º√')


def rare_in_apparatus(text: str) -> Counter:
    """The characters of an apparatus that are neither ASCII nor a known Pāli or Sanskrit
    letter, with their count. **It warns, it does not decide**: `√` (a root the editor quotes)
    is legitimate and a `ß` is not; the list is to be looked at against the scan."""
    return Counter(c for c in (text or '')
                   if ord(c) > 127 and c.lower() not in _ALLOWED_APPARATUS and not c.isspace())


def count(texts, edicion: str = '') -> Counter:
    """The same over many texts, added up. To measure a whole corpus."""
    total = Counter()
    for t in texts:
        total.update(review(t, edicion))
    return total


# ---------------------------------------------------------------- register
# What the modules have seen go by. It accumulates because a corrupt text does not
# stop anything —this warns, it does not decide— and without a register the warning would be lost at the
# moment it is given. It is the same treatment the apparatus headnote gives to
# what it prunes: removing it from the road is not hiding it.
_SEEN = Counter()
_TEXTS = Counter()


def declare(text: str, edicion: str) -> dict:
    """**What a module calls just before delivering its text.**

    It goes where the text is PRODUCED and not where it is read: checking costs about 130 µs and
    reading an already built page costs one, so putting it on every access
    would multiply the price of looking by a hundred. Put at construction, it is paid
    once and paid together with the normalisation, which costs more than it.

    It returns what was found in case the caller wants to look at it, and records it so that
    `informe()` can say it later.
    """
    hallado = review(text, edicion)
    if hallado:
        _TEXTS[edicion] += 1
        for name, n in hallado.items():
            _SEEN[(edicion, name)] += n
    return hallado


def informe() -> dict:
    """What has been seen going by, by edition and by signal."""
    out = {}
    for (edition, name), n in sorted(_SEEN.items()):
        out.setdefault(edition, {})[name] = n
    for edition in out:
        out[edition]['textos con algo'] = _TEXTS[edition]
    return out


def forget() -> None:
    """Empties the register. Used by the tests, which need to start from zero."""
    _SEEN.clear()
    _TEXTS.clear()
