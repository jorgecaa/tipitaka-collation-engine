# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Makes `data/units/patthana-ventanas.json` (`patthana_windows`; docs/PLAN-patthana.md, phase 1).

    python -m foureditions.alignment.patthana_windows_build [--salida FILE] [--dudosas FILE]

Not part of the collation, which only reads the file.

1. **Sections, from the headings of the VRI**: a unit of the XML, a tika or duka, the term of it
   (`kusalapadaṃ`) where the VRI divides by terms, a chapter (vāra) and a mode. A heading that
   repeats the current one (the counts come under their own «1. Paccayānulomaṃ») opens nothing. At the first paragraph of a unit there is always a cut: the
   headings the VRI prints at the foot of the previous paragraph stay with the previous unit, as
   in the XML, and name the first section of the next.
2. **Where each edition has that cut.** Its text is aligned with the base by syllables, since Cᵉ
   divides words otherwise, between groups of them that occur once in both. The cut falls after the last word
   that matches before it and not after the first that matches behind it. Between the two,
   the edition's own title or closing decides (`título`); without one, if the
   words on both sides match and nothing is left between them, they do (`texto`); if not, the
   first words of the section, printed once near there, do; and if not, the place is an
   estimate (`estimado`) and the section goes to the list of doubtful ones. A cut without a
   title goes back to the first time the section's opening formula is printed. And no cut parts a
   sentence: the closing of a section («… niṭṭhitaṃ») stays in it, and the number of a formula or a
   loose denial (`na hetu`, Cᵉ) goes with the word behind it (`_whole`).
3. **A section without text in an edition is declared**: `abreviada` if the edition says there
   that it leaves something out, `no impresa` if it does not.
4. **Corrections by hand**: `editorial/cotejo/patthana-ventanas-excepciones.json`, applied last,
   each with its date and its reason; they survive a new build.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.patthana_windows_build')

import argparse
import bisect
import collections
import json
import os
import re

from foureditions.alignment import pali_norm as pn
from foureditions.alignment import patthana_windows as w
from foureditions.config.runtime import project_path, workspace_root

EXCEPTIONS = project_path('editorial', 'cotejo', 'patthana-ventanas-excepciones.json')
#: D3 (Jorge, 2026-12-24): the head of this file, in no unit, goes on with Paṭṭh IV.1
CONTINUES = {'abh03m10': 'Paṭṭh IV.1'}
#: What is aligned, where an edition does not carry the whole work: units of the base (the
#: first tika of Paṭṭh I.3 alone, `None` for all of a unit) and volumes. The PTS prints whole the
#: Kusalattika (Tikap I and II) and the first half of the dukas (Dukap, to the last of Paṭṭh III.1);
#: its Tikap III is excerpts and summaries in English, placed by hand (`EXCEPTIONS`). Of the
#: Cambodian edition there are three volumes, to the end of Paṭṭh I.3.
PARTS = {'pts': (({'Paṭṭh I.1': None, 'Paṭṭh I.2': None, 'Paṭṭh I.3': (None, 'kusalattikaṃ')},
                  ('Tikap I', 'Tikap II')),
                 ({'Paṭṭh III.1': None}, ('Dukap',))),
         'ke': (({'Paṭṭh I.1': None, 'Paṭṭh I.2': None, 'Paṭṭh I.3': None}, w.KE_FILES),)}
GRAM = 14                # syllables of a group that ties the two texts
NEAR, SOLID = 12, 8      # words looked at on each side of a cut, and how many must match
OPENING, ALIKE = 7, 0.85 # first words of a section's text, and how much of them must be there
SAME, FAR = 0.95, 400    # the same formula, and how many words back its first time is looked for
LOOK_BACK, LOOK_AHEAD = 4, 40        # words around the two sides where they are looked for

_HEADING = ('title', 'subhead', 'chapter')
_NUMBER = re.compile(r'^\(?\d[\d.\-]*\)?[\s\-.]*')
_CONDITION = r'(?:patica|sahajata|pacaya|nisaya|samsatha|sampayuta|panha)'
_MATRIX = re.compile(r'(?:duka|tika)m$|(?:dukani|dukadi|tikadi|gochakam|gochakani|dvayam)$')
_VARA = re.compile(rf'{_CONDITION}(?:vara|varadi|varo|vare)$|^varasatakam$|^pucavaro$')
_MODE = {'anulomam': 'anuloma', 'pacaniyam': 'paccanīya', 'pacaniyudharo': 'paccanīya',
         'anulomapacaniyam': 'anulomapaccanīya', 'pacaniyanulomam': 'paccanīyānuloma',
         'anulomadi': 'los cuatro'}
_CLOSES = re.compile(r'(?:nithit|samat|nithit)')
_LEAVES_OUT = re.compile(r'…|\bpe\b|sadis|vitthār|kātabb|gaṇetabb|gahetabb|saṃkhitt|saṅkhitt|evaṃ|yathā')


_SYLLABLE = re.compile(r'[^aiueo]*[aiueo]|[^aiueo]+$')


def fold(s: str) -> str:
    """Letters alone, without length, doubles or aspiration of the nasal: to compare, never to print."""
    s = re.sub(r'[^a-zāīūṃñṅṇṭḍḷ]', '', s.lower().replace('ṁ', 'ṃ')).replace('cch', 'ch')
    s = re.sub(r'(.)\1', r'\1', re.sub(r'[ñṅṇnm](?=[kgcjṭḍtdpbs])', 'ṃ', s))
    return re.sub(r'(.)\1', r'\1', s.translate(str.maketrans('āīūṃñṅṇṭḍḷ', 'aiumnnntdl')))


def syllables(x: w.Stream, a: int, b: int) -> tuple:
    """`(words, syllables)`, in parallel: the text cut after each vowel, whatever its division into
    words, which differs from one edition to another (`na hetuyā`, `neva vipāka na vipākadhamma`)."""
    where, out = [], []
    for k in range(a, b):
        for z in _SYLLABLE.findall(fold(x.words[k])):
            where.append(k)
            out.append(z)
    return where, out


# ─────────────────────────────────────────────── 1. sections of the base
def heading(kind: str, text: str):
    """`('matrix' | 'vara' | 'mode', name)` if a block of the VRI opens a section."""
    if kind not in _HEADING:
        return None
    name = _NUMBER.sub('', text).strip().rstrip('.')
    f = fold(name)
    if kind != 'subhead' and _NUMBER.match(text) and _MATRIX.search(f):
        return 'matrix', name
    if kind != 'subhead' and f.endswith('padam'):
        return 'pada', name
    if _VARA.search(f):
        return 'vara', name
    mode = 'los cuatro' if f == 'pacayacatukam' else _MODE.get(re.sub('^pacaya', '', re.sub('^pacayanulom', 'anulom', f)))
    return ('mode', mode) if mode else None


def before_the_first(f: str) -> list:
    """The headings a file prints before its first numbered paragraph: they belong to no passage
    of the reader (`vri.PART_BY_TITLE`), and name the first section."""
    from foureditions.sources import vri
    out = []
    for p in vri._tree(vri.file(f).filename).iter():
        if p.tag not in ('p', 'head'):
            continue
        if p.get('n') or p.get('rend') == 'bodytext':
            break
        text = pn.normalize(''.join(p.itertext()), 'vri')
        h = heading(p.get('rend') or '', text)
        if h:
            if h[0] == 'matrix':
                out = []
            out.append(h)
    return out


def unit_starts(x: w.Stream) -> list:
    """`[(first word, unit)]`: each paragraph of the base belongs to one unit."""
    from foureditions.alignment import collate as co
    from foureditions.sources import vri
    table, order = co._units(), {}
    for f in w.VRI_FILES:
        for k, p in enumerate(vri.paragraphs(f)):
            order[id(p)] = (f, k)
    of = {}
    for i, u in enumerate(table):
        if u.get('book') == 'Paṭṭh' and u.get('cst'):
            for p in co._vri_span(table, i):
                where = order[id(p)]
                if where in of:
                    raise w.WindowsError(f'{where}: en dos unidades, {of[where]} y {u["id"]}')
                of[where] = u['id']
    out, last = [], None
    for place, _, _, first in x.pieces:
        f, k, _ = place.split(':')
        unit = of.get((f, int(k))) or CONTINUES.get(f)
        if unit is None:
            raise w.WindowsError(f'{place}: en ninguna unidad')
        if unit != last:
            out.append((first, unit))
            last = unit
    return out


def base_sections(x: w.Stream) -> list:
    """The cuts of the base, in order: `{unidad, matriz, pada, capítulo, modo, a, b, titles}`."""
    starts, opening = dict(unit_starts(x)), {f + ':0:0': f for f in w.VRI_FILES}
    now = {'matrix': None, 'pada': None, 'vara': None, 'mode': None}
    out, run, unit = [], None, None

    def open_at(word, titles):
        if out and out[-1]['a'] == word:
            out.pop()
        out.append({'unidad': unit, 'matriz': now['matrix'], 'pada': now['pada'], 'capítulo': now['vara'],
                    'modo': now['mode'], 'a': word, 'titles': titles})

    for k, (place, page, kind, first) in enumerate(x.pieces):
        for what, name in before_the_first(opening[place]) if place in opening else ():
            now[what] = name
            run = run or [first, []]
            run[1].append((what, name))
        if first in starts:
            unit = starts[first]
            if unit in ('Paṭṭh I.1', 'Paṭṭh I.2'):
                now = dict.fromkeys(now)
            if run and out and out[-1]['a'] == run[0]:
                out.pop()                        # headings alone: they stay where they are printed
            titles = run[1] if run else []
            open_at(first, titles)
            run = [first, titles] if kind in _HEADING else None
        text = ' '.join(x.words[first:x.end(k)])
        h = heading(kind, text)
        if h is None:
            if kind not in _HEADING and kind != 'centre':
                run = None                       # text: the run of headings is over
            continue
        what, name = h
        if what == 'mode' and name == now['mode']:
            continue
        if what == 'vara' and name == now['vara'] and run is None and now['mode'] is None:
            continue
        now[what] = name
        if what == 'matrix':
            now['pada'] = now['vara'] = now['mode'] = None
        elif what == 'vara':
            now['mode'] = None
        run = run or [first, []]
        run[1].append((what, name))
        open_at(run[0], run[1])
    for s, t in zip(out, out[1:] + [{'a': len(x.words)}]):
        s['b'] = t['a']
        k = x.piece(s['a'])                      # the first word of its text, past the headings
        while x.pieces[k][2] in _HEADING and x.end(k) < s['b']:
            k += 1
        s['texto'] = x.pieces[k][3]
    return out


# ─────────────────────────────────────────────── 2. the alignment
def _pairs(a: list, b: list) -> list:
    """`[(i, j)]` of syllables that match, in order: between groups that occur once in both, the
    shortest edit of what is left."""
    from rapidfuzz.distance import Levenshtein

    def once(ws):
        c = collections.defaultdict(list)
        for i in range(len(ws) - GRAM + 1):
            c[tuple(ws[i:i + GRAM])].append(i)
        return {g: v[0] for g, v in c.items() if len(v) == 1}

    ga, gb = once(a), once(b)
    ties = sorted((i, gb[g]) for g, i in ga.items() if g in gb)
    tails, where, back = [], [], {}                 # the longest run of ties in the same order
    for n, (_, j) in enumerate(ties):
        k = bisect.bisect_left(tails, j)
        tails[k:k + 1], where[k:k + 1] = [j], [n]
        back[n] = where[k - 1] if k else None
    n, chain = (where[-1] if where else None), []
    while n is not None:
        chain.append(ties[n])
        n = back[n]
    chain = chain[::-1]
    # a tie far from its neighbours' diagonal is a chance one
    chain = [t for k, t in enumerate(chain) if not 0 < k < len(chain) - 1
             or min(abs((t[1] - t[0]) - (u[1] - u[0])) for u in (chain[k - 1], chain[k + 1])) < 1500]
    ids, pairs, i0, j0 = {}, [], 0, 0

    def fill(i1, j1):
        A = [ids.setdefault(z, len(ids)) for z in a[i0:i1]]
        B = [ids.setdefault(z, len(ids)) for z in b[j0:j1]]
        for o in Levenshtein.opcodes(A, B):
            if o.tag == 'equal':
                pairs.extend((i0 + o.src_start + d, j0 + o.dest_start + d)
                             for d in range(o.src_end - o.src_start))

    for i, j in chain:
        if i >= i0 and j >= j0:
            if i > i0 or j > j0:
                fill(i, j)
            pairs.append((i, j))
            i0, j0 = i + 1, j + 1
    fill(len(a), len(b))
    return pairs


def align(x: w.Stream, y: w.Stream, a0: int, a1: int, b0: int, b1: int) -> dict:
    """`{word of the base: (first, last word of the edition that match it)}`: the words with half
    of their syllables or more in place, without the matches that stand alone."""
    (wa, A), (wb, B) = syllables(x, a0, a1), syllables(y, b0, b1)
    long, found = collections.Counter(wa), {}
    pairs = _pairs(A, B)
    for n, (i, j) in enumerate(pairs):
        near = pairs[max(0, n - 12):n + 13]
        if sum(1 for p, q in near if abs(p - i) <= 24 and abs(q - j) <= 48) >= 14:
            found.setdefault(wa[i], []).append(wb[j])
    return {k: (js[0], js[-1]) for k, js in found.items()
            if 2 * len(js) >= long[k] and js[-1] - js[0] < 6}


# ─────────────────────────────────────────────── 3. the cut in each edition
_ANY_MATRIX = re.compile(r'(?:duk|tik)(?:am?|e|ani|adi)$')
_SENTENCE_END = re.compile(r'[.:)…]$')


def _is_title(titles: list, kind: str, text: str, edition: str) -> bool:
    """Is this piece of an edition the title of what the base opens here?"""
    f = fold(text)
    if not f or _CLOSES.search(f) or 'sadis' in f or len(text.split()) > 8:
        return False
    if edition == 'ms':
        return kind == 'title'                  # its layout says so
    f = re.sub('m$', '', f)
    for what, name in titles:
        t = re.sub('m$', '', fold(name))
        if what == 'matrix' and _ANY_MATRIX.search(f) and len(text.split()) <= 4:
            return True
        if what == 'vara' and t[:9] in f and 'var' in f and len(f) < len(t) + 12:
            return True
        if what == 'pada' and t[:-4] in f and len(f) < len(t) + 6:
            return True
        if what == 'mode' and re.sub('^pacaya(?=anulom|pacaniy)', '', re.sub('^pacayanulom', 'anulom', f)) \
                == re.sub('m$', '', fold(name)):
            return True
    return False


#: headings the VRI prints in the body of a section and the other editions leave out
_HEADWORDS = {fold(t) for t in ('hetupaccayo', 'nahetupaccayo', 'hetudukaṃ', 'nahetudukaṃ', 'paṭiccavārādi',
                                'vibhaṅgavāro', 'paccayapaccanīyaṃ', 'paccayānulomaṃ')}


def _wanted(x: w.Stream, s: dict) -> tuple:
    """The syllables of the first words of a section's text, without the VRI's own headings."""
    start = s['texto']
    while start < s['b'] - 1 and (fold(x.words[start]) in _HEADWORDS
                                  or re.fullmatch(r'\W*[\d-]+\W*', x.words[start])):
        start += 1
    return start, syllables(x, start, min(s['b'], start + OPENING))[1]


def _alike(y: w.Stream, q: int, want: list) -> float:
    from rapidfuzz.distance import Indel
    if not re.search(r'\w', y.words[q]):
        return 0.0                               # a loose punctuation mark opens nothing
    have = syllables(y, q, min(len(y.words), q + 2 * OPENING))[1][:len(want)]
    return Indel.normalized_similarity(want, have) if have and have[0] == want[0] else 0.0


def _opening(x: w.Stream, y: w.Stream, s: dict, lo: int, hi: int):
    """Where, between two words of the edition, the first words of the section's text are printed:
    the place that has them best; None if none does. Of several that have them equally, the first,
    if the section opens with a formula; none, if it opens with numbers, which are repeated."""
    start, want = _wanted(x, s)
    if len(want) < 8:
        return None
    best = [(round(r, 3), -q) for q in range(lo, min(hi + 1, len(y.words))) if (r := _alike(y, q, want))]
    best.sort(reverse=True)
    if not best or best[0][0] < ALIKE:
        return None
    if len(best) > 1 and best[1][0] == best[0][0] and 'dham' not in ' '.join(
            map(fold, x.words[start:start + OPENING])):
        return None
    return -best[0][1]


def cuts(x: w.Stream, y: w.Stream, secs: list, match: dict, b0: int, b1: int) -> list:
    """`[(first word in the edition, evidence, words left between the two sides)]` of each section."""
    keys = sorted(match)
    out, floor = [], b0
    for s in secs:
        a = s['a']
        k = bisect.bisect_left(keys, a)
        lo = match[keys[k - 1]][1] + 1 if k else b0
        hi = match[keys[k]][0] if k < len(keys) else b1
        lo, hi = max(lo, floor), max(hi, floor)
        before = sum(1 for i in keys[max(0, k - NEAR):k] if a - i <= NEAR + 4)
        after = sum(1 for i in keys[k:k + NEAR] if i - s['texto'] < NEAR + 8)
        title = closing = None
        ends = [q for q in range(lo, hi + 1) if q == b0 or q >= b1 or q in y.starts
                or _SENTENCE_END.search(y.words[q - 1])]
        p = y.piece(lo) if lo < b1 else len(y.pieces)
        while p < len(y.pieces) and y.pieces[p][3] <= hi:
            first, end = y.pieces[p][3], y.end(p)
            text = ' '.join(y.words[first:end])
            if first >= lo and _is_title(s['titles'], y.pieces[p][2], text, y.edition):
                title = first
                break
            if lo < end <= hi and _CLOSES.search(fold(text)) and len(text.split()) < 9:
                closing = end
            p += 1
        solid = before >= SOLID and after >= SOLID
        # where what is left between the two sides has the first word of the section's text
        word = fold(x.words[s['texto']])
        own = [q for q in range(lo, min(hi + 1, b1)) if fold(y.words[q]) == word]
        own = own[-1] if own else None
        if own is not None and own > lo and re.fullmatch(r'\W*\d+\W*', y.words[own - 1]):
            own -= 1                             # its number goes with it
        if title is not None:
            at, how = title, 'título'
        elif closing is not None:
            at, how = closing, 'título'
        elif solid and (hi == lo or hi - lo <= NEAR and hi in ends):
            # what is left over closes the previous section: the next begins at a sentence that matches
            at, how = hi, 'texto'
        elif own is not None and hi - lo <= NEAR and max(before, after) >= SOLID:
            at, how = own, 'texto'
        elif (q := _opening(x, y, s, max(floor, lo - LOOK_BACK), min(b1, hi + LOOK_AHEAD))) is not None:
            p = y.piece(q)                       # its title, if the edition prints one above it
            while p and y.pieces[p][3] == q and y.pieces[p - 1][3] >= floor and _is_title(
                    s['titles'], y.pieces[p - 1][2], ' '.join(y.words[y.pieces[p - 1][3]:q]), y.edition):
                p, q = p - 1, y.pieces[p - 1][3]
            at, how = q, 'texto'
        else:
            u = a - 1 - keys[k - 1] if k else 0
            v = keys[k] - a if k < len(keys) else 0
            at = lo + round((hi - lo) * u / (u + v)) if u + v else hi
            at, how = (min(ends, key=lambda z: abs(z - at)) if ends else at), 'estimado'
        floor = at
        out.append((at, how, hi - lo))
    return out


def _first_time(x: w.Stream, y: w.Stream, secs: list, found: list) -> list:
    """The cuts without a title, moved back to the first time the section's opening formula is
    printed: the alignment can take a later one, and leave the first in the section before. Only
    where that section has no such formula in the base."""
    out = list(found)
    for n in range(1, len(secs)):
        (at, how, left), before = out[n], out[n - 1][0]
        start, want = _wanted(x, secs[n])
        if how == 'título' or len(want) < 14 or 'dham' not in ' '.join(
                map(fold, x.words[start:start + OPENING])):
            continue
        prior = secs[n - 1]
        if any(_alike(x, q, want) >= SAME for q in range(prior['texto'], prior['b'])):
            continue
        for q in range(max(before + 1, at - FAR), at):
            if _alike(y, q, want) >= SAME:       # the first word can be the last of what precedes
                q = max(range(q, min(q + 4, at + 1)), key=lambda z: (_alike(y, z, want), -z))
                out[n] = (q, 'texto', left)
                break
    return out


def _on_the_title(y: w.Stream, found: list) -> list:
    """In Mᵉ, whose layout marks the titles, a cut a few words before one goes to it."""
    out = list(found)
    for n, (at, how, left) in enumerate(found):
        top = found[n + 1][0] if n + 1 < len(found) else len(y.words)
        k = y.piece(at) + 1
        if y.pieces[k - 1][2] != 'title' and k < len(y.pieces) and y.pieces[k][2] == 'title' \
                and y.pieces[k][3] - at <= SOLID and y.pieces[k][3] < top:
            out[n] = (y.pieces[k][3], 'título', left)
    return out


#: the last word of a closing; `sammattaniyata` is not one
_CLOSED = re.compile(r'nithit|^samatam$')


def _closing(st: w.Stream, at: int, top: int) -> int:
    """The word after the closings of what precedes («… niṭṭhitaṃ») that begin at a word, or itself."""
    k = at
    while k < min(at + 9, top):
        if _CLOSED.search(fold(st.words[k])):
            k += 1
            while k < top and not re.search(r'\w', st.words[k]):
                k += 1                           # Kᵉ sets its stops apart
            return _closing(st, k, top)
        if _SENTENCE_END.search(st.words[k]):
            break
        k += 1
    return at


def _whole(x: w.Stream, y: w.Stream, secs: list, found: list, b1: int) -> list:
    """The cuts moved off the middle of a sentence. The base's headings are like the words of the
    edition's closing of the section before, and the alignment takes one for the other."""
    out = list(found)
    for n in range(1, len(secs)):
        (at, how, left), before = out[n], out[n - 1][0]
        top = found[n + 1][0] if n + 1 < len(found) else b1
        if at >= top:
            continue                             # no text in it
        a = secs[n]['a']
        end = _closing(y, at, top)
        if at < end < top and _closing(x, a, secs[n]['b']) == a:
            out[n] = (end, 'título', left)
            continue
        if at - 1 <= before:
            continue
        last, prior = y.words[at - 1], y.words[at - 2]
        number = re.fullmatch(r'\(?\d[\d.\-]*\.\)?', last) and (
            y.edition != 'pts' or re.search(r'[.,;:)\]]\d*$', prior))        # not the «avg 3.» of a count
        if number or fold(last) in ('na', 'no'):
            out[n] = (at - 1, how, left)
    return out


# ─────────────────────────────────────────────── 4. the file
KEYS = ('unidad', 'matriz', 'pada', 'capítulo', 'modo')


def by_hand(edition: str, secs: list) -> tuple:
    """`({section: exception}, summaries)` of an edition, from `EXCEPTIONS`."""
    with open(EXCEPTIONS, encoding='utf-8') as fh:
        data = json.load(fh)
    fixed = {}
    for e in data['excepciones']:
        if e['edición'] == edition:
            hit = [k for k, s in enumerate(secs) if all(s[c] == e['sección'].get(c) for c in KEYS)]
            if len(hit) != 1:
                raise w.WindowsError(f"excepción sin una sección única: {e['sección']}, {edition}: {len(hit)}")
            fixed[hit[0]] = e
    return fixed, [r for r in data['resúmenes'] if r['edición'] == edition]


def windows_of(edition: str) -> list:
    """For each section of the base, `(first, last + 1, evidence, words left)`, or None where the
    edition is not aligned with it."""
    x, y = w.stream('vri'), w.stream(edition)
    secs = base_sections(x)
    if edition == 'vri':
        return [(s['a'], s['b'], 'título' if s['titles'] else 'unidad', 0) for s in secs]
    out = [None] * len(secs)
    moved = {k: y.word(e['corte']) for k, e in by_hand(edition, secs)[0].items() if 'corte' in e}
    for units, volumes in PARTS.get(edition, ((None, None),)):
        mine = [k for k, s in enumerate(secs) if units is None or s['unidad'] in units
                and (units[s['unidad']] is None or s['matriz'] in units[s['unidad']])]
        inside = [k for k, p in enumerate(y.pieces) if volumes is None or p[0].split(':')[0] in volumes]
        b0, b1 = y.pieces[inside[0]][3], y.end(inside[-1])
        match = align(x, y, secs[mine[0]]['a'], secs[mine[-1]]['b'], b0, b1)
        found = _first_time(x, y, [secs[k] for k in mine], cuts(x, y, [secs[k] for k in mine], match, b0, b1))
        if edition == 'ms':
            found = _on_the_title(y, found)
        found = _whole(x, y, [secs[k] for k in mine], found, b1)
        for n, k in enumerate(mine):             # the cuts set by hand
            if k in moved:
                found[n] = (moved[k], 'revisado', 0)
        for (p, _, _), (q, _, _), k in zip(found, found[1:], mine[1:]):
            if p > q:
                raise w.WindowsError(f"{edition}: corte fuera de orden en {[secs[k][c] for c in KEYS]}, {y.place(q)}")
        for n, (k, (at, how, left)) in enumerate(zip(mine, found)):
            if n == 0:
                at, how = b0, 'título'           # the volume begins with it
            end = found[n + 1][0] if n + 1 < len(found) else b1
            out[k] = (at, end, how, left)
    return out


def _window(y: w.Stream, a: int, b: int, how: str) -> dict:
    from foureditions.research.precision.measure_patthana import milestones
    pages, k = [], y.piece(a)
    while k < len(y.pieces) and y.pieces[k][3] < b:
        page = y.pieces[k][1]
        if not pages or pages[-1][0] != page:
            pages.append([page, max(0, y.pieces[k][3] - a)])
        k += 1
    ws = y.words[a:b]
    return {'inicio': y.place(a), 'fin': y.place(b - 1, last=True), 'páginas': pages,
            'primeras': ' '.join(ws[:w.CONTROL]), 'últimas': ' '.join(ws[-w.CONTROL:]),
            'palabras': b - a, 'hitos': len(milestones(' '.join(ws))), 'origen': how}


def _edition(edition: str) -> dict:
    """An edition's windows, its gaps and its sums: one process each."""
    y, x = w.stream(edition), w.stream('vri')
    secs, found = base_sections(x), windows_of(edition)
    rows, spans, absent, n = [], [], [], collections.Counter()
    fixed, summaries = by_hand(edition, secs)
    for k, (s, f) in enumerate(zip(secs, found)):
        e = fixed.get(k)
        if e:
            if 'ausente' in e:
                if f and f[1] > f[0]:
                    raise w.WindowsError(f"{edition}: ausencia declarada con texto: {e['sección']}")
                row = {'ausente': e['ausente']}
            else:
                a, b = f[:2] if 'corte' in e else (y.word(e['inicio']), y.word(e['fin'], last=True) + 1)
                if b <= a:
                    raise w.WindowsError(f"{edition}: corte sin texto detrás: {e['sección']}")
                row = _window(y, a, b, 'revisado')
                spans.append((a, b, k))
            row.update({'origen': 'revisado', 'fecha': e['fecha'], 'motivo': e['motivo']})
        elif f and f[1] > f[0]:
            row = _window(y, f[0], f[1], f[2])
            spans.append((f[0], f[1], k))
            if f[2] == 'estimado':
                row['holgura'] = f[3]            # words within which the cut falls
        elif f:
            absent.append(k)
            near = ' '.join(y.words[max(0, f[0] - 15):f[0] + 15])
            row = {'ausente': w.ABBREVIATED if _LEAVES_OUT.search(near) else w.NOT_PRINTED,
                   'junto a': y.place(min(f[0], len(y.words) - 1)), 'origen': f[2]}
        else:
            of = [r for r in summaries if s['unidad'] in r['unidades']]
            row = {'ausente': w.ABBREVIATED, 'resumen': [[r['inicio'], r['fin']] for r in of]} if of \
                else {'ausente': w.OUT_OF_COPY if edition == 'ke' else w.ABBREVIATED}
            row['origen'] = 'edición'
        n[row['origen']] += 1
        rows.append(row)
    # the parts of its text in no section
    used = sorted([(a, b) for a, b, _ in spans]
                  + [(y.word(r['inicio']), y.word(r['fin'], last=True) + 1) for r in summaries])
    gaps, at = [], 0
    for a, b in used + [(len(y.words), len(y.words))]:
        if a < at:
            raise w.WindowsError(f'{edition}: dos ventanas se solapan en {y.place(a)}')
        if a > at:
            gaps.append({'inicio': y.place(at), 'fin': y.place(a - 1, last=True), 'palabras': a - at,
                         'primeras': ' '.join(y.words[at:at + w.CONTROL])})
        at = max(at, b)
    doubtful = []
    for a, _, k in spans:
        if rows[k]['origen'] == 'estimado':
            s = secs[k]
            doubtful.append([s['unidad'], s['matriz'] or '', s['pada'] or '', s['capítulo'] or '', s['modo'] or '',
                             edition, y.pieces[y.piece(a)][1], y.place(a), rows[k]['holgura'],
                             ' '.join(x.words[max(0, s['a'] - 8):s['a']]) + ' ¦ '
                             + ' '.join(x.words[s['a']:s['texto'] + 8]),
                             ' '.join(y.words[max(0, a - 8):a]) + ' ¦ ' + ' '.join(y.words[a:a + 12])])
    for k in absent:                             # aligned with the edition, and without text in it
        s, at = secs[k], found[k][0]
        doubtful.append([s['unidad'], s['matriz'] or '', s['pada'] or '', s['capítulo'] or '', s['modo'] or '',
                         edition, y.pieces[y.piece(min(at, len(y.words) - 1))][1], rows[k]['junto a'],
                         'sin texto: ' + rows[k]['ausente'], ' '.join(x.words[s['a']:s['texto'] + 12]),
                         ' '.join(y.words[max(0, at - 8):at]) + ' ¦ ' + ' '.join(y.words[at:at + 8])])
    return {'edición': edition, 'filas': rows, 'dudosas': doubtful,
            'resumen': {'archivos': w.files_sha(edition), 'lectura': y.sha(), 'palabras': len(y.words),
                        'en secciones': sum(b - a for a, b, _ in spans), 'origen': dict(n),
                        'huecos': gaps, 'resúmenes': summaries}}


def build(jobs: int = 3) -> tuple:
    """`(windows, doubtful cuts)`."""
    import multiprocessing
    secs = base_sections(w.stream('vri'))
    with multiprocessing.get_context('spawn').Pool(jobs) as pool:
        done = {d['edición']: d for d in pool.imap_unordered(_edition, ('se', 'bjt', 'ms', 'pts', 'ke', 'vri'))}
    out, seen = [], collections.Counter()
    for k, s in enumerate(secs):
        seen[s['unidad']] += 1
        out.append({'id': f"{s['unidad']}/{seen[s['unidad']]}", **{c: s[c] for c in KEYS},
                    **{e: done[e]['filas'][k] for e in w.EDITIONS}})
    windows = {'versión': 1, 'ediciones': {e: done[e]['resumen'] for e in w.EDITIONS}, 'secciones': out}
    ids = {(d[0], d[1], d[2], d[3], d[4]) for e in w.EDITIONS for d in done[e]['dudosas']}
    assert len(ids) <= len(out)
    return windows, [d for e in w.EDITIONS for d in done[e]['dudosas']]


def write(windows: dict, path: str) -> None:
    """One line per section, so that a change is read in the diff."""
    def j(v):
        return json.dumps(v, ensure_ascii=False)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('{"versión": ' + j(windows['versión']) + ',\n"ediciones": '
                 + json.dumps(windows['ediciones'], ensure_ascii=False, indent=1) + ',\n"secciones": [\n'
                 + ',\n'.join(map(j, windows['secciones'])) + '\n]}\n')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--salida', default=w.PATH)
    ap.add_argument('--dudosas', default=os.path.join(workspace_root(), 'research', 'precision',
                                                      'patthana_ventanas_dudosas.tsv'))
    ap.add_argument('--procesos', type=int, default=3)
    a = ap.parse_args()
    windows, doubtful = build(a.procesos)
    write(windows, a.salida)
    with open(a.dudosas, 'w', encoding='utf-8') as fh:
        fh.write('\t'.join(('unidad', 'tika o duka', 'término', 'capítulo', 'modo', 'edición', 'página', 'lugar',
                            'palabras de holgura', 'VRI (¦ = corte)', 'edición (¦ = corte)')) + '\n')
        for d in doubtful:
            fh.write('\t'.join(map(str, d)) + '\n')
    for e, r in windows['ediciones'].items():
        print(e, {k: r[k] for k in ('palabras', 'en secciones', 'origen')}, 'huecos', len(r['huecos']),
              sum(g['palabras'] for g in r['huecos']))
    print('secciones', len(windows['secciones']), 'cortes dudosos', len(doubtful))


def _run_as_main():
    main()


if __name__ == '__main__':
    _run_as_main()
