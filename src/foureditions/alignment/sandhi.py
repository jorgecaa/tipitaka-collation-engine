# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Phrase sandhi against compound: is a word-division difference a convention or a variant?

Jorge, 2026-12-12: «"paṭhamaṃ jhānaṃ" es lectura variante de "paṭhamajjhānaṃ"»; the table of the
cases is `research/sandhi/`. A joined form that the DPD knows as a word (a compound, its
inflection) is a variant. One that is the separated words joined by the external sandhi of
Geiger's grammar (§§ 69–74: vowels that meet, niggahīta before a vowel or a consonant, the hiatus
consonant) and that the DPD does not know is a convention: no variant («imaṃ lokaṃ» /
«imallokaṃ», «no ca āsavā» / «nocāasavā»).
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.sandhi')

import functools
import os
import re
import sqlite3

from foureditions.config.runtime import project_path

VOWELS = 'aāiīuūeo'
LONG = {'a': 'ā', 'i': 'ī', 'u': 'ū', 'ā': 'ā', 'ī': 'ī', 'ū': 'ū', 'e': 'e', 'o': 'o'}
SHORT = {'ā': 'a', 'ī': 'i', 'ū': 'u'}
#: the nasal of each class before which the niggahīta turns (Geiger § 74)
NASAL = {'k': 'ṅ', 'g': 'ṅ', 'c': 'ñ', 'j': 'ñ', 'ṭ': 'ṇ', 'ḍ': 'ṇ', 't': 'n', 'd': 'n',
         'n': 'n', 'p': 'm', 'b': 'm', 'm': 'm'}
#: consonants that fill a hiatus (Geiger § 73)
HIATUS = 'myrdvth'
#: § 73.6: n too (vehāsā-n-upasaṃkamiṃ); apart, to switch it off in a measurement
HIATUS_N = 'n'
#: words that restore their original final `d` before a vowel (Geiger § 72.1: etad-avoca,
#: yad-idaṃ, sakid eva, ahud eva; § 73.4: puna-d-eva, bahu-d-eva)
RESTORED_D = {'yaṃ': 'yad', 'taṃ': 'tad', 'etaṃ': 'etad', 'kiṃ': 'kid', 'sakiṃ': 'sakid',
              'ahu': 'ahud', 'puna': 'punad', 'bahu': 'bahud', 'samma': 'sammad',
              'cha': 'chaḷ', 'puthu': 'puthag', 'pa': 'pag'}     # § 72.1: chaḷ ete, puthag eva
#: second words whose original initial consonant group comes back after a vowel (Geiger § 74.1:
#: muni ppakāsayī, na ppajahanti from pra-; tatra ssu from svid)
REGROUPED = ('pa', 'pā', 'su', 'ssu')
#: words one edition writes for the other (Jorge, 2026-12-13: «muchas veces etaṃ se escribe taṃ.
#: son sinónimos y a veces se intercambian»): «evañhi taṃ» / «evañhetaṃ» is «evañhi etaṃ» joined
SAME_WORD = {'taṃ': ('etaṃ',), 'etaṃ': ('taṃ',)}
#: § 66.1: side-forms that became independent words (eva/yeva/va, iva/viya/va, api/pi,
#: idāni/dāni); an equivalence like SAME_WORD, used only with the rule 'sideforms' (not approved)
SIDE_FORMS = [('eva', 'yeva', 'va', 'ñeva'), ('iva', 'viya', 'va'), ('api', 'pi'), ('idāni', 'dāni')]
#: the rules beyond the first version, by group of the junction table (2026-12-13); a
#: measurement may turn one off to see what it resolves
RULES = {'elision', 'restored', 'prothesis', 'regroup', 'nasal_vowel', 'icceva', 'hiatus_short',
         'as_before_s', 'nh'}


def letters(w: str) -> str:
    return re.sub(r'[^a-zāīūṅñṭḍṇḷṃ]', '', w.lower().replace('ṁ', 'ṃ'))


def joins(x: str, y: str) -> set:
    """The forms `x` and `y` may take joined by external sandhi."""
    out = {x + y}
    if not x or not y:
        return out
    a, b = x[-1], y[0]
    if a == 'ṃ':
        s = x[:-1]
        out |= {s + y, s + 'm' + y}
        if b in NASAL:
            out.add(s + NASAL[b] + y)
        if b == 'h' and 'nh' in RULES:
            out.add(s + 'ñ' + y)                     # § 74.3: cittañ hi
        if b in 'yl':
            out.add(s + ('ññ' if b == 'y' else 'll') + y[1:])
        if b not in VOWELS:
            out.add(s + b + y)                       # assimilation: ṃ + C → CC
        elif 'elision' in RULES:                     # § 69-71: the initial vowel elided
            out |= {s + y[1:], s + 'm' + y[1:]}
        if b in VOWELS and 'restored' in RULES and x in RESTORED_D:
            out.add(RESTORED_D[x] + y)               # § 72.1: yaṃ eko → yadeko
        if b in VOWELS and 'prothesis' in RULES:     # § 72.2: y before i/e, v before u/o
            out.add(x + ('y' if b in 'iīeaā' else 'v') + y)
        if b in VOWELS and 'nasal_vowel' in RULES and s and s[-1] in VOWELS:
            out |= joins(s, y)                       # § 71.2a: the vowel sandhi without the ṃ
            out.add(s[:-1] + LONG[s[-1]] + 'm' + y)  # § 71.2b: passatām-iva
    elif a in VOWELS and b in VOWELS:
        s, t = x[:-1], y[1:]
        out |= {x + t, s + LONG[b] + t, s + LONG[a] + t}
        # the final vowel elided (§ 69-70); a final e/o only so before a closed syllable
        # (y' assa from ye assa): before an open one the next vowel is lengthened (§ 71.1b:
        # y' āham from ye aham; sac' āham), which `s + LONG[b] + t` already gives
        if a not in 'eo' or (len(y) > 2 and y[1] not in VOWELS and y[2] not in VOWELS):
            out.add(s + y)
        if a in 'aā' and b in 'iī':
            out.add(s + 'e' + t)
        if a in 'aā' and b in 'uū':
            out.add(s + 'o' + t)
        if a in 'iīe':
            out |= {s + 'y' + y, s + 'y' + LONG[b] + t}
        if a in 'uūo':
            out |= {s + 'v' + y, s + 'v' + LONG[b] + t}
        out |= {x + h + y for h in HIATUS}
        if 'hiatus_short' in RULES:
            out |= {s + SHORT.get(a, a) + h + y for h in HIATUS}              # § 73.2: hitva-m-aññaṃ
        if 'hiatus_n' in RULES:          # off: the n makes another ending (suttake/suttakena ahaṃ)
            out |= {x + h + y for h in HIATUS_N} | {s + SHORT.get(a, a) + h + y for h in HIATUS_N}
        if 'icceva' in RULES and x.endswith('ti'):
            out.add(x[:-2] + 'cc' + y)               # § 70.2a: icc eva
        if 'restored' in RULES and x in RESTORED_D:
            out.add(RESTORED_D[x] + y)
    elif a in VOWELS:
        out |= {x[:-1] + LONG.get(a, a) + y, x[:-1] + SHORT.get(a, a) + y, x + b + y}
        if 'as_before_s' in RULES and a == 'o' and b == 's':
            out.add(x[:-1] + 'as' + y)               # § 74.2: tayas su
        if 'regroup' in RULES and y.startswith(REGROUPED):
            g = y[1:] if y.startswith('ssu') else y  # § 74.1: muni ppakāsayī, tatra ssu
            out |= {x + g[0] + g, x[:-1] + SHORT.get(a, a) + g[0] + g}
    return out


@functools.lru_cache(maxsize=1)
def _dpd():
    path = project_path('data', 'dpd', 'dpd.db')
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    from foureditions.config import ram
    path = ram.dictionary(path)
    return sqlite3.connect(f'file:{path}?mode=ro', uri=True, check_same_thread=False)


@functools.lru_cache(maxsize=200000)
def dpd_word(w: str) -> bool:
    """Whether the DPD knows `w` as a word (a headword's form, compounds included)."""
    c = _dpd()
    if c is None:
        return False
    r = c.execute('SELECT headwords FROM lookup WHERE lookup_key = ?', (w,)).fetchone()
    if not (r and r[0] and len(r[0]) > 2):
        return False
    # a DPD headword of part of speech `sandhi` (sacāhaṃ = sace ahaṃ) is the phrase joined,
    # not a compound (2026-12-13)
    ids = [int(x) for x in re.findall(r'\d+', r[0])]
    q = 'SELECT 1 FROM dpd_headwords WHERE pos != ? AND id IN (%s) LIMIT 1' % ','.join('?' * len(ids))
    return c.execute(q, ('sandhi', *ids)).fetchone() is not None


def _alts(w: str) -> tuple:
    out = (w, *SAME_WORD.get(w, ()))
    if 'sideforms' in RULES:
        out += tuple(f for group in SIDE_FORMS if w in group for f in group if f != w)
    return out


def phrase_sandhi(split: list, joined: list) -> bool:
    """Whether the words of `joined` are those of `split` run together by external sandhi only,
    with at least one junction changed, and no joined form a word the DPD knows (a compound)."""
    s, j = [letters(w) for w in split], [letters(w) for w in joined]
    if not s or not j or len(j) >= len(s):
        return False
    i, changed = 0, False
    for target in j:
        if i >= len(s):
            return False
        forms, k = set(_alts(s[i])), i + 1
        while target not in forms and k < len(s):
            # every form so far is the whole run joined: only those that begin the target stay
            forms = {f2 for f in forms for y in _alts(s[k])
                     for f2 in joins(f, y) if target.startswith(f2)}
            if not forms or len(forms) > 64:
                return False
            k += 1
        if target not in forms:
            return False
        if k - i > 1:
            if dpd_word(target):
                return False                         # a compound: a variant (Jorge, 2026-12-12)
            if target != ''.join(s[i:k]):
                changed = True
        i = k
    return i == len(s) and changed
