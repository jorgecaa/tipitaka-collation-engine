# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The PTS of the Yamaka and of the Cūḷaniddesa, collated apart (docs/PLAN-patthana.md, phase 6).

The two books print less than the work, and the general engine took what they leave out for omissions.
Here, as in the Paṭṭhāna, what is set against what is worked out once (`ee_apart_build`, whose result is
`data/units/ee-aparte.json`), and this module only reads it:

    Yamaka        (Rhys Davids, 1911–1913) most questions stand once and are then left out, with or without
                  `…pe…` or a note in English; the words are cut short (`Y. v. p. y. t. r.kh. uppajj.`).
                  Each paragraph of the base goes with the words of the PTS that answer to it, or with none.
    Cūḷaniddesa   (Stede, 1918) the root verses and an index of words, without the commentary. Each root
                  verse of the base goes with the verse of the PTS; nothing is said of anything else.

- a word cut short is a reading of nothing, nor agrees: it is the word it begins, abbreviated, and has no
  note of its own;
- a paragraph the PTS does not print is never an omission: `abbr.` where it has its mark, and otherwise
  the edition does not reach there;
- in a paragraph that it prints, words missing are an omission, up to `OMITTED`; more are a sentence of
  the scheme;
- the two columns of the Mūlayamaka (pp. 3-13) are read by the first: the second only says «as opposite».
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.ee_apart')

import collections
import functools
import hashlib
import json
import os
import re
from typing import NamedTuple

from foureditions.alignment import patthana_align as pa
from foureditions.alignment import patthana_milestones as pm
from foureditions.config.runtime import workspace_root

PATH = os.path.join(workspace_root(), 'data', 'units', 'ee-aparte.json')
MARK = '…pe…'
EDITION = 'pts-aparte'       # for `patthana_align.prepare`: not the base, and not the Paṭṭhāna's PTS
#: unit → volume, first page and last: each yamaka begins a page
PAGES = {'Yam I.1': ('Yam I', 1, 13), 'Yam I.2': ('Yam I', 14, 51), 'Yam I.3': ('Yam I', 52, 164),
         'Yam I.4': ('Yam I', 165, 172), 'Yam I.5': ('Yam I', 173, 228), 'Yam I.6': ('Yam I', 229, 267),
         'Yam I.7': ('Yam I', 268, 378), 'Yam II.1': ('Yam II', 1, 21), 'Yam II.3': ('Yam II', 22, 60),
         'Yam II.5': ('Yam II', 61, 215)}
NIDDESA = ('Nidd II', 1, 72)
COLUMNS = ('Yam I', 3, 13)   # where there are two columns, and the second question is set in
SET_IN = 10
OMITTED = 6                  # words missing, at most, for an omission
USUAL = 20                   # times a word is printed with its stop to be one cut short without it (`paṭi ca`)
SECTION = 24                 # cells aligned again together by the route `orden`
ALIKE = 0.8                  # how like the rest of the paragraph must be for the route `sitio`

_LETTERS = 'a-zāīūṃṁñṅṇṭḍḷ'
_ABBREVIATED = re.compile(r'\.[\d*\])}]*[,;:?]*$')
#: GRETIL has `.n` for `ṇ`, and so `cṇa` where the book has `c.na`, and `kusḍh.` for `kus.dh.`
_NOT_A_DOT = re.compile(r'(?<=[ckgjtdpbsh])[ṇḍṭḷ]')
_NO_WORD = re.compile(r'[bcdghjklpsvyḍṭḷ]$|^[^aeiouāīū]{1,2}$')      # no Pāli word ends so
_LABEL = re.compile(r'\(?(?:i{1,3}|iv|vi{1,3}|ix|x)\.\)?|[a-h]:|\(?[a-z0-9]{1,2}\)|\([a-z]\)\W*')
_ELSEWHERE = re.compile(r'yath[āa]|vibhatt|bandhi|vitthār|kātabb|paripuṇṇa|ubhato|sadis')
_DOTS = re.compile(r'(?:\.\s*){2,}(?:,?\s*pe\W{0,2}\d*\s*(?:\.\s*){2,})?|\.\s*pe\d*\s*\.(?=\s|$)')


#: `avijj-yena`, `mān-yena`, `paṭi-yena`
_CONTRACTED = re.compile(r'\w-(?:yena|yassa|yaṃ|yo|yā)\W*$|[^\Waeiouāīūṃ]-[a-zñ]\w+\W*$')


#: `{cross}` for the book's dagger; `= V,18.14(=1137):`, where else the verse is
_BY_THE_COPYIST = re.compile(r'\{(?:dbl)?cross\}|=?\s*\bV\s*,\s*\d+\.\d+\s*(?:\(=\s*\d+\))?\s*:?')
#: `Rūpa-arūpa-dhātuyā` and `rūpa-arūpadhātuyā`, for `rūpadhātuyā arūpadhātuyā`
_TWO_IN_ONE = re.compile(r'(\brūp)[aā]-\s*(arūp)[aā]-?(dhātu\w*)', re.I)


#: `t.t.`, for `t. t.`; `v.p.`, for `v. p.`
_TWO_CUTS = re.compile(r'(?<!\S)([tvy])\.([tpy])\.')
#: `1. cakkhudhātu.      6. rūpadhātu.`: a list in two columns, each read down
_LISTED = re.compile(r'\s*(\d+)\. (\S+)(?:\s{2,}(\d+)\. (\S+))?\s*')


def _by_number(lines: list) -> list:
    """The lines of a page with its numbered lists in their order."""
    out, run = [], []
    for line in [*lines, '']:
        m = _LISTED.fullmatch(line)
        if m:
            run += [(int(m[k]), f' {m[k]}. {m[k + 1]}') for k in (1, 3) if m[k]]
            continue
        out += [x for _, x in sorted(run)]
        run = []
        out.append(line)
    return out[:-1]


def _marked(line: str) -> str:
    """A line with its dots as `MARK`; the stop of a word cut short before them (`vici. . . .`) stays."""
    line = _TWO_CUTS.sub(r'\1. \2.', _BY_THE_COPYIST.sub(' ', re.sub(r'<[^>]*>\.?', ' ', line)))
    return _DOTS.sub(f' {MARK} ', re.sub(r'(\w\.\d*)\s+(?=\.(?:\s|\.|$))', r'\1 ¤', line)
                     ).replace('¤', ' ')


class Item(NamedTuple):
    """A word of the PTS, a word cut short, or a mark."""
    word: str            # as it is collated; of one cut short, its letters
    page: str            # `Yam I 20`
    number: int          # its place among the words of the page, from 1
    end: str             # page and place of its last piece, where it is divided
    end_number: int
    kind: str            # '', 'cut' or 'mark'
    first: bool          # whether it begins a sentence
    shape: str = ''      # of a word cut short, what the whole one looks like
    elided: bool = False # printed with an apostrophe between it and the next (`ten' attamano`)


# ─────────────────────────────────────────────── the page
def _tokens(volume: str, first: int, last: int) -> list:
    """`(token as printed, page, number)` in order, with the marks as `MARK`."""
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import gretil
    pages, out = gretil.paginas(volume), []
    for n in range(first, last + 1):
        if n not in pages:
            continue
        number, ref = 0, f'{volume} {n}'
        for line in _by_number(pages[n].texto.replace('\xa0', ' ').split('\n')):
            if volume == COLUMNS[0] and COLUMNS[1] <= n <= COLUMNS[2]:
                if line.startswith(' ' * SET_IN) and '|' not in line and not re.search(r'[A-ZĀĪŪṂṆṬḌḶÑṄ]{4}', line):
                    out.append((MARK, ref, number))
                    continue
                line = line.split('|')[0]
            for token in _marked(_TWO_IN_ONE.sub(r'\1a\3 \2a\3', line)).split():
                if token == MARK:
                    out.append((MARK, ref, number))
                    continue
                token = _NOT_A_DOT.sub(lambda m: '.' + pm.fold(m[0]), token)
                said = pn.normalize(token, 'pts').split()
                number += sum(bool(re.search(f'[{_LETTERS}]', w)) for w in said)
                out.append((token, ref, number))
    return out


def _his(tokens: list) -> set:
    """The places of what is the editor's: his English, and what sends the reader elsewhere."""
    from foureditions.alignment import patthana_pts as pp
    plain = [re.sub(r'\W', '', t).lower() for t, _, _ in tokens]
    out = pp._english(['so°' if w == 'so' else t.lower() for (t, _, _), w in zip(tokens, plain)])
    # `No.` is an answer, and `so` a word, but among his
    out = {k for k in out if plain[k] not in ('so', *pp._BOTH) or k - 1 in out and k + 1 in out}
    open_ = None
    for k, (t, _, _) in enumerate(tokens):
        if '(' in t and not _LABEL.fullmatch(t) and open_ is None:
            open_ = k
        if open_ is not None and (')' in t or k - open_ > pp.LONGEST):
            if ')' in t and any(_ELSEWHERE.search(w) for w in plain[open_:k + 1]):
                out.update(range(open_, k + 1))
            open_ = None
    return out


def _shape(token: str) -> str:
    """What the word printed `r.kh.`, `k.-mūlena` or `°manind.` looks like, without spelling."""
    whole = not _ABBREVIATED.search(token)
    parts = [pm.fold(p) for p in re.split(r'[.\-–]+', re.sub(r'[^\w.\-–]', '', token.lower())) if p]
    parts = [re.sub(r'\d', '', p) for p in parts]
    return ('.*' if token[:1] in '°º' else '') + '.*'.join(p for p in parts if p) + ('' if whole else '.*')


@functools.lru_cache(maxsize=None)
def read(volume: str, first: int, last: int) -> tuple:
    """The words of those pages, as `Item`s."""
    from foureditions.alignment import pali_norm as pn
    joined: list = []                        # words divided between lines
    for token, page, number in _tokens(volume, first, last):
        if joined and token != MARK and joined[-1][5] and re.match(rf"[{_LETTERS}'’]", token):
            t, p, n, *_ = joined[-1]
            joined[-1] = [t[:-1] + ('-' if t[-2:-1] == '.' else '') + token, p, n, page, number, token[-1:] == '-']
        else:
            joined.append([token, page, number, page, number, bool(re.search(r'[\w.]-$', token))])
    tokens = [(t[0], t[1], t[2]) for t in joined]
    his = _his(tokens)
    # what is printed with a stop before a small letter is an abbreviation wherever it stands
    short = collections.Counter(re.sub(r'\W', '', t).lower() for (t, _, _), (u, _, _) in zip(tokens, tokens[1:])
             if re.search(r'\w\.[\d*\])}]*$', t) and re.match(rf'["\'*{{]*[{_LETTERS}]', u) or re.search(r'\w\.[\d*]*[,;]$', t))
    out, starts = [], True
    for k, (token, page, number, end, end_number, _) in enumerate(joined):
        after = tokens[k + 1][0] if k + 1 < len(tokens) else ''
        ends = bool(re.search(r'[?.!]\W*\d*\W*$', token))
        if token == MARK or k in his:
            if not (out and out[-1].kind == 'mark'):
                out.append(Item(MARK, page, max(1, number), end, max(1, end_number), 'mark', starts))
            starts = starts or ends
            continue
        if _LABEL.fullmatch(token) or not re.search(r'[^\W\d_]', token):
            starts = starts or ends
            continue
        bare = re.sub(r'\W', '', token).lower()
        plain = re.sub(r'(?<=\D)\d+(?=\W*$)', '', token)
        cut = bool(re.search(r'\w\.-?\w', plain)) or token[:1] in '°º' or bool(re.search(r'[°º]\W*$', plain)) \
            or bool(re.search(r'\w-[,;.?]*$', plain)) or bool(_CONTRACTED.search(plain)) \
            or short[bare] >= USUAL or bool(_NO_WORD.search(bare)) and not re.search(r"['’]$", token) or _ABBREVIATED.search(plain) and (
                bool(re.search(r'[^aiueoāīūṃnmt.\W]\.\W*$', plain.lower())) or len(re.sub(r'\W', '', plain)) < 3
                or bool(re.match(rf'["\'*{{]*[{_LETTERS}]', after)) or bool(re.search(r'\.[*\])}]*[,;]$', plain))
                or bare in short and len(bare) < 6)
        capital = token.lstrip('"\'‘“[{(*')[:1].isupper()
        said = pn.normalize(plain, 'pts').split()
        said = [w for w in said if re.search(f'[{_LETTERS}]', w)]
        if not said:
            continue
        if cut:
            letters = ''.join(re.findall(f'[{_LETTERS}]', ''.join(said)))
            shape = _shape(re.sub(r'[°º]\W*$|-\W*$', '.', plain))
            out.append(Item(letters, page, number, end, end_number, 'cut', starts or capital, shape))
        else:
            for j, w in enumerate(said):
                back = len(said) - 1 - j
                out.append(Item(w, page, max(1, number - back), end, max(1, end_number - back), '',
                                not j and (starts or capital), '', not back and _elided(token, after)))
        starts = ends and not cut
    return tuple(out)


def _elided(token: str, after: str) -> bool:
    return bool(re.search(r"\w['’]$", token) or re.match(r"['’]\w", after))


def verses() -> list:
    """The root verses of the PTS's Cūḷaniddesa: `(number, items)`."""
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import gretil
    volume, first, last = NIDDESA
    pages, out, own = gretil.paginas(volume), [], None
    for n in range(first, last + 1):
        if n not in pages:                   # GRETIL has no p. 36
            continue
        number, page, seen, blank = 0, f'{volume} {n}', False, False
        for line in pages[n].texto.replace('\xa0', ' ').split('\n'):
            m = re.match(r'\s*\(=\s*(\d+)[^)]*\):?', line)
            if m:
                own = (m[1], [])
                out.append(own)
            elif own and own[1] and not line.strip():
                blank = True                 # after the verse, the index of its words; or a new page
            elif own and own[1] and (blank and (seen or not line.startswith(' ' * SET_IN))
                                     or re.search(r'[A-ZĀĪŪṂṆṬḌḶÑṄ]{4}', line)):
                own = None
            blank = blank and not line.strip()
            seen = seen or bool(line.strip())
            text = line[m.end():] if m else line
            if m:
                number += len(pn.normalize(line[:m.end()], 'pts').split())
            tokens = _marked(text).split()
            for token, after in zip(tokens, [*tokens[1:], '']):
                if token == MARK:
                    if own:
                        own[1].append(Item(MARK, page, max(1, number), page, max(1, number), 'mark', False))
                    continue
                said = [w for w in pn.normalize(re.sub(r'(?<=\D)\d+(?=\W*$)', '', token), 'pts').split()
                        if re.search(f'[{_LETTERS}]', w)]
                for j, w in enumerate(said, 1):
                    number += 1
                    if own:
                        own[1].append(Item(w, page, number, page, number, '', False, '',
                                           j == len(said) and _elided(token, after)))
    return [(n, _without_quote(v)) for n, v in out if v]


QUOTED = 'ti'           # the shape of the word after which that `ti` stood


def _without_quote(verse: list) -> list:
    """A verse without the `ti` that ends it: the book prints each as a quotation."""
    words_ = [x for x in verse if x.kind != 'mark']
    if len(words_) > 1 and words_[-1].word.strip('".?,;\'’”') == 'ti':
        return [x._replace(shape=QUOTED) if x is words_[-2] else x for x in verse if x is not words_[-1]]
    return verse


def items(unit: str) -> tuple:
    if unit in PAGES:
        return read(*PAGES[unit])
    return tuple(x for _, v in verses() for x in v)


# ─────────────────────────────────────────────── word against word
def _worth(word: str, item: Item) -> float:
    """How much a word of the base, without spelling, is that of the PTS; under 0, it is not."""
    if item.kind == 'mark':
        return -9.0
    if item.kind == 'cut':
        if not re.fullmatch(item.shape, word):
            return -9.0
        return 0.45 + 0.5 * min(1.0, len(re.sub(r'\W', '', item.shape)) / max(1, len(word)))
    said = pm.fold(item.word)
    if said == word:
        return 1.0
    like = pa._likeness(word, said)
    return 0.6 * like if like >= 0.7 else -9.0


def undivided(base: list, its: list) -> list:
    """The items, with those that an apostrophe divides (`N' atthi`) in one where the base has the word
    whole; in the place of the second stays an empty mark."""
    if not any(x.elided for x in its):
        return list(its)
    there, out = {pm.fold(w) for w in base}, list(its)
    for j, x in enumerate(its[:-1]):
        y = its[j + 1]
        if out[j].elided and not y.kind and pm.fold(out[j].word + y.word) in there:
            out[j] = x._replace(word=out[j].word + y.word, end=y.end, end_number=y.end_number, elided=False)
            out[j + 1] = y._replace(word='', kind='mark', first=False, elided=False)
        elif out[j].elided and x.word == 'n' and 'na' in there:       # `n' aññātāvind.`, for `na`
            out[j] = x._replace(word='na', elided=False)
    return out


def pairs(base: list, its: list) -> list:
    """`[(word of the base, item)]` in order: the alignment worth most. Words that only the base has cost
    little together: the PTS leaves out whole paragraphs."""
    import numpy as np
    if not base or not its:
        return []
    folded = [pm.fold(w) for w in base]
    kinds = {w: k for k, w in enumerate(dict.fromkeys(folded))}
    column = np.array([kinds[w] for w in folded])
    n = len(base)
    worth: dict = {}
    open_b, more_b, open_t, more_t = 0.7, 0.004, 0.5, 0.15
    rise = np.arange(n + 1, dtype=np.float64) * more_b
    best = -open_b - rise
    best[0] = 0.0
    alone = np.full(n + 1, -1e9)             # the item has no pair
    came = np.zeros((len(its) + 1, n + 1), dtype=np.uint8)
    came[0, 1:], came[0, 0] = 1, 4       # 4: a gap of the base that ends later begins here at best
    for j, x in enumerate(its, 1):
        key = (x.word, x.kind, x.shape)
        if key not in worth:
            worth[key] = np.array([_worth(w, x) for w in kinds])
        free = 0.0 if x.kind == 'mark' else 1.0
        alone = np.maximum(alone - more_t * free, best - open_t * free)
        pair = np.full(n + 1, -1e9)
        pair[1:] = best[:-1] + worth[key][column]
        here = np.maximum(pair, alone)
        run = np.maximum.accumulate(here + rise)
        skip = np.full(n + 1, -1e9)
        skip[1:] = run[:-1] - rise[1:] - (open_b if x.kind != 'mark' else 0.1)
        came[j] = np.where(skip > here, 1, np.where(pair >= alone, 0, 2)) + 4 * (here + rise >= run)
        best = np.maximum(here, skip)
    out, i, j = [], n, len(its)
    while i > 0 and j > 0:
        c = came[j, i] & 3
        if c == 0:
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif c == 1:
            i -= 1
            while i and not came[j, i] & 4:
                i -= 1
            if j and came[j, i] & 3 == 1:    # it begins at a word with its pair, or at an item without it
                break
        else:
            j -= 1
    return out[::-1]


def words(base: list, its: list) -> tuple:
    """`(words, which are cut short)`: the items as the aligner reads them. One cut short is given as the
    word of the base it goes with, and so is no difference; without one, with the sign of its cut."""
    its = undivided(base, its)
    with_ = {j: i for i, j in pairs(base, its)} if any(x.kind == 'cut' for x in its) else {}
    out, short = [], set()
    there = set(base) if any(x.shape == QUOTED for x in its) else set()
    for j, x in enumerate(its):
        if x.shape == QUOTED and x.kind != 'cut':        # `brūmī" ti`, for `brūmi`
            plain = x.word.strip('".?,;\'’”')
            brief = plain[:-1] + {'ā': 'a', 'ī': 'i', 'ū': 'u'}.get(plain[-1:], plain[-1:])
            if plain not in there and (brief in there or plain + 'ti' in there):
                out.append(brief if brief in there else plain + 'ti')
                continue
        if x.kind != 'cut':
            out.append(x.word)
            continue
        short.add(j)
        if j not in with_:
            out.append(x.word + '°')
            continue
        whole, after = base[with_[j]], its[j + 1].word.strip('?,.;:') if j + 1 < len(its) and not its[j + 1].kind else ''
        # `r.kh. ca` for `rūpakkhandhañca`, `uppaj. ti` for `uppajjatīti`
        if after in ('ca', 'ti', 'pi', 'va', 'yeva') and whole.endswith(after) and len(whole) > len(after) + 2:
            whole = whole[:-len(after)]
        out.append(whole)
    return out, frozenset(short)


# ─────────────────────────────────────────────── what goes with what
class ApartError(Exception):
    """What was worked out does not belong to the texts on disk."""


@functools.lru_cache(maxsize=1)
def load() -> dict:
    with open(PATH, encoding='utf-8') as fh:
        return json.load(fh)


def has(unit: str) -> bool:
    try:
        return unit in load()['unidades']
    except OSError:
        return False


def sha(parts) -> str:
    return hashlib.sha256(' '.join(parts).encode()).hexdigest()[:20]


def cells(unit: str, base: list) -> tuple:
    """`(cells, items)`: `[first, end, first, end]` of the words of the base and of the items, and
    `[first, end, code]` of those of the base that the PTS does not print."""
    own, its = load()['unidades'][unit], items(unit)
    if own['base'] != sha(base) or own['pts'] != sha(x.word for x in its):
        raise ApartError(f'{unit}: los tramos de la PTS no corresponden a estos textos; '
                         'hay que rehacerlos (ee_apart_build) y revisarlos')
    return own['tramos'], its


class Place:
    """Several cells, ready to ask about their notes: `patthana_verify.Place`, whose formulas are the
    Paṭṭhāna's, with the paragraph in their stead."""

    def __init__(self, base: list, said: list, own: list):
        from foureditions.verification import patthana_verify as ver
        self.of = ver.Place.__new__(ver.Place)
        z = self.of
        z.b, z.t = pa.prepare(base, 'vri'), pa.prepare(said, EDITION)
        z.fb, z.ft = [pa._fold(w) for w in z.b.text], [pa._fold(w) for w in z.t.text]
        z.lines = [z._line(x) for x in (z.fb, z.ft)]
        z.cells = [(z.b.at[i], z.b.at[j], z.t.at[k], z.t.at[r]) for i, j, k, r in own]

    def sitio(self, a: int, b: int, reading: str, u: int, v: int) -> bool:
        """Whether the paragraph is the same but for the lemma; what is cut short is not compared."""
        from rapidfuzz import fuzz
        z = self.of
        cell = next((c for c in z.cells if c[0] <= a and b <= c[1]), None)
        if cell is None or b - a > (cell[1] - cell[0]) / 2:
            return False
        said = [w for k, w in enumerate(z.ft[cell[2]:cell[3]], cell[2]) if not u <= k < v]
        mine = z.fb[cell[0]:a] + z.fb[b:cell[1]]
        return len(mine) > 2 and fuzz.ratio(mine, said) >= 100 * ALIKE

    def routes(self, note, u: int, v: int) -> int:
        """How many routes reach a note; `u`, `v`: the words prepared that are its reading."""
        if note.complete:
            return 0
        claim = (note.first, note.end, note.reading, note.silence)
        return sum((self.of.letras(*claim), self.of.orden(*claim), self.sitio(note.first, note.end, note.reading, u, v)))


@functools.lru_cache(maxsize=4)
def _numbers(unit: str) -> dict:
    """The words of a unit → their numbers in the page, as the project counts them."""
    from foureditions.alignment import own_path
    pages, out = collections.defaultdict(list), {}
    for x in items(unit):
        if x.kind != 'mark' and x.word:
            pages[x.page].append(x)
    for page, its in pages.items():
        out.update(zip(its, own_path.ordinals('Ee', page, tuple(x.word for x in its))))
    return out


def of_unit(unit: str, base_text: str) -> pa.OfEdition:
    """Eᵉ over a unit, as `patthana_align.of_edition` gives an edition. `base_text`: the words that the
    engine collates."""
    co, siglum = pa._engine(), 'Ee'
    from foureditions.alignment import own_path
    base = base_text.split()
    own, its = cells(unit, base)
    numbers = _numbers(unit)
    variants, other, counts, place, levels = [], {}, {}, {}, []
    agree, quiet = co._per_word(), co._per_word()
    done = [(c, *words(base[c[0]:c[1]], its[c[2]:c[3]])) for c in own if len(c) == 4]
    for c in own:
        if len(c) == 3:
            for p in range(c[0] + 1, c[1] + 1):
                quiet[p] = {siglum: c[2]}
    for n in range(0, len(done), SECTION):
        group, mine, said, bounds = done[n:n + SECTION], [], [], []
        for (a, b, k, r), ws, _ in group:
            bounds.append((len(mine), len(mine) + b - a, len(said), len(said) + len(ws)))
            mine += base[a:b]
            said += ws
        there = Place(mine, said, bounds)
        for ((a, b, k, r), ws, short), (at, _, to, _) in zip(group, bounds):
            got = _aligned(tuple(base[a:b]), tuple(ws))
            for name, x in got.counts.items():
                counts[name] = counts.get(name, 0) + x
            dropped: dict = {}
            same: set = set()
            for note in got.notes:
                why = CUT if note.silence == 'abbr.' else \
                    _unsaid(note, base[a + note.first:a + note.end], short, b - a)
                if why:
                    if why == DIVIDED:
                        same.update(range(note.first, note.end))
                    else:
                        dropped.update(dict.fromkeys(range(note.first, note.end), 'abbr.' if why == CUT else 'fuera'))
                    counts[why] = counts.get(why, 0) + 1
                    continue
                last, lemma = a + note.end, ' '.join(base[a + note.first:a + note.end])
                here = its[k + min(note.start, len(ws) - 1)]
                end = its[k + max(note.start, note.stop - 1)] if note.reading else here
                moved = note._replace(first=note.first + at, end=note.end + at)
                u, v = there.of.t.at[to + note.start], there.of.t.at[to + note.stop]
                if not note.reading:
                    u = v = 0
                levels.append((a + note.first + 1, last, there.routes(moved, u, v)))
                cited = own_path.address((here.page, numbers.get(here)), (end.page, numbers.get(end)),
                                         'literal') if note.reading else None
                extent = {siglum: {'words': len(note.reading.split()) - (note.end - note.first), 'from': here.page,
                                   'to': end.end, **({'marks': note.marks} if note.marks else {})}} if note.complete else None
                variants.append(co.Variant(
                    last, lemma, {siglum: note.reading}, {siglum: co._measure(lemma, note.reading)},
                    page={siglum: here.page},
                    address={siglum: cited} if cited else None,
                    complete=(siglum,) if note.complete else (), partial=(siglum,) if note.marks else (),
                    extent=extent))
                if note.reading:
                    other[last, siglum] = (note.end - note.first, note.reading)
            for p, (code, at_) in enumerate(zip(got.says, got.page_of)):
                if p in same:
                    agree[a + p + 1] = {siglum: its[k + min(max(at_, 0), len(ws) - 1)].page}
                elif p in dropped or at_ in short and code == 'igual':
                    quiet[a + p + 1] = {siglum: dropped.get(p, 'abbr.')}
                elif code == 'igual':
                    agree[a + p + 1] = {siglum: its[k + at_].page}
                else:
                    quiet[a + p + 1] = {siglum: code}
    return pa.OfEdition(variants, agree, quiet, other, counts, place, sorted(levels))


@functools.lru_cache(maxsize=50_000)
def _aligned(base: tuple, said: tuple) -> pa.Collated:
    b, t = pa.prepare(list(base), 'vri'), pa.prepare(list(said), EDITION)
    path = pa._cell(b, t, (0, len(b.text), 0, len(t.text)))
    return _with_the_next(b, pa._notes(b, t, pa._printed(b, t, path, frozenset()), 'Ee', (True, True), frozenset()))


def _with_the_next(b: pa.Words, got: pa.Collated) -> pa.Collated:
    """The notes, with the words added after a lemma given to the reading of the next word where they are of
    it: `sānusayo so` and `va`, for `sānusayo` and `sveva`, are `so va` for `sveva`."""
    out, says = [], list(got.says)
    for x in got.notes:
        y = out[-1] if out else None
        if y and x.reading and y.reading and not x.complete and not y.complete and y.end == x.first:
            lemma, mine = list(b.text[y.first:y.end]), y.reading.split()
            more = mine[len(lemma):]
            own = ''.join(b.text[x.first:x.end])
            if more and mine[:len(lemma)] == lemma and x.start - y.stop == 0 and \
                    pa._likeness(own, ''.join(more) + x.reading.replace(' ', '')) > pa._likeness(own, x.reading.replace(' ', '')):
                out[-1] = x._replace(reading=' '.join([*more, x.reading]), start=y.stop - len(more))
                for p in range(y.first, y.end):
                    says[p] = 'igual'
                continue
        out.append(x)
    return got._replace(notes=out, says=says)


CUT, DIVIDED = 'palabra cortada', 'división de palabras'     # `n' āpenti me`, for `nāpentime`
_NAME = re.compile(r'\w+mūlakaṃ$')     # `(Dukamūlakaṃ)`, a label of the base


def _unsaid(note, lemma: list, short: frozenset, size: int = 0) -> str:
    """Why a note is not made, or ''. `size`: the words of the paragraph."""
    if note.reading:
        if any(k in short for k in range(note.start, note.stop)):
            return CUT
        return DIVIDED if ''.join(lemma) == note.reading.replace(' ', '') else ''
    if note.silence == 'om.' and len(lemma) > 1 and (not note.first or note.end == size):
        return 'comienzo o final no impreso'     # `. . . diṭṭh. ca paj.`: the paragraph is printed from there on
    if note.silence == 'om.' and set(lemma) == {'pe'}:
        return 'marca de la base'
    if note.silence == 'om.' and note.end - note.first > OMITTED:
        return 'frase del esquema'
    if note.silence == 'om.' and len(lemma) == 1 and _NAME.match(lemma[0]):
        return 'rótulo de la base'
    return ''


def aparato(unit: str, txt: dict, report: dict, sheets: dict) -> tuple:
    """`collate.aparato` for these works: the other editions by the general engine, and Eᵉ joined to
    them where the witnesses it collates apart are joined."""
    from foureditions.alignment import own_path
    co = pa._engine()
    got = of_unit(unit, co._for_collation(txt[co.BASE]))
    vs = co.variantes(txt, report, sheets, more={'Ee': got})
    report['Ee'] = got.counts
    return txt[co.BASE], own_path.prove(vs, {'Ee': got.levels}), txt, report
