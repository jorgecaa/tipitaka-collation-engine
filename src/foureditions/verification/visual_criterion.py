#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
r"""Criterion (a): the reading of an edition that differs from the other four
only by a pair of glyphs that look alike, in that edition's script.

**The pairs are not phonetic**: they are symbols that look alike and that a
copyist can confuse. Romanisation only names those symbols: there is
a one-to-one correspondence between the letters of the Pāli alphabet and the signs of
the script, and so the pair can be checked in the romanised text. The
set of pairs is the one Jorge gave on 2026-10-18 and **it is closed**: it is not
extended with the pairs one would like, and it is not moved to the Sinhalese script
to "see better" —the glyph is consulted when there is doubt about a specific pair, not
to process the corpus—.

Requirements, all at once:
- **4-1**: only one of the five main editions (VRI, PTS, Thai,
  BJT, Ms) disagrees and the other four agree. If the site is not 4-1, the
  reading is left alone.
- The odd edition is the **VRI** (Burmese) or the **BJT** (Sinhalese): they are the two
  scripts of the criterion. The PTS, the Thai and the Ms do not enter.
- **Only readings**: neither omissions, nor additions, nor `inserts …pe…`, nor the critical
  apparatus of any edition. The apparatus are not evidence.
- The difference is **a single word** of the same word count, and inside
  that word **a single replacement** of a pair of the set.
- Neither particles nor one-syllable words: the criterion runs from two syllables.

The module does not decide: it says whether a specific difference falls under the criterion and with
which pair. `colacionada._confusion_visual` is what applies it to the XML's notes.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.visual_criterion')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import difflib
import re

from foureditions.alignment import pali_norm as pn
from foureditions.alignment.collate import canonical_sandhi

#: The five main editions, in the order they are read.
EDITIONS = ('Be', 'Ee', 'Se', 'Ce', 'Ms')       # VRI, PTS, Thai, BJT, Ms

#: The script to look at in each odd edition, by its manuscript BACKGROUND
#: (Jorge, 2026-10-18): the BJT is Sinhalese; the PTS uses Sinhalese manuscripts
#: mainly and some Burmese, so it is looked at with the Burmese set, which
#: includes the Sinhalese; the Thai has greater Burmese influence. The VRI is
#: Burmese but it is the collation's base; the Mahāsaṅgīti is reviewed and curated and does not
#: enter.
HYPHEN = {'Be': 'birmán', 'Ee': 'birmán', 'Se': 'birmán', 'Ce': 'cingalés'}
NAME = {'Be': 'VRI (birmana)', 'Ee': 'PTS (cingalesa/birmana)',
          'Se': 'tailandesa (birmana)', 'Ce': 'BJT (cingalesa)'}

#: The pairs Jorge gave, in the form they look in romanisation.
#: (`ñña`/`ñā` is split into the pair `ñ`/`ā`; the comparison is by the piece that
#: changes, not by the whole syllable.)
BASE = [('t', 'h'), ('p', 'v'), ('t', 'th'), ('dh', 'c'), ('b', 'p'),
        ('m', 'dh'), ('s', 'h'), ('ñ', 'ā'), ('ññ', 'ñ'), ('c', 'v')]
BURMESE = BASE + [('k', 't')]
SINHALA = BASE
PAIRS: dict = {}
for _name, _listing in (('birmán', BURMESE), ('cingalés', SINHALA)):
    for _a, _b in _listing:
        PAIRS.setdefault(frozenset((_a, _b)), set()).add(_name)

#: The criterion does not run for particles nor for one-syllable words.
PARTICLES = {
    'ca', 'va', 'eva', 'pi', 'hi', 'tu', 'na', 'no', 'mā', 'iti', 'pana', 'kho',
    'api', 'ce', 'sace', 'yadi', 'tadā', 'tveva', 'yeva', 'vā', 'āma', 'alaṃ',
    'tasmā', 'tato', 'tatra', 'idha', 'ettha', 'kathaṃ', 'kiṃ', 'ayaṃ', 'idaṃ',
    'etaṃ', 'eta',
}


def syllables(t: str) -> int:
    """Syllables by the written vowels: `suvindhara` 4, `te` 1."""
    return len(re.findall(r'[aāiīuūeo]', t.lower()))


def canon(t: str) -> str:
    """The collation form: normalised and with canonical sandhi."""
    return canonical_sandhi(pn.normalize(t or '', 'vri'))


def valid(a: str, b: str) -> bool:
    """Is the difference between words (not particles) of two syllables or more?"""
    A, B = a.split(), b.split()
    if len(A) != len(B):
        return False
    for x, y in zip(A, B):
        if canon(x) == canon(y):
            continue
        if x.lower() in PARTICLES or y.lower() in PARTICLES:
            return False
        if syllables(x) < 2 or syllables(y) < 2:
            return False
    return True


def visual_pair(a: str, b: str, multi: bool = False):
    """`(odd pieces, consensus pieces, script(s), odd word,
    consensus word)` if the difference is explained by pairs of the set;
    `None` if not.

    Requires the same word count and a single different word. With
    `multi=False` (the usual) it requires **a single** `replace`: one pair of glyphs.
    With `multi=True` it admits **several**, but all have to be pairs of the
    set: a word with two visual confusions is also explained by
    the script. A pair that is in both scripts counts in both."""
    if not a or not b:
        return None
    if a.lower() in PARTICLES or b.lower() in PARTICLES:
        return None
    if syllables(a) < 2 or syllables(b) < 2:
        return None
    A, B = a.split(), b.split()
    if len(A) != len(B):
        return None
    distintos = [(x, y) for x, y in zip(A, B) if canon(x) != canon(y)]
    if len(distintos) != 1:
        return None
    x, y = distintos[0]
    ops = [o for o in difflib.SequenceMatcher(None, x, y).get_opcodes()
           if o[0] != 'equal']
    if not ops or (not multi and len(ops) != 1):
        return None
    pairs, scripts = [], set()
    for tag, i1, i2, j1, j2 in ops:
        if tag != 'replace':
            return None
        sa, sb = x[i1:i2], y[j1:j2]
        if not sa or not sb:
            return None
        suyos = PAIRS.get(frozenset((sa, sb)))
        if not suyos:               # all the changes have to be from the set
            return None
        pairs.append((sa, sb))
        scripts |= suyos
    return ('+'.join(a for a, _ in pairs), '+'.join(b for _, b in pairs),
            '+'.join(sorted(scripts)), x, y)


def descarta(base: str, reading: str, edicion: str, multi: bool = False):
    """The `visual_pair` if `edicion`'s reading falls under the criterion and its
    script is among those of the pair; `None` if not.

    `edicion` is the siglum of the odd edition (`Be`, `Ee`, `Se` or `Ce`). The VRI
    is the collation's base: its reading is not "discarded" in a note —it is in the
    lemma—, so in practice the XML applies the criterion to the others; the
    module accepts them and does not decide on its own which is the base."""
    if edicion not in HYPHEN or not valid(base, reading):
        return None
    p = visual_pair(base, reading, multi=multi)
    if not p or HYPHEN[edicion] not in p[2].split('+'):
        return None
    return p

