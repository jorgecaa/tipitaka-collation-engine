# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""What is not the text of the PTS, taken out: the critical apparatus, its calls and the running head.

GRETIL marks the three, but not always in the same way, and `gretil.part` knows one way of each
(measured over the 15,957 pages, 2026-12-25):

    apparatus    `<span class="red">-----…` closes the page. 13 blocks carry blanks or a line break
                 before the rule (Nidd II 12 times, Vin V 226): they stayed in the text
    call         `<span class="red"><sup>5</sup></span>`. Another 1,043 have no `<sup>` (`Naḷerupuci-
                 mandamūle<span class="red">1</span>`: Vin III–IV, SN I, II, IV) or are a sign
                 (`*`, `*<sup>5</sup>`, `&1`: Yam, Khp, Vv, Pv, Cp)
    running head `<i>…</i>`, first line of the page. One stands inside the page before (`<i>36   Pārāyana-
                 vagga.</i>`, Nidd II 35), whose own page mark GRETIL lacks

Two steps, and what is taken out is returned, never lost:

- `canonical(html)`, over GRETIL's file: every apparatus and every call written the one way `gretil.part`
  reads. **Only what GRETIL itself prints in red** is touched, and in red a word is text (`<span
  class="red">yo</span> anādariyaṃ`, Vin IV 200): it stays.
- `strip(page, calls)`, over the page already without its apparatus: the signs of the notes printed as
  characters, the calls of the pages where they are bare digits, the rules and rows of asterisks, and the
  labels GRETIL adds to the verses of the Jātaka and, three times, of the Dhammapada (`Dhp_1`).

**The dagger is a call, not a corruption**: `† kathañ ca siyā: †` is explained at the foot, «† to † Bai
omit» (seen on the scans of Sn 142 and Yam I 194), as `*ye vajanti*` is. Except in MN I (Trenckner),
which has no notes at the foot and prints one, alone, before a word it does not understand (`†vabbhācitam`,
p. 172): that one stays, for `pts_corruption`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.pts_strip')

import re
from typing import NamedTuple

#: volumes where the dagger is the editor's mark of a corrupt word
CRUX_VOLUMES = ('MN I',)

_RED = re.compile(r'<(span class="red"|REDLINE)>(.*?)</(?:span|REDLINE)>', re.S)
_SUP = re.compile(r'</?sup>', re.I)
#: what a call can be: numbers and the signs of the notes
_LABEL = re.compile(r'[\s\d*†‡&]*[\d*†‡][\s\d*†‡&]*\Z')
#: the blanks GRETIL puts before the rule of the apparatus
_BEFORE_RULE = re.compile(r'(?:\s|<BR>|&nbsp;)+(?=-{10,}<BR>)')
_HEAD_INSIDE = re.compile(r'<i>\s*(?:\d+\s{3,}[^<\n]*|[^<\n]*\s{3,}\d+)\s*</i>(?=<BR>)')


def canonical(html: str) -> str:
    """GRETIL's HTML with its apparatus and its calls written the way `gretil.part` reads them."""
    def red(m):
        body = m.group(2)
        ruled = _BEFORE_RULE.match(body)
        if ruled:
            return f'<span class="red">{body[ruled.end():]}</span>'
        if len(body) > 40 or '<BR>' in body:
            return m.group(0)
        label = _SUP.sub('', body)
        if _LABEL.match(label):
            return f'<span class="red"><sup>{label.strip()}</sup></span>'
        return m.group(0)
    return _RED.sub(red, html)


def heads_inside(html: str) -> tuple:
    """`(html, heads)`: the body of a page without the running head of another, printed inside it."""
    heads = tuple(' '.join(re.sub(r'</?i>', '', m.group(0)).split())
                  for m in _HEAD_INSIDE.finditer(html))
    return (_HEAD_INSIDE.sub('', html) if heads else html), heads


class Stripped(NamedTuple):
    text: str               # the body, with its lines where they were
    removed: tuple          # `(kind, what)`, in the order of the kinds below


#: a line that is only a rule or an ornament: left empty, so that no line changes its place
_RULE = re.compile(r'(?m)^[ \t\xa0]*(?:-{10,}|_{5,}|\*{5,})[ \t\xa0]*$')
_SIGN = re.compile(r'\{(?:dbl)?cross\}\d*|[†‡]\d*|\*')
_CRUX = re.compile(r'\{cross\}|†')
_DIGITS = re.compile(r'(?<=[^\W\d_])\d+|(?<=\})\d+')
_DHP_LABEL = re.compile(r'Dhp_\*?\d*')
_JA_LABEL = re.compile(r'\|?\|?[ \t]*Ja(?:Ni)?_[^\s:|]*(?:[ \t]*:\d+[a-z]*)?:?')
#: letters with the sign of a note among them: `vi*vekābhiratā`, `sahassā*ni*imā`
_SIGNED = re.compile(r'[^\W\d_]+(?:(?:\*|[†‡]|\{(?:dbl)?cross\})[^\W\d_]+)+')
#: **Where the asterisk of the Apadāna stands for the blank between two words**, among the 466 it sets between
#: letters (no other volume has any, the Jātaka included). Everywhere else it is inside a word, or a compound.
#: A list and not a rule: what tells `guttadvāre*susaṃvuto` from `yasa*ppattā` is the grammar, and neither
#: `guttadvāre` nor its compound is printed elsewhere in the PTS (measured, 2026-12-25). All were
#: seen on the scans: on pp. 137, 274, 345, 514, 569, 596 and 598 the book prints the blank and GRETIL lost it;
#: on pp. 26, 38, 45, 46 and 241 it does not, and the grammar tells two words. `sattati*cakkavattīnaṃ` (p. 526)
#: is not here: the line above prints `asītidevarājānaṃ` as one word.
_TWO_WORDS = frozenset((
    ('dhīrā', 'parivārenti'),            # p. 26
    ('buddho', 'dhammaṃ'),               # 38
    ('guttadvāre', 'susaṃvuto'),         # 45
    ('sadānavā', 'sarakkhasā'),          # 46
    ('kappe', 'yaṃ'),                    # 137
    ('pakkosāpiya', 'tassāhaṃ'),         # 241
    ('ham', 'arahattam'),                # 274
    ('nāmena', 'satthā'),                # 345
    ('gharato', 'nikkhamitvāna'),        # 514
    ('te', 'sabbe'),                     # 569
    ('sahassāni', 'imā'),                # 596
    ('ca', 'māpetvā'),                   # 598
))


def _two_words(m) -> str:
    """The signed run `m`, with a blank after the sign that stands between two words."""
    run = m.group(0)
    for s in _SIGN.finditer(run):
        a, b = _SIGN.sub('', run[:s.start()]), _SIGN.sub('', run[s.end():])
        if (a.lower(), b.lower()) in _TWO_WORDS:
            return run[:s.end()] + ' ' + run[s.end():]
    return run


def strip(text: str, volume: str = '') -> Stripped:
    """The body of a page without the signs of its notes. Taken out of the middle of a word, the word is
    whole again (`ṭha*petvā`, `samāga*tānaṃ`); between two words (`_TWO_WORDS`) a blank is left."""
    removed = []

    def out(kind, rx, t, by=''):
        found = [m.group(0).strip() for m in rx.finditer(t)]
        removed.extend((kind, x) for x in found)
        return rx.sub(by, t) if found else t
    if not text:
        return Stripped('', ())
    text = out('raya', _RULE, text)
    if volume.startswith('Ja '):
        text = out('rótulo de GRETIL', _JA_LABEL, text)
    elif volume == 'Dhp':
        text = out('rótulo de GRETIL', _DHP_LABEL, text)
    if volume == 'Ap':
        text = _SIGNED.sub(_two_words, text)
    if volume in CRUX_VOLUMES:
        text = _CRUX.sub('†', text)
        text = out('llamada', re.compile(r'\*'), text)
    else:
        text = out('llamada', _SIGN, text)
    text = out('llamada', _DIGITS, text)
    return Stripped(text, tuple(removed))
