"""How far do the defects phase 4 found reach?  Three counts over the published XML.

Phase 4 of docs/planes/PLAN-precision-afirmaciones.md read three defects on
the scan (Jorge, 2026-11-13: «las cuatro»):

1. **truncation**: an Eᵉ "reading" that is a PTS abbreviation by truncation
   (`āp.` for `āpatti`, `vacīs.` for `vacīsaṅkhāro`);
2. **omission at a mark**: a silence inside the witness's own abbreviation
   printed as `omits` (Vin I.33|139: the book prints `. . .`);
3. **omission misplaced**: the "omitted" words stand in the witness right at
   the site (Kv I.60|79: `phasso na sukhavedanīyo—pe—`).

Each count is a **suspect** count, not an error count: it says how many
claims have the shape, per edition and concordance, with a control where
chance can produce the shape.  It reads the XML and the witness windows as
phase 3 does (`copy_check.site`, `copy_check.window`) and decides nothing.

    python -m foureditions.research.precision.defect_scope

Writes `research/precision/defect_scope.tsv` (one row per flagged claim)
and `defect_scope_summary.json`.
"""
import collections
import csv
import json
import os
import random
import re
import sys
import unicodedata

from foureditions.research.precision import copy_check as cc
from foureditions.research.precision import matching

OUT = os.path.join(cc.OUT_DIR, 'defect_scope.tsv')
SUMMARY = os.path.join(cc.OUT_DIR, 'defect_scope_summary.json')
NEAR_MARK = 3          # words between the site and a witness mark
NEAR_LEMMA = 6         # words between the site and the "omitted" words
# base words required on EACH side for «the witness reads the base at the site».
# Measured on the 38 hits with 2, read row by row (defect_scope_read.tsv): the
# witness carries the words at their own site in 22, the site falls in another
# repetition of the passage in 13.  Wider does not separate: with 3, 18 and 9
# stay; with 4, 11 and 5 (the repetitions differ further out than four words).
BOTH_SIDES = 2
_MARK = re.compile(r'(…pe…|\.pe\.|-pe-|…)')
NON_FINAL = set(matching.PALI_LETTERS) - matching.VOWELS - {'ṃ', 'ṁ'} - matching.FINAL_NASALS


# ─────────────────────────────────────────────── 1. truncation
def truncated_words(lemma: str, reading: str):
    """Reading words that end in a consonant no Pāli word ends in.

    Each comes with its kind: `prefix` (its letters start a lemma word that
    is ≥ 2 letters longer: a truncation), `elision` (the next reading word
    begins with a vowel: the PTS's printed elision), or `other`."""
    lw = [matching._word_letters(w) for w in lemma.lower().split()]
    rw = reading.lower().split()
    out = []
    for k, w in enumerate(rw):
        x = matching._word_letters(w)
        if len(x) < 2 or x[-1] not in NON_FINAL:
            continue
        nxt = matching._word_letters(rw[k + 1]) if k + 1 < len(rw) else ''
        if any(l.startswith(x) and len(l) - len(x) >= 2 for l in lw):
            out.append((w, 'prefix'))
        elif nxt and nxt[0] in matching.VOWELS:
            out.append((w, 'elision'))
        else:
            out.append((w, 'other'))
    return out


# ─────────────────────────────────────────────── the witness's window as letters
def tokens(text: str):
    """(letters string, start offset of each word, mark positions as offsets).

    A peyyāla mark glued to a word is split off; it adds no letters and is
    recorded at the offset where it stands.  Offsets are those of
    `matching.letters` of the whole text (its two cross-word rules keep
    lengths)."""
    words = []
    for w in unicodedata.normalize('NFC', text).lower().split():
        for piece in _MARK.split(w):
            if not piece:
                continue
            words.append(None if _MARK.fullmatch(piece) else matching._word_letters(piece))
    s, starts, marks = '', [], []
    for w in words:
        if w is None:
            marks.append((len(starts), len(s)))     # (word index it precedes, offset)
            continue
        if not w:
            continue
        starts.append(len(s))
        s += w
    s = re.sub('ṃ(?=[aāiīuūeo])', 'm', s).replace('ññ', 'ṃy')
    return s, starts, marks


def _word_at(starts, offset):
    lo, hi = 0, len(starts)
    while lo < hi:
        mid = (lo + hi) // 2
        if starts[mid] <= offset:
            lo = mid + 1
        else:
            hi = mid
    return lo - 1


def _unique(s, needle):
    if not needle:
        return None
    k = s.find(needle)
    return k if k >= 0 and s.find(needle, k + 1) < 0 else None


def site_in(s, starts, left, right, widest=8):
    """(side, word index, context words used) of the site: just after the
    shortest unique left context (2 to `widest` base words), else just before
    the shortest unique right one; None if no context is unique.  `left` and
    `right` are word lists."""
    for n in range(2, widest + 1):
        L = matching.letters(' '.join(left[-n:]))
        k = _unique(s, L) if len(left) >= min(n, 2) else None
        if k is not None:
            return 'left', _word_at(starts, k + len(L) - 1) + 1, n
        R = matching.letters(' '.join(right[:n]))
        k = _unique(s, R) if len(right) >= min(n, 2) else None
        if k is not None:
            return 'right', _word_at(starts, k), n
        if n > len(left) and n > len(right):
            break
    return None


def mark_near(marks, side, i, n=NEAR_MARK):
    """A witness mark within `n` words after (left site) or before (right
    site) word index `i`."""
    if side == 'left':
        return any(i <= j <= i + n for j, _ in marks)
    return any(i - n <= j <= i for j, _ in marks)


def _fold(t: str) -> str:
    """Letters without diacritics, one character for one (offsets kept)."""
    return ''.join(unicodedata.normalize('NFD', ch)[0] for ch in t)


def lemma_near(s, starts, side, i, lemma, n=NEAR_LEMMA):
    """('at', 'near', 'at~', 'near~' or '') — the lemma's letters right at the
    site or within `n` words of it; `~` when they match only without
    diacritics (the witness spells the word with another vowel length)."""
    want = matching.letters(lemma)
    if not want or i >= len(starts) + (side == 'right'):
        return ''
    a = starts[max(0, i - n)]
    b = starts[i + n] if i + n < len(starts) else len(s)
    for ss, ww, tag in ((s, want, ''), (_fold(s), _fold(want), '~')):
        if side == 'left' and i < len(starts) and ss.startswith(ww, starts[i]):
            return 'at' + tag
        if side == 'right' and i < len(starts) and ss[:starts[i]].endswith(ww):
            return 'at' + tag
        if ww in ss[a:b]:
            return 'near' + tag
    return ''


def base_at_site(s, starts, side, i, lemma, left, right, n=BOTH_SIDES):
    """The witness reads, contiguously at the anchored site, the base's two
    `n` words on each side with the lemma between them: the claimed omission is
    contradicted by the witness's own text at that site.  Both sides must
    agree, so a site anchored on one side in another repetition of the
    passage (where the other side differs) does not count."""
    if i > len(starts) or (side == 'left' and i == len(starts)):
        return False
    if len(left) < n or len(right) < n:
        return False
    L = matching.letters(' '.join(left[-n:]))
    R = matching.letters(' '.join(right[:n]))
    B = matching.letters(' '.join(left[-n:] + [lemma] + right[:n]))
    if not (L and R and B):
        return False
    if side == 'left':
        return s.startswith(B, starts[i] - len(L))
    return s[:starts[i] + len(R)].endswith(B)


# ─────────────────────────────────────────────── bracket by the neighbours' addresses
def _ends(at):
    """(first (ref, ordinal), last (ref, ordinal)) of a word address."""
    m = cc._AT.match(at or '')
    if not m:
        return None
    r1, o1, o2, r2, o3 = m.groups()
    return (r1, int(o1)), ((r2, int(o3)) if r2 else (r1, int(o2 or o1)))


def bracket(c, claims, k, limit=600):
    """The witness's sheet words between the nearest claim before and after
    claim `k` (same file, same unit, same witness) that carries a word
    address: the omission's site has to lie there.  Returns the words, or
    None when either neighbour is missing, its sheet cannot be read, or the
    two sheets are not the same or adjacent in reading (more than `limit`
    words)."""
    from foureditions.sources import raw_map
    ed = c['edicion']

    def near(step):
        j = k + step
        while 0 <= j < len(claims) and claims[j]['unidad'] == c['unidad']:
            x = claims[j]
            if x['edicion'] == ed and not x['aparato'] and (x.get('direccion') or {}).get('at'):
                return _ends(x['direccion']['at'])
            j += step
        return None
    prev, nxt = near(-1), near(+1)
    if not prev or not nxt:
        return None
    (pref, pord), (nref, nord) = prev[1], nxt[0]
    a = raw_map.sheet(ed, pref)
    if a is None:
        return None
    if pref == nref:
        words = a[0][pord - 1:nord]
    else:
        b = raw_map.sheet(ed, nref)
        if b is None:
            return None
        words = a[0][pord - 1:] + b[0][:nord]
    return words if 0 < len(words) <= limit else None


def bracket_verdict(words, lemma, left, right):
    """What the witness's bracket says of the omission, by letters:
    `reads the base` (left + lemma + right there, the claim's left + right
    not), `reads the claim` (the reverse), `lemma in bracket` (the omitted
    words are there but neither hypothesis is), `neither`."""
    s = tokens(' '.join(words))[0]
    L, R = left[-2:], right[:2]
    base = matching.letters(' '.join(L + [lemma] + R))
    claim = matching.letters(' '.join(L + R))
    b, c = base in s, claim in s
    if b and not c:
        return 'reads the base'
    if c and not b:
        return 'reads the claim'
    if b and c:
        return 'both'
    want = matching.letters(lemma)
    if want and (want in s or _fold(want) in _fold(s)):
        return 'lemma in bracket'
    return 'neither'


# ─────────────────────────────────────────────── the run
def _base_mark(lemma, left, right):
    """The base abbreviates at the lemma: a mark in it, its left word or its right words."""
    return bool(_MARK.search(' '.join([lemma] + list(left[-1:]) + list(right))))


def run():
    cc._claim('', 0, '')                           # loads every XML once
    claims = [c for cs in cc._INDEX.values() for c in cs if not c['aparato']]
    rows, summary = [], collections.defaultdict(collections.Counter)
    concord = {}
    with open(os.path.join(cc.xml_notes.XML, 'CONCORDANCIA.tsv'), encoding='utf-8') as fh:
        for r in csv.DictReader(fh, delimiter='\t'):
            concord[(r['Unidad'], r['Nº de nota'], r['Edición'], r['Clase de afirmación'])] = \
                r['Concordancia de las rutas']
    ED = {'Ee': 'PTS', 'Ce': 'cingalesa', 'Se': 'tailandesa', 'Ms': 'Mahāsaṅgīti'}

    def conc(c):
        return concord.get((c['unidad'], str(c['nota']), ED.get(c['edicion'], c['edicion']),
                            c['clase']), '?')

    # 1. truncation, over every reading
    for c in claims:
        if c['clase'] != 'lectura':
            continue
        lemma = cc._app_lemma(c) or ''
        reading = c.get('lectura') or cc._SIGLA.sub('', c['clausula']).strip()
        for w, kind in truncated_words(lemma, reading):
            raw = c.get('direccion', {}).get('raw', '')
            dot = bool(re.search(re.escape(w.rstrip('.')) + r'\.', raw)) if raw else None
            summary['1 truncation'][(c['edicion'], conc(c), kind)] += 1
            rows.append({'test': '1 truncation', 'unit': c['unidad'], 'note': c['nota'],
                         'witness': c['edicion'], 'concordance': conc(c), 'kind': kind,
                         'lemma': lemma, 'content': reading, 'detail': w,
                         'raw': raw, 'raw_dot': '' if dot is None else str(dot)})
    # 2 and 3, over every omission
    omissions = [c for c in claims if c['clase'] == 'omisión']
    ordered = {}
    for name in cc.xml_notes.archivos():
        lst = [x for x in cc._file(name[:-len('.mul.xml')])[1]]
        ordered[name[:-len('.mul.xml')]] = ({id(x): j for j, x in enumerate(lst)}, lst)
    rnd = random.Random(20261113)
    by_ed = collections.defaultdict(list)
    for c in omissions:
        by_ed[c['edicion']].append(c)
    for n, c in enumerate(omissions, 1):
        if n % 1000 == 0:
            print(f'{n}/{len(omissions)}', file=sys.stderr, flush=True)
        saved, cc.CONTEXT_WORDS = cc.CONTEXT_WORDS, 8
        try:
            lemma, left, right = cc.site(c)
        finally:
            cc.CONTEXT_WORDS = saved
        key = (c['edicion'], conc(c))
        if not lemma:
            summary['n omissions'][key + ('no lemma',)] += 1
            continue
        pos, lst = ordered[c['archivo']]
        bw = bracket(c, lst, pos[id(c)])
        if bw is None:
            summary['3 bracket'][key + ('no bracket',)] += 1
        else:
            bv = bracket_verdict(bw, lemma, left, right)
            other_b = rnd.choice(by_ed[c['edicion']])
            ob = cc._app_lemma(other_b) or ''
            ctrl = (bracket_verdict(bw, ob, left, right) == 'lemma in bracket'
                    if matching.letters(ob) != matching.letters(lemma) else False)
            summary['3 bracket'][key + (bv,)] += 1
            summary['3 bracket control'][key + ('other lemma in bracket' if ctrl else '-',)] += 1
            if bv in ('reads the base', 'lemma in bracket'):
                rows.append({'test': '3 bracket', 'unit': c['unidad'], 'note': c['nota'],
                             'witness': c['edicion'], 'concordance': conc(c), 'kind': bv,
                             'lemma': lemma, 'content': '', 'detail': ' '.join(bw)[:400],
                             'raw': ' '.join(left[-2:]) + ' [·] ' + ' '.join(right[:2]),
                             'raw_dot': ''})
        _, text = cc.window(c)
        s, starts, marks = tokens(text)
        st = site_in(s, starts, left, right)
        if st is None:
            summary['n omissions'][key + ('no unique site',)] += 1
            continue
        summary['n omissions'][key + ('site',)] += 1
        side, i, width = st
        base_mark = _base_mark(lemma, left[-1:], right[:2])
        m2 = mark_near(marks, side, i)
        m3 = lemma_near(s, starts, side, i, lemma)
        both = base_at_site(s, starts, side, i, lemma, left, right)
        summary['3 both sides'][key + ('witness reads the base at the site' if both else '-',)] += 1
        # controls: a random other omission lemma of the same edition at this
        # site (3); this site shifted ten words in the witness (2)
        other = rnd.choice(by_ed[c['edicion']])
        ol = cc._app_lemma(other) or ''
        m3c = lemma_near(s, starts, side, i, ol) if matching.letters(ol) != matching.letters(lemma) else ''
        j = i + 10 if side == 'left' else i - 10
        m2c = 0 <= j < len(starts) and mark_near(marks, side, j)
        summary['2 mark'][key + ('base also abbreviates' if base_mark else 'base writes',
                                 'mark' if m2 else '-')] += 1
        summary['2 control'][key + ('mark' if m2c else '-',)] += 1
        summary['3 lemma'][key + (m3 or '-',)] += 1
        summary['3 control'][key + (m3c or '-',)] += 1
        if m2 or m3 or both:
            rows.append({'test': '2/3 omission', 'unit': c['unidad'], 'note': c['nota'],
                         'witness': c['edicion'], 'concordance': conc(c),
                         'kind': ('mark' if m2 else '') + ('+' if m2 and m3 else '') + (m3 and 'lemma ' + m3 or '') + (' both' if both else ''),
                         'lemma': lemma, 'content': '', 'detail':
                         ('base also abbreviates' if base_mark else ''),
                         'raw': ' '.join(left) + ' [·] ' + ' '.join(right), 'raw_dot': ''})
    cols = ['test', 'unit', 'note', 'witness', 'concordance', 'kind', 'lemma', 'content',
            'detail', 'raw', 'raw_dot']
    with open(OUT, 'w', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, cols, delimiter='\t', lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    out = {t: {' | '.join(map(str, k)): v for k, v in sorted(cnt.items())}
           for t, cnt in sorted(summary.items())}
    with open(SUMMARY, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    run()
