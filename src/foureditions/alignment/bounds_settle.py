# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The last look at the edges `collate.bounded` leaves (docs/PLAN-localizacion.md, phase 3b;
Jorge, 2026-12-22: «si», to the three corrections of the philological review of the notes).

`alignment.bounds` finds each edge on a dozen words. In a window of suttas that repeat one
another those words are found in the wrong one, and what an edition prints between two units (the
name of the one before, after its text) is no word of the base's edge. Three rules, each with its
own mark in the edition:

1. `by_titles`: where the edition heads every sutta (`TITLED`), the unit runs from its own title
   to the next one. The title is known by its letters against the unit's and its neighbours'
   (`fit`), or by the base's opening words just after it.
2. `past_before`: between the edge and the unit's first words of text there is only what is the
   unit's own (its title, its place): not the end, the name or the colophon of the unit before.
3. `past_own_closing`: in the Apadāna nothing follows the unit's own «samattaṃ».

Every rule returns the edge it was given where its mark is not there.
"""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.bounds_settle')

import re

from foureditions.alignment import bounds as B
from foureditions.alignment import sequences

#: where each sutta has its title before its text, by siglum
TITLED = {'Ee': ('SN',), 'Ce': ('SN', 'AN')}
#: books whose units are closed by the thera's or therī's name, after the text
NAMED_AFTER = ('Thag', 'Thig')
#: books whose units the edition closes with «…apadānaṃ samattaṃ»
CLOSED_BY_SAMATTA = ('Tha-ap', 'Thī-ap')
#: a title is the unit's when this part of its letters is, in order, in the unit's title…
FIT = 0.65
#: …and that is this much more than in either neighbour's
FIT_MORE = 0.15
#: …and this part, for a title to be surely a neighbour's
SURE = 0.9
#: letters under which a title tells nothing by them
FIT_LETTERS = 4
#: …and under which none is sure («atta», SN 45.84, Eᵉ, in the title of any «…sampadā»)
SURE_LETTERS = 6
#: letters that make a word of the text the unit's own, where no neighbour has them
OWN_LETTERS = 7
#: words of a run of titles above which the layout took text for a title
TITLE_MOST = 7
#: base words read just after a title, and edits per letter under which they are the unit's opening
OPENING_WORDS, OPENING_COST = 8, 0.35
#: base words paired in order, beyond those already kept, that make a stretch the unit's
OWN_PAIRS = 4
OWN_SHARE = 0.08
#: …and base words paired that a move to a title may lose: of a formula the neighbour repeats, not
#: of the unit (SN 45.69, Eᵉ: 6; SN 47.16, Cᵉ, on the wrong one of two suttas of one name: 132)
LOST_MOST, LOST_SHARE = 6, 0.1
#: …and where the base's opening is read just after the title and not at the edge there was
LOST_SURE = 0.25
#: (no limit where, besides, the title it ends at is surely the next unit's: SN 51.28, Eᵉ)
#: words of base or text above which the pairs are not taken
PAIRS_MOST = 1500
#: words searched after the edge for the unit's first words of text, and how many are read there
HEAD_REACH, HEAD_WORDS, HEAD_COST = 90, 5, 0.12
#: the classes of rules the PTS heads each rule of the Suttavibhaṅga with
RULE_CLASSES = {'parajika', 'samghadisesa', 'aniyata', 'nissaggiya', 'pacittiya', 'patidesaniya'}
#: words of the unit before looked at for what stands before the text
TAIL_WORDS = 16
TAIL_COST = 0.2
#: the part of a title a shorter form of it has to be
PART_OF = 0.6
#: runs of three words of a long stretch before the text that are the unit before's, and how many
#: more than the unit's own, for the stretch to be that unit
WHOLE_BEFORE, WHOLE_MORE = 0.6, 0.25


def book_of(uid: str) -> str:
    return (uid or '').rsplit(' ', 1)[0]


def in_order(a: str, b: str) -> int:
    """Letters of `a` that are in `b` in the same order."""
    if B.IN_C and B._fast is not None:
        return B._fast.in_order(str(a), str(b))
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if x == y else max(prev[j], cur[j - 1]))
        prev = cur
    return prev[-1]


_ORDINAL = re.compile(r'^(?:patham|dutiy|tatiy|catutth|pancam|chatth|sattam|attham|navam|dasam)a?')


def _ordinal(words: list) -> str:
    """The ordinal that opens a title («chaṭṭha samuddaninnasuttaṃ»), or ''."""
    m = _ORDINAL.match(''.join(B.letters(x) for x in words))
    return m.group().rstrip('a') if m else ''


def fit(title: list, name: str) -> float:
    """The part of the letters of the edition's `title` (its words) that `name`, a title of the
    base, has in order; the word that says what it heads and a final vowel aside."""
    ours, theirs = _ordinal(title), _ordinal([name])
    if ours and theirs and ours != theirs:
        return 0.0
    words = [x for x in title if not B.is_ordinal(B.letters(x))] or list(title)
    a = ''.join(B.letters(x) for x in words[:-1]) + B._name(words[-1])
    a, b = _ORDINAL.sub('', re.sub(r'[aeiou]?m?$', '', a)), _ORDINAL.sub('', B._name(name))
    return in_order(a, b) / len(a) if len(a) >= FIT_LETTERS - 1 and b else 0.0


def pairs(base: list, text: list) -> int:
    """Base words paired in order with `text`, in runs of two or more."""
    if not base or not text or max(len(base), len(text)) > PAIRS_MOST:
        return 0
    f = lambda ws: [B._run_form(str(w)) for w in ws]
    return sum(n for _, _, n in sequences.blocks(f(base), f(text)) if n > 1)


def title_runs(base: list, test: list, sig: str) -> list:
    """`[(first, end, line)]` of the edition's titles in the window: from the unit's title, after
    the vagga's and its number, to its end, and where the line of titles starts; not a line of text the layout took for one (SN 45.69, Eᵉ: «bhikkhu
    yonisomanasikārasampanno ariyam aṭṭhaṅgikam», three words running of the base)."""
    from foureditions.sources.layout_kinds import TITLE
    owned = set(B._runs(base))
    out, i = [], 0
    while i < len(test):
        if B.kind_of(test[i], sig) != TITLE:
            i += 1
            continue
        j = i
        while j < len(test) and B.kind_of(test[j], sig) == TITLE:
            j += 1
        a = i
        for c in range(i, j - 1):
            # …nor the edition's word on the unit before, on the line of the title (SN 34.16, Cᵉ:
            # «catukoṭikaṃ vitthāretabbaṃ ‖ samāpatti abhinīhāra kusala suttaṃ»)
            if 'vagg' in B.letters(test[c]) or B.letters(test[c]).endswith('tabbam'):
                a = c + 1
                if a < j - 1 and B.is_ordinal(B.letters(test[a])):
                    a += 1
        if j - a <= TITLE_MOST and not owned & set(B._runs(test[a:j])):
            out.append((a, j, i))
        i = j
    return out


def _opens(base: list, test: list, at: int) -> float:
    """Edits per letter to read the base's first words of text just after `at`."""
    k = min(OPENING_WORDS, len(base) - 1)
    if k < 3:
        return 1.0
    return min(B._match(base[t:t + k], test, at, min(len(test), at + k + 3), at)[0] for t in (1, 2))


def _distinct(base: list, theirs: list, part: list) -> bool:
    """Whether `part` has a long word that is the base's and not the neighbour's (`theirs`), in
    this ending or another (SN 45.42-47, Cᵉ: «saṃyojanappahānāya», «…pahānatthaṃ»)."""
    head = lambda w: B._run_form(str(w))[:10]
    mine = {head(w) for w in base[1:]} - {head(w) for w in theirs}
    return any(len(head(w)) == 10 and head(w) in mine for w in part)


def _own_words(base: list, before: list, after: list) -> set:
    """The long words of the unit's text that neither neighbour has, by their first letters
    (SN 56.89: «kukkuṭasūkarapaṭiggahaṇā»; SN 29.8: «jalābujānaṃ»)."""
    head = lambda ws: {B._run_form(str(w))[:OWN_LETTERS] for w in ws if len(B._run_form(str(w))) >= OWN_LETTERS}
    # (the verses of titles that close a vagga name every sutta of it)
    text = lambda ws: ws[:next((i for i, w in enumerate(ws) if 'uddanam' in B.letters(w)), len(ws))]
    return head(base[1:]) - head(text(before)) - head(text(after))


def _line(base: list, test: list, r: tuple) -> int:
    """Where the unit before the title `r` ends: at the line of titles, or after the vagga's when
    the base closes with it (SN 35.12, Eᵉ: «yamakavaggo ‖ …»)."""
    if r[0] > r[2] and B.letters(test[r[0] - 1]).endswith('tabbam'):
        return r[0]
    z = max((c + 1 for c in range(r[2], r[1]) if 'vagg' in B.letters(test[c])), default=r[2])
    vagga = ''.join(B.letters(x) for x in test[r[2]:z])
    if vagga and any(B._rate(vagga, ''.join(B.letters(x) for x in base[-n:])) <= TAIL_COST for n in (1, 2)):
        return max(z, r[0])
    return r[2]


def by_titles(base: list, test: list, s: int, f: int, sig: str, uid: str, before: list,
              after: list) -> tuple:
    """`(start, end)` on the edition's own titles (rule 1)."""
    if book_of(uid) not in TITLED.get(sig, ()) or len(base) < 4:
        return s, f
    runs = title_runs(base, test, sig)
    if not runs:
        return s, f
    ranged = '-' in uid.rsplit(' ', 1)[-1]
    prv, nxt = before[0] if before else '', after[0] if after else ''
    mine = {r: fit(test[r[0]:r[1]], base[0]) for r in runs}
    prev = {r: fit(test[r[0]:r[1]], prv) for r in runs}
    follow = {r: fit(test[r[0]:r[1]], nxt) for r in runs}
    if ranged:
        # a series: the suttas before the edge, while each has a word of the series alone
        at = [r for r in runs if r[0] <= s]
        while len(at) > 1 and at[-1][0] == s and _distinct(base, before, test[at[-2][1]:at[-1][0]]) \
                and prev[at[-2]] <= max(mine[at[-2]], FIT):
            if pairs(base, test[at[-2][0]:f]) <= pairs(base, test[s:f]):
                break
            at.pop()
            s = at[-1][0]
        r = next((r for r in runs if r[0] >= f), None)
        if r and follow[r] >= FIT and follow[r] >= mine[r] and r[0] - f <= B.MAX_GAP:
            f = _line(base, test, r)
        return s, f
    here = next((r for r in runs if r[0] <= s < r[1]), None)
    # already on a title that is not a neighbour's (SN 48.28, Eᵉ: «arahatā or buddho»)
    own = here if here and (mine[here] >= max(prev[here], follow[here]) or max(prev[here], follow[here]) < FIT) else None
    if own and mine[own] < SURE - FIT_MORE and any(s < r[0] < f and mine[r] >= SURE and max(prev[r], follow[r]) < FIT
                                       and len(B.letters(test[r[0]])) >= SURE_LETTERS for r in runs):
        own = None                                      # its own title comes later (SN 25.2, Cᵉ; SN 56.89, Eᵉ)
    if own is None:
        reach = 2 * len(base) + B.REACH
        sure = [r for r in runs if s - reach <= r[0] < f and mine[r] >= FIT
                and mine[r] >= max(prev[r], follow[r]) + FIT_MORE
                and (pairs(base, test[r[1]:next((q[0] for q in runs if q[0] > r[0]), len(test))])
                     or _opens(base, test, r[1]) <= OPENING_COST)]
        # the one title between that of the unit before and that of the unit after, whatever it
        # says (AN 10.146, Cᵉ: «sukkamagga suttaṃ» for «kaṇhamaggasuttaṃ»)
        between = [b for a, b, c in zip(runs, runs[1:], runs[2:]) if prev[a] >= SURE and follow[c] >= SURE
                   and prev[a] > mine[a] and follow[c] > mine[c] and a[0] >= s - reach and b[0] < f]
        # the title most like the unit's, where each neighbour's is another (SN 34.17, Cᵉ:
        # «samāpatti sakkaccakārī suttaṃ» among six «samāpatti … suttaṃ»)
        top = [max(runs, key=lambda r: (x[r], -abs(r[0] - s))) for x in (mine, prev, follow)]
        best = top[0] if top[0] not in top[1:] and mine[top[0]] >= FIT + FIT_MORE \
            and mine[top[0]] > max(prev[top[0]], follow[top[0]]) and s - reach <= top[0][0] < f else None
        if sure:
            own = min(sure, key=lambda r: (r[0] < s, abs(r[0] - s)))
        elif best:
            own = best
        elif len(between) == 1:
            own = between[0]
        else:
            now = _opens(base, test, s)
            read = [(_opens(base, test, r[1]), r) for r in runs if s < r[0] < f
                    and follow[r] < max(FIT, mine[r] + FIT_MORE)]
            # on the title of the unit before, any better opening is the unit's (AN 10.146, Cᵉ)
            more = 0.0 if here and prev[here] >= FIT else FIT_MORE
            read = [x for x in read if x[0] <= OPENING_COST and x[0] < now - more]
            own = min(read)[1] if read else None
    if own is None:
        return s, f
    if own != here and mine[own] < SURE:
        # another title fits as well or better, and its text has all the long words of the unit's
        # that this one's has, and more (SN 55.55, Cᵉ: «phalasuttaṃ», not «paṭilābhasuttaṃ»)
        long = lambda ws: {B._run_form(str(w)) for w in ws if len(B._run_form(str(w))) >= OWN_LETTERS}
        until = lambda r: next((q[2] for q in runs if q[0] > r[0]), len(test))
        want = long(base[1:])
        has = {r: want & long(test[r[1]:until(r)]) for r in runs if r[0] >= s - 2 * len(base) - B.REACH and r[0] < f}
        more = [r for r in has if mine[r] >= mine[own] and has[r] > has.get(own, set())]
        if more:
            own = max(more, key=lambda r: (len(has[r]), -abs(r[0] - s)))
    moved = own[0] != s and not (own[0] < s < own[1])
    if moved:
        s = own[0]
        f = max(f, own[1])
    r = next((r for r in runs if r[0] > own[0]), None)
    if r is None:
        return s, len(test) if moved and pairs(base, test[s:]) >= pairs(base, test[s:f]) + OWN_PAIRS else f
    if mine[r] > max(follow[r], FIT):                       # its own name again, after the text
        return s, f
    z = _line(base, test, r)
    if follow[r] >= FIT and z - f <= 2 * len(base) + B.REACH:
        # far on, only over text of the unit's: what the edition prints before the next title may
        # be the next unit's already (SN 4.25, Eᵉ: its opening, before «dhītaro»)
        if z - f <= B.MAX_GAP or pairs(base, test[s:z]) - pairs(base, test[s:f]) >= OWN_PAIRS:
            return s, z
        return s, f
    if s < z < f and (moved or pairs(base, test[s:f]) - pairs(base, test[s:z]) < OWN_PAIRS):
        return s, z
    if z > f and pairs(base, test[s:z]) - pairs(base, test[s:f]) >= max(OWN_PAIRS, OWN_SHARE * len(base)):
        return s, z
    return s, f


def _reads(h: str, test: list, p: int) -> int:
    """Edits to read the letters `h` from the word `p` on; many when they begin with another."""
    got = ''.join(B.letters(x) for x in test[p:p + HEAD_WORDS + 3])
    return B._anchored(h, got[:len(h) + 6]) if got[:1] == h[:1] else len(h)


def _text_at(base: list, test: list, s: int, f: int):
    """`(word, skipped)`: where the unit's first words of text are, from `s` on, and how many
    base words come before them (its title, its place); None where they are not read."""
    want = lambda t: ''.join(B.letters(x) for x in base[t:t + HEAD_WORDS])
    best = None
    for t in range(0, min(4, max(1, len(base) - HEAD_WORDS))):
        h = want(t)
        if len(h) < 3 * HEAD_WORDS:
            continue
        for p in range(s, min(f, s + HEAD_REACH)):
            if _reads(h, test, p) <= HEAD_COST * len(h):
                # the best of the next few: a word before the text may read as its first letters
                # (Vin VII.26, Eᵉ: «ti ‖ tena kho pana samayena»)
                p = min(range(p, min(f, p + 3)), key=lambda q: (_reads(h, test, q), q))
                if best is None or p < best[0]:
                    best = (p, t)
                break
    return best


def _of_before(words: list, before: list) -> float:
    """Edits per letter to read `words`, together, as whole words the unit before ends with, or as
    its title; a shorter form of one of them counts when it is most of it («chaṭṭhasaṅghādiseso»,
    not «saṃghādisesa», for «chaṭṭhasaṅghādisesasikkhāpadaṃ»)."""
    a = ''.join(B.letters(x) for x in words)
    if len(a) < 3 or B.is_ordinal(a):                   # an ordinal alone says nothing
        return 1.0
    ws, best = [B.letters(x) for x in before[-TAIL_WORDS:]], 1.0
    for i in range(len(ws)):
        for n in range(1, len(words) + 2):
            b = ''.join(ws[i:i + n])
            if i + n > len(ws):
                break
            if abs(len(a) - len(b)) <= TAIL_COST * max(len(a), len(b)):
                best = min(best, B._rate(a, b))
            elif len(a) < len(b) and len(a) >= PART_OF * len(b):
                best = min(best, B._anchored(a, b) / len(a))
    title = B.letters(before[0])
    if len(a) >= PART_OF * len(title):
        best = min(best, B._anchored(a, title) / len(a), B._rate(a, title))
    return best


def past_before(base: list, test: list, s: int, f: int, sig: str, uid: str, before: list) -> int:
    """The start past what is the unit before's (rule 2)."""
    from foureditions.sources.layout_kinds import COLOPHON, TITLE
    if not before or f - s < HEAD_WORDS:
        return s
    if book_of(uid) in TITLED.get(sig, ()) and any(
            a == s and fit(test[a:z], base[0]) >= fit(test[a:z], before[0]) for a, z, _ in title_runs(base, test, sig)):
        return s                                        # on its own title already
    found = _text_at(base, test, s, f)
    if found is None or found[0] == s:
        return s
    (p, skipped), book = found, book_of(uid)
    # base words before those found, that the edition has too, are the text's (AN 3.149, Eᵉ: «tīhi»)
    while p > s and skipped > 0 and B._run_form(str(test[p - 1])) == B._run_form(str(base[skipped - 1])):
        p, skipped = p - 1, skipped - 1
    # …in another form too (Thig 1.7, Eᵉ: «dhīrā dhīrehi» for «vīrā vīrehi»; AN 10.154, Eᵉ)
    if skipped > 1 and B.letters(base[skipped - 1]) != 'pe':
        want = B.letters(base[skipped - 1])
        for n in (1, 2):
            if p - n >= s and B._rate(''.join(B.letters(x) for x in test[p - n:p]), want) <= B.TAKE_COST:
                p -= n
                break
    # where every sutta has its title before it, the one there is its own, however it reads
    # (SN 48.15, Eᵉ: «saṅkhitta»), with the place after it
    at = p
    if book in TITLED.get(sig, ()):
        c = p - 1
        while c >= max(s, p - B.MAX_GAP) and B.kind_of(test[c], sig) != TITLE:
            c -= 1
        if c >= max(s, p - B.MAX_GAP):
            at = c
            while at > s and B.kind_of(test[at - 1], sig) == TITLE and 'vagg' not in B.letters(test[at - 1]):
                at -= 1
            if at < c and at > s and 'vagg' in B.letters(test[at - 1]) and B.is_ordinal(B.letters(test[at])):
                at += 1
        else:
            while at > s and B._PLACE.match(B.letters(test[at - 1])):
                at -= 1
    elif B.letters(test[p - 1]) in RULE_CLASSES:
        at = p - 1                                      # the class the PTS heads each rule with
    p, head = at, test[s:at]
    if not head:
        return s
    if book in NAMED_AFTER:
        # the name after the text is the unit's own: the one before it is of the unit before
        close = [x for x in test[max(p, f - 3):f]]
        name = B._name(base[-2] if B.letters(base[-1]) in ('thero', 'theri') else base[-1])[:6]
        if len(name) == 6 and any(B.letters(x)[:6] == name for x in close) \
                or fit(close[-1:], base[0]) >= 1 - FIT_MORE:
            return p
    if len(head) > TAIL_WORDS:
        # a unit before, whole or nearly (AN 9.46, Eᵉ: AN 9.45)
        runs, theirs, ours = B._runs(head), B._runs(before), B._runs(base)
        n = sum(runs.values())
        its, own = (sum(v for r, v in runs.items() if r in x) for x in (theirs, ours))
        if its >= WHOLE_BEFORE * n and its - own >= WHOLE_MORE * n:
            return p
        return s
    named = lambda ws: fit(ws, base[0]) >= FIT and fit(ws, base[0]) >= fit(ws, before[0])
    if named(head) and (_of_before(head, before) > TAIL_COST / 4 or fit(head, base[0]) >= SURE > fit(head, before[0])):
        return s
    cut, mine = s, {B._run_form(str(x)) for x in base[:skipped]}
    # nothing is taken from the first word on that the base opens with (AN 3.149, Eᵉ: «tīhi»)
    last = next((i for i in range(s, p) if B._run_form(str(test[i])) in mine), p)
    for c in range(last, s, -1):
        part = test[s:c]
        if named(part[:1]) and _of_before(part[:1], before) > TAIL_COST / 4:
            break                                       # the unit's own title opens it
        if any(B._PLACE.fullmatch(B.letters(x)) or B.like_title(x, base[0]) for x in part):
            continue
        if _of_before(part, before) <= TAIL_COST:
            cut = c
            break
    while cut < p and (cut > s or B.letters(test[s]) == 'ti') and (B.letters(test[cut]) == 'ti' or B.kind_of(test[cut], sig) == COLOPHON
                       and not B.like_title(test[cut], base[0]) and book not in CLOSED_BY_SAMATTA):
        cut += 1
    if book in CLOSED_BY_SAMATTA:
        # the vagga's title, its number and the colophon of the hundred before, which the VRI
        # does not print here; the unit's own name, the last word before the text, stays
        marks = [i for i in range(cut, p - 1) if 'vagg' in B.letters(test[i]) or 'satak' in B.letters(test[i])
                 or B.letters(test[i]) == 'samattam' or len(B.letters(test[i])) == 1]
        if marks:                       # a title in several words stays whole (Thī-ap 32, Eᵉ)
            cut = marks[-1] + 1
            if cut < p and (B.is_ordinal(B.letters(test[cut])) or TENS.search(B.letters(test[cut]))):
                cut += 1                # «kuṭajapupphiyavaggo ekūnavīsatimo»
        elif 'vagg' in B.letters(test[p - 1]):
            cut = p
    return cut


def past_own_closing(base: list, test: list, s: int, f: int, uid: str) -> int:
    """The end at the unit's own «samattaṃ» (rule 3; Tha-ap 393, Eᵉ: «…apadānaṃ samattaṃ sela»)."""
    if book_of(uid) not in CLOSED_BY_SAMATTA or len(base) < 4:
        return f
    tail = {B.letters(x) for x in base[-4:]}
    for c in range(f - 1, max(s, f - 5), -1):
        if B.letters(test[c]) == 'samattam':
            rest = test[c + 1:f]
            return c + 1 if rest and not any(B.letters(x) in tail or B.is_ordinal(B.letters(x)) for x in rest) else f
    return f


#: the number of a vagga past the tenth, in the letters of `bounds.letters`
TENS = re.compile(r'(?:dasamo|[vb]isatimo|timsamo|timso|t[ta]*[lr]is[oa]|pannas[oa]|chatt?h?amo)$')


def past_own_vagga(base: list, test: list, s: int, f: int) -> int:
    """The end at the vagga's colophon, where the base closes with it and the edition prints it in
    the same two words with the next vagga after it (Vin VIII.13, Eᵉ: «parimaṇḍalavaggo paṭhamo ‖
    anād. p. ujjhaggikāya»)."""
    if len(base) < 4:
        return f
    a, b = (B.letters(x) for x in base[-2:])
    if not ('vagg' in a and B.is_ordinal(b)):
        return f
    at = [c for c in range(s + (f - s) // 2, f - 2) if B.letters(test[c]) == a and B.letters(test[c + 1]) == b]
    return at[0] + 2 if len(at) == 1 else f


def settle(base: list, test: list, s: int, f: int, sig: str, uid: str, neighbour) -> tuple:
    """`(start, end, rules)`: the edges after the three rules, and the names of those that moved
    one. `neighbour(n)`: the base words of the unit `n` places away."""
    said, before, after = [], list(neighbour(-1)), list(neighbour(1))
    if not base or f <= s:
        return s, f, said
    s1, f1 = by_titles(base, test, s, f, sig, uid, before, after)
    if (s1, f1) != (s, f) and max(len(base), f - s) <= PAIRS_MOST:
        had, now = pairs(base, test[s:f]), _opens(base, test, s)
        new = min((_opens(base, test, a) for a in range(s1, min(s1 + TITLE_MOST, f1))), default=1.0) if s1 != s else now
        if now <= HEAD_COST and new > now + FIT_MORE:   # its opening is where it was (SN 4.25)
            s1 = s
        sure = new <= HEAD_COST / 2 and now > OPENING_COST and f1 < len(test) and after \
            and any(q[2] <= f1 <= q[0] and fit(test[q[0]:q[1]], after[0]) >= SURE and len(B.letters(test[q[0]])) >= SURE_LETTERS for q in title_runs(base, test, sig))
        most = len(base) if sure else max(LOST_MOST, (LOST_SURE if new <= HEAD_COST and now > OPENING_COST else LOST_SHARE) * len(base))
        # words of the unit's alone were read and none would be: the title is another's
        # (SN 56.89, Eᵉ, on «dāsī»; SN 29.8, Eᵉ, on the first of four «tassa sutam»)
        own = _own_words(base, before, after)
        read = lambda a, z: own & {B._run_form(str(w))[:OWN_LETTERS] for w in test[a:z]}
        held = read(s, f)
        for a, z in ((s1, f1), (s1, f), (s, f1)):       # both edges, or the one that holds
            if a < z and (a, z) != (s, f) and (not held or read(a, z)) \
                    and had - pairs(base, test[a:z]) <= most:
                s, f = a, z
                said.append('títulos de la edición')
                break
    s1 = past_before(base, test, s, f, sig, uid, before)
    if s < s1 < f:
        s = s1
        said.append('final de la unidad anterior')
    f1 = past_own_closing(base, test, s, f, uid)
    if s < f1 < f:
        f = f1
        said.append('tras el «samattaṃ» propio')
    f1 = past_own_vagga(base, test, s, f)
    if s < f1 < f:
        f = f1
        said.append('tras el colofón propio del vagga')
    return s, f, said
