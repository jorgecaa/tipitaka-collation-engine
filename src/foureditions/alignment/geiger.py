"""Geiger's phonetic rules (*A Pāli Grammar*), as a distance between a lemma and a
reading (Jorge, 2026-10-28: "Coming out in geiger means the reading is valid in Eᵉ, and
if there is a difference it must be ready to receive its respective critical note in the
generation"; by his choice, "explained by its rules", one to three changes, and only in
/ee-sola-kn).

`explain(lema, lectura)` says with how many of the changes Geiger describes one goes from the
reading to the lemma, and which: vowel quantity (§§ 5–6, 10, 32–33), e/o ↔ i/u (§ 15), dental ↔
retroflex (§§ 42, 64), y ↔ v (§ 46), aspiration (§§ 40, 62), voicing (§§ 38–39, 61),
r ↔ l (§§ 44–45), niggahīta (§§ 66, 68), simple ↔ double and svarabhakti (§§ 29–31). It compares
by Pāli letters (aspirates are one), without spaces or signs.

Measured before using it (2026-10-28), with the hand answers of /ce-sola of the four
nikāyas as control: one to three changes explain 57 % of the good readings, but
also 41 % of the Sinhalese errata and 11 of 18 of the PTS. **It does not separate a reading
from an erratum**: it says the difference is of the kind Geiger describes, not that the book
prints it. The grammar's text is not copied here.
"""
import functools
import unicodedata

_ASPIRATES = {'kh', 'gh', 'ch', 'jh', 'ṭh', 'ḍh', 'th', 'dh', 'ph', 'bh'}
_VOWELS = 'aāiīuūeo'
LIMIT = 3


def letters(s: str) -> tuple:
    """`s` in Pāli letters, without spaces or signs; an aspirate is one letter."""
    s = unicodedata.normalize('NFC', s).lower().replace('ṁ', 'ṃ')
    s = ''.join(ch for ch in s if ch.isalpha())
    out, i = [], 0
    while i < len(s):
        if s[i:i + 2] in _ASPIRATES:
            out.append(s[i:i + 2])
            i += 2
        else:
            out.append(s[i])
            i += 1
    return tuple(out)


def _pairs(rule, *ps):
    return {frozenset(p): rule for p in ps}


#: the substitutions of one letter by another, with the rule that describes them
SUBSTITUTIONS = {
    **_pairs('cantidad vocálica (§§ 5–6, 10, 32–33)', ('a', 'ā'), ('i', 'ī'), ('u', 'ū')),
    **_pairs('e/o ↔ i/u (§ 15)', ('e', 'i'), ('o', 'u'), ('e', 'ī'), ('o', 'ū')),
    **_pairs('dental ↔ retrofleja (§§ 42, 64)', ('t', 'ṭ'), ('th', 'ṭh'), ('d', 'ḍ'),
             ('dh', 'ḍh'), ('n', 'ṇ'), ('l', 'ḷ')),
    **_pairs('y ↔ v (§ 46)', ('y', 'v')),
    **_pairs('aspiración (§§ 40, 62)', ('k', 'kh'), ('g', 'gh'), ('c', 'ch'), ('j', 'jh'),
             ('ṭ', 'ṭh'), ('ḍ', 'ḍh'), ('t', 'th'), ('d', 'dh'), ('p', 'ph'), ('b', 'bh')),
    **_pairs('sonorización (§§ 38–39, 61)', ('k', 'g'), ('c', 'j'), ('ṭ', 'ḍ'), ('t', 'd'),
             ('p', 'b'), ('kh', 'gh'), ('th', 'dh'), ('ph', 'bh')),
    **_pairs('r ↔ l (§§ 44–45)', ('r', 'l')),
    **_pairs('niggahīta (§§ 66, 68)', ('ṃ', 'm'), ('ṃ', 'n'), ('ṃ', 'ñ'), ('ṃ', 'ṇ'), ('ṃ', 'ṅ')),
}
_GEMINATE = 'simple ↔ doble (§§ 5–6, 32–33)'
_SVARABHAKTI = 'svarabhakti (§§ 29–31)'
_NIGGAHITA = 'niggahīta (§§ 66, 68)'


def _geminate(x: tuple, k: int) -> bool:
    """Is the consonant `x[k]` the first of a double (`kk`, or `k` before `kh`)?"""
    if k + 1 >= len(x) or x[k] in _VOWELS or x[k] == 'ṃ':
        return False
    return x[k] == x[k + 1] or (x[k + 1] in _ASPIRATES and x[k + 1][0] == x[k])


@functools.lru_cache(maxsize=65536)
def explain(lemma: str, reading: str, limit: int = LIMIT):
    """`(n, reglas)`: Geiger's changes, from 1 to `limit`, that take the reading to the lemma;
    `None` if they are equal in letters or more are needed (or one that is not Geiger's)."""
    a, b = letters(lemma), letters(reading)
    n, m = len(a), len(b)

    @functools.lru_cache(None)
    def f(i, j):
        if i == n and j == m:
            return (0, ())
        mejor = (99, ())

        def test(cost, rule, ni, nj):
            nonlocal mejor
            r = f(ni, nj)
            if r[0] + cost < mejor[0]:
                mejor = (r[0] + cost, r[1] + ((rule,) if rule else ()))
        if i < n and j < m and a[i] == b[j]:
            test(0, None, i + 1, j + 1)
        if i < n and j < m and frozenset((a[i], b[j])) in SUBSTITUTIONS:
            test(1, SUBSTITUTIONS[frozenset((a[i], b[j]))], i + 1, j + 1)
        if i < n and _geminate(a, i):
            test(1, _GEMINATE, i + 1, j)
        if j < m and _geminate(b, j):
            test(1, _GEMINATE, i, j + 1)
        if i < n and a[i] in 'aiu':
            test(1, _SVARABHAKTI, i + 1, j)
        if j < m and b[j] in 'aiu':
            test(1, _SVARABHAKTI, i, j + 1)
        if i < n and a[i] == 'ṃ':
            test(1, _NIGGAHITA, i + 1, j)
        if j < m and b[j] == 'ṃ':
            test(1, _NIGGAHITA, i, j + 1)
        return mejor
    r = f(0, 0)
    return r if 0 < r[0] <= limit else None


# ─────────────────────────────────────────── the rules in their context (2026-11-01)
# Jorge, 2026-11-01: "ideally geiger could equate the reading of Ee with that
# of VRI by means of its rules"; he approved one condition per rule, read from each § of the grammar
# ("That's fine"), "but also consider the phonetic variants". `explain`
# (above) stays as it was —the Khuddaka page uses it—; this is another function.
# Where Geiger gives a list of words and not a rule (loose retroflexes, aspiration,
# r ↔ l), the two possible readings go as an option, because Jorge has not chosen yet.

_LONG_TO_SHORT = {'ā': 'a', 'ī': 'i', 'ū': 'u'}
_LONG = {v: k for k, v in _LONG_TO_SHORT.items()}
_NASALS = {'ṅ', 'ñ', 'ṇ', 'n', 'm'}
#: § 29: «only the consonant groups containing r, l, y, v or a nasal are resolved»
_SVARA_GROUP = {'r', 'l', 'y', 'v'} | _NASALS
_KIND = {**dict.fromkeys(('k', 'kh', 'g', 'gh'), 'ṅ'), **dict.fromkeys(('c', 'ch', 'j', 'jh'), 'ñ'),
          **dict.fromkeys(('ṭ', 'ṭh', 'ḍ', 'ḍh'), 'ṇ'), **dict.fromkeys(('t', 'th', 'd', 'dh'), 'n'),
          **dict.fromkeys(('p', 'ph', 'b', 'bh'), 'm')}
#: § 64: the dental groups that become retroflex
_RETROFLEX_GROUPS = {('t', 't'): ('ṭ', 'ṭ'), ('t', 'th'): ('ṭ', 'ṭh'), ('d', 'd'): ('ḍ', 'ḍ'),
                 ('d', 'dh'): ('ḍ', 'ḍh'), ('n', 't'): ('ṇ', 'ṭ')}
#: §§ 42–43: the words Geiger gives with a loose retroflex (pairs of pieces)
RETROFLEX_LIST = (('paṭham', 'patham'), ('paṭhav', 'pathav'), ('sakuṇ', 'sakun'), ('saṇati', 'sanati'),
               ('ñāṇ', 'ñān'), ('haṭ', 'hat'), ('vyāvaṭ', 'vyāvat'), ('kaṭhit', 'kathit'),
               ('ḍas', 'das'), ('ḍaṃs', 'daṃs'), ('ḍah', 'dah'), ('ḍāh', 'dāh'), ('veḷu', 'venu'))
#: §§ 40, 62: the words Geiger gives with aspiration or without it
ASPIRATE_LIST = (('sunakh', 'sunak'), ('sukhum', 'sukum'), ('kakudh', 'kakud'), ('khīl', 'kīl'),
                ('khujj', 'kujj'), ('thus', 'tus'), ('pharus', 'parus'), ('pharas', 'paras'),
                ('bhis', 'bis'), ('bhus', 'bus'), ('kaphoṇ', 'kapoṇ'), ('khudh', 'khud'),
                ('kathik', 'katik'), ('siṅghāṭ', 'siṅgāṭ'), ('pipphal', 'pippal'),
                ('tattha', 'tatta'), ('sotthiy', 'sottiy'), ('khīḍ', 'kīḍ'), ('lodh', 'lodd'),
                ('mucch', 'mucc'))

_RETRO = {frozenset(p) for p in (('t', 'ṭ'), ('th', 'ṭh'), ('d', 'ḍ'), ('dh', 'ḍh'), ('n', 'ṇ'),
                                  ('l', 'ḷ'), ('ḍ', 'ḷ'))}
_ASPIRATE = {frozenset(p) for p in (('k', 'kh'), ('g', 'gh'), ('c', 'ch'), ('j', 'jh'), ('ṭ', 'ṭh'),
                                   ('ḍ', 'ḍh'), ('t', 'th'), ('d', 'dh'), ('p', 'ph'), ('b', 'bh'))}
_VOICED = {frozenset(p) for p in (('k', 'g'), ('c', 'j'), ('ṭ', 'ḍ'), ('t', 'd'), ('p', 'b'),
                                   ('kh', 'gh'), ('th', 'dh'), ('ph', 'bh'), ('p', 'v'))}
_EO = {frozenset(p) for p in (('e', 'i'), ('o', 'u'), ('e', 'ī'), ('o', 'ū'))}


def _cons(x) -> bool:
    return x is not None and x not in _VOWELS and x not in ('#', 'ṃ')


def _vocabulary(x) -> bool:
    return x is not None and x in _VOWELS


def _with_bounds(s: str) -> tuple:
    """The letters of `s` with `#` between word and word and at both ends."""
    out = ['#']
    for w in s.split():
        ls = letters(w)
        if ls:
            out += list(ls) + ['#']
    return tuple(out)


def _word(x: tuple, k: int) -> str:
    i = k
    while i > 0 and x[i - 1] != '#':
        i -= 1
    j = k
    while j < len(x) and x[j] != '#':
        j += 1
    return ''.join(x[i:j])


def _gem(x: tuple, k: int) -> bool:
    """Is `x[k]` the first of a double (`kk`, or `k` before `kh`)?"""
    if not (0 <= k < len(x) - 1) or not _cons(x[k]):
        return False
    return x[k + 1] == x[k] or (x[k + 1] in _ASPIRATES and x[k + 1][0] == x[k])


@functools.lru_cache(maxsize=65536)
def explain_in_context(lemma: str, reading: str, verso: bool = False, junctures: tuple = (),
                        retro: str = 'lista', aspira: str = 'lista', rl: str = 'prefijo',
                        limit: int = LIMIT):
    """Like `explain`, but each rule only where Geiger describes it:

    - vowel quantity: the law of morae as **one** change (short vowel + double ↔ long +
      simple; short + ṃ ↔ long, §§ 5–6), before the endings -hi/-su (§ 10.1), at the
      juncture of a compound (§ 33), or in verse (§ 32);
    - e/o ↔ i/u before a double or a group (§§ 10, 15); e/o + double ↔ e/o + simple (§ 5);
    - simple ↔ double: with the quantity that compensates it (above), after e/o, at the juncture or at the
      start of a word, or in verse;
    - svarabhakti: i/u (a, only with a before and after) between two consonants of which one
      is r, l, y, v or a nasal (§§ 29–31);
    - retroflexes: the groups tt/dd/ddh/nt (§ 64), paṭi-/pati-, ḍ/ḷ between vowels (§ 42);
      loose, `retro='lista'` (only `RETROFLEX_LIST`) or `'libre'`;
    - y ↔ v between vowels (§ 46); voicing between vowels or after a nasal (§§ 38, 61);
    - aspiration: `aspira='lista'` (`ASPIRATE_LIST`) or `'grupo'` (next to another consonant);
    - r ↔ l: `rl='prefijo'` (pari-/pali-, § 44) or `'libre'`;
    - niggahīta: ṃ ↔ the nasal of the following class, ṃ ↔ m before a vowel or at the end of a word;
      losing it, only in verse (§ 32).

    `junturas`: indices of `_with_bounds(lema)` where a compound member starts.
    Word division does not count (the `#` are skipped for free)."""
    a, b = _with_bounds(lemma), _with_bounds(reading)
    n, m = len(a), len(b)
    if tuple(x for x in a if x != '#') == tuple(x for x in b if x != '#'):
        return None
    jun = set(junctures)

    def ok_sub(i, j):
        x, y = a[i], b[j]
        p = frozenset((x, y))
        ant_a, sig_a = a[i - 1] if i else None, a[i + 1] if i + 1 < n else None
        previous_b, sig_b = b[j - 1] if j else None, b[j + 1] if j + 1 < m else None
        if p in ({frozenset(q) for q in (('a', 'ā'), ('i', 'ī'), ('u', 'ū'))}):
            end = lambda s, k: tuple(s[k + 1:k + 4]) in (('h', 'i', '#'), ('s', 'u', '#'))
            if verso or (end(a, i) and end(b, j)) or i in jun or i + 1 in jun:
                return 'cantidad vocálica (§§ 6, 10, 32–33)'
            return None
        if p in _EO:
            if (_cons(sig_a) and _cons(a[i + 2] if i + 2 < n else None)) or \
                    (_cons(sig_b) and _cons(b[j + 2] if j + 2 < m else None)):
                return 'e/o ↔ i/u (§§ 10, 15)'
            return None
        if p in _RETRO:
            if p == frozenset(('ḍ', 'ḷ')) and _vocabulary(ant_a) and _vocabulary(sig_a):
                return 'dental ↔ retrofleja (§ 42)'
            if p == frozenset(('t', 'ṭ')) and tuple(a[max(0, i - 2):i]) == ('p', 'a') and sig_a == 'i':
                return 'dental ↔ retrofleja (§ 42: paṭi-)'
            if retro == 'libre':
                return 'dental ↔ retrofleja (§§ 42–43)'
            wa, wb = _word(a, i), _word(b, j)
            if any((r in wa and d in wb) or (d in wa and r in wb) for r, d in RETROFLEX_LIST):
                return 'dental ↔ retrofleja (§§ 42–43, palabra de la lista)'
            return None
        if p == frozenset(('y', 'v')):
            return 'y ↔ v (§ 46)' if _vocabulary(ant_a) and _vocabulary(sig_a) and _vocabulary(previous_b) and _vocabulary(sig_b) else None
        if p in _ASPIRATE:
            if aspira == 'grupo' and (_cons(ant_a) or _cons(sig_a) or _cons(previous_b) or _cons(sig_b)):
                return 'aspiración (§ 62, en grupo)'
            wa, wb = _word(a, i), _word(b, j)
            if any((h in wa and s in wb) or (s in wa and h in wb) for h, s in ASPIRATE_LIST):
                return 'aspiración (§§ 40, 62, palabra de la lista)'
            return None
        if p in _VOICED:
            if (_vocabulary(ant_a) and _vocabulary(sig_a)) or ant_a in _NASALS or ant_a == 'ṃ':
                return 'sonorización (§§ 38, 61)'
            return None
        if p == frozenset(('r', 'l')):
            if rl == 'libre' or (tuple(a[max(0, i - 2):i]) == ('p', 'a') and sig_a == 'i'):
                return 'r ↔ l (§ 44)'
            return None
        if 'ṃ' in p:
            nasal = (p - {'ṃ'})
            if not nasal:
                return None
            nasal = next(iter(nasal))
            sig = sig_a if x == 'ṃ' else sig_b
            if nasal in _NASALS and _KIND.get(sig) == nasal:
                return 'niggahīta (§ 66)'
            if nasal == 'm' and (_vocabulary(sig) or sig == '#'):
                return 'niggahīta (§ 66)'
        return None

    def ok_delete(x, k, v):
        """`x[k]` is extra in `x` against the other side: does some rule allow it?"""
        ant, sig = (x[k - 1] if k else None), (x[k + 1] if k + 1 < len(x) else None)
        if _gem(x, k) and (verso or ant in ('e', 'o', '#') or (v and k in jun)
                           or (not v and False)):
            return 'simple ↔ doble (§§ 5, 32–33)'
        if x[k] in ('i', 'ī', 'u', 'a') and _cons(ant) and _cons(sig) and \
                (ant in _SVARA_GROUP or sig in _SVARA_GROUP):
            if x[k] != 'a' or (_vocabulary(x[k - 2] if k >= 2 else None) and x[k - 2] in 'aā'
                               and _vocabulary(x[k + 2] if k + 2 < len(x) else None) and x[k + 2] in 'aā'):
                return 'svarabhakti (§§ 29–31)'
        if x[k] == 'ṃ' and verso:
            return 'niggahīta (§ 32, verso)'
        return None

    @functools.lru_cache(None)
    def f(i, j):
        if i == n and j == m:
            return (0, ())
        mejor = (99, ())

        def test(cost, rule, ni, nj):
            nonlocal mejor
            r = f(ni, nj)
            if r[0] + cost < mejor[0]:
                mejor = (r[0] + cost, r[1] + ((rule,) if rule else ()))
        if i < n and a[i] == '#':
            test(0, None, i + 1, j)
        if j < m and b[j] == '#':
            test(0, None, i, j + 1)
        if i < n and j < m and a[i] == b[j]:
            test(0, None, i + 1, j + 1)
        if i < n and j < m and a[i] != '#' and b[j] != '#':
            r = ok_sub(i, j)
            if r:
                test(1, r, i + 1, j + 1)
        # law of morae, a single change (§§ 5–6): short + double ↔ long + simple;
        # e/o + double ↔ e/o + simple; short + ṃ ↔ long
        for x, y, i0, j0, inverted in ((a, b, i, j, False), (b, a, j, i, True)):
            if i0 + 2 < len(x) and j0 + 1 < len(y) and _vocabulary(x[i0]) and _gem(x, i0 + 1) \
                    and y[j0 + 1] == x[i0 + 2] and (y[j0] == _LONG.get(x[i0])
                                                     or (y[j0] == x[i0] and x[i0] in 'eo')):
                test(1, 'ley de las moras (§§ 5–6)', *((j0 + 2, i0 + 3) if inverted else (i0 + 3, j0 + 2)))
            if i0 + 1 < len(x) and j0 < len(y) and x[i0] in _LONG and x[i0 + 1] == 'ṃ' \
                    and y[j0] == _LONG[x[i0]] and (j0 + 1 >= len(y) or y[j0 + 1] != 'ṃ'):
                test(1, 'ley de las moras: ṃ ↔ vocal larga (§ 6)',
                       *((j0 + 1, i0 + 2) if inverted else (i0 + 2, j0 + 1)))
        # dental groups ↔ retroflex (§ 64), one change
        if i + 1 < n and j + 1 < m:
            pa, pb = (a[i], a[i + 1]), (b[j], b[j + 1])
            if _RETROFLEX_GROUPS.get(pa) == pb or _RETROFLEX_GROUPS.get(pb) == pa:
                test(1, 'dental ↔ retrofleja (§ 64, grupo)', i + 2, j + 2)
        if i < n and a[i] != '#':
            r = ok_delete(a, i, True)
            if r:
                test(1, r, i + 1, j)
        if j < m and b[j] != '#':
            r = ok_delete(b, j, False)
            if r:
                test(1, r, i, j + 1)
        return mejor
    r = f(0, 0)
    return r if 0 < r[0] <= limit else None



