#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""pali_script — transliteration of Sinhalese Pāli to roman.

Python reimplementation of the SINH → LATN path of `pali-converter`
(github.com/pnfo/pali-converter), the converter the Buddha Jayanti app
itself uses. The correspondence table is extracted from its `index.js`,
not transcribed by hand, and the output is checked character by character against it.

    >>> from pali_script import to_roman
    >>> to_roman('එවං මෙ සුතං')
    'Evaṃ me sutaṃ'

Why in Python and not calling the original: the BJT corpus is 285 files
and converting it by subprocess forces going back and forth to Node on each batch. Here it is
one more function.

**The check against the original lives in `test_bjt.py`**, not in a file
of its own: `test_la_transliteracion_coincide_con_el_convertidor_original` runs
`pali-converter` under Node over real text of the corpus and requires **zero
differences**; it is skipped whole if Node, the original or the source corpus is missing.
This line said `test_pali_script.py`, which does not exist — a test that does exist,
cited by a name that does not, which is how one ends up looking for what was already
done.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.pali_script')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import re

# ---------------------------------------------------------------- table
# Extracted from the converter's three tables: consonants, signs and dependent
# vowels. Column 0 = Sinhalese, column 2 = roman.
SINH_TO_LATN = {
    'ක': 'k', 'ඛ': 'kh', 'ග': 'g', 'ඝ': 'gh', 'ඞ': 'ṅ',
    'ච': 'c', 'ඡ': 'ch', 'ජ': 'j', 'ඣ': 'jh', 'ඤ': 'ñ',
    'ට': 'ṭ', 'ඨ': 'ṭh', 'ඩ': 'ḍ', 'ඪ': 'ḍh', 'ණ': 'ṇ',
    'ත': 't', 'ථ': 'th', 'ද': 'd', 'ධ': 'dh', 'න': 'n',
    'ප': 'p', 'ඵ': 'ph', 'බ': 'b', 'භ': 'bh', 'ම': 'm',
    'ය': 'y', 'ර': 'r', 'ල': 'l', 'ළ': 'ḷ', 'ව': 'v',
    'ස': 's', 'හ': 'h', 'ශ': 'ś', 'ෂ': 'ş',
    # independent vowels
    'අ': 'a', 'ආ': 'ā', 'ඉ': 'i', 'ඊ': 'ī', 'උ': 'u', 'ඌ': 'ū',
    'එ': 'e', 'ඔ': 'o', 'ඓ': 'ai', 'ඖ': 'au',
    'ඍ': 'ṛ', 'ඎ': 'ṝ', 'ඏ': 'l̥', 'ඐ': 'ḹ', 'ඇ': 'æ', 'ඈ': 'ǣ',
    # signs
    'ං': 'ṃ',           # niggahīta
    'ඃ': 'ḥ',           # visarga
    '්': '',            # virama: suppresses the inherent vowel
    # Sinhalese digits (in this corpus they are in ASCII, but the table carries them)
    '0': '0', '1': '1', '2': '2', '3': '3', '4': '4',
    '5': '5', '6': '6', '7': '7', '8': '8', '9': '9',
    # dependent vowels
    'ා': 'ā', 'ි': 'i', 'ී': 'ī', 'ු': 'u', 'ූ': 'ū', 'ෙ': 'e', 'ො': 'o',
    'ෛ': 'ai', 'ෞ': 'au', 'ෘ': 'ṛ', 'ෲ': 'ṝ', 'ෟ': 'l̥', 'ෳ': 'ḹ',
    'ැ': 'æ', 'ෑ': 'ǣ',
}

CONSONANTS = 'ක-ෆ'          # the range the converter considers consonant
DEP_VOWELS = 'ා-ෟ'
VIRAMA = '්'

_ZWJ = re.compile('[‌‍]')
_LONG = str.maketrans({'ඒ': 'එ', 'ඕ': 'ඔ', 'ේ': 'ෙ', 'ෝ': 'ො'})
_LOOSE_CONSONANT = re.compile(f'([{CONSONANTS}])([^{DEP_VOWELS}{VIRAMA}a])')
_FINAL_CONSONANT = re.compile(f'([{CONSONANTS}])\\Z')
_MAP = sorted(SINH_TO_LATN.items(), key=lambda kv: -len(kv[0]))
_SEARCH = re.compile('|'.join(re.escape(k) for k, _ in _MAP))

_ELLIPSIS_ABBREVIATION = re.compile('॰…')
_DANDAS = re.compile('[।॥]')
_SPACE_BEFORE = re.compile(r'\s([\s,!;?.])')
_START = re.compile(r'^(\S)')
_AFTER_POINT = re.compile(r'([.?]\s)(\S)')
_AFTER_QUOTE = re.compile('([“‘])(\\S)')


def _insert_into(text: str) -> str:
    """Restores the inherent vowel.

    In Sinhalese a bare consonant already sounds «ka»: the 'a' is not written. In
    roman it is, so it has to be put after every consonant that carries no
    dependent vowel or virama. It is run twice because consecutive
    consonants overlap and a single pass leaves the second untreated.
    """
    text = _LOOSE_CONSONANT.sub(r'\1a\2', text)
    text = _LOOSE_CONSONANT.sub(r'\1a\2', text)
    return _FINAL_CONSONANT.sub(r'\1a', text)


def _capitalize(text: str) -> str:
    """Capital at the start, after a full stop or a question mark, and after a quote."""
    text = _START.sub(lambda m: m.group(1).upper(), text)
    text = _AFTER_POINT.sub(lambda m: m.group(1) + m.group(2).upper(), text)
    return _AFTER_QUOTE.sub(lambda m: m.group(1) + m.group(2).upper(), text)


def _punctuation(text: str) -> str:
    text = _ELLIPSIS_ABBREVIATION.sub('…', text)
    text = text.replace('॰', '·')
    text = _DANDAS.sub('.', text)
    return _SPACE_BEFORE.sub(r'\1', text)


def to_roman(text: str, capitalize: bool = True) -> str:
    """Sinhalese → roman, following the same path as `pali-converter`.

    The long vowels ē and ō are made equal to e and o, as the original does: in Pāli
    they are not distinguished, and Sinhalese writes them interchangeably.
    """
    if not text:
        return text
    text = _ZWJ.sub('', text).translate(_LONG)
    text = _insert_into(text)
    text = _SEARCH.sub(lambda m: SINH_TO_LATN[m.group(0)], text)
    text = _punctuation(text)
    return _capitalize(text) if capitalize else text


def _run_as_main():
    import sys
    print(to_roman(' '.join(sys.argv[1:]) or 'එවං මෙ සුතං'))


if __name__ == '__main__':
    _run_as_main()
