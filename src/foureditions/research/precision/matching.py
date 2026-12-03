"""Phase 2 of docs/planes/PLAN-precision-afirmaciones.md: the matching rule.

The written rule is research/precision/matching.md; this module is that rule,
executable.  It works on strings already extracted (lemma, reading, context
words of the base, the witness's window) and decides nothing about which
reading is right: it only says whether the claim's letters, or the base's,
stand in the witness's window.

It shares no decision with the collation nor with the verification
(verification/verify, alignment/collate, colony, expansion, tex.prune):
it imports none of them, and tests/test_precision_matching.py checks that.
"""
import re
import unicodedata

# The Pāli alphabet in the common (VRI) notation, plus `ṁ`, folded below.
PALI_LETTERS = set('aāiīuūeokgṅcjñṭḍṇtdnpbmyrlḷvshṃṁ')
VOWELS = set('aāiīuūeo')
# Peyyāla marks in the target notation the source modules deliver, plus the two
# forms other editions print, in case one reaches the window untranslated.
_PEYYALA = re.compile(r'…pe…|\.pe\.|-pe-|…')
FINAL_NASALS = set('mnñṅ')

READING, ADDITION, OMISSION = 'reading', 'addition', 'omission'

MATCH = 'match'
NO_MATCH = 'no match'
NO_SITE = 'no unique site'
CONVENTION = 'E-CONV'


def _word_letters(word: str) -> str:
    """One whitespace-separated word: letters only, its final nasal read as `ṃ`."""
    w = ''.join(ch for ch in word if ch in PALI_LETTERS).replace('ṁ', 'ṃ')
    if w and w[-1] in FINAL_NASALS:
        w = w[:-1] + 'ṃ'
    return w


def letters(text: str) -> str:
    """The comparison form: what is notation goes, what is spelling stays.

    Notation (matching.md §3): case; punctuation, quotes, apostrophes, hyphens,
    brackets, digits; peyyāla marks; `ṁ` = `ṃ`; a word-final nasal `m n ñ ṅ` =
    `ṃ`; `ṃ` before a vowel = `m` (once spaces are gone); `ññ` = `ṃy`; word
    division.  Nothing else is folded.
    """
    if not text:
        return ''
    t = unicodedata.normalize('NFC', text).lower()
    t = _PEYYALA.sub(' ', t)
    t = ''.join(_word_letters(w) for w in t.split())
    t = re.sub('ṃ(?=[aāiīuūeo])', 'm', t)
    return t.replace('ññ', 'ṃy')


def context(words, n: int = 2, side: str = 'left') -> str:
    """The `n` base words on one side of the lemma, as text (folded later)."""
    words = list(words)
    return ' '.join(words[-n:] if side == 'left' else words[:n])


def _hypothesis(*parts) -> str:
    """Letters of the parts joined as text, so junctions fold as in the window.

    A final `ṃ` is dropped: in the window it reads `m` when a vowel follows,
    and that depends on the witness's next word, which is not part of either
    hypothesis.
    """
    h = letters(' '.join(p for p in parts if p))
    return h[:-1] if h.endswith('ṃ') else h


def hypotheses(category: str, left: str, lemma: str, content: str, right: str):
    """(claim's hypothesis, base's hypothesis), as letters.

    reading:  left + reading + right   against  left + lemma + right
    omission: left + right             against  left + lemma + right
    addition: left + lemma + added + right  against  left + lemma + right
              (`lemma` is the base word the addition hangs after; `content`
              is what the witness adds, without that word)
    `left` and `right` are the base's context words, as text.
    """
    if category == READING:
        return _hypothesis(left, content, right), _hypothesis(left, lemma, right)
    if category == OMISSION:
        return _hypothesis(left, right), _hypothesis(left, lemma, right)
    if category == ADDITION:
        return _hypothesis(left, lemma, content, right), _hypothesis(left, lemma, right)
    raise ValueError(f'unknown category {category!r}')


def notation_only(category: str, lemma: str, content: str) -> bool:
    """True when the claim's only difference from the base is notation (E-CONV)."""
    if category == READING:
        return letters(content) == letters(lemma)
    if category == OMISSION:
        return letters(lemma) == ''
    if category == ADDITION:
        return letters(content) == ''
    raise ValueError(f'unknown category {category!r}')


def occurrences(haystack: str, needle: str) -> int:
    """Occurrences of `needle` in `haystack`, overlapping ones counted."""
    if not needle:
        return 0
    n, i = 0, haystack.find(needle)
    while i != -1:
        n += 1
        i = haystack.find(needle, i + 1)
    return n


def verdict(category: str, left: str, lemma: str, content: str, right: str, window: str):
    """(verdict, reason, claim's hypothesis, base's hypothesis).

    `left`, `right` and `window` are text in the module's notation (turned into
    letters here).  match: the claim's hypothesis once, the base's never;
    no match: the base's once, the claim's never; anything else, no unique
    site, with its reason.  A notation-only claim is E-CONV before any search.
    """
    claim_h, base_h = hypotheses(category, left, lemma, content, right)
    if notation_only(category, lemma, content):
        return CONVENTION, 'notation only', claim_h, base_h
    w = letters(window)
    if not w:
        return NO_SITE, 'empty window', claim_h, base_h
    if not left and not right:
        return NO_SITE, 'no context', claim_h, base_h
    c, b = occurrences(w, claim_h), occurrences(w, base_h)
    if c == 1 and b == 0:
        return MATCH, '', claim_h, base_h
    if b == 1 and c == 0:
        return NO_MATCH, '', claim_h, base_h
    if c == 0 and b == 0:
        reason = 'context absent'
    elif c > 1 or b > 1:
        reason = 'context repeated'
    else:
        reason = 'both hypotheses present'
    return NO_SITE, reason, claim_h, base_h


# ─────────────────────────────────────────────── by address (2026-11-13)
# Phase D of docs/planes/PLAN-direccion-por-palabra.md; matching.md §8.
NO_ADDRESS = 'no address'
OUTSIDE_PAGE = 'address outside page'


def verdict_at(category: str, lemma: str, content: str, words_at):
    """(verdict, reason) of a claim read at its word address.

    `words_at` are the witness's words at the address the XML writes
    (`<rdg at>`), from its sheet in the module's notation, or None when the
    address cannot be read there.  The claim's content (the whole reading;
    for an addition, the `<rdg reading>`: the anchor word plus what is
    added) is compared in letters with those words; there is no context and
    no search.  match: the same letters; no match: other letters (the base's
    lemma, or something else, said in the reason).  A notation-only claim is
    E-CONV first, as in `verdict`; an omission has no address (DECIDE 2).
    """
    if notation_only(category, lemma, content):
        return CONVENTION, 'notation only'
    if category == OMISSION:
        return NO_ADDRESS, 'omission'
    if words_at is None:
        return OUTSIDE_PAGE, ''
    got = letters(' '.join(words_at))
    if got == letters(content):
        return MATCH, ''
    if got == letters(lemma):
        return NO_MATCH, 'base reading at the address'
    return NO_MATCH, 'other text at the address'
