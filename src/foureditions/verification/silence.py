# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""silence — what a witness's printed page has where the collation claims it omits the lemma.

The quality score and the three routes set aside most omissions: the collation composed «Xᵉ
omits» and nothing showed it. The card then repeats the composition («omits, set aside»), and
measured against the printed pages that is right one time in five (Jorge, 2026-12-08: «tampoco
son evaluadas de otras maneras, como para que diga "esto no es omisión, es abreviación…"»). This
module reads the witness's page at the place and says which of five things is there:

    OMITS        nothing: the witness omits the lemma
    HAS          the lemma, spelling aside (vowel length, nasals, geminates, b/v, retroflexes, a
                 nasal's sandhi at a join, written joined with a neighbour or apart)
    OTHER        other words: a reading, given in `reading`
    ABBREVIATES  an abbreviation mark (pe, la, °, …; not a number range, `RANGE_IS_MARK`), the heading «Sāvatthi(nidānaṃ)» that
                 stands for a sutta's opening, or Sᵉ/Kᵉ's list of members cut short with stops
    NOT_FOUND    the place could not be found on the page (no anchors near, or repetitions of a
                 formula that disagree and nothing says which is the place)

**How.** The place is anchored by the words around the lemma: every repetition on the page where
the two words before it and the two after it stand, each judged; failing that, the word alignment
of the VRI context with the page. The stretch between the anchors is aligned word by word by
similarity, allowing a word written joined or apart, and what stands at the lemma's place is read.
`hint` — where the engine's own alignment of the VRI span with the page puts the site — keeps the
search to that neighbourhood: a formula repeated on the page otherwise anchors in a repetition where
the witness has the words.

**Measured** (2026-12-08, the scratchpad benches; nothing here decides what is published):
fabricated truth (`measure_truth`'s twelve units × 2 seeds, 1,396 omission claims and 1,375
control sites where the witness reads the base): when it says OMITS it is right 1,208 of 1,210;
of the true omissions it finds 1,208 of 1,287 (41 called HAS, in formulas repeated within twelve
words). Against 1,546 set-aside SN omissions labelled by two language models and by hand: 84 %
without `hint`. Reads only; `main` writes the verdicts the card reads (`VERDICTS`).

**Known limitation, left for later** (2026-12-08): a passage repeated on the page with the lemma
missing from one copy only, or with a parallel. `hint` lands on another copy, or on none, and the
answer is HAS (24 fabricated omissions), OTHER (8) or NOT_FOUND (8); eight more fail at the gap
itself (an anchor broken by sandhi, a split word, a neighbouring sutta's word; one rule that abstains). They cannot go in
the hand-checked list. Also two false OMITS in the fabricated controls: the words after the lemma
repeat its first two, so the right anchor is found at the lemma's own start with nothing between.
Cases, diagnosis and what was tried: docs/silencio-fabricados-pendientes.md.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.silence')

import difflib
import functools
import re
import unicodedata

OMITS, HAS, OTHER, ABBREVIATES, NOT_FOUND = 'OMITS', 'HAS', 'OTHER', 'ABBREVIATES', 'NOT_FOUND'
#: the lemma is in a VRI title or colophon (heading, sutta-closing ordinal, summary verse): a difference
#: there is editorial (Jorge, 2026-12-08), not a reading of the text
TITLE = 'TITLE'
KINDS = (OMITS, HAS, OTHER, ABBREVIATES, NOT_FOUND, TITLE)

CONTEXT = 40          # VRI words on each side of the lemma
WINDOW = 80           # with `hint`: page words looked at on each side of it
NEAR = 25             # with `hint`: page words aligned on each side of it
ANCHOR_NEAR = 12      # with `hint`: a repetition's left anchor at most this far from it
SIM = 0.72            # two words are «the same word» from here up (spelling, small slips)
K = 2                 # words on each side that anchor a repetition
MARK_NEAR = 6         # page tokens on each side of the place where a mark counts for a repeated formula
REPEATED = False      # measured 2026-12-08: 6 right, 18 true omissions called abbreviations
ENCLITIC = True
BOUND_MARK = True
HEADING_OTHER = True
MARKS_NOT_WORDS = True
SPELL_KHY = True
JOIN_ALIGNED = True
HEADING_AT_PLACE = True
NEIGHBOUR_WORDS = True
COPY_GUARD = True
FUZZY_ANCHORS = False  # measured 2026-12-08: bank 1,361 → 1,312, false omits in fabricated
FUZZY = 0.8
LIST_RULE = False     # measured 2026-12-08: 2 right, 34 wrong (bank 1,361 → 1,340)
TITLES = True
REVIEWED = True     # the hand-judged list comes before every rule
IN_BOUNDS = True
CONTAINED_OTHER = True   # first version (any longer word) 2026-12-08: 13 right, 7 wrong; now only compounds
HINT_FROM_BOUNDS = False
COPY_COUNT = False      # plan 2a, measured 2026-12-08: bank 0 right, 15 wrong; fabricated controls +78 false omits, claims unchanged
BOUNDS_WIDE = 0        # plan 2b, measured 2026-12-08 at 80: 1 right (SN 47.16 Cᵉ), 1 wrong (SN 24.71 Cᵉ); the two neighbours found fall side by side on the page
MARK_STRICT = True
MARK_HERE = 3
CONTAINED = False     # measured 2026-12-08: 2 right, 3 wrong
BOUND_SHORTER = True
NOT_FOUND_MARK = False  # measured 2026-12-08: 24 right, 19 wrong

_WORD = re.compile(r"[^\s\[\]—]+")
_FOLD = str.maketrans({'ā': 'a', 'ī': 'i', 'ū': 'u', 'ḷ': 'l', 'ṅ': 'm', 'ñ': 'n', 'ṃ': 'm', 'ṁ': 'm',
                       'v': 'b', 'ḍ': 'd', 'ṭ': 't', 'ṇ': 'n'})
_PE_WORDS = {'pe', 'la', 'pa', 'peyyālo', 'peyyāla', 'pa°', 'gha'}
_MARK_LETTERS = {'pe', 'la', 'pa', 'peyalo', 'peyala', 'gha', 'pepe'}


@functools.lru_cache(maxsize=1 << 16)
def canon(w: str) -> str:
    """Spelling-blind form: letters only, vowel length, nasals, b/v, retroflexes, geminates."""
    w = unicodedata.normalize('NFC', w.lower())
    w = re.sub(r'[^\w]|[\d_]', '', w)
    w = w.translate(_FOLD)
    if SPELL_KHY:
        w = w.replace('khy', 'kh')          # the PTS's svākhyāta for svākkhāta
    w = re.sub(r'([kgcjṭḍtdpbmnyrlsh])\1', r'\1', w)
    w = re.sub(r'([kgcjṭḍtdpb])\1h', r'\1h', w)
    return w


def bare(c: str) -> str:
    """A canonical form without nasals: the sandhi of a nasal at a join (ahaṃ ce / ahañce, vaṭṭiṃ
    ca / vaṭṭiñca, mama pi / mamampi) is spelling, not another word."""
    return re.sub(r'([kgcjtdpb])\1', r'\1', re.sub(r'[mn]', '', c))


def tokens(text: str) -> list:
    """`(token as printed, canonical form)`; marks, numbers and stops keep an empty form."""
    out = []
    for m in _WORD.finditer(text or ''):
        t, c = m.group(0), canon(m.group(0))
        # a mark alone (…pe…, -…pe…-, la, peyyālo) is not a word; «saddhayā°» still is
        if MARKS_NOT_WORDS and c in _MARK_LETTERS and is_mark(t):
            c = ''
        out.append((t, c))
    return out


#: **A number range is numbering, not an abbreviation** (Jorge, 2026-12-08: «1-3 no es abreviación
#: en el sentido textual … probablemente hay 3 suttas, es algo editorial, no textual»). The PTS
#: numbers several suttas at once («Dukkham 1-3 Sāvatthi»). Measured that day: 8 of the 146
#: ABBREVIATES verdicts of the card's file rested on a range only (1-6 ×5, 1-3 ×2, 1-2), all Eᵉ.
RANGE_IS_MARK = False


def is_mark(t: str) -> bool:
    """An abbreviation mark: pe/la/pa…, °, …; a range such as 1-3 only with `RANGE_IS_MARK`."""
    low = t.lower().strip('.,;:()-–')
    return ('°' in t or '…' in t or low in _PE_WORDS
            or (RANGE_IS_MARK and bool(re.fullmatch(r'\d+\s*[-–]+\s*\d+', low)))
            or bool(re.fullmatch(r'-?…?pe…?-?', low)) or 'peyyāl' in low)


def sim(x: str, y: str) -> float:
    if not x or not y:
        return 0.0
    if x == y:
        return 1.0
    return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()


#: the heading of the PTS, Sᵉ and Kᵉ that stands for a sutta's whole opening
NIDANA = {canon(x) for x in ('sāvatthi', 'sāvatthī', 'sāvatthinidānaṃ', 'sāvatthīnidānaṃ', 'sāvattī',
                             'sāvattinidānaṃ')}
#: the words of that opening: a missing word of it after the heading is abbreviated, not omitted
OPENING = {canon(x) for x in '''sāvatthiyaṃ viharati jetavane anāthapiṇḍikassa ārāme tatra kho bhagavā
    bhikkhū āmantesi bhikkhavoti bhadanteti te bhikkhū bhagavato paccassosuṃ etadavoca atha aññataro
    bhikkhu yena tenupasaṅkami upasaṅkamitvā bhagavantaṃ abhivādetvā ekamantaṃ nisīdi'''.split()}
_SAVATTHIYAM = canon('sāvatthiyaṃ')
#: page forms of that heading that are another reading of «sāvatthinidānaṃ» (Jorge, 2026-12-08: Cᵉ's
#: «sāvatthiyaṃ:» is another reading)
HEADS = NIDANA | {_SAVATTHIYAM}


def align(av: list, bv: list) -> tuple:
    """Word alignment of the VRI words `av` with the page words `bv` (canonical forms), allowing
    1:1, 2:1 and 1:2 (a word written joined or apart): per VRI word, the page indices aligned to it;
    and the page indices left alone."""
    n, m = len(av), len(bv)
    neg = -1e9
    S = [[neg] * (m + 1) for _ in range(n + 1)]
    back = {}
    S[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            best, how = neg, None
            if i and S[i - 1][j] > best:
                best, how = S[i - 1][j], ('a',)
            if j and S[i][j - 1] > best:
                best, how = S[i][j - 1], ('b',)
            cands = []
            if i and j:
                cands.append((av[i - 1], bv[j - 1], 1, 1))
            if i > 1 and j:
                cands.append((av[i - 2] + av[i - 1], bv[j - 1], 2, 1))
            if i and j > 1:
                cands.append((av[i - 1], bv[j - 2] + bv[j - 1], 1, 2))
            for x, y, di, dj in cands:
                r = sim(x, y)
                if r >= SIM and S[i - di][j - dj] > neg and S[i - di][j - dj] + 1 + r > best:
                    best, how = S[i - di][j - dj] + 1 + r, ('m', di, dj)
            S[i][j], back[(i, j)] = best, how
    to, lone = [[] for _ in range(n)], []
    i, j = n, m
    while i or j:
        how = back[(i, j)]
        if how[0] == 'a':
            i -= 1
        elif how[0] == 'b':
            lone.append(j - 1)
            j -= 1
        else:
            _, di, dj = how
            for ii in range(i - di, i):
                to[ii].extend(range(j - dj, j))
            i, j = i - di, j - dj
    return to, sorted(lone)


def classify(left: list, lemma: list, right: list, page: str, siglum: str = '',
             hint: int = None, bounds: tuple = None) -> dict:
    """`{'kind': …, 'reading': …, 'why': …}`: what `page` has where the VRI has `lemma` between
    `left` and `right` (VRI words). `hint`: the site's index among the page's lettered words, as
    the engine's alignment gives it; None when not known."""
    L, M, R = [canon(w) for w in left], [canon(w) for w in lemma], [canon(w) for w in right]
    A = L + M + R
    i1, i2 = len(L), len(L) + len(M)
    btoks = tokens(page)
    # the page abbreviates the passage: no anchors (below), and between the two page words the
    # engine aligns on each side of the site there is an abbreviation mark (`bounds`: their indices
    # among the lettered words, and how many VRI words lie between the two)
    bound_marks = []
    if bounds is not None:
        lett_all = [k for k, (_, c) in enumerate(btoks) if c]
        lo_b, hi_b, vri_gap = bounds[:3]
        if 0 <= lo_b < hi_b < len(lett_all) and (not BOUND_SHORTER or hi_b - lo_b - 1 < vri_gap):
            between = btoks[lett_all[lo_b] + 1: lett_all[hi_b]]
            bound_marks = [t for t, _ in between if is_mark(t)]
            # not if the lemma itself stands there (the place was missed, not abbreviated)
            lb_ = bare(''.join(canon(w) for w in lemma))
            if any(bare(c) == lb_ for _, c in between if c):
                bound_marks = []
    wide = bounds is not None and len(bounds) > 3 and bounds[3]
    if HINT_FROM_BOUNDS and bounds is not None and not wide:
        hint = bounds[0] + 1        # just after the left neighbour the engine aligns
    if hint is not None:
        lett = [k for k, (_, c) in enumerate(btoks) if c]
        if lett:
            h = max(0, min(hint, len(lett) - 1))
            lo, hi = lett[max(0, h - WINDOW)], lett[min(len(lett) - 1, h + WINDOW)] + 1
            btoks = btoks[lo:hi]
            hint = h - max(0, h - WINDOW)
            if bounds is not None:
                bounds = (bounds[0] - max(0, h - WINDOW), bounds[1] - max(0, h - WINDOW)) + tuple(bounds[2:])
    B = [c for _, c in btoks]
    idx = [k for k, c in enumerate(B) if c]
    Bl = [B[k] for k in idx]
    lem = ''.join(M)

    def judge(la, lb, ra, rb):
        seg_a = A[la + 1: ra]
        lem_lo, lem_hi = i1 - (la + 1), i2 - (la + 1)
        gap = btoks[idx[lb] + 1: idx[rb]]
        lettered = [k for k, (_, c) in enumerate(gap) if c]
        bv = [gap[k][1] for k in lettered]
        to, lone = align(seg_a, bv)
        on_lemma = sorted({b for w in to[lem_lo:lem_hi] for b in w})
        before = max([b for w in to[:lem_lo] for b in w], default=-1)
        after = min([b for w in to[lem_hi:] for b in w], default=len(bv))
        here = [b for b in lone if before < b < after]
        lo_tok = lettered[before] + 1 if before >= 0 else 0
        hi_tok = lettered[after] if after < len(bv) else len(gap)
        marks = [t for t, _ in gap[lo_tok:hi_tok] if is_mark(t)]

        def text(ix):
            return ' '.join(gap[lettered[b]][0] for b in ix)

        def span(lo, hi):
            ix = sorted({b for w in to[max(0, lo):hi] for b in w} | set(here))
            return ''.join(bv[b] for b in ix), ix
        # the lemma, spelling aside: alone, one or two page words in a row, or joined with a neighbour
        got, ix = span(lem_lo, lem_hi)
        if got and (bare(got) == bare(lem) or (len(lem) > 2 and lem in got and len(got) - len(lem) <= 2)):
            return {'kind': HAS, 'reading': text(ix), 'why': 'la trae: mismas letras'}
        cand = sorted(set(on_lemma) | set(here))
        for k, b in enumerate(cand):
            two = bv[b] + bv[cand[k + 1]] if k + 1 < len(cand) and cand[k + 1] == b + 1 else None
            if bare(bv[b]) == bare(lem) or (two and bare(two) == bare(lem)):
                return {'kind': HAS, 'reading': gap[lettered[b]][0], 'why': 'la trae: una o dos palabras'}
        prev_a = seg_a[lem_lo - 1] if lem_lo > 0 else A[la]
        next_a = seg_a[lem_hi] if lem_hi < len(seg_a) else A[ra]
        for lo, hi, whole in ((lem_lo - 1, lem_hi, prev_a + lem), (lem_lo, lem_hi + 1, lem + next_a)):
            g2, ix2 = span(lo, hi)
            if g2 and bare(g2) == bare(whole):
                return {'kind': HAS, 'reading': text(ix2), 'why': 'la trae: junto a la vecina'}
            if JOIN_ALIGNED:
                ix3 = sorted({b for w in to[max(0, lo):hi] for b in w})
                g3 = ''.join(bv[b] for b in ix3)
                if ix3 and bare(g3) == bare(whole):
                    return {'kind': HAS, 'reading': text(ix3), 'why': 'la trae: junto a la vecina'}
        region = range(before + 1, after)
        # the heading of the opening in another form (sāvatthī., Cᵉ «sāvatthiyaṃ:»): another reading
        if HEADING_OTHER and lem in NIDANA:
            heads = [b for b in region if bv[b] in HEADS]
            if heads:
                return {'kind': OTHER, 'reading': gap[lettered[heads[0]]][0].strip('.:,;'), 'why': 'otra cabecera'}
        # the lemma inside a longer page word at the place (susukāḷakesā, saṃvattantīti)
        bl_ = bare(lem)
        if CONTAINED and len(bl_) >= 5:
            inside = [b for b in region if bl_ in bare(bv[b])]
            if inside:
                return {'kind': HAS, 'reading': gap[lettered[inside[0]]][0], 'why': 'la trae: dentro de una palabra'}
        if marks and MARK_STRICT and on_lemma:
            marks = []              # a page word stands for the lemma: its reading decides, below
        if marks and MARK_STRICT and len(here) > MARK_HERE:
            return {'kind': NOT_FOUND, 'reading': '', 'why': 'marca y otras palabras en el sitio'}
        if marks:
            vi = [i for i, w in enumerate(to) if w]
            ib = max([i for i in vi if max(to[i]) <= before], default=-1)
            ia_ = min([i for i in vi if min(to[i]) >= after], default=len(seg_a))
            missing = sum(1 for i in range(ib + 1, ia_) if not to[i])
            return {'kind': ABBREVIATES, 'reading': ' '.join(marks), 'why': 'marca', 'faltan': missing,
                    'n_lema': len(M), 'en_sitio': len(set(on_lemma) | set(here))}
        ix = sorted(set(on_lemma) | set(here))
        if ix:
            # the heading standing in the place of a word of the opening (sāvatthiyaṃ ⟨jetavane⟩ /
            # sāvattīnidānaṃ): the opening is abbreviated
            if HEADING_AT_PLACE and lem not in NIDANA and lem in OPENING and any(bv[b] in NIDANA for b in ix):
                return {'kind': ABBREVIATES, 'reading': '', 'why': 'cabecera en el sitio'}
            # a page word that belongs to a neighbour the alignment left without one (accentisuttaṃ
            # ⟨sāvatthinidānaṃ⟩ / Accenti.): it is not a reading of the lemma
            if NEIGHBOUR_WORDS:
                free = [k for k in (lem_lo - 1, lem_hi) if 0 <= k < len(seg_a) and not to[k]]
                def theirs(b):
                    # the neighbour's own word: its beginning (Accenti / accentisuttaṃ) or nearly it
                    w = bv[b]
                    return any((len(w) >= 4 and seg_a[k].startswith(w)) or sim(w, seg_a[k]) >= SIM
                               for k in free) and max(sim(w, c) for c in M) < SIM
                ix = [b for b in ix if not theirs(b)]
        if ix:
            # the lemma inside a longer page word at the place (aratiragā, divārattiṃ): it is there
            if CONTAINED_OTHER and len(bare(lem)) >= 4:
                # only a compound of the lemma with a neighbouring VRI word (arati ca ragā / aratiragā,
                # Jorge 2026-12-08: a dvandva), not a prefix or a suffix (aparibhuñjiyamāna, suddhaka)
                near_a = [bare(c) for c in A[max(0, i1 - 2):i1] + A[i2:i2 + 2] if len(bare(c)) >= 3]
                def compound(w):
                    w, l_ = bare(w), bare(lem)
                    if w.startswith(l_):
                        rest = w[len(l_):]
                    elif w.endswith(l_):
                        rest = w[:len(w) - len(l_)]
                    else:
                        return False
                    return len(rest) >= 3 and any(sim(rest, c) >= SIM or c.startswith(rest) or rest.startswith(c)
                                                  for c in near_a)
                inside = [b for b in ix if compound(bv[b])]
                if inside:
                    return {'kind': HAS, 'reading': gap[lettered[inside[0]]][0], 'why': 'la trae: dentro de una palabra'}
            heads = [b for b in ix if bv[b] in NIDANA]
            if lem in NIDANA and heads:
                ix = heads[:1]
            return {'kind': OTHER, 'reading': text(ix).strip('.:,;'), 'why': 'otra lectura'}
        # nothing at the place: abbreviation without a mark?
        pos = lettered[before] if before >= 0 else -1
        near_before = [c for _, c in (btoks[max(0, idx[lb] - 3): idx[lb] + 1] + gap[max(0, pos - 3): pos + 1])]
        opening = A[max(0, i1 - 8):i2]
        k0 = max([k for k, c in enumerate(opening) if c in NIDANA or c == _SAVATTHIYAM], default=None)
        if (lem not in NIDANA and k0 is not None and any(c in NIDANA for c in near_before)
                and all(c in OPENING for c in opening[k0 + 1:])):
            return {'kind': ABBREVIATES, 'reading': '', 'why': 'cabecera Sāvatthi'}
        win = btoks[max(0, idx[lb] - 4): idx[lb] + 1] + gap + btoks[idx[rb]: idx[rb] + 2]
        stops = sum(1 for t, _ in win if t == '.' or t.endswith('.'))
        if siglum in ('Se', 'Ke') and stops >= 3 and len(seg_a) > len(M):
            return {'kind': ABBREVIATES, 'reading': '', 'why': 'lista con puntos'}
        # the lemma written joined with a neighbouring word (ñātī vā sālohitā / ñātisālohitā vā)
        bl = bare(lem)
        if len(bl) >= 3:
            for w in to[lem_hi:lem_hi + 2]:
                if w and bare(bv[w[0]]).startswith(bl) and bare(bv[w[0]]) != bl:
                    return {'kind': HAS, 'reading': gap[lettered[w[0]]][0], 'why': 'unida a la siguiente'}
            for w in to[max(0, lem_lo - 2):lem_lo]:
                if w and bare(bv[w[-1]]).endswith(bl) and bare(bv[w[-1]]) != bl:
                    return {'kind': HAS, 'reading': gap[lettered[w[-1]]][0], 'why': 'unida a la anterior'}
        # a formula the VRI repeats, with an abbreviation mark next to the place on the page
        if REPEATED and all(c in L[-CONTEXT:] or c in R[:CONTEXT] for c in M):
            lo_t, hi_t = idx[lb] - MARK_NEAR, idx[rb] + MARK_NEAR + 1
            if hi_t - lo_t <= 2 * MARK_NEAR + len(M) + 12:
                near = [t for t, _ in btoks[max(0, lo_t):hi_t] if is_mark(t)]
                if near:
                    return {'kind': ABBREVIATES, 'reading': ' '.join(near), 'why': 'fórmula repetida, marca al lado'}
        # the neighbour's word on the page carries a few letters more where the lemma was
        # (pare ca / parepi, °kāyassati ca / satiyāva): another reading, not an omission
        if ENCLITIC:
            for k in (lem_lo - 1, lem_hi):
                if 0 <= k < len(seg_a) and len(to[k]) == 1:
                    g, v = bare(bv[to[k][0]]), bare(seg_a[k])
                    joined = g.startswith(v) if k < lem_lo else g.endswith(v)
                    extra = g[len(v):] if k < lem_lo else g[:len(g) - len(v)]
                    # not the two neighbours written together over the omitted lemma (taṃ jano / tañjano)
                    o = bare(next_a if k < lem_lo else prev_a)
                    if o and (extra in o or o in extra):
                        joined = False
                    if joined and 1 <= len(g) - len(v) <= 4:
                        return {'kind': OTHER, 'reading': text(to[k]).strip('.:,;'), 'why': 'la vecina cambia'}
        # a list said once: the lemma is a formula the VRI repeats after each member, and the page
        # lacks it after another member too (vedanaṃ ⟨attato samanupassati⟩ saññaṃ ⟨attato
        # samanupassati⟩ saṅkhāre / vedanaṃ saññaṃ saṅkhāre): the page abbreviates the list
        if LIST_RULE:
            w0, w1 = max(0, i1 - 15), min(len(A), i2 + 15)
            p0, p1 = max(0, lb - 15), min(len(Bl), rb + 16)
            wto, _ = align(A[w0:w1], Bl[p0:p1])
            bm = [bare(c) for c in M]
            others = [q for q in range(w0, w1 - len(M) + 1)
                      if q != i1 and abs(q - i1) <= 12 and [bare(c) for c in A[q:q + len(M)]] == bm]
            gone = [q for q in others if not any(wto[q - w0 + t] for t in range(len(M)))]
            if gone:
                return {'kind': ABBREVIATES, 'reading': '', 'why': 'lista: la fórmula falta en más de un miembro'}
        # the page lacks more than the lemma, and the lemma's words stand again just beside that
        # stretch (ekaṃ vā rattiṃ ekaṃ vā / ekaṃ vā …pe…): which copy is missing is not known
        if COPY_GUARD:
            r0, r1 = lem_lo, lem_hi
            while r0 > 0 and not to[r0 - 1]:
                r0 -= 1
            while r1 < len(seg_a) and not to[r1]:
                r1 += 1
            run = r1 - r0
            if run > len(M):
                bm = [bare(c) for c in M]
                g0 = la + 1 + r0
                for q in range(max(0, g0 - len(M)), min(len(A) - len(M), g0 + run) + 1):
                    if q != i1 and [bare(c) for c in A[q:q + len(M)]] == bm:
                        return {'kind': NOT_FOUND, 'reading': '', 'why': 'falta un tramo con otra copia del lema al lado'}
        return {'kind': OMITS, 'reading': '', 'why': 'omite'}

    # every repetition where the K words before the lemma and the K after it stand
    cands = []
    if len(L) >= K and len(R) >= K:
        lpos = [p for p in range(K - 1, len(Bl)) if Bl[p - K + 1:p + 1] == L[-K:]]
        rpos = [q for q in range(len(Bl) - K + 1) if Bl[q:q + K] == R[:K]]
        cands = [(i1 - 1, p, i2, q) for p in lpos for q in rpos if p < q and q - p - 1 <= len(M) + 8]
    if FUZZY_ANCHORS and not cands and len(L) >= K and len(R) >= K:
        # the neighbours spelt otherwise on the page (rattindivāni / rattidivāni, etamatthaṃ / etam
        # attham): the K words on each side, joined, alike from FUZZY up
        lj, rj = ''.join(L[-K:]), ''.join(R[:K])
        lpos = [p for p in range(K - 1, len(Bl)) if sim(lj, ''.join(Bl[p - K + 1:p + 1])) >= FUZZY]
        rpos = [q for q in range(len(Bl) - K + 1) if sim(rj, ''.join(Bl[q:q + K])) >= FUZZY]
        cands = [(i1 - 1, p, i2, q) for p in lpos for q in rpos if p < q and q - p - 1 <= len(M) + 8]
    if hint is not None:
        cands = [c for c in cands if abs(c[1] - hint) <= ANCHOR_NEAR]
    if IN_BOUNDS and bounds is not None and not wide:
        # the repetition must lie between the two page words the engine aligns on each side
        cands = [c for c in cands if c[1] >= bounds[0] and c[3] <= bounds[1]]
    if cands:
        said = [judge(*c) for c in cands]
        # plan 2a: the formula repeats and the page has one copy of the lemma fewer than the VRI between
        # the two words the engine aligns on each side, with no mark there: the copy is missing
        if (COPY_COUNT and not wide and bounds is not None and len(bounds) > 4 and not bound_marks
                and all(r['kind'] == HAS for r in said)):
            def copies(seq):
                return sum(1 for k in range(len(seq) - len(M) + 1) if list(seq[k:k + len(M)]) == M)
            lett_b = [k for k, c in enumerate(B) if c]
            lo_i, hi_i = bounds[0], bounds[1]
            if 0 <= lo_i < hi_i <= len(lett_b):
                on_page = copies([B[k] for k in lett_b[lo_i + 1:hi_i]])
                in_vri = copies(list(bounds[4]))
                if in_vri > on_page:
                    return {'kind': OMITS, 'reading': '', 'why': 'falta una copia del lema entre las vecinas',
                            'sitio': 'recuento de copias'}
        if len({r['kind'] for r in said}) == 1:
            return {**said[0], 'sitio': 'repeticiones de acuerdo'}
        if hint is not None:
            return {**said[min(range(len(cands)), key=lambda k: abs(cands[k][1] - hint))], 'sitio': 'repetición más cercana al motor'}
        return {'kind': NOT_FOUND, 'reading': '',
                'why': 'repeticiones con veredictos distintos: ' + '/'.join(sorted({r['kind'] for r in said}))}
    # failing that, the word alignment of the VRI context with the page (around `hint` if known)
    off, Bs = 0, Bl
    if hint is not None:
        off = max(0, hint - NEAR)
        Bs = Bl[off: hint + NEAR + len(M)]
    sm = difflib.SequenceMatcher(None, A, Bs, autojunk=False)
    pairs = [(blk.a + t, blk.b + t + off) for blk in sm.get_matching_blocks() for t in range(blk.size)]
    lefts = [p for p in pairs if p[0] < i1 and i1 - p[0] <= 15]
    rights = [p for p in pairs if p[0] >= i2 and p[0] - i2 <= 15]
    if not lefts or not rights:
        if BOUND_MARK and bound_marks:
            return {'kind': ABBREVIATES, 'reading': ' '.join(bound_marks), 'why': 'sin anclas, marca entre las vecinas'}
        if NOT_FOUND_MARK and hint is not None and idx:
            h = min(hint, len(idx) - 1)
            lo_t, hi_t = idx[max(0, h - 10)], idx[min(len(idx) - 1, h + 10)] + 1
            near = [t for t, _ in btoks[lo_t:hi_t] if is_mark(t)]
            if near:
                return {'kind': ABBREVIATES, 'reading': ' '.join(near), 'why': 'sin anclas, marca en el sitio'}
        return {'kind': NOT_FOUND, 'reading': '', 'why': 'sin ancla cerca a un lado'}
    best = None
    for la, lb in lefts:
        for ra, rb in rights:
            if rb <= lb or (rb - lb) > (ra - la) + 25:
                continue
            cost = (i1 - la) + (ra - i2) + abs((rb - lb) - (ra - la))
            if hint is not None:
                if abs(lb - hint) > NEAR - 10:
                    continue
                cost += abs(lb - hint) / 4
            if best is None or cost < best[0]:
                best = (cost, la, lb, ra, rb)
    if best is None:
        return {'kind': NOT_FOUND, 'reading': '', 'why': 'anclas cruzadas o demasiado separadas'}
    return {**judge(*best[1:]), 'sitio': 'alineamiento'}


# ───────────────────────────────────────────────── from a verifier's claim
def page_text(edition: str, nikaya: str, unit: str, ref: str) -> str:
    """The cited page as printed (stops, marks and numbers kept), with the end of the previous page
    and the start of the next, as `verify._page` reads it."""
    from foureditions.apparatus import xml_notes
    t = xml_notes.page({'edicion': edition, 'nikaya': nikaya, 'unidad': unit,
                        'referencias': {edition: ref}, 'aparato': False})
    if t.get('falta'):
        return ''
    return ' '.join(t.get(k) or '' for k in ('anterior', 'texto', 'siguiente'))


#: how the site is placed on the page: 'optimal' (`verify._optimal_mapping`, minimum edit distance:
#: does not jump to another repetition of a formula) or 'blocks' (`verify._mapping`, difflib's blocks)
HINT = 'blocks'      # plan 2g 'mid' measured 2026-12-08: bank 3 right, 3 wrong; fabricated controls 2 → 7 false omits


def hint_of(span: list, ia: int, ip: int, page: str) -> int | None:
    """Where the engine's word alignment of the VRI span with the page puts the site `span[ia:ip]`,
    among the page's lettered words: just after the page word aligned to the nearest VRI word before
    the lemma (or before the one after it); None if neither is within 40."""
    from foureditions.verification import verify as ve
    lettered = tuple(c for _, c in tokens(page) if c)
    B = tuple(canon(w) for w in span)
    if HINT == 'mid':
        # plan 2g: halfway between the page words aligned to the nearest VRI word on each side
        mapa = ve._mapping(B, lettered)
        left = next((i for i in range(ia - 1, max(-1, ia - 41), -1) if i in mapa), None)
        right = next((i for i in range(ip, min(len(B), ip + 40)) if i in mapa), None)
        if left is not None and right is not None and mapa[right] > mapa[left]:
            return (mapa[left] + 1 + mapa[right]) // 2
    if HINT in ('blocks', 'mid'):
        mapa = ve._mapping(B, lettered)
        near = [i for i in mapa if abs(i - ia) <= 40]
        if not near:
            return None
        i0 = min(near, key=lambda i: (abs(i - ia), i))
        return max(0, mapa[i0] - (i0 - ia))
    mapa = ve._mapping(B, lettered) if HINT == 'blocks-left' else ve._optimal_mapping(B, lettered)
    left = next((i for i in range(ia - 1, max(-1, ia - 41), -1) if i in mapa), None)
    if left is not None:
        return mapa[left] + 1
    right = next((i for i in range(ip, min(len(B), ip + 40)) if i in mapa), None)
    return None if right is None else max(0, mapa[right] - (right - ia))


def bounds_of(span: list, ia: int, ip: int, page: str) -> tuple | None:
    """`(left, right, VRI words between)`: the page's lettered indices of the words the engine's
    alignment (`verify._mapping`) gives to the nearest VRI words before and after the lemma
    `span[ia:ip]` (each within 40); None if one side has none."""
    from foureditions.verification import verify as ve
    lettered = tuple(c for _, c in tokens(page) if c)
    mapa = ve._mapping(tuple(canon(w) for w in span), lettered)
    left = next((i for i in range(ia - 1, max(-1, ia - 41), -1) if i in mapa), None)
    right = next((i for i in range(ip, min(len(span), ip + 40)) if i in mapa), None)
    wide = False
    if BOUNDS_WIDE and (left is None) != (right is None):
        # the page abbreviates so much that one side has no aligned word within 40: look on that
        # side up to BOUNDS_WIDE; such bounds serve the mark between the neighbours only
        wide = True
        if left is None:
            left = next((i for i in range(ia - 1, max(-1, ia - BOUNDS_WIDE - 1), -1) if i in mapa), None)
        else:
            right = next((i for i in range(ip, min(len(span), ip + BOUNDS_WIDE)) if i in mapa), None)
    if left is None or right is None or mapa[right] <= mapa[left]:
        return None
    return (mapa[left], mapa[right], right - left - 1, wide, tuple(canon(w) for w in span[left + 1:right]))


@functools.lru_cache(maxsize=16)
def _raw(name: str) -> str:
    import io, os
    from foureditions.apparatus import xml_notes
    if not name.endswith('.xml'):
        name += '.mul.xml'
    return io.StringIO(open(os.path.join(xml_notes.XML, name), 'rb').read().decode('utf-16'), newline=None).read()


_UDDANA = re.compile(r'(?:<[^>]*>|\s)*(?:tass|tatr|vagg|tass\w* )?\w*uddān', re.I)


def in_summary_verse(raw: str, site: int) -> bool:
    """Is this position in a VRI summary verse (uddāna): its «Tassuddānaṃ» paragraph, or a verse
    paragraph (`gatha…`) reached going back through verse paragraphs only from one?"""
    from foureditions.apparatus import collated as C
    i = raw.rfind('<p ', 0, site)
    for _ in range(12):
        if i < 0:
            return False
        m = C._P_REND.match(raw, i)
        body = raw[raw.find('>', i) + 1:]
        if _UDDANA.match(body):
            return True
        if not m or not m.group(1).startswith('gatha'):
            return False
        i = raw.rfind('<p ', 0, i)
    return False


def in_title(p: dict, lemma: str) -> bool:
    """The engine's own test for a VRI title or colophon (`collated._in_title`, `closing_ordinal`),
    and the summary verses it does not cover."""
    from foureditions.apparatus import collated as C
    raw = _raw(p['archivo'])
    return (C._in_title(raw, p['_ini']) or C.closing_ordinal(raw, p['_fin'], lemma)
            or in_summary_verse(raw, p['_ini']))


@functools.lru_cache(maxsize=1)
def _reviewed() -> dict:
    """The set-aside omissions judged by hand on the page (`data/support/silencio-revisado.json`):
    (unit, base position of the lemma's last word, witness) → verdict. Jorge 2026-12-08: the few the
    rules get wrong are a fixed list. By place and not by note number since 2026-12-22
    (`unknown.by_place`)."""
    import json
    import os
    from foureditions.apparatus.unknown import by_place
    from foureditions.config.runtime import project_path
    path = project_path('data', 'support', 'silencio-revisado.json')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return by_place(json.load(f)['casos'])


def _by_hand(unit: str, position, lemma: str, witness: str) -> dict | None:
    """The verdict given by hand at that place, while the lemma is still the one it was read on
    (one of the two ends with the other)."""
    from foureditions.apparatus.unknown import letters
    c = _reviewed().get((unit, int(position), witness)) if REVIEWED and position is not None else None
    ours, theirs = letters(lemma), letters((c or {}).get('lema') or '')
    return c if c and ours and theirs and (ours.endswith(theirs) or theirs.endswith(ours)) else None


def of_claim(p: dict) -> dict:
    """`classify` for a verifier's omission claim `p` (`verify.Claim`: file, `_wi`, lemma words,
    edition, its page reference): the VRI words around the lemma, the page as printed, and the site
    by the engine's alignment."""
    from foureditions.verification import verify as ve
    if REVIEWED and p.get('archivo') and p.get('_fin') is not None:
        from foureditions.apparatus.unknown import site_of
        lemma, position = site_of(_raw(p['archivo'])[p['_ini']:p['_fin']])
        c = _by_hand(p.get('unidad'), position, lemma, p.get('edicion'))
        if c:
            return {'kind': c['veredicto'], 'reading': c.get('lectura', ''),
                    'why': 'revisado a mano'}
    ref = (p.get('referencias') or {}).get(p['edicion'])
    if not ref:
        return {'kind': NOT_FOUND, 'reading': '', 'why': 'sin página del testigo'}
    page = page_text(p['edicion'], p['nikaya'], p['unidad'], ref)
    if not page:
        return {'kind': NOT_FOUND, 'reading': '', 'why': 'la página no se pudo leer'}
    span, ia, ip = ve.tramo(p)
    if ia < 1 or ip > len(span):
        return {'kind': NOT_FOUND, 'reading': '', 'why': 'el lema no está en el tramo de la VRI'}
    W = ve._index(p['archivo'])[0]
    wi, n = p['_wi'], ip - ia
    if TITLES and in_title(p, ' '.join(W[wi - n: wi])):
        return {'kind': TITLE, 'reading': '', 'why': 'título o colofón de la VRI'}
    return classify(W[max(0, wi - n - CONTEXT): wi - n], W[wi - n: wi], W[wi: wi + CONTEXT], page,
                    p['edicion'], hint_of(span, ia, ip, page), bounds_of(span, ia, ip, page))


# ───────────────────────────────────────────────── the card's file
#: The verdicts the card reads (`apparatus/unknown.py`, Jorge 2026-12-08: «conectar»): every SN
#: set-aside omission of Eᵉ, Cᵉ, Sᵉ and Kᵉ, through `of_claim` (the hand-checked list first). Only the
#: SN: the bank and the list that measure this module are SN.
VERDICTS = ('editorial', 'cotejo', 'silencio-veredictos.json')
VERDICT_WITNESSES = ('Ee', 'Ce', 'Se', 'Ke')
_SN_FILES = ('s0301m', 's0302m', 's0303m', 's0304m', 's0305m')
_SIGLUM = {'Ee': 'Eᵉ', 'Ce': 'Cᵉ', 'Se': 'Sᵉ', 'Ke': 'Kᵉ'}


@functools.lru_cache(maxsize=1)
def _population() -> dict:
    """(unit, note number) → (the XML note's claim, its file), SN only."""
    from foureditions.apparatus import xml_notes
    from foureditions.verification import verify as ve
    out = {}
    for f in _SN_FILES:
        name = f + '.mul.xml'
        for p in ve._enrich(xml_notes.population_of(name, _raw(name))):
            if not p['aparato']:
                out.setdefault((p['unidad'], p['nota']), (p, name))
    return out


def _page_ref(witness: str, base: dict, name: str, note: dict) -> str | None:
    from foureditions.apparatus import collated as C
    if witness in ('Ee', 'Se'):
        m = re.search(r'page-%s="([^"]+)"' % C._PAGE_OF[witness], _raw(name)[base['_ini']:base['_fin'] + 2000])
        if m and '.' in m.group(1):
            a, b = m.group(1).split('.', 1)
            return f'{a}.{int(b)}' if b.isdigit() else None
        return None
    cita = (note.get('paginas') or {}).get(witness)
    return C.bjt_page(cita) if witness == 'Ce' else C.ke_page(cita)


def verdict_of(unit: str, n: int, witness: str, k, acta: dict) -> dict:
    """The verdict for one set-aside omission: `nota`, `testigo`, `lema`, `posicion` (the base
    position of the lemma's last word, by which the card finds it), `veredicto`, `lectura`, `por`. `acta`: the unit's collation notes by `_k`; `k`: this note's."""
    from foureditions.verification import verify as ve
    nt = acta.get(k) or {}
    lema = nt.get('_lema_cotejo') or nt.get('lema') or ''
    row = {'nota': f'{unit}|{n}', 'testigo': witness, 'lema': lema, 'posicion': nt.get('posicion')}
    hand = _by_hand(unit, nt.get('posicion'), lema, witness)
    if hand:
        return {**row, 'veredicto': hand['veredicto'], 'lectura': hand.get('lectura', ''),
                'por': 'revisado a mano'}
    found = _population().get((unit, n))
    if not found:
        return {**row, 'veredicto': NOT_FOUND, 'lectura': '', 'por': 'sin la nota del XML'}
    base, name = found
    lw = ve.words(lema)
    W, wi = base['_W'], base['_wi']
    if not lw or [ve.letters(x) for x in W[wi - len(lw):wi]] != [ve.letters(x) for x in lw]:
        return {**row, 'veredicto': NOT_FOUND, 'lectura': '', 'por': 'el lema no casa con la VRI'}
    ref = _page_ref(witness, base, name, nt)
    if not ref:
        return {**row, 'veredicto': NOT_FOUND, 'lectura': '', 'por': 'sin página del testigo'}
    sig = _SIGLUM[witness]
    p = ve.Claim(dict(base))
    p.update(sigla=sig, edicion=witness, clausula=f'{sig} absent',
             texto=f"{(lema + '] ') if len(lw) > 1 else ''}{sig} absent",
             clase='omisión', lectura=None, aparato=False, direccion={},
             referencias={**base['referencias'], witness: ref})
    r = of_claim(p)
    return {**row, 'veredicto': r['kind'], 'lectura': r.get('reading', ''), 'por': r.get('why', '')}


def _unit_verdicts(args) -> list:
    unit, items = args
    from foureditions.apparatus import collated as C
    try:
        acta = {nt['_k']: nt for nt in C.aparato(unit)['acta']['notas']}
    except Exception:                       # no collation for the unit: the page is still read
        acta = {}
    out = []
    for n, witness, k in items:
        try:
            out.append(verdict_of(unit, n, witness, k, acta))
        except Exception as e:              # one bad page does not stop the file
            out.append({'nota': f'{unit}|{n}', 'testigo': witness, 'lema': '', 'veredicto': NOT_FOUND,
                        'lectura': '', 'por': f'error: {type(e).__name__}'})
    return out


def verdicts(units: set = None, workers: int = 3, sidecar: str = None) -> list:
    """Every SN set-aside omission of the sidecar (`collated.XML_NOTES`, or `sidecar`), or those of
    `units`."""
    import collections
    import json
    import multiprocessing
    from foureditions.apparatus import collated as C
    with open(sidecar or C.XML_NOTES, encoding='utf-8') as fh:
        side = json.load(fh)
    by = collections.defaultdict(list)
    for key, e in side.items():
        unit, _, n = key.rpartition('|')
        if not unit.startswith('SN ') or (units and unit not in units):
            continue
        for w, a in (e.get('apartan') or {}).items():
            if w in VERDICT_WITNESSES and (a.get('que') or {}).get('silencio') == 'om.':
                by[unit].append((int(n), w, e.get('k')))
    _population()
    jobs = sorted(by.items())
    if workers > 1 and len(jobs) > 1:
        with multiprocessing.get_context('fork').Pool(workers) as pool:
            rows = [r for rs in pool.map(_unit_verdicts, jobs) for r in rs]
    else:
        rows = [r for job in jobs for r in _unit_verdicts(job)]
    return sorted(rows, key=lambda r: (r['nota'], r['testigo']))


def main(argv: list = None) -> None:
    """`python -m foureditions.verification.silence [--out PATH] [--sidecar PATH] [UNIT ...]`: writes the card's
    verdicts (`VERDICTS`), or those of the units given."""
    import argparse
    import collections
    import json
    from foureditions.config.runtime import project_path
    ap = argparse.ArgumentParser()
    ap.add_argument('units', nargs='*')
    ap.add_argument('--out')
    ap.add_argument('--sidecar', help='the notes sidecar (default `collated.XML_NOTES`)')
    ap.add_argument('--workers', type=int, default=3)
    a = ap.parse_args(argv)
    rows = verdicts(set(a.units) or None, a.workers, a.sidecar)
    out = a.out or project_path(*VERDICTS)
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump({'descripcion': 'Omisiones apartadas del SN (Eᵉ, Cᵉ, Sᵉ, Kᵉ) leídas en la página del '
                   'testigo por `verification/silence.py` (la lista revisada a mano primero). La tarjeta '
                   '(`apparatus/unknown.py`) cambia «omits» por lo que dice el veredicto; NOT_FOUND la '
                   'deja como está. Se aplica por el sitio (`posicion`: la última palabra del lema en la '
                   'base cotejada) y solo si la nota sigue teniendo ese lema.',
                   'veredictos': rows}, fh, ensure_ascii=False, indent=1)
    print(out, len(rows), dict(collections.Counter(r['veredicto'] for r in rows).most_common()))


def _run_as_main():
    main()


if __name__ == '__main__':
    _run_as_main()
