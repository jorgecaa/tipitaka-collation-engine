# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The Paṭṭhāna of the PTS as text to collate (docs/PLAN-patthana.md, phase 4).

The PTS's Paṭṭhāna (Rhys Davids, 1906–1923) is a scheme of the work: it leaves out most formulas,
cuts words, gives the counts in tables by initials (`Na-Ās 2`) and sends the reader elsewhere in
English. `text` gives, for a stretch of `patthana_windows.stream('pts')`, the words that can be set
against the base, each with its place in the stream:

- words divided between lines or pages are joined, and tables read by columns;
- **a word cut short ends in `°`**. The book prints no `°` here but a hanging hyphen (`sahajāta- . . .`;
  read on the scan, 2026-12-24: the 214 of Dukap, Tikap I and Tikap II, of which 210 are cuts;
  `research/precision/patthana_guiones_pts.tsv`), and
  also `kammap.` and `pacc.`;
- `…pe…` stands for what says nothing of the text: the English of the editor, what stands in his
  square brackets, and the sums of conditions by initials;
- numbers of paragraph, calls to notes and lone letters are left out. The number of a count by
  initials stays after it, for `patthana_milestones`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.patthana_pts')

import functools
import re
from typing import NamedTuple

from foureditions.alignment import patthana_milestones as pm

MARK = '…pe…'

#: lines whose last hyphen cuts a word, though a word follows: read on the scan
CUT_AT_LINE_END = frozenset(('Dukap:257:26', 'Dukap:302:7', 'Tikap II:151:10'))

#: the editor's words; none is a Pāli word of the work but those of `_BOTH`
_ENGLISH = frozenset('''the as in and for of omitting above only under is are with then other adding this etc
    before after same like continue follows following foregoing preceding here first last one two three section
    given giving stated see cf nos number count counting passage but not by from on or which all it be been there
    these those that thus also except instead omitted repeated question questions paccayas vāras varas tikas dukas
    each both was were page note below remaining remainder next substituting inserting commentary rest finish
    counts sentence similar corre spond prev throughout take beside named two five eleven quatrain list viz
    cases where obtains offers new matter commented commentarial remark treated dealt general propositions
    passing over second runs comment correlated terms term analogous declared half published full contents
    comprise portions distinctive character may soon work enu merated heads described outline illustrated opening
    ninefold permutation some indicated said finished associated similarly successively down therein turn
    completes way severally now put order contradictories prefixed method paṭṭhānas gocchakas calls followed appears
    upon so sic'''.split())
_BOTH = frozenset(('no', 'to', 'a', 'at', 'i'))        # English beside an English word
_LETTERS = 'a-zāīūṃṁñṅṇṭḍḷ'
_WORD = re.compile(f'[{_LETTERS}]+')
_CALL = re.compile(r'(?<=[^\d\s(])\d+(?=\W*$)')
_SECTION = re.compile(r'^\(\w+\):-*(?=\w)')              # `(ārammaṇa):--appamāṇārammaṇo`
_HANGS = re.compile(rf'[{_LETTERS}]-\d*(?=[^\w…]*$)')
#: `kammap.`, `pacc.`, `dh.`, `navip.`: no Pāli word ends in such a letter
_STOPPED = re.compile(r'[a-zṭḍḷ](?<![aiueomnṃ])\.\W*$')
#: `nevavip.-navip.-dh.-dhammo`, one word, cut inside; `naupanissayanahetu-…pe…`
_CHAIN = re.compile(rf'(\W*[{_LETTERS}]+)(?:[-°]?\.-|-…pe…\W*$)')
_CLOSES = re.compile(r'niṭṭhit|^\W*(?:anuloma|paccan[iī]y)\w*ṃ\W*$')        # `Paccaniyaṃ.`
_GAP = re.compile(r'[ \xa0]{3,}|\s*\|\s*')
APART = 5                # characters between the beginnings of two columns, at least
LONGEST = 60             # words at most between parentheses
BRACKETS = 4             # lines a square bracket may take: some are never closed (Dukap 305)


class Text(NamedTuple):
    words: list          # what is collated
    at: list             # per word, its place in the stream
    end: list            # and the place after the last word it is made of


class _Cell(NamedTuple):
    line: str            # `Dukap:255:6`
    start: int           # where it begins in the printed line
    words: list          # `(word, place in the stream)`
    inside: bool         # between the editor's square brackets


# ─────────────────────────────────────────────── the page
def _cells(line: str, printed: str, words: list, first: int, inside: bool, closes: bool) -> tuple:
    """The cells of a line, and whether a square bracket stays open after it; `closes`, whether one
    opened here is closed soon."""
    from foureditions.alignment import pali_norm as pn
    parts, at = [], 0
    for m in _GAP.finditer(printed):
        if printed[at:m.start()].strip(' \xa0|'):
            parts.append((at, printed[at:m.start()]))
        at = m.end()
    if printed[at:].strip(' \xa0|'):
        parts.append((at, printed[at:]))
    said = [[w for w in pn.normalize(t, 'pts').split() if w != '|'] for _, t in parts]
    whole = [(w, first + k) for k, w in enumerate(words) if w != '|']
    if [w for z in said for w in z] != [w for w, _ in whole]:
        parts, said = parts[:1], [[w for w, _ in whole]]
        texts = [printed]
    else:
        texts = [t for _, t in parts]
    out, k = [], 0
    for (start, _), text, own in zip(parts, texts, said):
        text = text.strip()
        inside = inside or text.startswith('[') and (']' in text or closes)
        out.append(_Cell(line, start, whole[k:k + len(own)], inside))
        if ']' in text:
            inside = False
        k += len(own)
    return out, inside


def _is_count(cell: _Cell, left: int) -> bool:
    """`kamme nava,`, alone in the first column under a table whose last column has ended."""
    said = [''.join(_WORD.findall(w)) for w, _ in cell.words]
    return abs(cell.start - left) <= APART and len(said) == 2 and said[1] in pm.NUMBERS \
        and said[0].endswith(('e', 'ā', 'sabbattha')) and said[0] not in ('hetuyā', 'nahetuyā')       # another table


def _by_columns(rows: list) -> list:
    """The cells of a page in the order they are read: a table goes down its columns."""
    out, table = [], []

    def close():
        for row, below in zip(table, table[1:]):         # `Hetupaccayā, | nādhipatiyā nāsevane nava, / nava,`
            if len(row) == 2 and re.search(r'paccayā\W*$', row[0].words[-1][0]) and len(row[1].words) > 2 \
                    and len(below[0].words) == 1 and _WORD.findall(below[0].words[0][0])[:1] \
                    and _WORD.findall(below[0].words[0][0])[0] in pm.NUMBERS:
                row[0].words.append(row[1].words.pop(0))
        starts = sorted({c.start for row in table for c in row})
        columns = [s for k, s in enumerate(starts) if not k or s - starts[k - 1] > APART]
        for k, s in enumerate(columns):
            to = columns[k + 1] if k + 1 < len(columns) else 10 ** 6
            out.extend(c for row in table for c in row if s <= c.start < to)
        table.clear()
    for row in rows:
        row = [c for c in row if c.words]
        if not row:
            continue
        plain = [c for c in row if not c.inside]
        if table:
            left = min(c.start for r in table for c in r)
            text = ' '.join(w for w, _ in row[0].words)
            ends = [bool(re.search(r'\w\.\W*\d*$', c.words[-1][0])) for c in table[-1]]
            # a list whose cells all have their stop goes on; so does a table with one more count
            ended = len(ends) > 1 and ends[-1] and not ends[0] and not _is_count(row[0], left)
            # not one conditional expression: Cython 3.3 compiles it into a crash
            if len(plain) > 1:
                goes_on = not (len(row) > 1 and re.search(r'paccayā\b', text))
            else:
                goes_on = len(row) == 1 and len(plain) == 1 and row[0].start >= max(left, 6) \
                    and _CLOSES.search(text) is None
            if ended or not goes_on:
                close()
        if len(plain) > 1 or table:
            table.append(row)
        else:
            out.extend(row)
    close()
    return out


@functools.lru_cache(maxsize=1)
def _read() -> tuple:
    """Every word of the stream in the order it is read, `(word, first, end, bracketed)`, with those
    divided between lines joined and those cut short with their `°`."""
    from foureditions.alignment import patthana_windows as pw
    from foureditions.sources import gretil
    st, cells = pw.stream('pts'), []
    pages: dict = {}
    for k, (place, _, _, first) in enumerate(st.pieces):
        volume, n, i = place.rsplit(':', 2)
        pages.setdefault((volume, int(n)), []).append((place, int(i), first, st.end(k)))
    for (volume, n), lines in pages.items():
        printed, rows = gretil.paginas(volume)[n].texto.split('\n'), []
        inside = False
        for place, i, first, end in lines:
            if inside and ']' not in ''.join(printed[i:i + BRACKETS]):
                inside = False
            closes = ']' in ''.join(printed[i:i + BRACKETS])
            row, inside = _cells(place, printed[i], st.words[first:end], first, inside, closes)
            rows.append(row)
        cells += _by_columns(rows)
    out: list = []
    for c in cells:
        for k, (word, at) in enumerate(c.words):
            if word.startswith('°') and out:             # `na °sampayutta`: a compound, not a cut
                w, a, _, b, _ = out[-1]
                out[-1] = (w.rstrip('°') + word.lstrip('°'), a, at + 1, b, '')
                continue
            last = out[-1] if out else None
            if last and last[4] and k == 0 and _WORD.match(word):
                out[-1] = last = (last[0][:last[0].rindex('-')] + word, last[1], at + 1, last[3], '')
            else:
                if last and last[4]:                     # a mark follows: the hyphen cuts the word
                    out[-1] = (_cut(last[0]), *last[1:4], '')
                out.append((word, at, at + 1, c.inside, ''))
            word = _CALL.sub('', out[-1][0]) if '-' in out[-1][0] else out[-1][0]
            if _HANGS.search(word):
                if k == len(c.words) - 1 and re.search(r'-$', word) and c.line not in CUT_AT_LINE_END:
                    out[-1] = (word, *out[-1][1:4], c.line)     # joined to what follows, if it is a word
                else:
                    out[-1] = (_cut(word), *out[-1][1:])
    return tuple(x[:4] for x in out)


def _cut(word: str) -> str:
    return re.sub(r'-\d*(\W*)$', r'°\1', word)


# ─────────────────────────────────────────────── what is not the text
def _english(words: list) -> set:
    """The places of the editor's words: a parenthesis with one of them is his; and so is a sentence
    where they are a third of the words."""
    plain = [_WORD.findall(w) for w in words]
    sure = [any(x in _ENGLISH for x in p) for p in plain]
    his = [s or any(x in _BOTH for x in p) for s, p in zip(sure, plain)]
    out, open_ = set(), None
    for k, w in enumerate(words):
        if '(' in w and open_ is None:
            open_ = k
        if open_ is not None and (')' in w or k - open_ > LONGEST):
            if ')' in w and any(sure[open_:k + 1]):
                out.update(range(open_, k + 1))
            open_ = None
    first = 0
    for k, w in enumerate(words):
        if re.search(r'[.:;][\d)\]]*(?:--)?$', w) and not _STOPPED.search(w) and not re.fullmatch(r'\W*nos?\.', w) \
                or MARK in w or k == len(words) - 1:
            run = [i for i in range(first, k + 1) if i not in out and plain[i]]
            if any(sure[i] for i in run):
                own = [i for i in run if his[i]]
                out.update(run if len(own) * 3 >= len(run) else own)
            first = k + 1
    return out


def _is_sum(word: str) -> bool:
    """Whether a word is conditions by initials (`nivppatavg`, `h-a-sj`), before its `ti`."""
    return bool(_SUM.fullmatch(re.sub(r'\W', '', word)))


def _sum(words: list, k: int, known: frozenset) -> bool:
    """Whether word `k` is a sum of conditions with initials: what follows it says so."""
    w, after = re.sub(r'\W', '', words[k]), words[k + 1] if k + 1 < len(words) else ''
    if re.search(r'avg(?:ti)?$', w):     # its end is enough, with a misprint before (`sahajātanmatavg`)
        return True
    if not re.search(r'\d', after) and not re.match(r'\W*ti\b', after) and '…' not in after \
            and not w.endswith('ti') and not _is_sum(after):
        return False
    if any(pm.fold(x) in known for x in (w, w[:-1] + 'ṃ')):
        return False
    whole = re.sub(r'(?:n|ṃ|ti)$', '', w)
    return _is_sum(w) or bool(_MIXED.fullmatch(w)) and not _FULL.fullmatch(whole)


_INITIAL = '|'.join(sorted(pm.INITIALS, key=lambda x: (-len(x), x)))
_SUM = re.compile(rf'(?:(?:na|no)?(?:{_INITIAL}|vp|vi)){{2,}}(?:ti)?|vp|navp')
_CONDITION = '|'.join(sorted(pm.CONDITIONS, key=lambda x: (-len(x), x)))
_FULL = re.compile(rf'(?:(?:na|no)?(?:{_CONDITION}))+')
_MIXED = re.compile(rf'(?:(?:na|no)?(?:{_CONDITION}|{_INITIAL}|vp|vi)){{2,}}(?:ti)?')


@functools.lru_cache(maxsize=1)
def _known() -> frozenset:
    """The words of the other editions, without spelling."""
    from foureditions.alignment import patthana_windows as pw
    return frozenset(pm.fold(x) for e in ('vri', 'se', 'bjt') for w in set(pw.stream(e).words)
                     for x in _WORD.findall(w))


@functools.lru_cache(maxsize=1)
def _all() -> tuple:
    """The whole text to collate: `(word, first, end)`, in the order it is read."""
    return tuple(_ready(_read()))


def ready(words: list) -> list:
    """Words in the order they are read, as `text` gives them."""
    return [w for w, *_ in _ready([(w, k, k + 1, False) for k, w in enumerate(words)])]


def _ready(items: tuple) -> list:
    known = _known()
    words = [_CALL.sub('', w) if _WORD.search(w) or '…' in w else w for w, *_ in items]
    his, out, k = _english(words), [], 0

    def put(word, k, n=1):
        a, b = items[k][1], items[k + n - 1][2]
        if word == MARK and out and out[-1][0] == MARK:
            return
        out.append((word, a, b))
    while k < len(words):
        w = _SECTION.sub('', words[k])
        letters = ''.join(_WORD.findall(w))
        if k in his or items[k][3]:
            put(MARK, k)
        elif letters in ('na', 'no') and k + 2 < len(words) and re.fullmatch(r'\d+\W*', words[k + 2]) \
                and words[k + 1].strip('°') in pm.INITIALS:              # `Na- S 1`
            put(letters + words[k + 1].strip('°'), k, 2)
            put(words[k + 2], k + 2)
            k += 2
        elif k + 1 < len(words) and re.fullmatch(r'\W*\d+\W*', words[k + 1]) \
                and pm._initials([w, words[k + 1]], 0) and pm._initials([w, words[k + 1]], 0)[0] == 'count':
            put(w, k)                                                    # `Naā 5`
            put(words[k + 1], k + 1)
            k += 1
        elif letters and _sum(words, k, known):
            put(MARK, k)
            k += k + 1 < len(words) and bool(re.fullmatch(r'\W*ti\W*', words[k + 1]))
        elif letters == 'p' or letters == 'ppe':
            put(MARK, k)
        elif re.fullmatch(r'\(paṭisandhi\W*', w):                       # `(paṭisandhi).`, for its passage
            put('paṭisandhi°', k)
        elif _CHAIN.match(w):
            if not (out and re.search(r'°-?$', out[-1][0])):             # `nevavip°- navip.-dh.-dhammo`
                put(_CHAIN.match(w).group(1) + '°', k)
        elif _STOPPED.search(w):
            put(re.sub(r'\.(\W*)$', r'°\1', w), k)
        elif '…' in w or len(letters) > 1:
            put(w, k)
        k += 1
    return out


def text(first: int, end: int) -> Text:
    """The words of the stream from `first` to `end`, ready to collate."""
    own = [x for x in _all() if first <= x[1] < end]
    return Text([x[0] for x in own], [x[1] for x in own], [x[2] for x in own])
