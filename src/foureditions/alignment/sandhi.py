"""Phrase sandhi against compound: is a word-division difference a convention or a variant?

Jorge, 2026-12-12: «"paṭhamaṃ jhānaṃ" es lectura variante de "paṭhamajjhānaṃ"»; the table of the
cases is `research/sandhi/`. A joined form that the DPD knows as a word (a compound, its
inflection) is a variant. One that is the separated words joined by the external sandhi of
Geiger's grammar (§§ 69–74: vowels that meet, niggahīta before a vowel or a consonant, the hiatus
consonant) and that the DPD does not know is a convention: no variant («imaṃ lokaṃ» /
«imallokaṃ», «no ca āsavā» / «nocāasavā»).
"""
from __future__ import annotations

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
        if b in 'yl':
            out.add(s + ('ññ' if b == 'y' else 'll') + y[1:])
        if b not in VOWELS:
            out.add(s + b + y)                       # assimilation: ṃ + C → CC
    elif a in VOWELS and b in VOWELS:
        s, t = x[:-1], y[1:]
        out |= {s + y, x + t, s + LONG[b] + t, s + LONG[a] + t}
        if a in 'aā' and b in 'iī':
            out.add(s + 'e' + t)
        if a in 'aā' and b in 'uū':
            out.add(s + 'o' + t)
        if a in 'iīe':
            out |= {s + 'y' + y, s + 'y' + LONG[b] + t}
        if a in 'uūo':
            out |= {s + 'v' + y, s + 'v' + LONG[b] + t}
        out |= {x + h + y for h in HIATUS}
    elif a in VOWELS:
        out |= {x[:-1] + LONG.get(a, a) + y, x[:-1] + SHORT.get(a, a) + y, x + b + y}
    return out


@functools.lru_cache(maxsize=1)
def _dpd():
    path = project_path('data', 'dpd', 'dpd.db')
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    return sqlite3.connect(f'file:{path}?mode=ro', uri=True, check_same_thread=False)


@functools.lru_cache(maxsize=200000)
def dpd_word(w: str) -> bool:
    """Whether the DPD knows `w` as a word (a headword's form, compounds included)."""
    c = _dpd()
    if c is None:
        return False
    r = c.execute('SELECT length(headwords) FROM lookup WHERE lookup_key = ?', (w,)).fetchone()
    return bool(r and r[0] and r[0] > 2)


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
        forms, k = {s[i]}, i + 1
        while target not in forms and k < len(s):
            # every form so far is the whole run joined: only those that begin the target stay
            forms = {f2 for f in forms for f2 in joins(f, s[k]) if target.startswith(f2)}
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
