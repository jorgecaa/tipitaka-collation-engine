"""The published notes cut to the kinds of data a printed critical apparatus shows: the new style
(branch `new_style`; Jorge, 2026-12-13). «Absent» is a fixed criterion.

    python3 -m foureditions.apparatus.xml_notes_new_style            # what it would do, no files
    python3 -m foureditions.apparatus.xml_notes_new_style --write    # build/collated/tipitaka-new_style

Model: «Introduction to the revised edition», Saṃyutta-nikāya IV, Pali Text Society, pp. x-xii. It
reads the published XML and writes another folder: neither the collation nor the published XML
changes.

| Kind | The model | Here |
|---|---|---|
| another word, grammatical form, words added | collated | shown |
| `vīriya` / `viriya`, in any word | spelling | shown |
| words in another order | «inverts» | shown; so worded where they are two (`inverted`) |
| words missing | «omits» | shown, as `absent` (fixed criterion) |
| abbreviation | «inserts pe» | shown as the published XML has it |
| spelling, sandhi, word division | «sporadically» | shown where `SPORADIC` says; also the form that the VRI's own note gives there |
| nasals | «not collated at all» | not shown |
| words that declare an abbreviation (`saṅkhittaṃ`), in the Paṭṭhāna | no such class | not shown |
| readings the engine did not verify | no such class | not shown |

What is not shown leaves the note's text and its `<rdg>`; the card (`unknown`) keeps the cause, so
that silence about an edition is not taken for agreement with the base.
"""
# With its compiled copy present and sealed to this source, Python runs that one
# (`PLAN-cython-colacion.md`, phase 7; `accelerators/pure.py`).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.xml_notes_new_style')

import bisect
import collections
import functools
import html
import itertools
import json
import os
import re
import sqlite3
import sys

from foureditions.alignment import sandhi, sequences
from foureditions.apparatus import unknown as un
from foureditions.apparatus import xml_notes
from foureditions.cli import build_cython
from foureditions.config.runtime import project_path

TARGET = 'tipitaka-new_style'
#: The model, p. xi: spellings «are mentioned sporadically, particularly at first occurrence, where
#: there is a note anyway, or when Be Ce Se agree against Ee. Similarly … sandhi, punctuation and
#: word division». First occurrence: the first change of those letters in that edition and that
#: file. «Agree against»: every other collated edition (Mᵉ aside, it shares the base's origin)
#: has the same reading, against the base. **The PTS alone** (Jorge, 2026-12-27: «añade esa condición»): the model's
#: text is the PTS's, and what it notes is its spelling where all the others agree against it. Here the base is another,
#: so that is a rule of its own: every other edition collated, two at least, has the base's words. Told the first time
#: the PTS writes that word so in that file, since the model does not repeat it either.
#: **Beside a note of the VRI** (Jorge, 2026-12-29: «añade la excepción»): the VRI's own note there gives that very form,
#: letter by letter, from Sinhalese books (`sī.`) or Burmese manuscripts (`ka.`). The reader shows those two always, and
#: seemed to say that nobody else reads so (`bahūpāyāsā`, MN 14, Sᵉ and Kᵉ). It is asked last and does not count as a
#: first occurrence, so that no other spelling is shown or hidden for it.
SPORADIC = ('first', 'note anyway', 'all against', 'pts alone', 'vri note')
#: words of the base between the word of a collation note and the VRI's note on it, at most
VRI_NOTE_WITHIN = 3
SUBSTANTIVE, SPELLING, JOINING, NASAL = 'substantive', 'spelling', 'sandhi or division', 'nasals'
ABSENT, PE, UNVERIFIED = 'absent', 'inserts pe', 'unverified'
DECLARED = 'declared abbreviation'

_SHORT = str.maketrans('āīū', 'aiu')
_FLAT = str.maketrans('ṭḍṇḷ', 'tdnl')
_DOUBLE = re.compile(r'([^aāiīuūeo])\1+')
_LAST = re.compile(r'(.*?)([^aāiīuūeo]*[aāiīuūeo]ṃ?)$')


def _nasal(w: str) -> str:
    """`w` with every way of writing one nasal before a consonant, or at the end, alike."""
    w = re.sub('ṃy|ññ|ñy', 'ññ', re.sub('[ṁŋ]', 'ṃ', w))
    w = re.sub(r'[ṅñṇnm](?=[kgcjṭḍtdpbhvyrls])', 'ṃ', w)
    return re.sub('[mnñṅ]$', 'ṃ', w.replace('ṃm', 'mm').replace('ṃn', 'nn'))


def _consonants(w: str) -> str:
    """`v`/`b`, retroflex/dental and double/single consonants alike."""
    return _DOUBLE.sub(r'\1', w.replace('v', 'b').translate(_FLAT))


def _inner_vowels(w: str) -> str:
    """Long and short vowels alike, except in the last syllable: there it can be a case or number."""
    m = _LAST.match(w)
    return m.group(1).translate(_SHORT) + m.group(2) if m else w


_VOWELS = frozenset('aāiīuūeo')
_LONG = {'a': 'ā', 'i': 'ī', 'u': 'ū'}
_MIXED = {'ai': 'e', 'āi': 'e', 'au': 'o', 'āu': 'o'}


def _contractions(two: str, after: str) -> set:
    """The vowels that two in contact can be written with, before `after`. A short vowel for two alike, or
    for one and an `a`, only in a closed syllable (`maghadevaambavane`, `maghadevambavane`), and not before
    `pp`: elsewhere the `a` lost can be the negation (`avitakkaavicāro` is not `avitakkavicāro`)."""
    v, w = two
    if v in 'eo':
        return set()
    out = {_MIXED.get(two), _LONG.get(w)}
    short = v.translate(_SHORT)
    if w in 'āīūeo' or short != w and w != 'a':
        out.add(w)
    elif after[:1] == 'ṃ' or len(after) > 1 and not _VOWELS & set(after[:2]) and after[:2] != 'pp':
        out.add(w)
    return out - {None}


def _contracted(apart: str, joined: str) -> bool:
    """Whether `joined` is the word `apart` with vowels in contact written as one (`naadhipatiyā`,
    `nādhipatiyā`). `v` and `b` are alike."""
    todo, seen = [(0, 0)], set()
    while todo:
        i, j = todo.pop()
        if (i, j) in seen:
            continue
        seen.add((i, j))
        if i == len(apart) and j == len(joined):
            return True
        if i == len(apart) or j == len(joined):
            continue
        if apart[i] == joined[j]:
            todo.append((i + 1, j + 1))
        two = apart[i:i + 2]
        if len(two) == 2 and _VOWELS.issuperset(two) and joined[j] in _contractions(two, apart[i + 2:]):
            todo.append((i + 2, j + 1))
    return False


def contraction(a: list, b: list) -> bool:
    """Whether two forms of as many words differ only in vowels in contact, written apart or as one."""
    x, y = ([_nasal(w).replace('v', 'b') for w in ws] for ws in (a, b))
    return x != y and all(p == q or _contracted(p, q) or _contracted(q, p) for p, q in zip(x, y))


#: The words with which an edition of the Paṭṭhāna says that it abbreviates. Only there: elsewhere they
#: are nearly always text (`saṅkhittaṃ cittaṃ`, `kātabbaṃ`).
_DECLARES = re.compile(r'sa[ṅṃ]khitta(?:ṃ)?$|vitthāretabb(?:aṃ|ā|o|āni)$|vitthāro$|vitthār[eo]kātabbo$|vitthārekatabbo$'
                       r'|gaṇetabb(?:aṃ|ā|āni)$|kātabb(?:aṃ|ā|o|āni)$')


def undeclared(lemma: str, reading: str) -> str | None:
    """The reading without the words that declare an abbreviation, or None if it has none of its own; a
    lemma that declares one too is another matter: the two differ in how they say it."""
    words = reading.lower().split()
    if any(map(_DECLARES.match, lemma.lower().split())) or not any(map(_DECLARES.match, words)):
        return None
    out: list = []
    for w in words:
        if not _DECLARES.match(w):
            out.append(w)
        elif out and out[-1] == 'evaṃ':
            out.pop()
    return ' '.join(out)


#: words of the DPD's meanings that say nothing of the sense
_NO_MEANING = frozenset('the and for with from that this who which one has have had having was were been '
                        'being are not name etc person something someone very into upon about made'.split())


@functools.lru_cache(maxsize=1)
def _dpd():
    from foureditions.config import ram
    return sqlite3.connect(f"file:{ram.dictionary(project_path('data', 'dpd', 'dpd.db'))}?mode=ro", uri=True)


@functools.lru_cache(maxsize=None)
def _senses(word: str) -> frozenset:
    """The words of the DPD's meanings of a form in its two fields: it gives
    `sūriya` and `suriya` two headwords and one meaning, and does not mark them as variants; the
    second spelling often has its meaning in `meaning_2` alone (`upekhā`, `avyākata`)."""
    row = _dpd().execute('select headwords from lookup where lookup_key = ?', (word,)).fetchone()
    out = set()
    for i in json.loads(row[0]) if row and row[0] else ():
        got = _dpd().execute('select meaning_1, meaning_2 from dpd_headwords where id = ?', (i,)).fetchone()
        meaning = re.sub(r'\([^)]*\)', '', '; '.join(x or '' for x in got)).lower() if got else ''
        out.update(w for w in re.findall('[^\\W\\d_]{3,}', meaning) if w not in _NO_MEANING)
    return frozenset(out)


_IYA = re.compile(r'([aāiīuūeo][^aāiīuūeo]+[aāiīuūeo][^aāiīuūeo]+)(?:iyy|īyy|īy|iy)')


def _one_spelling(word: str) -> str:
    """The word with one form for what is only written in two ways, whatever the DPD says of each: `by` and
    `vy`; `kathina` and `kaṭhina`; the ending `-iya`, `-īya`, `-iyya` after two syllables (`rajanīya`)."""
    return _IYA.sub(r'\1iy', word.replace('by', 'vy').replace('kathin', 'kaṭhin'))


def two_words(a: str, b: str) -> bool:
    """Whether the DPD gives both forms a meaning and the two share none (`mālā`/`malā`): another
    word, not a spelling."""
    if _one_spelling(a) == _one_spelling(b):
        return False
    x, y = _senses(a), _senses(b)
    return a != b and bool(x) and bool(y) and not x & y


#: `vīriya` and `viriya` are variants in every word that has them, whatever the dictionary says of the
#: two forms (Jorge, 2026-12-25).
_VIRIYA = re.compile(r'[vb]([iī])riy')


@functools.lru_cache(maxsize=None)
def kind_of(lemma: str, reading: str) -> str:
    """The kind of a reading against its lemma, for `SPORADIC` and the table above."""
    a, b = lemma.lower().split(), reading.lower().split()
    if ''.join(a) == ''.join(b):
        return JOINING
    x, y = _VIRIYA.findall(lemma.lower()), _VIRIYA.findall(reading.lower())
    if x != y and len(x) == len(y):
        return SUBSTANTIVE
    if len(a) == len(b):
        x, y = [_nasal(w) for w in a], [_nasal(w) for w in b]
        if x == y:
            return NASAL
        if contraction(a, b):
            return JOINING
        x, y = [_inner_vowels(_consonants(w)) for w in x], [_inner_vowels(_consonants(w)) for w in y]
        if x == y:
            return SUBSTANTIVE if any(two_words(*p) for p in zip(a, b)) else SPELLING
        return SUBSTANTIVE
    if len(b) < len(a) and sandhi.phrase_sandhi(a, b) or len(a) < len(b) and sandhi.phrase_sandhi(b, a):
        return JOINING
    if _consonants(_nasal(''.join(a))) == _consonants(_nasal(''.join(b))):
        return JOINING
    return SUBSTANTIVE


def changes(lemma: str, reading: str) -> set:
    """The letters a reading changes (`ṭ→t`), and the division of words if it changes."""
    a, b = lemma.lower().split(), reading.lower().split()
    out = {f'{"".join(a)[i:j] or "∅"}→{"".join(b)[k:l] or "∅"}'
           for op, i, j, k, l in sequences.opcodes(''.join(a), ''.join(b)) if op != 'equal'}
    return out | ({'division'} if len(a) != len(b) else set())


def words_changed(lemma: str, reading: str) -> set:
    """The words a reading writes otherwise, `(the base's, its own)`; the whole, if they are not as many."""
    a, b = lemma.lower().split(), reading.lower().split()
    return {(x, y) for x, y in zip(a, b) if x != y} if len(a) == len(b) else {(' '.join(a), ' '.join(b))}


_NOTE = re.compile(r'<note type="collation" ([^>]*)>(.*?)</note>', re.S)
_PIECE = re.compile(r'<seg type="collation" n="(\d+)">|<seg [^>]*>|</seg>|(<note type="collation" [^>]*>.*?</note>)'
                    r'|<note type="collation-unit"[^>]*>[^<]*</note>', re.S)
_LEMMA = re.compile(r'<app [^>]*?\blemma="([^"]*)"')
_READING = re.compile(r'<rdg ([^>]*)/>')
_CLAUSE = re.compile(r'((?:[CESKM]ᵉ )+)(.*)$', re.S)
_SIGLUM = {v: k for k, v in un._SHOWN.items()}
_OPTIONAL = (SPELLING, JOINING)


def inverted(lemma: str, reading: str) -> bool:
    """Whether the reading is the two words of the lemma, letter by letter, in the other order."""
    a, b = lemma.lower().split(), re.sub('[-’]', '', reading.lower()).split()
    return len(a) == 2 and a[0] != a[1] and a == b[::-1]


def shown_text(text: str, dropped: set, lemma: str = None) -> str | None:
    """The note's visible text without the clauses of `dropped` and what follows «‖»; None if it
    cannot be read clause by clause. Two words of the `lemma` the other way about are told as the model does:
    «Ce inverts», «Be Ce invert»."""
    text = text.split(un.VISIBLE_MARK)[0].strip()
    head, mark, rest = text.rpartition('] ')
    out = []
    for clause in rest.split('; ') if rest else ():
        m = _CLAUSE.match(clause)
        if not m:
            return None
        had = m.group(1).split()
        left = [s for s in had if _SIGLUM[s] not in dropped]
        if left:
            what = m.group(2)
            if len(had) > 1 and len(left) == 1:
                what = re.sub(r'^insert ', 'inserts ', what)
            if lemma and inverted(lemma, what):
                what = 'inverts' if len(left) == 1 else 'invert'
            out.append(f"{' '.join(left)} {what}")
    return head + mark + '; '.join(out) if out else ''


def _card(attributes: str, causes: dict, forms: dict) -> str:
    """The note's attributes with the dropped editions on the card, out of `agree3`/`agree2`, and
    without `alone`."""
    if not causes:
        return attributes
    a = xml_notes._attributes(attributes)
    card = dict(p.split(':', 1) for p in (a.get(un.ATTRIBUTE) or '').split())
    texts = dict(p.split(':', 1) for p in html.unescape(a.get(un.READING_ATTRIBUTE) or '').split('|') if p)
    card.update(causes)
    texts.update(forms)
    for name in ('agree3', 'agree2'):
        attributes = re.sub(rf'( {name}=")([^"]*)"', lambda m: m.group(1) + ' '.join(
            s for s in m.group(2).split() if s not in causes) + '"', attributes)
    attributes = re.sub(r' alone="[^"]*"', '', attributes)
    value = ' '.join(f'{e}:{card[e]}' for e in un.ORDER if e in card)
    return un.with_unknown(un._ATTRIBUTE.sub('', attributes), value, un.reading_value(texts))


_VRI_NOTE = re.compile(r'<note>(.*?)</note>', re.S)
_VRI_SOURCE = re.compile(r'(?:sī|syā|kaṃ|pī|ka)\.?,?')
_NO_TEXT = re.compile(r'<note\b[^>]*>.*?</note>|<[^>]+>', re.S)


def _letters(text: str) -> str:
    return ''.join(c for c in text.lower().replace('ṁ', 'ṃ') if c.isalpha())


def vri_forms(note: str) -> set:
    """The forms, only their letters, that a note of the VRI gives from `sī.` or `ka.`: «sukhā seyyā (pī.), sukhaseyyo
    (ka.)». A number before them is a reference of the form before: «patidissati (sī.) jā. 1.4.55, paṭidissati (ka.)»."""
    out = set()
    for text, group in re.findall(r'([^()]*)\(([^()]*)\)', re.sub(r'<[^>]+>', '', html.unescape(note))):
        sources = group.split()
        if sources and _VRI_SOURCE.fullmatch(sources[0]) and {'sī.', 'ka.'} & {x.rstrip(',') for x in sources}:
            out.add(_letters(text.rsplit(',', 1)[-1] if re.search(r'\d', text) else text))
    return out - {''}


def beside_the_vri(raw: str, notes: list) -> dict:
    """`{i: forms}`: those that a note of the VRI gives on the word of `notes[i]`, `(start, end)` of the collation's notes in
    `raw`, or at most `VRI_NOTE_WITHIN` words after it in the same paragraph."""
    out, starts = collections.defaultdict(set), [a for a, _ in notes]
    for m in _VRI_NOTE.finditer(raw):
        forms = vri_forms(m.group(1)) if '(' in m.group(1) else None
        if not forms:
            continue
        i, at, words = bisect.bisect(starts, m.start()) - 1, m.start(), 0
        while i >= 0:
            between = raw[notes[i][1]:at]
            words += len(re.findall(r'[^\W\d_]+', _NO_TEXT.sub(' ', between)))
            if words > VRI_NOTE_WITHIN or '</p>' in between:
                break
            out[i] |= forms
            i, at = i - 1, notes[i][0]
    return dict(out)


def cut_note(whole: str, others: set, seen: set, told: collections.Counter, patthana: bool = False,
             agreeing: set = None, vri: set = None) -> str:
    """The note in the new style, or '' if nothing of it is shown. `seen` holds the
    (edition, change) pairs already shown in the file, and the words of the PTS shown. `agreeing`: the editions that
    have the base's words there. `vri`: the forms the VRI's own notes give there (`beside_the_vri`)."""
    m = _NOTE.match(whole)
    attributes, body = ' ' + m.group(1), m.group(2)
    lemma = _LEMMA.search(body)
    lemma = html.unescape(lemma.group(1)) if lemma else None
    visible = body[:body.find('<app')]
    in_text = {_SIGLUM[s] for s in re.findall('[CESKM]ᵉ', visible.split(un.VISIBLE_MARK)[0])}
    readings, declared, printed_of = [], {}, {}
    for r in _READING.finditer(body):
        a = xml_notes._attributes(r.group(1))
        printed = html.unescape(a.get('reading') or '')
        # the kind is told by the form the collation compared; what is written is the printed one
        text = html.unescape(a.get('compared') or '') or printed
        printed_of[a['wit']] = printed
        kind = UNVERIFIED if 'unreliable' in a else PE if lemma is None and 'silence' in a \
            else ABSENT if 'silence' in a else 'not in the text' if a['wit'] not in in_text \
            else SUBSTANTIVE if lemma is None else kind_of(lemma, text)
        if patthana and kind == SUBSTANTIVE and lemma and 'full' not in a:
            rest = undeclared(lemma, text)
            if rest is not None and (not rest or rest == lemma.lower() or kind_of(lemma, rest) != SUBSTANTIVE):
                kind = DECLARED
                declared[a['wit']] = 'abbreviated-passage' if not rest else \
                    'base' if rest == lemma.lower() else 'spelling'
        readings.append((a['wit'], kind, text, r.group(0)))
    anyway = any(k in (SUBSTANTIVE, ABSENT, PE) for _, k, _, _ in readings)
    agree = {t.lower() for w, k, t, _ in readings if k in _OPTIONAL}
    against = others and len(agree) == 1 and others <= {w for w, k, _, _ in readings if k in _OPTIONAL}
    alone = len(others - {'Ee'}) > 1 and others - {'Ee'} <= (agreeing or set())
    keep, causes, forms = [], {}, {}
    for wit, kind, text, raw in readings:
        shown = kind in (SUBSTANTIVE, ABSENT, PE)
        if kind in _OPTIONAL:
            new = {(wit, c) for c in changes(lemma, text)} - seen
            its = {('PTS', *c) for c in words_changed(lemma, text)} if wit == 'Ee' else set()
            why = 'note anyway' if anyway else 'all against' if against else 'first' if new else \
                'pts alone' if alone and its - seen else \
                'vri note' if vri and not vri.isdisjoint({_letters(text), _letters(printed_of[wit])}) else ''
            shown = why in SPORADIC
            told[f'{kind} | {why if shown else "not shown"}'] += 1
            if shown and why != 'vri note':
                seen |= new | its
        else:
            told[f'{kind} | {"shown" if shown else "not shown"}'] += 1
        if shown:
            keep.append((wit, raw))
        else:
            causes[wit] = declared[wit] if kind == DECLARED else 'spelling' if kind in _OPTIONAL + (NASAL,) else \
                'variant' if text else 'absent'
            if causes[wit] == 'spelling':
                forms[wit] = printed_of[wit]
    for wit in {w for w, _ in keep}:       # an edition cited twice, once shown: nothing on the card
        causes.pop(wit, None), forms.pop(wit, None)
    if not keep:
        told['notes | removed'] += 1
        return ''
    text = shown_text(visible, set(causes) | {w for w, k, _, _ in readings} - {w for w, _ in keep}, lemma)
    if not text:
        raise ValueError(f'the text of the note does not follow its readings: {whole[:400]}')
    told['notes | kept'] += 1
    app = body[body.find('<app'):]
    stay = {r for _, r in keep}
    app = _READING.sub(lambda r: r.group(0) if r.group(0) in stay else '', app)
    return f'<note type="collation"{_card(attributes, causes, forms)}>{text}{app}</note>'


def cut(raw: str, editions_of, told: collections.Counter, agreeing_of=None) -> str:
    """A file's XML in the new style. `editions_of(unit, n)`: the editions the unit collates; `agreeing_of(unit, n)`:
    those that have the base's words at that note."""
    unit, seen, pieces = '', set(), []
    vri = beside_the_vri(raw, [m.span() for m in _NOTE.finditer(raw)])
    count = itertools.count()
    for m in _PIECE.finditer(raw):
        s = m.group(0)
        if s.startswith('<note type="collation-unit"'):
            unit = html.unescape(xml_notes._attributes(s).get('unit', ''))
            pieces.append([m.start(), m.end(), 'unit', None, s])
        elif m.group(2):
            n = re.search(r' n="(\d+)"', s).group(1)
            others = {e for e in editions_of(unit, n) if e in ('Ce', 'Ee', 'Se', 'Ke')}
            agree = set(agreeing_of(unit, n)) if agreeing_of else set()
            pieces.append([m.start(), m.end(), 'note', n, cut_note(s, others, seen, told,
                                                                       unit.startswith('Paṭṭh'), agree,
                                                                       vri.get(next(count)))])
        else:
            pieces.append([m.start(), m.end(), 'close' if s == '</seg>' else 'open', m.group(1), s])
    # the lemma marks of a removed note go with it: each `<seg n>` belongs to the next note `n`
    pending, stack = {}, []
    for i, (_, _, what, n, s) in enumerate(pieces):
        if what == 'open':
            stack.append((i, n))
        elif what == 'close' and stack:
            j, k = stack.pop()
            if k is not None:
                pending.setdefault(k, []).append((j, i))
        elif what == 'note':
            for pair in pending.pop(n, ()) if not s else ():
                for j in pair:
                    pieces[j][4] = ''
            pending.pop(n, None)
    left, at = 0, None
    for i, p in enumerate(pieces):
        if p[2] == 'unit' or i == len(pieces) - 1:
            left += p[2] == 'note' and bool(p[4])
            if at is not None:
                pieces[at][4] = re.sub(r': \d+ entr(?:y|ies)</note>',
                                       f': {left} entr{"y" if left == 1 else "ies"}</note>', pieces[at][4])
            left, at = 0, i if p[2] == 'unit' else None
        elif p[2] == 'note':
            left += bool(p[4])
    out, last = [], 0
    for a, b, _, _, s in pieces:
        out += [raw[last:a], s]
        last = b
    return ''.join(out) + raw[last:]


def base_text(raw: str) -> str:
    """The base's text and marks: the XML without collation notes and lemma marks."""
    raw = re.sub(r'<note type="collation(?:-unit)?"[^>]*>.*?</note>', '', raw, flags=re.S)
    return re.sub(r'<seg type="collation" n="\d+">|</seg>', '', raw)


def run(write: bool = False, source: str = None, target: str = None) -> dict:
    # Jorge, 2026-12-13: «el uso de python en regeneración queda prohibido en este repo»
    if write:
        build_cython.require_compiled()
    from lxml import etree
    source = source or xml_notes.XML
    # `outputs/tipitaka-collated` links file by file to the published folder; the record of the
    # notes is beside that one
    source = os.path.dirname(os.path.realpath(os.path.join(source, un._files(source)[0])))
    beside = os.path.dirname(source)
    target = target or os.path.join(beside, TARGET)
    with open(os.path.join(beside, 'informes', 'notas-del-xml.json'), encoding='utf-8') as fh:
        notes = json.load(fh)
    told = collections.Counter()

    def editions_of(unit, n):
        return (notes.get(f'{unit}|{n}') or {}).get('cotejados') or ()

    def agreeing_of(unit, n):
        return (notes.get(f'{unit}|{n}') or {}).get('concuerda') or ()
    for name in un._files(source):
        with open(os.path.join(source, name), encoding='utf-16', newline='') as fh:
            raw = fh.read()
        new = cut(raw, editions_of, told, agreeing_of)
        if base_text(new) != base_text(raw):
            raise SystemExit(f'{name}: the base text would change; nothing is written')
        etree.fromstring(new.encode('utf-16'), etree.XMLParser(resolve_entities=False, no_network=True))
        told['files'] += 1
        if write:
            os.makedirs(target, exist_ok=True)
            with open(os.path.join(target, name), 'w', encoding='utf-16', newline='') as fh:
                fh.write(new)
    out = {'target': target if write else None, 'counts': dict(sorted(told.items()))}
    if write:
        with open(os.path.join(target, 'NEW_STYLE.json'), 'w', encoding='utf-8') as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    print(json.dumps(run(write='--write' in argv), ensure_ascii=False, indent=1))
    return 0


def _run_as_main():
    sys.exit(main())


if __name__ == '__main__':
    _run_as_main()
