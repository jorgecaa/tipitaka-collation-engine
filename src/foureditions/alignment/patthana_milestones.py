# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The milestones of the Paṭṭhāna: the fixed points between which its text is collated
(docs/PLAN-patthana.md, phase 2).

A **milestone** is a place the work itself numbers: one of the 24 conditions in a formula
(`hetupaccayā`, `hetupaccayena paccayo`), affirmed or denied; a count (`hetuyā satta`); a sum of
conditions (`hetu sahajāta nissaya … satta`), or a question (`kusalaṃ dhammaṃ paṭicca akusalo
dhammo`). `milestones` finds them in the spelling of each edition, the cut forms included:
`anantara…pe…`, `hetupacca…pe…` (Cᵉ), `atthip.`, `sahajāta°`, `naā 5` (Eᵉ).

`pair` puts those of an edition beside the base's, in order, within one section. **What is paired
is the place, not the word**: two neighbouring formulas with their conditions exchanged stay each in
its slot, as a difference, and neither goes to the other's. A pair is a fixed point (`sure`) only if
both say the same and their neighbours —the words beside them, or the next milestone— agree on both
sides. The number of a count is never asked: a different one is a reading.

`cells` gives the stretches of the two texts between fixed points. Nothing here is a reading.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.patthana_milestones')

import bisect
import collections
import functools
import re
from typing import NamedTuple

CONDITIONS = ('hetu', 'ārammaṇa', 'adhipati', 'anantara', 'samanantara', 'sahajāta', 'aññamañña',
              'nissaya', 'upanissaya', 'purejāta', 'pacchājāta', 'āsevana', 'kamma', 'vipāka',
              'āhāra', 'indriya', 'jhāna', 'magga', 'sampayutta', 'vippayutta', 'atthi', 'natthi',
              'vigata', 'avigata')
#: the initials of the PTS («H 7», «Na-Ās 2»), as `pali_norm` leaves them
INITIALS = dict(zip(('h', 'ā', 'a', 'an', 's', 'sj', 'añ', 'n', 'u', 'pu', 'pa', 'ās', 'k', 'v', 'āh',
                     'i', 'jh', 'm', 'sp', 'vpp', 'at', 'nat', 'vg', 'avg'), CONDITIONS))
NUMBERS = ('ekaṃ', 'dve', 'tīṇi', 'cattāri', 'pañca', 'cha', 'satta', 'aṭṭha', 'nava', 'dasa', 'ekādasa',
           'dvādasa', 'bārasa', 'terasa', 'cuddasa', 'pannarasa', 'soḷasa', 'sattarasa', 'aṭṭhārasa',
           'ekūnavīsa', 'vīsa', 'ekavīsa', 'dvāvīsa', 'bāvīsa', 'tevīsa', 'catuvīsa', 'pañcavīsa')

# what a pair is worth, and what a milestone left alone costs
SAME, CONTEXT, QUESTION, ALONE = 4, (4, 10, 24), 1, 1.5
AROUND = 3               # milestones on each side that make a group unique
MARGIN = 4.0             # what a fixed point must win by over any other place for it
CARRIED = 20             # milestones over which a formula may have been carried
SUPPORT = 1              # contexts that must agree on a side: `CONTEXT[SUPPORT]` letters

_LENGTH = str.maketrans('āīūṇḷṭḍṅñ', 'aiunltdnn')
_ELLIPSIS = re.compile(r'[-–(]*(?:…|\.\.\.)\s*pe\s*(?:…|\.\.\.)[.\-)]*|…')
#: `na` before a vowel: `naakusalo` (VRI, Mᵉ), `nākusalo` (Sᵉ), `nāarammaṇe` (Sᵉ), `nārammaṇe` (Cᵉ).
#: Every initial `nā` is read so, `nāma` too: it is the same in all
_DENIED = re.compile(r'n[aā](?=[aā])|nā|n(?=aññamaññ|indriy|upanissay|upādinn)')


def _bare(word: str) -> bool:
    """Whether a word is one of the 24 conditions, affirmed or denied, and nothing else."""
    return bool(re.fullmatch(f'{_NEG}?(?:{_ALT})', fold(word)))


@functools.lru_cache(maxsize=None)
def _fold_word(word: str, edition: str) -> str:
    """A word without spelling: short vowels, simple letters, one nasal before a stop, `…` for an
    ellipsis and `°` for a word cut short."""
    s = _ELLIPSIS.sub('…', word.lower().replace('ṁ', 'ṃ').replace('º', '°'))
    if edition == 'pts':
        s = re.sub(r'(?<=[a-zāīū]p)\.(?=\W*$)|(?<=pacc)\.', '°', s)
    elif edition == 'bjt':
        s = re.sub(r'(?<=\w)-(?=[^\w]*$)', '°', s)
        if re.search(r'\w[,.)]+$', s) and _bare(s):         # `atthi,` for `atthipaccayena paccayo`
            s += '°'
    s = re.sub(r'[^a-zāīūṃñṅṇṭḍḷ°…]', '', s)
    denied = _DENIED.match(s)                    # `naakusalo` is not `nakusalo`
    if denied:
        s = ('' if s[denied.end():denied.end() + 1] in tuple('aāiu') else 'a') + s[denied.end():]
    s = re.sub(r'[ñṅṇnm](?=[kgcjṭḍtdpb])', 'ṃ', s).translate(_LENGTH)
    return ('na' if denied else '') + re.sub(r'([^…°])\1+', r'\1', s)


def fold(text: str) -> str:
    return ''.join(_fold_word(x, 'vri') for x in text.split())


_STEM = {fold(c): c for c in CONDITIONS}
_ALT = '|'.join(sorted(_STEM, key=lambda c: (-len(c), c)))
_LOCATIVE = {(s[:-1] + 'e' if s.endswith('a') else s + 'ya'): c for s, c in _STEM.items()}
_NUM = '|'.join(sorted({fold(n) for n in NUMBERS}, key=lambda n: (-len(n), n)))
#: `n` alone denies before a vowel (`nārammaṇe`), but `natthi` is a condition
_NEG = r'(?:no|na|n(?=[aiu])(?!athi))'
#: in a sum the vowels that meet are one: `nissayaatthi` (VRI), `nissayātthi` (Sᵉ)
_JOINED = {s[1:]: c for s, c in _STEM.items() if s[0] == 'a' and s[1:] not in _STEM}
_PART = _ALT + ''.join(f'|(?<=a){s}' for s in sorted(_JOINED, key=lambda c: (-len(c), c)))
_SUM = re.compile(rf'(?P<sum>(?:{_ALT})(?:{_PART})+)(?:[ṃn]ti|ṃ|ti)?(?P<sn>{_NUM})?(?!paca)')
_MARK = re.compile(
    rf'(?P<neg>{_NEG})?(?P<stem>{_ALT})°?(?:(?P<by>pacayena(?:pacayo)?)|(?P<a>pacaya)|(?P<o>pacayo)'
    rf'|(?P<cut>(?:paca?|pa|p)?[…°](?:pacayo)?|paca(?!y)(?:pacayo)?))'
    rf'|(?P<cneg>{_NEG})?(?P<loc>{"|".join(sorted(_LOCATIVE, key=lambda c: (-len(c), c)))})(?P<num>{_NUM})?'
    rf'|dhamaṃ(?P<rel>patica|sahajat|pacaya|nisaya|saṃsath|saṃpayut)(?:(?<=t)(?:o|aṃ|a)|(?<=th)(?:o|aṃ|a))?(?P<pred>[^…°]{{2,70}}?)dham(?:o|a(?!ṃ|sa))'
    rf'|dham(?:o|a(?!ṃ|sa))(?P<obj>[^…°]{{2,70}}?)dhamasa')


#: words of a heading, which stand before the first question and are not of it
_TITLE = re.compile(r'(?:anulom|pacaniy|gochak|gocak|vibhaṃg|mulak)[aeo]ṃ?$|(?:var|pad|duk|tik)(?:aṃ|o|adi)$')


#: what may stand among the genitives of a question
_BETWEEN = {fold(x) for x in ('ca', 'ceva', 'na', 'no', 'pana', 'cā')}


class Milestone(NamedTuple):
    kind: str            # `condition`, `count`, `sum` or `question`
    key: str             # what it says, without its form: `-hetu` is a denied one
    form: str            # `ena`, `a`, `o` or `cut`; of a count or sum, its number
    first: int           # its first word in the text given
    last: int            # and the one after its last


class Marked(NamedTuple):
    """A text's milestones and what surrounds each."""
    marks: list
    around: list         # per milestone, the letters before it and after it, in three lengths
    asked: list          # the last question before each


def _initials(words: list, i: int):
    """The PTS's `naā 5` or `h-a-sj-n 3` at word `i`: `(kind, key, number)` or None."""
    if i + 1 >= len(words) or not re.fullmatch(r'\W*\d+\W*', words[i + 1]):
        return None
    parts = [p for p in re.split(r'[-.,–(]+', words[i]) if p]
    if not parts or len(parts) > 24:
        return None
    keys = []
    for k, p in enumerate(parts):
        m = re.fullmatch(r'(na|no)?(.+)', p)
        if p in ('na', 'no') and k + 1 < len(parts):
            continue
        neg = bool(m[1] and m[2] in INITIALS and p not in INITIALS) or (k > 0 and parts[k - 1] in ('na', 'no'))
        stem = p if p in INITIALS else m[2] if m[1] else None
        if stem not in INITIALS:
            return None
        keys.append('-' * neg + INITIALS[stem])
    number = re.sub(r'\W', '', words[i + 1])
    return ('count', keys[0], number) if len(keys) == 1 else ('sum', '+'.join(keys), number)


def _short_question(words: list, folded: list, starts: list, to: int, ended: int):
    """Cᵉ's question without `dhammo … dhammassa` (`gantho noganthassa hetu…pe….`), in the words that
    end where a condition begins, or None."""
    i = to
    while i > 0 and to - i < 14 and folded[i - 1] and starts[i - 1] >= ended and '…' not in folded[i - 1] \
            and not re.search(r'[.:;?!,)]\W*$', words[i - 1]):
        i -= 1
    said = [k for k in range(i, to) if folded[k].endswith('sa')]
    if not said or said[0] == i or any('dhama' in folded[k] for k in range(i, to)) \
            or not all(folded[k].endswith('sa') or folded[k] in _BETWEEN for k in range(said[0], to)):
        return None
    k = said[0]
    while k > i + 1 and folded[k - 1] in ('na', 'no'):
        k -= 1
    subject = [f for f in folded[i:k] if f not in ('dhamo', 'dhama')]
    if not subject:
        return None
    first = k - (folded[k - 1] in ('dhamo', 'dhama'))    # where the full form of the question begins
    return starts[first], starts[k] + len(folded[k]), 'question', ' '.join(subject) + '|' + ''.join(folded[k:to]), ''


def milestones(words: list, edition: str) -> Marked:
    """The milestones of a text, in order and without overlap."""
    folded = [_fold_word(x, edition) for x in words]
    starts, n = [], 0
    for f in folded:
        starts.append(n)
        n += len(f)
    text = ''.join(folded)
    begins = {s for s, f in zip(starts, folded) if f}

    def word(c: int) -> int:
        """The word that has letter `c`: words without letters stand at the same place."""
        k = bisect.bisect_right(starts, c) - 1
        return k
    # the letters alone, without doubles across words, for what surrounds a milestone
    letters, at, prev = [], [0] * (n + 1), ''
    for c, x in enumerate(text):
        at[c] = len(letters)
        if x not in '…°' and (x != prev or x in 'aiu'):
            letters.append(x)
            prev = x
    at[n] = len(letters)
    plain = ''.join(letters)
    found = []                                   # (letter, end, kind, key, form)
    if edition == 'pts':
        for i in range(len(words)):
            got = _initials(words, i)
            if got:
                found.append((starts[i], starts[i] + len(folded[i]), *got))
    taken = {c for a, b, *_ in found for c in range(a, b)}
    pos, ended = 0, 0
    for m in _SUM.finditer(text):                # three conditions in a row, or two with their number
        stems = [_STEM.get(x) or _JOINED[x] for x in re.findall(_PART, m['sum'])]
        if m.start() in begins and (m.end() == n or m.end() in begins) and (len(stems) > 2 or m['sn']):
            found.append((*m.span(), 'sum', '+'.join(stems), m['sn'] or ''))
            taken.update(range(*m.span()))
    while (m := _MARK.search(text, pos)) is not None:
        a, b = m.span()
        pos = a + 1
        if a in taken or b - 1 in taken:
            continue
        if m['rel'] or m['obj'] is not None:
            i = word(a)                          # back to where the sentence begins
            while i > 0 and word(a) - i < 25 and starts[i] > ended and folded[i - 1] \
                    and '…' not in folded[i - 1] and not _TITLE.search(folded[i - 1]) and not re.search(r'[.:;?!,)]\W*$', words[i - 1]):
                i -= 1
            subject = ' '.join(f for f in (*folded[i:word(a)], text[starts[word(a)]:a]) if f)
            if m['rel']:
                key = f"{subject}|{m['rel']}|{m['pred']}"
            else:
                key = f"{subject}|{m['obj']}"
            if 'dham' in (m['pred'] or m['obj'] or ''):
                continue
            pos = m.end('rel') if m['rel'] else a + 5
            found.append((a, pos, 'question', key, ''))
            continue
        if m['loc']:
            end = m.end('loc')
            if end != n and end not in begins or a not in begins:
                continue                         # `kamme`, not `kammena` nor `nīvaraṇasampayutte`
            neg = m['cneg']
            found.append((a, b, 'count', '-' * bool(neg) + _LOCATIVE[m['loc']], m['num'] or ''))
            b = end                              # the number is not part of it
            found[-1] = (a, end, *found[-1][2:])
        else:
            if m['cut'] and word(m.start('cut')) != word(m.end('stem') - 1) and m['cut'][0] in '…°':
                continue                         # `hetū …pe…`: a word, and then an ellipsis
            if m['cut'] and (a not in begins or re.match(r'\W*\w*[āīū]\W', words[word(m.end('stem') - 1)])
                             and m['cut'][0] == '…'):
                continue                         # `maggā…pe…`, `āsavasampayutta…pe…`
            neg = m['neg'] and (a in begins or found and found[-1][1] == a)
            form = 'ena' if m['by'] else 'a' if m['a'] else 'o' if m['o'] else 'cut'
            if edition == 'bjt':
                short = _short_question(words, folded, starts, word(a), ended)
                if short:
                    found.append(short)
            found.append((a, b, 'condition', '-' * bool(neg) + _STEM[m['stem']], form))
        pos = ended = b
    marks, around, asked, question = [], [], [], ''
    for a, b, kind, key, form in sorted(found):
        i, j = word(a), word(b - 1) + 1
        if marks and i < marks[-1].last:
            i = marks[-1].last                   # two in one word (`hetunaārammaṇapaccayā`)
            j = max(i, j)
        marks.append(Milestone(kind, key, form, i, j))
        p, q = at[a], at[b]
        around.append((tuple(plain[max(0, p - k):p] for k in CONTEXT), tuple(plain[q:q + k] for k in CONTEXT)))
        asked.append(question)
        if kind == 'question':
            question = key
    return Marked(marks, around, asked)


# ─────────────────────────────────────────────── the pairs
def _questions(x: Marked, y: Marked) -> dict:
    """Each question of the two texts → what it asks. Words of a heading that stand before the first
    one («samanantarapaccayādi gantho dhammo …») are not of it: the other text has it without them."""
    keys = [{m.key for m in z.marks if m.kind == 'question'} for z in (x, y)]
    bare = [{re.sub('[ |]', '', k) for k in z} for z in keys]
    out = {}
    for k in keys[0] | keys[1]:
        subject, rest = k.split('|', 1)
        rest, parts = rest.replace('|', ''), subject.split()
        out[k] = ''.join(parts) + rest
        if out[k] in bare[0] and out[k] in bare[1]:
            continue
        for i in range(1, len(parts)):
            shorter = ''.join(parts[i:]) + rest
            if parts[i - 1] not in ('na', 'no', 'a') and (shorter in bare[0] or shorter in bare[1]):
                out[k] = shorter
                break
    return out


def _codes(x: Marked, book: dict, asks: dict = None) -> list:
    """Each milestone as numbers, equal in the two texts where they say the same."""
    asks = asks or {}
    def code(v):
        return book.setdefault(v, len(book))
    out = []
    for m, (left, right), q in zip(x.marks, x.around, x.asked):
        out.append((code(m.kind), code((m.kind, asks.get(m.key, m.key))), code(m.form) if m.kind == 'condition' and
                    m.form != 'cut' else -1, *(code(('l', v)) for v in left), *(code(('r', v)) for v in right),
                    code(('q', asks.get(q, q)))))
    return out


def _says(p: tuple, q: tuple) -> bool:
    """The same condition, count, sum or question; a cut form agrees with any other."""
    return p[1] == q[1] and (p[2] == q[2] or p[2] < 0 or q[2] < 0)


def _worth(p: tuple, q: tuple) -> float:
    if p[0] != q[0]:
        return -99.0
    s = SAME if _says(p, q) else 0
    s += (p[3] == q[3]) + (p[4] == q[4]) + (p[5] == q[5]) + (p[6] == q[6]) + (p[7] == q[7]) + (p[8] == q[8])
    if s and p[9] == q[9]:
        s += QUESTION
    return s if s > 1 else -99.0


def _anchors(b: list, t: list) -> list:
    """Pairs of milestones whose group (`AROUND` on each side, with the letters beside each: the same
    condition comes many times in a row) occurs once in each text: the longest chain of them in
    order."""
    def groups(x):
        said, seen = [(m[1], m[3 + SUPPORT], m[6 + SUPPORT]) for m in x], collections.defaultdict(list)
        for i in range(AROUND, len(x) - AROUND):
            seen[tuple(said[i - AROUND:i + AROUND + 1])].append(i)
        return {k: v[0] for k, v in seen.items() if len(v) == 1}
    g, h = groups(b), groups(t)
    pairs = sorted((g[k], h[k]) for k in g.keys() & h.keys())
    tails, ends, back = [], [], []
    for n, (_, j) in enumerate(pairs):
        k = bisect.bisect_left(tails, j)
        back.append(ends[k - 1] if k else -1)
        if k == len(tails):
            tails.append(j)
            ends.append(n)
        else:
            tails[k], ends[k] = j, n
    out, n = [], ends[-1] if ends else -1
    while n >= 0:
        out.append(pairs[n])
        n = back[n]
    return out[::-1]


#: **The table of `_between` in one block of memory** (`accelerators.patthana_fast`; Jorge,
#: 2026-12-26). `False`, or without the `.so`, the code below, which gives the same.
TABLES_IN_C = True
try:
    from foureditions.accelerators import patthana_fast as _fast
except ImportError:
    _fast = None


def _between(b: list, t: list, b0: int, b1: int, t0: int, t1: int) -> list:
    """The best pairs of b[b0:b1] with t[t0:t1], in order: `(i, j, margin)`. The margin is what is
    lost if the base's milestone goes anywhere else, or with none."""
    if TABLES_IN_C and _fast is not None:
        return _fast.between(b, t, b0, b1, t0, t1, ALONE, SAME, QUESTION)
    n, m = b1 - b0, t1 - t0
    if not n or not m:
        return []
    worth = [[_worth(b[b0 + i], t[t0 + j]) if b[b0 + i][0] == t[t0 + j][0] else -99.0 for j in range(m)]
             for i in range(n)]
    front, back = _best(worth), [r[::-1] for r in _best([r[::-1] for r in worth[::-1]])[::-1]]
    out, i, j = [], 0, 0                         # front[i][j]: the first i and j; back[i][j]: from i and j on
    total = front[n][m]
    while i < n and j < m:
        here = front[i][j]
        v = worth[i][j]
        if v > -99 and here + v + back[i + 1][j + 1] >= total - 1e-9:
            f, w, g = front[i], worth[i], back[i + 1]
            other = max(f[k] + g[k] for k in range(m + 1)) - ALONE
            for k in range(m):
                if k != j:
                    x = f[k] + w[k] + g[k + 1]
                    if x > other:
                        other = x
            out.append((b0 + i, t0 + j, total - other))
            i, j = i + 1, j + 1
        elif here - ALONE + back[i + 1][j] >= total - 1e-9:
            i += 1
        else:
            j += 1
    return out


def _best(worth: list) -> list:
    """`[i][j]` → the best score of the first i rows with the first j columns."""
    m = len(worth[0])
    rows = [[-ALONE * j for j in range(m + 1)]]
    for w in worth:
        prev = rows[-1]
        last = prev[0] - ALONE
        cur = [last]
        for j in range(m):
            v, up = prev[j] + w[j], prev[j + 1] - ALONE
            last -= ALONE
            if up > last:
                last = up
            if v > last:
                last = v
            cur.append(last)
        rows.append(cur)
    return rows


def _crossed(b: list, t: list, path: list, same: set) -> set:
    """The pairs that a formula has been carried over: the base has it on one side of them and the
    edition on the other. The two orders fit equally, and which of the two was moved is not known."""
    left_b = set(range(len(b))) - {i for i, j in same}
    left_t = collections.defaultdict(list)
    for j in sorted(set(range(len(t))) - {j for i, j in same}):
        left_t[t[j][1]].append(j)
    bs, ts = [i for i, *_ in path], [j for _, j, *_ in path]
    out = set()
    for i in left_b:
        for j in left_t.get(b[i][1], ()):
            p, q = bisect.bisect_left(bs, i), bisect.bisect_left(ts, j)
            if p != q and abs(p - q) <= CARRIED and (
                    b[i][3 + SUPPORT] == t[j][3 + SUPPORT] or b[i][6 + SUPPORT] == t[j][6 + SUPPORT]):
                lo, hi = min(p, q), max(p, q)
                # the same formula beside the gap may be the carried one, and not its own
                if lo and b[bs[lo - 1]][1] == b[i][1]:
                    lo -= 1
                if hi < len(bs) and b[bs[hi]][1] == b[i][1]:
                    hi += 1
                out.update((bs[k], ts[k]) for k in range(lo, hi))
    return out


class Pair(NamedTuple):
    base: int            # the milestone of the base
    other: int           # that of the edition
    sure: bool           # a fixed point
    margin: float        # what is lost if the base's goes anywhere else


def pair(base: Marked, other: Marked) -> list:
    """The milestones of an edition beside the base's, in order. `sure`, those that say the same and
    whose neighbours agree on both sides."""
    book: dict = {}
    asks = _questions(base, other)
    b, t = _codes(base, book, asks), _codes(other, book, asks)
    path, i0, j0 = [], 0, 0
    for i, j in _anchors(b, t):
        path += _between(b, t, i0, i, j0, j) + [(i, j, 99.0)]
        i0, j0 = i + 1, j + 1
    path += _between(b, t, i0, len(b), j0, len(t))
    same = {(i, j) for i, j, _ in path if _says(b[i], t[j])}
    crossed = _crossed(b, t, path, same)

    def beside(k: int, k2: int) -> bool:
        """Two pairs of the path next to each other: only headings (`hetupaccayo`) between them."""
        if not 0 <= k2 < len(path) or path[k2][:2] not in same:
            return False
        (i, j), (i2, j2) = path[min(k, k2)][:2], path[max(k, k2)][:2]
        return all(m.form == 'o' for m in base.marks[i + 1:i2]) and all(m.form == 'o' for m in other.marks[j + 1:j2])

    def answers(i: int, j: int) -> bool:
        """A question and the condition that follows it hold together: the same question is asked of
        every condition in turn, and the same condition answers every question."""
        kind = base.marks[i].kind
        d = 1 if kind == 'question' else -1 if kind == 'condition' else 0
        if not d or not (0 <= i + d < len(b) and 0 <= j + d < len(t)):
            return True
        want = 'condition' if d == 1 else 'question'
        return not base.marks[i + d].kind == want == other.marks[j + d].kind or b[i + d][1] == t[j + d][1]

    # what each text says that the other has not beside it
    lone = []
    for x, said in ((b, {i for i, _ in same}), (t, {j for _, j in same})):
        lone.append(collections.defaultdict(list))
        for n, m in enumerate(x):
            if n not in said:
                lone[-1][m[1]].append(n)

    def twin(i: int, j: int) -> bool:
        """Near the pair, and without one, there is another milestone that says the same beside the
        same words: either could be the one."""
        for x, alone, own, n in ((t, lone[1], b[i], j), (b, lone[0], t[j], i)):
            spots = alone.get(own[1], ())
            for n2 in spots[bisect.bisect_left(spots, n - CARRIED):bisect.bisect_right(spots, n + CARRIED)]:
                if _says(x[n2], own) and (x[n2][3 + SUPPORT] == own[3 + SUPPORT]
                                          or x[n2][6 + SUPPORT] == own[6 + SUPPORT]):
                    return True
        return False
    out = []
    for k, (i, j, margin) in enumerate(path):
        p, q = b[i], t[j]
        left = p[3 + SUPPORT] == q[3 + SUPPORT] or beside(k, k - 1)
        right = p[6 + SUPPORT] == q[6 + SUPPORT] or beside(k, k + 1)
        out.append(Pair(i, j, (i, j) in same and left and right and margin >= MARGIN
                        and (i, j) not in crossed and answers(i, j) and not twin(i, j), margin))
    return out


def cells(base: Marked, other: Marked, pairs: list, n: int, m: int) -> list:
    """`[(first, end, first, end)]`: the words of the base and of the edition from one fixed point to
    the next, the point's own words at the head of its cell. `n`, `m`: the words of each text."""
    cuts = [(0, 0)]
    for p in pairs:
        a, c = base.marks[p.base].first, other.marks[p.other].first
        if p.sure and a > cuts[-1][0] and c > cuts[-1][1]:
            cuts.append((a, c))
    return [(a, a2, c, c2) for (a, c), (a2, c2) in zip(cuts, cuts[1:] + [(n, m)])]
